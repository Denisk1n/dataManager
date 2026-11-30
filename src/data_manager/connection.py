import os
import shutil

import psycopg2
from psycopg2.extensions import make_dsn, parse_dsn
from PyQt5.QtCore import QProcess, QSettings, QTimer
from PyQt5.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel,
                            QLineEdit, QPushButton, QSpinBox, QVBoxLayout)

from data_manager.database import Database


def connection_settings():
    return QSettings('DataManager', 'DataManager')


def saved_dsn(settings=None):
    settings = settings if settings is not None else connection_settings()
    return make_dsn(host=settings.value('database/host', 'localhost'),
                    port=str(settings.value('database/port', 55432)),
                    dbname=settings.value('database/dbname', 'fuzzy_manager'),
                    user=settings.value('database/user', 'postgres'))


class ConnectionDialog(QDialog):
    def __init__(self, dsn, parent=None, settings=None):
        super().__init__(parent)
        self.settings = settings if settings is not None else connection_settings()
        self.dsn = dsn
        self.setWindowTitle('Подключение к базе данных')
        self.setMinimumWidth(470)
        layout = QVBoxLayout(self)
        hint = QLabel('Укажите базу PostgreSQL или запустите подготовленную локальную базу.\nПароль используется только в текущем сеансе и не сохраняется.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        form = QFormLayout()
        values = parse_dsn(dsn)
        self.fields = {}
        for key, title, default in [('host', 'Сервер', 'localhost'), ('dbname', 'База данных', 'fuzzy_manager'),
                                    ('user', 'Пользователь', 'postgres'), ('password', 'Пароль', '')]:
            field = QLineEdit(values.get(key, default))
            if key == 'password':
                field.setEchoMode(QLineEdit.Password)
            self.fields[key] = field
            form.addRow(title, field)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(values.get('port', 5432)))
        form.addRow('Порт', self.port)
        layout.addLayout(form)
        self.local = QPushButton('Запустить локальную базу')
        self.local.clicked.connect(self.start_local)
        layout.addWidget(self.local)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.connect_button = self.buttons.addButton('Подключиться', QDialogButtonBox.AcceptRole)
        self.buttons.accepted.connect(self.check_connection)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.process = QProcess(self)
        self.process.finished.connect(self.process_finished)
        self.process.errorOccurred.connect(self.process_error)
        self.retry = QTimer(self)
        self.retry.setInterval(2000)
        self.retry.timeout.connect(self.try_docker)
        self.attempts = 0
        self.stage = ''
        self.docker = shutil.which('docker') or next((p for p in (
            '/usr/local/bin/docker', '/Applications/Docker.app/Contents/Resources/bin/docker') if os.path.isfile(p)), '')

    def check_connection(self):
        values = {key: field.text().strip() if key != 'password' else field.text()
                  for key, field in self.fields.items()}
        values['port'] = str(self.port.value())
        if not all(values[key] for key in ('host', 'dbname', 'user')):
            self.status.setText('Заполните сервер, базу данных и пользователя.')
            return
        # Preserve connection options such as sslmode from a supplied DATABASE_URL.
        candidate = make_dsn(self.dsn, **values)
        self.connect_button.setEnabled(False)
        try:
            with Database(candidate).connect() as connection, connection.cursor() as cursor:
                cursor.execute('SELECT 1 FROM fuzzy_terms LIMIT 1')
        except psycopg2.OperationalError:
            self.status.setText('База недоступна. Проверьте сервер, порт, пользователя и пароль. Для локальной базы нажмите кнопку запуска.')
        except psycopg2.Error:
            self.status.setText('Соединение установлено, но таблица оценок недоступна. Проверьте SQL-схему и права пользователя.')
        else:
            for key in ('host', 'port', 'dbname', 'user'):
                self.settings.setValue('database/'+key, values[key])
            self.settings.sync()
            if self.settings.status() != QSettings.NoError:
                self.status.setText('Не удалось сохранить настройки подключения.')
                return
            self.dsn = candidate
            self.accept()
        finally:
            self.connect_button.setEnabled(True)

    def start_local(self):
        if not self.docker:
            self.status.setText('Docker Desktop не найден. Установите его или укажите работающую PostgreSQL.')
            return
        self.local.setEnabled(False)
        self.attempts = 0
        self.status.setText('Запускаем Docker Desktop и подготовленную базу…')
        if os.path.isdir('/Applications/Docker.app'):
            QProcess.startDetached('/usr/bin/open', ['-a', 'Docker'])
        self.retry.start()
        self.try_docker()

    def try_docker(self):
        self.attempts += 1
        if self.attempts > 45:
            self.stop_retry('Docker не ответил за 90 секунд. Откройте Docker Desktop и повторите запуск.')
            self.stage = ''
            self.process.kill()
            return
        if self.process.state() != QProcess.NotRunning:
            return
        self.stage = 'info'
        self.process.start(self.docker, ['info', '--format', '{{.ServerVersion}}'])

    def process_finished(self, code, exit_status):
        output = bytes(self.process.readAllStandardError()).decode(errors='replace')
        self.process.readAllStandardOutput()
        if self.stage == 'info':
            if code == 0:
                self.stage = 'start'
                self.process.start(self.docker, ['start', 'kursach-postgres-test'])
        elif self.stage == 'start':
            if code != 0:
                self.stop_retry('Не удалось запустить контейнер kursach-postgres-test. Проверьте его наличие в Docker Desktop.\n'+output[:500])
            else:
                self.stage = 'ready'
                self.retry.stop()
                for key, value in dict(host='localhost', dbname='fuzzy_manager', user='postgres', password='').items():
                    self.fields[key].setText(value)
                self.port.setValue(55432)
                self.local.setEnabled(True)
                self.status.setText('Локальная база запущена. Нажмите «Подключиться».')

    def process_error(self, error):
        self.stop_retry('Не удалось выполнить команду Docker. Проверьте установку Docker Desktop.')

    def stop_retry(self, message):
        self.retry.stop()
        self.local.setEnabled(True)
        self.status.setText(message)

    def done(self, result):
        self.retry.stop()
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(1000)
        super().done(result)
