"""Focused mode, failure and snapshot-integrity boundaries for DB-L5."""
from contextlib import contextmanager
import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services.review_ui import source_geo_postgres as pg
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.server import Handler


def test_database_mode_is_explicit_and_rejects_typos(monkeypatch):
    monkeypatch.delenv('URF_SOURCE_GEO_MODE', raising=False)
    assert pg.database_mode()   # 운영 기본값은 PostgreSQL(#247). 파일 모드는 명시한 오프라인 시험에서만 쓴다.
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    assert not pg.database_mode()
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    assert pg.database_mode()
    assert isinstance(Handler.atlas_inventory(None), pg.PostgresParcelInventory)
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgress')
    with pytest.raises(InventoryUnavailable, match='source_geo_invalid_mode'):
        pg.database_mode()


def test_missing_database_configuration_never_falls_back(monkeypatch):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.delenv('URF_SOURCE_GEO_POSTGRES_DSN', raising=False)
    with pytest.raises(InventoryUnavailable, match='source_geo_unconfigured'):
        Handler.atlas_inventory(None).find_parcels(pnus=['1111010100100010000'], limit=1)


def test_connection_errors_do_not_expose_driver_details(monkeypatch):
    import psycopg
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', 'host=example password=secret')
    def fail(*args, **kwargs):
        raise psycopg.OperationalError('password=secret')
    monkeypatch.setattr(psycopg, 'connect', fail)
    with pytest.raises(InventoryUnavailable) as caught:
        with pg.connection():
            pass
    assert str(caught.value) == 'source_geo_unavailable'


def test_editions_must_match_pinned_sources():
    class Result:
        def fetchall(self):
            return [('one', 'wrong')]
    class Database:
        def execute(self, sql, args):
            assert args == (['one'],)
            return Result()
    with pytest.raises(InventoryUnavailable, match='source_geo_edition_mismatch'):
        pg.editions(Database(), 'parcel_editions', {'one': 'right'})


def test_source_geo_pool_reuses_connections_and_bounds_parallel_wait():
    import psycopg

    db = Mock(closed=False, broken=False)
    driver = SimpleNamespace(connect=Mock(return_value=db), OperationalError=psycopg.OperationalError)
    pool = pg.SourceGeoPool(size=1, wait=0.02)
    with ThreadPoolExecutor(max_workers=1) as worker:
        with pool.borrow(driver, 'fixture') as first:
            def busy_checkout():
                with pool.borrow(driver, 'fixture'):
                    pytest.fail('checkout exceeded the connection limit')
            with pytest.raises(InventoryUnavailable, match='source_geo_unavailable'):
                worker.submit(busy_checkout).result(timeout=1)
    for _ in range(19):
        with pool.borrow(driver, 'fixture') as reused:
            assert reused is first
    assert db.rollback.call_count == 20
    driver.connect.assert_called_once_with('fixture', connect_timeout=5, options=pg.READ_OPTIONS)
    for option in ('default_transaction_read_only=on', 'statement_timeout=15000',
                   'lock_timeout=3000', 'idle_in_transaction_session_timeout=20000'):
        assert option in pg.READ_OPTIONS
    pool.close_idle()
    db.close.assert_called_once()


def test_source_geo_pool_replaces_failed_connections_and_dsn_changes():
    import psycopg

    lost, failed_rollback, previous_dsn, recovered = [Mock(closed=False, broken=False) for _ in range(4)]
    failed_rollback.rollback.side_effect = psycopg.OperationalError()
    driver = SimpleNamespace(connect=Mock(side_effect=[lost, failed_rollback, previous_dsn, recovered]),
                             OperationalError=psycopg.OperationalError)
    pool = pg.SourceGeoPool(size=1)
    with pytest.raises(psycopg.OperationalError):
        with pool.borrow(driver, 'fixture'):
            raise psycopg.OperationalError()
    with pytest.raises(ValueError):
        with pool.borrow(driver, 'fixture'):
            raise ValueError('query handling failed')
    with pool.borrow(driver, 'fixture') as db:
        assert db is previous_dsn
    with pool.borrow(driver, 'changed') as db:
        assert db is recovered
    for db in (lost, failed_rollback, previous_dsn):
        db.close.assert_called_once()
    recovered.rollback.assert_called_once()
    pool.close_idle()


def test_zoom_gate_does_not_require_a_database(monkeypatch):
    monkeypatch.delenv('URF_SOURCE_GEO_POSTGRES_DSN', raising=False)
    result = pg.buildings('bbox=126.97,37.57,126.98,37.58&zoom=14')
    assert result['state'] == 'zoom_in_required'
    assert result['features'] == []


def test_building_limit_counts_intersections_not_candidates(monkeypatch):
    from services.source_geo.edition_refs import EditionRef
    from services.review_ui import atlas_buildings
    monkeypatch.setattr(atlas_buildings, 'MAX_FEATURES', 1)
    edition = EditionRef('building', 'building:36', 'AL_D010_36_20261109')
    monkeypatch.setattr(pg, 'spatial_inventory',
                        lambda *args: {'building': {'36': (edition, {'shards': [edition.edition_id]})}})
    monkeypatch.setattr(pg, 'native_bounds', lambda bounds: bounds)
    inside = {'type': 'Polygon', 'coordinates': [[[127, 37.5], [127.001, 37.5],
               [127.001, 37.501], [127, 37.501], [127, 37.5]]]}

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, args):
            assert 'ST_Intersects' in sql and 'geom &&' in sql and 'LIMIT %s' in sql
            assert args[-1] == 2 and args[-6:-2] == (126.999, 37.499, 127.01, 37.51)
            assert args[0] == [edition.edition_id]
        def __iter__(self):
            return iter([({'id': 'one'}, json.dumps(inside)), ({'id': 'two'}, json.dumps(inside))])
    class Database:
        def execute(self, sql):
            assert sql == 'SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'

        def cursor(self, name): return Cursor()
    @contextmanager
    def connect(): yield Database()
    monkeypatch.setattr(pg, 'connection', connect)
    result = pg.buildings('bbox=126.999,37.499,127.01,37.51&zoom=18')
    assert [f['properties']['id'] for f in result['features']] == ['one']
    assert 'feature_limit' in result['partial_reasons']


def test_catalog_rejects_bad_query_before_connecting(monkeypatch):
    @contextmanager
    def unexpected_connection():
        pytest.fail('invalid query must not connect')
        yield
    monkeypatch.setattr(pg, 'connection', unexpected_connection)
    for query in ('unknown=x', 'q=a&q=b', 'page=0', 'page_size=101'):
        with pytest.raises(ValueError, match='invalid_catalog_query'):
            pg.catalog(query)
