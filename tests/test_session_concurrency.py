from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from services.x1_consumer.api import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError, SessionStore


@pytest.mark.parametrize('mutation', ['edit', 'cancel', 'delete', 'new_begin'])
def test_calculation_does_not_block_other_sessions_or_overwrite_mutations(monkeypatch, mutation):
    store = SessionStore(lambda case: build_pipeline(case, calculate=False))
    a, b = store.create(), store.create()
    sid, revision = a['session_id'], a['view']['revision']
    begun = store.command(sid, dict(operation='begin', operation_id='begin', revision=revision))
    entered, release = Event(), Event()
    execute = Pipeline.execute

    def paused(ticket, service):
        entered.set()
        assert release.wait(5)
        return execute(ticket, service)

    monkeypatch.setattr(Pipeline, 'execute', paused)
    body = dict(operation='complete', operation_id='finish', revision=revision, job_id=begun['job_id'])
    with ThreadPoolExecutor(3) as pool:
        pending = pool.submit(store.command, sid, body)
        try:
            assert entered.wait(5)
            # A separate worker makes the assertion fail with a timeout if the
            # former global calculation lock is reintroduced.
            assert pool.submit(store.get, b['session_id']).result(2) == b
            if mutation == 'delete':
                pool.submit(store.delete, sid).result(2)
            else:
                operation = 'begin' if mutation == 'new_begin' else mutation
                extra = {'request': a['view']['request']} if operation == 'edit' else (
                    {'job_id': begun['job_id']} if operation == 'cancel' else {})
                pool.submit(store.command, sid, dict(operation=operation, operation_id='mutation',
                    revision=revision, **extra)).result(2)
            after = None if mutation == 'delete' else store.get(sid)
        finally:
            release.set()
        with pytest.raises(SessionError, match='session_not_found|outdated_job'):
            pending.result(5)
        if after is not None:
            assert store.get(sid) == after


def test_identical_inflight_command_executes_once(monkeypatch):
    store = SessionStore(lambda case: build_pipeline(case, calculate=False))
    a = store.create()
    entered, release = Event(), Event()
    execute, calls = Pipeline.execute, []

    def paused(ticket, service):
        calls.append(ticket)
        entered.set()
        assert release.wait(5)
        return execute(ticket, service)

    monkeypatch.setattr(Pipeline, 'execute', paused)
    body = dict(operation='calculate', operation_id='once', revision=a['view']['revision'])
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(store.command, a['session_id'], body)
        try:
            assert entered.wait(5)
            second = pool.submit(store.command, a['session_id'], body)
        finally:
            release.set()
        assert first.result(5) == second.result(5)
    assert len(calls) == 1
    assert store.get(a['session_id'])['view']['result']['closing_cash'] == 422


@pytest.mark.parametrize('operation', ['complete', 'cancel', 'undo'])
def test_capacity_reserves_recovery_and_idempotency(operation):
    store = SessionStore(lambda case: build_pipeline(case, calculate=False), max_commands=1)
    a = store.create()
    sid, revision = a['session_id'], a['view']['revision']
    if operation == 'undo':
        store.command(sid, dict(operation='edit', operation_id='first', revision=revision,
                                request=a['view']['request']))
        body = dict(operation='undo', operation_id='recover', revision=revision + 1)
    else:
        begun = store.command(sid, dict(operation='begin', operation_id='first', revision=revision))
        body = dict(operation=operation, operation_id='recover', revision=revision, job_id=begun['job_id'])
    result = store.command(sid, body)
    assert store.command(sid, body) == result
    assert result['view']['calculation_state'] != 'calculating'
