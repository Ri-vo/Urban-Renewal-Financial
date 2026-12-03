"""Complete selected-parcel summary, independent of map display limits."""
from urllib.parse import parse_qs

from psycopg import Error as DatabaseError

from domain.korean_identifiers import validate_pnu

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import connection, spatial_inventory
from services.source_geo.edition_refs import active_spatial_editions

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


def _building_summary(db, pnus, parcels, buildings):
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
        (parcels, pnus, buildings)).fetchall()

def summary(query):
    pnus = parse_selection(query)
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        active = active_spatial_editions(db)
        parcels_by_region = {region: ref for region, (ref, _) in
                             spatial_inventory(db, ('parcel',), selected=active)['parcel'].items()}
        parcel_ids = [ref.edition_id for ref in parcels_by_region.values()]
        selected = [(pnu, parcels_by_region[pnu[:2]].edition_id) for pnu in pnus if pnu[:2] in parcels_by_region]
        keys, editions = map(list, zip(*selected)) if selected else ([], [])
        parcels = db.execute("""SELECT pnu, area_m2,
                count(*) OVER (PARTITION BY public.ST_AsEWKB(public.ST_Normalize(geom)))
            FROM geo.parcels JOIN unnest(%s::text[],%s::text[]) AS input(pnu,edition) USING(pnu,edition)
            WHERE NOT public.ST_IsEmpty(geom) ORDER BY pnu""", (keys, editions)).fetchall()
        found = {pnu for pnu, _, _ in parcels}
        building_state, rows, building_ids = ('partial' if found else 'outside_or_missing'), [], []
        if found:
            try:
                with db.transaction():
                    buildings = spatial_inventory(db, ('building',), selected=active)['building']
                    building_ids = [ref.edition_id for ref, _ in buildings.values()]
                    rows = _building_summary(db, sorted(found), parcel_ids, building_ids)
            except (InventoryUnavailable, DatabaseError):
                building_state = 'unavailable'
    known_areas = [area for _, area, _ in parcels if area is not None]
    duplicates = [pnu for pnu, _, multiplicity in parcels if multiplicity > 1]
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
        'parcel_editions': parcel_ids, 'building_editions': building_ids,
    }
