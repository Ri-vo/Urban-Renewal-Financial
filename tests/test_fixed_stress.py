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
    for key, value in expected['metrics'].items():
        if key in reply['stress']:
            assert reply['stress'][key] == value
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
    reply = call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms()})
    assert reply['result']['state'] == 'calculated'
    assert reply['result']['stress']['maximum_cash_deficit'] == '966'
    assert server.sessions.get(session['session_id']) == session
    command(server, session, 'edit', request=session['view']['request'])
    assert call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms()}, status=409) == 'risk_baseline_changed'
