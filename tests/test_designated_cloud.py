"""Run only inside the authorized eyefeet environment, after migrate and ingest."""
import json
import os
from pathlib import Path
import unittest

from services.data_adapter.designated import TABLES, collect, save
from services.data_adapter.service import DataService


@unittest.skipUnless(os.getenv('EYEFEET_VERIFY') == '1', 'requires approved cloud verification')
class CloudContract(unittest.TestCase):
    def test_schema_and_persisted_records(self):
        import psycopg
        targets = json.loads(Path(os.environ['DESIGNATED_TARGETS']).read_text())
        with psycopg.connect(os.environ['DATABASE_URL']) as conn:
            try:
                for kind, (table, n, cols) in TABLES.items():
                    self.assertTrue(targets[kind], f'missing {kind} integration target')
                    metadata = conn.execute(
                        'SELECT column_name, data_type, is_nullable FROM information_schema.columns '
                        'WHERE table_schema=current_schema() AND table_name=%s ORDER BY ordinal_position',
                        (table,)).fetchall()
                    dates = {'announcement_date', 'effective_date'}
                    optional = {'announcement_date', 'house_name', 'supply_address'}
                    expected = [(c, 'date' if c in dates else 'timestamp with time zone'
                                 if c == 'retrieved_at' else 'text',
                                 'YES' if c in optional else 'NO') for c in cols]
                    self.assertEqual(metadata, expected)
                    for spec in targets[kind]:
                        rows = collect(kind, spec)
                        for row in rows:
                            stored = DataService().designated_record(conn, kind, row[:n])
                            self.assertIsNotNone(stored)
                            self.assertIsNotNone(stored['retrieved_at'].utcoffset())
                            for column, value in zip(cols, row):
                                if column != 'retrieved_at':
                                    self.assertEqual(stored[column], value, column)
                        save(conn, kind, rows)
                        save(conn, kind, rows)
                        where = ' AND '.join(f'{c}=%s' for c in cols[:n])
                        for row in rows:
                            count = conn.execute(f'SELECT count(*) FROM {table} WHERE {where}',
                                                 row[:n]).fetchone()[0]
                            self.assertEqual(count, 1)
                            self.assertEqual(DataService().designated_record(conn, kind, row[:n]),
                                             dict(zip(cols, row)))
            finally:
                conn.rollback()
