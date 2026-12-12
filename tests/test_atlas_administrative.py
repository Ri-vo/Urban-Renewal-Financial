import json
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

import pytest
from shapely.geometry import box, mapping

from services.source_geo.administrative_ingest import ingest, validate_fixture
from services.review_ui import atlas_administrative as api


def fixture(tmp_path, *, code='11', crs='EPSG:4326'):
    path = tmp_path / 'synthetic.json'
    path.write_text(json.dumps({'type': 'FeatureCollection', 'synthetic': True, 'crs': crs,
        'features': [{'type': 'Feature', 'geometry': mapping(box(126, 37, 127, 38)),
                      'properties': {'level': 'sido', 'code': code, 'name': 'Synthetic'}}]}), encoding='utf8')
    return path


class Cursor:
    def __init__(self):
        self.edition = None
        self.records = {}
        self.result = None

    def execute(self, sql, params=()):
        if 'SELECT classification' in sql:
            self.result = self.edition
        elif 'SELECT count(*)' in sql:
            self.result = (len(self.records),)
        elif 'SELECT name, public.ST_Equals' in sql:
            self.result = (self.records[(params[2], params[3])], True)
        elif 'INSERT INTO geo.administrative_editions' in sql:
            self.edition = (params[1], params[5], params[4], params[7], params[3], params[2], params[6].obj['license'])
        elif 'INSERT INTO geo.administrative_boundaries' in sql:
            self.records[(params[1], params[2])] = params[3]
        return self

    def fetchone(self):
        return self.result

    def executemany(self, sql, batch):
        for params in batch:
            self.execute(sql, params)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class Conn:
    def __init__(self):
        self.cur = Cursor()

    def transaction(self):
        return self.cur

    def cursor(self):
        return self.cur


def test_synthetic_import_repeated_and_edition_conflict(tmp_path):
    path = fixture(tmp_path)
    conn = Conn()
    first = ingest(conn, path, edition='fixture-v1', classification='legal', reference_date='2026-01-01')
    second = ingest(conn, path, edition='fixture-v1', classification='legal', reference_date='2026-01-01')
    assert first['inserted'] == 1 and second['inserted'] == 0
    with pytest.raises(ValueError, match='edition_conflict'):
        ingest(conn, path, edition='fixture-v1', classification='administrative', reference_date='2026-01-01')


def test_geometry_crs_identity_and_duplicate_fail_closed(tmp_path):
    path = fixture(tmp_path)
    digest, rows, crs, synthetic, _ = validate_fixture(path)
    assert len(digest) == 64 and len(rows) == 1 and crs == 'EPSG:4326' and synthetic
    value = json.loads(path.read_text())
    value['features'].append(value['features'][0])
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match='duplicate_boundary'):
        validate_fixture(path)
    path = fixture(tmp_path, code='111')
    with pytest.raises(ValueError, match='code_length'):
        validate_fixture(path)
    path = fixture(tmp_path, crs='EPSG:3857')
    with pytest.raises(ValueError, match='unsupported_crs'):
        validate_fixture(path)
    value = json.loads(fixture(tmp_path).read_text())
    value.pop('synthetic')
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match='synthetic_flag'):
        validate_fixture(path)


def test_levels_bounds_failure_and_feature_cap(monkeypatch):
    assert [api.level_for_zoom(z)[0] for z in (7, 10.9, 11, 12.9, 13)] == ['sido', 'sido', 'sigungu', 'sigungu', 'emd']
    monkeypatch.delenv('ATLAS_ADMIN_BOUNDARY_EDITION', raising=False)
    assert api.query('bbox=126,37,127,38&zoom=9')['state'] == 'unavailable'
    monkeypatch.setenv('ATLAS_ADMIN_BOUNDARY_EDITION', 'test')
    monkeypatch.setattr(api, 'database_mode', lambda: True)
    monkeypatch.setattr(api, 'native_bounds', lambda bounds: (1, 2, 3, 4))

    class Result:
        def __init__(self, rows): self.rows = rows
        def fetchone(self): return self.rows[0]
        def fetchall(self): return self.rows

    province_editions = []
    monkeypatch.setattr(api, '_province_entry', None)

    class DB:
        def execute(self, sql, args):
            if 'administrative_editions' in sql:
                return Result([('legal', 'Synthetic', 'synthetic:fixture', date(2026, 1, 1), True, 'fixture')])
            geometry = json.dumps(mapping(box(126, 37, 127, 38)))
            point = json.dumps({'type': 'Point', 'coordinates': [126.5, 37.5]})
            if args[2] == 'sido':
                assert 'settings.viewport' not in sql
                province_editions.append(args[1])
                return Result([('11', 'Fixture', geometry, point)])
            assert args[1:3] == ('test', 'sigungu')
            return Result([(str(i), 'Fixture', geometry, point) for i in range(101)])

    @contextmanager
    def connect():
        yield DB()
    monkeypatch.setattr(api, 'connection', connect)
    result = api.query('bbox=126,37,127,38&zoom=11')
    assert result['state'] == 'partial' and len(result['features']) == 100
    assert result['source']['edition'] == 'test' and result['source']['synthetic']
    first = api.query('bbox=126,37,127,38&zoom=9')
    assert first['state'] == first['coverage'] == 'partial' and len(first['features']) == 1
    assert api.query('bbox=128,35,129,36&zoom=6') == first
    assert province_editions == ['test']
    monkeypatch.setenv('ATLAS_ADMIN_BOUNDARY_EDITION', 'next')
    assert api.query('bbox=126,37,127,38&zoom=9')['source']['edition'] == 'next'
    assert province_editions == ['test', 'next']
    assert api.query('bbox=0,0,1,1&zoom=9')['state'] == 'outside'
    with pytest.raises(ValueError):
        api.query('bbox=bad&zoom=9')

