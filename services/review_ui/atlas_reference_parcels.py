
"""Read-only Atlas spatial observations derived from an exact NED reference object."""
from functools import lru_cache
from hashlib import sha256
import json
import re
from urllib.parse import parse_qs, urlencode

from shapely.errors import GEOSException

from domain.parcel_geometry import geometry_check, polygon_overlap
from domain.site_parcel_membership import valid_pnu
from .atlas_parcels import InventoryUnavailable, collection, membership_query, parcel_membership, parse_viewport
from .atlas_redevelopment import reference_id
from .r8_membership import PROJECTION, PROJECTION_SHA, R8, REPORTS, checked_json

PARCEL_LIMIT = 3000
REFERENCE_LIMITS = [
    'Reference intersections only. Official boundary, incorporation and completeness require independent evidence.',
    'Source update metadata does not establish the legally effective edition.',
]


@lru_cache(maxsize=1)
def reviewed_reference():
    """Exactly the R8-C identity review paired with the Guwol follow-up reference."""
    try:
        projection = checked_json(PROJECTION, PROJECTION_SHA)
        file = 'reports/official_case_resolution.json'
        resolution = checked_json(R8 / file, REPORTS[file])
        row = next(row for row in resolution['cases'] if row['source_row'] == projection['source_row'])
        if row['official_registry']['project_id'] != projection['official_registry_id']:
            return None
        ref = row['reference_GIS']
        layer, manage, object_id = ref['stable_source_object_id'].split('|')
        file = 'reports/official_partial_parcel_crosscheck.json'
        partial = checked_json(R8 / file, REPORTS[file])
        if partial['source_row'] != row['source_row'] or partial['notice_version'] != 'incheon:2025-309':
            return None
        south, west, north, east, crs = partial['geometry_source_request']['params']['bbox'].split(',')
        if crs != 'EPSG:4326':
            return None
        return {
            'site_id': projection['catalog_id'], 'boundary_id': reference_id(layer, object_id, manage),
            'query': urlencode({'bbox': ','.join((west, south, east, north)), 'zoom': 17}),
            'last_updt_dt': ref['properties']['last_updt_dt'], 'ntfc_de': ref['properties']['ntfc_de'],
            'notice_version': partial['notice_version'],
            'expected_pnus': tuple(sorted(row['pnu'] for row in partial['records'])),
            'residential_area_m2': partial['listed_residential_area_m2'],
            'published_zone_area_m2': partial['published_zone_area_m2'],
        }
    except (OSError, ValueError, KeyError, IndexError, TypeError, StopIteration):
        return None


def _association(props, reviewed):
    if reviewed and props['boundary_id'] == reviewed['boundary_id']:
        if any(props.get(key) != reviewed[key] for key in ('last_updt_dt', 'ntfc_de')):
            return {'state': 'version_conflict', 'site_id': None, 'source_version': reviewed['notice_version']}
        return {'state': 'provisional', 'site_id': reviewed['site_id'], 'source_version': reviewed['notice_version']}
    return {'state': 'unbound', 'site_id': None, 'source_version': None}


def _comparison(reviewed, candidates, partial_pnus):
    expected, actual = set(reviewed['expected_pnus']), set(candidates)
    return {
        'scope': 'recorded_residential_table_only',
        'residential_area_m2': float(reviewed['residential_area_m2']),
        'published_zone_area_m2': float(reviewed['published_zone_area_m2']),
        'matching': sorted(expected & actual), 'missing': sorted(expected - actual), 'extra': sorted(actual - expected),
        'partially_intersecting': sorted(partial_pnus),
    }


