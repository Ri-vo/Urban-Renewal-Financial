"""Descriptive checks on the existing P32 comparable samples."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import re
from statistics import median

from .market import distribution

MIN_COMPLEXES = 3
AGE_BANDS = ((0, 5, '0_5'), (6, 10, '6_10'), (11, 20, '11_20'), (21, None, '21_plus'))


def price_summary(rows, area):
    groups = defaultdict(list)
    for row in rows:
        groups[row['reb_id']].append(row['price_per_m2'] * area)
    weights = [len(values) for values in groups.values()]
    supported = len(groups) >= MIN_COMPLEXES
    return {
        'state': 'observed' if supported else 'insufficient_sample',
        'transaction_count': len(rows), 'complex_count': len(groups),
        'largest_complex_share': round(max(weights) / len(rows), 4) if weights else None,
        'raw_observed_krw': distribution([Decimal(r['price_krw']) for r in rows]),
        'transaction_weighted_krw': distribution([value for group in groups.values() for value in group])
        if supported else None,
        'complex_weighted_krw': distribution([median(group) for group in groups.values()]) if supported else None,
        'observed_start': min(r['date'] for r in rows).isoformat() if rows else None,
        'observed_end': max(r['date'] for r in rows).isoformat() if rows else None,
    }


def floor_comparison(rows):
    strata = defaultdict(lambda: ([], []))
    excluded = Counter()
    for row in rows:
        value = str(row.get('floor'))
        if not re.fullmatch(r'-?[0-9]{1,3}', value):
            excluded['unknown_floor'] += 1
            continue
        floor = int(value)
        if floor < 1 or 6 <= floor <= 9:
            excluded['outside_floor_bands'] += 1
            continue
        when = row['date']
        key = row['reb_id'], row['area'], when.year, (when.month - 1) // 3
        strata[key][int(floor >= 10)].append(row['price_krw'])
    effects = defaultdict(list)
    counts = Counter()
    for key, (low, high) in strata.items():
        if min(len(low), len(high)) < 2:
            continue
        effects[key[0]].append(Decimal(median(high)) / Decimal(median(low)) * 100 - 100)
        counts.update(matched_strata=1, low_floor_trades=len(low), high_floor_trades=len(high))
    supported = len(effects) >= MIN_COMPLEXES
    return {
        'state': 'observed_association' if supported else 'insufficient_sample',
        'basis': 'floors 10+ versus 1–5, exact complex and exclusive area, same contract quarter',
        'minimum_per_floor_band_per_stratum': 2, 'minimum_complexes': MIN_COMPLEXES,
        'complex_count': len(effects), **dict.fromkeys(('matched_strata', 'low_floor_trades', 'high_floor_trades'), 0),
        **counts, 'exclusions': dict(excluded),
        'complex_balanced_median_difference_pct': round(float(median(
            [median(values) for values in effects.values()])), 2) if supported else None,
    }


def range_diagnostics(primary, age_scope, recent_6, recent_12, area):
    bands = {}
    for low, high, label in AGE_BANDS:
        bands[label] = price_summary([
            r for r in age_scope if (age := r['date'].year - r['year']) >= low
            and (high is None or age <= high)
        ], area)
    counts = Counter(r['reb_id'] for r in primary)
    dominant = sorted(key for key, count in counts.items() if count == max(counts.values()))
    without_dominant = [r for r in primary if r['reb_id'] not in dominant]
    # Both subsets use the same watched complexes and disjoint six-month periods.
    cutoff = min((r['date'] for r in recent_6), default=None)
    earlier = [r for r in recent_12 if cutoff is None or r['date'] < cutoff]
    common = {r['reb_id'] for r in recent_6} & {r['reb_id'] for r in earlier}
    return {
        'building_age_at_contract_years': bands,
        'age_scope': {'radius_m': 1000, 'area_tolerance_m2': 5, 'months': 24,
                      'minimum_build_year': None, 'basis': 'contract year minus reported construction year'},
        'floor': floor_comparison(primary),
        'without_largest_complexes': {'excluded_complex_ids': dominant,
                                      'excluded_transactions': len(primary) - len(without_dominant),
                                      **price_summary(without_dominant, area)},
        'recency_common_complexes': {'complex_count': len(common),
                                    'previous_6m': price_summary([r for r in earlier if r['reb_id'] in common], area),
                                    'latest_6m': price_summary([r for r in recent_6 if r['reb_id'] in common], area)},
    }


def sale_benchmark(sample, price, published, end, months):
    last_day = date.fromisoformat(end)
    year, month = divmod(last_day.year * 12 + last_day.month - months, 12)
    start = date(year, month + 1, 1).isoformat()
    first, last = sample.get('observed_start', sample.get('observation_start')), sample.get(
        'observed_end', sample.get('observation_end'))
    observed = sample.get('transaction_weighted_krw', sample.get('normalized_price_distribution_krw'))
    if not published:
        relation = 'publication_date_unavailable'
    elif published < start:
        relation = 'notice_before_window'
    elif published > end:
        relation = 'notice_after_window'
    else:
        relation = 'notice_within_window'
    return {
        'state': 'observed_comparison' if observed else 'insufficient_sample',
        'contract_window': [start, end], 'actual_contract_dates': [first, last],
        'notice_relative_to_window': relation, 'complex_count': sample.get('complex_count', 0),
        'transaction_count': sample.get('transaction_count', 0),
        'resale_normalized_krw': observed,
        'announced_max_vs_resale_median_pct': round(float((Decimal(price) / observed['median'] - 1) * 100), 2)
        if observed and observed['median'] else None,
        'announced_max_vs_resale_iqr': (
            'above' if price > observed['q3'] else 'below' if price < observed['q1'] else 'within'
        ) if observed else None,
    }


def sale_comparisons(housing, supply, issuer_notice):
    comparisons = []
    models = housing.get('models', {})
    editions = []
    for notice in supply['announcements']:
        if notice.get('state') != 'observed':
            continue
        editions.append({
            'notice_id': notice['key'], 'publication_date': notice.get('published_date'),
            'supply_kind': notice.get('kind'), 'offered_units': notice.get('notice_supply_units'),
            'supply_conditions': 'ApplyHome announced maximum for the specified offering round and housing type.',
            'models': {m['house_type']: {
                'exclusive_m2': m['exclusive_m2'], 'max_krw': m['max_advertised_price_krw'],
                'general_units': m['general_units'], 'special_units': m['special_units'],
                'provenance': m['provenance'],
            } for m in notice['models'] if m.get('state') == 'observed' and m.get('max_advertised_price_krw')},
        })
    if issuer_notice:
        editions.append(issuer_notice)
    for notice in editions:
        for kind, official in notice['models'].items():
            model = models.get(kind)
            if not model or official.get('exclusive_m2') is None or Decimal(official['exclusive_m2']) != Decimal(
                    model['target_exclusive_m2']):
                continue
            public_date = notice['publication_date']
            price = official['max_krw']
            end = housing['observation_end']
            windows = {'primary_24m': ('primary', 24), 'primary_recent_6m': ('recent_6m', 6),
                       'relaxed_24m': ('relaxed', 24)}
            resale = {label: sale_benchmark(model['comparisons'][scope], price, public_date, end, months)
                      for label, (scope, months) in windows.items()}
            age = model.get('range_diagnostics', {}).get('building_age_at_contract_years', {}).get('0_5')
            if age:
                resale['nearby_age_0_5_24m'] = sale_benchmark(age, price, public_date, end, 24)
            comparisons.append({
                'house_type': kind, 'announced_price_definition': 'maximum_announced_base_supply_price',
                'announced': {**{k: v for k, v in notice.items() if k != 'models'}, **official},
                'resale_price_definition': 'observed_existing_apartment_resale_prices_scaled_to_target_area',
                'comparisons': resale,
            })
    return {'state': 'observed' if comparisons else 'unavailable', 'rows': comparisons,
            'limitation': 'Different price and supply definitions. Differences are descriptive and not a recommended price.'}
