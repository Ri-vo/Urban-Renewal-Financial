"""Finite-grid research oracle. No production or P33-V-A imports."""
from fractions import Fraction
from tests.rv3_oracle import ledger, totals

SALE, COST, PRICE = 584_993_500_000, 300_000_000_000, 957_700_000
TARGET = 280_118_500_000


def closed_cash(sale, cost, bps):
    interest = (Fraction(30_000_000_000 * bps, 120_000) + Fraction(1, 2)) // 1
    return sale - cost - 39 * interest


def evaluate(axis, value):
    if value is None or isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    sale, cost, bps = SALE, COST, 500
    if axis == 'sale_price_krw_per_unit':
        sale += value - PRICE
    elif axis == 'direct_cost_krw':
        cost = value
    elif axis == 'annual_rate_bps':
        bps = value
    else:
        return None
    return totals(ledger(sale, cost, bps))['closing_cash']


def classify(points, target, direction):
    """Return every contiguous run in the supplied ordered grid, never a real interval."""
    if (direction not in ('min', 'max') or target is None or not points
            or any(points[i][0] >= points[i + 1][0] for i in range(len(points) - 1))):
        return {'status': 'invalid', 'best': None, 'runs': []}
    if any(y is None for _, y in points):
        return {'status': 'unknown', 'best': None, 'runs': []}
    feasible = [x for x, y in points if y >= target]
    runs, start, end = [], None, None
    for x, y in points:
        if y >= target:
            if start is None:
                start = x
            end = x
        elif start is not None:
            runs.append([start, end])
            start = end = None
    if start is not None:
        runs.append([start, end])
    return {'status': 'feasible' if feasible else 'impossible',
            'best': (min(feasible) if direction == 'min' else max(feasible)) if feasible else None,
            'runs': runs}


def synthetic(kind, x):
    """Exact toy models; currency is an abstract integer, not observed project data."""
    if kind == 'limit_cliff':
        # A capped support facility pays a fixed subsidy only when cost <= 4.
        return 6 - x + (5 if x <= 4 else 0)
    if kind == 'maturity':
        # Principal 4 is due now; x is available cash. Unpaid debt is a failure.
        return -4 if x < 4 else x - 4
    if kind == 'timing':
        # Cost 3 precedes the receipt; no bridge credit: minimum monthly cash.
        return min(-3, x - 3)
    if kind == 'rounding':
        # Half-up to whole unit, three identical charges of x/4.
        return 10 - 3 * ((x + 2) // 4)
    if kind == 'disjoint':
        # Fixed setup rebate at x <= 2, then a step cost of 5 above x=4.
        return x + (4 if x <= 2 else 0) - (5 if x > 4 else 0)
    raise ValueError('unsupported synthetic case')
