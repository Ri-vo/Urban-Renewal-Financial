"""Import validated administrative boundary editions."""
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
    if payload.get('type') != 'FeatureCollection' or not isinstance(payload.get('synthetic'), bool):
        raise ValueError('synthetic_flag_required')
    crs = payload.get('crs')
    if crs not in ('EPSG:4326', 'EPSG:5179', 'EPSG:5186'):
        raise ValueError('unsupported_crs')
    transformer = Transformer.from_crs(crs, 'EPSG:5186', always_xy=True)
    to_geographic = Transformer.from_crs('EPSG:5186', 'EPSG:4326', always_xy=True)
    seen, rows = set(), []
    for feature in payload.get('features', []):
        properties = feature['properties']
        level, code, name = properties['level'], properties['code'], properties['name']
        if level not in ('sido', 'sigungu', 'emd') or not isinstance(code, str) or not re.fullmatch(r'\d{2,10}', code):
            raise ValueError('invalid_boundary_identity')
        if len(code) not in {'sido': (2,), 'sigungu': (5,), 'emd': (7, 8, 10)}[level]:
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
        geographic = transform(to_geographic.transform, projected)
        west, south, east, north = geographic.bounds
        if not (124 <= west < east <= 132 and 32 <= south < north <= 40):
            raise ValueError('outside_expected_crs_extent')
        rows.append((level, code, name, mapping(projected)))
    if not rows:
        raise ValueError('empty_fixture')
    return hashlib.sha256(raw).hexdigest(), rows, crs, payload['synthetic'], payload.get('provenance', {})


def ingest(conn, path, *, edition, classification, reference_date, source_name=None, source_url=None, license_name=None):
    from psycopg.types.json import Jsonb
    if classification not in ('legal', 'administrative') or not edition:
        raise ValueError('invalid_edition')
    digest, rows, input_crs, synthetic, original_provenance = validate_fixture(path)
    if synthetic:
        source_name = source_name or 'Synthetic test fixture'
        source_url = source_url or 'synthetic:fixture'
        license_name = license_name or 'synthetic'
    if not source_name or not source_url or not license_name:
        raise ValueError('source_metadata_required')
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SELECT classification, source_sha256, reference_date, synthetic, source_name, source_url, provenance->>'license' FROM geo.administrative_editions WHERE edition=%s FOR UPDATE", (edition,))
            existing = cur.fetchone()
            stored_license = existing[6] if existing else None
            if existing and existing[3] and not stored_license:
                stored_license = 'synthetic'
            if existing and (existing[0], existing[1], str(existing[2]), existing[3], existing[4], existing[5], stored_license) != (classification, digest, reference_date, synthetic, source_name, source_url, license_name):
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
                return {'records': len(rows), 'inserted': 0, 'sha256': digest, 'synthetic': synthetic, 'invalid': 0, 'duplicates': 0, 'coverage': 'unknown'}
            cur.execute("""INSERT INTO geo.administrative_editions
                (edition,classification,source_url,source_name,reference_date,source_sha256,provenance,synthetic)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (edition, classification, source_url, source_name, reference_date, digest, Jsonb({'license': license_name, 'source_crs': input_crs, 'storage_crs': 'EPSG:5186', 'records': len(rows), 'invalid': 0, 'duplicates': 0, 'coverage': 'unknown', 'source': original_provenance}), synthetic))
            batch = ((edition, level, code, name, Jsonb(geometry)) for level, code, name, geometry in rows)
            cur.executemany("""INSERT INTO geo.administrative_boundaries (edition,level,code,name,geom)
                VALUES (%s,%s,%s,%s,public.ST_SetSRID(public.ST_GeomFromGeoJSON(%s),5186))""", batch)
    return {'records': len(rows), 'inserted': len(rows), 'sha256': digest, 'synthetic': synthetic, 'invalid': 0, 'duplicates': 0, 'coverage': 'unknown'}


if __name__ == '__main__':
    import argparse
    import os
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    parser.add_argument('--edition', required=True)
    parser.add_argument('--classification', required=True, choices=('legal', 'administrative'))
    parser.add_argument('--reference-date', required=True)
    parser.add_argument('--source-name')
    parser.add_argument('--source-url')
    parser.add_argument('--license-name')
    args = parser.parse_args()
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN required')
    with psycopg.connect(dsn) as conn:
        if conn.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise SystemExit('expected source_geo database')
        print(json.dumps(ingest(conn, args.path, edition=args.edition,
                                classification=args.classification, reference_date=args.reference_date,
                                source_name=args.source_name, source_url=args.source_url, license_name=args.license_name)))
