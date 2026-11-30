import csv
import json
import math
import os

import pytest

from data_manager.files import read_definitions


def test_large_file_contents():
    csv_terms = read_definitions('examples/tabular_1000.csv')
    assert csv_terms == read_definitions('examples/tabular_1000.json')
    points = csv_terms[0]['params']['points']
    assert len(points) == 1000
    assert all(x == index and 0 <= mu <= 1 for index, (x, mu) in enumerate(points))
    with open('examples/values_1000.csv', encoding='utf-8', newline='') as stream:
        values = [[float(row['x']), float(row['mu'])] for row in csv.DictReader(stream)]
    assert values == points
    terms = read_definitions('examples/terms_1000.csv')
    assert len(terms) == 1000
    assert len({term['term_name'] for term in terms}) == 1000


@pytest.mark.skipif(not os.environ.get('DATABASE_URL'), reason='DATABASE_URL not set')
def test_large_files_through_qt(monkeypatch, tmp_path):
    from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton, QDialog
    from data_manager.app import CsvPreview, MainWindow
    from data_manager.database import Database

    app = QApplication.instance() or QApplication([])
    window = MainWindow(Database())
    app.processEvents()
    messages, errors = [], []
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[-1]))
    monkeypatch.setattr(QMessageBox, 'critical', lambda *args: errors.append(args[-1]))
    monkeypatch.setattr(CsvPreview, 'exec_', lambda self: QDialog.Accepted)

    def click(label):
        next(button for button in window.findChildren(QPushButton) if button.text() == label).click()
        assert not errors, errors

    for path in ('examples/terms_1000.csv', 'examples/tabular_1000.csv'):
        monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args, p=path: (p, 'CSV'))
        click('Импорт CSV / JSON')
    assert messages == ['Сохранено: 1000. Отклонено: 0.', 'Сохранено: 1. Отклонено: 0.']
    window.variables.setCurrentText('Большой набор — 1000 термов')
    assert window.terms.count() == 1000
    stored = {t['name']: (t['type'], t['params']) for t in window.all_terms
              if t['variable_name'] == 'Большой набор — 1000 термов'}
    expected_terms = {t['term_name']: (t['type'], t['params'])
                      for t in read_definitions('examples/terms_1000.csv')}
    assert stored == expected_terms
    for name in ('Терм 0001', 'Терм 0003', 'Терм 0500', 'Терм 1000'):
        window.terms.setCurrentText(name)
        term = window.terms.currentData()
        p = term['params']
        center = p.get('center', p.get('b'))
        window.count.setValue(1000)
        click('Построить')
        assert [center, 1] in window.result['points']
        assert all(math.isfinite(mu) and 0 <= mu <= 1 for x, mu in window.result['points'])

    window.variables.setCurrentText('Большой набор — 1000 точек')
    window.count.setValue(1000)
    click('Построить')
    expected = read_definitions('examples/tabular_1000.json')[0]['params']['points']
    assert window.result['points'] == expected
    for extension in ('csv', 'json'):
        destination = tmp_path/f'points.{extension}'
        monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args, p=destination: (str(p), ''))
        click('Сохранить точки CSV / JSON')
    with (tmp_path/'points.csv').open(encoding='utf-8', newline='') as stream:
        csv_points = [[float(row['x']), float(row['mu'])] for row in csv.DictReader(stream)]
    assert csv_points == expected == json.loads((tmp_path/'points.json').read_text(encoding='utf-8'))[0]['points']
    for extension in ('png', 'svg', 'pdf'):
        destination = tmp_path/f'graph.{extension}'
        monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args, p=destination: (str(p), ''))
        click('Сохранить график PNG / SVG / PDF')
        assert destination.stat().st_size > 0
    # Interpolation is checked on a grid between the original integer samples.
    result = window.database.calculate(window.terms.currentData()['id'], .5, 998.5, 999, False)
    for (x, mu), left, right in zip(result['points'], expected, expected[1:]):
        assert x == left[0]+.5
        assert mu == pytest.approx((left[1]+right[1])/2, abs=1e-12)
    window.close()
