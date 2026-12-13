"""Collect targeted NED reference observations and persist them in Source & Geo."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import floor
import os
from pathlib import Path
from urllib.parse import urlencode

import psycopg
from psycopg.types.json import Jsonb

from services.review_ui import atlas_projects, atlas_redevelopment

SOURCE = 'vworld-ned:targeted'
GRID = 0.04
MAX_SPLITS = 3


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def checkpoint(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(encoded(value), encoding='utf-8')
    temporary.replace(path)


def plan():
    result = atlas_projects.query()
    if result['state'] not in ('ok', 'partial'):
        raise ValueError('catalog_unavailable')
    coverage = result['coverage']
    if coverage['located_rows'] != coverage['displayed_rows']:
        raise ValueError('catalog_location_output_truncated')
    points = {}
    for item in result['projects']:
        lon, lat = item['position']
        if 124 <= lon < 132 and 32 <= lat < 40:
            points[item['record']['catalog_id']] = [lon, lat]
    return dict(editions=result['catalog_editions'], total=coverage['catalog_rows'],
                point_state=result['state'], points=points)


def extents(points):
    cells = Counter((floor(lon / GRID), floor(lat / GRID)) for lon, lat in points)
    for (x, y), _ in sorted(cells.items(), key=lambda item: (-item[1], item[0])):
        yield tuple(round(index * GRID, 8) for index in (x, y, x + 1, y + 1))


def split(bounds):
    w, s, e, n = bounds
    x, y = round((w + e) / 2, 8), round((s + n) / 2, 8)
    return (w, s, x, y), (x, s, e, y), (w, y, x, n), (x, y, e, n)


def collect(directory, points, *, fetch=False):
    stats = Counter(dict(collected=0, duplicates=0, invalid=0, failed_queries=0,
                         capped_queries=0, pending_queries=0))
    records = {}

    def visit(bounds, depth):
        path = directory / (','.join(map(str, bounds)) + '.json')
        if path.exists():
            result = json.loads(path.read_text(encoding='utf-8'))
        elif fetch:
            result = atlas_redevelopment.query(
                urlencode({'bbox': ','.join(map(str, bounds)), 'zoom': 12}), include_source_ids=True)
            if result['state'] not in ('ok', 'partial'):
                if result['state'] == 'unavailable':
                    raise ValueError('vworld_credentials_unavailable')
                checkpoint(path.with_suffix('.failed'), result['state'])
                stats['failed_queries'] += 1
                return
            checkpoint(path, result)
        else:
            stats['failed_queries' if path.with_suffix('.failed').exists() else 'pending_queries'] += 1
            return

        evidence = result['provenance']
        if evidence['truncated'] and depth < MAX_SPLITS:
            for child in split(bounds):
                visit(child, depth + 1)
            # Keep parent observations too. Child failures must not discard valid observations.
        else:
            stats['capped_queries'] += int(evidence['truncated'])
        stats['invalid'] += evidence['invalid_features']
        for feature in result['features']:
            stats['collected'] += 1
            props = feature['properties']
            digest = sha256(encoded([props['boundary_id'], props['source_version']]).encode()).hexdigest()
            if digest in records:
                stats['duplicates'] += 1
                continue
            records[digest] = dict(snapshot_id=f'{SOURCE}:{digest}', digest=digest,
                                   key=props['boundary_id'], geometry=feature['geometry'],
                                   attributes=props, provenance={**evidence, 'bbox': bounds})
    for bounds in extents(points.values()):
        visit(bounds, 0)
    return stats, records


def target(db, expected_role=None):
    name, role, writable, snapshots, references = db.execute("""
        SELECT current_database(), current_user, current_setting('transaction_read_only') = 'off',
               has_table_privilege('evidence.source_snapshots', 'INSERT'),
               has_table_privilege('geo.spatial_references', 'INSERT')
        """).fetchone()
    if name != 'source_geo':
        raise ValueError('unexpected_database')
    if expected_role is not None and (role != expected_role or not all((writable, snapshots, references))):
        raise ValueError('writer_role_or_privileges_mismatch')
    return dict(database=name, role=role, snapshot_insert=snapshots, reference_insert=references,
                transaction_writable=writable)


def ingest(db, records):
    if not records:
        return 0
    with db.transaction():
        # The table has a statement-level revision trigger, including on an empty INSERT.
        present = set(db.execute("""
            SELECT snapshot_id, reference_key FROM geo.spatial_references
            WHERE snapshot_id = ANY(%s)
            """, ([record['snapshot_id'] for record in records.values()],)).fetchall())
        pending = [record for record in records.values()
                   if (record['snapshot_id'], record['key']) not in present]
        if not pending:
            return 0
        payload = Jsonb(pending)
        db.execute("""
            INSERT INTO evidence.source_snapshots
                (snapshot_id,source_id,sha256,acquired_at,status,metadata)
            SELECT r->>'snapshot_id', %s, r->>'digest',
                   (r->'provenance'->>'observed_at')::timestamptz, 'observed', r->'provenance'
            FROM jsonb_array_elements(%s) r
            ORDER BY r->>'snapshot_id'
            ON CONFLICT (source_id,sha256) DO NOTHING
            """, (SOURCE, payload))
        return db.execute("""
            INSERT INTO geo.spatial_references
                (snapshot_id,reference_key,source_srid,status,attributes,geom)
            SELECT r->>'snapshot_id', r->>'key', 4326, 'reference_unverified', r->'attributes',
                   public.ST_Transform(public.ST_SetSRID(public.ST_Force2D(public.ST_GeomFromGeoJSON(r->'geometry')),4326),5186)
            FROM jsonb_array_elements(%s) r
            ORDER BY r->>'snapshot_id'
            ON CONFLICT (snapshot_id,reference_key) DO NOTHING
            """, (payload,)).rowcount


def assess(db, catalog, records):
    rows = db.execute("""
        WITH locations AS (
            SELECT key, public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint(
                (value->>0)::float8, (value->>1)::float8),4326),5186) AS geom
            FROM jsonb_each(%s)
        ), hits AS (
            SELECT l.key, count(DISTINCT r.reference_key) AS n
            FROM locations l LEFT JOIN geo.spatial_references r
                 ON public.ST_Intersects(r.geom, l.geom)
                 AND r.snapshot_id = ANY(%s) AND r.status = 'reference_unverified'
            GROUP BY l.key
        )
        SELECT count(*) FILTER (WHERE n=1), count(*) FILTER (WHERE n>1),
               count(*) FILTER (WHERE n=0) FROM hits
        """, (Jsonb(catalog['points']), [record['snapshot_id'] for record in records.values()])).fetchone()
    return dict(zip(('unique', 'multiple', 'unmatched', 'unavailable'),
                    (*rows, catalog['total'] - len(catalog['points']))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('plan', 'collect', 'preflight', 'ingest'))
    parser.add_argument('directory', type=Path)
    parser.add_argument('--writer-role')
    args = parser.parse_args()
    catalog_path = args.directory / 'catalog.json'
    args.directory.mkdir(parents=True, exist_ok=True)
    if args.phase == 'plan':
        if catalog_path.exists():
            parser.error('checkpoint already exists; reuse it or select a new directory')
        checkpoint(catalog_path, plan())
        return
    if args.phase == 'preflight':
        with psycopg.connect(os.environ['SOURCE_GEO_POSTGRES_DSN'], autocommit=True) as db:
            print(encoded(target(db)))
        return
    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
    stats, records = collect(args.directory, catalog['points'], fetch=args.phase == 'collect')
    if args.phase == 'collect':
        print(encoded(stats))
        return
    if not args.writer_role:
        parser.error('--writer-role is required for ingestion')
    with psycopg.connect(os.environ['SOURCE_GEO_POSTGRES_DSN'], autocommit=True) as db:
        target(db, args.writer_role)
        stats['inserted'] = ingest(db, records)
        stats['already_present'] = len(records) - stats['inserted']
        coverage = assess(db, catalog, records)
    print(encoded(dict(counts=stats, coverage=coverage, editions=catalog['editions'],
                       point_state=catalog['point_state'])))


if __name__ == '__main__':
    main()
