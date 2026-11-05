"""Proposed X1/DEV2 seam, not a completed downstream application."""
from .service import VERSION, STATES


def atlas_screening_input(response, *, expected_site_id=None, expected_version=None):
    if response.get('contract_version') != VERSION or response.get('state') not in STATES:
        raise ValueError('incompatible service contract')
    if response['source'] != 'sites':
        raise ValueError('reference layers cannot be promoted to Site')
    records = response['records'] or []
    for site in records:
        if expected_site_id is not None and site['site_id'] != expected_site_id:
            raise ValueError('site identity conflict')
        if expected_version is not None and site['version'] != expected_version:
            raise ValueError('site version conflict')
        for item in site['fields'].values():
            if not {'value', 'evidence'} <= item.keys():
                raise ValueError('field evidence required')
            if item['value'] is None and item['evidence']['status'] != 'unknown':
                raise ValueError('null must be unknown')
            if response['mode'] == 'mock' and item['evidence']['status'] not in ('assumed', 'unknown'):
                raise ValueError('mock cannot claim observed data')
    return {'contract_version': VERSION, 'snapshot_id': response['snapshot_id'],
            'service_state': response['state'], 'sites': records,
            'screening_state': 'needs_data', 'legal_status': 'needs_expert',
            'can_calculate_site_area_or_price': False}
