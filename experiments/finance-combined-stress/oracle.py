"""Independent Fraction ledger. This module has no production imports."""
from datetime import date, timedelta
from fractions import Fraction as Q
from tests.rv3_oracle import allocate, won

MONTHLY = (
    'month', 'opening_cash', 'opening_debt', 'receipts', 'payments', 'project_cf',
    'financing_cf', 'equity_cf', 'investor_cf', 'closing_cash', 'closing_debt',
    'cash_deficit', 'interest_paid', 'fees_paid', 'debt_draw', 'principal_repayment',
    'equity_injection', 'equity_distribution', 'maturity_unpaid',
)


def later(label, count):
    anchor = date.fromisoformat(label + '-01')
    for _ in range(count):
        anchor = (anchor.replace(day=28) + timedelta(days=4)).replace(day=1)
    return anchor.isoformat()[:7]


def expected(raw, area, linked, cost, delay, exact=None):
    """Read base inputs only. Shift cash by month label after independently allocating it."""
    s, b, f = (raw[k] for k in ('scenario', 'budget', 'finance'))
    months = s['periods']
    general = sum(r['price_krw'] * r['units'] for r in s['price_rows'])
    commercial = won(Q(s['commercial_price_krw_m2']) * Q(raw['plan']['areas']['commercial_far_m2']))
    explicit = raw.get('p33_construction_total')
    unrounded = Q(explicit['value']) if explicit else Q(s['construction_rate_krw_m2']) * Q(area)
    construction = won(unrounded * (Q(11, 10) if cost else 1))
    streams = {}

    def stream(key, economic, cash, shares, side, allocations=None):
        amounts = allocate(cash, list(map(Q, shares))) if allocations is None else allocations
        by_month = {
            later(m, 3) if delay and key in linked else m: a
            for m, a in zip(months, amounts, strict=True) if a
        }
        streams[key] = dict(
            side=side, economic_total=economic, cash_total=sum(by_month.get(m, 0) for m in months),
            allocations=[by_month.get(m, 0) for m in months],
        )
        return {m: a for m, a in by_month.items() if m not in months}

    deferred = {}
    for key, total in (('general_sale', general), ('commercial', commercial)):
        values = exact if key == 'general_sale' else None
        deferred[key] = stream(key, total if values is None else values[0],
                               total, s['receipt_weights'], 'revenue',
                               None if values is None else values[1])
    stream('construction', construction, construction, s['payment_weights'], 'cost')
    for side, collection in (('revenue', b['revenues']), ('cost', b['costs'])):
        for key, item in collection.items():
            stream(side + '.' + key, item['economic_total']['value'], item['cash_total']['value'],
                   item['weights'], side)

    cash, debt = (f[k]['value'] for k in ('opening_cash', 'opening_debt'))
    rows = []
    for i, row in enumerate(f['schedule']):
        start_cash, start_debt = cash, debt
        fixed = {k: row[k]['value'] for k in (
            'fees_paid', 'debt_draw', 'principal_repayment', 'equity_injection', 'equity_distribution')}
        interest = (row['interest_paid']['value'] if f['loan']['interest_mode'] == 'explicit_schedule'
                    else won(Q(start_debt * f['loan']['annual_rate_bps']['value'], 120000)))
        receipt = sum(v['allocations'][i] for v in streams.values() if v['side'] == 'revenue')
        payment = sum(v['allocations'][i] for v in streams.values() if v['side'] == 'cost')
        project = receipt - payment
        funding = fixed['debt_draw'] - fixed['principal_repayment'] - fixed['fees_paid'] - interest
        equity = fixed['equity_injection'] - fixed['equity_distribution']
        cash += project + funding + equity
        debt += fixed['debt_draw'] - fixed['principal_repayment']
        rows.append(dict(month=months[i], opening_cash=start_cash, opening_debt=start_debt,
                         receipts=receipt, payments=payment, project_cf=project, financing_cf=funding,
                         equity_cf=equity, investor_cf=-equity, closing_cash=cash, closing_debt=debt,
                         cash_deficit=max(0, -cash), interest_paid=interest, **fixed,
                         maturity_unpaid=months[i] >= f['loan']['maturity'] and debt > 0))
    revenue = sum(v['economic_total'] for v in streams.values() if v['side'] == 'revenue')
    expense = sum(v['economic_total'] for v in streams.values() if v['side'] == 'cost')
    finance_cost = sum(r['interest_paid'] + r['fees_paid'] for r in rows)
    return dict(
        lines=streams, rows=rows, deferred=deferred,
        metrics=dict(revenue=revenue, direct_construction=construction, cost_before_finance=expense,
                     finance_cost=finance_cost,
                     project_profit=revenue-expense-finance_cost if b['coverage'] == 'declared_complete' else None,
                     first_shortfall_month=next((r['month'] for r in rows if r['cash_deficit']), None),
                     maximum_cash_deficit=max(r['cash_deficit'] for r in rows),
                     peak_debt_before_repayment=max(r['opening_debt'] + r['debt_draw'] for r in rows),
                     closing_cash=cash, closing_debt=debt,
                     maturity_unpaid_months=[r['month'] for r in rows if r['maturity_unpaid']]),
    )
