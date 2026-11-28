import csv
import io
import json
import sys
from functools import wraps
from pathlib import Path

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QMainWindow, QMessageBox, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

from data_manager.database import Database
from data_manager.files import COLUMNS, normalization_candidates, read_definitions, write_points


def guarded(method):
    @wraps(method)
    def call(self, *args):
        try:
            return method(self, *args)
        except Exception as error:
            # Never display connection strings or database diagnostics with credentials.
            message = str(error)
            if method.__name__ in ('reload', 'plot', 'show_logs'):
                message = 'Не удалось выполнить запрос. Проверьте PostgreSQL, DATABASE_URL и установку SQL-схемы.'
            elif hasattr(error, 'pgcode'):
                message = 'Ошибка базы данных. Изменения импорта отменены.'
            QMessageBox.critical(self, 'Ошибка', message)
    return call


class CsvPreview(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path
        self.setWindowTitle('Настройки и предпросмотр CSV')
        self.resize(850, 520)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        raw = Path(path).read_bytes()
        try:
            sample = raw.decode('utf-8-sig')
            encoding = 'utf-8-sig'
        except UnicodeDecodeError:
            sample = raw.decode('cp1251')
            encoding = 'cp1251'
        self.encoding = QComboBox()
        self.encoding.addItems(['utf-8-sig', 'cp1251'])
        self.encoding.setCurrentText(encoding)
        self.delimiter = QComboBox()
        self.delimiter.addItems([',', ';', '\t', '|'])
        try:
            self.delimiter.setCurrentText(csv.Sniffer().sniff(sample[:8192], delimiters=',;\t|').delimiter)
        except csv.Error:
            self.delimiter.setCurrentText(',')
        self.decimal = QComboBox()
        self.decimal.addItems(['.', ','])
        if self.delimiter.currentText() != ',' and any(',' in v for v in sample.splitlines()[1:]):
            self.decimal.setCurrentText(',')
        form.addRow('Кодировка', self.encoding)
        form.addRow('Разделитель', self.delimiter)
        form.addRow('Десятичный знак (диапазон)', self.decimal)
        self.mapping = {}
        for key in COLUMNS:
            combo = QComboBox()
            self.mapping[key] = combo
            form.addRow(key, combo)
        layout.addLayout(form)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        self.error = QLabel()
        layout.addWidget(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        for combo in (self.encoding, self.delimiter):
            combo.currentTextChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        try:
            text = Path(self.path).read_text(encoding=self.encoding.currentText())
            rows = list(csv.reader(io.StringIO(text), delimiter=self.delimiter.currentText()))
            if not rows:
                raise ValueError('CSV пуст')
            header = rows[0]
            for key, combo in self.mapping.items():
                previous = combo.currentText()
                combo.clear()
                combo.addItems(header)
                if previous in header:
                    combo.setCurrentText(previous)
                elif key in header:
                    combo.setCurrentText(key)
            self.table.setColumnCount(len(header))
            self.table.setHorizontalHeaderLabels(header)
            self.table.setRowCount(min(10, len(rows)-1))
            for i, row in enumerate(rows[1:11]):
                for j, value in enumerate(row[:len(header)]):
                    self.table.setItem(i, j, QTableWidgetItem(value))
            self.error.setText('Показаны первые 10 записей. params содержит JSON с точкой в числах.')
            self.buttons.button(QDialogButtonBox.Ok).setEnabled(True)
        except (ValueError, UnicodeError, OSError, csv.Error) as error:
            self.error.setText(str(error))
            self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)

    def options(self):
        return dict(encoding=self.encoding.currentText(), delimiter=self.delimiter.currentText(),
                    decimal=self.decimal.currentText(), mapping={key: c.currentText() for key, c in self.mapping.items()})


class MainWindow(QMainWindow):
    def __init__(self, database=None):
        super().__init__()
        self.database = database or Database()
        self.result = None
        self.setWindowTitle('Data Manager — нечёткие множества')
        self.resize(1100, 720)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        buttons = QHBoxLayout()
        for title, action in [('Импорт CSV / JSON', self.import_file), ('Обновить', self.reload), ('Журнал', self.show_logs)]:
            button = QPushButton(title)
            button.clicked.connect(action)
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        splitter = QSplitter()
        layout.addWidget(splitter)
        panel = QWidget()
        form = QFormLayout(panel)
        self.variables = QComboBox()
        self.terms = QComboBox()
        form.addRow('Переменная', self.variables)
        form.addRow('Терм', self.terms)
        self.parameters = QTextEdit()
        self.parameters.setReadOnly(True)
        self.parameters.setMaximumHeight(180)
        form.addRow('Параметры', self.parameters)
        self.start, self.stop = QDoubleSpinBox(), QDoubleSpinBox()
        for spin in (self.start, self.stop):
            spin.setRange(-1e12, 1e12)
            spin.setDecimals(8)
        self.count = QSpinBox()
        self.count.setRange(2, 100000)
        self.count.setValue(41)
        form.addRow('Начало', self.start)
        form.addRow('Конец', self.stop)
        form.addRow('Точек N', self.count)
        self.features = QCheckBox('Добавить характерные точки')
        self.features.setChecked(True)
        form.addRow(self.features)
        plot = QPushButton('Построить')
        plot.clicked.connect(self.plot)
        form.addRow(plot)
        self.export = QPushButton('Сохранить точки CSV / JSON')
        self.export.clicked.connect(self.export_file)
        form.addRow(self.export)
        self.image = QPushButton('Сохранить график PNG / SVG / PDF')
        self.image.clicked.connect(self.export_image)
        form.addRow(self.image)
        splitter.addWidget(panel)
        graph = QWidget()
        graph_layout = QVBoxLayout(graph)
        self.figure = Figure()
        self.canvas = FigureCanvasQTAgg(self.figure)
        graph_layout.addWidget(NavigationToolbar2QT(self.canvas, self))
        graph_layout.addWidget(self.canvas)
        splitter.addWidget(graph)
        splitter.setStretchFactor(1, 1)
        self.variables.currentIndexChanged.connect(self.select_variable)
        self.terms.currentIndexChanged.connect(self.select_term)
        self.all_terms = []
        self.invalidate()
        QTimer.singleShot(0, self.reload)

    def invalidate(self):
        self.result = None
        self.export.setEnabled(False)
        self.image.setEnabled(False)
        self.figure.clear()
        self.canvas.draw_idle()

    @guarded
    def reload(self):
        self.all_terms = self.database.terms()
        self.variables.blockSignals(True)
        self.variables.clear()
        self.variables.addItems(sorted({t['variable_name'] for t in self.all_terms}))
        self.variables.blockSignals(False)
        self.select_variable()

    def select_variable(self):
        self.terms.blockSignals(True)
        self.terms.clear()
        for term in self.all_terms:
            if term['variable_name'] == self.variables.currentText():
                self.terms.addItem(term['name'], term)
        self.terms.blockSignals(False)
        self.select_term()

    def select_term(self):
        self.invalidate()
        term = self.terms.currentData()
        self.parameters.clear()
        if term:
            self.parameters.setPlainText(term['type']+'\n'+json.dumps(term['params'], ensure_ascii=False, indent=2))
            self.start.setValue(term['range_min'])
            self.stop.setValue(term['range_max'])

    @guarded
    def plot(self):
        term = self.terms.currentData()
        if not term:
            raise ValueError('Сначала импортируйте определения термов')
        self.invalidate()
        self.result = self.database.calculate(term['id'], self.start.value(), self.stop.value(),
                                              self.count.value(), self.features.isChecked())
        axes = self.figure.add_subplot(111)
        x, y = zip(*self.result['points'])
        axes.plot(x, y, color='black')
        axes.set_title(self.result['variable_name']+' / '+self.result['term_name'])
        axes.set_xlabel('x')
        axes.set_ylabel('μ(x)')
        axes.set_ylim(-.05, 1.05)
        axes.grid(alpha=.2)
        self.figure.tight_layout()
        self.canvas.draw()
        self.export.setEnabled(True)
        self.image.setEnabled(True)
        self.statusBar().showMessage(f'Рассчитано точек: {len(x)}. Экспорт сохранит этот результат.')

    @guarded
    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Импорт определений', '', 'Определения (*.csv *.json)')
        if not path:
            return
        options = {}
        if Path(path).suffix.lower() == '.csv':
            preview = CsvPreview(path, self)
            if preview.exec_() != QDialog.Accepted:
                return
            options = preview.options()
        records = read_definitions(path, **options)
        proposals = normalization_candidates(records)
        if proposals and QMessageBox.question(self, 'Нормирование',
                f'У {len(proposals)} табличных термов mu вне [0,1]. Применить (mu−min)/(max−min)?\n'
                'При отказе БД отклонит эти записи.') == QMessageBox.Yes:
            for index, points in proposals:
                records[index]['params']['points'] = points
        accepted, errors = self.database.import_records(records, Path(path).name)
        self.reload()
        text = f'Сохранено: {accepted}. Отклонено: {len(errors)}.'
        if errors:
            text += '\n'+'\n'.join(f'Запись {n}: {reason}' for n, reason in errors[:30])
        QMessageBox.information(self, 'Результат импорта', text)

    @guarded
    def export_file(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Сохранить точки', 'points.csv', 'CSV (*.csv);;JSON (*.json)')
        if path and self.result:
            write_points(path, self.result)
            self.statusBar().showMessage('Точки сохранены')

    @guarded
    def export_image(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Сохранить график', 'graph.png', 'PNG (*.png);;SVG (*.svg);;PDF (*.pdf)')
        if path and self.result:
            self.figure.savefig(path)
            self.statusBar().showMessage('График сохранён')

    @guarded
    def show_logs(self):
        imports, operations = self.database.logs()
        dialog = QDialog(self)
        dialog.setWindowTitle('Импорт и аудит (последние записи)')
        dialog.resize(900, 500)
        layout = QVBoxLayout(dialog)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setPlainText('ИМПОРТ\n'+'\n'.join(' | '.join(map(str, row)) for row in imports)+
                          '\n\nАУДИТ\n'+'\n'.join(' | '.join(map(str, row)) for row in operations))
        layout.addWidget(text)
        dialog.exec_()


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
