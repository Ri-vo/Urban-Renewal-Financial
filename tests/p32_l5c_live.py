"""Isolated, rolled-back PostgreSQL integrity and Finance lock verification.

SOURCE_GEO_POSTGRES_DSN must identify an authorized writer. No provider calls.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb

from services.market_intelligence import repository
from services.review_ui import source_geo_postgres
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.source_geo.ingest import file_hash
from services.source_geo.ingest_l5a import insert_packet
from tests.test_p32_adoption import contract


class TimedLock:
    def __init__(self, lock):
        self.lock = lock
        self.depth = 0
        self.hold_ms = []

    def __enter__(self):
        self.lock.acquire()
        if self.depth == 0:
            self.started = perf_counter()
        self.depth += 1
        return self

    def __exit__(self, *args):
        self.depth -= 1
        if self.depth == 0:
            self.hold_ms.append((perf_counter() - self.started) * 1000)
        self.lock.release()


def main():
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN is required')
    representative = os.environ.get('P32_REPRESENTATIVE_SNAPSHOT')
    if not representative:
        raise SystemExit('P32_REPRESENTATIVE_SNAPSHOT is required')
    monkey = pytest.MonkeyPatch()
    results = {}
    with tempfile.TemporaryDirectory() as directory, psycopg.connect(dsn) as db:
        try:
            assert db.execute('SELECT current_database()').fetchone() == ('source_geo',)
            source = 'p32:test-only:integrity:' + uuid4().hex
            c = contract.__wrapped__(monkey, Path(directory))
            document = json.loads(Path(representative).read_bytes())
            document['sites']['sample'] = json.loads(c.snapshot.read_bytes())['sites']['sample']
            test_packet = Path(directory) / 'representative-test-only.json'
            test_packet.write_text(json.dumps(document, ensure_ascii=False), encoding='utf8')
            sha = file_hash(test_packet)
            sid = f'{source}:{sha}'
            with db.cursor() as cur:
                insert_packet(cur, (source, sha), test_packet)
                insert_packet(cur, (source, sha), test_packet)
                cur.execute("UPDATE evidence.source_records SET payload=%s WHERE snapshot_id=%s AND record_key='document'",
                            (Jsonb({'text': 'corrupted test packet'}), sid))
                try:
                    insert_packet(cur, (source, sha), test_packet)
                except ValueError:
                    results['conflicting_registration_rejected'] = True
                else:
                    raise AssertionError('conflicting packet accepted')

            @contextmanager
            def live_connection():
                yield db

            @contextmanager
            def failed_connection():
                try:
                    with psycopg.connect(host='127.0.0.1', port=1, dbname='source_geo',
                                         user='unavailable', connect_timeout=1) as unavailable:
                        yield unavailable
                except psycopg.Error:
                    raise InventoryUnavailable('source_geo_unavailable') from None

            monkey.setattr(repository, 'SOURCE_ID', source)
            monkey.setattr(source_geo_postgres, 'connection', live_connection)
            monkey.setenv('URF_SOURCE_GEO_MODE', 'postgres')
            monkey.setenv('URF_SOURCE_GEO_POSTGRES_DSN', 'isolated-live-test')
            monkey.setenv('URF_P32_SNAPSHOT_SHA256', sha)
            monkey.delenv('P32_MARKET_SNAPSHOT', raising=False)
            repository._database_snapshot.cache_clear()
            assert repository.get_sites() is None
            results['corrupted_packet_rejected'] = True
            monkey.setenv('URF_P32_SNAPSHOT_SHA256', '0' * 64)
            assert repository.get_sites() is None
            results['missing_edition_rejected'] = True
            monkey.setenv('URF_P32_SNAPSHOT_SHA256', sha)
            with db.cursor() as cur:
                cur.execute("UPDATE evidence.source_records SET payload=%s WHERE snapshot_id=%s AND record_key='document'",
                            (Jsonb({'text': test_packet.read_bytes().decode('utf8')}), sid))
            results['packet_bytes'] = test_packet.stat().st_size
            repository._database_snapshot.cache_clear()
            assert repository.get_sites() is not None
            monkey.setattr(source_geo_postgres, 'connection', failed_connection)
            assert repository.get_sites() is not None
            repository._database_snapshot.cache_clear()
            assert repository.get_sites() is None
            results['warm_available_cold_unavailable_during_failure'] = True
            monkey.setattr(source_geo_postgres, 'connection', live_connection)

            for label in ('cold', 'warm'):
                case = contract.__wrapped__(monkey, Path(directory))
                monkey.delenv('P32_MARKET_SNAPSHOT', raising=False)
                repository._database_snapshot.cache_clear()
                status, preview = case.post('/market-price/preview', case.body)
                assert status == 200 and preview['state'] == 'eligible'
                command = dict(case.body, operation_id='lock-' + label, confirmed=True,
                               confirmation_token=preview['confirmation_token'])
                if label == 'cold':
                    repository._database_snapshot.cache_clear()
                lock = TimedLock(case.store._lock)
                case.store._lock = lock
                start = perf_counter()
                status, _ = case.post('/market-price/apply', command)
                elapsed = (perf_counter() - start) * 1000
                assert status == 200 and len(lock.hold_ms) == 1
                results[label] = {'command_ms': round(elapsed, 2), 'lock_ms': round(lock.hold_ms[0], 2)}
            print(json.dumps(results, sort_keys=True))
        finally:
            db.rollback()  # Test-only packet and corruption never persist.
            repository._database_snapshot.cache_clear()
            monkey.undo()


if __name__ == '__main__':
    main()
