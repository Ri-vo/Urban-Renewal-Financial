"""Read-only spatial references for one catalog project."""
import json

from psycopg import Error as DatabaseError

from domain.korean_identifiers import canonical_text
from domain.parcel_geometry import geometry_check
from services.source_geo.edition_refs import Exact
from services.source_geo.regional_catalog import SOURCE_ID, catalog_fields, read_regional_evidence

from .atlas_parcels import InventoryUnavailable
from .atlas_projects import ADDRESS_SOURCE, _regional_location, project_locations
from .atlas_redevelopment_postgres import point_references
from .atlas_reference_parcels import intersect
from .planning_postgres import query as planning_query
from .project_review import CATALOG_ID
from .r8_membership import recorded_membership
from .source_geo_postgres import (
    PostgresParcelInventory, _active_aliases, catalog_snapshot, connection, database_mode,
)

ZONING = 'LT_C_UQ111'


def _project_location(catalog_id, edition, ordinal):
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        if edition.startswith(SOURCE_ID + ':'):
            selected = read_regional_evidence(db, catalog_id)
            if not selected:
                return None, None
            row = selected['record']
            raw = catalog_fields(row)
            location = _regional_location(row)
            source_url, reference_date = row['source']['source_url'], row['source']['reference_date']
        else:
            manifest, source, snapshot, _ = catalog_snapshot(db, selection=Exact(edition))
            row = db.execute(
                'SELECT attributes FROM catalog.redevelopment_projects WHERE snapshot_id=%s AND source_row=%s',
                (snapshot, ordinal),
            ).fetchone()
            if not row:
                return None, None
            raw, = row
            source_url, reference_date = source['url'], source['reference_date']
            workbook = next((item for item in manifest if item['file'] == ADDRESS_SOURCE), None)
            try:
                membership = recorded_membership().repository
            except InventoryUnavailable:
                membership = None
            points, _, _ = project_locations(
                db, [(ordinal, raw)], source, workbook, snapshot, membership, restrict_rows=True,
            )
            point = points.get(ordinal)
            location = (json.loads(point[0])['coordinates'], point[1]) if point else None
            if not location:
                try:
                    _, regional, regional_edition, _ = catalog_snapshot(db, regional=True)
                except InventoryUnavailable:
                    regional = None
                if regional:
                    _, aliases = _active_aliases(db, snapshot, regional)
                    for regional_row in aliases.get(ordinal, ()):
                        linked = read_regional_evidence(db, f'{regional_edition}:{regional_row}')
                        if linked and (location := _regional_location(linked['record'])):
                            break
    basic = dict(fields=raw, catalog_edition=edition, source_url=source_url, reference_date=reference_date)
    return basic, dict(location[1], coordinates=location[0]) if location else None


def _zoning(location, geometry):
    pnu, edition = location.get('pnu'), location.get('parcel_edition')
    if geometry is not None:
        scope = 'reference_boundary'
        inputs = dict(geometry=geometry)
    elif pnu and edition:
        scope = 'reference_parcel'
        inputs = dict(pnu=pnu, parcel_edition=edition)
    else:
        scope = 'reference_point'
        inputs = dict(geometry=dict(type='Point', coordinates=location['coordinates']))
    try:
        row, = planning_query((ZONING,), **inputs)
    except (InventoryUnavailable, DatabaseError):
        return dict(state='unavailable', scope=scope, coverage='unknown')
    properties = (
        feature['properties']['source_metadata'].get('properties', {})
        for feature in row['features']
        if scope == 'reference_point' or feature['properties'].get('relation') in ('contained', 'overlap')
    )
    classifications = sorted({label for item in properties if (label := item.get('dgm_nm') or item.get('uname'))})
    return dict(scope=scope, classifications=classifications, **{
        key: row[key] for key in ('state', 'coverage', 'partial_reasons', 'dataset_edition',
                                  'source_url', 'observed_at', 'reference_date', 'legal_status')
    })


def project_spatial_evidence(catalog_id):
    """Produce reference observations without a viewport or review session."""
    if not isinstance(catalog_id, str) or not CATALOG_ID.fullmatch(catalog_id):
        raise ValueError('invalid_catalog_id')
    edition, _, row = catalog_id.rpartition(':')
    result = dict(catalog_id=catalog_id, catalog_edition=edition)
    if not database_mode():
        return dict(result, state='unavailable')
    try:
        basic, location = _project_location(catalog_id, edition, int(row))
    except (InventoryUnavailable, DatabaseError):
        return dict(result, state='unavailable')
    if basic is None:
        return dict(result, state='project_unavailable')

    fields = basic['fields']
    jurisdiction = dict(state='catalog_observed', scope='catalog_administrative_jurisdiction',
                        province=canonical_text(fields.get('시도')), district=canonical_text(fields.get('시군구')),
                        source_url=basic['source_url'], catalog_edition=edition)
    result.update(jurisdiction=jurisdiction)
    if not location:
        return dict(result, state='location_unavailable')
    result.update(state='ready', location=location)
    try:
        resolution, boundary = point_references(location['coordinates'])
    except (InventoryUnavailable, DatabaseError):
        resolution, boundary = 'unavailable', None
    result['boundary_state'] = resolution
    geometry = None
    if boundary is not None:
        props = boundary['properties']
        check, _ = geometry_check(boundary['geometry'], 'EPSG:4326')
        if not check['valid']:
            result['boundary_state'] = 'invalid_boundary'
        else:
            geometry = boundary['geometry']
            result['boundary'] = dict(props, area_m2=check['area_m2'], area_crs=check['area_crs'],
                                      scope='reference_boundary', official_boundary_verified=False)
            overlap = intersect(
                boundary, props, PostgresParcelInventory, None, boundary_state='ok',
                association=dict(state='unbound', site_id=None, source_version=None),
            )
            parcels = {key: overlap[key] for key in ('state', 'coverage', 'parcel_sources', 'limitations',
                                                      'intersection_area_sum_m2') if key in overlap}
            if 'candidate_pnus' in overlap:
                parcels['observed_count'] = len(overlap['candidate_pnus'])
            result['parcels'] = dict(parcels, scope='positive_area_reference_intersection',
                                     area_crs=check['area_crs'], official_membership_verified=False)
    result['zoning'] = _zoning(location, geometry)
    return result
