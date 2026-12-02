"""Complete selected-parcel summary, independent of map display limits."""
from urllib.parse import parse_qs

from psycopg import Error as DatabaseError

from domain.korean_identifiers import validate_pnu

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import BUILDING_EDITIONS, PARCEL_EDITIONS, connection, editions

MAX_PARCELS = 1000


def parse_selection(query):
    params = parse_qs(query, keep_blank_values=True, strict_parsing=True)
    if set(params) != {'pnu'} or not 1 <= len(params['pnu']) <= MAX_PARCELS:
        raise ValueError('invalid_parcel_selection')
    pnus = params['pnu']
    if any(not validate_pnu(pnu) for pnu in pnus):
        raise ValueError('invalid_parcel_selection')
    return sorted(set(pnus))


def summary_body(body):
    if (not isinstance(body, dict) or set(body) != {'pnus'} or not isinstance(body['pnus'], list)
            or any(not isinstance(pnu, str) for pnu in body['pnus'])):
        raise ValueError('invalid_parcel_selection')
    from urllib.parse import urlencode
    return summary(urlencode([('pnu', pnu) for pnu in body['pnus']]))


def _building_summary(pnus):
    with connection() as db:
        editions(db, 'building_editions', BUILDING_EDITIONS)
        # Each source feature is counted once even when it overlaps many lots.
        # Touching only at the boundary is excluded; an overlapping building's
        # entire geometry is counted, not just the portion inside the selection.
        return db.execute('''WITH matches AS (
                SELECT DISTINCT b.edition,b.source_shard,b.source_row
                FROM geo.parcels p JOIN geo.buildings b ON b.geom && p.geom
                    AND public.ST_Relate(b.geom,p.geom,'2********')
                WHERE p.edition=ANY(%s) AND p.pnu=ANY(%s) AND b.edition=ANY(%s)
            ) SELECT COALESCE(NULLIF(b.attributes->>'category',''), 'unknown'),
                count(*), sum(public.ST_Area(b.geom))
            FROM matches m JOIN geo.buildings b USING (edition,source_shard,source_row)
            GROUP BY 1 ORDER BY 1''',
            (list(PARCEL_EDITIONS), pnus, list(BUILDING_EDITIONS))).fetchall()


def summary(query):
    pnus = parse_selection(query)
    with connection() as db:
        editions(db, 'parcel_editions', PARCEL_EDITIONS)
        parcels = db.execute('''SELECT pnu, area_m2,
                count(*) OVER (PARTITION BY public.ST_AsEWKB(public.ST_Normalize(geom)))
            FROM geo.parcels WHERE edition=ANY(%s) AND pnu=ANY(%s)
              AND split_part(edition, '_', 3)=left(pnu,2) AND NOT public.ST_IsEmpty(geom)
            ORDER BY pnu''', (list(PARCEL_EDITIONS), pnus)).fetchall()
    found = {pnu for pnu, _, _ in parcels}
    known_areas = [area for _, area, _ in parcels if area is not None]
    duplicates = [pnu for pnu, _, multiplicity in parcels if multiplicity > 1]
    building_state, rows = 'outside_or_missing' if not found else 'partial', []
    if found:
        try:
            rows = _building_summary(sorted(found))
        except (InventoryUnavailable, DatabaseError):
            building_state = 'unavailable'
    return {
        'requested_parcel_count': len(pnus), 'parcel_count': len(parcels),
        'missing_pnus': sorted(set(pnus) - found),
        'parcel_area_m2': sum(known_areas) if len(known_areas) == len(pnus) and not duplicates else None,
        'parcel_area_missing_count': len(parcels) - len(known_areas),
        'duplicate_geometry_pnus': duplicates,
        'building_state': building_state,
        'mapped_building_count': sum(count for _, count, _ in rows) if building_state == 'partial' else None,
        'geometry_footprint_m2': sum(float(area) for _, _, area in rows) if building_state == 'partial' else None,
        'building_use_distribution': [{'category': category, 'count': count} for category, count, _ in rows],
        'boundary_semantics': 'positive_area_intersection_full_building',
        'building_identity': 'mapped_geometry_not_confirmed_registry_entity',
        'coverage': 'partial',
        'limitations': ['source_coverage_unknown', 'invalid_source_geometries_skipped'],
        'parcel_editions': list(PARCEL_EDITIONS), 'building_editions': list(BUILDING_EDITIONS),
    }
