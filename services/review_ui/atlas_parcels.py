"""Read-only Atlas parcel inventory. The site registry has its own provenance."""
from math import isfinite
import os
import re
from urllib.parse import parse_qs

from domain.site_parcel_membership import valid_pnu

from .r8_membership import recorded_membership

PILOT_BBOX = (126.850, 37.496, 126.867, 37.511)

VIEWPORT_SQL = """
WITH viewport AS (SELECT ST_MakeEnvelope(%s, %s, %s, %s, 4326) AS geom),
active AS (
    SELECT e.* FROM atlas.active_edition a JOIN atlas.edition e USING (region, edition)
),
eligible AS (
    SELECT e.* FROM active e, viewport v WHERE ST_Intersects(e.coverage, v.geom)
),
matched AS MATERIALIZED (
    SELECT p.pnu, p.address, p.geom, e.region, e.edition, e.reference_date
    FROM eligible e CROSS JOIN viewport v JOIN atlas.parcel p
      ON p.edition = e.edition AND ST_Intersects(p.geom, v.geom)
    ORDER BY ST_XMin(Box2D(p.geom)), ST_YMin(Box2D(p.geom)), p.pnu
    LIMIT %s
)
SELECT CASE
           WHEN ST_Covers((SELECT ST_Union(coverage) FROM eligible WHERE NOT coverage_is_extent),
                          v.geom) THEN 'full'
           WHEN EXISTS (SELECT 1 FROM eligible WHERE coverage_is_extent) THEN 'unknown'
           WHEN EXISTS (SELECT 1 FROM eligible) THEN 'partial'
           ELSE 'outside'
       END,
       (SELECT COALESCE(json_agg(json_build_object(
           'type', 'Feature', 'geometry', ST_AsGeoJSON(geom, 15)::json,
           'properties', json_build_object('pnu', pnu, 'address', address, 'region', region,
                                           'source_edition', edition, 'reference_date', reference_date,
                                           'map_area_m2', ST_Area(ST_Transform(geom, 5186)))
       )), '[]'::json) FROM matched),
       (SELECT COALESCE(json_agg(json_build_object(
           'region', region, 'source_edition', edition, 'reference_date', reference_date
       ) ORDER BY region), '[]'::json) FROM eligible
        WHERE edition IN (SELECT edition FROM matched) OR NOT EXISTS (SELECT 1 FROM matched))
FROM viewport v
WHERE EXISTS (SELECT 1 FROM active)
"""

CANDIDATE_SQL = """
SELECT e.edition, e.reference_date, p.pnu, ST_AsGeoJSON(p.geom, 15)::json
FROM atlas.active_edition a JOIN atlas.edition e USING (region, edition)
JOIN atlas.parcel p USING (edition)
WHERE p.pnu = ANY(%s::text[])
ORDER BY p.pnu
"""

LOOKUP_SQL = """
SELECT p.pnu, p.address, e.region, e.edition, e.reference_date,
       ST_AsGeoJSON(p.geom, 15)::json, ST_Area(p.geom::geography)::numeric(18, 2),
       ST_Area(ST_Transform(p.geom, 5186))
FROM atlas.active_edition a JOIN atlas.edition e USING (region, edition)
JOIN atlas.parcel p USING (edition)
WHERE {}
ORDER BY p.pnu LIMIT %s
"""


def parse_bounds(value):
    try:
        west, south, east, north = map(float, value.split(','))
    except ValueError:
        raise ValueError('invalid_bbox') from None
    bounds = west, south, east, north
    if (not all(map(isfinite, bounds))
            or not (-180 <= west < east <= 180 and -90 <= south < north <= 90)):
        raise ValueError('invalid_bbox')
    return bounds


def parse_viewport(query):
    params = parse_qs(query, keep_blank_values=True)
    if set(params) != {'bbox', 'zoom'} or any(len(v) != 1 for v in params.values()):
        raise ValueError('invalid_query')
    bounds = parse_bounds(params['bbox'][0])
    try:
        zoom = float(params['zoom'][0])
    except ValueError:
        raise ValueError('invalid_zoom') from None
    if not isfinite(zoom) or not 0 <= zoom <= 24:
        raise ValueError('invalid_zoom')
    return bounds, zoom


def membership_query(query, *, keys=frozenset({'site_id', 'pnu', 'source_version'})):
    params = parse_qs(query, keep_blank_values=True, max_num_fields=3, strict_parsing=True)
    if (not params or set(params) - keys
            or any(len(values) != 1 or not re.fullmatch('[a-zA-Z0-9:._-]{1,160}', values[0])
                   for values in params.values())):
        raise ValueError('invalid_membership_query')
    values = {key: entries[0] for key, entries in params.items()}
    if 'pnu' in values and not valid_pnu(values['pnu']):
        raise ValueError('invalid_pnu')
    return values


def collection(features=(), **metadata):
    return {'type': 'FeatureCollection', 'features': list(features), **metadata}


