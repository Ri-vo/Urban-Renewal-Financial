"""V1 P6 independent expected deltas; production comparison is only a target."""
from copy import deepcopy
from fractions import Fraction
from .oracle import CASES,case_terms,expected

SUMMARY=('revenue','cost_before_finance','finance_cost','scoped_margin_before_finance',
         'scoped_margin_after_finance','closing_cash','maximum_cash_deficit')
MONTHLY=('receipts','payments','project_cf','financing_cf','closing_cash','interest_paid','fees_paid')


def values(name):
    """Frozen independent oracle adjusted for DEV1 2.0 (general-sale + construction + explicit financing only)."""
    e=expected(name)
    rev=e['economics']['revenue']-350
    cost=e['economics']['cost_before_finance']-200
    fin=e['economics']['finance_cost']
    summary=dict(revenue=rev,cost_before_finance=cost,finance_cost=fin,
                 scoped_margin_before_finance=rev-cost,scoped_margin_after_finance=rev-cost-fin)
    rev_adj=(0,-60,-210) if name=='receipts_delayed' else (-10,-90,-170)
    pay_adj=(-200,0,0)
    periods=[]
    running_cash=10
    for i,row in enumerate(e['periods']):
        r=row['receipts']+rev_adj[i]
        p=row['payments']+pay_adj[i]
        fees=(3,0,0)[i]
        interest=int(row['interest_paid'])
        financing_cf=-(fees+interest)
        running_cash=running_cash+(r-p)+financing_cf
        periods.append({**row,'receipts':r,'payments':p,'project_cf':r-p,
                        'financing_cf':financing_cf,'closing_cash':running_cash,
                        'interest_paid':interest,'fees_paid':fees})
    summary['closing_cash']=running_cash
    summary['maximum_cash_deficit']=max(0,*(max(0,-p['closing_cash']) for p in periods))
    return summary,periods


def audit_comparison(*,compare_fn=None):
    # No target function participates in deriving expected values above.
    from services.x1_consumer.api import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.comparison import compare
    from .run import audit
    if compare_fn is None:compare_fn=compare
    source_a=build_pipeline().view()
    original=deepcopy(source_a)
    expected_a,months_a=values('base')
    checks=[]
    def check(case,field,wanted,actual):
        if isinstance(wanted,Fraction):
            if wanted.denominator!=1:raise AssertionError('nonintegral_control')
            wanted=wanted.numerator
        checks.append(dict(case=case,field=field,expected=wanted,actual=actual,
                           passed=type(actual) is type(wanted) and actual==wanted))
    def view(name,coverage=None):
        p=build_pipeline();v=p.view();r=deepcopy(v['request'])
        price,rate=CASES[name];terms=case_terms(name)
        r['scenario']['price_rows'][0]['price_krw']=int(price)
        r['scenario']['construction_rate_krw_m2']=rate
        r['scenario']['receipt_weights']=list(terms['receipt_weights'])
        r['finance']['loan']['annual_rate_bps']['value']=terms['annual_bps']
        for row,period in zip(r['finance']['schedule'],expected(name)['periods']):
            row['interest_paid']['value']=int(period['interest_paid'])
        if coverage:r['budget']['coverage']=coverage
        p.edit(p.revision,r)
        mapping=deepcopy(v['screening_mapping']);mapping['plan_version']=p.request['plan']['version']
        p.attach_screening(p.revision,v['screening_input'],v['rule_id'],mapping)
        if not p.accept(Pipeline.execute(p.begin(),p.screening_service)):
            raise AssertionError('candidate_reply_rejected')
        return p.view()
    # Freeze fixture integrity and original arithmetic controls as a prerequisite.
    arithmetic=audit()
    check('arithmetic','all_fields_pass',True,arithmetic['passed']==arithmetic['total'])
    for name in CASES:
        b=view(name);frozen=deepcopy(b)
        out=compare_fn(source_a,b)
        check(name,'state','comparable',out['state'])
        es,ep=values(name)
        for k in SUMMARY:
            for part,wanted in [('baseline',expected_a[k]),('alternative',es[k]),('delta',es[k]-expected_a[k])]:
                check(name,f'metrics.{k}.{part}',wanted,out['metrics'][k][part])
        for i in range(3):
            for k in MONTHLY:
                for part,wanted in [('baseline',months_a[i][k]),('alternative',ep[i][k]),('delta',ep[i][k]-months_a[i][k])]:
                    check(name,f'periods.{i}.{k}.{part}',wanted,out['periods'][i]['metrics'][k][part])
        check(name,'baseline_immutable',True,source_a==original)
        check(name,'alternative_immutable',True,b==frozen)
        check(name,'scope','scenario_only',out['scope'])
        check(name,'legal_status','needs_expert',out['legal_status'])
    # Missing, incompatible and late snapshots are never reported as zero change.
    for state in ('stale','calculating','error'):
        b=deepcopy(source_a);b.update(calculation_state=state,result=None)
        out=compare_fn(source_a,b)
        check(state,'metrics',None,out['metrics']);check(state,'state','not_comparable',out['state'])
    b=deepcopy(source_a);b['mapping']['site_id']='other'
    check('cross_site','metrics',None,compare_fn(source_a,b)['metrics'])
    b=view('base','partial');out=compare_fn(b,b)
    check('partial','project_profit_absent',True,'project_profit' not in out['metrics'])
    check('partial','scoped_margin_delta',0,out['metrics']['scoped_margin_after_finance']['delta'])
    check('partial','known_cash_delta',0,out['metrics']['closing_cash']['delta'])
    return dict(scope='P6_independent_synthetic_delta_and_suppression',
        passed=sum(c['passed'] for c in checks),total=len(checks),checks=checks,
        arithmetic_passed=arithmetic['passed'],arithmetic_total=arithmetic['total'],
        legal_ground_truth_count=0,legal_false_pass_rate=None,actual_project_verified=False)


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args();report=audit_comparison()
    if args.output:args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='checks'}))
    if report['passed']!=report['total']:raise SystemExit(1)
