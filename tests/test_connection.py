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
