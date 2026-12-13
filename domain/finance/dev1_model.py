"""Versioned DEV1 Alpha contract; explicit scenario economics and simplified cash flow.

C1 stays authoritative for quantities and its selected pricing bases. No tax,
entitlement, covenant, automatic funding or participant waterfall inference.
"""
from copy import deepcopy
from datetime import date
from decimal import localcontext
from fractions import Fraction
import re

from .c1_finance_bridge import c1
from .quantity_finance_adapter import allocate
from .c1_finance_bridge import quantity_valuation

CONTRACT = 'dev1-financial-2.0'
MODEL = 'dev1-monthly-2.0'
REVENUES = ()
COSTS = ()
FLOWS = ('fees_paid', 'interest_paid')
LEGACY_FINANCE_FIELDS = frozenset({'opening_debt'})
LEGACY_LOAN_FIELDS = frozenset({'limit', 'available_from', 'maturity', 'revolving'})
LEGACY_SCHEDULE_FIELDS = frozenset({'equity_injection', 'debt_draw', 'principal_repayment', 'equity_distribution'})
OPTIONAL_LOAN_METADATA = frozenset({'facility_id', 'borrower_id', 'purpose', 'terms_note', 'annual_rate_bps'})
FINANCE_COST_BASIS = 'interest_and_fees'
LEGACY_RESULT_FIELDS = frozenset({'closing_debt', 'financing_sufficient', 'terminal_debt_unpaid',
                                  'maturity_unpaid', 'peak_debt_before_repayment'})


def is_legacy_pre_simplification_result(result, request=None):
    """Return True if a persisted result was generated before removing detailed financing features."""
    if not isinstance(result, dict) or result.get('status') != 'calculated':
        return False
    if any(key in result for key in LEGACY_RESULT_FIELDS):
        return True
    if 'closing_cash' in result and 'no_modeled_cash_shortfall' not in result:
        return True
    rows = result.get('periods')
    legacy_period_keys = LEGACY_SCHEDULE_FIELDS | {'opening_debt', 'interest_accrued', 'closing_debt',
                                                   'equity_cf', 'maturity_unpaid'}
    if isinstance(rows, list) and any(isinstance(row, dict) and any(key in row for key in legacy_period_keys) for row in rows):
        return True
    if isinstance(request, dict):
        loan = (request.get('finance') or {}).get('loan')
        if isinstance(loan, dict) and loan.get('interest_mode') == 'opening_balance_rate':
            return True
    return False
LIMITATIONS = [
    'General-sale residential revenue, direct construction cost, and modeled financing cost only; not total project profit, accounting profit, or IRR.',
    'Excludes member contributions, land and rights, relocation, indirect, tax, and contingency costs; positive partial balance does not establish overall project profitability.',
    'Month-end cash flow only; no debt drawdown, principal repayment, equity injection, loan limit, maturity, or automatic borrowing model.',
    'Modeled cash flow does not establish actual construction payment security or PF eligibility.',
    'X1 adoption, DEV2 transport/persistence/UI and V1 independent signoff are separate gates.',
]


class ContractError(ValueError):
    """Invalid or incompatible request, distinct from unknown and stale."""


def _ratio(numerator, denominator):
    if numerator is None or denominator is None or denominator <= 0:
        return None
    f = Fraction(numerator, denominator)
    return dict(numerator=f.numerator, denominator=f.denominator)


def _after_finance(revenue, cost, finance_cost):
    metrics = dict(finance_cost=finance_cost)
    if revenue is not None and cost is not None:
        balance = revenue - cost - finance_cost
        metrics.update(
            scoped_margin_after_finance=balance,
            construction_and_financing_cost_coverage_ratio=_ratio(revenue, cost + finance_cost),
            additional_funding_required=max(0, -balance),
            remaining_funds=max(0, balance),
        )
    return metrics


