"""Display-only anchors for catalog projects with a recorded parcel identity."""
import json

from .atlas_parcels import InventoryUnavailable
from .project_review import CATALOG_EDITION, PROJECTS
from .r8_membership import recorded_membership
from .source_geo_postgres import PARCEL_EDITIONS, catalog, connection, database_mode, editions

MAX_ANCHORS = 100
REGISTERED_CATALOG_IDS = {f'seoul:OA-22856:{project[3]}': catalog_id for catalog_id, project in PROJECTS.items()}
REGISTERED_SITE_IDS = {catalog_id: site_id for site_id, catalog_id in REGISTERED_CATALOG_IDS.items()}


def anchors(repository):
    """Use exact evidence links only. A parcel point represents a recorded vicinity."""
    linked = set()
    for row in repository.evidence():
        if row.pnu_identity.status != 'success':
            continue
        if row.official_schedule.status != 'success' and row.reference_overlap.status != 'success' and not row.legacy_candidate:
            continue
        catalog_id = REGISTERED_CATALOG_IDS.get(row.site_id, row.site_id)
        prefix, _, source_row = catalog_id.rpartition(':')
        if prefix == CATALOG_EDITION and source_row.isascii() and source_row.isdecimal():
            linked.add((int(source_row), row.pnu))
    if len(linked) > MAX_ANCHORS:
        raise InventoryUnavailable('atlas_project_anchor_limit')
    return sorted(linked)


def query():
    if not database_mode():
        return {'state': 'unavailable', 'projects': []}
    membership = recorded_membership()
    if membership.repository is None or membership.repository.mode != 'recorded':
        raise InventoryUnavailable('atlas_project_evidence_unavailable')
    linked = anchors(membership.repository)
    if not linked:
        return {'state': 'ok', 'projects': []}
    ordinals, pnus = map(list, zip(*linked))
    with connection() as db:
        editions(db, 'parcel_editions', PARCEL_EDITIONS)
        rows = db.execute("""
            SELECT DISTINCT ON (anchor.source_row) anchor.source_row,
                public.ST_AsGeoJSON(public.ST_Transform(public.ST_PointOnSurface(parcel.geom),4326), 7)
            FROM unnest(%s::integer[], %s::text[]) AS anchor(source_row, pnu)
            JOIN geo.parcels AS parcel ON parcel.pnu=anchor.pnu AND parcel.edition=ANY(%s)
                AND split_part(parcel.edition, '_', 3)=left(parcel.pnu, 2)
            WHERE NOT public.ST_IsEmpty(parcel.geom)
            ORDER BY anchor.source_row, anchor.pnu, parcel.edition
            """, (ordinals, pnus, list(PARCEL_EDITIONS))).fetchall()
    points = {ordinal: json.loads(point)['coordinates'] for ordinal, point in rows}
    if not points:
        return {'state': 'ok', 'projects': []}
    reply = catalog('page_size=100', source_rows=list(points))
    if f"molit:15160169:{reply['source']['sha256']}" != CATALOG_EDITION:
        raise InventoryUnavailable('atlas_project_catalog_edition_mismatch')
    return {'state': 'ok', 'projects': [
        {'record': record, 'position': points[record['source_row']],
         'site_id': REGISTERED_SITE_IDS.get(record['catalog_id'])}
        for record in reply['records']
    ]}