def address_key(address):
    """AL_D002 A4 omits 산. The 11th character of A1 distinguishes the lot type."""
    locality, _, lot = address.rpartition(' ')
    if lot.startswith('산'):
        return locality + ' ' + lot[1:], '2'
    return address, '1'


def has_province_prefix(address):
    from services.source_geo.site_identity import JURISDICTION_ALIASES

    return address.partition(' ')[0] in JURISDICTION_ALIASES.values()


def display_address(pnu, address):
    if address and pnu[10] == '2':
        locality, _, lot = address.rpartition(' ')
        if re.fullmatch(r'[0-9]+(?:-[0-9]+)?', lot):
            return locality + ' 산' + lot
    return address


class InventoryUnavailable(RuntimeError):
    pass


def connect(*, read_only=False):
    dsn = os.environ.get('ATLAS_POSTGIS_DSN')
    if not dsn:
        raise InventoryUnavailable('atlas_database_unconfigured')
    import psycopg
    options = '-c statement_timeout=3500 -c default_transaction_read_only=on' if read_only else ''
    return psycopg.connect(dsn, connect_timeout=3, options=options)


class PostgisInventory:
    inventory_mode = 'postgis'

    def viewport(self, bounds, limit):
        with connect(read_only=True) as db:
            row = db.execute(VIEWPORT_SQL, (*bounds, limit)).fetchone()
        if row is None:
            return None
        coverage, features, sources = row
        for feature in features:
            props = feature['properties']
            props['address'] = display_address(props['pnu'], props['address'])
        return features, coverage, sources

    def candidates(self, pnus):
        with connect(read_only=True) as db:
            return db.execute(CANDIDATE_SQL, (list(pnus),)).fetchall()

    def find_parcels(self, *, pnus=(), lot=None, related=(), limit):
        # The SQL fragments below are fixed. All user and upstream values are bound.
        rows = {}
        with connect(read_only=True) as db:
            if pnus:
                for row in db.execute(LOOKUP_SQL.format('p.pnu = ANY(%s::text[])'), (list(pnus), limit)):
                    rows[row[0]] = row
            for address in ([lot] if lot else related):
                address, kind = address_key(address)
                if address.startswith(('서울특별시 ', '경기도 ')):
                    clause, params = 'p.address = %s', (address,)
                else:
                    escaped = address[::-1].replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
                    clause, params = '(p.address = %s OR reverse(p.address) LIKE %s)', (address, escaped + ' %')
                clause += ' AND substring(p.pnu FROM 11 FOR 1) = %s'
                for row in db.execute(LOOKUP_SQL.format(clause), (*params, kind, limit)):
                    rows[row[0]] = row
                if len(rows) >= limit:
                    break
        return [
            {'type': 'Feature', 'geometry': geom, 'properties': {
                'pnu': pnu, 'address': display_address(pnu, address), 'region': region, 'source_edition': edition,
                'reference_date': reference_date.isoformat(), 'geometry_area_m2': str(area),
                'map_area_m2': map_area,
            }}
            for pnu, address, region, edition, reference_date, geom, area, map_area in list(rows.values())[:limit]
        ]


def parcel_membership(feature, membership, *, fallback_edition=None, legacy=None):
    props = feature['properties']
    pnu = props['pnu']
    edition = props.get('source_edition') or fallback_edition
    return {**feature, 'properties': {
        **props, 'site_id': (membership.legacy_candidates() if legacy is None else legacy).get(pnu),
        'membership': membership.lookup(pnu=pnu, parcel_edition=edition),
    }}


def viewport_response(inventory, bounds, zoom, membership=None):
    try:
        minimum = float(os.environ.get('ATLAS_PARCEL_MIN_ZOOM', '17'))
        cap = int(os.environ.get('ATLAS_PARCEL_CAP', '1000'))
        if not 0 <= minimum <= 24 or cap < 1:
            raise ValueError('invalid_configuration')
        metadata = dict(min_zoom=minimum, source_edition=None, reference_date=None, coverage='unknown', sources=[])
        if zoom < minimum:
            return 200, collection(state='zoom_in_required', reason='insufficient_zoom', **metadata)
        row = inventory.viewport(bounds, cap + 1)
        if row is None:
            return 503, collection(state='unavailable', **metadata)
        features, coverage, sources = row
        metadata.update(coverage=coverage, sources=sources)
        if len(sources) == 1:
            metadata.update(source_edition=sources[0]['source_edition'], reference_date=sources[0]['reference_date'])
        if len(features) > cap:
            return 200, collection(state='zoom_in_required', reason='feature_limit', **metadata)
        if features:
            try:
                membership = recorded_membership() if membership is None else membership() if callable(membership) else membership
            except InventoryUnavailable:
                from domain.site_parcel_membership import MembershipService
                membership = MembershipService(None, 'unavailable')
                metadata['membership_state'] = 'unavailable'
        legacy = membership.legacy_candidates() if features else {}
        enriched = (parcel_membership(feature, membership, fallback_edition=metadata['source_edition'], legacy=legacy)
                    for feature in features)
        return 200, collection(enriched, state='ok', inventory_mode=getattr(inventory, 'inventory_mode', None),
                               **metadata)
    except InventoryUnavailable as error:
        return 503, collection(state='query_failed', coverage='unknown', source_edition=None, reference_date=None,
                               sources=[], error='inventory_unconfigured' if str(error) == 'atlas_database_unconfigured'
                               else 'inventory_unavailable')
    except Exception:
        return 503, collection(state='query_failed', coverage='unknown', source_edition=None, reference_date=None,
                               sources=[])


