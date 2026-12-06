from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Event

import pytest

from domain.finance import p33_underwriting as engine
from services.data_adapter.service import digest
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.test_p33_product import fixture, request as search_request


def candidate(store):
    a = store.create('gocheok')
    sid = a['session_id']
    ref = store.reverse.baseline(sid)['baseline']
    query = search_request(ref, lower='957700000', upper='957700000')
    reply = store.reverse.run(sid, query)
    return a, query, dict(baseline=ref, operation_id=query['operation_id'],
                         candidate_hash=reply['candidate_hash'], confirmed=True)


@pytest.mark.parametrize('mutation', ['edit', 'cancel', 'delete', 'recalculate'])
def test_apply_is_unlocked_and_rejects_changes_without_creating_a_session(monkeypatch, mutation):
    store = SessionStore(fixture)
    a, query, body = candidate(store)
    other = store.create('sindang')
    sid = a['session_id']
    entered, release = Event(), Event()
    build = store.reverse._build_application

    def paused(*args):
        entered.set()
        assert release.wait(6)
        return build(*args)

    monkeypatch.setattr(store.reverse, '_build_application', paused)
    with ThreadPoolExecutor(3) as pool:
        pending = pool.submit(store.reverse.dispatch, sid, 'apply', body)
        try:
            assert entered.wait(4)
            assert pool.submit(store.get, other['session_id']).result(2) == other
            if mutation == 'delete':
                pool.submit(store.delete, sid).result(2)
            elif mutation == 'cancel':
                pool.submit(store.reverse.dispatch, sid, 'cancel',
                            {key: body[key] for key in ('baseline', 'operation_id')}).result(2)
            else:
                operation = 'calculate' if mutation == 'recalculate' else 'edit'
                command = dict(operation=operation, operation_id='changed', revision=a['view']['revision'])
                if operation == 'edit':
                    command['request'] = a['view']['request']
                pool.submit(store.command, sid, command).result(2)
            expected_ids = set(store._sessions)
        finally:
            release.set()
        with pytest.raises(SessionError, match='not_found|changed|not_available'):
            pending.result(6)
    assert set(store._sessions) == expected_ids


def test_concurrent_apply_is_once_and_failure_can_be_retried(monkeypatch):
    store = SessionStore(fixture)
    a, query, body = candidate(store)
    sid = a['session_id']
    entered, release = Event(), Event()
    build, calls = store.reverse._build_application, []

    def paused(*args):
        calls.append(1)
        entered.set()
        assert release.wait(6)
        return build(*args)

    monkeypatch.setattr(store.reverse, '_build_application', paused)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(store.reverse.dispatch, sid, 'apply', body)
        try:
            assert entered.wait(4)
            second = pool.submit(store.reverse.dispatch, sid, 'apply', body)
        finally:
            release.set()
        assert first.result(6) == second.result(6)
    assert len(calls) == 1 and len(store._sessions) == 2
    assert 'applying' not in store.reverse.operations[sid][body['operation_id']]


def test_failed_apply_keeps_candidate_and_has_no_partial_registration(monkeypatch):
    store = SessionStore(fixture)
    a, query, body = candidate(store)
    build = store.reverse._build_application

    def failed(*args):
        raise SessionError('p33_candidate_replay_failed', 409)

    monkeypatch.setattr(store.reverse, '_build_application', failed)
    with pytest.raises(SessionError, match='replay_failed'):
        store.reverse.dispatch(a['session_id'], 'apply', body)
    assert len(store._sessions) == 1
    assert 'applying' not in store.reverse.operations[a['session_id']][body['operation_id']]
    monkeypatch.setattr(store.reverse, '_build_application', build)
    assert store.reverse.dispatch(a['session_id'], 'apply', body)['session_id'] != a['session_id']


