import csv
import io
import os

import psycopg2
import sys
from functools import wraps
from pathlib import Path

from PyQt5.QtCore import QTimer, Qt, QSize
from PyQt5.QtGui import QColor, QIcon, QPainter
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QFrame, QScrollArea, QSizePolicy,
    QLabel, QMainWindow, QMessageBox, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

from data_manager.theme import apply_theme
from data_manager.connection import ConnectionDialog, saved_dsn
from data_manager.database import Database
from data_manager.files import COLUMNS, normalization_candidates, read_definitions, write_points


def guarded(method):
    @wraps(method)
    def call(self):
        try:
            return method(self)
        except Exception as error:
            if isinstance(error, psycopg2.OperationalError):
                self.statusBar().showMessage('Нет подключения к базе данных')
                self.configure_connection()
                return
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
    def __init__(self, database=None, embedded=False):
        super().__init__()
        apply_theme(QApplication.instance())
        self.database = database or Database()
        self.embedded = embedded
        self.result = None
        self.setWindowTitle('Data Manager — нечёткие множества')
        self.setWindowIcon(QIcon(str(Path(__file__).parent / 'assets' / 'icon.png')))
        self.resize(1240, 840)
        self.setMinimumSize(980, 720)
        root = QWidget()
        root.setObjectName('root')
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 12)
        layout.setSpacing(24)

        header = QHBoxLayout()
        identity = QVBoxLayout()
        identity.setSpacing(4)
        brand = QLabel('Data Manager')
        brand.setObjectName('brand')
        subtitle = QLabel('Исследуйте нечёткие множества')
        subtitle.setObjectName('subtitle')
        identity.addWidget(brand)
        identity.addWidget(subtitle)
        header.addLayout(identity)
        header.addStretch()
        for title, action in [('Подключение', self.configure_connection), ('Журнал', self.show_logs), ('Обновить', self.reload), ('Импорт CSV / JSON', self.import_file)]:
            if embedded and title == 'Подключение':
                title = 'Локальная база'
            button = QPushButton(title)
            if title.startswith('Импорт'):
                button.setObjectName('primary')
            button.clicked.connect(action)
            header.addWidget(button)
        layout.addLayout(header)

        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(16)
        layout.addWidget(splitter, 1)
        panel = QFrame()
        panel.setObjectName('card')
        panel.setMinimumWidth(310)
        panel.setMaximumWidth(390)
        sidebar = QVBoxLayout(panel)
        sidebar.setContentsMargins(20, 22, 20, 20)
        sidebar.setSpacing(16)
        title = QLabel('Настройка графика')
        title.setObjectName('section')
        sidebar.addWidget(title)
        hint = QLabel('Выберите измеряемую величину и оценку')
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        sidebar.addWidget(hint)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        contents = QWidget()
        contents.setStyleSheet('background: transparent;')
        form = QVBoxLayout(contents)
        form.setContentsMargins(0, 0, 4, 0)
        form.setSpacing(9)

        def label(text):
            item = QLabel(text)
            item.setObjectName('eyebrow')
            form.addWidget(item)

        self.variables = QComboBox()
        self.terms = QComboBox()
        for combo in (self.variables, self.terms):
            combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
            combo.view().setMinimumWidth(320)
        label('ИЗМЕРЯЕМАЯ ВЕЛИЧИНА')
        form.addWidget(self.variables)
        form.addSpacing(5)
        label('ОЦЕНКА')
        form.addWidget(self.terms)
        self.function_type = QLabel('Функция не выбрана')
        self.function_type.setObjectName('hint')
        form.addWidget(self.function_type)
        self.parameters = QTextEdit()
        self.parameters.setReadOnly(True)
        self.parameters.setMinimumHeight(100)
        self.parameters.setMaximumHeight(116)
        form.addWidget(self.parameters)
        form.addSpacing(10)
        label('ДИАПАЗОН ЗНАЧЕНИЙ')
        self.start, self.stop = QDoubleSpinBox(), QDoubleSpinBox()
        for spin in (self.start, self.stop):
            spin.setRange(-1e12, 1e12)
            spin.setDecimals(8)
            spin.setMinimumWidth(0)
            spin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        limits = QHBoxLayout()
        for text, spin in [('От', self.start), ('До', self.stop)]:
            column = QVBoxLayout()
            caption = QLabel(text)
            caption.setObjectName('hint')
            column.addWidget(caption)
            column.addWidget(spin)
            limits.addLayout(column)
        form.addLayout(limits)
        form.addSpacing(6)
        label('ТОЧЕК В БАЗОВОЙ СЕТКЕ')
        self.count = QSpinBox()
        self.count.setRange(2, 100000)
        self.count.setValue(41)
        form.addWidget(self.count)
        self.features = QCheckBox('Добавить характерные точки')
        self.features.setChecked(True)
        self.features.setToolTip('Добавляет вершины, границы и исходные точки табличной функции. Итоговых точек может быть больше N.')
        form.addWidget(self.features)
        form.addStretch()
        scroll.setWidget(contents)
        sidebar.addWidget(scroll, 1)
        plot = QPushButton('Построить')
        plot.setObjectName('primary')
        plot.setMinimumHeight(26)
        plot.clicked.connect(self.plot)
        sidebar.addWidget(plot)
        splitter.addWidget(panel)

        graph = QFrame()
        graph.setObjectName('card')
        graph_layout = QVBoxLayout(graph)
        graph_layout.setContentsMargins(24, 22, 24, 18)
        graph_layout.setSpacing(12)
        graph_header = QHBoxLayout()
        graph_title = QVBoxLayout()
        graph_title.setSpacing(4)
        title = QLabel('Функция принадлежности')
        title.setObjectName('section')
        self.graph_caption = QLabel('Выберите оценку и постройте график')
        self.graph_caption.setObjectName('hint')
        self.graph_caption.setWordWrap(True)
        graph_title.addWidget(title)
        graph_title.addWidget(self.graph_caption)
        graph_header.addLayout(graph_title, 1)
        self.point_badge = QLabel('Нет расчёта')
        self.point_badge.setObjectName('badge')
        graph_header.addWidget(self.point_badge, 0, Qt.AlignTop)
        graph_layout.addLayout(graph_header)
        self.figure = Figure(facecolor='white')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumWidth(420)
        self.canvas.setMinimumHeight(300)
        self.empty_state = QLabel('График появится здесь\n\nВыберите измеряемую величину и оценку слева,\nзатем нажмите «Построить».')
        self.empty_state.setAlignment(Qt.AlignCenter)
        self.empty_state.setObjectName('hint')
        graph_layout.addWidget(self.empty_state, 1)
        graph_layout.addWidget(self.canvas, 1)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.toolbar.setIconSize(QSize(16, 16))
        for action in self.toolbar.actions():
            if not action.icon().isNull():
                pixmap = action.icon().pixmap(32, 32)
                painter = QPainter(pixmap)
                painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
                painter.fillRect(pixmap.rect(), QColor('#555e68'))
                painter.end()
                action.setIcon(QIcon(pixmap))
        self.toolbar.setMaximumHeight(38)
        graph_layout.addWidget(self.toolbar)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet('background: #eceef0;')
        graph_layout.addWidget(line)
        exports = QHBoxLayout()
        export_label = QLabel('Экспорт результата')
        export_label.setObjectName('hint')
        graph_layout.addWidget(export_label)
        exports.addStretch()
        self.export = QPushButton('Сохранить точки CSV / JSON')
        self.export.clicked.connect(self.export_file)
        exports.addWidget(self.export)
        self.image = QPushButton('Сохранить график PNG / SVG / PDF')
        self.image.clicked.connect(self.export_image)
        exports.addWidget(self.image)
        graph_layout.addLayout(exports)
        splitter.addWidget(graph)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([340, 820])
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().showMessage('Готово к работе · Встроенная база на этом компьютере' if embedded
                                     else 'Готово к работе · Расчёт выполняется в PostgreSQL')
        self.variables.currentIndexChanged.connect(self.select_variable)
        self.terms.currentIndexChanged.connect(self.select_term)
        self.all_terms = []
        self.invalidate()
        QTimer.singleShot(0, self.reload)

    def configure_connection(self):
        if self.embedded:
            QMessageBox.information(self, 'Локальная база',
                'База данных встроена в приложение и запускается автоматически.\n'
                'Ваши данные сохраняются на этом компьютере между запусками.')
            return
        dialog = ConnectionDialog(self.database.dsn, self)
        if dialog.exec_() == QDialog.Accepted:
            self.database = Database(dialog.dsn)
            self.reload()
            self.statusBar().showMessage('База подключена · Настройки сохранены')

    def invalidate(self):
        self.result = None
        self.export.setEnabled(False)
        self.image.setEnabled(False)
        self.figure.clear()
        self.canvas.hide()
        self.toolbar.hide()
        self.empty_state.show()
        self.point_badge.setText('Нет расчёта')
        self.graph_caption.setText('Выберите оценку и постройте график')
        self.canvas.draw_idle()

    @guarded
    def reload(self):
        selected = self.variables.currentText()
        self.all_terms = self.database.terms()
        self.variables.blockSignals(True)
        self.variables.clear()
        self.variables.addItems(sorted({t['variable_name'] for t in self.all_terms}))
        preferred = selected or 'Температура'
        if self.variables.findText(preferred) >= 0:
            self.variables.setCurrentText(preferred)
        self.variables.blockSignals(False)
        self.select_variable()

    def select_variable(self):
        selected = self.terms.currentText()
        self.terms.blockSignals(True)
        self.terms.clear()
        for term in self.all_terms:
            if term['variable_name'] == self.variables.currentText():
                self.terms.addItem(term['name'], term)
        if self.terms.findText(selected) >= 0:
            self.terms.setCurrentText(selected)
        self.terms.blockSignals(False)
        self.select_term()

    def select_term(self):
        self.invalidate()
        term = self.terms.currentData()
        self.parameters.clear()
        self.function_type.setText('Функция не выбрана')
        if term:
            names = {'triangular': 'Треугольная функция', 'trapezoidal': 'Трапециевидная функция',
                     'gaussian': 'Гауссова функция', 'tabular': 'Табличная функция'}
            self.function_type.setText(names.get(term['type'], term['type']))
            params = term['params']
            if term['type'] == 'tabular':
                points = params['points']
                text = f"Исходных точек: {len(points)}\nДиапазон: {points[0][0]:g} … {points[-1][0]:g}\nЛинейная интерполяция между точками"
            else:
                labels = {'a': 'a · левая граница', 'b': 'b · начало максимума',
                          'c': 'c · конец максимума', 'd': 'd · правая граница',
                          'center': 'Центр', 'sigma': 'Ширина (σ)'}
                if term['type'] == 'triangular':
                    labels.update(b='b · вершина', c='c · правая граница')
                text = '\n'.join(f'{labels.get(key, key)}: {value:g}' for key, value in sorted(params.items()))
            self.parameters.setPlainText(text)
            self.start.setValue(term['range_min'])
            self.stop.setValue(term['range_max'])

    @guarded
    def plot(self):
        term = self.terms.currentData()
        if not term:
            raise ValueError('Сначала импортируйте определения оценок')
        self.invalidate()
        self.result = self.database.calculate(term['id'], self.start.value(), self.stop.value(),
                                              self.count.value(), self.features.isChecked())
        axes = self.figure.add_subplot(111)
        x, y = zip(*self.result['points'])
        axes.plot(x, y, color='#343c45', linewidth=2.2, solid_capstyle='round')
        axes.fill_between(x, y, color='#edf0f3', alpha=0.85)
        axes.set_xlabel('Значение измеряемой величины', color='#73777c', labelpad=14, fontsize=10)
        axes.set_ylabel('Степень принадлежности μ(x)', color='#73777c', labelpad=12, fontsize=10)
        axes.set_ylim(-.025, 1.075)
        axes.set_xlim(self.start.value(), self.stop.value())
        axes.set_axisbelow(True)
        axes.grid(color='#e9ecf0', linewidth=.8)
        axes.tick_params(colors='#73777c', labelsize=9, length=0, pad=8)
        for side in ('top', 'right'):
            axes.spines[side].set_visible(False)
        for side in ('left', 'bottom'):
            axes.spines[side].set_color('#e1e5e9')
        self.figure.tight_layout(pad=2)
        self.empty_state.hide()
        self.canvas.show()
        self.toolbar.show()
        self.graph_caption.setText(self.result['variable_name']+'  /  '+self.result['term_name'])
        self.point_badge.setText(f'{len(x):,} точек'.replace(',', ' '))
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
                f'У {len(proposals)} табличных оценок mu вне [0,1]. Применить (mu−min)/(max−min)?\n'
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
    app.setApplicationName('DataManager')
    app.setApplicationDisplayName('Data Manager')
    app.setWindowIcon(QIcon(str(Path(__file__).parent / 'assets' / 'icon.png')))
    if getattr(sys, 'frozen', False):
        from data_manager.startup import start_desktop
        apply_theme(app)
        if not start_desktop(app, MainWindow):
            return
    else:
        window = MainWindow(Database(os.environ.get('DATABASE_URL') or saved_dsn()))
        window.show()
    sys.exit(app.exec_())
