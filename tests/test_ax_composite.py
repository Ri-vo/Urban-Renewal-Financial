"""Focused C+ regressions for the simplified query module; model calls are mocked."""
import pytest

from tests.test_bf1_rebinding import call, server

from services.ax import query, controller
from services.x1_consumer.sessions import SessionError


def plan(message):
    return dict(tasks=[
        dict(id='q1', task='공사비 비교', source_quotes=['공사비 비교'], conditions=[], depends_on=[]),
        dict(id='q2', task='레시피', source_quotes=['레시피'], conditions=[], depends_on=[]),
        dict(id='q3', task='위험', source_quotes=['위험'], conditions=[], depends_on=['q1']),
    ])


def route_resp(disposition, intent=None, clarification=''):
    return dict(disposition=disposition, intent=intent, clarification=clarification)


def test_individual_task_routing_and_direct_json(monkeypatch):
    message = '공사비 비교 레시피 위험'
    calls = []
    responses = [
        dict(disposition='routable', path='comparables', result_scope=None, clarification=''),
        dict(purposes=['construction_cost']),
        dict(disposition='out_of_scope', path=None, result_scope=None, clarification=''),
        dict(disposition='routable', path='diagnose', result_scope=None, clarification=''),
    ]

    def generate(*args, **kwargs):
        calls.append(args)
        return responses[len(calls) - 1]

    monkeypatch.setattr(query, 'generate_json', generate)
    routes = query.route_queries(message, query.validate_decomposition(plan(message), message),
                                 set(), float('inf'))
    assert len(calls) == 4
    assert routes['q1']['intent'] == {'path': 'comparables', 'purposes': ['construction_cost']}
    assert routes['q2']['disposition'] == 'out_of_scope'
    assert routes['q3']['intent'] == {'path': 'diagnose'}


def test_cycle_and_unquoted_source_rejected():
    message = '공사비 비교 레시피 위험'
    p = plan(message)
    p['tasks'][0]['depends_on'] = ['q3']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)
    p = plan(message)
    p['tasks'][0]['source_quotes'] = ['not in original']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)
    p = plan(message)
    p['tasks'][0]['conditions'] = ['not in original']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)


def test_fixed_condition_missing_rejected():
    q = dict(id='q1', conditions=['일반분양가는 현재 그대로 두고'])
    with pytest.raises(SessionError):
        query._validate_route(route_resp('routable', {'path': 'diagnose'}), q, q['conditions'], '', set())


def test_fixed_value_binding_verified():
    q = dict(id='q1', conditions=['일반분양 576세대를 고정'])
    ok = query._validate_route(
        route_resp('routable', {'path': 'diagnose', 'fixed_values': {'general_sale_units': 576}}),
        q, q['conditions'], '', set(),
    )
    assert ok['disposition'] == 'routable'
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'diagnose', 'fixed_values': {'general_sale_units': 500}}),
            q, q['conditions'], '', set(),
        )


def test_independent_result_and_dependency_block(monkeypatch):
    message = '공사비 비교 레시피 위험'
    p = query.validate_decomposition(plan(message), message)
    monkeypatch.setattr(controller, 'decompose', lambda *_: p)
    monkeypatch.setattr(controller, 'route_queries', lambda *a, **kw: {
        'q1': dict(disposition='routable', intent={'path': 'comparables', 'purposes': ['construction_cost']}),
        'q2': dict(disposition='out_of_scope'),
        'q3': dict(disposition='routable', intent={'path': 'diagnose'}),
    })
    envelope = dict(session_id='s', event_version=1, view={})

    class Store:
        def ax_review_context(self, original, token):
            assert original == envelope and token is None

        def save_ax_review_context(self, original, previous, result):
            assert original == envelope and previous is None and result['token']

        def check_review_binding(self, original):
            assert original == envelope

    calls = []

    def execute(*args, **kwargs):
        calls.append(args[3])
        assert kwargs['from_message'] is True
        return dict(status='supported')

    result = controller.execute_composite(Store(), envelope, 'op', message, execute)
    assert calls == [{'path': 'comparables', 'purposes': ['construction_cost']}]
    assert [item['status'] for item in result['results']] == ['supported', 'out_of_scope', 'blocked']
    assert result['results'][2]['reason'] == 'dependency_binding_not_supported'


