"""Hand-derived, restricted synthetic ledger. No application/engine imports.

Frozen terms: 100 units, 90m2 supply each, 9000 other residential FAR,
2000 commercial FAR, 1000 excluded above grade, 8000 basement, site10000.
Other revenue economic200+50 versus collected120+50. Other costs200 at t0.
Debt draw300 at t0; repayments100/200; annual12%, opening monthly balances.
This is a control for these terms only, not a second general financial engine.
"""
from fractions import Fraction as F

CASES = {'base':('10','0.02'), 'sale_minus_10pct':('9','0.02'),
         'sale_plus_10pct':('11','0.02'), 'construction_plus_50pct':('10','0.03'),
         'interest_double':('10','0.02'), 'receipts_delayed':('10','0.02'),
         'zero_interest':('10','0.02'), 'zero_sale':('0','0.02'),
         'zero_construction':('10','0'), 'large_sale':('1000000000000','0.02')}


def case_terms(case):
    return dict(annual_bps=2400 if case=='interest_double' else (0 if case=='zero_interest' else 1200),
                receipt_weights=('0','0','1') if case=='receipts_delayed' else ('0.1','0.3','0.6'))


def whole_won(value):
    # Contract: nonnegative amount, cumulative half-up to a whole won.
    value=F(value)+F(1,2)
    return F(value.numerator//value.denominator)


def allocate(total,weights):
    boundaries=[F(0)]
    cumulative=F(0)
    for weight in weights:
        cumulative+=weight
        boundaries.append(whole_won(total*cumulative))
    return [b-a for a,b in zip(boundaries,boundaries[1:])]


def expected(case):
    price,rate=map(F,CASES[case])
    supply=100*90
    far=supply+9000+2000
    total=far+1000+8000
    sale=100*price
    commercial=2000*F('0.05')
    construction=total*rate
    revenue=sale+commercial+200+50
    cost=construction+200
    cash=F(10)
    debt=F(0)
    rows=[]
    terms=case_terms(case)
    receipt_weights=tuple(map(F,terms['receipt_weights']))
    sale_receipts=allocate(sale,receipt_weights)
    commercial_receipts=allocate(commercial,receipt_weights)
    construction_payments=allocate(construction,(F('0.5'),F('0.25'),F('0.25')))
    for i in range(3):
        receipts=sale_receipts[i]+commercial_receipts[i]+(60 if i in (1,2) else 0)+(50 if i==2 else 0)
        payments=construction_payments[i]+(200 if i==0 else 0)
        interest=whole_won(debt*F(terms['annual_bps'],120000))
        draw=300 if i==0 else 0
        repay=(0,100,200)[i]
        equity=100 if i==0 else 0
        distribution=400 if i==2 else 0
        fee=3 if i==0 else 0
        close=cash+receipts-payments+draw-repay-interest-fee+equity-distribution
        closing_debt=debt+draw-repay
        rows.append(dict(opening_cash=cash,receipts=receipts,payments=payments,
            opening_debt=debt,closing_debt=closing_debt,interest_paid=interest,
            closing_cash=close,project_cf=receipts-payments,
            financing_cf=draw-repay-interest-fee,investor_cf=distribution-equity))
        cash,debt=close,closing_debt
    financing=sum(r['interest_paid'] for r in rows)+3
    return dict(quantity=dict(supply_m2=F(supply),far_counted_gfa_m2=F(far),total_gfa_m2=F(total),
            bcr_percent=F(25),mathematical_far_percent=F(200)),
        economics=dict(revenue=revenue,cost_before_finance=cost,finance_cost=financing,
            scoped_margin_before_finance=revenue-cost,project_profit=revenue-cost-financing),
        periods=rows,closing_cash=cash,closing_debt=debt,
        maximum_cash_deficit=max(F(0),-min(r['closing_cash'] for r in rows)))
