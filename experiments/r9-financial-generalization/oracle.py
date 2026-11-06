"""Two hand-tabulated controls, not a reusable finance engine.

No application imports or reads of DEV1 outputs/requests. Literal schedules are
independently derived from the frozen S1/S2 assumption descriptions. Fraction
only checks S1 contractual opening-balance rounding; S2 interest is exogenous.
"""
from fractions import Fraction


def expected(case):
    million = 1_000_000
    if case == 'S1':
        months = ['2026-11','2026-12','2027-01','2027-02']
        revenue = 8*100*million + 120*million + 20*million
        construction = 1000*500_000
        cost = construction + (100+20+30+10+10)*million
        # general sale + member cash + nonrefundable rent, in million KRW.
        receipts = [100,190,260,350]
        payments = [Fraction(635,2),Fraction(335,2),Fraction(215,2),Fraction(155,2)]
        draws,repay,equity,distributions,fees = [200,0,0,0],[0,0,50,150],[100,0,0,0],[0,0,0,50],[2,0,0,0]
        cash,debt = 5*million,0
        fixed_interest = None
        coverage = 'declared_complete'
    elif case == 'S2':
        months = ['2027-02','2027-03','2027-04','2027-05','2027-06','2027-07']
        revenue = 6*150*million + 50*million
        construction = 1200*600_000
        cost = construction + (30+60+20+30+80)*million
        receipts = [25,25,90,180,270,360]
        payments = [180,236,150,156,78,140]
        draws,repay,equity,distributions,fees = [100,0,50,0,0,0],[0,0,0,100,0,90],[350,0,0,0,0,0],[0]*6,[3,0,0,0,0,0]
        cash,debt = 0,100*million
        fixed_interest = [1_000_000,1_700_000,2_200_000,2_300_000,1_200_000,900_000]
        coverage = 'partial'
    else:
        raise ValueError('only the two frozen controls are defined')
    rows=[]
    for i,m in enumerate(months):
        amount = Fraction(debt,200) if case == 'S1' else Fraction(fixed_interest[i])
        interest = (amount + Fraction(1,2)).numerator // (amount + Fraction(1,2)).denominator
        flows = dict(receipts=int(receipts[i]*million),payments=int(payments[i]*million),
                     debt_draw=draws[i]*million,principal_repayment=repay[i]*million,
                     equity_injection=equity[i]*million,equity_distribution=distributions[i]*million,
                     interest_paid=interest,fees_paid=fees[i]*million)
        project_cf=flows['receipts']-flows['payments']
        financing_cf=flows['debt_draw']-flows['principal_repayment']-interest-flows['fees_paid']
        equity_cf=flows['equity_injection']-flows['equity_distribution']
        closing=cash+project_cf+financing_cf+equity_cf
        next_debt=debt+flows['debt_draw']-flows['principal_repayment']
        rows.append(dict(month=m,opening_cash=cash,opening_debt=debt,**flows,
                         project_cf=project_cf,financing_cf=financing_cf,equity_cf=equity_cf,investor_cf=-equity_cf,
                         closing_cash=closing,closing_debt=next_debt,cash_deficit=max(0,-closing),
                         maturity_unpaid=next_debt>0 and (i>=3)))
        cash,debt=closing,next_debt
    financing=sum(r['interest_paid']+r['fees_paid'] for r in rows)
    return dict(status='calculated',currency='KRW',period_unit='month',
                quantity_total_gfa_m2=1000 if case=='S1' else 1200,
                economics=dict(scope=coverage,revenue=revenue,cost_before_finance=cost,finance_cost=financing,
                               scoped_margin_before_finance=revenue-cost,scoped_margin_after_finance=revenue-cost-financing,
                               project_profit=revenue-cost-financing if case=='S1' else None),
                periods=rows,closing_cash=cash,closing_debt=debt,
                maximum_cash_deficit=max(r['cash_deficit'] for r in rows),
                financing_sufficient=all(r['cash_deficit']==0 for r in rows),terminal_debt_unpaid=debt>0,
                actual_project_verified=False)