def intersect(boundary, dataset, inventory, membership, *, boundary_state, association, reviewed=None):
    """Evaluate only the bounded cadastral inventory returned for this polygon."""
    geometry, props = boundary['geometry'], boundary['properties']
    check, boundary_shape = geometry_check(geometry, 'EPSG:4326')
    common = dict(boundary=boundary, boundary_id=props['boundary_id'], source_version=props['source_version'],
                  boundary_source=dataset, association=association, area_crs='EPSG:5179',
                  official_membership_verified=False)
    if not check['valid']:
        return collection(state='invalid_boundary', limitations=REFERENCE_LIMITS, **common)
    west, south, east, north = boundary_shape.bounds
    if east - west > 0.1 or north - south > 0.1:
        return collection(state='boundary_too_large', limitations=REFERENCE_LIMITS, **common)
    try:
        cadastral = inventory()
        result = cadastral.viewport(boundary_shape.bounds, PARCEL_LIMIT + 1)
    except InventoryUnavailable:
        result = None
    except Exception:
        return collection(state='parcel_query_failed', limitations=REFERENCE_LIMITS, **common)
    if result is None:
        return collection(state='parcel_unavailable', limitations=REFERENCE_LIMITS, **common)
    rows, coverage, sources = result
    common['parcel_inventory'] = {'mode': getattr(cadastral, 'inventory_mode', None),
                                  'extract_sha256': getattr(cadastral, 'content_sha256', None)}
    # A capped query may return a different subset on retry. Do not publish that subset.
    if len(rows) > PARCEL_LIMIT:
        return collection(state='parcel_limit', coverage=coverage, parcel_sources=sources,
                          limitations=[*REFERENCE_LIMITS, 'Parcel feature limit exceeded.'], **common)
    records, features, candidates, partial_pnus = [], [], [], []
    editions = {}
    for source in sources:
        editions.setdefault(source['region'], set()).add(source['source_edition'])
    grouped = {}
    for row in rows:
        pnu = row.get('properties', {}).get('pnu')
        grouped.setdefault(valid_pnu(pnu), []).append(row)
    for pnu, group in sorted(grouped.items(), key=lambda item: item[0] or ''):
        row = group[0]
        properties = row.get('properties', {})
        region = pnu[:2] if pnu else None
        region_editions = editions.get(region, set())
        edition = properties.get('source_edition')
        record = dict(pnu=pnu, source_edition=edition, relation='invalid', intersection_area_m2=None, parcel_fraction=None)
        if not pnu or len(group) != 1:
            record['reason'] = 'invalid_or_duplicate_pnu'
        elif len(region_editions) != 1 or edition not in region_editions or properties.get('region') != region:
            record['reason'] = 'unverified_or_conflicting_parcel_edition'
        else:
            parcel_check, parcel = geometry_check(row.get('geometry'), 'EPSG:4326')
            if not parcel_check['valid']:
                record['reason'] = 'invalid_parcel_geometry'
            else:
                try:
                    record.update(polygon_overlap(parcel, boundary_shape))
                except GEOSException:
                    record['reason'] = 'intersection_failed'
        records.append(record)
        if record['relation'] != 'positive_area':
            continue
        candidates.append(pnu)
        if record['partial_parcel']:
            partial_pnus.append(pnu)
        feature = parcel_membership(row, membership) if membership is not None else row
        feature['properties'] = {**feature['properties'], 'computed_reference_overlap': record}
        features.append(feature)

    limitations = list(REFERENCE_LIMITS)
    if coverage != 'full':
        limitations.append('The cadastral inventory does not establish full polygon coverage.')
    if boundary_state != 'ok':
        limitations.append('The provider boundary viewport response was partial.')
    if any(row['relation'] == 'invalid' for row in records):
        limitations.append('Some cadastral rows could not be validated.')
    state = 'partial' if len(limitations) > len(REFERENCE_LIMITS) else 'ok'
    comparison = _comparison(reviewed, candidates, partial_pnus) if reviewed and association['state'] == 'provisional' else None
    return collection(
        features, state=state, coverage=coverage, parcel_sources=sources, limitations=limitations,
        candidate_pnus=candidates, candidate_set_sha256=sha256(json.dumps(candidates, separators=(',', ':')).encode()).hexdigest(),
        intersections=records, comparison=comparison,
        intersection_area_sum_m2=sum(row['intersection_area_m2'] for row in records
                                     if row['relation'] == 'positive_area'), **common,
    )


def query(query_string, *, boundaries, inventory, membership, exact_boundaries=None):
    params = parse_qs(query_string, keep_blank_values=True, strict_parsing=True, max_num_fields=4)
    reviewed = reviewed_reference()
    if set(params) == {'site_id'}:
        site_id = membership_query(query_string, keys={'site_id'})['site_id']
        empty = dict(queried_site_id=site_id, official_membership_verified=False)
        if reviewed is None or site_id != reviewed['site_id']:
            return collection(state='unbound', **empty)
        boundary_id, expected_version, viewport = reviewed['boundary_id'], None, reviewed['query']
    else:
        if set(params) != {'boundary_id', 'source_version', 'bbox', 'zoom'} or any(len(values) != 1 for values in params.values()):
            raise ValueError('invalid_reference_intersection_query')
        boundary_id, expected_version = params['boundary_id'][0], params['source_version'][0]
        if not re.fullmatch(r'vworld-ned:[a-f0-9]{64}', boundary_id) or not re.fullmatch(r'[a-f0-9]{64}', expected_version):
            raise ValueError('invalid_reference_identity')
        viewport = urlencode({key: params[key][0] for key in ('bbox', 'zoom')})
        parse_viewport(viewport)
        empty = dict(queried_site_id=None, boundary_id=boundary_id, official_membership_verified=False)

    response = (exact_boundaries(viewport, boundary_id, expected_version)
                if exact_boundaries is not None else boundaries(viewport))
    if response['state'] == 'version_conflict':
        return collection(state='version_conflict', **empty)
    if response['state'] not in ('ok', 'partial'):
        return collection(state='boundary_unavailable', reference_state=response['state'],
                          boundary_source=response.get('provenance'), **empty)
    matched = [feature for feature in response['features'] if feature['properties']['boundary_id'] == boundary_id]
    if expected_version:
        exact = [feature for feature in matched if feature['properties']['source_version'] == expected_version]
        if not exact and matched:
            return collection(state='version_conflict', **empty)
        matched = exact
    elif reviewed and len(matched) > 1:
        matched = [feature for feature in matched if _association(feature['properties'], reviewed)['state'] == 'provisional']
    if len(matched) != 1:
        return collection(state='boundary_unavailable', reference_state='missing_or_ambiguous', **empty)
    boundary = matched[0]
    props = boundary['properties']
    association = _association(props, reviewed)
    if (expected_version and props['source_version'] != expected_version
            or expected_version is None and association['state'] != 'provisional'):
        return collection(state='version_conflict', **empty)
    result = intersect(boundary, response.get('provenance'), inventory, membership, boundary_state=response['state'],
                       association=association, reviewed=reviewed)
    return {**result, 'queried_site_id': empty['queried_site_id']}
