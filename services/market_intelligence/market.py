"""Comparable prices from an observed transaction edition and reviewed spatial links."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
import re
from statistics import median

from .selection import distance_m, select
from .supply import canonical_name


def lot_pnu(raw):
    parts = [raw.get(key, '') for key in ('sggCd', 'umdCd', 'landCd', 'bonbun', 'bubun')]
    pnu = ''.join(parts)
    return pnu if re.fullmatch(r'\d{10}[12]\d{8}', pnu) and pnu[11:15] != '0000' else None


def road_name(raw):
    road = raw.get('roadNm', '')
    main, sub = (raw.get(key, '') for key in ('roadNmBonbun', 'roadNmBubun'))
    if not road or not re.fullmatch(r'[0-9]+', main) or not re.fullmatch(r'[0-9]+', sub):
        return None
    if not int(main):
        return None
    return f'{road} {int(main)}' + (f'-{int(sub)}' if int(sub) else '')


def normalize_transaction(raw):
    try:
        contracted = date(*(int(raw[key]) for key in ('dealYear', 'dealMonth', 'dealDay')))
        area = Decimal(raw['excluUseAr'])
        amount = int(raw['dealAmount'].replace(',', '')) * 10_000
        year = int(raw['buildYear'])
        if not area.is_finite() or area <= 0 or amount <= 0 or not 1800 <= year <= contracted.year:
            return None
    except (KeyError, ValueError, InvalidOperation):
        return None
    return {'date': contracted, 'area': area, 'price_krw': amount, 'price_per_m2': amount / area,
            'year': year, 'cancelled': raw.get('cdealType', '') not in ('', '-') or
            raw.get('cdealDay', '') not in ('', '-'),
            'name': raw.get('aptNm'), 'transaction_complex_id': raw.get('aptSeq') or None,
            'district': raw.get('sggCd'), 'pnu': lot_pnu(raw), 'road': road_name(raw),
            'floor': raw.get('floor'), 'building': raw.get('aptDong'),
            'deal_type': raw.get('dealingGbn'), 'property_type': 'apartment'}


def candidate_index(records):
    by_lot = defaultdict(list)
    for row in records:
        by_lot[row['pnu']].append(row)
    return by_lot


def match_complex(row, by_lot):
    if not row['transaction_complex_id'] or not row['pnu'] or not canonical_name(row['name']):
        return 'missing_identity_fields', None
    options = by_lot.get(row['pnu'], [])
    if not options:
        return 'pnu_unmatched', None
    same_name = [item for item in options if canonical_name(row['name']) in item['names']]
    if not same_name:
        return 'name_mismatch', None
    same_road = [item for item in same_name if row['road'] and row['road'] in item['roads']]
    if not same_road:
        return 'road_mismatch_or_missing', None
    same_year = [item for item in same_road if item['approval_year'] == row['year']]
    if not same_year:
        return 'year_mismatch_or_missing', None
    ids = {item['reb_id'] for item in same_year}
    if len(ids) != 1:
        return 'ambiguous', None
    return 'cross_source_match', ids.pop()


def quantile(values, p):
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def distribution(values):
    if not values:
        return None
    return {label: int(round(quantile(values, percentile))) for label, percentile in
            [('q1', Decimal('.25')), ('median', Decimal('.5')), ('q3', Decimal('.75'))]}


def summary(rows, *, by_verified_complex):
    grouped = defaultdict(list)
    for row in rows:
        key = row.get('reb_id') if by_verified_complex else row['transaction_complex_id']
        if key:
            grouped[key].append(row['price_per_m2'])
    by_complex = sorted(({'id': key, 'transactions': len(values),
                          'median_krw_per_exclusive_m2': int(round(median(values)))}
                         for key, values in grouped.items()),
                        key=lambda entry: (-entry['transactions'], entry['id']))
    return {'transaction_count': len(rows), 'complex_count': len(grouped), 'complexes': by_complex,
            'largest_complex_transaction_count': by_complex[0]['transactions'] if by_complex else 0,
            'transaction_weighted_krw_per_exclusive_m2': distribution([row['price_per_m2'] for row in rows]),
            'complex_weighted_krw_per_exclusive_m2': distribution([median(values) for values in grouped.values()]),
            'krw_per_target_unit': None}


def evaluate(rows, *, district, center, radius, start, end, snapshot_date, filters, mode):
    selected, _ = select(rows, asof=snapshot_date, snapshot_date=snapshot_date,
                         start=start, district=district, mode=mode, center=center, radius_m=radius,
                         area_min=filters[0], area_max=filters[1], year_min=filters[2],
                         year_max=filters[3], property_type='apartment')
    return summary([row for row in selected if row['date'] <= end], by_verified_complex=mode == 'radius')
