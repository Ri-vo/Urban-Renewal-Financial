"""Run unchanged DEV1 against the two fixed independent schedules."""
import argparse
import copy
import csv
import hashlib
import json
import sys
from pathlib import Path

from oracle import expected

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
sys.path.insert(0,str(REPO/'urban-renewal-data/scripts'))
from dev1_model import binding, calculate


def dump(file, value):
    file.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def differences(actual, wanted, path=''):
    """Subset comparison: every expected field must match, with exact types/units."""
    result=[]
    if isinstance(wanted,dict):
        for k,v in wanted.items():
            if k not in actual:
                result.append(dict(path=path+'.'+k,expected=v,actual=None,reason='missing_field'))
            else:
                result.extend(differences(actual[k],v,path+'.'+k))
    elif isinstance(wanted,list):
        if not isinstance(actual,list) or len(actual)!=len(wanted):
            result.append(dict(path=path,reason='row_count',expected=len(wanted),actual=None if not isinstance(actual,list) else len(actual)))
        else:
            for i,v in enumerate(wanted):
                result.extend(differences(actual[i],v,f'{path}[{i}]'))
    elif type(actual) is not type(wanted) or actual!=wanted:
        result.append(dict(path=path,expected=wanted,actual=actual,diff=actual-wanted if type(actual) is int and type(wanted) is int else None))
    return result


def run(output):
    output.mkdir(parents=True,exist_ok=True)
    results=[]
    for case in ['S1','S2']:
        request=json.loads((ROOT/'fixtures'/f'{case}.json').read_text(encoding='utf-8'))
        before=copy.deepcopy(request)
        token=binding(request)
        # Match the existing DEV1 CLI serialization (C1 Decimal -> string).
        actual=json.loads(json.dumps(calculate(request,token),default=str))
        assert request==before, 'target mutated request'
        wanted=expected(case)
        comparable=copy.deepcopy(actual)
        comparable['quantity_total_gfa_m2']=int(actual['quantity']['values']['total_gfa_m2'])
        diff=differences(comparable,wanted)
        dump(output/f'{case}_expected.json',wanted)
        dump(output/f'{case}_actual.json',actual)
        dump(output/f'{case}_binding.json',token)
        dump(output/f'{case}_differences.json',diff)
        with (output/f'{case}_expected_monthly.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(wanted['periods'][0]),lineterminator='\n');w.writeheader();w.writerows(wanted['periods'])
        cash_residuals=[r['closing_cash']-r['opening_cash']-r['project_cf']-r['financing_cf']-r['equity_cf'] for r in actual['periods']]
        debt_residuals=[r['closing_debt']-r['opening_debt']-r['debt_draw']+r['principal_repayment'] for r in actual['periods']]
        results.append(dict(case=case,input_sha256=hashlib.sha256((ROOT/'fixtures'/f'{case}.json').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
                            difference_count=len(diff),cash_residuals=cash_residuals,debt_residuals=debt_residuals,
                            closing_cash=actual['closing_cash'],closing_debt=actual['closing_debt'],
                            maximum_cash_deficit=actual['maximum_cash_deficit'],
                            interpretation='scenario_only',coverage=request['budget']['coverage']))
    summary=dict(contract='R9-financial-generalization-v1',cases=results,synthetic_cases=2,empirical_project_n=0,
                 empirical_error_rate='not_measured',financing_approval_accuracy='not_measured',
                 rights_allocation='unsupported',actual_project_verified=False,product_activation=False)
    dump(output/'validation.json',summary)
    if any(r['difference_count'] or any(r['cash_residuals']) or any(r['debt_residuals']) for r in results):
        raise AssertionError('independent expected-value mismatch; see differences')
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=ROOT/'reports')
    args=parser.parse_args();print(json.dumps(run(args.output),ensure_ascii=False))