def display_viewport_response(inventory, bounds, zoom):
    """A display-only view; authoritative geometry and membership use other routes."""
    try:
        minimum = float(os.environ.get('ATLAS_PARCEL_MIN_ZOOM', '15'))
        cap = int(os.environ.get('ATLAS_PARCEL_CAP', '10000'))
        if not 0 <= minimum <= 24 or not 1 <= cap <= 10000:
            raise ValueError('invalid_configuration')
        metadata = dict(min_zoom=minimum, source_edition=None, reference_date=None,
                        coverage='unknown', sources=[], geometry_role='display_only')
        if zoom < minimum or bounds[2]-bounds[0] > .1 or bounds[3]-bounds[1] > .1:
            return 200, collection(state='zoom_in_required', reason='insufficient_zoom', **metadata)
        reader = getattr(inventory, 'display_viewport', None)
        result = reader(bounds, cap+1, zoom) if reader else inventory.viewport(bounds, cap+1)
        if result is None:
            return 503, collection(state='unavailable', **metadata)
        rows, coverage, sources = result
        metadata.update(coverage=coverage, sources=sources)
        if len(sources) == 1:
            metadata.update(source_edition=sources[0]['source_edition'], reference_date=sources[0]['reference_date'])
        limited = len(rows) > cap
        partial = limited
        rows = rows[:cap]
        # Never pass membership or provider attributes through the display contract.
        features_by_pnu = {}
        conflicts = set()
        for row in rows:
            props = row['properties']
            pnu = props['pnu']
            if pnu in features_by_pnu or pnu in conflicts:
                partial = True
                conflicts.add(pnu)
                features_by_pnu.pop(pnu, None)
                continue
            display_props = {key: props[key] for key in ('pnu', 'address', 'region', 'source_edition',
                                                           'reference_date', 'map_area_m2') if key in props}
            matching_sources = [source for source in sources if source.get('region') == pnu[:2]]
            if not display_props.get('source_edition') and len(matching_sources) == 1:
                display_props['source_edition'] = matching_sources[0]['source_edition']
                display_props['reference_date'] = matching_sources[0].get('reference_date')
            features_by_pnu[pnu] = {'type': 'Feature', 'geometry': row['geometry'], 'properties': display_props}
        if partial:
            metadata['coverage'] = 'partial'
            metadata['reason'] = 'feature_limit' if limited else 'identity_conflict'
        if conflicts:
            metadata['conflicting_pnus'] = sorted(conflicts)
        return 200, collection(features_by_pnu.values(), state='partial' if partial else 'ok',
                               inventory_mode=getattr(inventory, 'inventory_mode', None), **metadata)
    except Exception:
        return 503, collection(state='query_failed', coverage='unknown', source_edition=None,
                               reference_date=None, sources=[], geometry_role='display_only',
                               error='inventory_unavailable')


def candidate_response(inventory, membership=None, *, site_id=None):
    membership = recorded_membership() if membership is None else membership
    links = membership.lookup(site_id=site_id) if site_id is not None else None
    legacy = membership.legacy_candidates()
    pnus = legacy if links is None else {row['pnu'] for row in links['relationships']}
    try:
        rows = inventory.candidates(pnus)
    except InventoryUnavailable as error:
        return 503, collection(state='query_failed', error='inventory_unconfigured'
                               if str(error) == 'atlas_database_unconfigured' else 'inventory_unavailable')
    except Exception:
        return 503, collection(state='query_failed')

    features = []
    for edition, date, pnu, geom in rows:
        if pnu not in pnus:
            continue
        features.append({'type': 'Feature', 'geometry': geom, 'properties': {
            'site_id': legacy.get(pnu), 'pnu': pnu,
            'reference_date': date.isoformat() if date else None,
            'source_edition': edition, 'region': pnu[:2],
            'membership': membership.lookup(site_id=site_id, pnu=pnu, parcel_edition=edition),
        }})
    editions = {feature['properties']['source_edition'] for feature in features}
    metadata = {} if links is None else {'membership': links, 'queried_site_id': site_id}
    return 200, collection(features, state='ok', source_edition=next(iter(editions)) if len(editions) == 1 else None,
                           inventory_mode=getattr(inventory, 'inventory_mode', None), **metadata)
