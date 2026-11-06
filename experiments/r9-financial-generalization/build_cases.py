"""Build two frozen synthetic DEV1 requests. Does not calculate expected results."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def money(value, unit='KRW'):
    return dict(value=value, status='assumed', unit=unit, as_of='2026-11-06',
                note='R9 invented evaluation assumption; not a paper coefficient or actual project observation.')


def stream(economic, cash, weights, note):
    return dict(economic_total=money(economic), cash_total=money(cash), weights=weights,
                basis_note=note, vat_basis='not_applicable')


def make(case):
    s1 = case == 'S1'
    months = ['2026-11','2026-12','2027-01','2027-02'] if s1 else ['2027-02','2027-03','2027-04','2027-05','2027-06','2027-07']
    n = len(months)
    first, last = ['1'] + ['0']*(n-1), ['0']*(n-1) + ['1']
    plan = dict(site_id='R9-' + case, plan_id=case + '-plan', version=1, source_version='R9-synthetic-v1',
                reference_date='2026-11-06', area_unit='m2', evidence_status='assumed',
                evidence_ids=['R9-'+case+'-assumptions'], scope='general_sale_notice',
                products=[dict(type_id=case+'-sale', permit_type_id='invented', units=8 if s1 else 6,
                               private_m2='50' if s1 else '60', common_m2='20' if s1 else '30',
                               supply_m2='70' if s1 else '90', other_common_m2='0',
                               contract_m2='70' if s1 else '90', allocation='general_sale')],
                total_units=None, allocations=None,
                areas=dict(legal_site_area_m2='2000', building_footprint_m2='300',
                           other_residential_far_m2='0' if s1 else '360', commercial_far_m2='0',
                           above_grade_excluded_m2='40' if s1 else '100', below_grade_gfa_m2='400' if s1 else '200'),
                area_partition='synthetic_assumed', construction_basis='total_gfa_m2')
    receipts = ['0.1','0.2','0.3','0.4'] if s1 else ['0','0','0.1','0.2','0.3','0.4']
    payments = ['0.4','0.3','0.2','0.1'] if s1 else ['0.2','0.2','0.2','0.2','0.1','0.1']
    scenario = dict(site_id=plan['site_id'], plan_id=plan['plan_id'], scenario_id='R9-'+case,
                    version=1, plan_version=1, currency='KRW',
                    price_rows=[dict(row_id=case+'-price', type_id=case+'-sale', units=8 if s1 else 6,
                                     price_krw=100_000_000 if s1 else 150_000_000)],
                    commercial_price_krw_m2='0', construction_rate_krw_m2='500000' if s1 else '600000',
                    periods=months, receipt_weights=receipts, payment_weights=payments,
                    opening_cash_krw=5_000_000 if s1 else 0)
    revenues = dict(
        member=stream(120_000_000,80_000_000,['0.25']*4,'Synthetic reconciliation: 40m noncash economic difference; no member entitlement formula.') if s1 else
               stream(50_000_000,50_000_000,['0.5','0.5','0','0','0','0'],'Assumed member cash; rights allocation not calculated.'),
        rental=stream(20_000_000,20_000_000,['0','0.5','0','0.5'],'Nonrefundable modeled rent; never a deposit.') if s1 else
               stream(0,0,first,'Rental excluded, explicit zero assumption; no refundable liabilities.'),
        other=stream(0,0,first,'Other revenue explicitly excluded.'))
    costs = {k: stream(0,0,first,'Disjoint category explicitly zero in this scoped assumption.')
             for k in ['land_rights','relocation','indirect','tax','contingency','other']}
    if s1:
        for key, value, weights in [('land_rights',100_000_000,first),('relocation',20_000_000,['0.5','0.5','0','0']),
                                     ('indirect',30_000_000,['0.25']*4),('tax',10_000_000,last),('contingency',10_000_000,last)]:
            costs[key] = stream(value,value,weights,'Invented disjoint S1 cost; no tax/rights inference or financing costs here.')
    else:
        for key,value,weights in [('relocation',30_000_000,first),('indirect',60_000_000,['0.1','0.2','0.1','0.2','0.1','0.3']),
                                  ('tax',20_000_000,last),('contingency',30_000_000,last),
                                  ('other',80_000_000,['0','1','0','0','0','0'])]:
            costs[key] = stream(value,value,weights,'Invented S2 cost; other=public-contribution cash assumption, not a regulatory quota; disjoint from construction.')
    # S2 indirect uses explicit unequal shares, preserving exact decimal sums.
    # This is part of the frozen input, not an outcome-dependent adjustment.
    budget = dict(scope_note=('Private redevelopment account; 40m economic/cash reconciliation; all values hypothetical.' if s1 else
                              'Reconstruction account; public-contribution cost assumption. Existing land/history excluded; partial scope, no public subsidy or liability model.'),
                  coverage='declared_complete' if s1 else 'partial',
                  base_evidence={k:dict(status='assumed',source_ref='R9-'+case+'-assumptions',note='Invented valuation; no empirical/legal approval.',
                                       as_of='2026-11-06',vat_basis='not_applicable') for k in ['general_sale','commercial','construction']},
                  revenues=revenues,costs=costs)
    opening_debt = 0 if s1 else 100_000_000
    draw = [200_000_000,0,0,0] if s1 else [100_000_000,0,50_000_000,0,0,0]
    repay = [0,0,50_000_000,150_000_000] if s1 else [0,0,0,100_000_000,0,90_000_000]
    explicit_interest = [1_000_000,1_700_000,2_200_000,2_300_000,1_200_000,900_000]
    finance = dict(opening_cash=money(scenario['opening_cash_krw']),opening_debt=money(opening_debt),
                   opening_balance_date=months[0]+'-01',
                   loan=dict(facility_id=case+'-single-loan',borrower_id=case+'-project-account',purpose='Synthetic project finance only',
                             limit=money(200_000_000 if s1 else 300_000_000),annual_rate_bps=money(600 if s1 else 900,'bps_per_year'),
                             available_from=months[0],maturity=months[-1] if s1 else months[3],revolving=False,
                             interest_mode='opening_balance_rate' if s1 else 'explicit_schedule',
                             terms_note='Caller schedules only; no guarantee, covenant, tranche or automatic refinance. S2 interest is supplied, not inferred from its metadata rate.'),
                   schedule=[dict(month=m,equity_injection=money((100_000_000 if s1 else 350_000_000) if i==0 else 0),
                                  debt_draw=money(draw[i]),principal_repayment=money(repay[i]),
                                  fees_paid=money((2_000_000 if s1 else 3_000_000) if i==0 else 0),
                                  equity_distribution=money(50_000_000 if s1 and i==3 else 0),
                                  interest_paid=None if s1 else money(explicit_interest[i])) for i,m in enumerate(months)])
    return dict(contract_version='dev1-financial-1.0',model_version='dev1-monthly-1.0',
                plan=plan,scenario=scenario,budget=budget,finance=finance)


if __name__ == '__main__':
    (ROOT/'fixtures').mkdir(exist_ok=True)
    for case in ['S1','S2']:
        (ROOT/'fixtures'/f'{case}.json').write_text(json.dumps(make(case),ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
