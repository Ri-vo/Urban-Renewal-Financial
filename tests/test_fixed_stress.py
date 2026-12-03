from copy import deepcopy
import importlib

import pytest
from tests.test_bf1_rebinding import server

from services.x1_consumer.fixed_stress import run
from services.x1_consumer.finance_input import fixture_scope
from services.x1_consumer.session import binding, calculate

cases = importlib.import_module('experiments.finance-combined-stress.cases')
oracle = importlib.import_module('experiments.finance-combined-stress.oracle')


def view():
    request = cases.synthetic()
    request['semantic_scope'] = fixture_scope(request)
    result = calculate(request, binding(request))
    return dict(request=request, result=result)


def terms():
    return dict(version='fixed-stress-1', sales_start={'general_sale': '2026-11', 'commercial': '2026-11'},
                streams=['general_sale', 'commercial'], other_revenues_unaffected=True, financing_fixed=True)


@pytest.mark.parametrize('cost,delay', [(False, False), (True, False), (False, True), (True, True)])
def test_four_scenarios_against_independent_oracle(cost, delay):
    baseline = view()
    original = deepcopy(baseline)
    reply = run(baseline, terms(), cost, delay)
    expected = oracle.expected(baseline['request'], '29000', ('general_sale', 'commercial'), cost, delay)
    assert reply['state'] == 'calculated'
    assert set(reply['stress']) == set(expected['metrics']) | {'interest_paid', 'first_shortfall_amount'}
    for key, value in expected['metrics'].items():
        assert reply['stress'][key] == value
    assert reply['monthly']['stress'] == expected['rows']
    assert reply['streams']['stress'] == expected['lines']
    assert baseline == original


def test_overflow_reports_amounts_and_months():
    baseline = view()
    baseline['request'] = cases.synthetic(tail=False)
    baseline['request']['semantic_scope'] = fixture_scope(baseline['request'])
    baseline['result'] = calculate(baseline['request'], binding(baseline['request']))
    response = run(baseline, terms())
    assert response['reason'] == 'receipt_horizon_overflow'
    assert {'stream': 'general_sale', 'month': '2027-04', 'amount': '600'} in response['overflow']


def test_independent_stream_and_unconfirmed_finance_rejected():
    with pytest.raises(ValueError, match='shared_weights_cannot_isolate_stream'):
        run(view(), dict(terms(), streams=['general_sale'], sales_start={'general_sale': '2026-11'}))
    with pytest.raises(ValueError, match='stress_dependencies_unconfirmed'):
        run(view(), dict(terms(), financing_fixed=False))

def test_http_binding_and_stale_run(server):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call, command, session_path

    def factory(_):
        template = build_pipeline()
        request = cases.synthetic()
        request['scenario']['price_rows'][0]['price_krw'] = 100000000000001
        request['semantic_scope'] = fixture_scope(request)
        instance = Pipeline(template.response, request, template.mapping, template.screening_service)
        instance.attach_screening(instance.revision, template.screening_input,
                                  template.rule_id, template.screening_mapping)
        assert instance.accept(Pipeline.execute(instance.begin(), instance.screening_service))
        return instance

    server.sessions = SessionStore(factory)
    session = server.sessions.create()
    path = session_path(session)
    baseline = call(server, path + '/risk/baseline')
    reply = call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms(), 'operation_id': 'stress-1'})
    assert reply['result']['state'] == 'calculated'
    assert reply['result']['stress']['revenue'] == '10000000000000450'
    assert isinstance(reply['result']['monthly']['stress'][0]['receipts'], str)
    assert isinstance(reply['result']['streams']['stress']['general_sale']['economic_total'], str)
    assert call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms(), 'operation_id': 'stress-1'}) == reply
    assert call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': dict(terms(), financing_fixed=False), 'operation_id': 'stress-1'}, status=409) == 'operation_id_conflict'
    assert server.sessions.get(session['session_id']) == session
    command(server, session, 'edit', request=session['view']['request'])
    assert call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms(), 'operation_id': 'stress-1'}, status=409) == 'risk_baseline_changed'

