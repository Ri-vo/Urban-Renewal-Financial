from concurrent.futures import ThreadPoolExecutor
from threading import Event

from services.review_ui.request_capacity import RequestCapacity
from services.x1_consumer.pipeline import Pipeline
from tests.test_alpha_access import server, request, visit, create


def test_duplicate_waiters_are_bounded_and_do_not_leak_execution_capacity():
    gate = RequestCapacity(2, queued=1, per_workspace_queued=1)
    assert gate.acquire('a') and gate.acquire('a')
    assert gate.park('a')
    assert not gate.park('a')
    assert gate._active == {'a': 1}
    assert gate.acquire('b')
    gate.release('b')
    gate.unpark('a')
    assert gate.acquire('a')
    gate.release('a')
    gate.release('a')
    assert gate._active == {} and gate._parked == {}


def test_seven_duplicate_http_waiters_do_not_block_another_workspace(server, monkeypatch):
    a, _ = visit(server)
    b, _ = visit(server)
    initial = create(server, a)
    path = '/api/x1/sessions/' + initial['session_id'] + '/commands'
    body = dict(operation='calculate', operation_id='shared', revision=initial['view']['revision'])
    entered, release = Event(), Event()
    execute, calls = Pipeline.execute, []

    def paused(*args):
        calls.append(1)
        entered.set()
        assert release.wait(8)
        return execute(*args)

    monkeypatch.setattr(Pipeline, 'execute', paused)
    gate = server.alpha_request_slots
    with ThreadPoolExecutor(8) as pool:
        first = pool.submit(request, server, path, cookie=a, method='POST', body=body)
        try:
            assert entered.wait(4)
            others = [pool.submit(request, server, path, cookie=a, method='POST', body=body) for _ in range(7)]
            with gate._condition:
                assert gate._condition.wait_for(lambda: sum(gate._parked.values()) == 7, timeout=4)
                assert sum(gate._active.values()) == 1
            assert request(server, '/', cookie=b)[0] == 200
        finally:
            release.set()
        responses = [job.result(5) for job in [first, *others]]
    assert all(reply == responses[0] for reply in responses)
    assert responses[0][0] == 200 and len(calls) == 1
    assert gate._parked == {} and gate._active == {} and server.alpha_active == {}
