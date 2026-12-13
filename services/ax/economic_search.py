"""Extension AX E2: bounded deterministic multi-variable economic search."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
from itertools import product
from math import prod
from time import monotonic

from domain.finance.dev1_model import ContractError
from domain.finance import p33_underwriting as p33_engine
from services.data_adapter.service import digest
from services.review_ui.pf_adoption import validate_calculation_bound
from services.x1_consumer.comparison import _changed_paths
from services.x1_consumer.p33 import analysis_inputs, exact, integer, target
from services.x1_consumer.risk import validate_analysis_view
from services.x1_consumer.session import binding, calculate
from services.x1_consumer.sessions import SessionError

from .association import association_burden, wire as wire_fraction
from .economics import (GOALS, RATIOS, decimal, delta_rows, fixed_value_checks,
                        schedule_request, with_timing)
from .standard_economics import (duration_terms, finance_cost_request, metric,
                                 scale_prices)

MAX_VARIABLES = 2
MAX_CANDIDATES = 64
MAX_LOCAL_SECONDS = 6.0
MAX_REPRESENTATIVES = 5
MAX_HORIZON_PERIODS = 120
POLICY = 'ax-e2-bounded-economic-search-1'

SUPPORTED_VARIABLES = {
    'construction_rate_krw_m2',
    'construction_total_krw',
    'sale_price_change_bps',
    'sale_shift_months',
    'construction_payment_pattern',
    'construction_duration_shift_months',
    'finance_cost_change_bps',
    'finance_cost_total_krw',
}

VARIABLE_FAMILY = {
    'construction_rate_krw_m2': 'construction_cost',
    'construction_total_krw': 'construction_cost',
    'sale_price_change_bps': 'sale_price',
    'sale_shift_months': 'schedule',
    'construction_payment_pattern': 'schedule',
    'construction_duration_shift_months': 'schedule',
    'finance_cost_change_bps': 'finance_cost',
    'finance_cost_total_krw': 'finance_cost',
}

VARIABLE_FIXED_BLOCKERS = {
    'construction_rate_krw_m2': {'construction_cost'},
    'construction_total_krw': {'construction_cost'},
    'sale_price_change_bps': {'sale_price'},
    'sale_shift_months': {'schedule', 'sale_start'},
    'construction_payment_pattern': {'schedule', 'construction_payment'},
    'construction_duration_shift_months': {'schedule', 'construction_payment', 'construction_duration'},
    'finance_cost_change_bps': {'finance_cost', 'interest_rate'},
    'finance_cost_total_krw': {'finance_cost', 'interest_rate'},
}

SUPPORTED_CONSTRAINT_METRICS = GOALS | {'association_burden_change', 'finance_cost'}
SUPPORTED_FINANCE_SCOPES = {'included', 'excluded_not_zero'}
SUPPORTED_PATTERNS = ('uniform', 'mid_concentrated')

SUPPORTED_OBJECTIVES = {
    ('construction_cost', 'max'),
    ('construction_rate_krw_m2', 'max'),
    ('construction_total_krw', 'max'),
    ('sale_price_change_bps', 'min'),
    ('maximum_cash_deficit', 'min'),
    ('pre_financing_max_cash_shortfall', 'min'),
    ('association_burden_change', 'min'),
    ('finance_cost', 'min'),
    ('scoped_margin_after_finance', 'max'),
    ('scoped_margin_before_finance', 'max'),
    ('construction_cost_coverage_ratio', 'max'),
    ('construction_and_financing_cost_coverage_ratio', 'max'),
}

_RATIO_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['numerator', 'denominator'],
    'properties': {
        'numerator': {'type': 'string'},
        'denominator': {'type': 'string'},
    },
}

_VAR_SPEC_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'properties': {
        'lower': {'type': 'string'},
        'upper': {'type': 'string'},
        'step': {'type': 'string'},
        'values': {'type': 'array', 'items': {'type': 'string'}},
        'policy': {'type': 'string', 'enum': ['default']},
    },
}

ECONOMIC_SEARCH_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['variables'],
    'properties': {
        'variables': {
            'type': 'object',
            'additionalProperties': _VAR_SPEC_SCHEMA,
        },
        'objective': {
            'type': 'object',
            'additionalProperties': False,
            'required': ['field', 'direction'],
            'properties': {
                'field': {'type': 'string', 'enum': sorted({f for f, _ in SUPPORTED_OBJECTIVES})},
                'direction': {'type': 'string', 'enum': ['max', 'min']},
                'finance_scope': {'type': 'string', 'enum': sorted(SUPPORTED_FINANCE_SCOPES)},
            },
        },
        'constraints': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['metric', 'op', 'value'],
                'properties': {
                    'metric': {'type': 'string', 'enum': sorted(SUPPORTED_CONSTRAINT_METRICS)},
                    'op': {'type': 'string', 'enum': ['<=', '>=']},
                    'value': {'anyOf': [{'type': 'string'}, _RATIO_SCHEMA]},
                    'finance_scope': {'type': 'string', 'enum': sorted(SUPPORTED_FINANCE_SCOPES)},
                },
            },
        },
    },
}


def _parse_int_value(variable, raw):
    val = integer(raw)
    if variable in ('construction_rate_krw_m2', 'construction_total_krw', 'finance_cost_total_krw'):
        if val < 0:
            raise SessionError('ax_invalid_economic_search', 422)
    elif variable == 'sale_price_change_bps':
        if val <= -10000 or val > 50000:
            raise SessionError('ax_invalid_economic_search', 422)
    elif variable == 'finance_cost_change_bps':
        if val < -10000 or val > 100000:
            raise SessionError('ax_invalid_economic_search', 422)
    elif variable in ('sale_shift_months', 'construction_duration_shift_months'):
        if abs(val) > 12:
            raise SessionError('ax_invalid_economic_search', 422)
    return val


def _validate_variable_spec(name, spec):
    if not isinstance(spec, dict):
        raise SessionError('ax_invalid_economic_search', 422)
    keys = set(spec)
    if keys - {'lower', 'upper', 'step', 'values', 'policy'}:
        raise SessionError('ax_invalid_economic_search', 422)
    if not keys or keys == {'policy'}:
        if 'policy' in spec and spec['policy'] != 'default':
            raise SessionError('ax_invalid_economic_search', 422)
        return
    if keys == {'values'}:
        values = spec['values']
        if not isinstance(values, list) or not values or len(values) > MAX_CANDIDATES:
            raise SessionError('ax_invalid_economic_search', 422)
        if name == 'construction_payment_pattern':
            if any(not isinstance(v, str) or v not in SUPPORTED_PATTERNS for v in values):
                raise SessionError('ax_unsupported_economic_search_variable', 422)
        else:
            for v in values:
                _parse_int_value(name, v)
        return
    if keys == {'lower', 'upper', 'step'}:
        if name == 'construction_payment_pattern':
            raise SessionError('ax_invalid_economic_search', 422)
        lo = _parse_int_value(name, spec['lower'])
        hi = _parse_int_value(name, spec['upper'])
        step = integer(spec['step'])
        if hi < lo or step <= 0 or (hi - lo) % step != 0:
            raise SessionError('ax_invalid_economic_search', 422)
        return
    raise SessionError('ax_invalid_economic_search', 422)


def _parse_constraint(item):
    if not isinstance(item, dict):
        raise SessionError('ax_invalid_economic_search', 422)
    if set(item) - {'metric', 'op', 'value', 'finance_scope'} or not {'metric', 'op', 'value'} <= set(item):
        raise SessionError('ax_invalid_economic_search', 422)
    name, op, raw_value = item['metric'], item['op'], item['value']
    if not isinstance(name, str) or name not in SUPPORTED_CONSTRAINT_METRICS:
        raise SessionError('ax_unsupported_economic_search_constraint', 422)
    if op not in ('<=', '>='):
        raise SessionError('ax_invalid_economic_search', 422)
    finance_scope = item.get('finance_scope')
    if finance_scope is not None:
        if name != 'association_burden_change' or finance_scope not in SUPPORTED_FINANCE_SCOPES:
            raise SessionError('ax_invalid_economic_search', 422)
    if name in GOALS:
        _, _, threshold = target(dict(metric=name, op=op, value=raw_value))
    else:
        threshold = integer(raw_value)
    return dict(
        metric=name,
        op=op,
        threshold=threshold,
        target=exact(threshold),
        finance_scope=finance_scope if name == 'association_burden_change' else None,
    )


def validate_economic_search(intent):
    """Validate the optional economic_search block on a diagnose intent."""
    search = intent.get('economic_search')
    if not isinstance(search, dict):
        raise SessionError('ax_invalid_economic_search', 422)
    if set(search) - {'variables', 'objective', 'constraints'}:
        raise SessionError('ax_invalid_economic_search', 422)
    if intent.get('search_bounds') or intent.get('alternatives') or intent.get('sale_price_krw') is not None:
        raise SessionError('ax_conflicting_economic_search', 422)
    variables = search.get('variables')
    if not isinstance(variables, dict) or not 1 <= len(variables) <= MAX_VARIABLES:
        raise SessionError('ax_invalid_economic_search_variables', 422)
    for name, spec in variables.items():
        if name not in SUPPORTED_VARIABLES:
            raise SessionError('ax_unsupported_economic_search_variable', 422)
        _validate_variable_spec(name, spec)
    var_names = set(variables)
    if {'construction_rate_krw_m2', 'construction_total_krw'} <= var_names:
        raise SessionError('ax_conflicting_construction_cost_variables', 422)
    if {'finance_cost_change_bps', 'finance_cost_total_krw'} <= var_names:
        raise SessionError('ax_conflicting_finance_cost_variables', 422)
    if {'construction_payment_pattern', 'construction_duration_shift_months'} <= var_names:
        raise SessionError('ax_conflicting_schedule_variables', 422)
    # Reject combining explicit cost on top-level intent with a construction cost search variable.
    top_cost = set(intent) & {'construction_rate_krw_m2', 'construction_total_krw'}
    if top_cost and ({'construction_rate_krw_m2', 'construction_total_krw'} & var_names):
        raise SessionError('ax_conflicting_construction_cost_variables', 422)

    fixed = set(intent.get('fixed') or []) | set((intent.get('fixed_values') or {}).keys())
    allowed_raw = intent.get('allowed_variables')
    allowed = set(allowed_raw) if allowed_raw is not None else None
    for name in var_names:
        if VARIABLE_FIXED_BLOCKERS[name] & fixed:
            raise SessionError('ax_search_variable_fixed_or_not_allowed', 422)
        family = VARIABLE_FAMILY[name]
        if allowed is not None and family not in allowed:
            if not (family == 'finance_cost' and 'interest_rate' in allowed):
                raise SessionError('ax_search_variable_fixed_or_not_allowed', 422)

    objective = search.get('objective')
    if objective is not None:
        if (not isinstance(objective, dict)
                or set(objective) - {'field', 'direction', 'finance_scope'}
                or not {'field', 'direction'} <= set(objective)):
            raise SessionError('ax_invalid_economic_search_objective', 422)
        pair = (objective['field'], objective['direction'])
        if pair not in SUPPORTED_OBJECTIVES:
            raise SessionError('ax_unsupported_economic_search_objective', 422)
        if 'finance_scope' in objective:
            if objective['field'] != 'association_burden_change' or objective['finance_scope'] not in SUPPORTED_FINANCE_SCOPES:
                raise SessionError('ax_invalid_economic_search_objective', 422)

    constraints = search.get('constraints', [])
    if not isinstance(constraints, list) or len(constraints) > 12:
        raise SessionError('ax_invalid_economic_search', 422)
    for item in constraints:
        _parse_constraint(item)


def _baseline_cost_basis(request):
    if request.get('p33_construction_total') is not None:
        return 'construction_total_krw', request['p33_construction_total'].get('value')
    return 'construction_rate_krw_m2', decimal(request['scenario'].get('construction_rate_krw_m2'))


def _default_values(name, request, var_count):
    """Server-owned narrow hypothetical search policy when an explicit range is omitted."""
    if name in ('construction_rate_krw_m2', 'construction_total_krw'):
        basis, current = _baseline_cost_basis(request)
        if basis != name or current is None or current <= 0:
            raise ValueError('construction_cost_basis_unavailable')
        base = int(current)
        step = max(1, int((Decimal(base) * Decimal('0.05')).quantize(Decimal('1'), rounding=ROUND_HALF_UP)))
        return [max(0, base + k * step) for k in (-2, -1, 0, 1, 2, 3, 4)]
    if name == 'sale_price_change_bps':
        return [0, 250, 500, 750, 1000, 1250, 1500] if var_count == 2 else [-500, -250, 0, 250, 500, 750, 1000, 1250, 1500]
    if name == 'sale_shift_months':
        return [-3, -2, -1, 0, 1, 2, 3]
    if name == 'construction_payment_pattern':
        return list(SUPPORTED_PATTERNS)
    if name == 'construction_duration_shift_months':
        return [-2, -1, 0, 1, 2, 3]
    if name == 'finance_cost_change_bps':
        return [-1000, -500, 0, 500, 1000, 2000]
    if name == 'finance_cost_total_krw':
        assumption = request['finance'].get('cost_assumption') or {}
        if assumption.get('mode') != 'total':
            raise ValueError('finance_cost_total_basis_unavailable')
        current = (assumption.get('total') or {}).get('value')
        if type(current) is not int or current <= 0:
            raise ValueError('finance_cost_total_basis_unavailable')
        step = max(1, int((Decimal(current) * Decimal('0.05')).quantize(Decimal('1'), rounding=ROUND_HALF_UP)))
        return [max(0, current + k * step) for k in (-2, -1, 0, 1, 2, 3, 4)]
    raise ValueError('unsupported_variable')


def _resolve_domains(variables, request):
    """Return (ordered_names, domain_meta, counts, values_by_name_or_none)."""
    names = list(variables.keys())
    meta = {}
    counts = []
    specs_resolved = {}
    for name in names:
        spec = variables[name]
        if 'values' in spec:
            raw_vals = spec['values']
            vals = list(dict.fromkeys(
                raw_vals if name == 'construction_payment_pattern'
                else [_parse_int_value(name, v) for v in raw_vals]
            ))
            counts.append(len(vals))
            specs_resolved[name] = vals
            meta[name] = dict(origin='user_explicit_values', values=[str(v) for v in vals], count=len(vals))
        elif 'lower' in spec:
            lo = _parse_int_value(name, spec['lower'])
            hi = _parse_int_value(name, spec['upper'])
            step = integer(spec['step'])
            count = (hi - lo) // step + 1
            counts.append(count)
            specs_resolved[name] = (lo, hi, step)
            meta[name] = dict(origin='user_explicit_range', lower=str(lo), upper=str(hi), step=str(step), count=count)
        else:
            vals = _default_values(name, request, len(names))
            counts.append(len(vals))
            specs_resolved[name] = vals
            meta[name] = dict(origin='server_hypothetical_default_policy',
                              values=[str(v) for v in vals], count=len(vals))
    requested_count = prod(counts) if counts else 0
    if requested_count > MAX_CANDIDATES:
        return names, meta, requested_count, None
    materialized = {}
    for name in names:
        item = specs_resolved[name]
        if isinstance(item, tuple):
            lo, hi, step = item
            materialized[name] = list(range(lo, hi + 1, step))
        else:
            materialized[name] = item
    return names, meta, requested_count, materialized


def _apply_construction_cost(candidate, variable, value):
    basis, current = _baseline_cost_basis(candidate)
    if basis != variable:
        raise ValueError('construction_cost_basis_mismatch')
    if current is not None and Decimal(value) == current:
        return
    note = 'AX E2 bounded economic search assumption; prior evidence is baseline context only.'
    if variable == 'construction_rate_krw_m2':
        candidate['scenario']['construction_rate_krw_m2'] = str(value)
        ev = candidate['budget']['base_evidence']['construction']
        ev.update(status='assumed', note=note)
        if 'source_ref' in ev:
            ev['source_ref'] = None
        bench = candidate.get('construction_benchmark')
        if isinstance(bench, dict):
            bench.pop('cost', None)
    else:
        target_node = candidate.get('p33_construction_total')
        if not isinstance(target_node, dict):
            raise ValueError('construction_total_basis_unavailable')
        target_node.update(value=value, status='assumed', note=note)
        if 'source_ref' in target_node:
            target_node['source_ref'] = None


def _apply_candidate(baseline_request, baseline_revenue, assignment, fixed):
    """Apply requested transformations to a fresh deep copy of the immutable baseline request."""
    candidate = deepcopy(baseline_request)
    # 1. Construction cost
    if 'construction_rate_krw_m2' in assignment:
        _apply_construction_cost(candidate, 'construction_rate_krw_m2', assignment['construction_rate_krw_m2'])
    if 'construction_total_krw' in assignment:
        _apply_construction_cost(candidate, 'construction_total_krw', assignment['construction_total_krw'])
    # 2. Proportional general-sale price adjustment
    if 'sale_price_change_bps' in assignment:
        bps = assignment['sale_price_change_bps']
        if bps != 0:
            if baseline_revenue is None or baseline_revenue <= 0:
                raise ValueError('complete_general_sale_prices_required')
            factor = Fraction(10000 + bps, 10000)
            scale_prices(candidate, factor, int(baseline_revenue))
    # 3. Supported schedule transformations
    if 'sale_shift_months' in assignment:
        shift = assignment['sale_shift_months']
        if shift != 0:
            candidate = schedule_request(candidate, dict(kind='sale_shift', months=shift), fixed)
    if 'construction_payment_pattern' in assignment:
        candidate = schedule_request(
            candidate,
            dict(kind='construction_payment', pattern=assignment['construction_payment_pattern']),
            fixed,
        )
    if 'construction_duration_shift_months' in assignment:
        shift = assignment['construction_duration_shift_months']
        if shift != 0:
            terms = duration_terms(candidate, months=shift)
            candidate = schedule_request(candidate, terms, fixed)
    # 4. Explicit financing cost transformations
    if 'finance_cost_change_bps' in assignment:
        bps = assignment['finance_cost_change_bps']
        if bps != 0:
            candidate, _ = finance_cost_request(candidate, change_bps=bps, allow_unchanged=True)
    if 'finance_cost_total_krw' in assignment:
        candidate, _ = finance_cost_request(
            candidate, total_krw=assignment['finance_cost_total_krw'], allow_unchanged=True
        )
    # Verify fixed plan quantities were never mutated.
    if candidate['plan'] != baseline_request['plan']:
        raise ValueError('fixed_plan_mutated')
    return candidate


def _metric_exact(result, name):
    if name in (result.get('unavailable_metrics') or {}):
        return None
    val = p33_engine.metric(result, name)
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, Fraction):
        return val
    if type(val) is int:
        return Fraction(val)
    return None


def _burden_exact(burden, required_scope):
    """Return exact Fraction for association_burden_change only when scope is compatible."""
    if burden.get('status') == 'unavailable':
        return None, burden.get('reason') or 'association_burden_unavailable'
    actual_scope = burden.get('finance_scope')
    if required_scope == 'included' and (burden.get('status') != 'supported' or actual_scope != 'included'):
        return None, 'association_finance_cost_scope_unavailable'
    if required_scope == 'excluded_not_zero' and actual_scope != 'excluded_not_zero':
        # Recompute excluded-scope delta directly from exact revenue & cost_before_finance components
        # only when finance_cost is included; otherwise reject if unavailable.
        comps = {c['metric']: c for c in burden.get('components') or []}
        rev, cost = comps.get('revenue') or {}, comps.get('cost_before_finance') or {}
        if rev.get('reason') or cost.get('reason'):
            return None, 'association_revenue_or_cost_unavailable'
        rd, cd = decimal(rev.get('delta')), decimal(cost.get('delta'))
        if rd is None or cd is None:
            return None, 'association_revenue_or_cost_unavailable'
        return Fraction(cd - rd), None
    raw = burden.get('delta')
    if isinstance(raw, dict) and 'numerator' in raw and 'denominator' in raw:
        return Fraction(int(raw['numerator']), int(raw['denominator'])), None
    d = decimal(raw)
    return (Fraction(d), None) if d is not None else (None, 'association_burden_unavailable')


def _wire_metric(value, metric_name):
    if value is None:
        return None
    if metric_name in RATIOS and isinstance(value, Fraction):
        return exact(value)
    if isinstance(value, Fraction):
        return wire_fraction(value)
    return exact(value)


def _evaluate_constraints(parsed_constraints, finance_result, burden):
    """Evaluate all hard constraints; distinguish unmet from unavailable."""
    checks = []
    any_unavailable = False
    any_unmet = False
    for rule in parsed_constraints:
        name, op, threshold = rule['metric'], rule['op'], rule['threshold']
        if name == 'association_burden_change':
            req_scope = rule['finance_scope'] or 'included'
            actual, reason = _burden_exact(burden, req_scope)
            if actual is None:
                any_unavailable = True
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   finance_scope=req_scope, actual=None,
                                   status='unavailable', reason=reason))
            else:
                met = actual <= threshold if op == '<=' else actual >= threshold
                if not met:
                    any_unmet = True
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   finance_scope=req_scope, actual=_wire_metric(actual, name),
                                   status='met' if met else 'unmet', reason=None))
        else:
            actual = _metric_exact(finance_result, name)
            if actual is None:
                any_unavailable = True
                gap = (finance_result.get('unavailable_metrics') or {}).get(name) or {}
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   actual=None, status='unavailable',
                                   reason=gap.get('reason') or 'metric_unavailable'))
            else:
                met = actual <= threshold if op == '<=' else actual >= threshold
                if not met:
                    any_unmet = True
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   actual=_wire_metric(actual, name), status='met' if met else 'unmet', reason=None))
    return checks, any_unavailable, any_unmet


def _objective_value(objective, assignment, finance_result, burden):
    if objective is None:
        return None, None
    field = objective['field']
    if field == 'sale_price_change_bps':
        val = assignment.get('sale_price_change_bps')
        return (Fraction(val), None) if val is not None else (None, 'objective_variable_missing')
    if field in ('construction_rate_krw_m2', 'construction_total_krw'):
        val = assignment.get(field)
        return (Fraction(val), None) if val is not None else (None, 'objective_variable_missing')
    if field == 'construction_cost':
        val = _metric_exact(finance_result, 'cost_before_finance')
        return (val, None) if val is not None else (None, 'cost_before_finance_unavailable')
    if field == 'association_burden_change':
        req_scope = objective.get('finance_scope') or 'included'
        return _burden_exact(burden, req_scope)
    val = _metric_exact(finance_result, field)
    if val is None:
        gap = (finance_result.get('unavailable_metrics') or {}).get(field) or {}
        return None, gap.get('reason') or 'objective_metric_unavailable'
    return val, None


def _build_comparison(base_result, alt_result, candidate_request):
    before, after = with_timing(base_result), with_timing(alt_result)
    rows = delta_rows(before['metrics'], after['metrics'],
                      base_result.get('unavailable_metrics'),
                      alt_result.get('unavailable_metrics'))
    return before, after, rows


def _can_use_analytical_compensate(intent, search, parsed_constraints, base_request):
    """Use existing standard_economics.compensate() when offsetting a single positive cost shock via proportional sale price."""
    variables = search['variables']
    objective = search.get('objective')
    if objective is not None and (objective['field'], objective['direction']) != ('sale_price_change_bps', 'min'):
        return None
    if len(parsed_constraints) != 1:
        return None
    c = parsed_constraints[0]
    if c['metric'] != 'association_burden_change' or c['op'] != '<=' or c['threshold'] != 0:
        return None
    basis, current = _baseline_cost_basis(base_request)
    if current is None:
        return None
    # Case 1: top-level construction_rate_krw_m2 / construction_total_krw + variables={'sale_price_change_bps': {}}
    top_cost = set(intent) & {'construction_rate_krw_m2', 'construction_total_krw'}
    if top_cost and set(variables) == {'sale_price_change_bps'}:
        spec = variables['sale_price_change_bps']
        if not spec or spec == {'policy': 'default'}:
            cost_key = next(iter(top_cost))
            cost_val = integer(intent[cost_key])
            if cost_key == basis and Decimal(cost_val) > current:
                return cost_key, cost_val
    # Case 2: variables has single-point cost variable + default sale_price_change_bps
    if len(variables) == 2 and 'sale_price_change_bps' in variables:
        price_spec = variables['sale_price_change_bps']
        if not price_spec or price_spec == {'policy': 'default'}:
            other = next(k for k in variables if k != 'sale_price_change_bps')
            if other == basis:
                other_spec = variables[other]
                cost_val = None
                if other_spec.get('values') and len(other_spec['values']) == 1:
                    cost_val = _parse_int_value(other, other_spec['values'][0])
                elif 'lower' in other_spec and other_spec['lower'] == other_spec['upper']:
                    cost_val = _parse_int_value(other, other_spec['lower'])
                if cost_val is not None and Decimal(cost_val) > current:
                    return other, cost_val
    return None


def _run_analytical_compensate(view, baseline_binding, baseline_ref, baseline_metrics,
                               cost_key, cost_value, parsed_constraints, fixed, fixed_checks,
                               intent, operation_id):
    from .standard_economics import compensate, comparison as std_comparison
    base_request = view['request']
    base_result = view['result']
    req_scope = parsed_constraints[0]['finance_scope'] or 'included'
    try:
        shocked = deepcopy(base_request)
        _apply_construction_cost(shocked, cost_key, cost_value)
        shock_result, shock_detail = std_comparison(view, shocked)
    except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError) as error:
        return _error_result(
            operation_id, baseline_binding, baseline_ref, baseline_metrics,
            intent, fixed, fixed_checks, status='blocked',
            search_outcome='candidate_calculation_failed',
            termination_reason=str(error)[:160] or 'shock_calculation_failed',
            search_method='analytical_compensation',
        )
    comp = compensate(view, shocked, shock_detail, 'construction_cost')
    if comp.get('status') == 'blocked':
        return _error_result(
            operation_id, baseline_binding, baseline_ref, baseline_metrics,
            intent, fixed, fixed_checks, status='partial',
            search_outcome='incomplete_unavailable',
            termination_reason=comp.get('reason') or 'compensation_unavailable',
            search_method='analytical_compensation',
        )
    comp_rows = comp['comparison']
    cand_hash = comp['candidate_input_hash']
    burden = association_burden(
        comp_rows,
        baseline_binding=baseline_binding,
        alternative_ref=dict(operation_id=operation_id, candidate_input_hash=cand_hash,
                             method='analytical_compensation'),
        scope='ax_e2_analytical_compensation',
        terms=comp.get('terms'),
        fixed_conditions=sorted(fixed),
        assumptions=intent.get('association_assumptions'),
    )
    # Re-evaluate constraint against requested finance_scope (never treat missing finance cost as zero).
    actual_burden, burden_reason = _burden_exact(burden, req_scope)
    if actual_burden is None:
        return dict(
            path='diagnose', operation='economic_search', operation_id=operation_id,
            status='partial', search_outcome='incomplete_unavailable',
            search_completeness='incomplete', termination_reason=burden_reason,
            search_method='analytical_compensation', policy=POLICY,
            baseline_reference=baseline_ref, baseline_binding=baseline_binding,
            baseline_metrics=baseline_metrics,
            variables={cost_key: dict(origin='user_explicit_value', values=[str(cost_value)], count=1),
                       'sale_price_change_bps': dict(origin='analytical_compensation')},
            fixed_conditions=sorted(fixed), fixed_value_checks=fixed_checks,
            objective=intent['economic_search'].get('objective'),
            constraints=[{k: v for k, v in c.items() if k != 'threshold'} for c in parsed_constraints],
            counts=dict(requested=1, evaluated=2, deduplicated=0, feasible=0, infeasible=0, unavailable=1, failed=0),
            selected_candidate=None, feasible_candidates=[],
            approval=None,
            assumptions=['Analytical proportional price compensation via standard_economics.compensate().'],
            evidence=dict(baseline_input_hash=digest(base_request),
                          compensation_terms=comp.get('terms')),
            limitations=[
                'Requested financial-cost-inclusive association burden constraint cannot be satisfied when financing cost is unavailable.',
                'No automatic approval or candidate adoption; not a market price forecast.',
            ],
        )
    met = actual_burden <= 0
    adj_pct = Decimal(comp['price_adjustment_percent'])
    adj_bps = str((adj_pct * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
    candidate_entry = dict(
        candidate_id='cand-analytical-1',
        variable_values={cost_key: str(cost_value), 'sale_price_change_bps': adj_bps},
        changed_inputs=dict(cost_variable=cost_key, cost_value=str(cost_value),
                            price_factor=comp['price_factor'],
                            price_adjustment_percent=comp['price_adjustment_percent']),
        candidate_input_hash=cand_hash,
        candidate_binding=comp.get('candidate_binding'),
        comparison=comp_rows,
        association_burden=burden,
        constraint_results=[dict(metric='association_burden_change', operator='<=', target='0',
                                 finance_scope=req_scope, actual=_wire_metric(actual_burden, 'association_burden_change'),
                                 status='met' if met else 'unmet', reason=None)],
        objective_value=adj_bps,
        provisional=False,
    )
    return dict(
        path='diagnose', operation='economic_search', operation_id=operation_id,
        status='supported',
        search_outcome='complete_feasible' if met else 'complete_infeasible',
        search_completeness='complete',
        termination_reason='analytical_solution',
        search_method='analytical_compensation', policy=POLICY,
        baseline_reference=baseline_ref, baseline_binding=baseline_binding,
        baseline_metrics=baseline_metrics,
        variables={cost_key: dict(origin='user_explicit_value', values=[str(cost_value)], count=1),
                   'sale_price_change_bps': dict(origin='analytical_compensation')},
        fixed_conditions=sorted(fixed), fixed_value_checks=fixed_checks,
        objective=intent['economic_search'].get('objective') or dict(field='sale_price_change_bps', direction='min'),
        constraints=[{k: v for k, v in c.items() if k != 'threshold'} for c in parsed_constraints],
        counts=dict(requested=1, evaluated=2, deduplicated=0,
                    feasible=1 if met else 0, infeasible=0 if met else 1, unavailable=0, failed=0),
        selected_candidate=candidate_entry if met else None,
        feasible_candidates=[candidate_entry] if met else [],
        approval=None,
        assumptions=['Analytical proportional general-sale price compensation reusing standard_economics.compensate().',
                     'Rounding uses ceil_each_price_to_KRW on eligible general-sale rows.'],
        evidence=dict(baseline_input_hash=digest(base_request),
                      compensation_terms=comp.get('terms')),
        limitations=[
            comp.get('limitation', '비용 증가분 보전 참고값이며 시장 수용 가능성, 분양률 및 전체 사업 손익을 의미하지 않음.'),
            'No automatic approval or candidate adoption; preview and explicit approval are required separately.',
        ],
    )


def _error_result(operation_id, baseline_binding, baseline_ref, baseline_metrics,
                  intent, fixed, fixed_checks, *, status, search_outcome,
                  termination_reason, search_method='bounded_exhaustive_grid',
                  variables_meta=None, requested_count=0, limitations=None):
    search = intent.get('economic_search') or {}
    return dict(
        path='diagnose', operation='economic_search', operation_id=operation_id,
        status=status, search_outcome=search_outcome,
        search_completeness='not_executed', termination_reason=termination_reason,
        search_method=search_method, policy=POLICY,
        baseline_reference=baseline_ref, baseline_binding=baseline_binding,
        baseline_metrics=baseline_metrics,
        variables=variables_meta or {},
        fixed_conditions=sorted(fixed), fixed_value_checks=fixed_checks,
        objective=search.get('objective'),
        constraints=search.get('constraints') or [],
        counts=dict(requested=requested_count, evaluated=0, deduplicated=0,
                    feasible=0, infeasible=0, unavailable=0, failed=0),
        selected_candidate=None, feasible_candidates=[],
        approval=None,
        assumptions=[],
        evidence={},
        limitations=limitations or ['Search did not execute; baseline and session state remain unchanged.'],
    )


def run_economic_search(reverse, envelope, operation_id, intent, *, deadline=None, standard_baseline=None):
    """Execute a bounded deterministic multi-variable economic search over the immutable baseline."""
    validate_economic_search(intent)
    search = intent['economic_search']
    fixed_values = intent.get('fixed_values') or {}
    fixed = set(intent.get('fixed') or []) | set(fixed_values)

    view = envelope['view']
    detached = standard_baseline is not None and standard_baseline.provenance['origin'] == 'detached_report'
    if detached:
        standard_baseline.check_binding(reverse.store, envelope)
        selected_view = standard_baseline.view
        baseline_ref = standard_baseline.reference
    else:
        selected_view = view
        baseline_ref = dict(
            origin='canonical',
            session_id=envelope['session_id'],
            event_version=envelope['event_version'],
            revision=view.get('revision'),
            request_sequence=view.get('request_sequence'),
            source_snapshot=view.get('snapshot_id'),
        )

    baseline_binding = dict(
        session_id=envelope['session_id'],
        event_version=envelope['event_version'],
        revision=selected_view.get('revision') if selected_view else view.get('revision'),
        source_snapshot=selected_view.get('snapshot_id') if selected_view else view.get('snapshot_id'),
        site_id=view['request']['plan']['site_id'],
        calculation_binding=(selected_view.get('result') or {}).get('binding') if selected_view else None,
    )

    project = (view.get('source') or {}).get('project_review') or {}
    if project.get('identity_conflict'):
        return _error_result(
            operation_id, baseline_binding, baseline_ref, {}, intent, fixed, [],
            status='blocked', search_outcome='missing_baseline_inputs',
            termination_reason='project_identity_conflict',
        )

    if selected_view is None:
        return _error_result(
            operation_id, baseline_binding, baseline_ref, {}, intent, fixed, [],
            status='blocked', search_outcome='missing_baseline_inputs',
            termination_reason='eligible_current_run_required',
        )

    fixed_checks = fixed_value_checks(selected_view, fixed_values)
    if any(check['status'] != 'met' for check in fixed_checks):
        reason = ('fixed_conditions_conflicting'
                  if any(check['status'] == 'unmet' for check in fixed_checks)
                  else 'fixed_conditions_missing')
        return _error_result(
            operation_id, baseline_binding, baseline_ref, {}, intent, fixed, fixed_checks,
            status='blocked', search_outcome='missing_baseline_inputs',
            termination_reason=reason,
        )

    # Validate baseline view and calculation binding without mutating canonical state.
    try:
        if not detached:
            context = reverse.baseline(envelope['session_id'])
            if context['baseline']['event_version'] != envelope['event_version']:
                raise SessionError('risk_baseline_changed', 409)
            baseline_binding['run'] = context['baseline']
        else:
            validate_analysis_view(selected_view)
            context = analysis_inputs(selected_view)
        validate_calculation_bound(selected_view)
    except SessionError as error:
        if error.code == 'risk_baseline_changed':
            raise
        return _error_result(
            operation_id, baseline_binding, baseline_ref, {}, intent, fixed, fixed_checks,
            status='blocked', search_outcome='missing_baseline_inputs',
            termination_reason=error.code,
        )
    except Exception as error:
        return _error_result(
            operation_id, baseline_binding, baseline_ref, {}, intent, fixed, fixed_checks,
            status='blocked', search_outcome='missing_baseline_inputs',
            termination_reason=str(error)[:120] or 'risk_baseline_not_calculable',
        )

    base_request = selected_view['request']
    base_result = selected_view['result']
    baseline_metrics = context['current']['metrics']
    baseline_revenue = metric(base_result, 'revenue')

    periods = base_request['scenario'].get('periods') or []
    if len(periods) > MAX_HORIZON_PERIODS:
        return _error_result(
            operation_id, baseline_binding, baseline_ref, baseline_metrics, intent, fixed, fixed_checks,
            status='blocked', search_outcome='incomplete_budget',
            termination_reason='horizon_exceeded',
        )

    # Merge top-level goal/goals with economic_search.constraints.
    raw_constraints = list(search.get('constraints') or [])
    if intent.get('goal'):
        raw_constraints.append(intent['goal'])
    if intent.get('goals'):
        raw_constraints.extend(intent['goals'])
    parsed_constraints = [_parse_constraint(c) for c in raw_constraints]

    # Analytical shortcut via existing standard_economics.compensate() when applicable.
    analytical = _can_use_analytical_compensate(intent, search, parsed_constraints, base_request)
    if analytical is not None:
        if deadline is not None and monotonic() >= deadline:
            return _error_result(
                operation_id, baseline_binding, baseline_ref, baseline_metrics, intent, fixed, fixed_checks,
                status='partial', search_outcome='incomplete_budget',
                termination_reason='deadline_exceeded', search_method='analytical_compensation',
            )
        if not reverse.slots.acquire(blocking=False):
            return _error_result(
                operation_id, baseline_binding, baseline_ref, baseline_metrics, intent, fixed, fixed_checks,
                status='blocked', search_outcome='incomplete_budget',
                termination_reason='execution_capacity_unavailable', search_method='analytical_compensation',
            )
        try:
            cost_key, cost_value = analytical
            result = _run_analytical_compensate(
                selected_view, baseline_binding, baseline_ref, baseline_metrics,
                cost_key, cost_value, parsed_constraints, fixed, fixed_checks,
                intent, operation_id,
            )
        finally:
            reverse.slots.release()
        if detached:
            standard_baseline.check_binding(reverse.store, envelope)
        else:
            reverse.store.check_review_binding(envelope)
        return result

    # Resolve finite search domains and validate budget before execution.
    try:
        var_names, variables_meta, requested_count, materialized = _resolve_domains(search['variables'], base_request)
    except ValueError as error:
        return _error_result(
            operation_id, baseline_binding, baseline_ref, baseline_metrics, intent, fixed, fixed_checks,
            status='blocked', search_outcome='missing_baseline_inputs',
            termination_reason=str(error),
        )

    if materialized is None or requested_count > MAX_CANDIDATES:
        return _error_result(
            operation_id, baseline_binding, baseline_ref, baseline_metrics, intent, fixed, fixed_checks,
            status='blocked', search_outcome='incomplete_budget',
            termination_reason='candidate_budget_exceeded',
            variables_meta=variables_meta, requested_count=requested_count,
            limitations=[
                f'Requested domain size ({requested_count}) exceeds the server evaluation budget ({MAX_CANDIDATES}). '
                'Domain was not silently reduced; narrow the range or increase the step size.',
            ],
        )

    local_deadline = monotonic() + MAX_LOCAL_SECONDS
    effective_deadline = min(local_deadline, deadline) if deadline is not None else local_deadline

    acquired = reverse.slots.acquire(blocking=False)
    if not acquired:
        return _error_result(
            operation_id, baseline_binding, baseline_ref, baseline_metrics, intent, fixed, fixed_checks,
            status='blocked', search_outcome='incomplete_budget',
            termination_reason='execution_capacity_unavailable',
            variables_meta=variables_meta, requested_count=requested_count,
        )

    objective = search.get('objective')
    top_cost = set(intent) & {'construction_rate_krw_m2', 'construction_total_krw'}
    fixed_top_cost = {k: integer(intent[k]) for k in top_cost}

    base_hash = digest(base_request)
    finance_cache = {base_hash: base_result}
    evaluated_count = 0
    deduplicated_count = 0
    feasible_records = []
    infeasible_count = 0
    unavailable_count = 0
    failed_count = 0
    terminated_early = False
    termination_reason = 'completed'

    try:
        grid_lists = [materialized[name] for name in var_names]
        for idx, combo in enumerate(product(*grid_lists), 1):
            if monotonic() >= effective_deadline:
                terminated_early = True
                termination_reason = 'deadline_exceeded'
                break
            assignment = dict(fixed_top_cost)
            for name, val in zip(var_names, combo):
                assignment[name] = val
            try:
                cand_request = _apply_candidate(base_request, baseline_revenue, assignment, fixed)
                cand_hash = digest(cand_request)
                if cand_hash in finance_cache:
                    deduplicated_count += 1
                    alt_result = finance_cache[cand_hash]
                else:
                    alt_result = calculate(cand_request, binding(cand_request))
                    finance_cache[cand_hash] = alt_result
                evaluated_count += 1
                if (alt_result.get('status') not in ('calculated', 'blocked_missing_inputs')
                        or (alt_result.get('financing_constraints') or {}).get('state') == 'violated'
                        or (alt_result.get('binding') or {}).get('input_hash') != cand_hash):
                    failed_count += 1
                    continue
                _, _, comp_rows = _build_comparison(base_result, alt_result, cand_request)
                burden = association_burden(
                    comp_rows,
                    baseline_binding=baseline_binding,
                    alternative_ref=dict(operation_id=operation_id, candidate_id=f'cand-{idx}',
                                         candidate_input_hash=cand_hash),
                    scope='ax_e2_bounded_search_candidate',
                    terms={k: str(v) for k, v in assignment.items()},
                    fixed_conditions=sorted(fixed),
                    assumptions=intent.get('association_assumptions'),
                )
                checks, any_unavail, any_unmet = _evaluate_constraints(parsed_constraints, alt_result, burden)
                obj_val, obj_reason = _objective_value(objective, assignment, alt_result, burden)
                if any_unavail or (objective is not None and obj_val is None):
                    unavailable_count += 1
                    continue
                if any_unmet:
                    infeasible_count += 1
                    continue
                feasible_records.append((
                    obj_val,
                    tuple(str(assignment[n]) for n in var_names),
                    dict(
                        candidate_id=f'cand-{idx}',
                        variable_values={n: str(assignment[n]) for n in var_names},
                        changed_inputs=_changed_paths(base_request, cand_request),
                        candidate_input_hash=cand_hash,
                        candidate_binding=alt_result.get('binding'),
                        comparison=comp_rows,
                        association_burden=burden,
                        constraint_results=checks,
                        objective_value=_wire_metric(obj_val, objective['field']) if objective is not None else None,
                    ),
                ))
            except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError):
                evaluated_count += 1
                failed_count += 1
    finally:
        reverse.slots.release()

    if detached:
        standard_baseline.check_binding(reverse.store, envelope)
    else:
        reverse.store.check_review_binding(envelope)

    # Deterministic selection: sort by objective (if present) and variable-value tuple.
    if objective is not None:
        if objective['direction'] == 'max':
            feasible_records.sort(key=lambda item: (-item[0], item[1]))
        else:
            feasible_records.sort(key=lambda item: (item[0], item[1]))
    else:
        feasible_records.sort(key=lambda item: item[1])

    representatives = [dict(rec[2], provisional=terminated_early)
                       for rec in feasible_records[:MAX_REPRESENTATIVES]]
    selected = representatives[0] if representatives else None

    # Determine completeness, outcome, and status without misclassifying unavailable as infeasible.
    if terminated_early:
        completeness = 'incomplete'
        outcome = 'incomplete_budget'
        status = 'partial'
    elif failed_count == evaluated_count and evaluated_count > 0:
        completeness = 'incomplete'
        outcome = 'candidate_calculation_failed'
        status = 'blocked'
    elif unavailable_count > 0 and not representatives:
        completeness = 'incomplete'
        outcome = 'incomplete_unavailable'
        status = 'partial'
    elif representatives:
        completeness = 'complete' if (unavailable_count == 0 and failed_count == 0) else 'incomplete'
        outcome = 'complete_feasible' if completeness == 'complete' else 'incomplete_unavailable'
        status = 'supported' if completeness == 'complete' else 'partial'
    else:
        completeness = 'complete' if failed_count == 0 else 'incomplete'
        outcome = 'complete_infeasible' if completeness == 'complete' else 'candidate_calculation_failed'
        status = 'supported' if completeness == 'complete' else 'partial'

    assumptions = [
        'Bounded exhaustive finite grid search over the immutable baseline request.',
        'All candidates calculated through the existing X1 Finance path with input-hash deduplication.',
    ]
    if any(m['origin'] == 'server_hypothetical_default_policy' for m in variables_meta.values()):
        assumptions.append('Server-owned hypothetical default search grid applied where explicit bounds were omitted.')

    limitations = [
        'Evaluated over a finite grid only; does not claim a global optimum, market feasibility, or IRR.',
        'No automatic approval or candidate adoption; preview and explicit approval are required separately.',
    ]
    if terminated_early:
        limitations.append('Search terminated early due to execution time budget; returned candidates are provisional.')
    if unavailable_count > 0:
        limitations.append(
            f'{unavailable_count} candidate(s) had unavailable required metrics or incompatible financial scope '
            'and were not classified as economically infeasible.'
        )

    return dict(
        path='diagnose',
        operation='economic_search',
        operation_id=operation_id,
        status=status,
        search_outcome=outcome,
        search_completeness=completeness,
        termination_reason=termination_reason,
        search_method='bounded_exhaustive_grid',
        policy=POLICY,
        baseline_reference=baseline_ref,
        baseline_binding=baseline_binding,
        baseline_metrics=baseline_metrics,
        variables=variables_meta,
        fixed_conditions=sorted(fixed),
        fixed_value_checks=fixed_checks,
        objective=objective,
        constraints=[{k: v for k, v in c.items() if k != 'threshold'} for c in parsed_constraints],
        counts=dict(
            requested=requested_count,
            evaluated=evaluated_count,
            deduplicated=deduplicated_count,
            feasible=len(feasible_records),
            infeasible=infeasible_count,
            unavailable=unavailable_count,
            failed=failed_count,
        ),
        selected_candidate=selected,
        feasible_candidates=representatives,
        approval=None,
        assumptions=assumptions,
        evidence=dict(
            baseline_input_hash=base_hash,
            budget=dict(
                max_variables=MAX_VARIABLES,
                max_candidates=MAX_CANDIDATES,
                max_local_seconds=MAX_LOCAL_SECONDS,
                max_representatives=MAX_REPRESENTATIVES,
            ),
        ),
        limitations=limitations,
    )