def test_operation_retry_conflict_and_baseline_change():
    from threading import Event, Thread
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionError, SessionStore
    import services.x1_consumer.fixed_stress as stress

    store = SessionStore(build_pipeline)
    session = store.create()
    ref = store.risk_baseline(session['session_id'])
    entered, release = Event(), Event()
    original_run = stress.run

    def delayed(*args):
        entered.set()
        assert release.wait(5)
        return original_run(*args)

    stress.run = delayed
    errors = []
    def worker():
        try:
            store.run_fixed_stress(ref, 'operation', terms())
        except SessionError as error:
            errors.append(error.code)
    try:
        thread = Thread(target=worker)
        thread.start()
        assert entered.wait(5)
        assert store.run_fixed_stress(ref, 'operation', terms())['result']['state'] == 'calculating'
        with pytest.raises(SessionError, match='operation_id_conflict'):
            store.run_fixed_stress(ref, 'operation', dict(terms(), financing_fixed=False))
        store.command(session['session_id'], dict(operation='edit', operation_id='edit',
                      revision=session['view']['revision'], request=session['view']['request']))
        release.set()
        thread.join(5)
        assert not thread.is_alive()
        assert errors == ['risk_baseline_changed']
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            store.run_fixed_stress(ref, 'operation', terms())
    finally:
        release.set()
        stress.run = original_run


def test_complete_baseline_ledger_and_partial_coverage():
    baseline = view()
    baseline['request']['budget']['coverage'] = 'partial'
    baseline['result'] = calculate(baseline['request'], binding(baseline['request']))
    reply = run(baseline, terms())
    expected = oracle.expected(baseline['request'], '29000', ('general_sale', 'commercial'), False, False)
    assert reply['monthly']['baseline'] == expected['rows']
    assert reply['streams']['baseline'] == expected['lines']
    assert reply['stress']['project_profit'] is None
    assert reply['metric_reasons']['project_profit'] == 'partial_coverage'


def test_precision_rejection_and_zero_sales():
    precision = view()
    precision['request']['scenario']['construction_rate_krw_m2'] = '0.12345678'
    precision['result'] = calculate(precision['request'], binding(precision['request']))
    with pytest.raises(ValueError, match='rate_precision_unrepresentable'):
        run(precision, terms())
    empty = view()
    empty['request'] = cases.synthetic(res=False, com=False)
    empty['request']['semantic_scope'] = fixture_scope(empty['request'])
    empty['result'] = calculate(empty['request'], binding(empty['request']))
    with pytest.raises(ValueError, match='no_eligible_sales_cash'):
        run(empty, terms())

def test_http_isolation_and_undo(server):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call, command, session_path

    server.sessions = SessionStore(build_pipeline)
    first, second = server.sessions.create(), server.sessions.create()
    ref = call(server, session_path(first) + '/risk/baseline')
    body = {'baseline': ref, 'terms': terms(), 'operation_id': 'one'}
    assert call(server, session_path(second) + '/fixed-stress', body, status=400) == 'invalid_stress_request'
    edited = command(server, first, 'edit', request=first['view']['request'])
    command(server, edited, 'undo')
    assert call(server, session_path(first) + '/fixed-stress', body, status=409) == 'risk_baseline_changed'


def test_failure_is_retryable_with_new_operation(monkeypatch):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionStore
    import services.x1_consumer.fixed_stress as stress

    store = SessionStore(build_pipeline)
    session = store.create()
    baseline = store.risk_baseline(session['session_id'])
    def fail(*args):
        raise RuntimeError('private details')
    monkeypatch.setattr(stress, 'run', fail)
    failed = store.run_fixed_stress(baseline, 'failed', terms())
    assert failed['result']['state'] == 'error'
    assert failed['result']['reason'] == 'calculation_failed'
    assert failed['result']['recovery']
    assert store.run_fixed_stress(baseline, 'failed', terms()) == failed
    monkeypatch.undo()
    retried = store.run_fixed_stress(baseline, 'retry', terms())
    assert retried['result']['state'] == 'not_calculable'
    assert retried['result']['reason'] == 'receipt_horizon_overflow'

