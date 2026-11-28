"""Definition readers and point exports."""
import csv
import json
import math
from pathlib import Path

COLUMNS = ['variable_name', 'range_min', 'range_max', 'term_name', 'type', 'params']


def read_definitions(path, encoding='utf-8-sig', delimiter=',', decimal='.', mapping=None):
    path = Path(path)
    with path.open(encoding=encoding, newline='') as stream:
        if path.suffix.lower() == '.json':
            records = json.load(stream)
            if not isinstance(records, list):
                raise ValueError('JSON должен содержать массив записей')
            return records
        reader = csv.DictReader(stream, delimiter=delimiter)
        mapping = mapping or {key: key for key in COLUMNS}
        if not reader.fieldnames or not set(mapping.values()).issubset(reader.fieldnames):
            raise ValueError('Не найдены обязательные столбцы CSV')
        records = []
        for row in reader:
            record = {key: row.get(source) for key, source in mapping.items()}
            # Malformed rows remain import records and are rejected by the database.
            for key in ('range_min', 'range_max'):
                try:
                    record[key] = float(record[key].replace(decimal, '.'))
                    if not math.isfinite(record[key]):
                        record[key] = None
                except (ValueError, TypeError, AttributeError):
                    record[key] = None
            try:
                record['params'] = json.loads(record['params'])
            except (ValueError, TypeError):
                record['params'] = None
            records.append(record)
        return records


def write_points(path, result):
    path = Path(path)
    with path.open('w', encoding='utf-8', newline='') as stream:
        if path.suffix.lower() == '.json':
            json.dump([result], stream, ensure_ascii=False, allow_nan=False, indent=2)
        elif path.suffix.lower() == '.csv':
            writer = csv.writer(stream)
            writer.writerow(['variable_name', 'term_name', 'type', 'x', 'mu'])
            for x, mu in result['points']:
                writer.writerow([result['variable_name'], result['term_name'], result['type'], x, mu])
        else:
            raise ValueError('Выберите расширение .csv или .json')


def normalization_candidates(records):
    """Return explicit min-max normalization proposals without changing input."""
    proposals = []
    for index, record in enumerate(records):
        if not isinstance(record, dict) or record.get('type') != 'tabular':
            continue
        params = record.get('params')
        points = params.get('points') if isinstance(params, dict) else None
        if not isinstance(points, list) or len(points) < 2:
            continue
        if any(not isinstance(p, list) or len(p) != 2 or
               any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) for v in p)
               for p in points):
            continue
        low, high = min(p[1] for p in points), max(p[1] for p in points)
        if (low < 0 or high > 1) and high > low:
            proposals.append((index, [[x, (y-low)/(high-low)] for x, y in points]))
    return proposals
