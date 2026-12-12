"""Focused C+ regressions; model and executor calls are mocked."""
import pytest

from services.ax import query, controller
from services.x1_consumer.sessions import SessionError


def plan(message):
    return dict(objective='review', conditions=[], queries=[
        dict(id='q1', query='공사비 비교', source_quotes=['공사비 비교'], condition_refs=[], depends_on=[]),
        dict(id='q2', query='레시피', source_quotes=['레시피'], condition_refs=[], depends_on=[]),
        dict(id='q3', query='위험', source_quotes=['위험'], condition_refs=[], depends_on=['q1']),
    ])


def route(qid, disposition, intent=''):
    return dict(query_id=qid, disposition=disposition, intent_json=intent, clarification='')


def test_repair_only_missing_route(monkeypatch):
    message = '공사비 비교 레시피 위험'
    calls = []
    def generate(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            return dict(routes=[route('q1', 'routable', '{"path":"comparables","purposes":["construction_cost"]}'),
                                route('q2', 'out_of_scope')])
        return dict(routes=[route('q3', 'routable', '{"path":"diagnose"}')])
    monkeypatch.setattr(query, 'generate_json', generate)
    routes = query.route_queries(message, query.validate_decomposition(plan(message), message),
                                 set(), float('inf'))
    assert len(calls) == 2
    assert routes['q2']['disposition'] == 'out_of_scope'
    assert routes['q3']['intent'] == {'path': 'diagnose'}


def test_cycle_and_unquoted_source_rejected():
    message = '공사비 비교 레시피 위험'
    p = plan(message)
    p['queries'][0]['depends_on'] = ['q3']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)
    p = plan(message)
    p['queries'][0]['source_quotes'] = ['not in original']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)


def test_fixed_condition_missing_rejected():
    q = dict(id='q1')
    c = dict(kind='fixed', field='sale_price')
    with pytest.raises(SessionError):
        query._validate_route(route('q1', 'routable', '{"path":"diagnose"}'), q, [c], '', set())


def test_independent_result_and_dependency_block(monkeypatch):
    message = '공사비 비교 레시피 위험'
    p = query.validate_decomposition(plan(message), message)
    monkeypatch.setattr(controller, 'decompose', lambda _: p)
    monkeypatch.setattr(controller, 'route_queries', lambda *a: {
        'q1': dict(disposition='routable', intent={'path': 'comparables'}),
        'q2': dict(disposition='out_of_scope'),
        'q3': dict(disposition='routable', intent={'path': 'diagnose'}),
    })
    envelope = dict(session_id='s', event_version=1, view={})
    class Store:
        def check_review_binding(self, original):
            assert original == envelope
    calls = []
    def execute(*args, **kwargs):
        calls.append(args[3])
        assert kwargs['from_message'] is True
        return dict(status='supported')
    result = controller.execute_composite(Store(), envelope, 'op', message, execute)
    assert calls == [{'path': 'comparables'}]
    assert [item['status'] for item in result['results']] == ['supported', 'out_of_scope', 'blocked']
    assert result['results'][2]['reason'] == 'dependency_binding_not_supported'


def test_explicit_cost_omission_rejected():
    q = dict(id='q1')
    c = dict(kind='explicit', field='construction_cost')
    with pytest.raises(SessionError):
        query._validate_route(route('q1', 'routable', '{"path":"diagnose"}'), q, [c], '', set())
