from copy import deepcopy

from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionStore


def with_history(count=4):
    pipeline = build_pipeline('synthetic', calculate=False)
    payload, mapping, rule = deepcopy(pipeline.screening_input), deepcopy(pipeline.screening_mapping), pipeline.rule_id
    for index in range(count):
        replacement = deepcopy(pipeline.request)
        replacement['budget']['scope_note'] += f' edit-{index}'
        pipeline.edit(pipeline.revision, replacement)
    if count:
        mapping['plan_version'] = pipeline.request['plan']['version']
        pipeline.attach_screening(pipeline.revision, payload, rule, mapping)
    return pipeline


def test_execution_snapshot_keeps_inputs_isolated_without_copying_undo_history():
    pipeline = with_history()

    class History(list):
        def __deepcopy__(self, memo):
            raise AssertionError('Execution must not copy unused Undo history')

    pipeline.history = History(pipeline.history)
    expected = deepcopy((pipeline.request, pipeline.response, pipeline.mapping, pipeline.screening_input))
    snapshot = pipeline._execution_snapshot()
    assert snapshot.history == []
    assert snapshot.screening_service is pipeline.screening_service
    snapshot.request['budget']['scope_note'] = 'changed in worker'
    snapshot.response['state'] = 'auth_error'
    snapshot.mapping['basis'] = 'changed in worker'
    snapshot.screening_input['site_id'] = 'changed in worker'
    assert (pipeline.request, pipeline.response, pipeline.mapping, pipeline.screening_input) == expected
    assert len(pipeline.history) == 4


def test_calculation_preserves_undo_and_detaches_returned_result_and_retry():
    pipeline = with_history()
    history, expected = pipeline.history, deepcopy(pipeline.history)
    store = SessionStore(lambda case: pipeline)
    sid = store.create()['session_id']
    body = dict(operation='calculate', operation_id='calculate', revision=pipeline.revision)
    reply = store.command(sid, body)
    assert reply['view']['result']['closing_cash'] == 192
    assert pipeline.history is history and history == expected
    reply['view']['request']['budget']['scope_note'] = 'external request mutation'
    reply['view']['result']['input_snapshot']['budget']['scope_note'] = 'external result mutation'
    again = store.command(sid, body)
    assert again['view']['request'] == pipeline.request
    assert again['view']['result'] == pipeline.current
    assert history == expected
    undone = store.command(sid, dict(operation='undo', operation_id='undo', revision=pipeline.revision))
    assert undone['view']['request']['budget'] == expected[-1][0]['budget']
    assert undone['view']['result'] is None
    assert pipeline.history == expected[:-1]


def test_worker_commits_only_outputs_and_does_not_replace_owned_inputs(monkeypatch):
    pipeline = with_history()
    owned = {key: getattr(pipeline, key) for key in ('request', 'response', 'mapping', 'history', 'screening_input')}
    expected = deepcopy(owned)
    store = SessionStore(lambda case: pipeline)
    sid = store.create()['session_id']
    execute = store._execute

    def worker(snapshot, ticket):
        execute(snapshot, ticket)
        snapshot.request['budget']['scope_note'] = 'worker-local note'
        snapshot.response['freshness'] = {'retrieval': 'stale', 'reference': 'stale'}
        snapshot.mapping['basis'] = 'worker-local mapping'
        snapshot.screening_input['site_id'] = 'worker-local screening'

    monkeypatch.setattr(store, '_execute', worker)
    reply = store.command(sid, dict(operation='calculate', operation_id='calculate', revision=pipeline.revision))
    assert reply['view']['result']['closing_cash'] == 192
    for key, value in owned.items():
        assert getattr(pipeline, key) is value
        assert value == expected[key]


def test_failed_calculation_keeps_history_and_other_session_inputs(monkeypatch):
    store = SessionStore(lambda case: with_history())
    a, b = store.create(), store.create()
    pipeline = store._get(a['session_id'])
    history, expected = pipeline.history, deepcopy(pipeline.history)

    def fail(*args):
        raise RuntimeError('private failure details')

    monkeypatch.setattr(Pipeline, 'execute', fail)
    reply = store.command(a['session_id'], dict(operation='calculate', operation_id='failed', revision=pipeline.revision))
    assert reply['view']['calculation_state'] == 'error'
    assert reply['view']['result'] is None
    assert reply['view']['calculation_error']['code'] == 'calculation_failed'
    assert pipeline.history is history and history == expected
    assert store.get(b['session_id']) == b


def test_finance_and_screening_tickets_remain_detached_from_live_inputs():
    pipeline = with_history()
    expected = deepcopy((pipeline.request, pipeline.mapping, pipeline.screening_input))
    ticket = pipeline.begin()
    ticket['finance']['request']['budget']['scope_note'] = 'external finance ticket mutation'
    ticket['finance']['mapping']['basis'] = 'external mapping mutation'
    ticket['screening_input']['site_id'] = 'external screening ticket mutation'
    assert (pipeline.request, pipeline.mapping, pipeline.screening_input) == expected
    assert not pipeline.is_pending(ticket)
