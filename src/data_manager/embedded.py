"""Private PostgreSQL runtime shipped with the macOS application."""
import hashlib
import os
from pathlib import Path
import subprocess

import psycopg2
from psycopg2.extensions import make_dsn


class EmbeddedPostgres:
    def __init__(self, runtime, storage, schema):
        self.runtime = Path(runtime)
        self.storage = Path(storage)
        self.schema = Path(schema)
        self.data = self.storage / 'postgres17'
        digest = hashlib.sha256(str(self.storage.resolve()).encode()).hexdigest()[:12]
        self.socket = Path('/tmp') / f'dm-pg-{os.getuid()}-{digest}'
        self.port = 55439
        self.started = False
        self.dsn = make_dsn(host=str(self.socket), port=str(self.port), user='data_manager', dbname='fuzzy_manager')

    def command(self, name, *args, timeout=40):
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(('PG', 'DYLD_'))}
        env['LC_ALL'] = 'C'
        try:
            result = subprocess.run([str(self.runtime/'bin'/name), *map(str, args)],
                                    capture_output=True, text=True, timeout=timeout, env=env)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(f'Не удалось выполнить {name}. Подробности: {self.storage / "server.log"}') from error
        if result.returncode:
            raise RuntimeError(f'Ошибка встроенной PostgreSQL ({name}): {result.stderr.strip()[-1500:]}')
        return result.stdout

    def start(self):
        if not (self.runtime/'bin'/'postgres').is_file():
            raise RuntimeError('В сборке отсутствует встроенная PostgreSQL. Пересоберите приложение.')
        self.storage.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.storage.chmod(0o700)
        if self.socket.is_symlink() or (self.socket.exists() and self.socket.stat().st_uid != os.getuid()):
            raise RuntimeError('Каталог подключения к базе принадлежит другому пользователю.')
        self.socket.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.socket.chmod(0o700)
        if not (self.data/'PG_VERSION').exists():
            if self.data.exists() and any(self.data.iterdir()):
                raise RuntimeError('Незавершённое создание базы. Сохраните каталог postgres17 перед восстановлением.')
            self.command('initdb', '-D', self.data, '-U', 'data_manager', '--encoding=UTF8',
                         '--no-locale', '--auth-local=trust', '--auth-host=reject')
            with (self.data/'postgresql.conf').open('a') as stream:
                stream.write(f"\nlisten_addresses = ''\nport = {self.port}\nunix_socket_directories = '{self.socket}'\nunix_socket_permissions = 0700\n")
        if (self.data/'PG_VERSION').read_text().strip() != '17':
            raise RuntimeError('Версия локальной базы не соответствует PostgreSQL 17. Данные не изменены.')
        # pg_ctl status verifies the PID and server command rather than trusting a stale PID file.
        status = subprocess.run([str(self.runtime/'bin'/'pg_ctl'), '-D', str(self.data), 'status'],
                                capture_output=True, timeout=10)
        if status.returncode == 3:
            self.command('pg_ctl', '-D', self.data, '-l', self.storage/'server.log', '-w', '-t', '20', 'start')
        elif status.returncode != 0:
            raise RuntimeError('Не удалось проверить состояние встроенной PostgreSQL.')
        self.started = True
        try:
            admin_dsn = make_dsn(self.dsn, dbname='postgres')
            connection = psycopg2.connect(admin_dsn, connect_timeout=5)
            try:
                connection.autocommit = True
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1 FROM pg_database WHERE datname='fuzzy_manager'")
                    if cursor.fetchone() is None:
                        cursor.execute('CREATE DATABASE fuzzy_manager')
            finally:
                connection.close()
            self.migrate()
        except Exception:
            self.stop()
            raise
        return self.dsn

    def migrate(self):
        connection = psycopg2.connect(self.dsn, connect_timeout=5)
        try:
            connection.autocommit = True
            with connection.cursor() as cursor:
                cursor.execute('CREATE TABLE IF NOT EXISTS app_migrations (name text PRIMARY KEY, checksum text NOT NULL)')
                for name in ('001_schema.sql', '002_functions.sql', '003_import.sql', '004_demo.sql'):
                    sql = (self.schema/name).read_text(encoding='utf-8')
                    checksum = hashlib.sha256(sql.encode()).hexdigest()
                    cursor.execute('SELECT checksum FROM app_migrations WHERE name=%s', (name,))
                    previous = cursor.fetchone()
                    if previous and previous[0] == checksum:
                        continue
                    cursor.execute(sql)
                    cursor.execute('INSERT INTO app_migrations(name,checksum) VALUES(%s,%s) '
                                   'ON CONFLICT(name) DO UPDATE SET checksum=excluded.checksum', (name, checksum))
        finally:
            connection.close()

    def stop(self):
        if self.started:
            self.command('pg_ctl', '-D', self.data, '-m', 'fast', '-w', '-t', '15', 'stop', timeout=20)
            self.started = False
