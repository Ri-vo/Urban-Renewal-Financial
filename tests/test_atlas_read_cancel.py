"""Read-only request cancellation: ownership, bounded wait and real PostgreSQL."""
import json
import os
import socket
from contextlib import contextmanager, nullcontext
from http.client import HTTPResponse
from threading import Event, Thread
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services.review_ui import server as api, source_geo_postgres as pg
from services.review_ui.read_request import read_request, ReadRequestCancelled
from tests.test_alpha_access import server, request, visit, PROXY


def test_cancel_finishes_before_connection_can_return_to_pool(monkeypatch):
    import psycopg
    local, remote = socket.socketpair()
    cancelling, allow_cancel, entered, leave = Event(), Event(), Event(), Event()
    db = Mock(closed=False, broken=False)
    def cancel(**kwargs):
        cancelling.set()
        assert allow_cancel.wait(2)
    db.cancel_safe.side_effect = cancel
    driver = SimpleNamespace(connect=Mock(return_value=db), OperationalError=psycopg.OperationalError)
    pool = pg.SourceGeoPool(size=1, wait=.02)
    failures = []
    def run():
        try:
            with read_request(local), pool.borrow(driver, 'fixture'):
                entered.set()
                assert leave.wait(2)
        except ReadRequestCancelled:
            failures.append('cancelled')
    thread = Thread(target=run)
    thread.start()
    try:
        assert entered.wait(2)
        remote.close()
        assert cancelling.wait(2)
        leave.set()
        sleep(.03)
        assert thread.is_alive(), 'must join cancellation before returning lease'
        with pytest.raises(pg.InventoryUnavailable):
            with pool.borrow(driver, 'fixture'):
                pytest.fail('connection returned while cancel is still running')
        allow_cancel.set()
        thread.join(2)
        assert not thread.is_alive() and failures == ['cancelled']
        assert pool.idle.empty()
        db.close.assert_called_once()
    finally:
        allow_cancel.set(); leave.set();thread.join(2);local.close();remote.close()


def test_cancelled_pool_wait_does_not_create_a_connection():
    import psycopg
    local, remote = socket.socketpair()
    pool = pg.SourceGeoPool(size=1, wait=1)
    assert pool.slots.acquire()
    driver = SimpleNamespace(connect=Mock(), OperationalError=psycopg.OperationalError)
    done = Event()
    def waiter():
        with pytest.raises(ReadRequestCancelled):
            with read_request(local), pool.borrow(driver, 'fixture'):
                pytest.fail('cancelled wait was admitted')
        done.set()
    thread = Thread(target=waiter);thread.start()
    remote.close()
    try:
        assert done.wait(.5)
        driver.connect.assert_not_called()
    finally:
        pool.slots.release();thread.join(2);local.close();remote.close()


def test_legacy_libpq_keeps_timeouts_without_blocking_cancel(monkeypatch):
    import psycopg
    monkeypatch.setattr(psycopg.capabilities, 'has_cancel_safe', lambda:False)
    local, remote=socket.socketpair();db=Mock()
    try:
        with read_request(local) as scope, scope.bind(db) as guarded:
            assert guarded is db
        db.cancel.assert_not_called();db.cancel_safe.assert_not_called()
    finally:local.close();remote.close()


def ingress(service, cookie, version='HTTP/1.0'):
    client=socket.create_connection(('127.0.0.1',service.server_port),timeout=4)
    client.sendall((f'GET /api/atlas/planning?bbox=126.85,37.5,126.851,37.501&view=map&zoom=17&layer=LT_C_UQ123 {version}\r\n'
        f'Host: peak.example.invalid\r\nX-Peak-Proxy-Token: {PROXY}\r\nCookie: {cookie}\r\nConnection: close\r\n\r\n').encode())
    return client


