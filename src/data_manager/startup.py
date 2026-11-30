import sys
from pathlib import Path

from PyQt5.QtCore import QLockFile, QStandardPaths, QThread, pyqtSignal
from PyQt5.QtWidgets import QMessageBox, QProgressDialog

from data_manager.connection import choose_database
from data_manager.database import Database
from data_manager.embedded import EmbeddedPostgres


class DatabaseStartup(QThread):
    ready = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, server):
        super().__init__()
        self.server = server

    def run(self):
        try:
            self.ready.emit(self.server.start())
        except Exception as error:
            self.failed.emit(str(error))


def start_desktop(app, window_class):
    resources = Path(sys._MEIPASS) / 'data_manager'
    storage = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / 'database'
    storage.mkdir(parents=True, exist_ok=True)
    app.instance_lock = QLockFile(str(storage/'application.lock'))
    app.instance_lock.setStaleLockTime(0)
    if not app.instance_lock.tryLock(0):
        QMessageBox.information(None, 'Data Manager', 'Приложение уже открыто. Переключитесь на его окно.')
        return False
    selection = choose_database()
    if selection is None:
        app.instance_lock.unlock()
        return False
    mode, dsn = selection
    if mode == 'remote':
        app.aboutToQuit.connect(app.instance_lock.unlock)
        app.window = window_class(Database(dsn))
        app.window.show()
        return True
    app.server = EmbeddedPostgres(resources/'postgres', storage, resources/'sql')
    app.setQuitOnLastWindowClosed(False)
    app.progress = QProgressDialog('Подготавливаем локальную базу данных…', None, 0, 0)
    app.progress.setWindowTitle('Data Manager')
    app.progress.setMinimumDuration(0)
    app.progress.setValue(0)
    app.progress.show()
    app.worker = DatabaseStartup(app.server)

    def ready(dsn):
        app.window = window_class(Database(dsn), embedded=True)
        app.window.show()
        app.progress.close()
        app.setQuitOnLastWindowClosed(True)

    def failed(message):
        app.progress.close()
        QMessageBox.critical(None, 'Не удалось открыть локальную базу', message)
        app.quit()

    def shutdown():
        try:
            app.server.stop()
        except Exception as error:
            QMessageBox.critical(None, 'Завершение работы базы', str(error))
        finally:
            app.instance_lock.unlock()

    app.worker.ready.connect(ready)
    app.worker.failed.connect(failed)
    app.aboutToQuit.connect(shutdown)
    app.worker.start()
    return True
