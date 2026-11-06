"""Research extension of B1: six independent claims; no product activation."""
import json
import math
import xml.etree.ElementTree as ET
from collections import Counter

from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError, ProjError
from shapely.errors import GEOSException
from shapely.geometry import shape
from shapely.ops import transform
from shapely.validation import explain_validity

from services.data_adapter.service import field, feature_items
from services.data_adapter._r3.processing.normalize import pnu
from services.data_adapter._r3.acquisition.http import classify

VERSION = 'r8-a-v1'


def outcome(status, content, kind):
    """Extend R3 classification for NED attributes; never call valid JSON geometry."""
    base = classify(status, content, kind)
    if status != 200:
        return {**base, 'failure_category': 'permission_denied' if status == 403 else
                'authentication_rejected' if status == 401 else
                'provider_http_failure' if status >= 500 else 'http_error'}
    if base['outcome'] == 'service_error':
        code = base.get('service_code')
        category = {'INVALID_KEY': 'invalid_credentials',
                    'INCORRECT_KEY': 'credential_or_domain_mapping_rejected',
                    'UNAVAILABLE_KEY': 'credential_temporarily_unavailable',
                    'OVER_REQUEST_LIMIT': 'quota_exceeded',
                    'PARAM_REQUIRED': 'request_parameter_error',
                    'INVALID_TYPE': 'request_parameter_error',
                    'INVALID_RANGE': 'request_parameter_error',
                    'SYSTEM_ERROR': 'provider_service_failure'}.get(code, 'service_error')
        return {**base, 'failure_category': category}
    if kind == 'land_attributes':
        try:
            payload = json.loads(content)['landUses']
            code = payload.get('resultCode')
            if code not in ('', None, '0', '00', '000'):
                return {'outcome': 'service_error', 'service_code': code,
                        'failure_category': 'service_error', 'record_count': None}
            rows = payload.get('field', [])
            rows = [rows] if isinstance(rows, dict) else rows
            total = int(payload['totalCount'])
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValueError('invalid rows')
            if total < len(rows) or total < 0 or (total > 0 and not rows):
                raise ValueError('inconsistent total')
            return {'outcome': 'success' if rows else 'empty', 'service_code': code,
                    'record_count': len(rows), 'total_count': total,
                    'truncated': total > len(rows)}
        except (ValueError, KeyError, TypeError):
            return {'outcome': 'invalid_schema', 'service_code': None, 'record_count': None}
    return base


def land_attributes(body, expected_pnu):
    if not pnu(expected_pnu):
        raise ValueError('invalid PNU')
    payload = json.loads(body)['landUses']
    rows = payload.get('field', [])
    rows = [rows] if isinstance(rows, dict) else rows
    if not isinstance(rows, list) or any(r.get('pnu') != expected_pnu for r in rows):
        raise ValueError('PNU mismatch in attributes')
    return rows


def response_crs(body, requested):
    """Reject absent/conflicting response CRS; query parameters are not source proof."""
    value = json.loads(body).get('crs', {}).get('properties', {}).get('name')
    if not value or CRS.from_user_input(value) != CRS.from_user_input(requested):
        raise ValueError('missing_or_conflicting_response_crs')
    return value


def compare_parcel_sets(inferred, official, *, boundary_version=None, schedule_version=None):
    """Independent schedule is required; a spatial join cannot certify itself."""
    if official is None or not boundary_version or boundary_version != schedule_version:
        return {'state': 'blocked', 'complete': None, 'reason': 'missing_or_mismatched_official_schedule_version'}
    if any(not pnu(v) for v in [*inferred, *official]):
        return {'state': 'invalid', 'complete': None, 'reason': 'invalid_pnu'}
    duplicates = sorted(v for v, n in Counter(official).items() if n > 1)
    actual, expected = set(inferred), set(official)
    missing, extra = sorted(expected - actual), sorted(actual - expected)
    return {'state': 'compared', 'complete': not (duplicates or missing or extra),
            'missing': missing, 'extra': extra, 'official_duplicates': duplicates,
            'boundary_version': boundary_version,
            'limitation': 'set comparison only; partial inclusion and schedule authenticity require independent review'}


