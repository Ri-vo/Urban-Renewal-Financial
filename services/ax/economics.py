"""AX-05: bounded, read-only economic alternatives over the existing X1 run."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
import json
import re

from domain.finance.dev1_model import ContractError
from services.data_adapter.service import digest
from services.review_ui.macro_evidence import query as macro_query
from services.review_ui.pf_adoption import validate_calculation_bound
from services.review_ui.pf_evidence import query as pf_query
from services.x1_consumer.comparison import _changed_paths
from services.x1_consumer.fixed_stress import mark_automatic, metrics as stress_metrics, run as run_stress
from services.x1_consumer.p33 import exact, integer, target, impact
from services.x1_consumer.project_schedule import general_sale_weights
from services.x1_consumer.session import binding, calculate, _expected_payment_pattern_bps
from services.x1_consumer.sessions import SessionError

from .association import valid_assumptions

COVERAGE = 'construction_cost_coverage_ratio'
GOALS = {COVERAGE, 'construction_and_financing_cost_coverage_ratio',
         'scoped_margin_before_finance', 'scoped_margin_after_finance',
         'additional_funding_required', 'pre_financing_max_cash_shortfall',
         'maximum_cash_deficit'}
RATIOS = {COVERAGE, 'construction_and_financing_cost_coverage_ratio'}
FIXABLE = {'sale_price', 'construction_cost', 'sale_start', 'payment_ratios',
           'construction_duration', 'construction_payment', 'schedule',
           'interest_rate', 'finance_cost', 'opening_cash', 'general_sale_units',
           'total_units', 'development_scale', 'housing_units'}
VARIABLES = {'sale_price', 'construction_cost', 'schedule', 'interest_rate'}
GRIDS = {'sale_price_krw', 'construction_total_krw', 'construction_rate_krw_m2'}
SCENARIOS = {'sale_shift', 'payment_transfer', 'construction_payment', 'interest_rate'}
MAX_SCENARIOS = 10

def unavailable(reason, **extra):
    return dict(status='unavailable', reason=reason, **extra)

def macro_reference():
    return macro_query()


def pf_reference(catalog_id):
    if not catalog_id:
        return unavailable('catalog_id_missing')
    code, result = pf_query('sites', catalog_id, 'candidates', limit=100)
    if code != 200:
        return unavailable(result.get('status', 'pf_retrieval_failed'))
    rates = [item for item in result.get('items', [])
             if (item.get('observation') or {}).get('field') == 'interest_rate']
    # Retain validation, original dates, source and candidate identity; never adopt.
    return dict(status='partial' if rates else 'unavailable',
                reason=None if rates else 'no_rate_in_returned_page',
                scope='reference_candidates_only', observations=rates,
                source_status=result.get('status'), identification=result.get('identification'),
                next_offset=result.get('next_offset'),
                limitations=['Bounded first page; absence is not evidence of no PF or debt.',
                             'Reference candidates do not establish the project rate or balance.'])



def decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def operation_id(baseline, kind, terms):
    # Existing engine idempotency: identical inputs and binding reuse their result.
    return 'axd-' + kind + '-' + digest(dict(baseline=baseline, terms=terms))[:48]


def attempt(fn):
    try:
        return fn()
    except SessionError as error:
        # Stale sessions must abort the whole diagnosis rather than mix results.
        if error.code == 'risk_baseline_changed':
            raise
        return dict(status='blocked', reason=error.code)



def validate_intent(intent):
    if set(intent) - {'path', 'goal', 'goals', 'price_row_id', 'sale_price_krw',
                      'fixed', 'allowed_variables', 'search_bounds', 'alternatives',
                      'construction_total_krw', 'construction_rate_krw_m2', 'fixed_values',
                      'housing_type', 'floor', 'association_assumptions', 'economic_search'}:
        raise SessionError('ax_invalid_diagnose_input')
    if 'association_assumptions' in intent and not valid_assumptions(intent['association_assumptions']):
        raise SessionError('ax_invalid_association_assumptions', 422)
    if 'goal' in intent and 'goals' in intent:
        raise SessionError('ax_conflicting_goals')
    rules = intent.get('goals', [intent['goal']] if 'goal' in intent else [])
    if not isinstance(rules, list) or len(rules) > 12 or ('goals' in intent and not rules):
        raise SessionError('ax_invalid_goals')
    for rule in rules:
        name, _, _ = target(rule)
        if name not in GOALS:
            raise SessionError('ax_unsupported_diagnose_goal', 422)
    for key, permitted in (('fixed', FIXABLE), ('allowed_variables', VARIABLES)):
        value = intent.get(key, [])
        if not isinstance(value, list) or any(not isinstance(v, str) or v not in permitted for v in value):
            raise SessionError('ax_unsupported_' + key, 422)
    values = intent.get('fixed_values', {})
    if not isinstance(values, dict) or set(values) - {'construction_duration', 'general_sale_units', 'total_units'} or any(
            type(v) is not int or v <= 0 for v in values.values()):
        raise SessionError('ax_invalid_fixed_values')
    if 'floor' in intent and 'housing_type' not in intent:
        raise SessionError('ax_housing_type_required')
    if any(not isinstance(intent[k], str) or not intent[k].strip() or len(intent[k]) > 128
           for k in ('housing_type', 'floor') if k in intent):
        raise SessionError('ax_invalid_diagnose_input')
    if 'housing_type' in intent and 'price_row_id' in intent:
        raise SessionError('ax_conflicting_price_row')
    row_id, price = intent.get('price_row_id'), intent.get('sale_price_krw')
    if row_id is not None and (not isinstance(row_id, str) or not row_id or len(row_id) > 128):
        raise SessionError('ax_invalid_diagnose_input')
    if price is not None and ((row_id is None and 'housing_type' not in intent) or integer(price) < 0):
        raise SessionError('ax_invalid_diagnose_input')
    costs = set(intent) & {'construction_total_krw', 'construction_rate_krw_m2'}
    if len(costs) > 1 or any(integer(intent[key]) < 0 for key in costs):
        raise SessionError('ax_invalid_construction_cost_scenario')
    bounds = intent.get('search_bounds', {})
    if not isinstance(bounds, dict) or set(bounds) - GRIDS:
        raise SessionError('ax_invalid_search_bounds')
    if bounds and not rules:
        raise SessionError('ax_search_bounds_require_goal')
    permitted_variables = set(intent.get('allowed_variables', VARIABLES)) - set(intent.get('fixed', [])) - set(values)
    if any(('sale_price' if key == 'sale_price_krw' else 'construction_cost') not in permitted_variables
           for key in bounds):
        raise SessionError('ax_search_variable_fixed_or_not_allowed')
    for grid in bounds.values():
        if not isinstance(grid, dict) or set(grid) != {'lower', 'upper', 'step'}:
            raise SessionError('ax_invalid_search_bounds')
        lo, hi, step = (integer(grid[k]) for k in ('lower', 'upper', 'step'))
        if lo < 0 or hi < lo or step <= 0 or (hi-lo) % step or (hi-lo)//step >= 257:
            raise SessionError('ax_invalid_search_bounds')
    alternatives = intent.get('alternatives', [])
    if not isinstance(alternatives, list) or len(alternatives) > MAX_SCENARIOS or any(
            not isinstance(a, dict) or not isinstance(a.get('kind'), str) or a['kind'] not in SCENARIOS
            for a in alternatives):
        raise SessionError('ax_invalid_economic_alternatives')
    if 'economic_search' in intent:
        from .economic_search import validate_economic_search
        validate_economic_search(intent)
    return rules


def goal_checks(rules, metrics):
    checks = []
    for rule in rules:
        name, op, threshold = target(rule)
        raw = metrics.get(name)
        try:
            value = (Fraction(int(raw['numerator']), int(raw['denominator']))
                     if name in RATIOS else int(raw)) if raw is not None else None
        except (ValueError, TypeError, KeyError, ZeroDivisionError):
            value = None
        met = None if value is None else value >= threshold if op == '>=' else value <= threshold
        checks.append(dict(metric=name, operator=op, target=exact(threshold), actual=raw,
                           status='unconfirmed' if met is None else 'met' if met else 'unmet'))
    return checks


def delta_rows(before, after, before_gaps=None, after_gaps=None):
    rows = []
    for key in sorted(set(before) | set(after)):
        a, b = before.get(key), after.get(key)
        before_gap = (before_gaps or {}).get(key) or {}
        after_gap = (after_gaps or {}).get(key) or {}
        gap = after_gap or before_gap
        if before_gap:
            a = None
        if after_gap:
            b = None
        delta = None
        if a is not None and b is not None and not gap:
            if key in RATIOS:
                try:
                    delta = exact(Fraction(int(b['numerator']), int(b['denominator'])) -
                                  Fraction(int(a['numerator']), int(a['denominator'])))
                except (ValueError, TypeError, KeyError, ZeroDivisionError):
                    pass
            elif not isinstance(a, bool) and not isinstance(b, bool) and not key.endswith('_month'):
                av, bv = decimal(a), decimal(b)
                if av is not None and bv is not None:
                    delta = str(bv - av)
        rows.append(dict(metric=key, baseline=a, alternative=b, delta=delta,
                         unit='ratio' if key in RATIOS else 'month' if key.endswith('_month')
                         else 'boolean' if isinstance(a, bool) or isinstance(b, bool) else 'KRW',
                         reason=gap.get('reason') or ('metric_unavailable' if a is None or b is None else None),
                         missing_inputs=gap.get('missing_inputs', [])))
    return rows


def shortfall_timing(result):
    periods = result.get('periods')
    positive = [row for row in periods or [] if row.get('cash_deficit', 0) > 0]
    if positive:
        return max(positive, key=lambda row: row['cash_deficit'])['month'], 'available'
    return None, 'no_shortfall' if periods is not None else 'unavailable'


def with_timing(result):
    out = impact(result)
    values = stress_metrics(result)
    for name in ('first_shortfall_month', 'first_shortfall_amount',
                 'pre_financing_first_shortfall_month', 'pre_financing_max_shortfall_month'):
        out['metrics'][name] = values.get(name)
    max_month, timing_status = shortfall_timing(result)
    out['metrics']['maximum_cash_deficit_month'] = max_month
    out['project_cash_flow'] = result.get('project_cash_flow')
    out['pre_financing_summary'] = result.get('pre_financing_summary')
    out['shortfall_timing_status'] = timing_status
    return out


def p33_timing(value):
    out = dict(value or {})
    metrics = dict(out.get('metrics') or {})
    rows = [row for row in out.get('periods', []) if decimal(row.get('cash_deficit')) is not None
            and decimal(row['cash_deficit']) > 0]
    metrics.update(first_shortfall_month=rows[0]['month'] if rows else None,
                   maximum_cash_deficit_month=max(rows, key=lambda row: decimal(row['cash_deficit']))['month']
                   if rows else None)
    out['metrics'] = metrics
    return out


def reverse_search(reverse, baseline, context, variable, row_index, current, rules, grid=None):
    value = decimal(current)
    if value is None or value <= 0:
        return dict(variable=variable, status='blocked', reason='baseline_variable_unavailable')
    if grid is None:
        center = int(value)
        step = max(1, center // 10)
        lower = max(0, center - 5 * step)
        upper = lower + 15 * step
        if upper >= 10**16:
            return dict(variable=variable, status='blocked', reason='grid_outside_wire_integer_range')
        grid = dict(lower=str(lower), upper=str(upper), step=str(step))
        grid_origin = 'baseline_centered_hypothetical_grid_not_market_feasibility'
    else:
        grid_origin = 'user_allowed_grid'
    terms = dict(variable=variable, price_row=row_index, **grid, targets=rules)
    op = dict(baseline=baseline, operation_id=operation_id(baseline, 'reverse', terms))
    reply = attempt(lambda: reverse.dispatch(baseline['session_id'], 'run', dict(op, **terms)))
    before = p33_timing(reply.get('baseline_impact'))
    after = p33_timing(reply.get('candidate'))
    return dict(variable=variable, baseline_value=current, search=terms, grid_origin=grid_origin,
                baseline_provenance=context.get('provenance'),
                scope='finite_grid_only', status=reply.get('status'), reason=reply.get('reason') or {
                    'unsupported_metric': 'goal_metric_unavailable',
                    'incomplete': 'search_incomplete',
                }.get(reply.get('status')),
                best=reply.get('best'), baseline_impact=reply.get('baseline_impact'),
                candidate=reply.get('candidate'), regions=reply.get('regions'),
                evaluations=reply.get('evaluations', []), operation=op,
                comparison=delta_rows(before['metrics'], after['metrics']) if reply.get('candidate') else [],
                goal_checks=goal_checks(rules, after['metrics']), 
                approval=dict(op, candidate_hash=reply['candidate_hash']) if reply.get('candidate_hash') else None)


def check_keys(terms, required, optional=()):
    if not isinstance(terms, dict) or not set(required) <= set(terms) or set(terms) - set(required) - set(optional):
        raise ValueError('invalid_alternative_fields')


def int_value(value, minimum=0):
    if type(value) is not int or value < minimum or value >= 10**16:
        raise ValueError('invalid_integer_assumption')
    return value


def shift_month(periods, month, shift):
    if month not in periods:
        raise ValueError('schedule_month_unavailable')
    index = periods.index(month) + shift
    if not 0 <= index < len(periods):
        raise ValueError('schedule_horizon_overflow')
    return periods[index]


def schedule_request(original, terms, fixed):
    request = deepcopy(original)
    scenario = request['scenario']
    periods = scenario.get('periods') or []
    schedule = request.get('project_schedule') or {}
    kind = terms['kind']
    if 'schedule' in fixed or not periods or len(periods) > 120 or not schedule:
        raise ValueError('schedule_fixed_or_unavailable')
    if kind == 'sale_shift':
        check_keys(terms, ('kind', 'months'))
        shift = terms['months']
        if type(shift) is not int or abs(shift) > 12 or shift == 0 or 'sale_start' in fixed:
            raise ValueError('sale_shift_fixed_or_invalid')
        start = schedule.get('sale_start')
        schedule['sale_start'] = shift_month(periods, start, shift)
        payments = schedule.get('payments')
        if payments is not None:
            for row in payments:
                row['month'] = shift_month(periods, row.get('month'), shift)
        else:
            weights = scenario.get('receipt_weights')
            if not isinstance(weights, list) or len(weights) != len(periods) or any(decimal(w) is None for w in weights):
                raise ValueError('receipt_weights_unavailable')
            shifted = ['0'] * len(periods)
            for i, value in enumerate(weights):
                if decimal(value) == 0:
                    continue
                index = i + shift
                if not 0 <= index < len(periods):
                    raise ValueError('schedule_horizon_overflow')
                shifted[index] = value
            scenario['receipt_weights'] = shifted
    elif kind == 'payment_transfer':
        check_keys(terms, ('kind', 'from_index', 'to_index', 'bps'))
        if 'payment_ratios' in fixed:
            raise ValueError('payment_ratios_fixed')
        rows = schedule.get('payments')
        if not isinstance(rows, list) or not rows:
            raise ValueError('payment_schedule_unavailable')
        a, b, amount = (int_value(terms[k], 1 if k == 'bps' else 0)
                        for k in ('from_index', 'to_index', 'bps'))
        if a == b or not 0 <= a < len(rows) or not 0 <= b < len(rows):
            raise ValueError('payment_transfer_invalid')
        if type(rows[a].get('bps')) is not int or type(rows[b].get('bps')) is not int or rows[a]['bps'] <= amount:
            raise ValueError('payment_transfer_exceeds_ratio')
        rows[a]['bps'] -= amount
        rows[b]['bps'] += amount
    else:
        check_keys(terms, ('kind', 'pattern'), ('construction_end',))
        if 'construction_payment' in fixed:
            raise ValueError('construction_payment_fixed')
        start, old_end = schedule.get('construction_start'), schedule.get('construction_end')
        end = terms.get('construction_end', old_end)
        if end != old_end and 'construction_duration' in fixed:
            raise ValueError('construction_duration_fixed')
        weights = _expected_payment_pattern_bps(periods, start, end, terms['pattern'])
        if weights is None:
            raise ValueError('construction_payment_pattern_unavailable')
        scenario['payment_weights'] = [f'{v // 10000}.{v % 10000:04d}' for v in weights]
        schedule['construction_end'] = end
        # A simulated schedule cannot retain a stale adopted duration/payment pattern.
        meta = request.get('construction_benchmark')
        if isinstance(meta, dict):
            meta.pop('payment_assumption', None)
            if end != old_end:
                meta.pop('duration', None)
    weights = general_sale_weights(request)
    if kind in ('sale_shift', 'payment_transfer') and weights is not None and any(w is None for w in weights):
        raise ValueError('general_sale_payment_schedule_incomplete')
    return request


def interest_amount(balance, rate, months=1):
    return int((Decimal(balance) * Decimal(rate) * Decimal(months) / Decimal(120000))
               .quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def assumed(item, value, note):
    if not isinstance(item, dict) or type(item.get('value')) is not int or item.get('status') == 'unknown':
        raise ValueError('baseline_finance_cost_unavailable')
    updated = dict(item, value=value, status='assumed', note=note)
    updated.pop('source_ref', None)
    return updated


def rate_request(original, terms, fixed):
    check_keys(terms, ('kind', 'baseline_rate_bps', 'alternative_rate_bps', 'basis', 'source_note'),
               ('monthly_balances', 'average_balance_krw', 'months', 'linked_interest_krw'))
    if {'interest_rate', 'finance_cost'} & fixed:
        raise ValueError('interest_or_finance_cost_fixed')
    note = terms['source_note']
    if not isinstance(note, str) or not note.strip() or len(note) > 500:
        raise ValueError('rate_basis_source_required')
    r0, r1 = (int_value(terms[key]) for key in ('baseline_rate_bps', 'alternative_rate_bps'))
    request = deepcopy(original)
    finance = request['finance']
    loan = finance['loan']
    existing = (loan.get('annual_rate_bps') or {}).get('value')
    if existing is not None and existing != r0:
        raise ValueError('baseline_rate_mismatch')
    assumption = finance.get('cost_assumption', {'mode': 'monthly'})
    mode = assumption['mode']
    explanation = 'AX conditional interest scenario; balance held fixed; baseline evidence not adopted.'
    if terms['basis'] == 'monthly_balance_assumption':
        if set(terms) & {'average_balance_krw', 'months', 'linked_interest_krw'}:
            raise ValueError('conflicting_rate_basis')
        if mode != 'monthly' or loan.get('interest_mode') != 'explicit_schedule':
            raise ValueError('monthly_explicit_interest_required')
        balances = terms.get('monthly_balances')
        schedule = finance.get('schedule') or []
        by_month = {row['month']: row for row in schedule}
        if not isinstance(balances, list) or not 1 <= len(balances) <= 120:
            raise ValueError('monthly_balance_and_linked_interest_required')
        seen, delta = set(), 0
        for item in balances:
            check_keys(item, ('month', 'balance_krw', 'linked_interest_krw'))
            month = item['month']
            if (not isinstance(month, str) or month in seen or month not in by_month
                    or month not in (request['scenario'].get('periods') or [])):
                raise ValueError('rate_month_outside_schedule_or_duplicate')
            seen.add(month)
            balance = int_value(item['balance_krw'])
            linked = int_value(item['linked_interest_krw'])
            row = by_month[month]
            baseline_interest = row.get('interest_paid') or {}
            total = baseline_interest.get('value')
            if (type(total) is not int or baseline_interest.get('status') == 'unknown'
                    or linked > total or linked != interest_amount(balance, r0)):
                raise ValueError('baseline_linked_interest_unconfirmed')
            change = interest_amount(balance, r1-r0)
            if linked + change < 0:
                raise ValueError('negative_linked_interest')
            if change:
                row['interest_paid'] = assumed(baseline_interest, total + change, explanation)
            delta += change
    elif terms['basis'] == 'average_balance_assumption':
        if 'monthly_balances' in terms:
            raise ValueError('conflicting_rate_basis')
        if mode not in ('total', 'range'):
            raise ValueError('total_or_range_finance_cost_required')
        balance = int_value(terms.get('average_balance_krw'))
        months = int_value(terms.get('months'), 1)
        periods = request['scenario'].get('periods') or []
        if months > 120 or (periods and months > len(periods)):
            raise ValueError('rate_period_outside_horizon')
        linked = int_value(terms.get('linked_interest_krw'))
        if linked != interest_amount(balance, r0, months):
            raise ValueError('baseline_linked_interest_unconfirmed')
        delta = interest_amount(balance, r1-r0, months)
        if linked + delta < 0:
            raise ValueError('negative_linked_interest')
        for key in ('total',) if mode == 'total' else ('lower', 'upper'):
            item = assumption.get(key) or {}
            total = item.get('value')
            if type(total) is not int or total < linked or item.get('status') != 'assumed':
                raise ValueError('baseline_linked_interest_unconfirmed')
            if delta:
                assumption[key] = assumed(item, total + delta, explanation)
    else:
        raise ValueError('explicit_balance_basis_required')
    # The annual rate is descriptive metadata, never a second interest charge.
    # Leave zero-change requests byte-identical. No PF candidate is promoted.
    if r1 != r0:
        as_of = (loan.get('annual_rate_bps') or {}).get('as_of') or request['plan'].get('reference_date')
        if not isinstance(as_of, str):
            raise ValueError('rate_reference_date_required')
        loan['annual_rate_bps'] = dict(value=r1, status='assumed', unit='bps_per_year',
                                      note=explanation, as_of=as_of)
    return request, dict(delta_interest_krw=delta, mode=mode, basis=terms['basis'],
                         source_note=note, assumption_status='explicit_conditional_not_actual_balance',
                         allocation='monthly' if mode == 'monthly' else 'total_only')


def scenario_result(view, terms, fixed, rules, cache, *, reverse=None, baseline=None):
    kind = terms['kind']
    base = view['request']
    result = dict(kind='interest_rate' if kind == 'interest_rate' else 'schedule',
                  scenario_kind=kind, terms=terms, fixed_conditions=sorted(fixed),
                  status='blocked', analysis_status='blocked', approval=None)
    try:
        if kind == 'interest_rate':
            candidate, rate_basis = rate_request(base, terms, fixed)
            result['rate_basis'] = rate_basis
        else:
            candidate = schedule_request(base, terms, fixed)
        changes = _changed_paths(base, candidate)
        key = digest(candidate)
        if key not in cache:
            cache[key] = calculate(candidate, binding(candidate))
        alt = cache[key]
        if alt.get('status') not in ('calculated', 'blocked_missing_inputs'):
            return dict(result, reason=alt.get('reason') or alt.get('status'))
        before, after = with_timing(view['result']), with_timing(alt)
        bg, ag = view['result'].get('unavailable_metrics') or {}, alt.get('unavailable_metrics') or {}
        rows = delta_rows(before['metrics'], after['metrics'], bg, ag)
        # Range endpoints stay separate; never manufacture a midpoint or monthly ledger.
        range_rows = {name: delta_rows(values, (alt.get('finance_cost_scenarios') or {}).get(name, {}))
                      for name, values in (view['result'].get('finance_cost_scenarios') or {}).items()}
        comparable = {row['metric'] for row in rows
                      if row['baseline'] is not None and row['alternative'] is not None and row['reason'] is None}
        range_supported = any(row['metric'] == 'finance_cost' and row['reason'] is None
                              for group in range_rows.values() for row in group)
        supported = (bool(comparable & {'maximum_cash_deficit', 'pre_financing_max_cash_shortfall'})
                     if kind != 'interest_rate' else 'finance_cost' in comparable or range_supported)
        independent = bool(comparable)
        full = supported and alt['status'] == 'calculated' and view['result']['status'] == 'calculated'
        approval = None
        approval_reason = 'read_only_report' if reverse is None else 'no_changed_supported_candidate'
        if reverse is not None and supported and changes:
            op = operation_id(baseline, 'ax-preview', dict(candidate_input_hash=key))
            try:
                approval = reverse.register_ax_preview(baseline, op, candidate, alt)
                approval_reason = None
            except SessionError as error:
                if error.code == 'risk_baseline_changed':
                    raise
                approval_reason = error.code
        state = 'supported' if full else 'partial' if supported or independent else 'blocked'
        return dict(result, status=state, analysis_status=state,
                    reason=(alt.get('reason') if supported else
                            'schedule_cash_flow_unavailable' if kind != 'interest_rate' else
                            'rate_finance_cost_comparison_unavailable'),
                    baseline=before, alternative=after, comparison=rows,
                    finance_cost_range_comparison=range_rows, goal_checks=goal_checks(rules, after['metrics']),
                    range_goal_checks={name: goal_checks(rules, values)
                                       for name, values in (alt.get('finance_cost_scenarios') or {}).items()},
                    changed_inputs=changes, candidate_input_hash=key,
                    unavailable_metrics=ag, missing_inputs=alt.get('missing_inputs', []),
                    scope='same_horizon_read_only_conditional_scenario',
                    approval=approval, approval_reason=approval_reason,
                    limitation='No automatic approval; actual contract and financing feasibility not established.')
    except SessionError:
        raise
    except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError) as error:
        reason = str(error) if isinstance(error, (ValueError, ContractError)) else 'alternative_input_unavailable'
        return dict(result, reason=reason[:160] or 'alternative_input_unavailable')


def fixed_value_checks(view, values):
    q = (view.get('quantity_result') or {}).get('values') or {}
    sched = view['request'].get('project_schedule') or {}
    start, end = sched.get('construction_start'), sched.get('construction_end')
    duration = None
    if start and end:
        try:
            sy, sm = map(int, start.split('-'))
            ey, em = map(int, end.split('-'))
            if 1 <= sm <= 12 and 1 <= em <= 12:
                duration = (ey-sy)*12 + em-sm+1
                if duration <= 0:
                    duration = None
        except (ValueError, TypeError):
            pass
    actual = dict(construction_duration=duration, total_units=q.get('total_units'),
                  general_sale_units=q.get('general_sale_units'))
    return [dict(field=key, expected=value, current=actual[key],
                 status='unconfirmed' if actual[key] is None else
                 'met' if decimal(actual[key]) == Decimal(value) else 'unmet')
            for key, value in sorted(values.items())]


def eligible_price_rows(view, context, intent):
    rows = [(i, row) for i, row in enumerate(context['rows']) if row.get('id')
            and type(row.get('units')) is int and row['units'] > 0
            and decimal(row.get('value')) is not None and decimal(row['value']) > 0]
    row_id = intent.get('price_row_id')
    chosen = [(i, row) for i, row in rows if row['id'] == row_id] if row_id else rows
    if 'housing_type' in intent:
        request = view['request']
        label = intent['housing_type'].strip().casefold()
        types = {row['type_id'] for row in request['scenario']['price_rows'] or []
                 if row['type_id'].casefold() == label}
        if not types and (area := re.fullmatch(r'([0-9]+(?:[.][0-9]+)?)\s*(?:㎡|m²|m2)', label)):
            types = {product['type_id'] for product in request['plan']['products']
                     if product['allocation'] == 'general_sale' and product['private_m2'] is not None
                     and Fraction(product['private_m2']) == Fraction(area[1])}
        floor = intent.get('floor')
        raw = request['scenario']['price_rows'] or []
        chosen = [(i, row) for i, row in rows if raw[i]['type_id'] in types
                  and (floor is None or str(raw[i].get('floor')) == floor.strip())]
    return chosen


def produce(reverse, envelope, context, intent, rules, *, allow_approval=True, standard_read_only=False,
            detached_baseline=None):
    """One producer; diagnosis and report reuse the returned typed results."""
    fixed_values = intent.get('fixed_values', {})
    fixed = set(intent.get('fixed', [])) | set(fixed_values)
    allowed = set(intent.get('allowed_variables', VARIABLES)) - fixed
    if 'allowed_variables' not in intent and (intent.get('alternatives') or intent.get('sale_price_krw') is not None
            or set(intent) & {'construction_total_krw', 'construction_rate_krw_m2'}):
        # Explicit scenario requests should not silently start unrelated searches.
        named = {'interest_rate' if item['kind'] == 'interest_rate' else 'schedule'
                 for item in intent.get('alternatives', [])}
        if intent.get('sale_price_krw') is not None:
            named.add('sale_price')
        if set(intent) & {'construction_total_krw', 'construction_rate_krw_m2'}:
            named.add('construction_cost')
        if intent.get('search_bounds'):
            named.update('sale_price' if key == 'sale_price_krw' else 'construction_cost'
                         for key in intent['search_bounds'])
        allowed &= named
    sensitivity, reversals = [], []
    if standard_read_only:
        if allow_approval or rules or intent != dict(path='diagnose',
                allowed_variables=['construction_cost', 'schedule'], fixed=intent.get('fixed')):
            raise SessionError('ax_invalid_standard_review_policy')
        baseline = None
    elif detached_baseline is not None:
        baseline = None
    else:
        baseline = json.loads(json.dumps(context['baseline']))
        if baseline['event_version'] != envelope['event_version']:
            raise SessionError('risk_baseline_changed', 409)
    view = envelope['view']
    metrics = context['current']['metrics']
    mismatch = fixed_value_checks(view, fixed_values)
    if any(item['status'] != 'met' for item in mismatch):
        return dict(sensitivity=[], reversals=[dict(status='blocked', reason='fixed_value_not_confirmed')],
                    fixed_value_checks=mismatch)
    store = reverse.store

    def risk_point(variable, values, *, row_id=None):
        if detached_baseline is not None:
            return store.run_report_risk(envelope['session_id'], view, detached_baseline,
                                         variable, values[0], row_id=row_id)
        kind, terms = ('cost', dict(values=values)) if variable == 'construction_cost' else (
            'price', dict(row_id=row_id, values=values))
        return store.run_risk(baseline, operation_id(baseline, kind, terms), variable, values, row_id=row_id)

    grids = intent.get('search_bounds', {})
    if set(grids) - {'sale_price_krw', *context['variables']}:
        raise SessionError('ax_search_construction_basis_mismatch', 422)
    row_id, scenario_price = intent.get('price_row_id'), intent.get('sale_price_krw')
    chosen = eligible_price_rows(view, context, intent)
    representative = False
    if (not rules and scenario_price is None and row_id is None and 'housing_type' not in intent
            and not intent.get('alternatives') and not set(intent) & {'construction_total_krw', 'construction_rate_krw_m2'}
            and len(chosen) > 1):
        unique_ids = [row['id'] for _, row in chosen]
        if len(set(unique_ids)) == len(unique_ids):
            chosen = [min(chosen, key=lambda item: (-item[1]['units'], item[1]['id']))]
            representative = True
    if rules:
        if detached_baseline is not None:
            reversals.append(dict(status='blocked', reason='eligible_registered_run_required'))
        elif any(metrics.get(rule['metric']) is None for rule in rules):
            reversals.append(dict(status='blocked', reason='goal_metric_unavailable',
                                  metrics=[rule['metric'] for rule in rules if metrics.get(rule['metric']) is None]))
        else:
            if 'sale_price' in allowed:
                if len(chosen) == 1:
                    index, row = chosen[0]
                    reversal = reverse_search(reverse, baseline, context, 'sale_price_krw', index,
                                              row['value'], rules, grids.get('sale_price_krw'))
                    reversal['row_id'] = row['id']
                    reversals.append(reversal)
                else:
                    reversals.append(dict(variable='sale_price_krw', status='blocked', reason='price_row_not_unique'))
            if 'construction_cost' in allowed:
                for variable, value in context['variables'].items():
                    reversals.append(reverse_search(reverse, baseline, context, variable, 0, value,
                                                    rules, grids.get(variable)))
    # No implicit acceptance threshold. The existing default stress is a hypothetical comparison only.
    explicit_cost = next(iter(set(intent) & {'construction_total_krw', 'construction_rate_krw_m2'}), None)
    if not rules and 'construction_cost' in allowed and explicit_cost is None and not intent.get('alternatives') and scenario_price is None:
        if metrics.get('cost_before_finance') is not None:
            terms = dict(version='fixed-stress-1', mode='cost_only', construction_increase_percent=10,
                         receipt_delay_months=0, sales_start={}, streams=[], financing_fixed=True)
            if standard_read_only or detached_baseline is not None:
                try:
                    stress = dict(result=mark_automatic(run_stress(view, terms)))
                except (ValueError, KeyError, TypeError) as error:
                    stress = dict(result=dict(state='not_calculable',
                        reason=str(error) if isinstance(error, ValueError) else 'invalid_stress_input'))
            else:
                stress = attempt(lambda: store.run_fixed_stress(
                    baseline, operation_id(baseline, 'auto-stress', terms), terms, automatic=True))
            stress_reason = ((stress.get('result') or {}).get('reason') if standard_read_only or detached_baseline is not None else None)
            sensitivity.append(dict(kind='construction_cost', terms=terms,
                                    result=stress, **({'reason': stress_reason} if stress_reason else {}),
                                    assumption_origin='ax_default_scenario', user_confirmed=False,
                                    scope='hypothetical_cost_shock_financing_held_fixed'))
        else:
            sensitivity.append(dict(kind='construction_cost', status='blocked', reason='construction_cost_unavailable'))
    if explicit_cost is not None:
        value = intent[explicit_cost]
        if 'construction_cost' not in allowed or explicit_cost not in context['variables']:
            sensitivity.append(dict(kind='construction_cost', status='blocked',
                                    reason='construction_cost_fixed_or_incompatible_basis'))
        else:
            existing = next((item for item in reversals if item.get('variable') == explicit_cost), {})
            point = next((item for item in existing.get('evaluations', []) if item.get('value') == value), None)
            terms = dict(variable=explicit_cost, value=value)
            if point is not None:
                candidate = existing.get('candidate') if existing.get('best') == value else None
                sensitivity.append(dict(kind='construction_cost', terms=terms,
                                        status='supported' if candidate else 'partial',
                                        analysis_status='supported' if candidate else 'partial',
                                        reused_p33_operation=existing.get('operation'),
                                        comparison=existing.get('comparison') if candidate else
                                        delta_rows({k: metrics.get(k) for k in point['metrics']}, point['metrics']),
                                        candidate=candidate, goal_checks=goal_checks(rules, point['metrics']),
                                        assumption_origin='explicit_user_scenario',
                                        scope='reused_p33_evaluation_no_duplicate_risk_run'))
            else:
                risk_terms = dict(values=[integer(value) if explicit_cost == 'construction_total_krw' else value])
                reply = attempt(lambda: risk_point('construction_cost', risk_terms['values']))
                point = next(iter(reply.get('points') or []), {})
                rows = point.get('metrics') or {}
                supported = point.get('state') == 'calculated'
                sensitivity.append(dict(kind='construction_cost', terms=terms, result=reply,
                                        analysis_status='partial' if supported and any(
                                            isinstance(row, dict) and row.get('reason') for row in rows.values())
                                        else 'supported' if supported else 'blocked',
                                        goal_checks=goal_checks(rules, {key: row.get('alternative') for key, row
                                                         in rows.items() if isinstance(row, dict) and not row.get('reason')}),
                                        assumption_origin='explicit_user_scenario',
                                        scope='single_cost_scenario_other_inputs_fixed'))
    if 'sale_price' in allowed:
        if scenario_price is None and not rules and len(chosen) == 1 and explicit_cost is None and not intent.get('alternatives'):
            scenario_price = str(int(Decimal(chosen[0][1]['value']) * Decimal('0.90')))
            price_origin = ('ax_default_largest_volume_row_10_percent_decrease' if representative
                            else 'ax_default_single_row_10_percent_decrease')
        else:
            price_origin = 'explicit_user_scenario'
        if scenario_price is not None and len(chosen) == 1:
            _, row = chosen[0]
            terms = dict(row_id=row['id'], values=[integer(scenario_price)])
            existing = next((item for item in reversals if item.get('row_id') == row['id']), {})
            point = next((item for item in existing.get('evaluations', [])
                          if item.get('value') == scenario_price), None)
            if point is not None:
                # P33 already evaluated this input. Keep its supported target metrics;
                # never run Risk a second time merely to fill a redundant table.
                candidate = existing.get('candidate') if existing.get('best') == scenario_price else None
                sensitivity.append(dict(kind='sale_price', terms=terms,
                                        status='supported' if candidate else 'partial',
                                        analysis_status='supported' if candidate else 'partial',
                                        reused_p33_operation=existing.get('operation'),
                                        comparison=existing.get('comparison') if candidate else
                                        delta_rows({k: metrics.get(k) for k in point['metrics']}, point['metrics']),
                                        candidate=candidate, assumption_origin=price_origin,
                                        goal_checks=goal_checks(rules, point['metrics']),
                                        scope='reused_p33_evaluation_no_duplicate_risk_run'))
            else:
                reply = attempt(lambda: risk_point('sale_price', terms['values'], row_id=row['id']))
                point = next(iter(reply.get('points') or []), {})
                rows = point.get('metrics') or {}
                sensitivity.append(dict(kind='sale_price', terms=terms, result=reply,
                                        goal_checks=goal_checks(rules, {key: row.get('alternative') for key, row
                                                         in rows.items() if isinstance(row, dict) and not row.get('reason')}),
                                        assumption_origin=price_origin,
                                        scope='single_row_scenario_other_prices_fixed'))
        elif not rules or scenario_price is not None:
            sensitivity.append(dict(kind='sale_price', status='blocked',
                                    reason='price_row_not_unique' if len(chosen) != 1 else 'price_scenario_required'))
    elif scenario_price is not None:
        sensitivity.append(dict(kind='sale_price', status='blocked', reason='sale_price_fixed_or_not_allowed'))
    alternatives = list(intent.get('alternatives', []))
    if not alternatives and 'schedule' in allowed:
        if not rules and 'sale_start' not in fixed and scenario_price is None and explicit_cost is None:
            alternatives.append(dict(kind='sale_shift', months=1))
        elif any(rule['metric'] in ('maximum_cash_deficit', 'pre_financing_max_cash_shortfall') for rule in rules):
            if 'sale_start' not in fixed:
                alternatives.extend(dict(kind='sale_shift', months=shift) for shift in (-1, 1))
            if 'construction_payment' not in fixed:
                alternatives.extend(dict(kind='construction_payment', pattern=pattern)
                                    for pattern in ('uniform', 'mid_concentrated'))
    cache = {digest(view['request']): view['result']}
    seen = set()
    # The source binding remains the current session; existing PF adoption validation is reused.
    if alternatives:
        try:
            validate_calculation_bound(view)
        except Exception:
            return dict(sensitivity=sensitivity + [dict(kind='schedule_or_rate', status='blocked',
                        reason='pf_evidence_changed_or_unavailable')], reversals=reversals)
    for terms in alternatives:
        key = digest(terms)
        if key in seen:
            continue
        seen.add(key)
        family = 'interest_rate' if terms['kind'] == 'interest_rate' else 'schedule'
        if family not in allowed:
            sensitivity.append(dict(kind=family, terms=terms, status='blocked', reason='fixed_or_not_allowed'))
            continue
        item = scenario_result(view, terms, fixed, rules, cache,
                               reverse=reverse if allow_approval else None, baseline=baseline)
        item['assumption_origin'] = 'explicit_user_scenario' if 'alternatives' in intent and intent['alternatives'] else 'ax_default_scenario'
        sensitivity.append(item)
    if not any(item.get('kind') == 'interest_rate' for item in sensitivity):
        sensitivity.append(dict(kind='interest_rate', status='blocked',
                                reason='explicit_balance_period_rate_and_linked_interest_required'))
    if not any(item.get('kind') == 'schedule' for item in sensitivity):
        sensitivity.append(dict(kind='schedule', status='blocked', reason='eligible_schedule_alternative_required'))
    for item in sensitivity + reversals:
        item.setdefault('fixed_conditions', sorted(fixed))
        item.setdefault('baseline_provenance', context.get('provenance'))
    return dict(sensitivity=sensitivity, reversals=reversals, fixed_value_checks=mismatch)
