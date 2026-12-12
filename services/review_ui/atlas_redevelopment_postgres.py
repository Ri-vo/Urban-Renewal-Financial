"""Bounded read-only lookup of targeted NED reference observations."""
import json
from math import isfinite
from urllib.parse import parse_qs, urlencode

from .atlas_parcels import InventoryUnavailable, parse_viewport
from .atlas_redevelopment import MAX_BYTES, MAX_FEATURES, _response
from .source_geo_postgres import connection

SOURCE = 'vworld-ned:targeted'


def query(query_string, *, boundary_id=None, source_version=None):
    params = parse_qs(query_string, keep_blank_values=True)
    point_values = params.pop('point', None)
    bounds, zoom = parse_viewport(urlencode(params, doseq=True))
    west, south, east, north = bounds
    point = None
    if point_values is not None:
        if len(point_values) != 1:
            raise ValueError('invalid_point')
        try:
            point = tuple(map(float, point_values[0].split(',')))
        except ValueError:
            raise ValueError('invalid_point') from None
        if (len(point) != 2 or not all(map(isfinite, point))
                or not (west <= point[0] <= east and south <= point[1] <= north)):
            raise ValueError('invalid_point')
    if zoom < 12 or east - west > .1 or north - south > .1:
        return _response('zoom_in_required', extra=['Zoom in to request a bounded viewport.'])
    try:
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            db.execute("SET LOCAL statement_timeout = '5s'")
            # A digest of the observed stored snapshots changes on insertion or status changes.
            # This describes the stored inventory, not nationwide source completeness.
            edition = db.execute("""
                SELECT md5(COALESCE(string_agg(snapshot_id, ',' ORDER BY snapshot_id), ''))
                FROM evidence.source_snapshots WHERE source_id=%s AND status='observed'
            """, (SOURCE,)).fetchone()[0]
            rows = db.execute("""
                WITH q AS (
                    SELECT public.ST_Transform(public.ST_MakeEnvelope(%s,%s,%s,%s,4326),5186) AS geom,
                           public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint(%s::float8,%s::float8),4326),5186) AS point
                )
                SELECT r.reference_key, r.attributes,
                       public.ST_AsGeoJSON(public.ST_Transform(r.geom,4326),15),
                       COALESCE(public.ST_Intersects(r.geom,q.point),false),
                       s.snapshot_id, s.metadata
                FROM geo.spatial_references r
                JOIN evidence.source_snapshots s USING(snapshot_id)
                CROSS JOIN q
                WHERE s.source_id=%s AND s.status='observed'
                  AND r.status='reference_unverified' AND r.geom IS NOT NULL
                  AND r.geom && q.geom AND public.ST_Intersects(r.geom,q.geom)
                  AND (%s::text IS NULL OR r.reference_key=%s)
                  AND (%s::text IS NULL OR r.attributes->>'source_version'=%s)
                ORDER BY r.reference_key,s.snapshot_id LIMIT %s
            """, (*bounds, *(point or (None, None)), SOURCE, boundary_id, boundary_id, source_version, source_version, MAX_FEATURES + 1)).fetchall()
            if not rows and not db.execute("""
                SELECT EXISTS(SELECT 1 FROM geo.spatial_references r
                JOIN evidence.source_snapshots s USING(snapshot_id)
                WHERE s.source_id=%s AND s.status='observed'
                AND r.status='reference_unverified' AND r.geom IS NOT NULL)
            """, (SOURCE,)).fetchone()[0]:
                return _response('unavailable', extra=['Stored NED reference data unavailable.'])
    except InventoryUnavailable:
        return _response('unavailable', extra=['Stored NED reference data unavailable.'])

    features, hits = [], []
    truncated = len(rows) > MAX_FEATURES
    size = 0
    for identifier, attrs, geometry, hit, snapshot, metadata in rows[:MAX_FEATURES]:
        props = {key: attrs.get(key) for key in ('source_version', 'last_updt_dt', 'ntfc_de')}
        props.update(boundary_id=identifier, linked_site_id=None, snapshot_id=snapshot,
                     observed_at=metadata.get('observed_at'), response_sha256=metadata.get('response_sha256'))
        size += len(geometry) + len(json.dumps(props))
        if size > MAX_BYTES:
            truncated = True
            break
        features.append({'type': 'Feature', 'geometry': json.loads(geometry), 'properties': props})
        if hit:
            hits.append({'boundary_id': identifier, 'source_version': props['source_version']})
    response = _response('partial' if truncated else 'ok', features,
                         ['Stored targeted observations only; empty does not establish absence.']
                         + (['Result limit reached; zoom in.'] if truncated else []))
    response.update(source='VWorld NED (stored)', extent=list(bounds), dataset_edition=edition,
                    window_exhaustive=not truncated,
                    provenance={'observation': 'recorded', 'source_id': SOURCE, 'returned_features': len(features)},
                    candidate=hits[0] if point is not None and not truncated and len(hits) == 1 else None)
    return response


def point_references(coordinates):
    """Resolve a representative point against stored NED versions only."""
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout = '5s'")
        rows = db.execute("""
            WITH q AS (
                SELECT public.ST_Transform(
                    public.ST_SetSRID(public.ST_MakePoint(%s,%s),4326),5186) AS geom
            )
            SELECT r.reference_key, r.attributes, s.snapshot_id, s.metadata,
                   public.ST_AsGeoJSON(public.ST_Transform(r.geom,4326),15)
            FROM geo.spatial_references r
            JOIN evidence.source_snapshots s USING(snapshot_id)
            CROSS JOIN q
            WHERE s.source_id=%s AND s.status='observed'
              AND r.status='reference_unverified' AND r.geom IS NOT NULL
              AND r.geom && q.geom AND public.ST_Intersects(r.geom,q.geom)
            LIMIT 2
        """, (*coordinates, SOURCE)).fetchall()
        if not rows:
            available, = db.execute("""
                SELECT EXISTS(SELECT 1 FROM geo.spatial_references r
                JOIN evidence.source_snapshots s USING(snapshot_id)
                WHERE s.source_id=%s AND s.status='observed'
                  AND r.status='reference_unverified' AND r.geom IS NOT NULL)
            """, (SOURCE,)).fetchone()
            return ('no_observed_intersection' if available else 'unavailable'), None
    if len(rows) > 1:
        return 'ambiguous', None
    identifier, attrs, snapshot, metadata, geometry = rows[0]
    if not attrs.get('source_version'):
        return 'unavailable', None
    if len(geometry) > MAX_BYTES:
        return 'boundary_limit', None
    properties = dict(boundary_id=identifier, source_version=attrs['source_version'],
                      source_id=SOURCE, snapshot_id=snapshot,
                      observed_at=metadata.get('observed_at'), response_sha256=metadata.get('response_sha256'),
                      last_updt_dt=attrs.get('last_updt_dt'), ntfc_de=attrs.get('ntfc_de'))
    return 'single', dict(type='Feature', geometry=json.loads(geometry), properties=properties)