@pytest.mark.skipif(not os.environ.get('URF_292_TEST_DSN'),reason='requires disposable local PostgreSQL')
@pytest.mark.parametrize('mode',['disabled','trusted','untrusted_peer'])
def test_real_db_transport_abort_releases_owned_work_and_another_workspace(server,monkeypatch,mode,tmp_path):
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    dsn=os.environ['URF_292_TEST_DSN']
    assert conninfo_to_dict(dsn).get('host')=='127.0.0.1' and conninfo_to_dict(dsn).get('dbname')=='peak292'
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN',dsn)
    pool=pg.SourceGeoPool(size=1,wait=3)
    monkeypatch.setattr(pg,'_pool',pool)
    cancel_enabled = mode == 'trusted'
    if mode == 'disabled':monkeypatch.setattr(api,'read_request',lambda _:nullcontext())
    if mode == 'untrusted_peer':server.atlas_read_cancel_peers=frozenset(('192.168.1.254',))
    a,_=visit(server);b,_=visit(server)
    entered,finished=Event(),Event();calls=[];backend=[]
    def retrieve(layer,bounds,zoom=None,**kwargs):
        first=not calls;calls.append(1)
        try:
            with pg.connection() as db:
                backend.append(db.execute('SELECT pg_backend_pid()').fetchone()[0])
                if first:
                    entered.set();db.execute('SELECT pg_sleep(2)')
                else:assert db.execute('SELECT 1').fetchone()==(1,)
            return dict(type='FeatureCollection',features=[],state='no_result',coverage='full',layer=layer,extent=bounds,
                        source='synthetic',observed_at=None,reference_date=None,dataset_edition='synthetic')
        finally:
            if first:finished.set()
    monkeypatch.setattr(api,'response_for',retrieve)
    client=ingress(server,a)
    try:
        assert entered.wait(3)
        with psycopg.connect(dsn,autocommit=True) as observer:
            deadline=monotonic()+1
            while True:
                active=observer.execute("SELECT state='active' AND query LIKE '%%pg_sleep%%' FROM pg_stat_activity WHERE pid=%s",(backend[0],)).fetchone()
                if active and active[0]:break
                assert monotonic()<deadline, 'slow SQL must actually be running before abort'
                sleep(.005)
        start=monotonic();client.close()
        status,body=request(server,'/api/atlas/planning?bbox=126.85,37.5,126.851,37.501&view=map&zoom=17&layer=LT_C_UQ123',cookie=b)
        elapsed=monotonic()-start
        assert status==200 and body['state']=='no_result'
        assert finished.wait(3)
        if cancel_enabled:
            assert elapsed<1,elapsed
            assert backend[0]!=backend[1], 'cancelled physical DB must not be reused'
        else:assert elapsed>1.5,elapsed
        with psycopg.connect(dsn,autocommit=True) as observer:
            if cancel_enabled:assert observer.execute('SELECT count(*) FROM pg_stat_activity WHERE pid=%s',(backend[0],)).fetchone()[0]==0
        target=os.environ.get('URF_292_CANCEL_REPORT')
        if target:
            from pathlib import Path
            with Path(target).open('a',encoding='utf-8') as output:output.write(json.dumps({'mode':mode,'cancel_enabled':cancel_enabled,'other_workspace_ms':elapsed*1000,'physical_connection_reused':backend[0]==backend[1]})+'\n')
    finally:
        client.close();finished.wait(4);pool.close_idle()


@pytest.mark.skipif(not os.environ.get('URF_292_TEST_DSN'),reason='requires disposable local PostgreSQL')
@pytest.mark.parametrize('version',['HTTP/1.0','HTTP/1.1'])
def test_normal_proxy_and_direct_half_close_are_not_aborts(server,monkeypatch,version):
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN',os.environ['URF_292_TEST_DSN'])
    pool=pg.SourceGeoPool(size=1);monkeypatch.setattr(pg,'_pool',pool)
    cookie,_=visit(server)
    def retrieve(layer,bounds,zoom=None,**kwargs):
        with pg.connection() as db:assert db.execute('SELECT 1 FROM pg_sleep(.1)').fetchone()==(1,)
        return dict(type='FeatureCollection',features=[],state='no_result',coverage='full',layer=layer,extent=bounds,source='synthetic',observed_at=None,reference_date=None)
    monkeypatch.setattr(api,'response_for',retrieve)
    client=ingress(server,cookie,version)
    if version == 'HTTP/1.1':client.shutdown(socket.SHUT_WR)
    try:
        response=HTTPResponse(client);response.begin()
        assert response.status==200
        assert json.loads(response.read())['state']=='no_result'
    finally:client.close();pool.close_idle()


def test_proxy_peer_configuration_is_explicit_and_fail_closed():
    from services.review_ui.runtime import atlas_read_cancel_peers
    assert atlas_read_cancel_peers() == frozenset(('127.0.0.1','::1'))
    assert atlas_read_cancel_peers('172.19.0.1') == frozenset(('127.0.0.1','::1','172.19.0.1'))
    for invalid in ('','*','0.0.0.0/0','172.19.0.0/16','8.8.8.8','hostname'):
        with pytest.raises(ValueError):atlas_read_cancel_peers(invalid)
