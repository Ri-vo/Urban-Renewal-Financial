"""Parcel-bound VWorld land-use attributes for Atlas reference display."""
import os
import re

import requests


PNU = re.compile(r'[0-9]{19}')
SOURCE = 'VWorld getLandUseAttr'
ENDPOINT = 'https://api.vworld.kr/ned/data/getLandUseAttr'
KINDS = ('zone', 'district', 'district_unit_plan')


def count(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]+', value):
        return int(value)
    raise ValueError('invalid_record_count')


def text_field(value):
    return (value.strip() or None) if isinstance(value, str) else None


def designation_kind(code):
    # MLIT spatial data standard, land-use code families and plan-area codes.
    if re.fullmatch(r'UQ[A-D][A-Z0-9]{3}', code):
        return 'zone'
    if re.fullmatch(r'UQ[F-P][A-Z0-9]{3}', code):
        return 'district'
    if code in ('UQQ300', 'UQQ310', 'UQQ320'):
        return 'district_unit_plan'
    return None


def designation_result(state, rows=()):
    groups = {kind: {'state': 'empty' if state == 'complete' else state, 'items': []}
              for kind in KINDS}
    for row in rows:
        kind = designation_kind(row['code'] or '')
        if kind:
            group = groups[kind]
            item = {key: value for key, value in row.items() if key != 'pnu'}
            if item not in group['items']:
                group['items'].append(item)
            group['state'] = 'available'
        elif not row['code'] or re.match(r'UQ(?:[A-D]|[F-P]|Q3)', row['code']):
            # An unclassified code in a target family precludes confirming absence.
            for group in groups.values():
                if group['state'] == 'empty':
                    group['state'] = 'unavailable'
    return {
        'source': SOURCE, 'groups': groups, 'state': state,
        'record_count': len(rows) if state == 'complete' else None,
        'records': [{key: value for key, value in row.items() if key != 'pnu'} for row in rows],
    }


def parse_land_use(payload, expected_pnu):
    """Accept a complete NED response for the exact PNU, including explicit zero."""
    if not isinstance(expected_pnu, str) or not PNU.fullmatch(expected_pnu):
        raise ValueError('invalid_pnu')
    try:
        if 'response' in payload or payload.get('error'):
            # The 2D Data envelope is separate from the NED PNU lookup. In
            # particular, its NOT_FOUND response cannot confirm NED absence.
            raise ValueError('unexpected_land_use_envelope')
        land = payload['landUses']
        if land.get('resultCode') not in (None, '', '0', '00', '000') or land.get('error'):
            raise ValueError('land_use_provider_error')
        total = count(land['totalCount'])
        rows = land.get('field', [])
        if rows is None and total == 0:
            rows = []
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list) or total != len(rows):
            raise ValueError('incomplete_land_use_records')
        if any(row['pnu'] != expected_pnu for row in rows):
            raise ValueError('mismatched_land_use_pnu')
        return [
            {
                'pnu': row['pnu'],
                'code': text_field(row.get('prposAreaDstrcCode')),
                'name': text_field(row.get('prposAreaDstrcCodeNm')),
                'relation': text_field(row.get('cnflcAtNm')),
                'reference_date': text_field(row.get('lastUpdtDt')),
            }
            for row in rows
        ]
    except (AttributeError, KeyError, TypeError):
        raise ValueError('invalid_land_use_response') from None


def atlas_credentials():
    return os.environ.get('v_world_api'), os.environ.get('VWORLD_DOMAIN', 'http://localhost')


def lookup_designations(pnu):
    key, domain = atlas_credentials()
    if not key:
        return designation_result('unavailable')
    try:
        response = requests.get(ENDPOINT, params={
            'pnu': pnu, 'format': 'json', 'numOfRows': 100, 'pageNo': 1,
            'key': key, 'domain': domain,
        }, timeout=(2, 4), allow_redirects=False)
        if response.status_code != 200:
            return designation_result('failed')
        return designation_result('complete', parse_land_use(response.json(), pnu))
    except ValueError as error:
        state = 'incomplete' if str(error) == 'incomplete_land_use_records' else 'failed'
        return designation_result(state)
    except requests.RequestException:
        return designation_result('failed')


def spatial_designations(planning):
    """Show supported spatial references; broader NED attribute coverage is unavailable."""
    result = designation_result('unavailable')
    result.update(source='VWorld 계획 공간자료 · PostGIS', state='partial',
                  limitation='공간 교차 참고자료이며 기존 필지별 토지이용 전체 지정·저촉 정보는 미제공',
                  legal_status='reference_only_needs_expert')
    kinds = {'LT_C_UQ111': 'zone', 'LT_C_UQ121': 'district', 'LT_C_UQ123': 'district',
             'LT_C_UPISUQ161': 'district_unit_plan'}
    for layer in planning:
        group = result['groups'][kinds[layer['layer']]]
        for match in layer['matches']:
            item = {'name': match.get('label'), 'code': match.get('code'),
                    'relation': match.get('relation'), 'geometry_quality': match.get('geometry_quality'),
                    'dataset_edition': match.get('dataset_edition')}
            if item not in group['items']:
                group['items'].append(item)
        if group['items']:
            group['state'] = 'partial'
    return result