def layers(body):
    root = ET.fromstring(body)
    result = []
    for element in root.iter():
        if element.tag.split('}')[-1] == 'FeatureType':
            values = {c.tag.split('}')[-1]: c.text for c in element}
            result.append({'name': values.get('Name'), 'title': values.get('Title'),
                           'default_crs': values.get('DefaultSRS') or values.get('DefaultCRS')})
    return result


def geometry_check(geometry, crs):
    """Explicit CRS, XY normalization, finite coordinates, no auto repair."""
    try:
        source = CRS.from_user_input(crs)
        if not isinstance(geometry, dict):
            raise ValueError('missing_geometry')
        obj = shape(geometry)
        if obj.geom_type not in ('Polygon', 'MultiPolygon') or obj.is_empty:
            raise ValueError('nonpolygon_or_empty')
        # Walk ALL coordinates: finite bounds alone cannot exclude internal NaN.
        def finite(coords):
            if isinstance(coords[0], (float, int)):
                return len(coords) >= 2 and all(math.isfinite(x) for x in coords)
            return all(finite(c) for c in coords)
        if not finite(geometry['coordinates']) or not obj.is_valid:
            raise ValueError('invalid_geometry:' + explain_validity(obj))
        wgs = transform(Transformer.from_crs(source, 4326, always_xy=True).transform, obj)
        if not all(math.isfinite(x) for x in wgs.bounds) or not (
                120 < wgs.bounds[0] <= wgs.bounds[2] < 140 and
                30 < wgs.bounds[1] <= wgs.bounds[3] < 45):
            raise ValueError('outside_korea_or_axis_order')
        projected = transform(Transformer.from_crs(source, 5179, always_xy=True).transform, obj)
        return {'valid': True, 'reason': None, 'source_crs': source.to_string(),
                'normalized_crs': 'EPSG:4326', 'area_crs': 'EPSG:5179',
                'area_m2': projected.area, 'geometry_type': obj.geom_type}, wgs
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, CRSError, ProjError, GEOSException) as exc:
        return {'valid': False, 'reason': str(exc), 'source_crs': crs,
                'area_m2': None}, None


def parcel_check(body, expected_pnu, crs):
    response_crs(body, crs)
    features = feature_items(body)
    if not pnu(expected_pnu):
        raise ValueError('invalid PNU')
    exact = [f for f in features if f['properties'].get('pnu') == expected_pnu]
    summary = {'returned': len(features), 'exact_matches': len(exact),
               'matched': False, 'reason': 'empty' if not features else 'mismatch_or_duplicate',
               'source_feature_ids': [f.get('id') for f in exact], 'geometry_effective_at': None,
               'independent_area_error': None}
    if len(exact) != 1 or len(features) != 1:
        return summary, None
    diagnostic, geom = geometry_check(exact[0].get('geometry'), crs)
    summary.update(diagnostic, matched=diagnostic['valid'], reason=diagnostic['reason'])
    return summary, geom


def overlap(parcel, thematic, thematic_crs):
    """Computational intersections only. Boundary touch != positive area membership."""
    result = []
    project = Transformer.from_crs(4326, 5179, always_xy=True).transform
    for f in thematic:
        check, geom = geometry_check(f.get('geometry'), thematic_crs)
        item = {'id': f.get('id'), **check, 'intersection_area_m2': None,
                'parcel_fraction': None, 'relation': 'unvalidated'}
        if geom is not None and parcel is not None:
            a, b = transform(project, parcel), transform(project, geom)
            area = a.intersection(b).area
            item.update(intersection_area_m2=area, parcel_fraction=area / a.area,
                        relation='positive_area' if area > 0 else
                        'touch_only' if a.intersects(b) else 'disjoint')
        result.append(item)
    return result


