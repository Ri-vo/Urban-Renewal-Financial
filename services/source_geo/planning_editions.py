"""Validate and atomically select a planning snapshot using maintenance credentials."""
import argparse
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from shapely.geometry import shape
from .edition_refs import scoped_registry

LAYERS = {'LT_C_UQ111', 'LT_C_UQ121', 'LT_C_UQ123', 'LT_C_UPISUQ161'}


def validate(db, snapshot):
    """Validate the acquired leaf partitions and their independent resolution records."""
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(hashtext('planning-edition-management'))")
        row = db.execute('SELECT source_id,metadata FROM evidence.source_snapshots WHERE snapshot_id=%s', (snapshot,)).fetchone()
        if not row or not row[0].startswith('vworld:planning:') or set(row[1].get('layers', [])) != LAYERS:
            raise ValueError('invalid_planning_snapshot')
        # Serialize with the collector and recovery on the dataset's own lock.
        db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (row[0],))
        from .acquire_vworld_planning import boundary_grid, tiles
        boundary_edition = row[1].get('boundary_edition')
        if row[1].get('grid_degrees') != 0.03 or not boundary_edition:
            raise ValueError('unsupported_planning_grid')
        boundaries = boundary_grid(db, boundary_edition)
        records = db.execute("""SELECT record_key,payload FROM evidence.source_records
          WHERE snapshot_id=%s AND status='planning_partition'""", (snapshot,)).fetchall()
        indexed = dict(records)
        expected = set()
        for code, geometry in boundaries:
            geom = shape(json.loads(geometry))
            for i, j, bounds in tiles(geom.bounds, geom):
                for layer in LAYERS:
                    key = f'{layer}:{code}:{i}:{j}'
                    expected.add(key)
                    payload = indexed.get(key)
                    if not payload or payload.get('layer') != layer or payload.get('admin_code') != code or payload.get('bounds') != list(bounds):
                        raise ValueError('planning_partition_grid_mismatch')
        from .acquire_vworld_planning import subdivisions
        stack = list(expected)
        while stack:
            key = stack.pop()
            payload = indexed[key]
            if payload.get('state') == 'split':
                for n, bounds in enumerate(subdivisions(payload['bounds'])):
                    child = key + '.' + str(n)
                    actual = indexed.get(child)
                    if not actual or actual.get('bounds') != list(bounds) or actual.get('layer') != payload['layer'] or actual.get('admin_code') != payload['admin_code']:
                        raise ValueError('planning_partition_split_incomplete')
                    expected.add(child)
                    stack.append(child)
        if set(indexed) != expected:
            raise ValueError('planning_partition_unexpected')
        partitions = db.execute("""SELECT p.payload->>'layer',p.payload->>'state',r.payload->>'resolution',count(*)
          FROM evidence.source_records p LEFT JOIN evidence.source_records r
           ON r.snapshot_id=p.snapshot_id AND r.record_key='resolution:'||p.record_key
           AND r.status='planning_partition_resolution'
          WHERE p.snapshot_id=%s AND p.status='planning_partition' AND p.payload->>'state' IS DISTINCT FROM 'split'
          GROUP BY 1,2,3 ORDER BY 1,2,3""", (snapshot,)).fetchall()
        if not partitions or {r[0] for r in partitions} != LAYERS:
            raise ValueError('planning_partition_layers_incomplete')
        allowed = {'complete_original', 'complete_original_empty', 'complete_with_derived_geometry', 'partial_unresolved_geometry'}
        if any(state not in ('success', 'empty', 'partial') or resolution not in allowed
               for _, state, resolution, _ in partitions):
            raise ValueError('planning_partition_not_resolved')
        if any((state == 'success' and resolution != 'complete_original') or
               (state == 'empty' and resolution != 'complete_original_empty') or
               (state == 'partial' and resolution not in ('complete_with_derived_geometry', 'partial_unresolved_geometry'))
               for _, state, resolution, _ in partitions):
            raise ValueError('planning_partition_resolution_mismatch')
        unsupported = db.execute("""SELECT count(*) FROM evidence.source_records p JOIN evidence.source_records r
          ON r.snapshot_id=p.snapshot_id AND r.record_key='resolution:'||p.record_key
          WHERE p.snapshot_id=%s AND p.status='planning_partition' AND r.status='planning_partition_resolution'
          AND r.payload->>'resolution'='partial_unresolved_geometry'
          AND NOT (%s AND p.payload->>'layer'='LT_C_UPISUQ161' AND left(p.payload->>'admin_code',2)='31')
          AND NOT EXISTS (SELECT 1 FROM evidence.source_records prior
              JOIN geo.planning_validated_editions v ON v.snapshot_id=prior.snapshot_id AND v.scope='planning'
              WHERE prior.snapshot_id=%s AND prior.record_key=r.record_key
                AND prior.status=r.status AND prior.payload=r.payload)""",
          (snapshot, boundary_edition == 'sgis-2025q2-11-31' and not row[1].get('base_snapshot'),
           row[1].get('base_snapshot'))).fetchone()[0]
        if unsupported:
            raise ValueError('planning_unaccepted_coverage_scope')
        bad = db.execute("""SELECT count(*) FROM geo.planning_zones WHERE snapshot_id=%s
          AND status IN ('vworld_spatial_unverified','vworld_spatial_repaired_reference')
          AND (geom IS NULL OR public.ST_IsEmpty(geom) OR NOT public.ST_IsValid(geom)
               OR public.ST_SRID(geom)<>5186 OR public.GeometryType(geom) NOT IN ('POLYGON','MULTIPOLYGON'))""", (snapshot,)).fetchone()[0]
        counts = db.execute("""SELECT attributes->>'layer',status,count(*) FROM geo.planning_zones
          WHERE snapshot_id=%s AND status IN ('vworld_spatial_unverified','vworld_spatial_repaired_reference')
          GROUP BY 1,2 ORDER BY 1,2""", (snapshot,)).fetchall()
        if bad or {r[0] for r in counts} != LAYERS:
            raise ValueError('planning_geometry_validation_failed')
        report = {'partitions': [list(r) for r in partitions], 'features': [list(r) for r in counts],
                  'policy': 'reference-only-v1'}
        db.execute("""INSERT INTO geo.planning_validated_editions(snapshot_id,validation) VALUES (%s,%s)
          ON CONFLICT (snapshot_id) DO NOTHING""", (snapshot, Jsonb(report)))
        stored = db.execute('SELECT validation FROM geo.planning_validated_editions WHERE snapshot_id=%s', (snapshot,)).fetchone()[0]
        if stored != report:
            raise ValueError('validated_edition_changed')
        updated = db.execute("""UPDATE evidence.source_snapshots SET status='observed'
            WHERE snapshot_id=%s AND status IN ('acquiring', 'observed') RETURNING snapshot_id""",
            (snapshot,)).fetchone()
        if not updated:
            raise ValueError('planning_snapshot_status_invalid')
        return report


