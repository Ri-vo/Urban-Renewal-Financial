"""Replay the two APT competition responses against previously captured supply models."""
from decimal import Decimal
import re

from .supply import provider_key, units

REGIONS = ('CRSPAREA', 'CTPRVN', 'ETC_AREA')
SPECIAL_CATEGORIES = {
    'MNYCH': 'MNYCH_HSHLDCO', 'NWWDS_NMTW': 'NWWDS_NMTW_HSHLDCO',
    'LFE_FRST': 'LFE_FRST_HSHLDCO', 'YGMN': 'YGMN_HSHLDCO',
    'NWBB_NWBBSHR': 'NWBB_NWBBSHR_HSHLDCO', 'OPS': 'OLD_PARNTS_SUPORT_HSHLDCO',
}
NON_REGIONAL = ('INSTT_RECOMEND_DCSN_CNT', 'INSTT_RECOMEND_PREPAR_CNT',
                'TRANSR_INSTT_ENFSN_CNT')


def parse_rate(value):
    result = {'raw': value, 'state': 'unavailable', 'ratio': None, 'shortfall_units': None}
    if not isinstance(value, str):
        return result
    value = value.strip()
    if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value):
        result.update(state='ratio', ratio=Decimal(value))
    elif match := re.fullmatch(r'\(△([0-9]+)\)', value):
        result.update(state='shortfall', shortfall_units=int(match[1]))
    elif value == '-':
        result['state'] = 'not_published'
    return result


def normalize_general(row):
    rank = units(row.get('SUBSCRPT_RANK_CODE'))
    residence = row.get('RESIDE_SECD')
    model = provider_key(row, model=True)
    key = (*model, rank, residence) if model and rank and isinstance(residence, str) and residence else None
    return {'key': key, 'house_type': row.get('HOUSE_TY'), 'residence_name': row.get('RESIDE_SENM'),
            'competition_supply_units': units(row.get('SUPLY_HSHLDCO')),
            'applications': units(row.get('REQ_CNT')), 'rate': parse_rate(row.get('CMPET_RATE'))}


def normalize_special(row):
    notice = provider_key(row)
    house_type = row.get('HOUSE_TY')
    key = (*notice, house_type) if notice and isinstance(house_type, str) and house_type else None
    categories = {
        category: {'supply_units': units(row.get(supply_field)),
                   'applications_by_region': {
                       region: units(row.get(f'{region}_{category}_CNT')) for region in REGIONS}}
        for category, supply_field in SPECIAL_CATEGORIES.items()
    }
    return {'key': key, 'special_supply_units': units(row.get('SPSPLY_HSHLDCO')),
            'categories': categories,
            'institution_supply_units': units(row.get('INSTT_RECOMEND_HSHLDCO')),
            'transfer_supply_units': units(row.get('TRANSR_INSTT_ENFSN_HSHLDCO')),
            'non_regional_counts': {name: units(row.get(name)) for name in NON_REGIONAL},
            'result_status': row.get('SUBSCRPT_RESULT_NM')}


def distinct_rows(rows, normalizer):
    indexed = {}
    for source in rows:
        row = normalizer(source)
        key = row['key']
        if key is None or key in indexed:
            raise ValueError('missing or duplicate row key')
        indexed[key] = row
    return indexed


def capture_rows(capture):
    if not capture['complete']:
        return 'unavailable', []
    rows = [row for page in capture['pages'] for row in page['rows']]
    if len(rows) != capture['pages'][0]['matchCount']:
        raise ValueError('incomplete collection')
    return ('observed' if rows else 'no_rows'), rows