def transfer(case, entries, bodies):
    """The identical function runs control + both holdouts; missing claims stay null."""
    parcel_entry, land_entry, city_entry = (entries.get(x, {}) for x in ('parcel', 'land', 'city'))
    parcel, geom = ({'matched': False, 'reason': parcel_entry.get('outcome', 'untested')}, None)
    if parcel_entry.get('outcome') in ('success', 'empty'):
        try:
            parcel, geom = parcel_check(bodies['parcel'], case['pnu'], 'EPSG:4326')
        except (ValueError, KeyError, TypeError):
            parcel = {'matched': False, 'reason': 'malformed_or_pnu_mismatch'}
    attributes = []
    attr_reason = land_entry.get('outcome', 'untested')
    if land_entry.get('outcome') in ('success', 'empty'):
        try:
            attributes = land_attributes(bodies['land'], case['pnu'])
            if any(case['address_contains'] not in r.get('ldCodeNm', '') for r in attributes):
                raise ValueError('legal dong mismatch')
            attr_reason = 'retrieved_current_feed_not_legal_applicability' if attributes else 'empty'
        except (ValueError, KeyError, TypeError):
            attributes, attr_reason = [], 'malformed_or_pnu_mismatch'
    city_features = []
    city_reason = city_entry.get('outcome', 'untested')
    if city_entry.get('outcome') in ('success', 'empty'):
        try:
            response_crs(bodies['city'], 'EPSG:4326')
            city_features = feature_items(bodies['city'])
        except (ValueError, KeyError, TypeError):
            city_features = []
            city_reason = 'malformed_or_response_crs_mismatch'
    spatial = overlap(geom, city_features, 'EPSG:4326')
    source = {**land_entry, 'source_version': VERSION + ':' + str(land_entry.get('saved_sha256')),
              'scope': 'one explicitly queried parcel; not complete redevelopment membership'}
    counts = Counter(r.get('cnflcAtNm', 'unknown') for r in attributes)
    claims = {
        'candidate_identity': {'state': 'limited', 'basis': case['identity_basis'],
                               'source_url': case['identity_url'], 'current_verified': False},
        'cadastral_geometry': {'state': 'retrieved' if parcel['matched'] else 'blocked', **parcel},
        'inferred_intersection': {'state': 'computed' if geom is not None and city_features else 'blocked',
                                  'reason': city_reason if not city_features or geom is None else None,
                                  'features': spatial, 'legal_membership': None,
                                  'thematic_properties': [{'id': f.get('id'), **{k: f['properties'].get(k)
                                      for k in ('src_objectid', 'manage_no', 'last_updt_dt', 'src_signgu_code',
                                                'spfc_dstrc_code', 'spfc_dstrc_code_nm', 'ntfc_de', 'job_refrn_cn')}} for f in city_features],
                                  'total_count': city_entry.get('total_count'),
                                  'truncated': city_entry.get('total_count') is None or
                                      city_entry.get('total_count', 0) > len(city_features)},
        'official_boundary': {'state': 'blocked', 'value': None,
                              'reason': 'thematic_polygon_not_independently_bound_to_current_notice_version'},
        'complete_pnu_membership': {'state': 'blocked', 'value': None,
                                    'reason': 'dated_complete_official_schedule_missing'},
        'current_land_use_attributes': {'state': 'retrieved' if attributes else 'blocked',
            'reason': attr_reason, 'row_count': len(attributes), 'total_count': land_entry.get('total_count'),
            'truncated': land_entry.get('truncated'),
            'relation_counts': dict(counts), 'source_update_dates': sorted({r['lastUpdtDt'] for r in attributes if r.get('lastUpdtDt')}),
            'fields': sorted({k for r in attributes for k in r}),
            'geometry_in_attribute_response': any(k.lower() in ('geometry','coordinates','ag_geom') for r in attributes for k in r)}
    }
    return {'case_id': case['id'], 'role': case['role'], 'jurisdiction': case['jurisdiction'],
            'project_type': case['type'], 'pnu': case['pnu'], 'claims': claims,
            'service_outcomes': {k: {n: e.get(n) for n in ('outcome','failure_category','http_status','service_code','record_count','total_count')}
                                 for k,e in entries.items()},
            'data_evidence': {'planning_attributes': field(attributes or None, source, record_id=case['pnu']),
                              'geometry': field(None, source), 'parcel_ids': field(None, source),
                              'legal_site_area_m2': field(None, source)},
            'legal_verdict': 'needs_expert', 'rule_activation': False,
            'rights': 'service_terms_and_commercial_reuse_unverified',
            'spatial_discrepancy_against_official_boundary': 'not_measured',
            'independent_match_accuracy': 'not_measured'}
