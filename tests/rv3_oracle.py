"""Independent reference for the fixed R5 account. No production imports."""
from fractions import Fraction
from itertools import accumulate


def won(value):
    value = Fraction(value) + Fraction(1, 2)
    return value.numerator // value.denominator


def allocate(total, weights):
    boundaries = [0, *(won(total * weight) for weight in accumulate(weights))]
    assert boundaries[-1] == total
    return [right - left for left, right in zip(boundaries, boundaries[1:])]


def ledger(sale, construction, bps):
    months = [f'{2025 + index // 12}-{index % 12 + 1:02}' for index in range(4, 44)]
    installments = {'2025-11', '2026-05', '2026-10', '2027-03', '2027-08', '2028-01'}
    weights = {month: Fraction(1, 10) for month in installments | {'2025-06'}}
    weights['2028-08'] = Fraction(3, 10)
    receipts = allocate(sale, [weights.get(month, 0) for month in months])
    payments = allocate(construction, [Fraction(1, 40)] * 40)
    cash = debt = 0
    rows = []
    for index, (month, receipt, payment) in enumerate(zip(months, receipts, payments)):
        draw = 30_000_000_000 if index == 0 else 0
        repay = 30_000_000_000 if index == 39 else 0
        interest = won(Fraction(debt * bps, 120_000))
        operating = receipt - payment
        financing = draw - repay - interest
        close = cash + operating + financing
        end_debt = debt + draw - repay
        rows.append(dict(month=month, opening_cash=cash, opening_debt=debt,
                         receipts=receipt, payments=payment, interest_paid=interest,
                         debt_draw=draw, principal_repayment=repay, closing_cash=close,
                         closing_debt=end_debt, cash_deficit=max(0, -close),
                         project_cf=operating, financing_cf=financing, equity_cf=0,
                         investor_cf=0, equity_injection=0, equity_distribution=0, fees_paid=0,
                         maturity_unpaid=False))
        cash, debt = close, end_debt
    return rows


def totals(rows):
    return dict(receipts=sum(row['receipts'] for row in rows),
                payments=sum(row['payments'] for row in rows),
                interest=sum(row['interest_paid'] for row in rows),
                peak_principal=max(row['opening_debt'] + row['debt_draw'] for row in rows),
                closing_debt=rows[-1]['closing_debt'], closing_cash=rows[-1]['closing_cash'],
                maximum_cash_deficit=max(row['cash_deficit'] for row in rows),
                first_shortfall=next((row['month'] for row in rows if row['cash_deficit']), None))