def test_http_concurrent_retry_and_edit(server, monkeypatch):
    from threading import Event, Thread
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call, command, session_path
    import services.x1_consumer.fixed_stress as stress

    server.sessions = SessionStore(build_pipeline)
    session = server.sessions.create()
    path = session_path(session)
    baseline = call(server, path + '/risk/baseline')
    body = {'baseline': baseline, 'terms': terms(), 'operation_id': 'race'}
    entered, release = Event(), Event()
    original = stress.run
    def delayed(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)
    monkeypatch.setattr(stress, 'run', delayed)
    responses = []
    thread = Thread(target=lambda: responses.append(call(server, path + '/fixed-stress', body, status=409)))
    thread.start()
    try:
        assert entered.wait(5)
        assert call(server, path + '/fixed-stress', body)['result']['state'] == 'calculating'
        assert call(server, path + '/fixed-stress', dict(body, terms=dict(terms(), financing_fixed=False)),
                    status=409) == 'operation_id_conflict'
        command(server, session, 'edit', request=session['view']['request'])
    finally:
        release.set()
        thread.join(5)
    assert not thread.is_alive()
    assert responses == ['risk_baseline_changed']

@pytest.mark.parametrize('name', ['gocheok_p33_aligned_tail', 'sindang_p33_aligned_tail'])
def test_site_scenarios_match_independent_full_ledger(name):
    case = next(item for item in cases.all_cases() if item.name == name)
    base = dict(request=case.request, result=calculate(case.request, binding(case.request)))
    assumptions = dict(version='fixed-stress-1', sales_start={'general_sale': case.request['scenario']['periods'][0]},
                       streams=['general_sale'], other_revenues_unaffected=True, financing_fixed=True)
    result = run(base, assumptions)
    expected = oracle.expected(case.request, case.area, case.linked, True, True)
    assert result['state'] == 'calculated'
    assert result['monthly']['stress'] == expected['rows']
    assert result['streams']['stress'] == expected['lines']
    for key, value in expected['metrics'].items():
        assert result['stress'][key] == value

def test_unknown_cash_cost_blocks_fixed_stress_only():
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionError, SessionStore

    def factory(_):
        template = build_pipeline()
        request = cases.synthetic()
        request['budget']['costs']['tax']['cash_total'].update(status='unknown', value=None)
        request['semantic_scope'] = fixture_scope(request)
        pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
        pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, template.screening_mapping)
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline
    store = SessionStore(factory)
    session = store.create()
    assert session['view']['result']['status'] == 'blocked_missing_inputs'
    baseline = store.risk_baseline(session['session_id'])
    assert store.run_fixed_stress(baseline, 'missing-cost', terms())['result']['reason'] == 'risk_baseline_not_calculable'

def test_zero_direct_cost_and_calendar_year_boundary():
    baseline = view()
    baseline['request']['scenario']['construction_rate_krw_m2'] = '0'
    baseline['result'] = calculate(baseline['request'], binding(baseline['request']))
    result = run(baseline, terms())
    assert result['stress']['direct_construction'] == 0
    assert result['delta']['direct_construction'] == 0
    assert result['assumption_provenance']['shifted_sales_start']['general_sale'] == '2027-02'

def test_http_confirmed_failure_replay_and_success(server, monkeypatch):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call, session_path
    import services.x1_consumer.fixed_stress as stress

    def factory(_):
        template = build_pipeline()
        request = cases.synthetic()
        request['semantic_scope'] = fixture_scope(request)
        pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
        pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, template.screening_mapping)
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline

    server.sessions = SessionStore(factory)
    session = server.sessions.create()
    path = session_path(session)
    baseline = call(server, path + '/risk/baseline')
    body = {'baseline': baseline, 'terms': terms(), 'operation_id': 'failed'}
    original = stress.run
    def fail(*args):
        raise RuntimeError('internal')
    monkeypatch.setattr(stress, 'run', fail)
    failed = call(server, path + '/fixed-stress', body)
    assert failed['result']['state'] == 'error'
    assert failed['result']['reason'] == 'calculation_failed'
    monkeypatch.setattr(stress, 'run', original)
    assert call(server, path + '/fixed-stress', body) == failed
    recovered = call(server, path + '/fixed-stress', dict(body, operation_id='recovered'))
    assert recovered['result']['state'] == 'calculated'
    assert recovered['result']['stress']['maximum_cash_deficit'] == '966'
    assert server.sessions.get(session['session_id']) == session
