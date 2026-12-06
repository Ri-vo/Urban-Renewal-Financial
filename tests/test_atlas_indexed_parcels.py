from contextlib import closing
import sqlite3

from shapely.geometry import MultiPolygon, Polygon, box, shape
from shapely import to_wkb

from services.review_ui.atlas_indexed_parcels import projections
from services.review_ui.atlas_parcels import viewport_response
from services.review_ui.server import Handler


def test_configured_index_uses_native_geometry_and_exact_hole_filter(tmp_path, monkeypatch):
    pnu = '1153010600101480001'
    address = '서울특별시 구로구 고척동 148-1'
    hole = box(190005, 540005, 190015, 540015)
    geometry = MultiPolygon([
        Polygon(box(190000, 540000, 190020, 540020).exterior.coords, [hole.exterior.coords]),
        box(190025, 540010, 190030, 540020),
    ])
    with closing(sqlite3.connect(tmp_path / 'parcels-11.sqlite')) as db:
        db.executescript("""
            PRAGMA user_version = 1;
            CREATE TABLE edition (region, edition, digest, report);
            CREATE TABLE parcel (id INTEGER PRIMARY KEY, pnu, address, reverse_address, area, geometry,
                                 shard, source_row, attributes);
            CREATE VIRTUAL TABLE parcel_bounds USING rtree(id,minx,maxx,miny,maxy);
            INSERT INTO edition VALUES ('11','AL_D002_TEST','test-digest','{}');
            INSERT INTO parcel_bounds VALUES (1,190000,190030,540000,540020);
        """)
        db.execute("INSERT INTO parcel VALUES (1,?,?,?,?,?,'test',1,'{}')",
                   (pnu, address, address[::-1], 350, to_wkb(geometry)))
        db.commit()
    monkeypatch.delenv('ATLAS_PARCEL_EXTRACT', raising=False)
    monkeypatch.setenv('ATLAS_PARCEL_INDEX', str(tmp_path))
    inventory = Handler.atlas_inventory(None)
    coords = projections()[1].transform_bounds(190006, 540006, 190014, 540014)
    assert inventory.viewport(coords, 1)[0] == []
    coords = projections()[1].transform_bounds(189999, 539999, 190031, 540021)
    assert viewport_response(inventory, coords, 16)[1]['state'] == 'zoom_in_required'
    status, body = viewport_response(inventory, coords, 17)
    assert status == 200 and body['coverage'] == 'unknown' and body['reference_date'] is None
    feature, = body['features']
    assert feature['properties']['map_area_m2'] == 350
    assert shape(feature['geometry']).geom_type == 'MultiPolygon'
    assert inventory.find_parcels(lot='고척동 148-1', limit=1)[0]['properties']['pnu'] == pnu
    assert inventory.candidates({pnu})[0][2] == pnu


def test_low_zoom_does_not_load_membership():
    def fail():
        raise AssertionError('membership should not be loaded')
    status, body = viewport_response(None, (126.8, 37.4, 127.0, 37.6), 1, fail)
    assert status == 200 and body['state'] == 'zoom_in_required'
    assert body['reason'] == 'insufficient_zoom'


def test_feature_limit_is_distinct_from_low_zoom(monkeypatch):
    monkeypatch.setenv('ATLAS_PARCEL_CAP', '1')

    class Inventory:
        def viewport(self, bounds, limit):
            return ([{}, {}], 'partial', [])

    status, body = viewport_response(Inventory(), (126.8, 37.4, 127.0, 37.6), 18)
    assert status == 200
    assert body['state'] == 'zoom_in_required'
    assert body['reason'] == 'feature_limit'
