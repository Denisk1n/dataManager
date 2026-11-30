import csv
import json

from data_manager.files import read_definitions, write_points, normalization_candidates


def test_examples_match():
    assert read_definitions('examples/temperature.csv') == read_definitions('examples/temperature.json')


def test_exports_match(tmp_path):
    result = dict(variable_name='Температура', term_name='Тепло', type='triangular', points=[[.1, 0], [.432, 1], [.9, 0]])
    csv_file, json_file = tmp_path/'points.csv', tmp_path/'points.json'
    write_points(csv_file, result)
    write_points(json_file, result)
    assert json.loads(json_file.read_text(encoding='utf-8')) == [result]
    with csv_file.open() as stream:
        points = [[float(r['x']), float(r['mu'])] for r in csv.DictReader(stream)]
    assert points == result['points']


def test_normalization_requires_explicit_application():
    records = [{'type': 'tabular', 'params': {'points': [[0, -2], [1, 2]]}}]
    assert normalization_candidates(records) == [(0, [[0, 0], [1, 1]])]
    assert records[0]['params']['points'][0][1] == -2
