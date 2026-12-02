"""Complete selected-parcel summary, independent of map display limits."""
import re
from urllib.parse import parse_qs

from domain.korean_identifiers import validate_pnu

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


def summary(query):
    pnus = parse_selection(query)
    with connection() as db:
        editions(db, 'parcel_editions', PARCEL_EDITIONS)
        editions(db, 'building_editions', BUILDING_EDITIONS)
        parcels = db.execute('''SELECT pnu, area_m2 FROM geo.parcels
            WHERE edition=ANY(%s) AND pnu=ANY(%s) ORDER BY pnu''',
            (list(PARCEL_EDITIONS), pnus)).fetchall()
        # Each source feature is counted once even when it overlaps many lots.
        # Touching only at the boundary is excluded; an overlapping building's
        # entire geometry is counted, not just the portion inside the selection.
        rows = db.execute('''WITH matches AS (
                SELECT DISTINCT b.edition,b.source_shard,b.source_row
                FROM geo.parcels p JOIN geo.buildings b ON b.geom && p.geom
                    AND public.ST_Relate(b.geom,p.geom,'2********')
                WHERE p.edition=ANY(%s) AND p.pnu=ANY(%s) AND b.edition=ANY(%s)
            ) SELECT COALESCE(NULLIF(b.attributes->>'category',''), 'unknown'),
                count(*), sum(public.ST_Area(b.geom))
            FROM matches m JOIN geo.buildings b USING (edition,source_shard,source_row)
            GROUP BY 1 ORDER BY 1''',
            (list(PARCEL_EDITIONS), pnus, list(BUILDING_EDITIONS))).fetchall()
    found = {pnu for pnu, _ in parcels}
    known_areas = [area for _, area in parcels if area is not None]
    return {
        'requested_parcel_count': len(pnus), 'parcel_count': len(parcels),
        'missing_pnus': sorted(set(pnus) - found),
        'parcel_area_m2': sum(known_areas) if len(known_areas) == len(pnus) else None,
        'parcel_area_missing_count': len(parcels) - len(known_areas),
        'mapped_building_count': sum(count for _, count, _ in rows),
        'geometry_footprint_m2': sum(float(area) for _, _, area in rows),
        'building_use_distribution': [{'category': category, 'count': count} for category, count, _ in rows],
        'boundary_semantics': 'positive_area_intersection_full_building',
        'building_identity': 'mapped_geometry_not_confirmed_registry_entity',
        'coverage': 'partial',
        'limitations': ['source_coverage_unknown', 'invalid_source_geometries_skipped'],
        'parcel_editions': list(PARCEL_EDITIONS), 'building_editions': list(BUILDING_EDITIONS),
    }