def _finance_cost_assumption(assumption, missing):
    mode = assumption.get('mode') if isinstance(assumption, dict) else None
    if mode in ('unknown', 'excluded', 'monthly'):
        shape(assumption, ('mode',), 'finance.cost_assumption')
        return
    if mode not in ('total', 'range'):
        raise ContractError('invalid_finance_cost_mode')
    keys = ('total',) if mode == 'total' else ('lower', 'upper')
    optional = ('allocation_method', 'allocation_weights') if mode == 'total' else ()
    shape(assumption, ('mode', *keys), 'finance.cost_assumption', optional=optional)
    if mode == 'total':
        alloc_method = assumption.get('allocation_method')
        if alloc_method is not None and alloc_method not in ('cumulative_deficit', 'uniform', 'manual'):
            raise ContractError('invalid_finance_cost_allocation_method')
        if alloc_method == 'manual':
            weights = assumption.get('allocation_weights')
            if not isinstance(weights, dict) or not weights or any(
                    not isinstance(w, str) or not re.fullmatch(r'(0(\.\d{1,6})?|1(\.0{1,6})?)', w)
                    for w in weights.values()):
                raise ContractError('invalid_finance_cost_allocation_weights')
            for key in weights:
                month(key)
            with localcontext() as ctx:
                ctx.prec = 80
                allocate(0, list(weights.values()))
        elif 'allocation_weights' in assumption:
            raise ContractError('unexpected_finance_cost_allocation_weights')
    for key in keys:
        path = 'finance.cost_assumption.' + key
        item = assumption[key]
        if item is not None:
            shape(item, ('value', 'status', 'unit', 'note', 'as_of'), path)
            if item['status'] != 'assumed' or item['value'] is None:
                raise ContractError('assumed_finance_cost_required:' + path)
        evidence(item, 'KRW', path, missing)
    if mode == 'range' and all(assumption[key] and assumption[key].get('value') is not None for key in keys):
        if assumption['lower']['value'] > assumption['upper']['value']:
            raise ContractError('finance_cost_range_order')


def _allocate_total_financing(total_cost, receipts, payments, method):
    """Allocate integer KRW total financing cost deterministically across months."""
    count = len(receipts)
    if count == 0:
        return None
    if total_cost == 0:
        return [0] * count
    if method == 'uniform':
        base, rem = divmod(total_cost, count)
        return [base + (1 if idx < rem else 0) for idx in range(count)]
    if method == 'cumulative_deficit':
        weights = []
        cum_net_outflow = 0
        for receipt, payment in zip(receipts, payments):
            weights.append(max(0, cum_net_outflow))  # D_{t-1}, with D_0 = 0
            cum_net_outflow += payment - receipt
        denom = sum(weights)
        if denom == 0:
            return None
        quotients = []
        remainders = []
        for idx, weight in enumerate(weights):
            q, r = divmod(total_cost * weight, denom)
            quotients.append(q)
            remainders.append((r, idx))
        leftover = total_cost - sum(quotients)
        remainders.sort(key=lambda pair: (-pair[0], pair[1]))
        for idx in range(leftover):
            quotients[remainders[idx][1]] += 1
        return quotients
    raise ContractError('invalid_finance_cost_allocation_method')


