"""Conditional fixed stress on an immutable, current X1 finance view."""
from copy import deepcopy
from decimal import Decimal, localcontext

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
                project_profit=economics['project_profit'], finance_cost=economics['finance_cost'],
                interest_paid=sum(r['interest_paid'] for r in rows),
                first_shortfall_month=first['month'] if first else None,
                first_shortfall_amount=first['cash_deficit'] if first else 0,
                maximum_cash_deficit=result['maximum_cash_deficit'],
                peak_debt_before_repayment=max(r['opening_debt'] + r['debt_draw'] for r in rows))


def run(view, terms, cost=True, delay=True):
    """Terms are explicit user assumptions bound externally to the baseline run."""
    required = {'version', 'sales_start', 'streams', 'other_revenues_unaffected', 'financing_fixed'}
    if not isinstance(terms, dict) or set(terms) != required or terms['version'] != VERSION:
        raise ValueError('stress_confirmation_required')
    if terms['other_revenues_unaffected'] is not True or terms['financing_fixed'] is not True:
        raise ValueError('stress_dependencies_unconfirmed')
    starts, streams = terms['sales_start'], terms['streams']
    if not isinstance(starts, dict) or not isinstance(streams, list) or len(set(streams)) != len(streams):
        raise ValueError('stress_confirmation_required')
    if any(k not in ('general_sale', 'commercial') for k in streams) or set(starts) != set(streams):
        raise ValueError('stress_confirmation_required')
    base = view['result']
    if base is None or base['status'] != 'calculated':
        raise ValueError('risk_baseline_not_calculable')
    request = deepcopy(view['request'])
    scenario = request['scenario']
    periods = scenario['periods']
    lines = {line['id']: line for line in base['lines']}
    active = {name for name in ('general_sale', 'commercial') if lines[name]['cash_total'] > 0}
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
        weights = scenario['receipt_weights']
        if len(weights) < 4 or any(Decimal(x) != 0 for x in weights[-3:]):
            raise ValueError('shared_weight_tail_not_zero')
        scenario['receipt_weights'] = ['0', '0', '0'] + weights[:-3]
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
    return dict(state='calculated', reason=None, overflow=[], baseline=before, stress=after,
                delta=differences, binding=result['binding'], terms=deepcopy(terms),
                run_id=digest(dict(version=VERSION, baseline=base['binding'], request=request, terms=terms)),
                limitations=result['limitations'],
                unsupported={key: dict(value=None, reason='unsupported') for key in
                             ('pf_eligibility', 'financing_capacity', 'tranches')})
