"""Execute independently derived controls against pinned candidate modules."""
import argparse
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from .oracle import CASES, case_terms, expected

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'urban-renewal-data/fixtures/dev1/synthetic_financed.json'
BASE_SHA='5f13931df4fc444981862102ac2314b0085c570fe98b19bfe9b02df69be18756'


def audit(*, calculate_fn=None):
    # The oracle was defined before importing the implementation under test.
    from domain.finance.dev1_model import calculate,binding
    from services.screening_adapter import ScreeningService
    if calculate_fn is None: calculate_fn=calculate
    if hashlib.sha256(BASE.read_bytes()).hexdigest()!=BASE_SHA:
        raise ValueError('fixture_version_changed')
    base=json.loads(BASE.read_text(encoding='utf-8'))
    checks=[]
    def check(case,field,wanted,actual):
        if isinstance(wanted,Fraction):
            try: difference=abs(Fraction(str(actual))-wanted)
            except (ValueError,TypeError,ZeroDivisionError): difference=None
            passed=difference is not None and difference<=Fraction(1,1000000)
        else:
            passed=type(actual) is type(wanted) and actual==wanted
        checks.append(dict(case=case,field=field,expected=str(wanted) if isinstance(wanted,Fraction) else wanted,
            actual=str(actual) if isinstance(wanted,Fraction) else actual,passed=passed))
    for name,(price,rate) in CASES.items():
        request=deepcopy(base)
        request['scenario']['price_rows'][0]['price_krw']=int(price)
        request['scenario']['construction_rate_krw_m2']=rate
        request['scenario']['scenario_id']='V1-'+name
        terms=case_terms(name)
        request['finance']['loan']['annual_rate_bps']['value']=terms['annual_bps']
        request['scenario']['receipt_weights']=list(terms['receipt_weights'])
        result=calculate_fn(request,binding(request))
        wanted=expected(name)
        for field,value in wanted['quantity'].items():check(name,'quantity.'+field,value,result['quantity']['values'][field])
        for field,value in wanted['economics'].items():check(name,'economics.'+field,value,result['economics'][field])
        for i,row in enumerate(wanted['periods']):
            for field,value in row.items():check(name,f'periods.{i}.{field}',value,result['periods'][i][field])
        for field in ('closing_cash','closing_debt','maximum_cash_deficit'):check(name,field,wanted[field],result[field])
        check(name,'actual_project_verified',False,result['actual_project_verified'])
    unknown=json.loads((BASE.parent/'unknown_cost.json').read_text(encoding='utf-8'))
    result=calculate_fn(unknown,binding(unknown))
    check('unknown_cost','status','blocked_missing_inputs',result['status'])
    check('unknown_cost','economics',None,result['economics'])
    # Contract-level rejection controls, independent of the exception's wording.
    invalid=[]
    request=deepcopy(base);request['scenario']['price_rows'][0]['price_krw']=-1
    invalid.append(('negative_sale_price',request))
    request=deepcopy(base);request['scenario']['price_rows'][0]['price_krw']=True
    invalid.append(('boolean_sale_price',request))
    request=deepcopy(base);request['scenario']['construction_rate_krw_m2']='-0.01'
    invalid.append(('negative_construction_rate',request))
    request=deepcopy(base);request['scenario']['periods'].reverse()
    invalid.append(('reversed_periods',request))
    request=deepcopy(base);request['finance']['loan']['limit']['value']=299
    invalid.append(('draw_over_limit',request))
    request=deepcopy(base);request['finance']['schedule'][1]['principal_repayment']['value']=301
    invalid.append(('repayment_over_principal',request))
    request=deepcopy(base);request['finance']['loan']['available_from']='2026-12'
    invalid.append(('draw_before_availability',request))
    request=deepcopy(base);request['scenario']['receipt_weights']=['0.1','0.3','0.5']
    invalid.append(('weights_do_not_conserve_total',request))
    for name,request in invalid:
        rejected=False
        try:calculate_fn(request,binding(request))
        except ValueError:rejected=True
        check(name,'contract_rejected',True,rejected)
    request=deepcopy(base);request['finance']['loan']['limit']['value']=300
    result=calculate_fn(request,binding(request))
    check('draw_exact_limit','status','calculated',result['status'])
    check('draw_exact_limit','closing_cash',Fraction(192),result['closing_cash'])
    request=deepcopy(base)
    request['finance']['loan']['annual_rate_bps'].update(value=None,status='unknown')
    result=calculate_fn(request,binding(request))
    check('unknown_rate','status','blocked_missing_inputs',result['status'])
    check('unknown_rate','periods',None,result['periods'])
    fixture=json.loads((ROOT/'services/screening_adapter/fixtures/synthetic.json').read_text(encoding='utf-8'))
    service=ScreeningService(synthetic_rules=[fixture['rule']])
    controls=[('normal','299.9','precheck_pass'),('boundary','300','precheck_pass'),
              ('excess','300.0001','precheck_fail'),('zero','0','precheck_pass'),('unknown',None,'unknown')]
    synthetic_false_pass=0
    for name,area,outcome in controls:
        payload=deepcopy(fixture['input']);payload['areas']['building_footprint_m2']['value']=area
        result=service.evaluate(payload,'SC-03')
        check('screening_'+name,'outcome',outcome,result['outcome'])
        if name=='excess' and result['outcome']=='precheck_pass':synthetic_false_pass+=1
        if area is not None:
            # Independent cross multiplication, no implementation ratio function.
            check('screening_'+name,'threshold_comparison',Fraction(area)*100<=30*1000,result['outcome']=='precheck_pass')
        else:
            check('screening_'+name,'observed_value',None,result['result']['observed_value'])
    real=json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf-8'))
    for fixture in real:
        rule_id=fixture['rule']['rule_id'];result=service.evaluate(fixture['input'],rule_id)
        # These are safety expectations from R03/RG1, NOT independent legal ground truth.
        check('gocheok_'+rule_id,'outcome','needs_expert',result['outcome'])
        check('gocheok_'+rule_id,'threshold',None,result['result']['threshold'])
        check('gocheok_'+rule_id,'actual_active_rules',0,result['rule_scope']['active_real_rules'])
    return dict(scope='restricted_synthetic_arithmetic_and_safety',fixture_sha256=BASE_SHA,
        candidate_origin='7fac6ad540e3e39443228e8d40eee093bdb5d599',
        target_sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in (
            'domain/finance/dev1_model.py',
            'domain/finance/c1_finance_bridge.py',
            'domain/finance/cashflow_model.py',
            'domain/finance/quantity_finance_adapter.py',
            'domain/quantity/c1_engine.py',
            'services/x1_consumer/comparison.py',
            'experiments/r2-screening-rules/screening.py')},
        independent_method='Fraction ledger from frozen terms; no engine imports in oracle',
        rounding_policy='DEV1_CONTRACT.md: cumulative half-up allocations, whole KRW; per-stream totals preserved',
        separate_human_review_completed=False,real_financial_case_validated=False,
        legal_ground_truth_count=0,legal_false_pass_rate=None,
        synthetic_excess_cases=1,synthetic_false_passes=synthetic_false_pass,
        passed=sum(r['passed'] for r in checks),total=len(checks),checks=checks)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    report=audit()
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='checks'},ensure_ascii=False))
    if report['passed']!=report['total']:raise SystemExit(1)


if __name__=='__main__':main()
