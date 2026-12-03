from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Event, Lock
from urllib.parse import urlsplit

import pytest

from services.review_ui.request_capacity import RequestCapacity
from services.review_ui.server import Handler
from tests.test_alpha_access import server, request, visit


def waiters(gate, count):
    with gate._condition:
        assert gate._condition.wait_for(lambda: len(gate._waiting) == count, timeout=2)


def test_waiting_workspace_can_pass_a_busy_workspace_without_exceeding_capacity():
    gate = RequestCapacity(wait=2)
    for _ in range(8):
        assert gate.acquire('a')
    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(gate.acquire, 'a')
        waiters(gate, 1)
        b = pool.submit(gate.acquire, 'b')
        waiters(gate, 2)
        gate.release('a')
        assert b.result(1)
        assert not a.done()
        assert sum(gate._active.values()) == 8
        gate.release('b')
        assert a.result(1)
    for _ in range(8):
        gate.release('a')
    assert gate._active == {} and gate._waiting == []


def test_queue_and_per_workspace_limits_and_expiration_release_waiters():
    gate = RequestCapacity(2, wait=2, queued=2, per_workspace_queued=1)
    assert gate.acquire('a')
    assert gate.acquire('a')
    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(gate.acquire, 'a')
        waiters(gate, 1)
        assert not gate.acquire('a')
        b = pool.submit(gate.acquire, 'b')
        waiters(gate, 2)
        assert not gate.acquire('c')
        gate.release('a')
        assert b.result(1)
        gate.release('b')
        assert a.result(1)
    gate.release('a')
    gate.release('a')
    gate = RequestCapacity(1, wait=0.02)
    assert gate.acquire('a')
    assert not gate.acquire('b')
    assert gate._waiting == []
    gate.release('a')
    assert gate.acquire('b')
    gate.release('b')
    with pytest.raises(ValueError):
        gate.release('b')


@pytest.mark.parametrize('queued', [False, True])
def test_twelve_http_requests_preserve_payload_and_recover_from_eight_active(server, monkeypatch, queued):
    cookie, _ = visit(server)
    if not queued:
        class Immediate:
            def __init__(self):
                self.slots = BoundedSemaphore(8)
            def acquire(self, owner):
                return self.slots.acquire(blocking=False)
            def release(self, owner):
                self.slots.release()
        server.alpha_request_slots = Immediate()
    entered, release, lock = Event(), Event(), Lock()
    count = 0
    original = Handler.do_GET
    payload = dict(state='no_result', coverage='full', edition='synthetic-only', features=[])

    def synthetic(self):
        nonlocal count
        if urlsplit(self.path).path != '/api/atlas/catalog':
            return original(self)
        with lock:
            count += 1
            if count == 8:
                entered.set()
        assert release.wait(4)
        return self.respond(200, payload)

    monkeypatch.setattr(Handler, 'do_GET', synthetic)
    with ThreadPoolExecutor(12) as pool:
        first = [pool.submit(request, server, '/api/atlas/catalog', cookie=cookie) for _ in range(8)]
        try:
            assert entered.wait(3)
            extra = [pool.submit(request, server, '/api/atlas/catalog', cookie=cookie) for _ in range(4)]
            if queued:
                waiters(server.alpha_request_slots, 4)
            else:
                assert [job.result(2)[0] for job in extra] == [503] * 4
        finally:
            release.set()
        replies = [job.result(5) for job in first + extra]
    assert sum(status == 200 for status, _ in replies) == (12 if queued else 8)
    assert all(body == payload for status, body in replies if status == 200)
    assert server.alpha_active == {}
    if queued:
        assert server.alpha_request_slots._active == {}
        assert server.alpha_request_slots._waiting == []