def activate(db, snapshot, *, scope='planning'):
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (scope + '-edition-management',))
        if scoped_registry(db):
            if not db.execute("""SELECT 1 FROM geo.planning_validated_editions v
                JOIN evidence.source_snapshots s USING(snapshot_id)
                WHERE v.scope=%s AND v.snapshot_id=%s AND s.status='observed'""", (scope, snapshot)).fetchone():
                raise ValueError('edition_not_validated')
            db.execute("""INSERT INTO geo.planning_active_edition(scope,snapshot_id,singleton) VALUES (%s,%s,%s)
                ON CONFLICT (scope) DO UPDATE SET previous_snapshot_id=geo.planning_active_edition.snapshot_id,
                snapshot_id=excluded.snapshot_id,activated_at=now()
                WHERE geo.planning_active_edition.snapshot_id<>excluded.snapshot_id""",
                       (scope, snapshot, True if scope == 'planning' else None))
            return
        if scope != 'planning':
            raise ValueError('scoped_registry_unavailable')
        if not db.execute('SELECT 1 FROM geo.planning_validated_editions WHERE snapshot_id=%s', (snapshot,)).fetchone():
            raise ValueError('planning_edition_not_validated')
        db.execute("""INSERT INTO geo.planning_active_edition(singleton,snapshot_id) VALUES (true,%s)
          ON CONFLICT (singleton) DO UPDATE SET previous_snapshot_id=geo.planning_active_edition.snapshot_id,
          snapshot_id=excluded.snapshot_id,activated_at=now()
          WHERE geo.planning_active_edition.snapshot_id<>excluded.snapshot_id""", (snapshot,))


def rollback(db, *, scope='planning'):
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (scope + '-edition-management',))
        if scoped_registry(db):
            restored = db.execute("""UPDATE geo.planning_active_edition a
                SET snapshot_id=a.previous_snapshot_id,previous_snapshot_id=a.snapshot_id,activated_at=now()
                FROM evidence.source_snapshots s
                WHERE a.scope=%s AND s.snapshot_id=a.previous_snapshot_id AND s.status='observed'
                RETURNING a.snapshot_id""", (scope,)).fetchone()
            if not restored:
                raise ValueError('previous_edition_unavailable')
            return restored[0]
        if scope != 'planning':
            raise ValueError('scoped_registry_unavailable')
        row = db.execute('SELECT previous_snapshot_id FROM geo.planning_active_edition WHERE singleton FOR UPDATE').fetchone()
        if not row or not row[0]:
            raise ValueError('planning_previous_edition_unavailable')
        db.execute("""UPDATE geo.planning_active_edition SET snapshot_id=previous_snapshot_id,
          previous_snapshot_id=snapshot_id,activated_at=now() WHERE singleton""")
        return row[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('validate', 'activate', 'rollback'))
    parser.add_argument('snapshot', nargs='?')
    parser.add_argument('--scope', default='planning')
    parser.add_argument('--artifact', type=Path)
    args = parser.parse_args()
    if (args.action == 'rollback') != (args.snapshot is None):
        parser.error('validate and activate require snapshot; rollback takes none')
    with psycopg.connect(os.environ['SOURCE_GEO_POSTGRES_DSN'], autocommit=True) as db:
        if db.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise ValueError('wrong database')
        if args.action == 'validate' and args.scope != 'planning':
            from .edition_validation import validate_dataset
            result = validate_dataset(db, args.scope, args.snapshot, args.artifact)
        else:
            result = validate(db, args.snapshot) if args.action == 'validate' else (
                activate(db, args.snapshot, scope=args.scope) if args.action == 'activate' else rollback(db, scope=args.scope))
        print(json.dumps({'action': args.action, 'result': result}, ensure_ascii=False))


if __name__ == '__main__':
    main()
