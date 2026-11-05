"""Independent Fraction arithmetic benchmark for the complete synthetic fixture.

No imports from C1, DEV1, or their allocation/rounding functions. This is a
developer-owned arithmetic oracle, not V1's external financial signoff.
"""
from fractions import Fraction


def reference(request):
    p, s, b, f = (request[k] for k in ('plan', 'scenario', 'budget', 'finance'))
    assert p['construction_basis'] == 'total_gfa_m2'
    assert p['area_partition'] == 'synthetic_assumed'
    assert f['loan']['interest_mode'] == 'opening_balance_rate'

    def rounded(value):
        return (value.numerator * 2 + value.denominator) // (2 * value.denominator)

    def split(total, shares):
        endpoints = [rounded(total * sum(map(Fraction, shares[:i]))) for i in range(len(shares)+1)]
        return [y-x for x, y in zip(endpoints, endpoints[1:])]

    general = sum(r['units'] * r['price_krw'] for r in s['price_rows'])
    a = p['areas']
    commercial = rounded(Fraction(a['commercial_far_m2']) * Fraction(s['commercial_price_krw_m2']))
    gfa = sum(Fraction(r['supply_m2']) * r['units'] for r in p['products'])
    gfa += sum(Fraction(a[k]) for k in ('other_residential_far_m2', 'commercial_far_m2',
                                      'above_grade_excluded_m2', 'below_grade_gfa_m2'))
    construction = rounded(gfa * Fraction(s['construction_rate_krw_m2']))
    revenues = [split(general, s['receipt_weights']), split(commercial, s['receipt_weights'])]
    costs = [split(construction, s['payment_weights'])]
    economic_revenue, economic_cost = general + commercial, construction
    for collection, target in ((b['revenues'], revenues), (b['costs'], costs)):
        for stream in collection.values():
            target.append(split(stream['cash_total']['value'], stream['weights']))
    economic_revenue += sum(x['economic_total']['value'] for x in b['revenues'].values())
    economic_cost += sum(x['economic_total']['value'] for x in b['costs'].values())
    cash, debt = f['opening_cash']['value'], f['opening_debt']['value']
    rows = []
    for i, row in enumerate(f['schedule']):
        values = {k: row[k]['value'] for k in ('equity_injection', 'debt_draw', 'principal_repayment',
                                              'fees_paid', 'equity_distribution')}
        interest = rounded(Fraction(debt * f['loan']['annual_rate_bps']['value'], 120000))
        receipts, payments = sum(r[i] for r in revenues), sum(r[i] for r in costs)
        project = receipts - payments
        funding = values['debt_draw'] - values['principal_repayment'] - values['fees_paid'] - interest
        equity = values['equity_injection'] - values['equity_distribution']
        next_cash, next_debt = cash + project + funding + equity, debt + values['debt_draw'] - values['principal_repayment']
        rows.append(dict(month=row['month'], opening_cash=cash, opening_debt=debt, **values,
                         interest_paid=interest, receipts=receipts, payments=payments, project_cf=project,
                         financing_cf=funding, equity_cf=equity, investor_cf=-equity,
                         closing_cash=next_cash, closing_debt=next_debt))
        cash, debt = next_cash, next_debt
    finance_cost = sum(r['interest_paid'] + r['fees_paid'] for r in rows)
    return dict(periods=rows, revenue=economic_revenue, cost=economic_cost, finance_cost=finance_cost,
                profit=economic_revenue-economic_cost-finance_cost)
