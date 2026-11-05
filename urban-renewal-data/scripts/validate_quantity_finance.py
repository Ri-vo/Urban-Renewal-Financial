"""Replay C1 documented synthetic expectations through the DEV1 ledger."""
import copy
import json
from pathlib import Path
from cashflow_model import FLOW_FIELDS
from quantity_finance_adapter import CONTRACT_VERSION,calculate_run

ROOT=Path(__file__).resolve().parents[1]

def assumed(value):
    return {'value':value,'status':'assumed','note':'C1 documented synthetic fixture; not Gocheok actual data'}

def fixture(units=100,gfa='29000',version=1):
    snapshot={'contract_version':CONTRACT_VERSION,'site_id':'c1_synthetic_site','plan_id':'c1_synthetic_plan',
        'plan_version':version,'source_version':'c1_notion_synthetic_AB_20261105',
        'model_version':'document_fixture_reconstructed_0.1','currency':'KRW','area_unit':'m2',
        'products':[
          {'product_type_id':'housing','source_version':'c1_notion_synthetic_AB_20261105',
           'sale_price_basis':'KRW_per_unit','sale_quantity':assumed(units),'sale_unit_price_krw':assumed(600000000)},
          {'product_type_id':'retail','source_version':'c1_notion_synthetic_AB_20261105',
           'sale_price_basis':'KRW_per_m2','sale_area_m2':assumed('2000'),
           'sale_area_definition':'synthetic commercial sale area, not inferred from residential supply area',
           'sale_unit_price_krw':assumed(5000000)}],
        'construction':{'source_version':'c1_notion_synthetic_AB_20261105','pricing_method':'explicit_area_times_rate',
           'construction_basis_definition':'explicitly assumed total GFA including basement; not a universal cost basis',
           'construction_basis_area_m2':assumed(gfa),'unit_cost_krw_per_m2':assumed(2000000),'vat_included':False}}
    expected={k:snapshot[k] for k in ['site_id','plan_id','plan_version']}
    scenario={**expected,'scenario_id':'c1_synthetic_cash','scenario_version':1,
        'opening_cash':assumed(0),'opening_debt':assumed(0),'timing':[]}
    for month,share in [('2026-01','0.1'),('2026-02','0.9')]:
        flows={k:assumed(0) for k in FLOW_FIELDS if k not in {'sale_receipts','project_payments'}}
        scenario['timing'].append({'month':month,'sale_receipt_fraction':share,
            'construction_payment_fraction':'0.5',**flows})
    return snapshot,scenario,expected

def main():
    output=ROOT/'derived/quantity_finance';output.mkdir(parents=True,exist_ok=True)
    checks=[]
    for name,units,gfa,version,revenue,cost,first,final in [
        ('A',100,'29000',1,70000000000,58000000000,-22000000000,12000000000),
        ('B',110,'30900',2,76000000000,61800000000,-23300000000,14200000000)]:
        snapshot,scenario,expected=fixture(units,gfa,version)
        result=calculate_run(snapshot,scenario,expected)
        actual=result['adapter_result']['financial_inputs']
        assert actual['potential_sales_revenue_krw']==revenue
        assert actual['construction_cost_krw']==cost
        assert result['cashflow']['periods'][0]['closing_cash']==first
        assert result['cashflow']['closing_cash']==final
        data={'fixture_origin':'Reconstructed from C1 Notion synthetic A/B; original C1 code not accessible',
              'quantity_snapshot':snapshot,'financial_scenario':scenario,'expected_identity':expected,'result':result}
        (output/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        checks.append({'fixture':name,'revenue_krw':revenue,'construction_krw':cost,
            'first_month_cash_krw':first,'final_cash_krw':final,'passed':True})
    (output/'validation.json').write_text(json.dumps({'status':'passed_document_fixture_only',
        'product_contract_approved':False,'actual_c1_code_integration_verified':False,'checks':checks},indent=2)+'\n',encoding='utf-8')
    print(json.dumps(checks))

if __name__=='__main__':main()
