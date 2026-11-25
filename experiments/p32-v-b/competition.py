"""Replay the two APT competition responses against previously captured supply models."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from applyhome import competition_cases
from replay import checked
from supply import provider_key, units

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
    checked(len(rows), capture['pages'][0]['matchCount'], 'collected rows')
    return ('observed' if rows else 'no_rows'), rows


def validate_model_rates(rows, supply):
    """Candidate arithmetic for the two observed residence buckets, not a rate generator."""
    by_order = {(row['key'][-2], row['key'][-1]): row for row in rows}
    order = [(1, '01'), (1, '02'), (2, '01'), (2, '02')]
    checked(set(by_order), set(order), 'sample rank/residence grid')
    cumulative = 0
    for index, step in enumerate(order):
        row = by_order[step]
        count = row['applications']
        checked(count is not None, True, 'observed application count')
        rate = row['rate']
        cumulative += count
        if rate['state'] == 'ratio':
            # All observed numeric rates are first-rank local rates.
            checked(index, 0, 'observed published ratio position')
            expected = (Decimal(count) / supply).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            checked(rate['ratio'], expected, 'first-rank local ratio')
        elif rate['state'] == 'shortfall':
            checked(rate['shortfall_units'], supply - cumulative, 'sequential shortfall')
        else:
            checked(rate['state'], 'not_published', 'provider rate representation')


def analyze_notice(general, special, models):
    general = distinct_rows(general, normalize_general)
    special = distinct_rows(special, normalize_special)
    model_keys = {provider_key(row, model=True): row for row in models}
    checked(None in model_keys, False, 'valid previously observed model keys')
    checked(len(model_keys), len(models), 'unique previously observed model keys')
    notice_types = {(*key[:2], row['HOUSE_TY']): key for key, row in model_keys.items()}
    checked(len(notice_types), len(models), 'unambiguous full housing types')
    checked(set(special), set(notice_types), 'special housing type join')

    by_model = defaultdict(list)
    for key, row in general.items():
        model_key = key[:3]
        checked(row['house_type'], model_keys[model_key]['HOUSE_TY'], 'general model/type join')
        by_model[model_key].append(row)
    checked(set(by_model), set(model_keys), 'general model coverage')

    model_results = []
    for model_key, rows in sorted(by_model.items()):
        original = model_keys[model_key]
        kind = (*model_key[:2], original['HOUSE_TY'])
        special_row = special[kind]
        (supply,) = {row['competition_supply_units'] for row in rows}
        if supply is None or supply == 0:
            raise ValueError('missing or zero denominator in validation sample')
        validate_model_rates(rows, supply)
        regional_counts = [value for category in special_row['categories'].values()
                           for value in category['applications_by_region'].values()]
        allocated = [category['supply_units'] for category in special_row['categories'].values()]
        allocated += [special_row['institution_supply_units'], special_row['transfer_supply_units']]
        if None in allocated or None in regional_counts:
            raise ValueError('missing special supply or regional count in validation sample')
        checked(sum(allocated), special_row['special_supply_units'], 'special category supply sum')
        checked(special_row['special_supply_units'], units(original['SPSPLY_HSHLDCO']),
                'special competition vs announced supply')
        model_results.append({
            'model_key': model_key,
            'house_type': kind[-1],
            'announced_general_units': units(original['SUPLY_HSHLDCO']),
            'competition_general_units': supply,
            'announced_special_units': units(original['SPSPLY_HSHLDCO']),
            'general_residence_rank_rows': sorted(rows, key=lambda row: row['key']),
            'special_row': special_row,
            'general_application_count_sum': sum(row['applications'] for row in rows),
            'special_regional_application_count_sum': sum(regional_counts),
        })
    return {
        'models': model_results, 'general_rows': len(general), 'special_rows': len(special),
        'rate_states': dict(Counter(row['rate']['state'] for row in general.values())),
        'general_zero_application_rows': sum(row['applications'] == 0 for row in general.values()),
        'positive_application_rows_with_unpublished_rate': sum(
            row['applications'] > 0 and row['rate']['state'] == 'not_published' for row in general.values()),
        'special_zero_supply_rows': sum(row['special_supply_units'] == 0 for row in special.values()),
        'totals': {field: sum(row[field] for row in model_results) for field in (
            'announced_general_units', 'competition_general_units', 'announced_special_units',
            'general_application_count_sum', 'special_regional_application_count_sum')},
    }


def summarize(captures, supply):
    results = {}
    rows = {}
    for label, (endpoint, filters, _, _) in competition_cases().items():
        capture = captures[label]
        checked(capture['endpoint'], endpoint, label + ' endpoint')
        checked(capture['filters'], filters, label + ' filters')
        state, rows[label] = capture_rows(capture)
        results[label] = {
            **capture, 'state': state,
            'pages': [{k: v for k, v in page.items() if k != 'rows'} for page in capture['pages']],
        }
        if state == 'unavailable':
            raise ValueError(label + ' cap or provider failure')
        if label.startswith('absent_'):
            checked(state, 'no_rows', label)
        else:
            checked(state, 'observed', label)

    full_local = [row for row in rows['gocheok_general'] if row['RESIDE_SECD'] == '01']
    checked(distinct_rows(rows['gocheok_general_residence'], normalize_general),
            distinct_rows(full_local, normalize_general), 'residence filter vs full sample')
    sites = {}
    for label, supply_key in [('gocheok', 'gocheok_type'), ('choryang', 'choryang_type')]:
        model_capture = supply[supply_key]
        state, model_rows = capture_rows(model_capture)
        checked(state, 'observed', supply_key)
        sites[label] = analyze_notice(rows[label + '_general'], rows[label + '_special'], model_rows)
    return {'captures': results, 'sites': sites}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('competition_capture', type=Path)
    parser.add_argument('supply_capture', type=Path)
    args = parser.parse_args()
    competition = json.loads(args.competition_capture.read_text(encoding='utf-8'))
    supply = json.loads(args.supply_capture.read_text(encoding='utf-8'))
    print(json.dumps(summarize(competition, supply), ensure_ascii=False, indent=2, default=str))


if __name__ == '__main__':
    main()
