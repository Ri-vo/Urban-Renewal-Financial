"""Allocate a notice or standard housing mix to a known general-sale total."""
from copy import deepcopy
from collections import defaultdict
from fractions import Fraction

from domain.quantity import c1_engine as c1


def fill_supply(request, market, fixed, *, use_notice_prices=True, create_price_rows=True,
                preserve_price_rows=False):
    plan, scenario = request['plan'], request['scenario']
    existing = scenario.get('price_rows') or []
    if plan.get('products') is not None or (existing and not preserve_price_rows) or 'housing_units' in fixed:
        return None
    existing_units = defaultdict(int)
    for row in existing:
        if type(row.get('units')) is not int:
            return None
        existing_units[row['type_id']] += row['units']
    total = (plan.get('allocations') or {}).get('general_sale')
    if type(total) is not int or total <= 0:
        return None
    supply = market.get('reviewed_supply') or {}
    prototypes = (supply.get('mix_prototypes') or supply.get('prototypes') or [])
    for prototype in prototypes:
        models = sorted(prototype['models'], key=lambda row: tuple(row['key']))
        if any(not m.get('exclusive_m2') or not m.get('supply_m2') for m in models):
            continue
        ids = [m['key'][-1] for m in models]
        if len(set(ids)) != len(ids):
            continue
        shares = [Fraction(total * (m['general_units'] + m['special_units']),
                           prototype['public_sale_units']) for m in models]
        counts = [int(x) for x in shares]
        order = sorted(range(len(models)), key=lambda i: (counts[i] - shares[i], ids[i]))
        for i in order[:total - sum(counts)]:
            counts[i] += 1
        trial = deepcopy(plan)
        source = prototype['source']
        if not create_price_rows:
            official = source.get('cohort_scope') == 'selected_project'
            if not official or trial.get('evidence_status') == 'unknown':
                trial['evidence_status'] = 'observed' if official else 'assumed'
            kind = 'official' if official else 'expected'
            trial['evidence_ids'].append('|'.join((
                'housing-mix', kind, str(source['edition']), source.get('site', ''),
                str(source.get('notice_key') or source.get('basis') or ''), source['reference_date'],
            )))
        else:
            trial['evidence_status'] = 'assumed'
        trial['products'] = [dict(type_id=k, permit_type_id=k, units=n, allocation='general_sale',
                                  private_m2=str(m['exclusive_m2']), supply_m2=str(m['supply_m2']))
                             for k, n, m in zip(ids, counts, models) if n]
        product_units = {row['type_id']: row['units'] for row in trial['products']}
        if any(product_units.get(key) != units for key, units in existing_units.items()):
            continue
        try:
            c1.calculate(trial)
        except c1.ContractError:
            continue
        if not create_price_rows:
            request['plan'] = trial
            return source
        prices = {k: m.get('max_advertised_price_krw') for k, m in zip(ids, models)}
        price_rows = existing + [
            dict(row_id='ax-notice-' + row['type_id'], type_id=row['type_id'], floor=None,
                 units=row['units'], price_krw=prices[row['type_id']] if
                 use_notice_prices and type(prices[row['type_id']]) is int and prices[row['type_id']] > 0 else None)
            for row in trial['products'] if row['type_id'] not in existing_units]
        if len({row['row_id'] for row in price_rows}) != len(price_rows):
            continue
        request['plan'] = trial
        scenario['price_rows'] = price_rows
        return prototype['source']
    return None


def fill_expected_supply(request, market, fixed=(), *, create_price_rows=True, preserve_price_rows=False):
    options = dict(use_notice_prices=False, create_price_rows=create_price_rows,
                   preserve_price_rows=preserve_price_rows)
    supply = fill_supply(request, market, fixed, **options)
    if supply is not None:
        return supply
    plan = request['plan']
    standard_models = [
        dict(key=['59'], exclusive_m2='59', supply_m2='82', general_units=60, special_units=0),
        dict(key=['84'], exclusive_m2='84', supply_m2='110', general_units=40, special_units=0),
    ]
    standard_source = dict(edition='ax_expected_report_v1', basis='standard_housing_mix_59_84',
                           reference_date=plan['reference_date'], sample_count=0)
    model = dict(models=standard_models, public_sale_units=100, source=standard_source)
    return fill_supply(request, {'reviewed_supply': {'prototypes': [model]}}, fixed, **options)
