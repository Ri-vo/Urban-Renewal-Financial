"""Extension AX E2: bounded deterministic multi-variable economic search."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
from itertools import product
from math import prod
from time import monotonic

from domain.finance.dev1_model import ContractError
from services.data_adapter.service import digest
from services.review_ui.pf_adoption import validate_calculation_bound
from services.x1_consumer.comparison import _changed_paths
from services.x1_consumer.p33 import analysis_inputs, exact, integer, target
from services.x1_consumer.risk import validate_analysis_view
from services.x1_consumer.session import binding, calculate
from services.x1_consumer.sessions import SessionError

from .association import amount as exact_amount, association_burden, wire as wire_fraction
from .economics import (GOALS, RATIOS, decimal, delta_rows, fixed_value_checks,
                        goal_checks, schedule_request, with_timing)
from .standard_economics import (compensate, comparison as std_comparison,
                                 duration_terms, finance_cost_request, metric,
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
    'properties': {'numerator': {'type': 'string'}, 'denominator': {'type': 'string'}},
}

_VAR_SPEC_SCHEMA = {
    'anyOf': [
        {
            'type': 'object',
            'additionalProperties': False,
            'required': ['lower', 'upper', 'step'],
            'properties': {
                'lower': {'type': 'string'},
                'upper': {'type': 'string'},
                'step': {'type': 'string'},
            },
        },
        {
            'type': 'object',
            'additionalProperties': False,
            'required': ['values'],
            'properties': {
                'values': {'type': 'array', 'items': {'type': 'string'}},
            },
        },
        {
            'type': 'object',
            'additionalProperties': False,
            'properties': {
                'policy': {'type': 'string', 'enum': ['default']},
            },
        },
    ],
}

ECONOMIC_SEARCH_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['variables'],
    'properties': {
        'variables': {'type': 'object', 'additionalProperties': _VAR_SPEC_SCHEMA},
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
            'description': 'All explicitly stated constraints (e.g. coverage ratio >= 1/1, association_burden_change <= 0, max finance_cost). Always populate when constraints are stated.',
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
    elif variable in ('sale_shift_months', 'construction_duration_shift_months') and abs(val) > 12:
        raise SessionError('ax_invalid_economic_search', 422)
    return val


def _validate_variable_spec(name, spec):
    if not isinstance(spec, dict) or set(spec) - {'lower', 'upper', 'step', 'values', 'policy'}:
        raise SessionError('ax_invalid_economic_search', 422)
    keys = set(spec)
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
    if keys == {'lower', 'upper', 'step'} and name != 'construction_payment_pattern':
        lo, hi, step = _parse_int_value(name, spec['lower']), _parse_int_value(name, spec['upper']), integer(spec['step'])
        if hi < lo or step <= 0 or (hi - lo) % step != 0:
            raise SessionError('ax_invalid_economic_search', 422)
        return
    raise SessionError('ax_invalid_economic_search', 422)


def _parse_constraint(item):
    if (not isinstance(item, dict)
            or set(item) - {'metric', 'op', 'value', 'finance_scope'}
            or not {'metric', 'op', 'value'} <= set(item)):
        raise SessionError('ax_invalid_economic_search', 422)
    name, op, raw_value = item['metric'], item['op'], item['value']
    if not isinstance(name, str) or name not in SUPPORTED_CONSTRAINT_METRICS:
        raise SessionError('ax_unsupported_economic_search_constraint', 422)
    if op not in ('<=', '>='):
        raise SessionError('ax_invalid_economic_search', 422)
    finance_scope = item.get('finance_scope')
    if finance_scope is not None and (name != 'association_burden_change' or finance_scope not in SUPPORTED_FINANCE_SCOPES):
        raise SessionError('ax_invalid_economic_search', 422)
    if name in GOALS:
        _, _, threshold = target(dict(metric=name, op=op, value=raw_value))
        rule = dict(metric=name, op=op, value=raw_value)
    else:
        threshold = integer(raw_value)
        rule = None
    return dict(
        metric=name, op=op, threshold=threshold, target=exact(threshold), rule=rule,
        finance_scope=finance_scope if name == 'association_burden_change' else None,
    )


def validate_economic_search(intent):
    """Validate the optional economic_search block and all effective variable modifications."""
    search = intent.get('economic_search')
    if not isinstance(search, dict) or set(search) - {'variables', 'objective', 'constraints'}:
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
    top_cost = set(intent) & {'construction_rate_krw_m2', 'construction_total_krw'}
    if len(top_cost) > 1 or ({'construction_rate_krw_m2', 'construction_total_krw'} <= var_names) or (
            top_cost and ({'construction_rate_krw_m2', 'construction_total_krw'} & var_names)):
        raise SessionError('ax_conflicting_construction_cost_variables', 422)
    if {'finance_cost_change_bps', 'finance_cost_total_krw'} <= var_names:
        raise SessionError('ax_conflicting_finance_cost_variables', 422)
    if {'construction_payment_pattern', 'construction_duration_shift_months'} <= var_names:
        raise SessionError('ax_conflicting_schedule_variables', 422)

    # C7: apply identical fixed/allowed validation to both search variables and top-level cost changes.
    fixed = set(intent.get('fixed') or []) | set((intent.get('fixed_values') or {}).keys())
    allowed = set(intent['allowed_variables']) if intent.get('allowed_variables') is not None else None
    for name in var_names | top_cost:
        if VARIABLE_FIXED_BLOCKERS[name] & fixed:
            raise SessionError('ax_search_variable_fixed_or_not_allowed', 422)
        family = VARIABLE_FAMILY[name]
        if allowed is not None and family not in allowed and not (family == 'finance_cost' and 'interest_rate' in allowed):
            raise SessionError('ax_search_variable_fixed_or_not_allowed', 422)

    objective = search.get('objective')
    if objective is not None:
        if (not isinstance(objective, dict)
                or set(objective) - {'field', 'direction', 'finance_scope'}
                or not {'field', 'direction'} <= set(objective)):
            raise SessionError('ax_invalid_economic_search_objective', 422)
        if (objective['field'], objective['direction']) not in SUPPORTED_OBJECTIVES:
            raise SessionError('ax_unsupported_economic_search_objective', 422)
        if 'finance_scope' in objective and (
                objective['field'] != 'association_burden_change'
                or objective['finance_scope'] not in SUPPORTED_FINANCE_SCOPES):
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
    """Server-owned narrow hypothetical search policy when explicit bounds are omitted."""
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
        current = (assumption.get('total') or {}).get('value') if assumption.get('mode') == 'total' else None
        if type(current) is not int or current <= 0:
            raise ValueError('finance_cost_total_basis_unavailable')
        step = max(1, int((Decimal(current) * Decimal('0.05')).quantize(Decimal('1'), rounding=ROUND_HALF_UP)))
        return [max(0, current + k * step) for k in (-2, -1, 0, 1, 2, 3, 4)]
    raise ValueError('unsupported_variable')


def _resolve_domains(variables, request):
    names, meta, counts, specs = list(variables.keys()), {}, [], {}
    for name in names:
        spec = variables[name]
        if 'values' in spec:
            raw_vals = spec['values']
            vals = list(dict.fromkeys(
                raw_vals if name == 'construction_payment_pattern'
                else [_parse_int_value(name, v) for v in raw_vals]
            ))
            counts.append(len(vals))
            specs[name] = vals
            meta[name] = dict(origin='user_explicit_values', values=[str(v) for v in vals], count=len(vals))
        elif 'lower' in spec:
            lo, hi, step = _parse_int_value(name, spec['lower']), _parse_int_value(name, spec['upper']), integer(spec['step'])
            count = (hi - lo) // step + 1
            counts.append(count)
            specs[name] = (lo, hi, step)
            meta[name] = dict(origin='user_explicit_range', lower=str(lo), upper=str(hi), step=str(step), count=count)
        else:
            vals = _default_values(name, request, len(names))
            counts.append(len(vals))
            specs[name] = vals
            meta[name] = dict(origin='server_hypothetical_default_policy',
                              values=[str(v) for v in vals], count=len(vals))
    requested_count = prod(counts) if counts else 0
    if requested_count > MAX_CANDIDATES:
        return names, meta, requested_count, None
    materialized = {
        name: list(range(item[0], item[1] + 1, item[2])) if isinstance(item, tuple) else item
        for name, item in specs.items()
    }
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
        if isinstance(candidate.get('construction_benchmark'), dict):
            candidate['construction_benchmark'].pop('cost', None)
    else:
        node = candidate.get('p33_construction_total')
        if not isinstance(node, dict):
            raise ValueError('construction_total_basis_unavailable')
        node.update(value=value, status='assumed', note=note)
        if 'source_ref' in node:
            node['source_ref'] = None


def _apply_candidate(baseline_request, baseline_revenue, assignment, fixed):
    """Apply requested transformations to a fresh deep copy of the immutable baseline request."""
    candidate = deepcopy(baseline_request)
    for key in ('construction_rate_krw_m2', 'construction_total_krw'):
        if key in assignment:
            _apply_construction_cost(candidate, key, assignment[key])
    if assignment.get('sale_price_change_bps', 0) != 0:
        if baseline_revenue is None or baseline_revenue <= 0:
            raise ValueError('complete_general_sale_prices_required')
        scale_prices(candidate, Fraction(10000 + assignment['sale_price_change_bps'], 10000), int(baseline_revenue))
    if assignment.get('sale_shift_months', 0) != 0:
        candidate = schedule_request(candidate, dict(kind='sale_shift', months=assignment['sale_shift_months']), fixed)
    if 'construction_payment_pattern' in assignment:
        candidate = schedule_request(
            candidate, dict(kind='construction_payment', pattern=assignment['construction_payment_pattern']), fixed
        )
    if assignment.get('construction_duration_shift_months', 0) != 0:
        terms = duration_terms(candidate, months=assignment['construction_duration_shift_months'])
        candidate = schedule_request(candidate, terms, fixed)
    if assignment.get('finance_cost_change_bps', 0) != 0:
        candidate, _ = finance_cost_request(candidate, change_bps=assignment['finance_cost_change_bps'], allow_unchanged=True)
    if 'finance_cost_total_krw' in assignment:
        candidate, _ = finance_cost_request(candidate, total_krw=assignment['finance_cost_total_krw'], allow_unchanged=True)
    if candidate['plan'] != baseline_request['plan']:
        raise ValueError('fixed_plan_mutated')
    return candidate


def _exact_from_wire(raw):
    if isinstance(raw, dict) and 'numerator' in raw and 'denominator' in raw:
        try:
            n, d = int(raw['numerator']), int(raw['denominator'])
            return Fraction(n, d) if d > 0 else None
        except (ValueError, TypeError):
            return None
    return exact_amount(raw)


def _burden_exact(burden, required_scope):
    """Return exact Fraction for association_burden_change only when financial scope is compatible."""
    if burden.get('status') == 'unavailable':
        return None, burden.get('reason') or 'association_burden_unavailable'
    actual_scope = burden.get('finance_scope')
    if required_scope == 'included' and (burden.get('status') != 'supported' or actual_scope != 'included'):
        return None, 'association_finance_cost_scope_unavailable'
    if required_scope == 'excluded_not_zero' and actual_scope != 'excluded_not_zero':
        comps = {c['metric']: c for c in burden.get('components') or []}
        rev, cost = comps.get('revenue') or {}, comps.get('cost_before_finance') or {}
        if rev.get('reason') or cost.get('reason'):
            return None, 'association_revenue_or_cost_unavailable'
        rd, cd = exact_amount(rev.get('delta')), exact_amount(cost.get('delta'))
        return (cd - rd, None) if None not in (rd, cd) else (None, 'association_revenue_or_cost_unavailable')
    val = _exact_from_wire(burden.get('delta'))
    return (val, None) if val is not None else (None, 'association_burden_unavailable')


def _evaluate_constraints(parsed_constraints, after_metrics, unavailable_gaps, burden):
    """Reuse economics.goal_checks() for GOALS and evaluate E2-specific burden/finance constraints."""
    clean_metrics = {k: (None if k in unavailable_gaps else v) for k, v in after_metrics.items()}
    goal_rules = [c['rule'] for c in parsed_constraints if c['rule'] is not None]
    goal_iter = iter(goal_checks(goal_rules, clean_metrics))
    checks, any_unavail, any_unmet = [], False, False
    for rule in parsed_constraints:
        name, op, threshold = rule['metric'], rule['op'], rule['threshold']
        if rule['rule'] is not None:
            chk = next(goal_iter)
            if chk['status'] == 'unconfirmed':
                any_unavail = True
                gap = unavailable_gaps.get(name) or {}
                checks.append(dict(chk, status='unavailable', actual=None,
                                   reason=gap.get('reason') or 'metric_unavailable'))
            else:
                if chk['status'] == 'unmet':
                    any_unmet = True
                checks.append(dict(chk, reason=None))
        elif name == 'association_burden_change':
            req_scope = rule['finance_scope'] or 'included'
            actual, reason = _burden_exact(burden, req_scope)
            if actual is None:
                any_unavail = True
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   finance_scope=req_scope, actual=None, status='unavailable', reason=reason))
            else:
                met = actual <= threshold if op == '<=' else actual >= threshold
                any_unmet = any_unmet or not met
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   finance_scope=req_scope, actual=wire_fraction(actual),
                                   status='met' if met else 'unmet', reason=None))
        else:  # finance_cost
            actual = _exact_from_wire(clean_metrics.get(name))
            if actual is None:
                any_unavail = True
                gap = unavailable_gaps.get(name) or {}
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   actual=None, status='unavailable',
                                   reason=gap.get('reason') or 'metric_unavailable'))
            else:
                met = actual <= threshold if op == '<=' else actual >= threshold
                any_unmet = any_unmet or not met
                checks.append(dict(metric=name, operator=op, target=rule['target'],
                                   actual=wire_fraction(actual), status='met' if met else 'unmet', reason=None))
    return checks, any_unavail, any_unmet


def _objective_value(objective, assignment, after_metrics, unavailable_gaps, burden):
    if objective is None:
        return None
    field = objective['field']
    if field in ('sale_price_change_bps', 'construction_rate_krw_m2', 'construction_total_krw'):
        val = assignment.get(field)
        return Fraction(val) if val is not None else None
    if field == 'association_burden_change':
        val, _ = _burden_exact(burden, objective.get('finance_scope') or 'included')
        return val
    key = 'cost_before_finance' if field == 'construction_cost' else field
    if key in unavailable_gaps:
        return None
    return _exact_from_wire(after_metrics.get(key))


def _can_use_analytical_compensate(intent, search, parsed_constraints, base_request, base_result):
    """Use standard_economics.compensate() only when scope and inputs match a single positive cost shock."""
    variables = search['variables']
    objective = search.get('objective')
    if objective is not None and (objective['field'], objective['direction']) != ('sale_price_change_bps', 'min'):
        return None
    if len(parsed_constraints) != 1:
        return None
    c = parsed_constraints[0]
    if c['metric'] != 'association_burden_change' or c['op'] != '<=' or c['threshold'] != 0:
        return None
    # C1: match compensate()'s actual financial scope; never use finance-inclusive compensation for an excluded-scope request.
    fin_available = metric(base_result, 'finance_cost') is not None
    req_scope = c['finance_scope'] or 'included'
    if req_scope != ('included' if fin_available else 'excluded_not_zero'):
        return None
    basis, current = _baseline_cost_basis(base_request)
    if current is None:
        return None
    price_spec = variables.get('sale_price_change_bps')
    if price_spec not in ({}, {'policy': 'default'}):
        return None
    top_cost = set(intent) & {'construction_rate_krw_m2', 'construction_total_krw'}
    if top_cost and set(variables) == {'sale_price_change_bps'}:
        cost_key = next(iter(top_cost))
        cost_val = integer(intent[cost_key])
        return (cost_key, cost_val) if cost_key == basis and Decimal(cost_val) > current else None
    if len(variables) == 2 and 'sale_price_change_bps' in variables:
        other = next(k for k in variables if k != 'sale_price_change_bps')
        if other == basis:
            spec = variables[other]
            cost_val = (_parse_int_value(other, spec['values'][0]) if spec.get('values') and len(spec['values']) == 1
                        else _parse_int_value(other, spec['lower']) if 'lower' in spec and spec['lower'] == spec['upper']
                        else None)
            if cost_val is not None and Decimal(cost_val) > current:
                return other, cost_val
    return None


def _build_result(*, operation_id, baseline_binding, baseline_ref, baseline_metrics,
                  fixed, fixed_checks, objective, constraints, status, search_outcome,
                  search_completeness, termination_reason, search_method, variables_meta=None,
                  counts=None, selected_candidate=None, feasible_candidates=None,
                  assumptions=None, evidence=None, limitations=None):
    return dict(
        path='diagnose',
        operation='economic_search',
        operation_id=operation_id,
        status=status,
        search_outcome=search_outcome,
        search_completeness=search_completeness,
        termination_reason=termination_reason,
        search_method=search_method,
        policy=POLICY,
        baseline_reference=baseline_ref,
        baseline_binding=baseline_binding,
        baseline_metrics=baseline_metrics,
        variables=variables_meta or {},
        fixed_conditions=sorted(fixed),
        fixed_value_checks=fixed_checks,
        objective=objective,
        constraints=constraints,
        counts=counts or dict(requested=0, evaluated=0, deduplicated=0,
                              feasible=0, infeasible=0, unavailable=0, failed=0),
        selected_candidate=selected_candidate,
        feasible_candidates=feasible_candidates or [],
        approval=None,
        assumptions=assumptions or [],
        evidence=evidence or {},
        limitations=limitations or ['Search did not execute; baseline and session state remain unchanged.'],
    )


def run_economic_search(reverse, envelope, operation_id, intent, *, deadline=None, standard_baseline=None):
    """Execute a bounded deterministic multi-variable economic search over the immutable baseline."""
    validate_economic_search(intent)
    search = intent['economic_search']
    fixed_values = intent.get('fixed_values') or {}
    fixed = set(intent.get('fixed') or []) | set(fixed_values)
    objective = search.get('objective')

    view = envelope['view']
    detached = standard_baseline is not None and standard_baseline.provenance['origin'] == 'detached_report'
    if detached:
        standard_baseline.check_binding(reverse.store, envelope)
        selected_view, baseline_ref = standard_baseline.view, standard_baseline.reference
    else:
        selected_view = view
        baseline_ref = dict(
            origin='canonical', session_id=envelope['session_id'], event_version=envelope['event_version'],
            revision=view.get('revision'), request_sequence=view.get('request_sequence'),
            source_snapshot=view.get('snapshot_id'),
        )

    baseline_binding = dict(
        session_id=envelope['session_id'], event_version=envelope['event_version'],
        revision=selected_view.get('revision') if selected_view else view.get('revision'),
        source_snapshot=selected_view.get('snapshot_id') if selected_view else view.get('snapshot_id'),
        site_id=view['request']['plan']['site_id'],
        calculation_binding=(selected_view.get('result') or {}).get('binding') if selected_view else None,
    )

    def make_result(**kw):
        kw.setdefault('operation_id', operation_id)
        kw.setdefault('baseline_binding', baseline_binding)
        kw.setdefault('baseline_ref', baseline_ref)
        kw.setdefault('baseline_metrics', baseline_metrics)
        kw.setdefault('fixed', fixed)
        kw.setdefault('fixed_checks', fixed_checks)
        kw.setdefault('objective', objective)
        kw.setdefault('constraints', constraint_views)
        return _build_result(**kw)

    baseline_metrics, fixed_checks = {}, []
    constraint_views = list(search.get('constraints') or [])

    project = (view.get('source') or {}).get('project_review') or {}
    if project.get('identity_conflict') or selected_view is None:
        return make_result(
            status='blocked', search_outcome='missing_baseline_inputs',
            search_completeness='not_executed', search_method='bounded_exhaustive_grid',
            termination_reason='project_identity_conflict' if project.get('identity_conflict') else 'eligible_current_run_required',
        )

    fixed_checks = fixed_value_checks(selected_view, fixed_values)
    if any(check['status'] != 'met' for check in fixed_checks):
        reason = ('fixed_conditions_conflicting' if any(check['status'] == 'unmet' for check in fixed_checks)
                  else 'fixed_conditions_missing')
        return make_result(status='blocked', search_outcome='missing_baseline_inputs',
                           search_completeness='not_executed', search_method='bounded_exhaustive_grid',
                           termination_reason=reason)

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
        return make_result(status='blocked', search_outcome='missing_baseline_inputs',
                           search_completeness='not_executed', search_method='bounded_exhaustive_grid',
                           termination_reason=error.code)
    except Exception as error:
        return make_result(status='blocked', search_outcome='missing_baseline_inputs',
                           search_completeness='not_executed', search_method='bounded_exhaustive_grid',
                           termination_reason=str(error)[:120] or 'risk_baseline_not_calculable')

    base_request, base_result = selected_view['request'], selected_view['result']
    baseline_metrics = context['current']['metrics']
    baseline_revenue = metric(base_result, 'revenue')
    base_hash = digest(base_request)

    # C7: verify top-level construction-cost basis matches baseline before execution.
    top_cost = set(intent) & {'construction_rate_krw_m2', 'construction_total_krw'}
    if top_cost:
        basis, _ = _baseline_cost_basis(base_request)
        if next(iter(top_cost)) != basis:
            return make_result(status='blocked', search_outcome='missing_baseline_inputs',
                               search_completeness='not_executed', search_method='bounded_exhaustive_grid',
                               termination_reason='construction_cost_basis_mismatch')

    if len(base_request['scenario'].get('periods') or []) > MAX_HORIZON_PERIODS:
        return make_result(status='blocked', search_outcome='incomplete_budget',
                           search_completeness='not_executed', search_method='bounded_exhaustive_grid',
                           termination_reason='horizon_exceeded')

    raw_constraints = list(search.get('constraints') or [])
    if intent.get('goal'):
        raw_constraints.append(intent['goal'])
    if intent.get('goals'):
        raw_constraints.extend(intent['goals'])
    parsed_constraints = [_parse_constraint(c) for c in raw_constraints]
    constraint_views = [{k: v for k, v in c.items() if k not in ('threshold', 'rule')} for c in parsed_constraints]

    analytical = _can_use_analytical_compensate(intent, search, parsed_constraints, base_request, base_result)
    if analytical is None:
        try:
            var_names, variables_meta, requested_count, materialized = _resolve_domains(search['variables'], base_request)
        except ValueError as error:
            return make_result(status='blocked', search_outcome='missing_baseline_inputs',
                               search_completeness='not_executed', search_method='bounded_exhaustive_grid',
                               termination_reason=str(error))
        if materialized is None or requested_count > MAX_CANDIDATES:
            return make_result(
                status='blocked', search_outcome='incomplete_budget', search_completeness='not_executed',
                search_method='bounded_exhaustive_grid', termination_reason='candidate_budget_exceeded',
                variables_meta=variables_meta,
                counts=dict(requested=requested_count, evaluated=0, deduplicated=0,
                            feasible=0, infeasible=0, unavailable=0, failed=0),
                limitations=[f'Requested domain size ({requested_count}) exceeds the server evaluation budget ({MAX_CANDIDATES}). '
                             'Domain was not silently reduced; narrow the range or increase the step size.'],
            )
    else:
        cost_key, cost_value = analytical
        variables_meta = {
            cost_key: dict(origin='user_explicit_value', values=[str(cost_value)], count=1),
            'sale_price_change_bps': dict(origin='analytical_sufficient_compensation'),
        }
        requested_count = 1

    local_deadline = monotonic() + MAX_LOCAL_SECONDS
    effective_deadline = min(local_deadline, deadline) if deadline is not None else local_deadline
    method = 'analytical_compensation' if analytical is not None else 'bounded_exhaustive_grid'

    if monotonic() >= effective_deadline:
        return make_result(status='partial', search_outcome='incomplete_budget',
                           search_completeness='incomplete', search_method=method,
                           termination_reason='deadline_exceeded', variables_meta=variables_meta,
                           counts=dict(requested=requested_count, evaluated=0, deduplicated=0,
                                       feasible=0, infeasible=0, unavailable=0, failed=0))

    if not reverse.slots.acquire(blocking=False):
        return make_result(status='blocked', search_outcome='incomplete_budget',
                           search_completeness='not_executed', search_method=method,
                           termination_reason='execution_capacity_unavailable', variables_meta=variables_meta,
                           counts=dict(requested=requested_count, evaluated=0, deduplicated=0,
                                       feasible=0, infeasible=0, unavailable=0, failed=0))

    # Shared execution & evaluation state for both analytical compensation and grid search.
    finance_cache = {base_hash: base_result}
    finance_calls = 0
    evaluated_count = deduplicated_count = infeasible_count = unavailable_count = failed_count = 0
    feasible_records = []
    terminated_early = False
    termination_reason = 'completed'
    extra_evidence = {}
    extra_assumptions = []
    extra_limitations = []

    try:
        if analytical is not None:
            cost_key, cost_value = analytical
            try:
                shocked = deepcopy(base_request)
                _apply_construction_cost(shocked, cost_key, cost_value)
                _, shock_detail = std_comparison(selected_view, shocked)
                finance_calls += 1
                comp = compensate(selected_view, shocked, shock_detail, 'construction_cost')
                if comp.get('status') == 'blocked':
                    unavailable_count = 1
                    evaluated_count = 1
                    termination_reason = comp.get('reason') or 'compensation_unavailable'
                else:
                    finance_calls += 1
                    evaluated_count = 1
                    comp_rows = comp['comparison']
                    cand_hash = comp['candidate_input_hash']
                    burden = association_burden(
                        comp_rows, baseline_binding=baseline_binding,
                        alternative_ref=dict(operation_id=operation_id, candidate_input_hash=cand_hash,
                                             method='analytical_compensation'),
                        scope='ax_e2_analytical_compensation', terms=comp.get('terms'),
                        fixed_conditions=sorted(fixed), assumptions=intent.get('association_assumptions'),
                    )
                    after_metrics = comp['alternative']['metrics']
                    checks, any_unavail, any_unmet = _evaluate_constraints(
                        parsed_constraints, after_metrics, comp.get('unavailable_metrics') or {}, burden
                    )
                    adj_bps = str((Decimal(comp['price_adjustment_percent']) * 100)
                                  .quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
                    extra_evidence['compensation_terms'] = comp.get('terms')
                    extra_assumptions.extend([
                        'Sufficient proportional general-sale price compensation via standard_economics.compensate().',
                        'Rounding uses ceil_each_price_to_KRW on eligible general-sale rows; not a proven exact minimum.',
                    ])
                    extra_limitations.append(
                        comp.get('limitation', '비용 증가분 보전 참고값이며 시장 수용 가능성, 분양률 및 전체 사업 손익을 의미하지 않음.')
                    )
                    if any_unavail:
                        unavailable_count = 1
                        termination_reason = checks[0].get('reason') or 'metric_unavailable'
                    elif any_unmet:
                        infeasible_count = 1
                        termination_reason = 'analytical_sufficient_compensation'
                    else:
                        termination_reason = 'analytical_sufficient_compensation'
                        feasible_records.append((
                            Decimal(adj_bps),
                            (str(cost_value), adj_bps),
                            dict(
                                candidate_id='cand-analytical-1',
                                variable_values={cost_key: str(cost_value), 'sale_price_change_bps': adj_bps},
                                changed_inputs=dict(cost_variable=cost_key, cost_value=str(cost_value),
                                                    price_factor=comp['price_factor'],
                                                    price_adjustment_percent=comp['price_adjustment_percent']),
                                candidate_input_hash=cand_hash,
                                candidate_binding=comp.get('candidate_binding'),
                                comparison=comp_rows,
                                association_burden=burden,
                                constraint_results=checks,
                                objective_value=adj_bps,
                                optimality_claim='sufficient_compensation_not_proven_minimum',
                            ),
                        ))
            except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError) as error:
                evaluated_count = 1
                failed_count = 1
                termination_reason = str(error)[:160] or 'shock_calculation_failed'
        else:
            fixed_top_cost = {k: integer(intent[k]) for k in top_cost}
            before_timing = with_timing(base_result)
            base_gaps = base_result.get('unavailable_metrics') or {}
            for idx, combo in enumerate(product(*(materialized[n] for n in var_names)), 1):
                if monotonic() >= effective_deadline:
                    terminated_early = True
                    termination_reason = 'deadline_exceeded'
                    break
                assignment = dict(fixed_top_cost, **dict(zip(var_names, combo)))
                try:
                    cand_request = _apply_candidate(base_request, baseline_revenue, assignment, fixed)
                    cand_hash = digest(cand_request)
                    if cand_hash in finance_cache:
                        deduplicated_count += 1
                        alt_result = finance_cache[cand_hash]
                    else:
                        alt_result = calculate(cand_request, binding(cand_request))
                        finance_cache[cand_hash] = alt_result
                        finance_calls += 1
                    evaluated_count += 1
                    if (alt_result.get('status') not in ('calculated', 'blocked_missing_inputs')
                            or (alt_result.get('financing_constraints') or {}).get('state') == 'violated'
                            or (alt_result.get('binding') or {}).get('input_hash') != cand_hash):
                        failed_count += 1
                        continue
                    after_timing = with_timing(alt_result)
                    alt_gaps = alt_result.get('unavailable_metrics') or {}
                    comp_rows = delta_rows(before_timing['metrics'], after_timing['metrics'], base_gaps, alt_gaps)
                    burden = association_burden(
                        comp_rows, baseline_binding=baseline_binding,
                        alternative_ref=dict(operation_id=operation_id, candidate_id=f'cand-{idx}',
                                             candidate_input_hash=cand_hash),
                        scope='ax_e2_bounded_search_candidate',
                        terms={k: str(v) for k, v in assignment.items()},
                        fixed_conditions=sorted(fixed), assumptions=intent.get('association_assumptions'),
                    )
                    checks, any_unavail, any_unmet = _evaluate_constraints(
                        parsed_constraints, after_timing['metrics'], alt_gaps, burden
                    )
                    obj_val = _objective_value(objective, assignment, after_timing['metrics'], alt_gaps, burden)
                    if any_unavail or (objective is not None and obj_val is None):
                        unavailable_count += 1
                        continue
                    if any_unmet:
                        infeasible_count += 1
                        continue
                    obj_wire = (exact(obj_val) if objective and objective['field'] in RATIOS
                                else wire_fraction(obj_val) if obj_val is not None else None)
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
                            objective_value=obj_wire,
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

    # Deterministic selection.
    if objective is not None and analytical is None:
        feasible_records.sort(key=(lambda item: (-item[0], item[1])) if objective['direction'] == 'max'
                              else (lambda item: (item[0], item[1])))
    else:
        feasible_records.sort(key=lambda item: item[1])

    # C8: determine search completeness BEFORE assigning candidate-level provisional status.
    if terminated_early:
        completeness, outcome, status = 'incomplete', 'incomplete_budget', 'partial'
    elif failed_count == evaluated_count and evaluated_count > 0:
        completeness, outcome, status = 'incomplete', 'candidate_calculation_failed', 'blocked'
    elif unavailable_count > 0 and not feasible_records:
        completeness, outcome, status = 'incomplete', 'incomplete_unavailable', 'partial'
    elif feasible_records:
        if unavailable_count == 0 and failed_count == 0:
            completeness, outcome, status = 'complete', 'complete_feasible', 'supported'
        else:
            completeness = 'incomplete'
            outcome = 'incomplete_unavailable' if unavailable_count > 0 else 'candidate_calculation_failed'
            status = 'partial'
    else:
        if failed_count == 0:
            completeness, outcome, status = 'complete', 'complete_infeasible', 'supported'
        else:
            completeness, outcome, status = 'incomplete', 'candidate_calculation_failed', 'partial'

    is_provisional = completeness != 'complete'
    representatives = [dict(rec[2], provisional=is_provisional) for rec in feasible_records[:MAX_REPRESENTATIVES]]
    selected = representatives[0] if representatives else None

    assumptions = extra_assumptions or [
        'Bounded exhaustive finite grid search over the immutable baseline request.',
        'All candidates calculated through the existing X1 Finance path with input-hash deduplication.',
    ]
    if any(m.get('origin') == 'server_hypothetical_default_policy' for m in variables_meta.values()):
        assumptions.append('Server-owned hypothetical default search grid applied where explicit bounds were omitted.')

    limitations = extra_limitations + [
        'Evaluated over a finite grid or sufficient compensation formula only; does not claim a global optimum, market feasibility, or IRR.',
        'No automatic approval or candidate adoption; preview and explicit approval are required separately.',
    ]
    if is_provisional:
        limitations.append('Search domain was not conclusively evaluated; returned candidates are provisional.')
    if unavailable_count > 0:
        limitations.append(
            f'{unavailable_count} candidate(s) had unavailable required metrics or incompatible financial scope '
            'and were not classified as economically infeasible.'
        )

    return make_result(
        status=status,
        search_outcome=outcome,
        search_completeness=completeness,
        termination_reason=termination_reason,
        search_method=method,
        variables_meta=variables_meta,
        objective=objective or (dict(field='sale_price_change_bps', direction='min') if analytical is not None else None),
        counts=dict(
            requested=requested_count, evaluated=evaluated_count, deduplicated=deduplicated_count,
            feasible=len(feasible_records), infeasible=infeasible_count,
            unavailable=unavailable_count, failed=failed_count,
        ),
        selected_candidate=selected,
        feasible_candidates=representatives,
        assumptions=assumptions,
        evidence=dict(
            baseline_input_hash=base_hash,
            finance_calls=finance_calls,
            budget=dict(max_variables=MAX_VARIABLES, max_candidates=MAX_CANDIDATES,
                        max_local_seconds=MAX_LOCAL_SECONDS, max_representatives=MAX_REPRESENTATIVES),
            **extra_evidence,
        ),
        limitations=limitations,
    )
