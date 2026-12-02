"""Display-only anchors for catalog projects with a recorded parcel identity."""
import json

from .atlas_parcels import InventoryUnavailable
from .r8_membership import recorded_membership
from .source_geo_postgres import PARCEL_EDITIONS, catalog, connection, database_mode, editions
from .evidence_packets import r6_packets

MAX_ANCHORS = 100


def unique_bindings(rows):
    sites, catalogs = {}, {}
    for site, catalog_id in rows:
        sites.setdefault(site, set()).add(catalog_id)
        catalogs.setdefault(catalog_id, set()).add(site)
    return {site: next(iter(values)) for site, values in sites.items()
            if len(values) == 1 and len(catalogs[next(iter(values))]) == 1}


def anchors(repository, catalog_edition, registered_catalog_ids):
    """Use exact evidence links only. A parcel point represents a recorded vicinity."""
    linked = set()
    for row in repository.evidence():
        if row.pnu_identity.status != 'success':
            continue
        if row.official_schedule.status != 'success' and row.reference_overlap.status != 'success' and not row.legacy_candidate:
            continue
        catalog_id = registered_catalog_ids.get(row.site_id, row.site_id)
        prefix, _, source_row = catalog_id.rpartition(':')
        if prefix == catalog_edition and source_row.isascii() and source_row.isdecimal():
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
    with connection() as db:
        manifest, _, _ = r6_packets(db)
        source = next(item for item in manifest if item['file'] == 'molit.csv')
        catalog_edition = 'molit:15160169:' + source['sha256']
        bindings = unique_bindings(db.execute("""SELECT site_key,source_key FROM catalog.site_identity_links
            WHERE relation_status='reviewed_project_identity'""").fetchall())
    linked = anchors(membership.repository, catalog_edition, bindings)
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
    if f"molit:15160169:{reply['source']['sha256']}" != catalog_edition:
        raise InventoryUnavailable('atlas_project_catalog_edition_mismatch')
    return {'state': 'ok', 'projects': [
        {'record': record, 'position': points[record['source_row']],
         'site_id': {catalog_id: site for site, catalog_id in bindings.items()}.get(record['catalog_id'])}
        for record in reply['records']
    ]}
