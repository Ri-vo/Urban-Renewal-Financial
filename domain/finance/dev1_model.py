"""Versioned DEV1 Alpha contract; explicit scenario economics and one loan facility.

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
FLOWS = ('equity_injection', 'debt_draw', 'principal_repayment', 'fees_paid', 'interest_paid')
LIMITATIONS = [
    'General-sale residential revenue, direct construction cost, and modeled financing only; not total project profit, accounting profit, or IRR.',
    'Excludes member contributions, land and rights, relocation, indirect, tax, and contingency costs; positive partial balance does not establish overall project profitability.',
    'Month-end liquidity only; no automatic borrowing or distribution waterfall.',
    'One facility; no tranches, covenants, refinancing, tax or rights inference.',
    'Modeled liquidity does not establish actual construction payment security or PF eligibility.',
    'X1 adoption, DEV2 transport/persistence/UI and V1 independent signoff are separate gates.',
]


class ContractError(ValueError):
    """Invalid or incompatible request, distinct from unknown and stale."""


def _ratio(numerator, denominator):
    if numerator is None or denominator is None or denominator <= 0:
        return None
    f = Fraction(numerator, denominator)
    return dict(numerator=f.numerator, denominator=f.denominator)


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
            ))
    return scoped, priced_sale_rows, project_cash_flow


def _loan_terms_error(code, scenario, lines, periods):
    """Raise as before for direct callers; X1 alone reads the carried finance-independent totals (#296)."""
    error = ContractError(code)
    scoped, priced_sale_rows, project_cash_flow = _independent(scenario, lines, periods)
    error.independent = dict(scoped_metrics={key: value for key, value in scoped.items() if value is not None},
                             priced_sale_rows=priced_sale_rows,
                             **({'project_cash_flow': project_cash_flow} if project_cash_flow is not None else {}))
    return error


def shape(obj, fields, path):
    if not isinstance(obj, dict) or set(obj) != set(fields):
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


def _debt_path(debt, limit, rate, start, end, loan, ordinals, parsed):
    violations = []
    if limit is not None and debt > limit:
        violations.append('opening_debt_exceeds_limit')
    cumulative_draw = debt  # Conservative non-revolving capacity includes opening debt.
    debt_rows = []
    for ordinal, f in zip(ordinals, parsed):
        if f['debt_draw'] and ((start is not None and ordinal < start) or (end is not None and ordinal > end)):
            violations.append('draw_outside_loan_window')
        cumulative_draw += f['debt_draw']
        next_debt = debt + f['debt_draw'] - f['principal_repayment']
        # Draw before repayment; a simultaneous repayment cannot disguise excess capacity.
        if limit is not None and (debt + f['debt_draw'] > limit or (not loan['revolving'] and cumulative_draw > limit)):
            violations.append('loan_limit_exceeded')
        if next_debt < 0:
            raise ContractError('repayment_exceeds_debt')
        if loan['interest_mode'] == 'opening_balance_rate':
            # Integer half-up: opening principal * basis points / (10000 * 12).
            f['interest_paid'] = (debt * rate + 60000) // 120000 if rate is not None else None
        debt_rows.append(dict(opening_debt=debt, closing_debt=next_debt,
                              maturity_unpaid=(ordinal >= end and next_debt > 0) if end is not None else None))
        debt = next_debt
    return debt_rows, list(dict.fromkeys(violations))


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
        if meta['vat_basis'] not in ('included', 'excluded', 'not_applicable'):
            raise ContractError('explicit_vat_basis_required:' + key)
        val = valuation[field]
        # C1 source and snapshot retained along with explicit valuation assumptions.
        evidence(dict(value=val, unit='KRW', **{k: meta[k] for k in meta if k != 'vat_basis'}),
                 'KRW', key, missing)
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

    shape(finance, ('opening_cash', 'opening_debt', 'opening_balance_date', 'loan', 'schedule'), 'finance')
    if finance['opening_balance_date'] is None:
        missing.append('finance.opening_balance_date')
    elif periods and finance['opening_balance_date'] != periods[0] + '-01':
        raise ContractError('opening_balances_must_match_horizon_start')
    cash = evidence(finance['opening_cash'], 'KRW', 'opening_cash', missing)
    debt = evidence(finance['opening_debt'], 'KRW', 'opening_debt', missing)
    # C1 opening cash is a mirrored input, never an alternative financial source.
    if s.get('opening_cash_krw') is None:
        missing.append('scenario.opening_cash_krw')
    elif cash is not None and (s.get('opening_cash_krw') != cash or type(s.get('opening_cash_krw')) is not type(cash)):
        raise ContractError('C1_opening_cash_mismatch')
    loan = finance['loan']
    shape(loan, ('facility_id', 'borrower_id', 'purpose', 'limit', 'annual_rate_bps',
                 'available_from', 'maturity', 'revolving', 'interest_mode', 'terms_note'), 'loan')
    for k in ('facility_id', 'borrower_id', 'purpose', 'terms_note'):
        text(loan[k], 'loan.' + k)
    start = month(loan['available_from']) if loan['available_from'] is not None else None
    end = month(loan['maturity']) if loan['maturity'] is not None else None
    if start is None:
        missing.append('finance.loan.available_from')
    if end is None:
        missing.append('finance.loan.maturity')
    if (start is not None and end is not None and start > end) or type(loan['revolving']) is not bool:
        raise _loan_terms_error('invalid_loan_window_or_revolving', s, lines, periods)
    if loan['interest_mode'] not in ('opening_balance_rate', 'explicit_schedule'):
        raise _loan_terms_error('unsupported_interest_mode', s, lines, periods)
    limit = evidence(loan['limit'], 'KRW', 'loan.limit', missing)
    rate = evidence(loan['annual_rate_bps'], 'bps_per_year', 'loan.annual_rate_bps',
                    missing if loan['interest_mode'] == 'opening_balance_rate' else [])
    schedule = finance['schedule']
    if schedule is None:
        missing.append('finance.schedule')
        schedule = []
    if (not isinstance(schedule, list) or any(not isinstance(r, dict) for r in schedule)
            or (schedule and [r.get('month') for r in schedule] != periods)):
        raise ContractError('finance_schedule_must_match_periods')
    if not schedule:
        missing.append('finance.schedule')
    parsed = []
    for row in schedule:
        shape(row, ('month', *FLOWS), 'finance.schedule')
        amounts = {}
        for field in FLOWS:
            if field == 'interest_paid' and loan['interest_mode'] == 'opening_balance_rate':
                if row[field] is not None:
                    raise ContractError('derived_interest_must_not_be_overridden')
                continue
            amounts[field] = evidence(row[field], 'KRW', row['month'] + '.' + field, missing)
        parsed.append(amounts)
    common.update(quantity=q, lines=lines, input_snapshot=request)
    debt_rows = []
    debt_error = None
    violations = []
    if (parsed and debt is not None and finance['opening_balance_date'] == periods[0] + '-01'
            and all(row[field] is not None for row in parsed for field in ('debt_draw', 'principal_repayment'))):
        try:
            debt_rows, violations = _debt_path(debt, limit, rate, start, end, loan, ordinals, parsed)
        except ContractError as error:
            debt_error = str(error)
    elif not missing:
        raise ContractError('invalid_debt_inputs')

    if missing or violations or debt_error:
        scoped, priced_sale_rows, project_cash_flow = _independent(s, lines, periods)
        if debt_rows:
            finance_cost = (sum(row['interest_paid'] + row['fees_paid'] for row in parsed)
                            if all(row.get(field) is not None for row in parsed for field in ('interest_paid', 'fees_paid'))
                            else None)
            scoped.update(finance_cost=finance_cost, closing_debt=debt_rows[-1]['closing_debt'],
                          peak_debt_before_repayment=max(row['opening_debt'] + flow['debt_draw']
                                                         for row, flow in zip(debt_rows, parsed)),
                          terminal_debt_unpaid=debt_rows[-1]['closing_debt'] > 0,
                          maturity_unpaid=any(row['maturity_unpaid'] for row in debt_rows) if end is not None else None)
            if scoped.get('revenue') is not None and scoped.get('cost_before_finance') is not None and finance_cost is not None:
                r, c, f = scoped['revenue'], scoped['cost_before_finance'], finance_cost
                scoped.update(
                    scoped_margin_after_finance=r - c - f,
                    construction_and_financing_cost_coverage_ratio=_ratio(r, c + f),
                    additional_funding_required=max(0, c + f - r),
                    remaining_funds=max(0, r - c - f),
                )
        return dict(**common, status='blocked_missing_inputs', missing_inputs=sorted(set(missing)),
                    scoped_metrics={key: value for key, value in scoped.items() if value is not None},
                    priced_sale_rows=priced_sale_rows,
                    **({'project_cash_flow': project_cash_flow} if project_cash_flow is not None else {}),
                    financing_constraints={'state': 'violated' if violations or debt_error else 'undetermined', 'violations': violations + ([debt_error] if debt_error else [])},
                    **({'reason': debt_error or violations[0]} if debt_error or violations else {}), economics=None, periods=None)
    rows = []
    for index, (period, f, debt_row) in enumerate(zip(periods, parsed, debt_rows)):
        receipts = sum(x['allocations'][index] for x in lines if x['side'] == 'revenue')
        payments = sum(x['allocations'][index] for x in lines if x['side'] == 'cost')
        project_cf = receipts - payments
        financing_cf = f['debt_draw'] - f['principal_repayment'] - f['interest_paid'] - f['fees_paid']
        equity_cf = f['equity_injection']
        closing = cash + project_cf + financing_cf + equity_cf
        rows.append(dict(month=period, opening_cash=cash, **debt_row, **f,
                         receipts=receipts, payments=payments, project_cf=project_cf,
                         financing_cf=financing_cf, equity_cf=equity_cf, investor_cf=-equity_cf,
                         closing_cash=closing, cash_deficit=max(0, -closing),
                         interest_provenance=dict(mode=loan['interest_mode'],
                             source_ref=token['input_hash'] + ':finance.loan')))
        cash, debt = closing, debt_row['closing_debt']
    revenue = sum(x['economic_total'] for x in lines if x['side'] == 'revenue')
    cost = sum(x['economic_total'] for x in lines if x['side'] == 'cost')
    finance_cost = sum(r['interest_paid'] + r['fees_paid'] for r in rows)
    economics = dict(scope=budget['coverage'], revenue=revenue, cost_before_finance=cost,
                     finance_cost=finance_cost, scoped_margin_before_finance=revenue-cost,
                     scoped_margin_after_finance=revenue-cost-finance_cost,
                     construction_cost_coverage_ratio=_ratio(revenue, cost),
                     construction_and_financing_cost_coverage_ratio=_ratio(revenue, cost + finance_cost),
                     additional_funding_required=max(0, cost + finance_cost - revenue),
                     remaining_funds=max(0, revenue - cost - finance_cost),
                     profit_basis='General-sale residential revenue, direct construction cost, and modeled financing cost only; not total project profit, accounting profit, or overall redevelopment feasibility.')
    return dict(**common, status='calculated', missing_inputs=[], economics=economics, periods=rows,
                closing_cash=cash, closing_debt=debt,
                maximum_cash_deficit=max(r['cash_deficit'] for r in rows),
                financing_sufficient=all(r['cash_deficit'] == 0 for r in rows),
                terminal_debt_unpaid=debt > 0)
