import os
from contextlib import contextmanager

import psycopg2
from psycopg2.extras import Json, RealDictCursor


class Database:
    def __init__(self, dsn=None):
        self.dsn = dsn or os.environ.get('DATABASE_URL', 'postgresql://localhost:5432/fuzzy_manager')

    @contextmanager
    def connect(self):
        connection = psycopg2.connect(self.dsn, connect_timeout=5)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def terms(self):
        with self.connect() as connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute('''SELECT t.*,v.name AS variable_name,v.range_min,v.range_max
                    FROM fuzzy_terms t JOIN linguistic_variables v ON v.id=t.variable_id
                    ORDER BY v.name,t.name''')
                return [dict(row) for row in cursor.fetchall()]

    def import_records(self, records, source):
        errors = []
        with self.connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute('INSERT INTO import_batches(source) VALUES (%s) RETURNING id', (source,))
                batch = cursor.fetchone()[0]
                for number, record in enumerate(records, 1):
                    cursor.execute('SELECT import_record(%s,%s,%s)', (batch, number, Json(record)))
                    reason = cursor.fetchone()[0]
                    if reason:
                        errors.append((number, reason))
        return len(records)-len(errors), errors

    def calculate(self, term_id, start, stop, count, features):
        with self.connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute('SELECT export_term(%s,%s,%s,%s,%s)',
                               (term_id, start, stop, count, features))
                result = cursor.fetchone()[0]
                if result is None:
                    raise ValueError('Оценка не найдена. Обновите список.')
                return result

    def logs(self):
        with self.connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute('''SELECT b.created_at,b.source,r.record_number,r.accepted,r.error
                    FROM import_records r JOIN import_batches b ON b.id=r.batch_id
                    ORDER BY b.id DESC,r.record_number LIMIT 300''')
                imports = cursor.fetchall()
                cursor.execute('SELECT created_at,actor,operation,details FROM operation_log ORDER BY id DESC LIMIT 100')
                return imports, cursor.fetchall()
