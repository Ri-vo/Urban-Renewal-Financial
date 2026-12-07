"""Synthetic checks for the display-only contract; no operational DB is queried."""
import json
from contextlib import contextmanager

from services.review_ui import source_geo_postgres as pg
from services.review_ui.atlas_parcels import display_viewport_response
from services.review_ui.atlas_reference_parcels import PARCEL_LIMIT
from services.review_ui.atlas_buildings import MAX_FEATURES

BBOX = (126.8, 37.4, 126.81, 37.41)
GEOM = {'type': 'Polygon', 'coordinates': [[[126.8,37.4],[126.81,37.4],[126.81,37.41],[126.8,37.4]]]}

def feature(i):
    return {'type': 'Feature', 'geometry': GEOM, 'properties': {
        'pnu': f'11530106001{i:08d}', 'source_edition': 'edition', 'map_area_m2': 123,
        'membership': {'official': True}, 'source_attributes': {'secret': 'not returned'}}}

def test_display_cap_zoom_and_isolation(monkeypatch):
    monkeypatch.delenv('ATLAS_PARCEL_CAP', raising=False)
    monkeypatch.delenv('ATLAS_PARCEL_MIN_ZOOM', raising=False)
    class Inventory:
        def viewport(self, bounds, limit):
            assert limit == 10001
            return [feature(i) for i in range(limit)], 'full', []
    inventory = Inventory()
    assert display_viewport_response(inventory, BBOX, 13.9)[1]['state'] == 'zoom_in_required'
    for zoom in (14, 15, 16, 17, 18):
        status, data = display_viewport_response(inventory, BBOX, zoom)
        assert status == 200 and data['state'] == 'partial' and data['coverage'] == 'partial'
        assert data['reason'] == 'feature_limit' and len(data['features']) == 10000
        assert data['geometry_role'] == 'display_only'
        assert data['features'][0]['properties'] == {'pnu': '1153010600100000000', 'source_edition': 'edition', 'map_area_m2': 123}
    assert MAX_FEATURES == 3000 and PARCEL_LIMIT == 3000

def test_postgis_display_query_and_failure(monkeypatch):
    monkeypatch.setattr(pg, 'PARCEL_EDITIONS', {'AL_D002_11_test': 'digest'})
    monkeypatch.setattr(pg, 'native_bounds', lambda bounds: (1, 2, 3, 4))
    monkeypatch.setattr(pg, 'editions', lambda *args: None)
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, args):
            assert self.itersize == 1000
            assert 'geom &&' in sql and 'ST_Intersects' in sql and 'ST_Transform' in sql
            assert 'ST_RemoveRepeatedPoints' in sql and 'ORDER BY' in sql and 'LIMIT %s' in sql
            assert 'OPERATOR(public.<->)' in sql and 'edition = ANY(%s)' in sql
            assert args == (True, ['AL_D002_11_test'], 0, 1, 4, 5, *BBOX, 2, 3, 3)
        def __iter__(self):
            return iter([('1153010600100000000', 'address', 123, json.dumps(GEOM), 'AL_D002_11_test')])
    class DB:
        def cursor(self, name): return Cursor()
    @contextmanager
    def connection(): yield DB()
    monkeypatch.setattr(pg, 'connection', connection)
    rows, coverage, sources = pg.PostgresParcelInventory().display_viewport(BBOX, 3, 15)
    assert rows[0]['geometry'] == GEOM and rows[0]['properties']['map_area_m2'] == 123
    assert coverage == 'unknown' and sources[0]['source_sha256'] == 'digest'
    class Broken:
        def viewport(self, *args): raise RuntimeError('secret database failure')
    status, response = display_viewport_response(Broken(), BBOX, 17)
    assert status == 503 and response['state'] == 'query_failed' and 'secret' not in str(response)


def test_conflicting_duplicate_pnu_is_not_displayed():
    one = feature(1)
    other = feature(1)
    other['properties']['source_edition'] = 'conflicting-edition'
    class Inventory:
        def viewport(self, bounds, limit):
            return [one, other, feature(2)], 'full', []
    status, data = display_viewport_response(Inventory(), BBOX, 16)
    assert status == 200 and data['state'] == 'partial' and data['coverage'] == 'partial'
    assert data['reason'] == 'identity_conflict' and data['conflicting_pnus'] == [feature(1)['properties']['pnu']]
    assert [f['properties']['pnu'] for f in data['features']] == [feature(2)['properties']['pnu']]


