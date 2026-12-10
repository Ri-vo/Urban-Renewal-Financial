from copy import deepcopy
from types import SimpleNamespace

import pytest

from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.sessions import SessionStore

from .http import dispatch
from .repository import MemoryRepository
from .service import ManagementError, ManagementService
from .test_service import MODEL_VERSION
from .test_store import registration


@pytest.fixture
def registration_flow():
    service = ManagementService(MemoryRepository())
    store = SessionStore(build_pipeline)
    session = store.create()
    view = session['view']
    binding = view['result']['binding']
    body = registration()
    body.update(
        site={'id': binding['site_id']}, plan_ref=binding['plan_id'], scenario_ref=binding['scenario_id'],
        source_snapshot={'source_version': view['source']['source_version'], 'snapshot_id': view['snapshot_id']},
        baseline={'finance_input': view['request'], 'decision': 'hold', 'note': 'Review funding'},
        decision_reference=dict(decision='hold', note='Review funding', session_id=session['session_id'],
                                event_version=session['event_version'], input_hash=binding['input_hash']),
    )
    return service, store, body


def test_http_registration_snapshot_survives_finance_and_baseline_changes(registration_flow):
    service, store, body = registration_flow
    path = '/api/management/projects'
    handler = SimpleNamespace(
        path=path, server=SimpleNamespace(management_service=service), store=lambda: store,
        check_origin=lambda: None, read_body=lambda: body, respond=lambda status, data: (status, data),
    )
    status, project = dispatch(handler, 'POST')
    assert status == 201
    pid = project['id']
    handler.path = f'{path}/{pid}/registration-decision'
    status, captured = dispatch(handler, 'GET')
    assert status == 200 and captured['status'] == 'captured'
    snapshot = captured['snapshot']
    assert (snapshot['decision'], snapshot['note'], snapshot['baseline_version']) == ('hold', 'Review funding', 1)
    assert snapshot['source_snapshot'] == body['source_snapshot']
    assert snapshot['input_hash'] == snapshot['calculation_binding']['input_hash']
    assert snapshot['result']['economics']['scoped_margin_after_finance'] == 412
    assert service.financial_comparison(pid)['finance']['baseline']['scoped_margin_after_finance']['value'] == 412
    request = deepcopy(body['baseline']['finance_input'])
    request['finance']['schedule'][0]['fees_paid']['value'] = 33
    service.revise(pid, dict(expected_version=1, snapshot={'finance_input': request}, reason='fees'))
    result = service.calculate(pid, dict(baseline_version=1, forecast_version=2, model=MODEL_VERSION, input=request))
    assert result['result']['economics']['scoped_margin_after_finance'] == 382
    service.revise(pid, dict(expected_version=1, snapshot={'finance_input': request}, reason='new baseline'), baseline=True)
    assert service.financial_comparison(pid)['finance']['baseline']['scoped_margin_after_finance']['value'] is None
    store.delete(body['decision_reference']['session_id'])
    assert dispatch(handler, 'GET') == (200, captured)
    snapshot['note'] = 'changed by consumer'
    assert dispatch(handler, 'GET')[1]['snapshot']['note'] == 'Review funding'
    handler.path = path
    handler.store = lambda: pytest.fail('A retry must not resolve the live session')
    assert dispatch(handler, 'POST')[0] == 200


def test_reference_conflicts_and_legacy_registration(registration_flow):
    service, store, body = registration_flow
    for field, value in [('event_version', 1), ('input_hash', '0' * 64), ('note', 'different note')]:
        wrong = {**body, 'decision_reference': {**body['decision_reference'], field: value}}
        with pytest.raises(ManagementError, match='decision_reference_conflict'):
            service.register(wrong, resolve_session=store.get)
        assert service.listing() == []
    first, _ = service.register(body, resolve_session=store.get)
    with pytest.raises(ManagementError, match='decision_reference_conflict'):
        service.register({**body, 'proposal_id': 'other'}, resolve_session=store.get)
    assert [item['id'] for item in service.listing()] == [first['id']]
    legacy, _ = service.register(registration('legacy'))
    assert service.registration_decision(legacy['id']) == {
        'status': 'unsupported', 'snapshot': None, 'reason': 'registration_decision_not_captured',
    }


def test_registration_captures_scope_metrics_without_project_profit(registration_flow):
    from services.x1_consumer.pipeline import Pipeline

    service, store, body = registration_flow
    def partial():
        pipeline = build_pipeline(calculate=False)
        pipeline.request['finance']['opening_cash'].update(value=None, status='unknown')
        ticket = pipeline.begin()
        assert pipeline.accept(Pipeline.execute(ticket, pipeline.screening_service))
        return pipeline

    session = store.create(build=partial)
    view = session['view']
    body['decision_reference'].update(session_id=session['session_id'],
                                      event_version=session['event_version'],
                                      input_hash=view['result']['binding']['input_hash'])
    body['baseline']['finance_input'] = view['request']
    project, _ = service.register(body, resolve_session=store.get)
    source = service.financial_comparison(project['id'])['finance']['baseline']
    assert source['binding']['x1_binding'] == view['result']['binding']
    assert source['scoped_metrics']['revenue'] == view['result']['scoped_metrics']['revenue']
    assert source['scoped_margin_after_finance']['value'] is None
    assert source['periods']['value'] is None
