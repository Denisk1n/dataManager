from PyQt5.QtGui import QColor, QPalette


STYLE = """
QWidget { font-family: 'Helvetica Neue', 'Segoe UI', sans-serif; font-size: 13px; color: #242628; }
QMainWindow, QDialog { background: #f3f4f5; }
QWidget#root { background: #f3f4f5; }
QFrame#card { background: white; border: 1px solid #e3e5e7; border-radius: 16px; }
QLabel { background: transparent; }
QLabel#brand { font-size: 24px; font-weight: 700; letter-spacing: -0.7px; }
QLabel#subtitle, QLabel#hint { color: #73777c; }
QLabel#section { font-size: 16px; font-weight: 600; }
QLabel#eyebrow { color: #73777c; font-size: 11px; font-weight: 600; }
QLabel#badge { background: #f0f1f2; color: #555b61; border-radius: 12px; padding: 6px 12px; }
QPushButton { background: white; border: 1px solid #dfe2e5; border-radius: 9px;
    padding: 9px 14px; font-weight: 500; min-height: 18px; }
QPushButton:hover { background: #f1f3f4; border-color: #b9bec4; }
QPushButton:pressed { background: #e6e9ec; }
QPushButton:disabled { color: #a5a9ad; background: #f7f8f9; border-color: #eceef0; }
QPushButton#primary { background: #292d32; color: white; border-color: #292d32; }
QPushButton#primary:hover { background: #434a52; }
QPushButton#primary:pressed { background: #181b1e; }
QComboBox, QDoubleSpinBox, QSpinBox { background: #f8f9fa; border: 1px solid #e0e3e6;
    border-radius: 8px; padding: 8px 10px; min-height: 19px; selection-background-color: #dce0e4; selection-color: #242628; }
QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus, QTextEdit:focus { border-color: #7d8791; }
QComboBox QAbstractItemView { background: white; color: #242628; selection-background-color: #e9ecef;
    selection-color: #242628; border: 1px solid #dfe2e5; padding: 4px; }
QTextEdit { background: #f8f9fa; border: 1px solid #e6e8eb; border-radius: 9px; padding: 10px; }
QCheckBox { spacing: 9px; }
QToolBar { border: none; background: transparent; spacing: 4px; }
QToolButton { border: none; border-radius: 6px; padding: 5px; background: transparent; }
QToolButton:hover { background: #edf0f2; }
QStatusBar { background: #f3f4f5; color: #73777c; border: none; font-size: 12px; }
QStatusBar::item { border: none; }
QSplitter::handle { background: transparent; width: 16px; }
QScrollArea { border: none; background: transparent; }
QTableWidget { background: white; alternate-background-color: #f7f8f9; border: 1px solid #e0e3e6;
    gridline-color: #edf0f2; selection-background-color: #e3e7eb; selection-color: #242628; }
QHeaderView::section { background: #f5f6f7; padding: 8px; border: none; border-bottom: 1px solid #e0e3e6; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: #c8cdd2; border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def apply_theme(app):
    app.setStyle('Fusion')
    palette = QPalette()
    for role, color in ((QPalette.Window, '#f3f4f5'), (QPalette.WindowText, '#242628'),
                        (QPalette.Base, '#ffffff'), (QPalette.AlternateBase, '#f7f8f9'),
                        (QPalette.Text, '#242628'), (QPalette.Button, '#ffffff'),
                        (QPalette.ButtonText, '#242628'), (QPalette.Highlight, '#dce0e4'),
                        (QPalette.HighlightedText, '#242628'), (QPalette.ToolTipBase, '#ffffff'),
                        (QPalette.ToolTipText, '#242628')):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
