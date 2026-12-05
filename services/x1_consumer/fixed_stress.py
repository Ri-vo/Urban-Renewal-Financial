"""Conditional fixed stress on an immutable, current X1 finance view."""
from copy import deepcopy
from decimal import Decimal, localcontext
from datetime import datetime, timezone

from domain.quantity.c1_engine import number, ContractError
from services.data_adapter.service import digest
from .session import binding, calculate

VERSION = 'fixed-stress-1'


def add_months(value, count):
    year, month = map(int, value.split('-'))
    year, month = divmod(year * 12 + month - 1 + count, 12)
    if year > 9999:
        raise ValueError('calendar_overflow')
    return f'{year:04d}-{month + 1:02d}'


def metrics(result):
    rows = result['periods']
    first = next((r for r in rows if r['cash_deficit'] > 0), None)
    economics = result['economics']
    return dict(revenue=economics['revenue'], cost_before_finance=economics['cost_before_finance'],
                scoped_margin_before_finance=economics['scoped_margin_before_finance'],
                scoped_margin_after_finance=economics['scoped_margin_after_finance'],
                construction_cost_coverage_ratio=economics['construction_cost_coverage_ratio'],
                construction_and_financing_cost_coverage_ratio=economics['construction_and_financing_cost_coverage_ratio'],
                additional_funding_required=economics['additional_funding_required'],
                remaining_funds=economics['remaining_funds'],
                finance_cost=economics['finance_cost'],
                interest_paid=sum(r['interest_paid'] for r in rows),
                first_shortfall_month=first['month'] if first else None,
                first_shortfall_amount=first['cash_deficit'] if first else 0,
                maximum_cash_deficit=result['maximum_cash_deficit'],
                peak_debt_before_repayment=max(r['opening_debt'] + r['debt_draw'] for r in rows),
                direct_construction=next(line['economic_total'] for line in result['lines'] if line['id'] == 'construction'),
                closing_cash=result['closing_cash'], closing_debt=result['closing_debt'],
                maturity_unpaid_months=[r['month'] for r in rows if r['maturity_unpaid']])


