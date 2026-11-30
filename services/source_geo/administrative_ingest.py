"""Import validated, explicitly synthetic administrative boundary fixtures."""
import hashlib
import json
import re
from pathlib import Path

from shapely.geometry import shape, mapping
from shapely.ops import transform
from pyproj import Transformer


def validate_fixture(path):
    raw = Path(path).read_bytes()
    payload = json.loads(raw)
    if payload.get('type') != 'FeatureCollection' or payload.get('synthetic') is not True:
        raise ValueError('only_explicit_synthetic_fixture_supported')
    crs = payload.get('crs')
    if crs not in ('EPSG:4326', 'EPSG:5186'):
        raise ValueError('unsupported_crs')
    transformer = Transformer.from_crs(crs, 'EPSG:5186', always_xy=True)
    seen, rows = set(), []
    for feature in payload.get('features', []):
        properties = feature['properties']
        level, code, name = properties['level'], properties['code'], properties['name']
        if level not in ('sido', 'sigungu', 'emd') or not isinstance(code, str) or not re.fullmatch(r'\d{2,10}', code):
            raise ValueError('invalid_boundary_identity')
        if len(code) not in {'sido': (2,), 'sigungu': (5,), 'emd': (8, 10)}[level]:
            raise ValueError('invalid_boundary_code_length')
        if not isinstance(name, str) or not name.strip() or len(name) > 100:
            raise ValueError('invalid_boundary_name')
        key = (level, code)
        if key in seen:
            raise ValueError('duplicate_boundary')
        seen.add(key)
        geometry = shape(feature['geometry'])
        if geometry.geom_type not in ('Polygon', 'MultiPolygon') or geometry.is_empty or not geometry.is_valid:
            raise ValueError('invalid_boundary_geometry')
        if crs == 'EPSG:4326' and not (124 <= geometry.bounds[0] < geometry.bounds[2] <= 132 and
                                      32 <= geometry.bounds[1] < geometry.bounds[3] <= 40):
            raise ValueError('outside_expected_crs_extent')
        projected = transform(transformer.transform, geometry)
        if not projected.is_valid or projected.is_empty or not all(abs(v) < 10_000_000 for v in projected.bounds):
            raise ValueError('invalid_projected_geometry')
        geographic = transform(Transformer.from_crs('EPSG:5186', 'EPSG:4326', always_xy=True).transform, projected)
        west, south, east, north = geographic.bounds
        if not (124 <= west < east <= 132 and 32 <= south < north <= 40):
            raise ValueError('outside_expected_crs_extent')
        rows.append((level, code, name, mapping(projected)))
    if not rows:
        raise ValueError('empty_fixture')
    return hashlib.sha256(raw).hexdigest(), rows, crs


def ingest(conn, path, *, edition, classification, reference_date):
    from psycopg.types.json import Jsonb
    if classification not in ('legal', 'administrative') or not edition:
        raise ValueError('invalid_edition')
    digest, rows, input_crs = validate_fixture(path)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute('SELECT classification, source_sha256, reference_date, synthetic FROM geo.administrative_editions WHERE edition=%s FOR UPDATE', (edition,))
            existing = cur.fetchone()
            if existing and (existing[0], existing[1], str(existing[2]), existing[3]) != (classification, digest, reference_date, True):
                raise ValueError('edition_conflict')
            if existing:
                count = cur.execute('SELECT count(*) FROM geo.administrative_boundaries WHERE edition=%s', (edition,)).fetchone()[0]
                if count != len(rows):
                    raise ValueError('edition_records_conflict')
                for level, code, name, geometry in rows:
                    actual = cur.execute('''SELECT name, public.ST_Equals(geom, public.ST_SetSRID(
                        public.ST_GeomFromGeoJSON(%s),5186)) FROM geo.administrative_boundaries
                        WHERE edition=%s AND level=%s AND code=%s''',
                        (Jsonb(geometry), edition, level, code)).fetchone()
                    if not actual or actual != (name, True):
                        raise ValueError('edition_records_conflict')
                return {'records': len(rows), 'inserted': 0, 'sha256': digest, 'synthetic': True, 'invalid': 0, 'duplicates': 0, 'coverage': 'unknown'}
            cur.execute("""INSERT INTO geo.administrative_editions
                (edition,classification,source_url,source_name,reference_date,source_sha256,provenance,synthetic)
                VALUES (%s,%s,%s,%s,%s,%s,%s,true)""",
                (edition, classification, 'synthetic:fixture', 'Synthetic test fixture', reference_date, digest, Jsonb({'source_crs': input_crs, 'storage_crs': 'EPSG:5186', 'records': len(rows), 'invalid': 0, 'duplicates': 0, 'coverage': 'unknown'})))
            for level, code, name, geometry in rows:
                cur.execute("""INSERT INTO geo.administrative_boundaries (edition,level,code,name,geom)
                    VALUES (%s,%s,%s,%s,public.ST_SetSRID(public.ST_GeomFromGeoJSON(%s),5186))""",
                    (edition, level, code, name, Jsonb(geometry)))
    return {'records': len(rows), 'inserted': len(rows), 'sha256': digest, 'synthetic': True, 'invalid': 0, 'duplicates': 0, 'coverage': 'unknown'}


if __name__ == '__main__':
    import argparse
    import os
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    parser.add_argument('--edition', required=True)
    parser.add_argument('--classification', required=True, choices=('legal', 'administrative'))
    parser.add_argument('--reference-date', required=True)
    args = parser.parse_args()
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN required')
    with psycopg.connect(dsn) as conn:
        if conn.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise SystemExit('expected source_geo database')
        print(json.dumps(ingest(conn, args.path, edition=args.edition,
                                classification=args.classification, reference_date=args.reference_date)))
