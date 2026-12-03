"""User-defined monthly milestones and general-sale payment conditions."""

from domain.quantity.c1_engine import number
from domain.finance.dev1_model import ContractError, month, shape

KINDS = ('deposit', 'installment', 'balance')


def general_sale_weights(request):
    terms = request.get('project_schedule')
    if terms is None:
        return None
    shape(terms, ('construction_start', 'construction_end', 'sale_start', 'payments'), 'project_schedule')
    periods = request['scenario']['periods'] or []
    for field in ('construction_start', 'construction_end', 'sale_start'):
        value = terms[field]
        if value is not None:
            month(value)
            if value not in periods:
                raise ContractError('project_schedule_milestone_outside_period:' + field)
    start, end = terms['construction_start'], terms['construction_end']
    if start and end and start > end:
        raise ContractError('project_schedule_construction_order')
    rows = terms['payments']
    sale_start = terms['sale_start']
    if rows is None:
        weights = request['scenario'].get('receipt_weights')
        if sale_start and isinstance(weights, list) and any(
                due < sale_start and share is not None and number(share, 'receipt_weights') > 0
                for due, share in zip(periods, weights)):
            raise ContractError('project_schedule_receipts_before_sales')
        return None  # The explicit monthly weights remain the selected mode.
    if not isinstance(rows, list):
        raise ContractError('project_schedule_invalid_payments')
    incomplete = not rows or sale_start is None
    shares = dict.fromkeys(periods, 0)
    seen = set()
    previous_month = ''
    previous_kind = -1
    total = 0
    for row in rows:
        shape(row, ('kind', 'month', 'bps'), 'project_schedule.payments')
        kind, due, bps = row['kind'], row['month'], row['bps']
        if kind not in KINDS:
            raise ContractError('project_schedule_invalid_payment_kind')
        order = KINDS.index(kind)
        if order < previous_kind:
            raise ContractError('project_schedule_payment_order')
        previous_kind = order
        if bps is not None:
            if type(bps) is not int or not 0 < bps <= 10_000:
                raise ContractError('project_schedule_invalid_payment_ratio')
            total += bps
        if due is not None:
            month(due)
            if due not in shares or (sale_start and due < sale_start):
                raise ContractError('project_schedule_payment_outside_sales_period')
            if due < previous_month:
                raise ContractError('project_schedule_payment_order')
            previous_month = due
            key = (kind, due)
            if key in seen:
                raise ContractError('project_schedule_duplicate_payment')
            seen.add(key)
            if bps is not None:
                shares[due] += bps
        incomplete |= due is None or bps is None
    if total > 10_000:
        raise ContractError('project_schedule_payment_total_exceeded')
    if incomplete or total < 10_000:
        return [None] * len(periods)
    return [f'{share // 10_000}.{share % 10_000:04d}' for share in shares.values()]