def _independent(scenario, lines, periods):
    """Totals that need no loan or schedule input; one definition for every blocked path (#296)."""
    def side_total(side, count):
        values = [row['economic_total'] for row in lines if row['side'] == side]
        return sum(values) if len(values) == count and all(value is not None for value in values) else None

    priced_sale_rows = [
        dict(row_id=row['row_id'], type_id=row['type_id'], units=row['units'],
             price_krw=row['price_krw'], amount_krw=row['units'] * row['price_krw'])
        for row in scenario['price_rows'] or [] if row['units'] is not None and row['price_krw'] is not None
    ]
    revenue = side_total('revenue', 1)
    cost = side_total('cost', 1)
    scoped = dict(revenue=revenue, cost_before_finance=cost,
                  scoped_margin_before_finance=revenue - cost if revenue is not None and cost is not None else None,
                  construction_cost_coverage_ratio=_ratio(revenue, cost),
                  duration=len(periods) if periods else None)
    gs_line = next((row for row in lines if row['id'] == 'general_sale'), None)
    con_line = next((row for row in lines if row['id'] == 'construction'), None)
    project_cash_flow = None
    pre_financing_summary = None
    if periods and gs_line and con_line and gs_line['allocations'] is not None and con_line['allocations'] is not None:
        cumulative = 0
        project_cash_flow = []
        for period_month, receipt, payment in zip(periods, gs_line['allocations'], con_line['allocations']):
            net = receipt - payment
            cumulative += net
            project_cash_flow.append(dict(
                month=period_month,
                receipts=receipt,
                payments=payment,
                project_cf=net,
                cumulative_project_cf=cumulative,
                cash_shortfall=max(0, -cumulative),
            ))
        max_shortfall = max(row['cash_shortfall'] for row in project_cash_flow)
        first_row = next((row for row in project_cash_flow if row['cash_shortfall'] > 0), None)
        max_row = max(project_cash_flow, key=lambda row: row['cash_shortfall']) if max_shortfall > 0 else None
        pre_financing_summary = dict(
            maximum_cash_shortfall=max_shortfall,
            first_shortfall_month=first_row['month'] if first_row else None,
            max_shortfall_month=max_row['month'] if max_row else None,
            shortfall_months=sum(1 for row in project_cash_flow if row['cash_shortfall'] > 0),
        )
        scoped['pre_financing_max_cash_shortfall'] = max_shortfall
    return scoped, priced_sale_rows, project_cash_flow, pre_financing_summary


def _unavailable_metrics(scoped, missing, project_cash_flow):
    """Derive per-metric unavailability directly from recorded missing inputs and scoped outputs."""
    rev = [m for m in missing if m in ('general_sale', 'general_sale.vat_basis')]
    cost = [m for m in missing if m in ('construction', 'construction.vat_basis')]
    fin = [
        m for m in missing
        if m in ('scenario.periods', 'finance.schedule', 'financing_cost_requires_debt_schedule',
                 'finance.cost_unknown', 'finance.cost_excluded', 'finance.cost_range')
        or m.startswith('finance.cost_assumption.')
        or m.endswith(('.interest_paid', '.fees_paid'))
    ]
    sched = [m for m in missing if m in ('scenario.periods', 'general_sale.weights', 'construction.weights')]
    deps_by_metric = {
        'revenue': rev,
        'cost_before_finance': cost,
        'scoped_margin_before_finance': rev + cost,
        'construction_cost_coverage_ratio': rev + cost,
        'finance_cost': fin,
        'scoped_margin_after_finance': rev + cost + fin,
        'project_cash_flow': rev + cost + sched,
        'periods': list(missing),
    }
    unavailable = {}
    for metric, deps in deps_by_metric.items():
        if metric in scoped and scoped[metric] is not None:
            continue
        if metric == 'project_cash_flow' and project_cash_flow is not None:
            continue
        items = list(dict.fromkeys(deps))
        if metric == 'construction_cost_coverage_ratio' and not items and (scoped.get('cost_before_finance') or 0) <= 0:
            unavailable[metric] = {'reason': 'nonpositive_construction_cost', 'missing_inputs': []}
        elif items:
            if items == ['financing_cost_requires_debt_schedule']:
                reason = 'financing_cost_requires_debt_schedule'
            elif 'finance.cost_excluded' in items:
                reason = 'finance_cost_excluded'
            elif 'finance.cost_range' in items:
                reason = 'finance_cost_range_only'
            elif 'finance.cost_unknown' in items:
                reason = 'finance_cost_unknown'
            elif 'finance.deficit_allocation_unavailable' in items:
                reason = 'finance_deficit_allocation_unavailable'
            elif 'finance.monthly_cost_allocation_required' in items:
                reason = 'finance_monthly_cost_allocation_required'
            elif metric == 'project_cash_flow' and 'general_sale.weights' in items and not rev and not cost:
                reason = 'general_sale_payment_schedule_incomplete'
            else:
                reason = 'missing_required_inputs'
            unavailable[metric] = {'reason': reason, 'missing_inputs': items}
    return unavailable


