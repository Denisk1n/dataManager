import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication, QPushButton
from data_manager.app import MainWindow, CsvPreview


class DemoDatabase:
    def terms(self):
        return [dict(id=1, name='Тепло', variable_name='Температура', range_min=0, range_max=40,
                     type='triangular', params={'a': 14, 'b': 22, 'c': 30})]

    def calculate(self, *args):
        return dict(variable_name='Температура', term_name='Тепло', type='triangular',
                    points=[[0, 0], [22, 1], [40, 0]])


def test_window_and_preview():
    app = QApplication.instance() or QApplication([])
    window = MainWindow(DemoDatabase())
    app.processEvents()
    assert window.terms.currentText() == 'Тепло'
    next(button for button in window.findChildren(QPushButton)
         if button.text() == 'Построить').click()
    assert window.export.isEnabled()
    assert window.result['points'][1] == [22, 1]
    window.select_term()
    assert window.result is None and not window.export.isEnabled()
    next(button for button in window.findChildren(QPushButton)
         if button.text() == 'Обновить').click()
    assert window.terms.currentText() == 'Тепло'
    preview = CsvPreview('examples/temperature.csv')
    assert preview.table.rowCount() == 3
    assert preview.options()['mapping']['params'] == 'params'
    preview.close()
    window.close()
