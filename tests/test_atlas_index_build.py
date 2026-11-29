from pathlib import Path
from zipfile import ZipFile

from pyproj import CRS
import pytest
import shapefile
from shapely import orient_polygons
from shapely.geometry import Polygon, box

from services.review_ui.atlas_indexed_parcels import IndexedParcelInventory
from services.review_ui.atlas_parcels import InventoryUnavailable, viewport_response
from services.review_ui.server import Handler
from tools.import_atlas_parcels import Region
from tools.index_atlas_parcels import build

FIRST = '1153010600101480001'
SECOND = '1153010600201480001'


def test_indexed_inventory(tmp_path, monkeypatch):
    name = 'AL_D002_11_20261108'
    base = tmp_path / name
    regular = box(190000, 540000, 190020, 540020)
    ring = Polygon(box(190100, 540100, 190200, 540200).exterior.coords,
                   [box(190105, 540105, 190195, 540195).exterior.coords])
    with shapefile.Writer(str(base), shapeType=shapefile.POLYGON, encoding='euc-kr') as writer:
        for field, width in [('A1', 19), ('A3', 60), ('A4', 10)]:
            writer.field(field, 'C', width)
        for pnu, geom, lot in [(FIRST, regular, '148-1'), (SECOND, ring, '148-1'), (FIRST, regular, '148-1')]:
            geom = orient_polygons(geom, exterior_cw=True)
            writer.poly([list(geom.exterior.coords), *(list(hole.coords) for hole in geom.interiors)])
            writer.record(pnu, '서울특별시 구로구 고척동', lot)
    base.with_suffix('.prj').write_text(CRS.from_epsg(5186).to_wkt(), encoding='utf8')
    base.with_suffix('.cpg').write_bytes(b'EUC-KR')
    archive = base.with_suffix('.zip')
    with ZipFile(archive, 'w') as z:
        for suffix in ('.shp', '.shx', '.dbf', '.prj', '.cpg'):
            path = base.with_suffix(suffix)
            z.write(path, path.name)
    destination = tmp_path / 'parcels-11.sqlite'
    report = build(archive, destination, Region('11', frozenset({'11530'}), 1))
    assert report['source_rows'] == 3 and report['parcels'] == 2
    assert report['exclusions']['duplicate_pnu'] == 1
    with pytest.raises(FileExistsError):
        build(archive, destination, Region('11', frozenset({'11530'}), 1))
    monkeypatch.delenv('ATLAS_PARCEL_EXTRACT', raising=False)
    monkeypatch.setenv('ATLAS_PARCEL_INDEX', str(tmp_path))
    inventory = Handler.atlas_inventory(None)
    assert isinstance(inventory, IndexedParcelInventory)
    feature, = inventory.find_parcels(lot='고척동 산148-1', limit=20)
    assert feature['properties']['pnu'] == SECOND
    assert feature['properties']['map_area_m2'] == 1900
    assert feature['properties']['source_attributes']['A1'] == SECOND
    assert [row[2] for row in inventory.candidates({FIRST})] == [FIRST]

    from services.review_ui.atlas_indexed_parcels import projections

    bounds = projections()[1].transform_bounds(190120, 540120, 190180, 540180)
    rows, coverage, _ = inventory.viewport(bounds, 20)
    assert rows == [] and coverage == 'unknown'  # Bounding boxes overlap but the query is in a hole.
    bounds = projections()[1].transform_bounds(189999, 539999, 190205, 540205)
    status, data = viewport_response(inventory, bounds, 17)
    assert status == 200 and data['inventory_mode'] == 'file' and len(data['features']) == 2
    assert len(inventory.viewport(bounds, 1)[0]) == 1
    assert viewport_response(inventory, bounds, 16)[1]['state'] == 'zoom_in_required'


def test_missing_index_has_distinct_error(tmp_path):
    with pytest.raises(InventoryUnavailable, match='atlas_parcel_index_missing'):
        IndexedParcelInventory(Path(tmp_path))