def test_explicit_cost_omission_rejected():
    q = dict(id='q1', conditions=['공사비 100억'])
    with pytest.raises(SessionError):
        query._validate_route(route_resp('routable', {'path': 'diagnose'}), q, q['conditions'], '', set())


def test_unsupported_explicit_condition_blocks_default_execution():
    q = dict(id='q1', conditions=['법인세율 25% 조건'])
    res = query._validate_route(route_resp('routable', {'path': 'diagnose'}), q, q['conditions'], '', set())
    assert res == dict(disposition='unsupported', reason='explicit_condition_binding_not_supported')


def test_bound_structured_review_over_http(server):
    session = call(server, '/api/x1/sessions', {'case': 'synthetic'}, status=201)
    path = '/api/ax/sessions/' + session['session_id'] + '/execute'
    binding = dict(event_version=session['event_version'], revision=session['view']['revision'],
                   request_sequence=session['view']['request_sequence'])
    body = dict(operation_id='review-smoke', query_mode='composite', expected_review=binding,
                tasks=[dict(query='사업지 통합 사전검토', depends_on=[], intent=dict(path='review'))])
    result = call(server, path, body)
    assert result['binding']['session_id'] == session['session_id']
    assert result['context_ref']
    assert len(result['review']['report']['sections']) == 8
    assert call(server, path, dict(body, expected_review=dict(binding, event_version=99)), status=409) == 'risk_baseline_changed'


def test_explicit_sqm_price_verifies_exact_amount():
    quote = '㎡당 공사비를 260만원으로 바꿨을 때'
    task = dict(id='q1', query=quote, source_quotes=[quote], conditions=[quote], depends_on=[])
    for rate, expected in [('2600000', 'routable'), ('260000', 'failed')]:
        route = query.structured_route(dict(path='diagnose', construction_rate_krw_m2=rate), task,
                                       task['conditions'], quote, set())
        assert route['disposition'] == expected


def test_preliminary_binds_total_units_and_stated_area_to_the_existing_fields():
    conditions = ['총세대수를 그대로 두고', '연면적 145000㎡']
    for area, expected in [('145000', 'routable'), ('140000', 'failed')]:
        route = query.structured_route(dict(path='preliminary', fixed=['total_units'],
                                            conditions=dict(assumed_total_gfa_m2=area)),
                                       dict(id='q1'), conditions, '', set())
        assert route['disposition'] == expected


def test_clarification_extracts_only_selector_and_preserves_confirmed_intent(monkeypatch):
    old_intent = {'path': 'diagnose', 'sale_price_krw': '950000000', 'fixed_values': {'general_sale_units': 576}}
    task = dict(id='q1', query='59A 가격 변경', source_quotes=['가격 9.5억'],
                conditions=['일반분양 576세대 고정'], depends_on=[])
    pending = dict(query_id='q1', path='diagnose', status='needs_clarification',
                   reason='ax_price_row_ambiguous', clarification='검토할 주택형과 층을 지정해 주세요.')

    monkeypatch.setattr(query, 'generate_json', lambda *a, **kw: dict(
        disposition='resolved', housing_type='59A', floor='2', price_row_id=None, clarification='',
    ))
    resolved = query.resolve_clarification('59A 2층으로 해 줘', pending, old_intent, task,
                                           '가격 9.5억\nClarification answer: 59A 2층으로 해 줘', set())
    assert resolved['disposition'] == 'routable'
    assert resolved['intent'] == {
        'path': 'diagnose',
        'sale_price_krw': '950000000',
        'fixed_values': {'general_sale_units': 576},
        'housing_type': '59A',
        'floor': '2',
    }
