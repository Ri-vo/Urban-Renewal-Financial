"""Frozen case definitions and research-only, explicitly declared horizon controls."""
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import json
import sys

from .oracle import later
from services.x1_consumer.finance_input import fixture_scope

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/p33-integrated'))
from scenarios import gocheok, sindang

SYNTHETIC = 'urban-renewal-data/fixtures/dev1/synthetic_financed.json'
NOTICE = 'services/review_ui/data/r5/baseline_input.json'
P33_G4 = 'experiments/p33-data-acquisition/fixtures/gocheok4.scenario.v3.json'
P33_S10 = 'experiments/p33-data-acquisition/fixtures/sindang10.partial.v2.json'
BOTH = ('general_sale', 'commercial')
RESIDENTIAL = ('general_sale',)
COMMERCIAL = ('commercial',)


@dataclass
class Case:
    name: str
    request: dict
    area: str
    linked: tuple
    source: str = SYNTHETIC
    # An exact residential ledger is a DEV1-side control, outside ordinary X1.
    exact: tuple | None = None
    start_known: bool = True
    derived_horizon: bool = False


def read(path):
    return json.loads((ROOT / path).read_bytes())


def assumed(value, note='Explicit synthetic control'):
    return dict(value=value, unit='KRW', status='assumed', note=note, as_of='2026-11-28')


def cover_tail(request, count=3):
    """Construct an explicit tail control. This is never inferred by the transformer."""
    s, b, f = (request[k] for k in ('scenario', 'budget', 'finance'))
    previous = s['periods'][-1]
    months = [later(previous, n) for n in range(1, count + 1)]
    s['periods'].extend(months)
    for weights in (s['receipt_weights'], s['payment_weights'],
                    *(line['weights'] for book in ('revenues', 'costs') for line in b[book].values())):
        weights.extend(['0'] * count)
    for month in months:
        row = {k: assumed(0, 'Explicit zero in experimental extension') for k in f['schedule'][0] if k != 'month'}
        if f['loan']['interest_mode'] == 'opening_balance_rate':
            row['interest_paid'] = None
        f['schedule'].append(dict(row, month=month))
    return request


def synthetic(res=True, com=True, tail=True):
    r = read(SYNTHETIC)
    r['scenario']['price_rows'][0]['floor'] = None
    if not res:
        r['plan']['products'][0]['units'] = r['scenario']['price_rows'][0]['units'] = 0
    if not com:
        r['scenario']['commercial_price_krw_m2'] = '0'
    return cover_tail(r) if tail else r