def test_more_than_old_limit_is_complete_and_retains_complex_geometry():
    from shapely.geometry import Polygon, MultiPolygon, box, mapping, shape
    polygon = Polygon(box(126.8, 37.4, 126.81, 37.41).exterior.coords,
                      [box(126.802, 37.402, 126.803, 37.403).exterior.coords])
    multi = mapping(MultiPolygon([polygon, box(126.82, 37.42, 126.820001, 37.420001)]))
    class Inventory:
        def viewport(self, bounds, limit):
            rows = [feature(i) for i in range(1001)]
            rows[0]['geometry'] = multi
            return rows, 'unknown', []
    status, data = display_viewport_response(Inventory(), BBOX, 16)
    assert status == 200 and data['state'] == 'ok' and len(data['features']) == 1001
    result = shape(data['features'][0]['geometry'])
    assert result.is_valid and result.equals(shape(multi)) and len(result.geoms[0].interiors) == 1


def test_building_map_cap_is_enforced_after_exact_sql_filter(monkeypatch):
    monkeypatch.setattr(pg, 'editions', lambda *args: None)
    monkeypatch.setattr(pg, 'native_bounds', lambda bounds: (1, 2, 3, 4))
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, args):
            assert self.itersize == 1000
            assert 'geom &&' in sql and 'ST_Intersects' in sql and args[-1] == 6001
            assert "attributes->'building_id'" in sql
        def __iter__(self):
            return iter([({'building_id': str(i)}, json.dumps(GEOM)) for i in range(6001)])
    class DB:
        def cursor(self, name): return Cursor()
    @contextmanager
    def connection(): yield DB()
    monkeypatch.setattr(pg, 'connection', connection)
    result = pg.buildings('bbox=126.8,37.4,126.81,37.41&zoom=17', map_view=True)
    assert len(result['features']) == 6000 and result['state'] == 'partial'
    assert 'feature_limit' in result['partial_reasons']


def test_display_limit_configuration_is_bounded(monkeypatch):
    class Inventory:
        def viewport(self, bounds, limit):
            assert limit == 3
            return [feature(1), feature(2), feature(3)], 'full', []
    monkeypatch.setenv('ATLAS_PARCEL_CAP', '2')
    assert len(display_viewport_response(Inventory(), BBOX, 15)[1]['features']) == 2
    monkeypatch.setenv('ATLAS_PARCEL_CAP', '10001')
    assert display_viewport_response(Inventory(), BBOX, 15)[0] == 503


def test_display_http_compression_preserves_geojson(monkeypatch):
    import gzip
    from threading import Thread
    from urllib.request import Request, urlopen

    from services.review_ui.server import Handler, create_server

    class Inventory:
        def viewport(self, bounds, limit):
            return [feature(i) for i in range(100)], 'full', []

    monkeypatch.setattr(Handler, 'atlas_inventory', lambda self: Inventory())
    with create_server('127.0.0.1', 0, management_memory=True) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            url = f'http://127.0.0.1:{server.server_port}/api/atlas/display-parcels?bbox=126.8,37.4,126.81,37.41&zoom=16'
            with urlopen(Request(url, headers={'Accept-Encoding': 'gzip'}), timeout=5) as compressed:
                assert compressed.headers['Content-Encoding'] == 'gzip'
                assert compressed.headers['Vary'] == 'Accept-Encoding'
                content = gzip.decompress(compressed.read())
            with urlopen(Request(url, headers={'Accept-Encoding': '*;q=1, gzip;q=0'}), timeout=5) as plain:
                assert plain.headers.get('Content-Encoding') is None
                assert content == plain.read()
            assert len(json.loads(content)['features']) == 100
        finally:
            server.shutdown()
            thread.join()


def test_display_viewport_simplifies_zoom14_geometry(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(pg, 'PARCEL_EDITIONS', {'AL_D002_11_test': 'digest'})
    monkeypatch.setattr(pg, 'native_bounds', lambda bounds: (1, 2, 3, 4))
    monkeypatch.setattr(pg, 'parcel_refs', lambda db: {'11': SimpleNamespace(edition_id='AL_D002_11_test', sha256='digest')})
    recorded = []

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, args):
            recorded.append((sql, args))
        def __iter__(self):
            return iter([('1153010600100000000', 'address', 123, json.dumps(GEOM), 'AL_D002_11_test')])

    class DB:
        def execute(self, sql, args=None): pass
        def cursor(self, name): return Cursor()

    @contextmanager
    def connection(): yield DB()

    monkeypatch.setattr(pg, 'connection', connection)
    rows14, _, _ = pg.PostgresParcelInventory().display_viewport(BBOX, 3, 14)
    rows15, _, _ = pg.PostgresParcelInventory().display_viewport(BBOX, 3, 15)
    assert len(rows14) == 1 and len(rows15) == 1
    assert 'ST_SimplifyPreserveTopology(geom, 1.5)' in recorded[0][0]
    assert recorded[0][1][:2] == (True, True)
    assert recorded[1][1][:2] == (False, True)
