import os
import json
from pathlib import Path

import psycopg2
import pytest

from data_manager.database import Database

pytestmark = pytest.mark.skipif(not os.environ.get('DATABASE_URL'), reason='DATABASE_URL not set')


@pytest.fixture
def db():
    return Database()


def scalar(db, sql, args=()):
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()[0]


@pytest.mark.parametrize('kind,params,x,expected', [
    ('triangular', {'a': 14, 'b': 22, 'c': 30}, 22, 1),
    ('triangular', {'a': 14, 'b': 22, 'c': 30}, 18, .5),
    ('triangular', {'a': 14, 'b': 22, 'c': 30}, 0, 0),
    ('triangular', {'a': 0, 'b': 0, 'c': 10}, 0, 1),
    ('triangular', {'a': 0, 'b': 10, 'c': 10}, 10, 1),
    ('trapezoidal', {'a': 0, 'b': 0, 'c': 10, 'd': 10}, 10, 1),
    ('trapezoidal', {'a': 0, 'b': 2, 'c': 4, 'd': 6}, 5, .5),
    ('gaussian', {'center': 3, 'sigma': 2}, 3, 1),
    ('gaussian', {'center': 3, 'sigma': 2}, 5, .6065306597126334),
    ('tabular', {'points': [[0, .2], [10, .8]]}, 5, .5),
    ('tabular', {'points': [[0, .2], [10, .8]]}, -3, .2),
    ('tabular', {'points': [[0, .2], [10, .8]]}, 20, .8),
])
def test_membership(db, kind, params, x, expected):
    assert scalar(db, 'SELECT membership(%s,%s::jsonb,%s)', (kind, json.dumps(params), x)) == pytest.approx(expected)


@pytest.mark.parametrize('kind,params', [
    ('gaussian', {'center': 0, 'sigma': 0}),
    ('gaussian', {'center': 0, 'sigma': -1}),
    ('triangular', {'a': 1, 'b': 0, 'c': 2}),
    ('triangular', {'a': 1, 'b': 1, 'c': 1}),
    ('triangular', {'a': 'NaN', 'b': 1, 'c': 2}),
    ('tabular', {'points': [[1, 0], [1, 1]]}),
    ('tabular', {'points': [[0, 0], [1, 2]]}),
])
def test_invalid_params(db, kind, params):
    with pytest.raises(psycopg2.Error):
        scalar(db, 'SELECT validate_params(%s,%s::jsonb)', (kind, json.dumps(params)))


def test_demo_and_import(db):
    records = json.loads(Path('examples/mixed.json').read_text(encoding='utf-8'))
    accepted, errors = db.import_records(records, 'test mixed')
    assert accepted == 1 and len(errors) == 1 and errors[0][0] == 2
    term = next(t for t in db.terms() if t['name'] == 'Тепло')
    result = db.calculate(term['id'], 0, 40, 41, True)
    assert len(result['points']) == 41
    assert [22, 1] in result['points']
    assert result['points'][0] == [0, 0] and result['points'][-1] == [40, 0]


def test_narrow_peak(db):
    record = dict(variable_name='Test narrow', range_min=0, range_max=1, term_name='Peak',
                  type='triangular', params={'a': .431, 'b': .432, 'c': .433})
    db.import_records([record], 'narrow peak')
    term = next(t for t in db.terms() if t['variable_name'] == 'Test narrow')
    points = db.calculate(term['id'], .1, .9, 4, True)['points']
    assert [.432, 1] in points and len(points) == 7
    assert points[0][0] == .1 and points[-1][0] == .9
    assert len(db.calculate(term['id'], .1, .9, 4, False)['points']) == 4
    for lo, hi, n in [(0, 1, 1), (1, 0, 10), (0, 1, 100001)]:
        with pytest.raises(psycopg2.Error):
            db.calculate(term['id'], lo, hi, n, True)


def test_technical_failure_rolls_back(db):
    before = scalar(db, 'SELECT count(*) FROM import_batches')
    record = json.loads(Path('examples/temperature.json').read_text(encoding='utf-8'))[0]
    with pytest.raises(TypeError):
        db.import_records([record, object()], 'rollback test')
    assert scalar(db, 'SELECT count(*) FROM import_batches') == before


def test_sql_export_scripts(db):
    import csv
    import io
    import subprocess
    term = next(t for t in db.terms() if t['name'] == 'Тепло')
    base = ['psql', os.environ['DATABASE_URL'], '-X', '-v', f"term_id={term['id']}",
            '-v', 'start=0.1', '-v', 'stop=39.9', '-v', 'n=7', '-v', 'features=true', '-f']
    csv_text = subprocess.check_output(base+['sql/export_csv.sql'], text=True)
    json_text = subprocess.check_output(base+['sql/export_json.sql'], text=True)
    points = [[float(row['x']), float(row['mu'])] for row in csv.DictReader(io.StringIO(csv_text))]
    assert json.loads(json_text)[0]['points'] == points
    assert [22, 1] in points
    assert points == db.calculate(term['id'], .1, 39.9, 7, True)['points']


def test_application_role(db):
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT EXISTS(SELECT FROM pg_roles WHERE rolname='fuzzy_app')")
        if not cur.fetchone()[0]:
            pytest.skip('Optional role script not installed')
        cur.execute('SET LOCAL ROLE fuzzy_app')
        cur.execute("INSERT INTO import_batches(source) VALUES('role test') RETURNING id")
        batch = cur.fetchone()[0]
        record = json.loads(Path('examples/temperature.json').read_text(encoding='utf-8'))[0]
        cur.execute('SELECT import_record(%s,1,%s::jsonb)', (batch, json.dumps(record)))
        assert cur.fetchone()[0] is None
        cur.execute('SELECT count(*) FROM operation_log')
        assert cur.fetchone()[0] > 0
        conn.rollback()
