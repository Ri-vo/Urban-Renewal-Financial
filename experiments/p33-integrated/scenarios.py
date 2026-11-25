"""Reproducible P33 research inputs, based on frozen P33-DATA fixtures."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent/'p33-data-acquisition'/'fixtures'


def load(name):
    return json.loads((DATA/name).read_bytes())


def assumed(value, note):
    return dict(value=value, unit='KRW', status='assumed', as_of='2026-11-25', note=note)


def item(value, weights, note):
    return dict(economic_total=assumed(value, note), cash_total=assumed(value, note),
                weights=weights, basis_note=note, vat_basis='excluded')


def weights(size, milestones):
    return [milestones.get(i, '0') for i in range(size)]


def rename(request, name):
    request['plan'].update(plan_id=name, source_version=name, evidence_status='assumed')
    request['scenario'].update(plan_id=name, scenario_id=name)


def gocheok():
    request = load('gocheok4.scenario.v3.json')
    rename(request, 'P33-G4-reconciled-1')
    budget = request['budget']
    budget.update(coverage='declared_complete', scope_note=(
        'Research reconciliation of dated plan totals. General-sale receipts at original notice terms; '
        'remaining plan revenue is an assumed residual, not classified as member revenue. '
        'R5 direct costs and plan expenditure residual are assumed to partition pre-finance costs. '
        'Actual plan expenditure may include financing; this treatment is conditional.'))
    budget['revenues']['other'] = item(169_995_081_000, weights(40,{0:'0.5',20:'0.5'}),
        'Assumes 2024-161 plan revenue less 2025 notice face value reconciles across editions without overlap.')
    budget['costs']['other'] = item(345_414_444_000, request['scenario']['payment_weights'][:],
        'Assumes approved plan expenditure is entirely pre-finance and contains the R5 300bn direct cost.')
    return dict(version='p33-financial-1',request=request,construction_total=None)


def sindang(price=1_600_000_000):
    request = load('sindang10.partial.v2.json')
    rename(request, 'P33-S10-scenario-1')
    plan, scenario, budget, finance = (request[key] for key in ('plan','scenario','budget','finance'))
    months = [f'{2027+i//12}-{i%12+1:02}' for i in range(42)]
    collections = weights(42,{0:'0.1',5:'0.1',11:'0.1',17:'0.1',23:'0.1',29:'0.1',35:'0.1',41:'0.3'})
    progress = ['0']+['0.02']*40+['0.20']
    plan['products'] = [dict(type_id='S10-assumed-84', permit_type_id='assumed', units=420,
        allocation='general_sale', private_m2='84', common_m2=None, supply_m2=None,
        other_common_m2=None, contract_m2=None)]
    plan['allocations'] = dict(general_sale=420, member_including_reserved=745, rental=261)
    plan['areas']['commercial_far_m2'] = '0'
    scenario.update(periods=months, opening_cash_krw=20_000_000_000, receipt_weights=collections,
        payment_weights=progress, commercial_price_krw_m2='0', construction_rate_krw_m2=None,
        price_rows=[dict(row_id='S10-research-price',type_id='S10-assumed-84',floor=None,units=420,price_krw=price)])
    budget.update(coverage='declared_complete',scope_note=(
        '2026 planned unit counts; 2025 contract held unchanged as scenario input, without scope equivalence. '
        'VAT excluded without a VAT cash ledger. 42 months from hypothetical 2027-01. '
        'Progress amounts and dates are scenario assumptions; no automatic receipts waterfall.'))
    for key in budget['base_evidence']:
        budget['base_evidence'][key] = dict(status='assumed', source_ref='P33 assumptions',
            note='Scope, timing and non-contract amounts are research assumptions.', as_of='2026-11-25',
            vat_basis='excluded')
    revenues = {'member': (372_500_000_000,'745 assumed member units × 500m gross scenario receipts'),
                'rental': (60_030_000_000,'261 planned rental units × 230m assumed disposal value'),
                'other': (0,'No other modeled revenue')}
    costs = {'land_rights': (150_000_000_000,'Assumed independent land and settlement cost'),
             'relocation': (25_000_000_000,'Assumed non-loan relocation costs'),
             'indirect': (70_000_000_000,'Assumed indirect project costs'),
             'tax': (15_000_000_000,'Assumed non-VAT taxes'),
             'contingency': (25_000_000_000,'Assumed contingency expenditure'),
             'other': (0,'No remaining modeled costs')}
    for key,(amount,note) in revenues.items():
        timing = weights(42,{41:'1'}) if key=='rental' else weights(42,{0:'0.4',20:'0.3',41:'0.3'})
        budget['revenues'][key] = item(amount,timing,note)
    for key,(amount,note) in costs.items():
        budget['costs'][key] = item(amount,weights(42,{0:'0.3',20:'0.4',41:'0.3'}),note)
    finance.update(opening_cash=assumed(20_000_000_000,'Assumed opening cash'),
                   opening_debt=assumed(0,'Assumed zero opening debt'),opening_balance_date=months[0]+'-01')
    finance['loan'].update(facility_id='S10-scenario-facility',borrower_id='S10-scenario-project',
        available_from=months[0],maturity=months[-1], purpose='Assumed site operating liquidity',
        interest_mode='opening_balance_rate',revolving=False,terms_note='No observed PF facility. Bullet repayment assumed.',
        limit=assumed(220_000_000_000,'Research ceiling'),
        annual_rate_bps=dict(assumed(550,'Research rate'),unit='bps_per_year'))
    finance['schedule'] = [dict(month=month,interest_paid=None,
        equity_injection=assumed(0,'No incremental equity in model'),
        equity_distribution=assumed(0,'No modeled equity distributions'),
        debt_draw=assumed(150_000_000_000 if i==0 else 0,'Assumed opening-month loan draw'),
        principal_repayment=assumed(150_000_000_000 if i==41 else 0,'Assumed terminal repayment'),
        fees_paid=assumed(1_000_000_000 if i==0 else 0,'Assumed upfront financing fee'))
        for i,month in enumerate(months)]
    return dict(version='p33-financial-1',request=request,construction_total=dict(
        value=616_808_000_000,unit='KRW',status='observed',as_of='2025-12-23',
        source_ref='DART:20251223800423+20251223800465',
        note='Observed original contract amount ex VAT. Assumes unchanged amount against 2026 plan for this scenario.'))