def run(view, terms, cost=True, delay=True):
    """Terms are explicit user assumptions bound externally to the baseline run."""
    required = {'version', 'sales_start', 'streams', 'other_revenues_unaffected', 'financing_fixed'}
    if not isinstance(terms, dict) or set(terms) != required or terms['version'] != VERSION:
        raise ValueError('stress_confirmation_required')
    if terms['other_revenues_unaffected'] is not True or terms['financing_fixed'] is not True:
        raise ValueError('stress_dependencies_unconfirmed')
    starts, streams = terms['sales_start'], terms['streams']
    if (not isinstance(starts, dict) or not isinstance(streams, list)
            or any(not isinstance(item, str) for item in streams) or len(set(streams)) != len(streams)):
        raise ValueError('stress_confirmation_required')
    if any(k != 'general_sale' for k in streams) or set(starts) != set(streams):
        raise ValueError('stress_confirmation_required')
    base = view['result']
    if base is None or base['status'] != 'calculated':
        raise ValueError('risk_baseline_not_calculable')
    request = deepcopy(view['request'])
    scenario = request['scenario']
    periods = scenario['periods']
    lines = {line['id']: line for line in base['lines']}
    active = {name for name in ('general_sale',) if lines[name]['cash_total'] > 0}
    project_schedule = request.get('project_schedule') or {}
    installments = project_schedule.get('payments')
    if delay:
        if not active:
            raise ValueError('no_eligible_sales_cash')
        if set(streams) != active:
            raise ValueError('shared_weights_cannot_isolate_stream')
        overflow = []
        start_overflow = False
        for name in streams:
            start = starts[name]
            if start not in periods:
                raise ValueError('sale_start_or_link_unverified')
            if name == 'general_sale' and project_schedule.get('sale_start') not in (None, start):
                raise ValueError('sale_start_or_link_unverified')
            if any(amount and month < start for month, amount in
                   zip(periods, lines[name]['allocations'], strict=True)):
                raise ValueError('receipts_before_sales_start')
            target = add_months(start, 3)
            if target > periods[-1]:
                start_overflow = True
            for month, amount in zip(periods, lines[name]['allocations'], strict=True):
                if amount and add_months(month, 3) > periods[-1]:
                    overflow.append(dict(stream=name, month=add_months(month, 3), amount=str(amount)))
        if overflow:
            return dict(state='not_calculable', reason='receipt_horizon_overflow', overflow=overflow)
        if start_overflow:
            raise ValueError('sale_start_horizon_overflow')
        if installments is None:
            weights = scenario['receipt_weights']
            if len(weights) < 4 or any(Decimal(x) != 0 for x in weights[-3:]):
                raise ValueError('shared_weight_tail_not_zero')
            scenario['receipt_weights'] = ['0', '0', '0'] + weights[:-3]
        if 'general_sale' in streams and project_schedule.get('sale_start'):
            project_schedule['sale_start'] = add_months(starts['general_sale'], 3)
            for payment in installments or ():
                target = add_months(payment['month'], 3)
                if target > periods[-1]:
                    # A positive ratio can round to zero won in the baseline.
                    raise ValueError('shared_weight_tail_not_zero')
                payment['month'] = target
        for name in streams:
            evidence = request['budget']['base_evidence'][name]
            evidence.update(status='assumed', note=(evidence.get('note') or '') +
                            ' Stress assumption: linked receipts delayed three months; source is baseline.')
    if cost:
        total = request.get('p33_construction_total')
        if total is not None:
            total['value'] = (total['value'] * 11 + 5) // 10
            total.update(status='assumed', note=(total.get('note') or '') +
                         ' Stress assumption: direct construction increased 10%; source is baseline.')
        else:
            with localcontext() as ctx:
                ctx.prec = 80
                rate = format((Decimal(scenario['construction_rate_krw_m2']) * Decimal('1.1')).normalize(), 'f')
            try:
                number(rate, 'construction_rate_krw_m2')
            except ContractError:
                raise ValueError('rate_precision_unrepresentable') from None
            scenario['construction_rate_krw_m2'] = rate
        evidence = request['budget']['base_evidence']['construction']
        evidence.update(status='assumed', note=(evidence.get('note') or '') +
                        ' Stress assumption: direct construction increased 10%; source is baseline.')
    result = calculate(request, binding(request))
    if result['status'] != 'calculated':
        return dict(state='not_calculable', reason=result.get('reason') or result['status'], overflow=[])
    before, after = metrics(base), metrics(result)
    differences = {key: (after[key] - value if type(value) is int and type(after[key]) is int else None)
                   for key, value in before.items()}
    ledger_fields = ('month', 'opening_cash', 'opening_debt', 'receipts', 'payments',
                     'project_cf', 'financing_cf', 'equity_cf', 'investor_cf', 'closing_cash',
                     'closing_debt', 'cash_deficit', 'interest_paid', 'fees_paid', 'debt_draw',
                     'principal_repayment', 'equity_injection', 'maturity_unpaid')
    def ledger(value):
        return [dict((field, row[field]) for field in ledger_fields) for row in value['periods']]
    def lines(value):
        return {line['id']: {key: line[key] for key in ('side', 'economic_total', 'cash_total', 'allocations')}
                for line in value['lines']}
    return dict(state='calculated', reason=None, overflow=[], baseline=before, stress=after,
                monthly=dict(baseline=ledger(base), stress=ledger(result)),
                streams=dict(baseline=lines(base), stress=lines(result)),
                metric_reasons={},
                assumption_provenance=dict(version=VERSION, status='assumed',
                    source='user_confirmation', actor='session_user', created_at=datetime.now(timezone.utc).isoformat(),
                    baseline_input_hash=base['binding']['input_hash'],
                    shifted_sales_start={name: add_months(start, 3) if delay else start
                                         for name, start in starts.items()}),
                delta=differences, binding=result['binding'], terms=deepcopy(terms),
                run_id=digest(dict(version=VERSION, baseline=base['binding'], request=request, terms=terms)),
                limitations=result['limitations'],
                unsupported={key: dict(value=None, reason='unsupported') for key in
                             ('pf_eligibility', 'financing_capacity', 'tranches')})