def test_only_new_successful_candidate_expires_old_candidates(monkeypatch):
    store = SessionStore(fixture)
    a, query, body = candidate(store)
    sid = a['session_id']
    entries = store.reverse.operations[sid]
    original = entries.pop(query['operation_id'])
    for index in range(32):
        key = f'old-{index}'
        item = dict(ref=deepcopy(original['ref']), cancel=Event(),
                    fingerprint=digest(dict(query, operation_id=key)),
                    candidate=deepcopy(original['candidate']), reply=deepcopy(original['reply']))
        item['reply']['operation_id'] = key
        entries[key] = item
    search = engine.search

    def failed(*args, **kwargs):
        raise SessionError('p33_budget_exhausted', 503)

    monkeypatch.setattr(engine, 'search', failed)
    with pytest.raises(SessionError):
        store.reverse.run(sid, dict(query, operation_id='failed'))
    def cancelled(*args, **kwargs):
        store.reverse.dispatch(sid, 'cancel', dict(baseline=query['baseline'], operation_id='cancelled'))
        kwargs['checkpoint']()
    monkeypatch.setattr(engine, 'search', cancelled)
    assert store.reverse.run(sid, dict(query, operation_id='cancelled'))['status'] == 'cancelled'
    monkeypatch.setattr(engine, 'search', lambda *args, **kwargs: dict(
        status='all_infeasible', best=None, evaluations=[], regions=[]))
    store.reverse.run(sid, dict(query, operation_id='no-candidate'))
    assert all(entries[f'old-{index}'].get('candidate') for index in range(32))
    monkeypatch.setattr(engine, 'search', search)
    store.reverse.run(sid, dict(query, operation_id='successful'))
    assert entries['old-0']['reply'] == dict(status='failed', reason='p33_result_expired')
    assert sum(bool(op.get('candidate')) for op in entries.values()) == 32
    with pytest.raises(SessionError, match='operation_id_conflict'):
        store.reverse.run(sid, dict(query, operation_id='old-0', upper='957700001'))


def test_receipt_capacity_keeps_existing_operations_and_recovers_on_new_baseline():
    store = SessionStore(fixture, max_commands=2)
    a, query, body = candidate(store)
    sid = a['session_id']
    store.reverse.run(sid, dict(query, operation_id='second'))
    with pytest.raises(SessionError, match='capacity'):
        store.reverse.run(sid, dict(query, operation_id='third'))
    assert store.reverse.dispatch(sid, 'result', {key: body[key] for key in ('baseline', 'operation_id')})['candidate_hash'] == body['candidate_hash']
    assert store.reverse.dispatch(sid, 'cancel', dict(baseline=body['baseline'], operation_id='second'))['status'] == 'cancelled'
    refreshed = store.command(sid, dict(operation='calculate', operation_id='refresh', revision=a['view']['revision']))
    ref = store.reverse.baseline(sid)['baseline']
    store.reverse.run(sid, dict(query, baseline=ref, operation_id='third'))
    assert len(store.reverse.operations[sid]) == 1


def test_default_512_receipts_allow_result_cancel_apply_and_baseline_recovery():
    store = SessionStore(fixture)
    a, query, body = candidate(store)
    sid, ref = a['session_id'], query['baseline']
    for index in range(511):
        store.reverse.dispatch(sid, 'cancel', dict(baseline=ref, operation_id=f'cancel-{index}'))
    assert len(store.reverse.operations[sid]) == store.max_commands == 512
    with pytest.raises(SessionError, match='capacity'):
        store.reverse.run(sid, dict(query, operation_id='full'))
    assert store.reverse.dispatch(sid, 'result', dict(baseline=ref, operation_id=query['operation_id']))['candidate_hash'] == body['candidate_hash']
    applied = store.reverse.dispatch(sid, 'apply', body)
    assert store.reverse.dispatch(sid, 'apply', body) == applied
    assert store.reverse.dispatch(sid, 'cancel', dict(baseline=ref, operation_id='cancel-0'))['status'] == 'cancelled'
    store.command(sid, dict(operation='calculate', operation_id='new-baseline', revision=a['view']['revision']))
    fresh = store.reverse.baseline(sid)['baseline']
    store.reverse.run(sid, dict(query, baseline=fresh, operation_id='full'))
    assert len(store.reverse.operations[sid]) == 1
