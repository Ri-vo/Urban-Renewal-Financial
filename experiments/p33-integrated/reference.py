"""Literal independent source-to-ledger oracle for both P33 site scenarios."""
from fractions import Fraction as Q
from tests.rv3_oracle import allocate, won

BASE = {
 'gocheok': dict(sale=584_993_500_000, cost=300_000_000_000, rate=500, price=957_700_000, units=1),
 'sindang': dict(sale=672_000_000_000, cost=616_808_000_000, rate=550, price=1_600_000_000, units=420),
}


def flow(total, count, sparse):
    return allocate(total, [Q(sparse.get(i,0)) for i in range(count)])


def reference(site, variable=None, value=None):
    source = BASE[site]
    sale, cost, rate = (source[k] for k in ('sale','cost','rate'))
    if variable=='sale_price_krw':
        sale += (value-source['price'])*source['units']
    elif variable=='construction_rate_krw_m2':
        cost = 100000*value
    elif variable=='construction_total_krw':
        cost = value
    elif variable=='annual_rate_bps':
        rate = value
    if site=='gocheok':
        count, opening, draw_index, principal, fee = 40,0,4,170_200_000_000,0
        receipts = flow(sale,count,{i:Q(1,10) for i in (1,6,12,17,22,27,32)}|{39:Q(3,10)})
        other_receipt = flow(169_995_081_000,count,{0:Q(1,2),20:Q(1,2)})
        payments = allocate(cost,[Q(1,40)]*count)
        extra_payment = allocate(345_414_444_000,[Q(1,40)]*count)
    else:
        count, opening, draw_index, principal, fee = 42,20_000_000_000,0,150_000_000_000,1_000_000_000
        receipts = flow(sale,count,{i:Q(1,10) for i in (0,5,11,17,23,29,35)}|{41:Q(3,10)})
        other_receipt = flow(372_500_000_000,count,{0:Q(2,5),20:Q(3,10),41:Q(3,10)})
        other_receipt[-1] += 60_030_000_000
        payments = allocate(cost,[Q(0)]+[Q(1,50)]*40+[Q(1,5)])
        extra_payment = [sum(group) for group in zip(*(flow(cost_component,count,{0:Q(3,10),20:Q(2,5),41:Q(3,10)})
                         for cost_component in (150_000_000_000,25_000_000_000,70_000_000_000,15_000_000_000,25_000_000_000)))]
    cash,debt=opening,0
    rows=[]
    for i in range(count):
        advance=principal if i==draw_index else 0
        repay=principal if i==count-1 else 0
        financing_fee=fee if i==0 else 0
        interest=won(Q(debt*rate,120000))
        collected=receipts[i]+other_receipt[i]
        paid=payments[i]+extra_payment[i]
        cash += collected-paid+advance-repay-interest-financing_fee
        debt += advance-repay
        rows.append(dict(receipts=collected,payments=paid,closing_cash=cash,closing_debt=debt,
                         debt_draw=advance,principal_repayment=repay,interest_paid=interest,fees_paid=financing_fee,
                         cash_deficit=max(0,-cash)))
    revenue=sum(receipts)+sum(other_receipt)
    expenses=sum(payments)+sum(extra_payment)
    finance=sum(r['interest_paid']+r['fees_paid'] for r in rows)
    deficit=max(r['cash_deficit'] for r in rows)
    return dict(rows=rows, revenue=revenue, cost_before_finance=expenses, finance_cost=finance,
                project_profit=revenue-expenses-finance, profit_margin=Q(revenue-expenses-finance,revenue),
                closing_cash=cash, maximum_cash_deficit=deficit, financing_sufficient=deficit==0,
                terminal_debt_unpaid=debt>0, maturity_unpaid=debt>0)


GRIDS = {
 'gocheok': [('sale_price_krw',897_700_000,1_017_700_000,10_000_000),
             ('construction_rate_krw_m2',2_400_000,3_600_000,100_000),
             ('annual_rate_bps',200,800,50)],
 'sindang': [('sale_price_krw',1_300_000_000,1_900_000_000,50_000_000),
             ('construction_total_krw',496_808_000_000,736_808_000_000,20_000_000_000),
             ('annual_rate_bps',250,850,50)],
}


def targets(site):
    base = reference(site)
    return [(key, op, base[key]) for key,op in (
        ('project_profit','>='),('profit_margin','>='),('closing_cash','>='),
        ('maximum_cash_deficit','<='),('financing_sufficient','>='),('terminal_debt_unpaid','<='),
        ('maturity_unpaid','<='))]
