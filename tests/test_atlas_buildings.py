import json
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import shapefile
from pyproj import CRS
from services.review_ui.atlas_buildings import category, query
from tools.index_atlas_buildings import build


class BuildingQueryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'index.sqlite'
        self.addCleanup(self.temp.cleanup)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript('CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT);'
                             'CREATE TABLE buildings (id INTEGER PRIMARY KEY, feature TEXT);'
                             'CREATE VIRTUAL TABLE building_bounds USING rtree(id,minx,maxx,miny,maxy);')
            db.executemany('INSERT INTO metadata VALUES (?,?)', [('schema', 'al_d010_v1'),
                ('complete', 'false'), ('invalid_count', '0'), ('source_editions', '["edition"]')])
            for i, (code, name) in enumerate([('03000', '제1종근린생활시설'), ('01000', '단독주택'), (None, None)]):
                feature = {'type': 'Feature', 'geometry': {'type': 'Polygon', 'coordinates': [[
                    [127+i*.0001,37.5], [127.00005+i*.0001,37.5], [127.00005+i*.0001,37.50005],
                    [127+i*.0001,37.50005], [127+i*.0001,37.5]]]}, 'properties': {
                        'building_id': str(i), 'pnu': 'same', 'a8': code, 'a9': name,
                        'category': category(code, name)}}
                db.execute('INSERT INTO buildings VALUES (?,?)', (i, json.dumps(feature)))
                db.execute('INSERT INTO building_bounds VALUES (?,?,?,?,?)', (i, 127+i*.0001, 127.00005+i*.0001, 37.5, 37.50005))
            db.commit()

    def test_same_parcel_distinct_categories_and_partial(self):
        result = query('bbox=126.999,37.499,127.001,37.501&zoom=18', self.path)
        self.assertEqual(result['state'], 'partial')
        self.assertEqual([x['properties']['category'] for x in result['features']], ['neighborhood', 'detached', 'unknown'])
        self.assertEqual(len({x['properties']['building_id'] for x in result['features']}), 3)
        self.assertEqual(result['partial_reasons'], ['index_incomplete'])

    def test_empty_unknown_and_bounds(self):
        self.assertEqual(category('03000', None), 'unknown')
        self.assertEqual(category('99999', '미등록'), 'unknown')
        self.assertEqual(query('bbox=126,37,128,38&zoom=18', self.path)['state'], 'zoom_in_required')
        self.assertEqual(query('bbox=127,37.5,127.01,37.51&zoom=15', self.path)['state'], 'zoom_in_required')
        self.assertEqual(query('bbox=127,37.5,127.01,37.51&zoom=14.9', self.path, map_view=True)['state'], 'zoom_in_required')
        self.assertEqual(query('bbox=127,37.5,127.01,37.51&zoom=15', self.path, map_view=True)['state'], 'partial')
        self.assertEqual(query('bbox=127,37.5,127.01,37.51&zoom=18', self.path.parent / 'missing')['state'], 'unavailable')
        with self.assertRaises(ValueError):
            query('bbox=invalid&zoom=18', self.path)

    def test_candidate_limit_applies_after_exact_intersection(self):
        # A triangle's bounding box overlaps the viewport while the triangle does not.
        triangle = {'type': 'Feature', 'geometry': {'type': 'Polygon', 'coordinates': [[
            [127.0, 37.5], [127.01, 37.5], [127.01, 37.51], [127.0, 37.5]]]},
            'properties': {'building_id': 'outside'}}
        inside = {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [127.001, 37.509]},
                  'properties': {'building_id': 'inside'}}
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('DELETE FROM buildings')
            db.execute('DELETE FROM building_bounds')
            db.executemany('INSERT INTO buildings VALUES (?,?)', [(0, json.dumps(triangle)), (1, json.dumps(inside))])
            db.executemany('INSERT INTO building_bounds VALUES (?,?,?,?,?)', [
                (0, 127, 127.01, 37.5, 37.51), (1, 127.001, 127.001, 37.509, 37.509)])
            db.commit()
        with patch('services.review_ui.atlas_buildings.MAX_FEATURES', 1):
            result = query('bbox=127,37.508,127.002,37.51&zoom=18', self.path)
        self.assertEqual([f['properties']['building_id'] for f in result['features']], ['inside'])
        self.assertNotIn('feature_limit', result['partial_reasons'])

class BuildingIndexTests(unittest.TestCase):
    def test_source_records_preserve_geometry_and_attributes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stem = root / 'AL_D010_11_test'
            with shapefile.Writer(str(stem), shapeType=shapefile.POLYGON, encoding='euc-kr') as writer:
                for name, width in [('A1', 28), ('A2', 19), ('A8', 5), ('A9', 100)]:
                    writer.field(name, 'C', size=width)
                for i, (code, name) in enumerate([('03000', '제1종근린생활시설'), ('01000', '단독주택'), ('', '')]):
                    x = 127 + i * .001
                    writer.poly([[[x, 37.5], [x, 37.501], [x + .0005, 37.501], [x + .0005, 37.5], [x, 37.5]]])
                    writer.record(str(i), '1111010600100350004', code, name)
            stem.with_suffix('.prj').write_text(CRS.from_epsg(4326).to_wkt(), encoding='utf8')
            archive = root / 'source.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                for suffix in ('.shp', '.shx', '.dbf', '.prj'):
                    z.write(stem.with_suffix(suffix), stem.name + suffix)
            index = root / 'index.sqlite'
            self.assertEqual(build([archive], index), (3, 0))
            result = query('bbox=126.999,37.499,127.01,37.51&zoom=18', index)
            self.assertEqual(result['state'], 'ok')
            self.assertEqual([(f['properties']['source_id'], f['properties']['a8'], f['properties']['category'])
                              for f in result['features']], [('0', '03000', 'neighborhood'),
                              ('1', '01000', 'detached'), ('2', None, 'unknown')])
            self.assertEqual(len({f['properties']['building_id'] for f in result['features']}), 3)
            self.assertAlmostEqual(result['features'][1]['geometry']['coordinates'][0][0][0], 127.001)


if __name__ == '__main__':
    unittest.main()
