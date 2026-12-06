"""HTTP and baseline lifecycle validation for the operational P33 contract."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import sys
from threading import Event
from time import perf_counter

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiments/p33-integrated'))
from scenarios import gocheok, sindang
from reference import reference
from tests.test_bf1_rebinding import call, command, pair, server, session_path
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import convert_legacy_request, fixture_scope
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionStore
from domain.finance import p33_underwriting


def fixture(case):
    raw = (sindang() if case == 'sindang' else gocheok())
    template = build_pipeline('synthetic')
    request = convert_legacy_request(raw['request'])
    oracle_rows = reference(case)['rows']
    request['finance']['loan']['interest_mode'] = 'explicit_schedule'
    for row, ref_row in zip(request['finance']['schedule'], oracle_rows):
        row['interest_paid'] = dict(
            value=int(ref_row['interest_paid']), status='assumed', unit='KRW',
            as_of=request['finance']['opening_balance_date'], note='Explicit scenario interest from reference.')
    request['semantic_scope'] = fixture_scope(request)
    if raw['construction_total'] is not None:
        request['p33_construction_total'] = raw['construction_total']
    mapping = dict(template.mapping,plan_site_id=request['plan']['site_id'])
    run = Pipeline(template.response,request,mapping,template.screening_service)
    run.attach_screening(run.revision,template.screening_input,template.rule_id,dict(
        template.screening_mapping,plan_site_id=request['plan']['site_id'],plan_version=request['plan']['version']))
    assert run.accept(Pipeline.execute(run.begin(),run.screening_service))
    return run


def request(ref, operation='p33-search', variable='sale_price_krw', lower='957699999', upper='957700001', step='1', goals=None):
    return dict(baseline=ref,operation_id=operation,variable=variable,lower=lower,upper=upper,step=step,
                price_row=0,targets=goals or [dict(metric='scoped_margin_after_finance',op='>=',value='84753303655')])


@pytest.mark.parametrize('site', ['gocheok','sindang'])
def test_p33_http_apply_and_compare(server,site):
    server.sessions=SessionStore(fixture)
    a=server.sessions.create(site)
    path=session_path(a)+'/reverse/'
    baseline=call(server,path+'baseline')
    ref=baseline['baseline']
    expected_margin = 26_004_500_000 if site == 'sindang' else 260_172_666_655
    assert baseline['current']['metrics']['scoped_margin_after_finance'] == str(expected_margin)
    variable, center = ('construction_total_krw',616_808_000_000) if site=='sindang' else ('sale_price_krw',957_700_000)
    query=request(ref,variable=variable,lower=str(center-1),upper=str(center+1),
                  goals=[dict(metric='scoped_margin_after_finance',op='>=',value=str(expected_margin))])
    reply=call(server,path+'run',query)
    assert reply['best']==str(center)
    assert [p['state'] for p in reply['evaluations']]==(['feasible','feasible','infeasible'] if site=='sindang' else
                                                         ['infeasible','feasible','feasible'])
    assert reply['input_envelope']['construction_total']==a['view']['request'].get('p33_construction_total')
    assert call(server,path+'result',{k:query[k] for k in ('baseline','operation_id')})==reply
    apply=dict(baseline=ref,operation_id=query['operation_id'],candidate_hash=reply['candidate_hash'],confirmed=True)
    assert call(server,path+'apply',dict(apply,confirmed=False),status=409)=='p33_application_not_available'
    b=call(server,path+'apply',apply)
    assert b['session_id']!=a['session_id']
    assert call(server,path+'apply',apply)==b
    assert server.sessions.get(a['session_id'])==a
    assert pair(server,a,b)['comparison']['state']=='comparable'
    if site=='gocheok':
        before=a['view']['request']['budget']['base_evidence']['general_sale']
        after=b['view']['request']['budget']['base_evidence']['general_sale']
    else:
        before=a['view']['request']['p33_construction_total']
        after=b['view']['request']['p33_construction_total']
    assert after['status']=='assumed' and before['source_ref']==after['source_ref']
    new=deepcopy(a['view']['request'])
    new['scenario']['price_rows'][0]['price_krw']+=1
    command(server,a,'edit',request=new)
    assert call(server,path+'apply',apply,status=409)=='risk_baseline_changed'


def test_p33_cancel_late_reply_and_cross_context(server,monkeypatch):
    server.sessions=SessionStore(fixture)
    a,b=(server.sessions.create('gocheok') for _ in range(2))
    path=session_path(a)+'/reverse/'
    baseline=call(server,path+'baseline')['baseline']
    query=request(baseline)
    entered,release=Event(),Event()
    original=p33_underwriting.search
    def paused(*args,**kwargs):
        entered.set()
        assert release.wait(4)
        return original(*args,**kwargs)
    monkeypatch.setattr(p33_underwriting,'search',paused)
    with ThreadPoolExecutor() as worker:
        pending=worker.submit(call,server,path+'run',query)
        try:
            assert entered.wait(4)
            assert call(server,path+'run',query)['status']=='running'
            assert call(server,session_path(b)+'/reverse/result',
                        dict(baseline=baseline,operation_id=query['operation_id']),status=400)=='p33_invalid_request'
            assert call(server,path+'cancel',dict(baseline=baseline,operation_id=query['operation_id']))['status']=='cancelled'
        finally:
            release.set()
        assert pending.result(5)['status']=='cancelled'
    assert a==server.sessions.get(a['session_id'])


def test_concurrent_maximum_grid():
    store=SessionStore(fixture)
    sessions=[store.create(case) for case in ('gocheok','sindang')]
    baselines=[store.reverse.baseline(s['session_id'])['baseline'] for s in sessions]
    started=perf_counter()
    with ThreadPoolExecutor(max_workers=2) as worker:
        jobs=[worker.submit(store.reverse.run,s['session_id'],request(ref,variable='sale_price_krw',
            lower=str(base_price - 128),upper=str(base_price + 128),
            goals=[dict(metric='maximum_cash_deficit',op='<=',value='500000000000')]))
            for s,ref,base_price in zip(sessions,baselines,(957_700_000,1_600_000_000))]
        answers=[job.result(8) for job in jobs]
    assert all(len(r['evaluations'])==257 for r in answers)
    print(f"P33 maximum-grid concurrency wall_ms={(perf_counter()-started)*1000:.1f}; elapsed_ms={[r['elapsed_ms'] for r in answers]}")


def test_selected_row_and_assumption_adoption_undo(server):
    server.sessions=SessionStore(fixture)
    a=server.sessions.create('gocheok')
    path=session_path(a)+'/reverse/'
    ref=call(server,path+'baseline')['baseline']
    view=a['view']
    rows=view['request']['scenario']['price_rows']
    selected=rows[1]
    price=selected['price_krw']
    query=request(ref,lower=str(price),upper=str(price+2),goals=[
        dict(metric='scoped_margin_after_finance',op='>=',value=str(view['result']['economics']['scoped_margin_after_finance']+selected['units'])),
    ])
    query['price_row']=1
    reply=call(server,path+'run',query)
    assert reply['best']==str(price+1)
    apply=dict(baseline=ref,operation_id=query['operation_id'],candidate_hash=reply['candidate_hash'],confirmed=True)
    b=call(server,path+'apply',apply)
    expected=deepcopy(rows)
    expected[1]['price_krw']+=1
    assert b['view']['request']['scenario']['price_rows']==expected
    adopted=deepcopy(view['request'])
    adopted['scenario']['price_rows'][0]['price_krw']+=1
    adopted['budget']['base_evidence']['general_sale'].update(status='assumed',note='Test market assumption adoption')
    edited=command(server,a,'edit',request=adopted)
    assert call(server,path+'apply',apply,status=409)=='risk_baseline_changed'
    command(server,edited,'undo')
    assert call(server,path+'apply',apply,status=409)=='risk_baseline_changed'


def test_reverse_search_uses_scoped_cost_without_opening_cash():
    from domain.finance import p33_underwriting as engine
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.finance_input import model_request

    request = model_request(build_pipeline(calculate=False).request)
    request['finance']['opening_cash'].update(value=None, status='unknown')
    model = dict(version=engine.VERSION, request=request, construction_total=None)
    baseline = engine.forward(model)
    assert baseline['economics'] is None and baseline['periods'] is None
    assert engine.metric(baseline, 'finance_cost') == 8
    assert engine.metric(baseline, 'closing_cash') is None
    legacy = deepcopy(request)
    legacy['finance']['loan']['limit'] = dict(value=1, status='assumed', unit='KRW', as_of='2026-11-05', note='legacy')
    assert engine.metric(engine.forward({**model, 'request': legacy}), 'finance_cost') == 8
    result = engine.search(model, 'construction_rate_krw_m2', 0, 1, 1,
                           [('cost_before_finance', '<=', 100000)])
    assert result['status'] == 'all_feasible' and result['best'] == 1


def test_opening_balance_rate_preserves_independent_metrics_but_search_rejects_after_finance():
    from domain.finance import p33_underwriting as engine
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.finance_input import model_request

    request = model_request(build_pipeline(calculate=False).request)
    request['finance']['loan']['interest_mode'] = 'opening_balance_rate'
    for row in request['finance']['schedule']:
        row['interest_paid'] = None
    model = dict(version=engine.VERSION, request=request, construction_total=None)
    result = engine.forward(model)
    assert result['status'] == 'blocked_missing_inputs'
    assert result['reason'] == 'financing_cost_requires_debt_schedule'
    assert result['scoped_metrics']['cost_before_finance'] is not None
    assert result['economics'] is None and result['periods'] is None
    assert engine.metric(result, 'scoped_margin_after_finance') is None
    search = engine.search(model, 'construction_rate_krw_m2', 0, 1, 1,
                           [('scoped_margin_after_finance', '>=', 0)])
    assert search['status'] == 'unsupported_metric'



def test_partial_semantic_scope_uses_finance_evaluation_for_every_candidate_and_apply(server):
    from services.x1_consumer.p33 import evaluate_candidate, model_for, impact

    def partial(_):
        pipeline = fixture('gocheok')
        pipeline.request.pop('semantic_scope')
        pipeline.request['finance']['opening_cash'].update(value=None, status='unknown')
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline

    server.sessions = SessionStore(partial)
    session = server.sessions.create('partial')
    view = session['view']
    assert view['result']['scoped_metrics'].get('revenue') is not None
    assert view['result']['scoped_metrics'].get('cost_before_finance') is None
    assert view['result']['scoped_metrics']['finance_cost'] is not None
    path = session_path(session) + '/reverse/'
    ref = call(server, path + 'baseline')['baseline']
    query = request(ref, variable='sale_price_krw', lower='957700000', upper='957700001',
                    goals=[dict(metric='revenue', op='>=', value='0')])
    reply = call(server, path + 'run', query)
    assert reply['status'] == 'all_feasible'
    selected = p33_underwriting.candidate(model_for(view), 'sale_price_krw', int(reply['best']), 0)
    expected = evaluate_candidate(selected, view['request'])
    assert reply['candidate']['metrics'] == impact(expected)['metrics']
    assert reply['candidate']['metrics']['revenue'] is not None
    assert reply['candidate']['metrics'].get('cost_before_finance') is None
    applied = call(server, path + 'apply', dict(baseline=ref, operation_id=query['operation_id'],
                   candidate_hash=reply['candidate_hash'], confirmed=True))
    assert impact(applied['view']['result'])['metrics'] == reply['candidate']['metrics']


def test_completed_searches_reclaim_large_results_but_keep_identity_receipts():
    from services.x1_consumer.sessions import SessionError
    store = SessionStore(fixture)
    a = store.create('gocheok')
    sid = a['session_id']
    ref = store.reverse.baseline(sid)['baseline']
    for index in range(34):
        query = request(ref, operation=f'bounded-{index}', lower='957700000', upper='957700000')
        assert store.reverse.run(sid, query)['status'] != 'running'
    entries = store.reverse.operations[sid]
    assert len(entries) == 34
    assert sum('candidate' in op for op in entries.values()) <= 32
    assert store.reverse.run(sid, request(ref, operation='bounded-0', lower='957700000', upper='957700000')) == dict(
        status='failed', reason='p33_result_expired')
