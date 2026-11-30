import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import psycopg2
from psycopg2.extensions import parse_dsn
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import QApplication, QDialog

from data_manager.connection import ConnectionDialog, saved_dsn


def test_connection_preferences_do_not_store_password(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path/'connection.ini'), QSettings.IniFormat)
    dialog = ConnectionDialog('host=localhost port=55432 dbname=fuzzy_manager user=postgres sslmode=require', settings=settings)
    dialog.fields['password'].setText('test-session-only')
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, *args): pass
    class Connection(Cursor):
        def cursor(self): return Cursor()
    monkeypatch.setattr('data_manager.connection.Database.connect', lambda self: Connection())
    dialog.check_connection()
    assert dialog.result() == QDialog.Accepted
    assert parse_dsn(dialog.dsn)['password'] == 'test-session-only'
    assert parse_dsn(dialog.dsn)['sslmode'] == 'require'
    assert 'password' not in parse_dsn(saved_dsn(settings))
    assert 'test-session-only' not in (tmp_path/'connection.ini').read_text()
    assert parse_dsn(saved_dsn(settings))['port'] == '55432'
    dialog.close()


def test_connection_failure_keeps_dialog_open(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path/'connection.ini'), QSettings.IniFormat)
    dialog = ConnectionDialog('host=localhost port=55432 user=postgres dbname=fuzzy_manager', settings=settings)
    def fail(self):
        raise psycopg2.OperationalError('secret diagnostic')
    monkeypatch.setattr('data_manager.connection.Database.connect', fail)
    dialog.check_connection()
    assert dialog.result() != QDialog.Accepted
    assert 'База недоступна' in dialog.status.text()
    assert 'secret diagnostic' not in dialog.status.text()
    assert not settings.allKeys()
    assert dialog.connect_button.isEnabled()
    dialog.close()


def test_database_choice_local_and_cancel(monkeypatch):
    from data_manager.connection import DatabaseChoice, choose_database
    app = QApplication.instance() or QApplication([])
    def local(self):
        self.select('local')
        return QDialog.Accepted
    monkeypatch.setattr(DatabaseChoice, 'exec_', local)
    assert choose_database() == ('local', None)
    monkeypatch.setattr(DatabaseChoice, 'exec_', lambda self: QDialog.Rejected)
    assert choose_database() is None


def test_remote_choice_returns_to_selection_on_cancel(monkeypatch):
    from data_manager.connection import DatabaseChoice, choose_database
    app = QApplication.instance() or QApplication([])
    modes = iter(['remote', 'local'])
    def select(self):
        self.select(next(modes))
        return QDialog.Accepted
    monkeypatch.setattr(DatabaseChoice, 'exec_', select)
    monkeypatch.setattr(ConnectionDialog, 'exec_', lambda self: QDialog.Rejected)
    assert choose_database() == ('local', None)


def test_remote_start_does_not_launch_embedded_server(tmp_path, monkeypatch):
    import sys
    from PyQt5.QtWidgets import QWidget
    from data_manager import startup
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(sys, '_MEIPASS', str(tmp_path), raising=False)
    monkeypatch.setattr(startup.QStandardPaths, 'writableLocation', lambda location: str(tmp_path))
    dsn = 'host=db.example.test dbname=fuzzy_manager user=demo sslmode=require'
    monkeypatch.setattr(startup, 'choose_database', lambda: ('remote', dsn))
    def unexpected_server(*args):
        raise AssertionError('Remote mode must not start embedded PostgreSQL')
    monkeypatch.setattr(startup, 'EmbeddedPostgres', unexpected_server)
    class Window(QWidget):
        def __init__(self, database):
            super().__init__()
            self.database = database
    try:
        assert startup.start_desktop(app, Window)
        assert app.window.database.dsn == dsn
        assert app.window.isVisible()
    finally:
        app.window.close()
        app.aboutToQuit.disconnect(app.instance_lock.unlock)
        app.instance_lock.unlock()
