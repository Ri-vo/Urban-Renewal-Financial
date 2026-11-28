"""Focused mode, failure and snapshot-integrity boundaries for DB-L5."""
from contextlib import contextmanager
import json

import pytest

from services.review_ui import source_geo_postgres as pg
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.server import Handler


def test_database_mode_is_explicit_and_rejects_typos(monkeypatch):
    monkeypatch.delenv('URF_SOURCE_GEO_MODE', raising=False)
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


def test_zoom_gate_does_not_require_a_database(monkeypatch):
    monkeypatch.delenv('URF_SOURCE_GEO_POSTGRES_DSN', raising=False)
    result = pg.buildings('bbox=126.97,37.57,126.98,37.58&zoom=14')
    assert result['state'] == 'zoom_in_required'
    assert result['features'] == []


def test_building_limit_counts_intersections_not_candidates(monkeypatch):
    from services.review_ui import atlas_buildings
    monkeypatch.setattr(atlas_buildings, 'MAX_FEATURES', 1)
    monkeypatch.setattr(pg, 'editions', lambda *args: None)
    monkeypatch.setattr(pg, 'native_bounds', lambda bounds: bounds)
    outside = {'type': 'Polygon', 'coordinates': [[[127.02, 37.5], [127.021, 37.5],
                [127.021, 37.501], [127.02, 37.501], [127.02, 37.5]]]}
    inside = {'type': 'Polygon', 'coordinates': [[[127, 37.5], [127.001, 37.5],
               [127.001, 37.501], [127, 37.501], [127, 37.5]]]}

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, args):
            assert 'LIMIT' not in sql
        def __iter__(self):
            return iter([({'id': 'outside'}, json.dumps(outside)),
                         ({'id': 'inside'}, json.dumps(inside))])
    class Database:
        def cursor(self, name): return Cursor()
    @contextmanager
    def connect(): yield Database()
    monkeypatch.setattr(pg, 'connection', connect)
    result = pg.buildings('bbox=126.999,37.499,127.01,37.51&zoom=18')
    assert [f['properties']['id'] for f in result['features']] == ['inside']
    assert 'feature_limit' not in result['partial_reasons']


def test_catalog_rejects_bad_query_before_connecting(monkeypatch):
    @contextmanager
    def unexpected_connection():
        pytest.fail('invalid query must not connect')
        yield
    monkeypatch.setattr(pg, 'connection', unexpected_connection)
    for query in ('unknown=x', 'q=a&q=b', 'page=0', 'page_size=101'):
        with pytest.raises(ValueError, match='invalid_catalog_query'):
            pg.catalog(query)
