"""P33 researcher-facing contract on the DEV1 monthly engine."""
from copy import deepcopy
from fractions import Fraction

from domain.finance import dev1_model as dev1

VERSION = 'p33-financial-1'
MAX_POINTS = 257
DIRECTIONS = {
    'sale_price_krw': 'min',
    'construction_rate_krw_m2': 'max',
    'construction_total_krw': 'max',
    'annual_rate_bps': 'max',
}
METRICS = {
    'revenue', 'cost_before_finance', 'scoped_margin_before_finance', 'scoped_margin_after_finance',
    'finance_cost', 'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio',
    'additional_funding_required', 'remaining_funds', 'maximum_cash_deficit', 'closing_cash',
    'financing_sufficient', 'terminal_debt_unpaid', 'maturity_unpaid',
}
RATIO_METRICS = {'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio'}


def forward(model):
    """Compute a fresh binding for the complete pricing envelope."""
    required = ('version', 'request', 'construction_total')
    if isinstance(model, dict) and 'general_sale_weights' in model:
        required += ('general_sale_weights',)
    dev1.shape(model, required, 'p33')
    if model['version'] != VERSION:
        raise dev1.ContractError('unsupported_p33_version')
    request, total = model['request'], model['construction_total']
    return dev1.calculate_fresh(request, construction_total=total,
                                general_sale_weights=model.get('general_sale_weights'))


def _fraction(ratio):
    if not isinstance(ratio, dict):
        return None
    n, d = ratio.get('numerator'), ratio.get('denominator')
    return Fraction(n, d) if type(n) is int and type(d) is int and d > 0 else None


def metric(result, name):
    if result['status'] == 'blocked_missing_inputs':
        value = result.get('scoped_metrics', {}).get(name)
        return _fraction(value) if name in RATIO_METRICS else value
    if result['status'] != 'calculated':
        return None
    if name in ('revenue', 'cost_before_finance', 'scoped_margin_before_finance', 'scoped_margin_after_finance',
                'finance_cost', 'additional_funding_required', 'remaining_funds'):
        return result['economics'][name]
    if name in RATIO_METRICS:
        return _fraction(result['economics'].get(name))
    if name == 'maturity_unpaid':
        return any(row['maturity_unpaid'] for row in result['periods'])
    return result[name]


def candidate(model, variable, value, price_row):
    updated = deepcopy(model)
    _set_candidate(updated, variable, value, price_row)
    return updated


def _set_candidate(updated, variable, value, price_row):
    request = updated['request']
    scope = request['budget']['base_evidence']
    note = 'P33 candidate assumption; previous evidence is baseline context only.'
    if variable == 'sale_price_krw':
        rows = request['scenario']['price_rows']
        if not rows or type(price_row) is not int or not 0 <= price_row < len(rows):
            raise dev1.ContractError('price_row_unavailable')
        rows[price_row]['price_krw'] = value
        scope['general_sale'].update(status='assumed', note=note)
    elif variable == 'construction_rate_krw_m2':
        request['scenario']['construction_rate_krw_m2'] = str(value)
        scope['construction'].update(status='assumed', note=note)
    else:
        target = (updated['construction_total'] if variable == 'construction_total_krw' else
                  request['finance']['loan']['annual_rate_bps'])
        if not isinstance(target, dict):
            raise dev1.ContractError('variable_evidence_unavailable')
        target.update(value=value, status='assumed', note=note)


def search(model, variable, lower, upper, step, targets, *, price_row=0, checkpoint=None, evaluator=forward):
    """Exhaustive finite search, with supported metrics ANDed for each candidate."""
    if variable not in DIRECTIONS or any(type(v) is not int for v in (lower, upper, step)):
        raise dev1.ContractError('invalid_search_domain')
    if lower < 0 or upper < lower or step <= 0 or (upper-lower) % step or (upper-lower)//step >= MAX_POINTS:
        raise dev1.ContractError('invalid_search_domain')
    if not targets or any(name not in METRICS or op not in ('>=', '<=') for name, op, _ in targets):
        raise dev1.ContractError('invalid_targets')
    for name, _, threshold in targets:
        if name in ('financing_sufficient', 'terminal_debt_unpaid', 'maturity_unpaid'):
            valid = type(threshold) is bool
        elif name in RATIO_METRICS:
            valid = type(threshold) in (int, Fraction)
        else:
            valid = type(threshold) is int
        if not valid:
            raise dev1.ContractError('invalid_target_units')
    explicit = model['construction_total'] is not None
    if (variable == 'construction_total_krw' and not explicit or
            variable == 'construction_rate_krw_m2' and explicit):
        raise dev1.ContractError('unsupported_construction_variable')
    if variable == 'annual_rate_bps' and model['request']['finance']['loan']['interest_mode'] != 'opening_balance_rate':
        raise dev1.ContractError('rate_does_not_drive_interest')
    baseline = evaluator(model)
    if baseline['status'] != 'calculated' and not baseline.get('scoped_metrics'):
        return dict(status='incomplete', best=None, evaluations=[], regions=[])
    if any(metric(baseline, name) is None for name, _, _ in targets):
        return dict(status='unsupported_metric', best=None, evaluations=[], regions=[])

    # Each evaluation replaces the same field on a private copy. Neither the
    # original model nor previously returned candidate results are mutated.
    working = deepcopy(model)

    def evaluate(value):
        if checkpoint is not None:
            checkpoint()
        try:
            _set_candidate(working, variable, value, price_row)
            result = evaluator(working)
        except dev1.ContractError as ex:
            if str(ex) in ('loan_limit_exceeded', 'draw_outside_loan_window', 'repayment_exceeds_debt'):
                return dict(value=value, state='infeasible', reason=str(ex))
            raise
        if result.get('financing_constraints', {}).get('state') == 'violated':
            return dict(value=value, state='infeasible', reason=result['reason'])
        values = {name: metric(result, name) for name, _, _ in targets}
        if any(v is None for v in values.values()):
            return dict(value=value, state='unknown', metrics=values)
        feasible = all(values[name] >= threshold if op == '>=' else values[name] <= threshold
                       for name, op, threshold in targets)
        return dict(value=value, state='feasible' if feasible else 'infeasible', metrics=values)

    points = [evaluate(value) for value in range(lower, upper+1, step)]
    regions = []
    for index, point in enumerate(points):
        if point['state'] != 'feasible':
            continue
        if index and points[index-1]['state'] == 'feasible':
            regions[-1][1] = point['value']
        else:
            regions.append([point['value'], point['value']])
    if any(point['state'] == 'unknown' for point in points):
        return dict(status='incomplete', best=None, evaluations=points, regions=regions)
    if not regions:
        return dict(status='infeasible', best=None, evaluations=points, regions=[])
    best = points[(regions[0][0]-lower)//step] if DIRECTIONS[variable] == 'min' else points[(regions[-1][1]-lower)//step]
    if evaluate(best['value']) != best:
        raise RuntimeError('candidate_verification_failed')
    status = 'all_feasible' if regions == [[lower, upper]] else 'solved'
    return dict(status=status, best=best['value'], evaluations=points, regions=regions)
