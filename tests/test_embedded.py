import os
from pathlib import Path

import psycopg2
import pytest

from data_manager.database import Database
from data_manager.embedded import EmbeddedPostgres


@pytest.mark.skipif(not os.environ.get('BUNDLED_POSTGRES_RUNTIME'), reason='PostgreSQL macOS runtime not supplied')
def test_embedded_database_lifecycle(tmp_path):
    server = EmbeddedPostgres(os.environ['BUNDLED_POSTGRES_RUNTIME'], tmp_path/'data', Path('sql'))
    try:
        dsn = server.start()
        db = Database(dsn)
        term = next(t for t in db.terms() if t['name'] == 'Тепло')
        assert [22, 1] in db.calculate(term['id'], 0, 40, 41, True)['points']
        terms = db.terms()
        for variable, names in (
            ('Температура', {'Холодно', 'Тепло', 'Жарко'}),
            ('Скорость автомобиля', {'Низкая', 'Средняя', 'Высокая'}),
            ('Возраст человека', {'Молодой', 'Средний', 'Пожилой'}),
        ):
            selected = [t for t in terms if t['variable_name'] == variable]
            assert {t['name'] for t in selected} == names
            assert {t['type'] for t in selected} == {'triangular', 'trapezoidal', 'gaussian'}
        assert not any(t['variable_name'] == 'Проверка импорта 30' for t in terms)
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute('SHOW listen_addresses')
            assert cur.fetchone()[0] == ('127.0.0.1' if os.name == 'nt' else '')
            cur.execute('SELECT version()')
            assert cur.fetchone()[0].startswith('PostgreSQL 17.')
        record = dict(variable_name='Persistent data', range_min=0, range_max=10,
                      term_name='Peak', type='triangular', params={'a': 0, 'b': 5, 'c': 10})
        assert db.import_records([record], 'embedded test') == (1, [])
        if os.name == 'nt':
            from psycopg2.extensions import make_dsn
            with pytest.raises(psycopg2.OperationalError):
                psycopg2.connect(make_dsn(dsn, password='incorrect-test-password'), connect_timeout=2)
            assert not (server.storage/'init-password.tmp').exists()
        server.stop()
        with pytest.raises(psycopg2.OperationalError):
            with db.connect():
                pass
        server.start()
        assert any(t['name'] == 'Peak' for t in db.terms())
        if os.name != 'nt':
            assert oct(server.socket.stat().st_mode & 0o777) == '0o700'
    finally:
        server.stop()


def test_missing_runtime_preserves_existing_data(tmp_path):
    storage = tmp_path/'data'
    storage.mkdir()
    marker = storage/'keep.txt'
    marker.write_text('existing data')
    server = EmbeddedPostgres(tmp_path/'missing-runtime', storage, 'sql')
    with pytest.raises(RuntimeError, match='отсутствует'):
        server.start()
    assert marker.read_text() == 'existing data'


def test_incompatible_cluster_is_not_reinitialized(tmp_path):
    runtime = tmp_path/'runtime'
    (runtime/'bin').mkdir(parents=True)
    (runtime/'bin'/('postgres.exe' if os.name == 'nt' else 'postgres')).touch()
    storage = tmp_path/'storage'
    data = storage/'postgres17'
    data.mkdir(parents=True)
    (data/'PG_VERSION').write_text('18')
    server = EmbeddedPostgres(runtime, storage, 'sql')
    with pytest.raises(RuntimeError, match='Данные не изменены'):
        server.start()
    assert (data/'PG_VERSION').read_text() == '18'


@pytest.mark.skipif(not os.environ.get('BUNDLED_POSTGRES_RUNTIME'), reason='PostgreSQL runtime not supplied')
def test_starter_assessment_upgrade(tmp_path):
    server = EmbeddedPostgres(os.environ['BUNDLED_POSTGRES_RUNTIME'], tmp_path/'data', Path('sql'))
    try:
        db = Database(server.start())
        records = [dict(variable_name='Температура', range_min=0, range_max=40,
                        term_name=name, type='tabular', params={'points': [[0, 0], [40, 1]]})
                   for name in ('Тепло — 1000 точек', 'Своя оценка')]
        assert db.import_records(records, 'upgrade test') == (2, [])
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("UPDATE fuzzy_terms SET type='trapezoidal', "
                        "params='{}'::jsonb || '{\"a\":0,\"b\":20,\"c\":50,\"d\":100}'::jsonb "
                        "WHERE name IN ('Высокая','Пожилой')")
            cur.execute("DELETE FROM app_migrations WHERE name='007_starter_assessments.sql'")
        server.migrate()
        server.migrate()
        terms = db.terms()
        assert not any(t['name'] == 'Тепло — 1000 точек' for t in terms)
        assert any(t['name'] == 'Своя оценка' for t in terms)
        for variable in ('Температура', 'Скорость автомобиля', 'Возраст человека'):
            selected = [t for t in terms if t['variable_name'] == variable and t['name'] != 'Своя оценка']
            assert len(selected) == 3
            assert {t['type'] for t in selected} == {'triangular', 'trapezoidal', 'gaussian'}
    finally:
        server.stop()