def all_cases():
    cases = []
    cases.append(Case('mixed_shared', synthetic(), '29000', BOTH))
    cases.append(Case('residential_only', synthetic(com=False), '29000', RESIDENTIAL))
    cases.append(Case('commercial_only', synthetic(res=False), '20000', COMMERCIAL))
    empty = synthetic(res=False, com=False)
    empty['plan']['products'] = empty['scenario']['price_rows'] = []
    cases.append(Case('no_sales', empty, '20000', ()))
    cases.append(Case('mixed_residential_link_only', synthetic(), '29000', RESIDENTIAL))
    cases.append(Case('mixed_commercial_link_only', synthetic(), '29000', COMMERCIAL))
    cases.append(Case('unknown_sale_start', synthetic(), '29000', BOTH, start_known=False))
    cases.append(Case('overflow_mixed', synthetic(tail=False), '29000', BOTH))

    # 1 m² × 0.49 KRW/m² rounds to zero at baseline, 0.539 rounds to one after stress.
    fractional = synthetic(com=False)
    fractional['plan'].update(construction_basis='explicit', construction_basis_area_m2='1')
    fractional['scenario']['construction_rate_krw_m2'] = '0.49'
    cases.append(Case('round_rate_before_won', fractional, '1', RESIDENTIAL))
    narrow = deepcopy(fractional)
    narrow['scenario']['construction_rate_krw_m2'] = '0.12345678'
    narrow['plan']['construction_basis_area_m2'] = '100000000'
    cases.append(Case('rate_precision_exponent', narrow, '100000000', RESIDENTIAL))
    wide = deepcopy(fractional)
    wide['scenario']['construction_rate_krw_m2'] = '987654321987654321987654'
    cases.append(Case('rate_precision_digits', wide, '1', RESIDENTIAL))
    explicit = synthetic(com=False)
    explicit['scenario']['construction_rate_krw_m2'] = None
    explicit['p33_construction_total'] = dict(
        value=105, unit='KRW', status='observed', note='Synthetic imitation of a source amount',
        as_of='2026-11-28', source_ref='offline:synthetic-direct-ex-vat')
    explicit['budget']['base_evidence']['construction']['vat_basis'] = 'excluded'
    cases.append(Case('round_explicit_half_won', explicit, '29000', RESIDENTIAL))

    fixed_interest = synthetic()
    fixed_interest['finance']['loan']['interest_mode'] = 'explicit_schedule'
    for i, row in enumerate(fixed_interest['finance']['schedule']):
        row['interest_paid'] = assumed(i)
    cases.append(Case('explicit_interest', fixed_interest, '29000', BOTH))

    late_loan = synthetic()
    late_loan['finance']['schedule'][2]['principal_repayment']['value'] = 0
    late_loan['finance']['schedule'][4]['principal_repayment']['value'] = 200
    cases.append(Case('loan_unpaid_at_maturity_then_repaid', late_loan, '29000', BOTH))

    no_loan = synthetic(com=False)
    for row in no_loan['finance']['schedule']:
        for k in ('debt_draw', 'principal_repayment', 'fees_paid'):
            row[k]['value'] = 0
    no_loan['finance']['loan']['limit']['value'] = 0
    cases.append(Case('no_debt', no_loan, '29000', RESIDENTIAL))

    intramonth = synthetic()
    intramonth['finance']['schedule'][1]['debt_draw']['value'] = 50
    intramonth['finance']['schedule'][1]['principal_repayment']['value'] = 150
    cases.append(Case('draw_before_same_month_repayment', intramonth, '29000', BOTH))

    # Exact ledger: original contract 850, 780 collected, 70 already deferred.
    cases.append(Case('existing_deferred_exact', synthetic(com=False), '29000', RESIDENTIAL,
                      exact=(850, [100, 300, 380, 0, 0, 0])))

    round_tail = synthetic(com=False)
    round_tail['scenario']['receipt_weights'] = ['0.9999', '0', '0', '0', '0', '0.0001']
    cases.append(Case('positive_tail_weight_rounds_to_zero', round_tail, '29000', RESIDENTIAL))

    last = synthetic(com=False, tail=False)
    ds = last['scenario']
    ds['periods'] = ['9999-10', '9999-11', '9999-12']
    last['finance']['opening_balance_date'] = '9999-10-01'
    last['finance']['loan'].update(available_from='9999-10', maturity='9999-12')
    for month, row in zip(ds['periods'], last['finance']['schedule'], strict=True):
        row['month'] = month
    # Run a dedicated calendar counterexample (native datetime upper bound).
    cases.append(Case('calendar_upper_limit', last, '29000', RESIDENTIAL))

    r5 = read(NOTICE)
    cases.append(Case('gocheok_rv3_partial', r5, '100000', RESIDENTIAL, NOTICE))
    for tag, package, source in (('gocheok_p33', gocheok(), P33_G4), ('sindang_p33', sindang(), P33_S10)):
        r = package['request']
        if package['construction_total'] is not None:
            r['p33_construction_total'] = package['construction_total']
        cases.append(Case(tag + '_native', r, '100000', RESIDENTIAL, source))
        cases.append(Case(tag + '_aligned_tail', cover_tail(deepcopy(r)), '100000', RESIDENTIAL,
                          source, derived_horizon=True))

    for c in cases:
        c.request['semantic_scope'] = fixture_scope(c.request)
    return cases