def test_alpha_access_for_administrative_boundaries(server):
    from tests.test_alpha_access import request, visit
    path = '/api/atlas/administrative-boundaries?bbox=126,37,127,38&zoom=10'
    status, _ = request(server, path)
    assert status == 401
    cookie, _ = visit(server)
    status, body = request(server, path, cookie=cookie)
    assert status == 200 and body['state'] == 'unavailable'
    status, _ = request(server, path, cookie=cookie, overrides={'Origin': 'https://evil.example'})
    assert status == 403


from tests.test_alpha_access import server

def test_empty_failure_non_synthetic_and_byte_limit(monkeypatch):
    monkeypatch.setenv('ATLAS_ADMIN_BOUNDARY_EDITION', 'test')
    monkeypatch.setattr(api, 'database_mode', lambda: True)
    monkeypatch.setattr(api, 'native_bounds', lambda bounds: (1, 2, 3, 4))

    class Result:
        def __init__(self, rows): self.rows = rows
        def fetchone(self): return self.rows[0]
        def fetchall(self): return self.rows

    class DB:
        synthetic = True
        records = []
        def execute(self, sql, args):
            if 'administrative_editions' in sql:
                return Result([('legal', 'Synthetic', 'synthetic:fixture', date(2026, 1, 1), self.synthetic, 'fixture')])
            return Result(self.records)

    db = DB()
    @contextmanager
    def connect():
        yield db
    monkeypatch.setattr(api, 'connection', connect)
    query = 'bbox=126,37,127,38&zoom=14'
    assert api.query(query)['state'] == 'empty'
    db.synthetic = False
    assert api.query(query)['state'] == 'empty'
    db.synthetic = True
    geometry = json.dumps(mapping(box(126, 37, 127, 38)))
    point = json.dumps({'type': 'Point', 'coordinates': [126.5, 37.5]})
    db.records = [('11', 'A' * 100, geometry, point)]
    monkeypatch.setattr(api, 'MAX_BYTES', 250)
    result = api.query(query)
    assert result['state'] == 'partial' and result['features'] == []
    @contextmanager
    def failed():
        raise api.InventoryUnavailable('fixture')
        yield
    monkeypatch.setattr(api, 'connection', failed)
    assert api.query(query)['state'] == 'query_failed'

def test_real_edition_requires_metadata_and_is_idempotent(tmp_path):
    path = fixture(tmp_path)
    payload = json.loads(path.read_text(encoding='utf8'))
    payload['synthetic'] = False
    path.write_text(json.dumps(payload), encoding='utf8')
    conn = Conn()
    with pytest.raises(ValueError, match='source_metadata_required'):
        ingest(conn, path, edition='real-v1', classification='administrative', reference_date='2025-06-30')
    metadata = dict(source_name='National Data Agency SGIS', source_url='https://www.data.go.kr/data/15129688/fileData.do',
                    license_name='unrestricted')
    first = ingest(conn, path, edition='real-v1', classification='administrative', reference_date='2025-06-30', **metadata)
    second = ingest(conn, path, edition='real-v1', classification='administrative', reference_date='2025-06-30', **metadata)
    assert first['synthetic'] is False and first['inserted'] == 1 and second['inserted'] == 0
    with pytest.raises(ValueError, match='edition_conflict'):
        ingest(conn, path, edition='real-v1', classification='administrative', reference_date='2025-06-30',
               **{**metadata, 'license_name': 'different'})

def test_sgis_normalizer_preserves_classification_codes_and_crs(tmp_path):
    import zipfile
    import shapefile
    from pyproj import CRS
    from services.source_geo.normalize_sgis import LAYERS, normalize

    archive = tmp_path / 'sgis-fixture.zip'
    with zipfile.ZipFile(archive, 'w') as zipped:
        for level, (basename, code_field, name_field) in LAYERS.items():
            path = tmp_path / basename
            writer = shapefile.Writer(str(path), shapeType=shapefile.POLYGON, encoding='utf8')
            writer.field('BASE_DATE', 'C', 8)
            writer.field(code_field, 'C', 10)
            writer.field(name_field, 'C', 25)
            writer.poly([[[950000, 1950000], [950000, 1951000], [951000, 1951000],
                          [951000, 1950000], [950000, 1950000]]])
            writer.record('20250630', {'sido': '11', 'sigungu': '11010', 'emd': '11010530'}[level], 'Fixture')
            writer.close()
            path.with_suffix('.prj').write_text(CRS.from_epsg(5179).to_wkt(), encoding='utf8')
            path.with_suffix('.cpg').write_text('UTF-8', encoding='ascii')
            for suffix in ('.shp', '.shx', '.dbf', '.prj', '.cpg'):
                zipped.write(path.with_suffix(suffix), 'boundary/' + basename + suffix)
    output = tmp_path / 'normalized.json'
    summary = normalize(archive, output, ('11',))
    assert summary['classification'] == 'administrative'
    assert summary['counts'] == {'sido': 1, 'sigungu': 1, 'emd': 1}
    digest, rows, crs, synthetic, provenance = validate_fixture(output)
    assert len(digest) == 64 and len(rows) == 3 and crs == 'EPSG:5179' and not synthetic
    assert provenance['archive_sha256'] == summary['archive_sha256']