def _loan_terms_error(code, scenario, lines, periods):
    """Raise as before for direct callers; X1 alone reads the carried finance-independent totals (#296)."""
    error = ContractError(code)
    scoped, priced_sale_rows, project_cash_flow, pre_financing_summary = _independent(scenario, lines, periods)
    error.independent = dict(scoped_metrics={key: value for key, value in scoped.items() if value is not None},
                             priced_sale_rows=priced_sale_rows,
                             **({'project_cash_flow': project_cash_flow} if project_cash_flow is not None else {}),
                             **({'pre_financing_summary': pre_financing_summary} if pre_financing_summary is not None else {}))
    return error


def shape(obj, fields, path, optional=()):
    required = set(fields)
    allowed = required | set(optional)
    if not isinstance(obj, dict) or required - set(obj) or set(obj) - allowed:
        raise ContractError('exact_fields_required:' + path)


def text(value, path):
    if not isinstance(value, str) or not value.strip():
        raise ContractError('nonempty_text_required:' + path)


def month(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}', value):
        raise ContractError('invalid_month')
    try:
        d = date.fromisoformat(value + '-01')
    except ValueError as exc:
        raise ContractError('invalid_month') from exc
    return d.year * 12 + d.month


def evidence(item, unit, path, missing):
    if item is None:
        missing.append(path)
        return None
    if not isinstance(item, dict) or set(item) - {'value', 'status', 'unit', 'source_ref', 'note', 'as_of'}:
        raise ContractError('invalid_evidence:' + path)
    if item.get('unit') != unit:
        raise ContractError('unit_mismatch:' + path)
    status, value = item.get('status'), item.get('value')
    if status not in ('observed', 'derived', 'assumed', 'unknown'):
        raise ContractError('invalid_status:' + path)
    try:
        if not isinstance(item.get('as_of'), str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', item['as_of']):
            raise ValueError('ISO date required')
        date.fromisoformat(item['as_of'])
    except (KeyError, TypeError, ValueError) as exc:
        raise ContractError('invalid_as_of:' + path) from exc
    if status == 'unknown':
        if value is not None:
            raise ContractError('unknown_must_be_null:' + path)
        missing.append(path)
        return None
    text(item.get('note' if status == 'assumed' else 'source_ref'), path)
    if value is None:
        missing.append(path)
        return None
    if type(value) is not int or value < 0:
        raise ContractError('nonnegative_integer_required:' + path)
    return value


def binding(request, *, general_sale_schedule=None, construction_schedule=None, construction_total=None,
            general_sale_weights=None):
    """Token to store at request dispatch and compare against current state on accept."""
    token, _, _ = _binding_and_quantity(request, general_sale_schedule, construction_schedule,
                                        construction_total, general_sale_weights)
    return token


def _binding_and_quantity(request, general_sale_schedule, construction_schedule, construction_total, general_sale_weights):
    shape(request, ('contract_version', 'model_version', 'plan', 'scenario', 'budget', 'finance'), 'request')
    if request['contract_version'] != CONTRACT or request['model_version'] != MODEL:
        raise ContractError('unsupported_contract_or_model_version')
    s = request['scenario']
    q, valuation = quantity_valuation(request['plan'], s)
    identity = request if general_sale_schedule is construction_schedule is None else dict(
        request=request, general_sale_schedule=general_sale_schedule, construction_schedule=construction_schedule)
    if general_sale_weights is not None:
        if general_sale_schedule is not None:
            raise ContractError('conflicting_general_sale_schedules')
        identity = dict(underlying=identity, general_sale_weights=general_sale_weights)
    if construction_total is not None:
        if s['construction_rate_krw_m2'] is not None:
            raise ContractError('conflicting_construction_pricing_bases')
        valuation['direct_construction_cost_krw'] = evidence(
            construction_total, 'KRW', 'construction_total', [])
        identity = dict(underlying=identity, construction_total=construction_total)
    token = dict(contract_version=CONTRACT, model_version=MODEL, quantity_model_version=c1.MODEL,
                site_id=q['site_id'], plan_id=q['plan_id'], plan_version=q['plan_version'],
                source_version=q['source_version'], scenario_id=s['scenario_id'],
                scenario_version=s['version'], quantity_hash=q['input_snapshot_hash'],
                scenario_hash=c1.digest(s), input_hash=c1.digest(identity))
    return token, q, valuation


def calculate(request, expected, *, general_sale_schedule=None, construction_schedule=None, construction_total=None,
              general_sale_weights=None):
    """Calculate and verify the caller's complete expected binding."""
    return _calculate(request, expected, True, general_sale_schedule, construction_schedule,
                      construction_total, general_sale_weights)


def calculate_fresh(request, *, construction_total=None, general_sale_weights=None):
    """Create the binding and result together for a server-owned input."""
    return _calculate(request, None, False, None, None, construction_total, general_sale_weights)


def _calculate(request, expected, verify_binding, general_sale_schedule, construction_schedule,
               construction_total, general_sale_weights):
    request, expected, construction_total = deepcopy((request, expected, construction_total))
    token, q, valuation = _binding_and_quantity(request, general_sale_schedule, construction_schedule,
                                                construction_total, general_sale_weights)
    common = dict(binding=token, currency='KRW', period_unit='month',
                  actual_project_verified=False, product_contract_approved=False,
                  limitations=list(LIMITATIONS))
    if verify_binding:
        if not isinstance(expected, dict) or set(expected) != set(token):
            raise ContractError('complete_expected_binding_required')
        if any(type(expected[k]) is not type(v) or expected[k] != v for k, v in token.items()):
            return dict(**common, status='stale', economics=None, periods=None, reason='binding_mismatch')
    s, budget, finance = (request[k] for k in ('scenario', 'budget', 'finance'))
    shape(budget, ('scope_note', 'coverage', 'base_evidence', 'revenues', 'costs'), 'budget')
    text(budget['scope_note'], 'scope_note')
    if budget['coverage'] != 'partial':
        raise ContractError('explicit_budget_coverage_required')
    shape(budget['revenues'], REVENUES, 'revenues')
    shape(budget['costs'], COSTS, 'costs')
    shape(budget['base_evidence'], ('general_sale', 'construction'), 'base_evidence')
    periods = s.get('periods')
    missing = []
    if periods is None or periods == []:
        missing.append('scenario.periods')
        periods = []
    ordinals = [month(p) for p in periods]
    if any(b != a + 1 for a, b in zip(ordinals, ordinals[1:])):
        raise ContractError('contiguous_months_required')
    lines = []

    def line(key, side, economic, cash, weights, provenance):
        if weights is None or not periods:
            missing.append(key + '.weights')
            allocated = None
        else:
            if not isinstance(weights, list) or len(weights) != len(periods) or not weights:
                raise ContractError('weights_must_match_periods:' + key)
            if any(w is None for w in weights):
                missing.append(key + '.weights')
                lines.append(dict(id=key, side=side, economic_total=economic, cash_total=cash,
                                  allocations=None, provenance=deepcopy(provenance)))
                return
            if any(not isinstance(w, str) or len(w) > 32 for w in weights):
                raise ContractError('decimal_string_weights_required:' + key)
            # Validate weights even when the amount is unknown.
            with localcontext() as ctx:
                ctx.prec = 80
                allocate(0, weights)
                allocated = None if cash is None else allocate(cash, weights)
        lines.append(dict(id=key, side=side, economic_total=economic, cash_total=cash,
                          allocations=allocated, provenance=deepcopy(provenance)))

    for key, side, field, weights in (
        ('general_sale', 'revenue', 'general_sale_revenue_krw',
         s.get('receipt_weights') if general_sale_weights is None else general_sale_weights),
        ('construction', 'cost', 'direct_construction_cost_krw', s.get('payment_weights')),
    ):
        meta = budget['base_evidence'][key]
        shape(meta, ('status', 'source_ref', 'note', 'as_of', 'vat_basis'), key)
        if key == 'construction' and construction_total is not None:
            meta = dict(construction_total, vat_basis=meta['vat_basis'])
            meta.pop('value', None)
            meta.pop('unit')
        if meta['vat_basis'] not in ('included', 'excluded', 'not_applicable', 'unknown'):
            raise ContractError('explicit_vat_basis_required:' + key)
        val = valuation[field]
        # C1 source and snapshot retained along with explicit valuation assumptions.
        evidence(dict(value=val, unit='KRW', **{k: meta[k] for k in meta if k != 'vat_basis'}),
                 'KRW', key, missing)
        if meta['vat_basis'] == 'unknown' and val is not None:
            val = None
            missing.append(key + '.vat_basis')
        provenance = dict(**meta, c1_binding=token)
        if key == 'general_sale' and general_sale_weights is not None:
            provenance['payment_basis'] = 'user_monthly_installment_assumption'
        if key == 'construction' and construction_total is not None:
            provenance['pricing_basis'] = 'explicit_document_total'
        if key == 'general_sale' and general_sale_schedule is not None:
            contracted, allocations = general_sale_schedule
            if (type(contracted) is not int or val is None or not 0 <= contracted <= val
                    or len(allocations) != len(periods)
                    or any(type(amount) is not int or amount < 0 for amount in allocations)
                    or sum(allocations) > contracted):
                raise ContractError('invalid_general_sale_schedule')
            lines.append(dict(id=key, side=side, economic_total=contracted,
                              cash_total=sum(allocations), allocations=list(allocations),
                              provenance=provenance))
        elif key == 'construction' and construction_schedule is not None:
            if (len(construction_schedule) != len(periods)
                    or any(type(amount) is not int or amount < 0 for amount in construction_schedule)
                    or sum(construction_schedule) != val):
                raise ContractError('invalid_construction_schedule')
            lines.append(dict(id=key, side=side, economic_total=val, cash_total=val,
                              allocations=list(construction_schedule), provenance=provenance))
        else:
            line(key, side, val, val, weights, provenance)

    shape(finance, ('opening_cash', 'opening_balance_date', 'loan', 'schedule'), 'finance',
          optional=LEGACY_FINANCE_FIELDS | {'cost_assumption'})
    assumption = finance.get('cost_assumption', {'mode': 'monthly'})
    _finance_cost_assumption(assumption, missing)
    mode = assumption['mode']
    if 'cost_assumption' in finance:
        common['finance_cost_assumption'] = dict(
            **deepcopy(assumption), unit='KRW', basis=FINANCE_COST_BASIS,
        )
    if mode in ('unknown', 'excluded', 'range'):
        missing.append('finance.cost_' + mode)
    alloc_method = assumption.get('allocation_method') if mode == 'total' else None
    if mode != 'monthly' and alloc_method is None:
        missing.append('finance.monthly_cost_allocation_required')
    if finance['opening_balance_date'] is None:
        missing.append('finance.opening_balance_date')
    elif periods and finance['opening_balance_date'] != periods[0] + '-01':
        raise ContractError('opening_balances_must_match_horizon_start')
    cash = evidence(finance['opening_cash'], 'KRW', 'opening_cash', missing)
    # C1 opening cash is a mirrored input, never an alternative financial source.
    if s.get('opening_cash_krw') is None:
        missing.append('scenario.opening_cash_krw')
    elif cash is not None and (s.get('opening_cash_krw') != cash or type(s.get('opening_cash_krw')) is not type(cash)):
        raise ContractError('C1_opening_cash_mismatch')
    loan = finance['loan']
    shape(loan, ('interest_mode',), 'loan', optional=LEGACY_LOAN_FIELDS | OPTIONAL_LOAN_METADATA)
    for k in ('facility_id', 'borrower_id', 'purpose', 'terms_note'):
        if loan.get(k) is not None and not isinstance(loan[k], str):
            raise ContractError('nonempty_text_required:loan.' + k)
    if mode == 'monthly' and loan['interest_mode'] not in ('opening_balance_rate', 'explicit_schedule'):
        raise _loan_terms_error('unsupported_interest_mode', s, lines, periods)
    # annual_rate_bps does not drive any simplified cash flow or interest calculation.
    if mode == 'monthly' and loan.get('annual_rate_bps') is not None:
        evidence(loan['annual_rate_bps'], 'bps_per_year', 'loan.annual_rate_bps', [])
    if mode == 'monthly' and loan['interest_mode'] == 'opening_balance_rate':
        # opening_balance_rate accrued interest from the removed debt roll-forward schedule.
        missing.append('financing_cost_requires_debt_schedule')
    schedule = finance['schedule'] if mode == 'monthly' else []
    if schedule is None:
        missing.append('finance.schedule')
        schedule = []
    if (not isinstance(schedule, list) or any(not isinstance(r, dict) for r in schedule)
            or (schedule and [r.get('month') for r in schedule] != periods)):
        raise ContractError('finance_schedule_must_match_periods')
    if mode == 'monthly' and not schedule:
        missing.append('finance.schedule')
    parsed = []
    for row in schedule:
        shape(row, ('month', *FLOWS), 'finance.schedule', optional=LEGACY_SCHEDULE_FIELDS)
        amounts = {}
        for field in FLOWS:
            if field == 'interest_paid' and loan['interest_mode'] == 'opening_balance_rate':
                if row[field] is not None:
                    raise ContractError('derived_interest_must_not_be_overridden')
                continue
            amounts[field] = evidence(row[field], 'KRW', row['month'] + '.' + field, missing)
        parsed.append(amounts)
    allocated_total_financing = None
    if mode == 'total' and alloc_method is not None and periods and assumption.get('total') is not None:
        total_val = assumption['total'].get('value')
        gs_line = next((row for row in lines if row['id'] == 'general_sale'), None)
        con_line = next((row for row in lines if row['id'] == 'construction'), None)
        if total_val is not None:
            if alloc_method == 'manual':
                weights = assumption['allocation_weights']
                if set(weights) != set(periods):
                    missing.append('finance.monthly_cost_allocation_required')
                else:
                    with localcontext() as ctx:
                        ctx.prec = 80
                        allocated_total_financing = allocate(total_val, [weights[p] for p in periods])
            elif alloc_method == 'uniform':
                allocated_total_financing = _allocate_total_financing(total_val, [0] * len(periods), [0] * len(periods), 'uniform')
            elif total_val == 0:
                allocated_total_financing = [0] * len(periods)
            elif gs_line and con_line and gs_line['allocations'] is not None and con_line['allocations'] is not None:
                allocated_total_financing = _allocate_total_financing(
                    total_val, gs_line['allocations'], con_line['allocations'], 'cumulative_deficit',
                )
                if allocated_total_financing is None:
                    missing.append('finance.deficit_allocation_unavailable')
    common.update(quantity=q, lines=lines, input_snapshot=request)

    if missing:
        scoped, priced_sale_rows, project_cash_flow, pre_financing_summary = _independent(s, lines, periods)
        revenue, cost = scoped.get('revenue'), scoped.get('cost_before_finance')
        if mode == 'total' and assumption['total'] is not None:
            total = assumption['total']['value']
            if total is not None:
                scoped.update(_after_finance(revenue, cost, total))
        if mode == 'range' and all(assumption[k] and assumption[k]['value'] is not None for k in ('lower', 'upper')):
            common['finance_cost_scenarios'] = {
                key: {metric: value for metric, value in _after_finance(revenue, cost, assumption[key]['value']).items()
                      if value is not None}
                for key in ('lower', 'upper')
            }
        if mode == 'monthly' and loan['interest_mode'] == 'explicit_schedule' and parsed and all(
                row.get(field) is not None for row in parsed for field in ('interest_paid', 'fees_paid')):
            finance_cost = sum(row['interest_paid'] + row['fees_paid'] for row in parsed)
            scoped.update(_after_finance(revenue, cost, finance_cost))
        rate_dependency = mode == 'monthly' and loan['interest_mode'] == 'opening_balance_rate'
        unavailable = _unavailable_metrics(scoped, missing, project_cash_flow)
        return dict(**common, status='blocked_missing_inputs', missing_inputs=sorted(set(missing)),
                    scoped_metrics={key: value for key, value in scoped.items() if value is not None},
                    unavailable_metrics=unavailable,
                    priced_sale_rows=priced_sale_rows,
                    **({'project_cash_flow': project_cash_flow} if project_cash_flow is not None else {}),
                    **({'pre_financing_summary': pre_financing_summary} if pre_financing_summary is not None else {}),
                    **({'reason': 'financing_cost_requires_debt_schedule',
                        'financing_cost_dependency': 'opening_balance_rate_requires_removed_debt_schedule'}
                       if rate_dependency else {}),
                    economics=None, periods=None)
    rows = []
    cumulative = 0
    for index, period in enumerate(periods):
        receipts = sum(x['allocations'][index] for x in lines if x['side'] == 'revenue')
        payments = sum(x['allocations'][index] for x in lines if x['side'] == 'cost')
        project_cf = receipts - payments
        cumulative += project_cf
        if allocated_total_financing is not None:
            fin_cost = allocated_total_financing[index]
            flow_fields = dict(interest_paid=None, fees_paid=None, financing_cost=fin_cost)
            provenance = dict(mode='total_allocation', allocation_method=alloc_method,
                              source_ref=token['input_hash'] + ':finance.cost_assumption')
        else:
            f = parsed[index]
            fin_cost = f['interest_paid'] + f['fees_paid']
            flow_fields = dict(**f, financing_cost=fin_cost)
            provenance = dict(mode=loan['interest_mode'],
                              source_ref=token['input_hash'] + ':finance.loan')
        financing_cf = -fin_cost
        closing = cash + project_cf + financing_cf
        rows.append(dict(month=period, opening_cash=cash, **flow_fields,
                         receipts=receipts, payments=payments, project_cf=project_cf,
                         cumulative_project_cf=cumulative,
                         financing_cf=financing_cf,
                         closing_cash=closing, cash_deficit=max(0, -closing),
                         interest_provenance=provenance))
        cash = closing
    _, _, _, pre_financing_summary = _independent(s, lines, periods)
    revenue = sum(x['economic_total'] for x in lines if x['side'] == 'revenue')
    cost = sum(x['economic_total'] for x in lines if x['side'] == 'cost')
    finance_cost = sum(r['financing_cost'] for r in rows)
    economics = dict(scope=budget['coverage'], revenue=revenue, cost_before_finance=cost,
                     scoped_margin_before_finance=revenue-cost,
                     construction_cost_coverage_ratio=_ratio(revenue, cost),
                     **_after_finance(revenue, cost, finance_cost),
                     profit_basis='General-sale residential revenue, direct construction cost, and modeled financing cost only; not total project profit, accounting profit, or overall redevelopment feasibility.')
    return dict(**common, status='calculated', missing_inputs=[], economics=economics, periods=rows,
                pre_financing_summary=pre_financing_summary,
                closing_cash=cash,
                maximum_cash_deficit=max(r['cash_deficit'] for r in rows),
                no_modeled_cash_shortfall=all(r['cash_deficit'] == 0 for r in rows))
