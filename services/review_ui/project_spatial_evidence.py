"""Read-only spatial references for one catalog project."""
import json

from psycopg import Error as DatabaseError

from domain.korean_identifiers import canonical_text, validate_pnu
from domain.parcel_geometry import geometry_check
from services.source_geo.edition_refs import Exact
from services.source_geo.regional_catalog import SOURCE_ID, catalog_fields, read_regional_evidence

from .atlas_parcels import InventoryUnavailable
from .atlas_planning import LAYERS
from .atlas_projects import ADDRESS_SOURCE, _regional_location, project_locations
from .atlas_redevelopment_postgres import point_references
from .atlas_reference_parcels import intersect
from .planning_postgres import query as planning_query
from .project_review import CATALOG_ID
from .r8_membership import recorded_membership
from .source_geo_postgres import (
    PostgresParcelInventory, _active_aliases, catalog_snapshot, connection, database_mode, parcel_refs,
)

ZONING = 'LT_C_UQ111'


def _regional_project_location(record):
    location = _regional_location(record)
    if not location:
        return None
    point, evidence = location
    source = record['source']
    address = record['address']['location']
    return point, dict(evidence, source_sha256=source.get('source_sha256'),
                       retrieved_at=source.get('retrieved_at'),
                       location_method=address.get('method'), location_status=address.get('status'))


def _bind_regional_parcel(db, location):
    point, evidence = location
    pnu = validate_pnu(evidence.get('pnu'))
    ref = parcel_refs(db).get(pnu[:2]) if pnu else None
    if ref and db.execute("""
        SELECT EXISTS (
            SELECT 1 FROM geo.parcels
            WHERE pnu=%s AND edition=%s AND NOT public.ST_IsEmpty(geom)
              AND public.ST_Covers(geom, public.ST_Transform(
                  public.ST_SetSRID(public.ST_MakePoint(%s,%s),4326),5186))
        )
    """, (pnu, ref.edition_id, *point)).fetchone()[0]:
        return point, dict(evidence, parcel_edition=ref.edition_id,
                           parcel_source_snapshot=ref.source_snapshot_id, parcel_sha256=ref.sha256)
    return location


def _project_location(catalog_id, edition, ordinal):
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        if edition.startswith(SOURCE_ID + ':'):
            selected = read_regional_evidence(db, catalog_id)
            if not selected:
                return None, None
            row = selected['record']
            raw = catalog_fields(row)
            location = _regional_project_location(row)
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
                        if linked and (location := _regional_project_location(linked['record'])):
                            break
        if location and location[1].get('basis') == 'regional_representative_parcel':
            try:
                with db.transaction():
                    location = _bind_regional_parcel(db, location)
            except (InventoryUnavailable, DatabaseError):
                pass  # A failed cadastral lookup leaves the existing representative point usable.
    basic = dict(fields=raw, catalog_edition=edition, source_url=source_url, reference_date=reference_date)
    return basic, dict(location[1], coordinates=location[0]) if location else None


def _planning(location, boundary):
    pnu, edition = location.get('pnu'), location.get('parcel_edition')
    point = dict(type='Point', coordinates=location['coordinates'])
    if boundary is not None:
        scope = 'reference_boundary'
        inputs = dict(geometry=boundary['geometry'])
    elif pnu and edition:
        scope = 'reference_parcel'
        inputs = dict(pnu=pnu, parcel_edition=edition)
    else:
        scope = 'reference_point'
        inputs = dict(geometry=point)
    try:
        rows = planning_query(tuple(LAYERS), **inputs)
    except (InventoryUnavailable, DatabaseError) as error:
        if scope == 'reference_parcel' and str(error) == 'parcel_selection_stale':
            return _planning(dict(location, parcel_edition=None), None)
        binding = {}
        if scope == 'reference_parcel':
            binding = dict(pnu=pnu, parcel_edition=edition)
        elif scope == 'reference_boundary':
            binding = {key: boundary['properties'][key] for key in ('boundary_id', 'source_version')}
        return [dict(layer=layer, state='unavailable', scope=scope, coverage='unknown',
                     reason=str(error) if isinstance(error, InventoryUnavailable) else 'planning_unavailable',
                     classifications=[], matches=[], **binding) for layer in LAYERS]

    result = []
    for row in rows:
        matches = [feature['properties'] for feature in row['features']
                   if scope == 'reference_point' or feature['properties'].get('relation') in ('contained', 'overlap')]
        properties = (match['source_metadata'].get('properties', {}) for match in matches)
        classifications = sorted({label for item in properties if (label := item.get('dgm_nm') or item.get('uname'))})
        observation = dict(scope=scope, classifications=classifications, matches=matches, **{
            key: value for key, value in row.items() if key not in ('features', 'type')
        })
        if row['state'] == 'ok' and not matches:
            observation['state'] = 'no_result'
        if scope == 'reference_parcel':
            observation.update(pnu=pnu, parcel_edition=edition)
        elif scope == 'reference_boundary':
            observation.update({key: boundary['properties'][key] for key in ('boundary_id', 'source_version')})
        result.append(observation)
    return result


def project_spatial_evidence(catalog_id, *, include_quantities=True):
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
    planning_boundary = None
    if boundary is not None:
        props = boundary['properties']
        check, _ = geometry_check(boundary['geometry'], 'EPSG:4326')
        if not check['valid']:
            result['boundary_state'] = 'invalid_boundary'
        else:
            planning_boundary = boundary
            result['boundary'] = dict(props, area_m2=check['area_m2'], area_crs=check['area_crs'],
                                      scope='reference_boundary', official_boundary_verified=False)
            if include_quantities:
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
    result['planning'] = _planning(location, planning_boundary)
    zoning = next((row for row in result['planning'] if row['layer'] == ZONING), None)
    if zoning:
        result['zoning'] = {key: zoning[key] for key in (
            'state', 'scope', 'coverage', 'classifications', 'partial_reasons', 'dataset_edition',
            'source_url', 'observed_at', 'reference_date', 'legal_status') if key in zoning}
    return result
