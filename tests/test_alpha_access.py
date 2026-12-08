"""HTTP integration of anonymous workspaces, with simulated HTTPS ingress."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from io import BytesIO
from http.cookies import SimpleCookie
import json
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
from openpyxl import load_workbook

from services.review_ui.alpha_access import AlphaAccess
from services.review_ui.server import create_server
from services.review_ui.sources import inspect
from services.management.test_store import registration
from tests.test_investment_export import make_request

ORIGIN = 'https://peak.example.invalid'
PROXY = 'test-only-proxy-secret-0000000000000000000001'
SECRET = 'test-only-workspace-secret-000000000000000001'


@pytest.fixture
def server(tmp_path):
    (tmp_path / 'index.html').write_text('<html><head></head><body>Peak</body></html>', encoding='utf-8')
    alpha = AlphaAccess(ORIGIN, PROXY, SECRET)
    with patch('services.review_ui.server.REACT_BUILD', tmp_path), create_server(
            '127.0.0.1', 0, origins=frozenset((ORIGIN,)), alpha_access=alpha,
            management_memory=True) as service:
        thread = Thread(target=service.serve_forever, daemon=True)
        thread.start()
        try:
            yield service
        finally:
            service.shutdown()
            thread.join(5)


def request(server, path, *, cookie=None, method='GET', body=None, overrides=None, with_headers=False):
    headers = {'Host': 'peak.example.invalid', 'X-Peak-Proxy-Token': PROXY}
    if cookie is not None:
        headers['Cookie'] = cookie
        workspace = cookie.split('=', 1)[1].split('.', 1)[0]
        headers['X-Peak-Workspace-Scope'] = AlphaAccess.storage_scope(workspace)
    if method not in ('GET', 'HEAD'):
        headers['Origin'] = ORIGIN
    if body is not None:
        headers['Content-Type'] = 'application/json'
        body = json.dumps(body).encode('utf-8')
    for name, value in (overrides or {}).items():
        if value is None:
            headers.pop(name, None)
        else:
            headers[name] = value
    conn = HTTPConnection('127.0.0.1', server.server_port, timeout=15)
    try:
        # Send these small fixture headers/body together. Header-only ingress
        # rejection can otherwise close before http.client's separate body send
        # and produce a Windows TCP reset instead of the asserted HTTP reply.
        chunks, send = [], conn.send
        conn.send = chunks.append
        conn.request(method, path, body, headers)
        conn.send = send
        conn.send(b''.join(chunks))
        response = conn.getresponse()
        payload = response.read()
        if response.getheader('Content-Type', '').startswith('application/json'):
            payload = json.loads(payload)
        result = (response.status, payload)
        return result + (dict(response.getheaders()),) if with_headers else result
    finally:
        conn.close()


def visit(server, cookie=None):
    status, html, headers = request(server, '/', cookie=cookie, with_headers=True)
    assert status == 200
    if cookie is None:
        parsed = SimpleCookie()
        parsed.load(headers['Set-Cookie'])
        morsel = parsed['__Host-peak_workspace']
        assert morsel['secure'] and morsel['httponly']
        assert morsel['samesite'] == 'Lax' and morsel['path'] == '/'
        assert not morsel['domain'] and int(morsel['max-age']) > 0
        cookie = morsel.key + '=' + morsel.value
    else:
        assert 'Set-Cookie' not in headers
    assert cookie.split('=', 1)[1].encode() not in html
    return cookie, html


def create(server, cookie):
    status, result = request(server, '/api/x1/sessions', cookie=cookie, method='POST', body={'case': 'synthetic'})
    assert status == 201, result
    return result


def calculate(server, cookie):
    envelope = create(server, cookie)
    path = '/api/x1/sessions/' + envelope['session_id'] + '/commands'
    status, result = request(server, path, cookie=cookie, method='POST', body=dict(
        operation='calculate', operation_id='calculate', revision=envelope['view']['revision']))
    assert status == 200, result
    assert result['view']['result']['economics']['scoped_margin_after_finance'] == 412
    return result


def test_visitor_cookie_and_ingress(server):
    a, html = visit(server)
    assert visit(server, a) == (a, html)
    b, other = visit(server)
    assert a != b and html != other
    endpoint = '/api/x1/sessions'
    forged = a[:-1] + ('0' if a[-1] != '0' else '1')
    assert request(server, endpoint, method='POST', body={}, cookie=forged)[0] == 401
    assert request(server, endpoint, method='POST', body={}, cookie=a,
                   overrides={'X-Peak-Workspace-Scope': None})[0] == 409
    assert request(server, endpoint, method='POST', body={}, cookie=a,
                   overrides={'X-Peak-Workspace-Scope': AlphaAccess.storage_scope(b.split('=', 1)[1].split('.', 1)[0])})[0] == 409
    assert request(server, endpoint, method='POST', body={})[0] == 401
    assert request(server, '/', cookie=forged, with_headers=True)[2]['Set-Cookie'].split(';')[0] != a
    for overrides in ({'Host': 'evil.invalid'}, {'Origin': 'https://evil.invalid'},
                      {'Origin': 'null'}, {'Origin': None}, {'X-Peak-User': 'alice'},
                      {'X-Forwarded-For': '127.0.0.1'}, {'Forwarded': 'proto=https'},
                      {'X-Peak-Proxy-Token': None}, {'X-Peak-Proxy-Token': SECRET}):
        assert request(server, endpoint, method='POST', body={}, cookie=a, overrides=overrides)[0] == 403
    for path in ('/ready', '/health', '/sp2.html', '/api/atlas/reference-wfs',
                 '/api/atlas/reference-wms', '/api/x1/schema'):
        assert request(server, path, cookie=a)[0] == 404
    assert request(server, '/health', overrides={'Host': f'127.0.0.1:{server.server_port}',
                                               'X-Peak-Proxy-Token': None})[0] == 200
    restarted = AlphaAccess(ORIGIN, PROXY, SECRET)
    from email.message import Message
    headers = Message()
    headers['Cookie'] = a
    assert restarted._credential(headers) == server.alpha_access._credential(headers)
    assert restarted._credential(headers) is not None
    headers['Cookie'] = a
    assert restarted._credential(headers) is None


def test_cross_workspace_review_finance_export(server):
    a, _ = visit(server)
    b, _ = visit(server)
    source = inspect('recorded')['response']
    body = dict(source_case='recorded', source_snapshot=source['snapshot_id'],
                site_id=source['records'][0]['site_id'], use_fallback=False, confirm_assumptions=True)
    status, recorded = request(server, '/api/review/sessions', cookie=a, method='POST', body=body)
    assert status == 201, recorded
    path = '/api/x1/sessions/' + recorded['session_id']
    assert request(server, path, cookie=a)[0] == 200
    assert request(server, path, cookie=b)[0] == 404
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda cookie: calculate(server, cookie), (a, b)))
    path = '/api/x1/sessions/' + first['session_id']
    assert request(server, path, cookie=b)[0] == 404
    assert request(server, path, cookie=b, method='DELETE')[0] == 404
    assert request(server, path + '/commands', cookie=b, method='POST', body=dict(
        operation='undo', operation_id='other', revision=first['view']['revision']))[0] == 404
    for suffix in ('/risk/baseline', '/reverse/baseline'):
        assert request(server, path + suffix, cookie=b)[0] == 404
    status, baseline = request(server, path + '/risk/baseline', cookie=a)
    assert status == 200
    policy = dict(baseline=baseline, profile_id='a' * 32, version=1, conditions=[
        dict(id='cash', metric='closing_cash', scope='project', unit='KRW',
             required=True, lower=dict(value='192', inclusive=True))])
    assert request(server, path + '/policy/evaluate', cookie=b, method='POST', body=policy)[0] == 404
    assert request(server, path + '/policy/evaluate', cookie=a, method='POST', body=policy)[0] == 200
    query = urlencode(dict(session_id=first['session_id'], scenario_id=first['view']['request']['scenario']['scenario_id'],
                           event_version=first['event_version'], scope='primary', months=12, property_type='apartment'))
    with patch('services.market_intelligence.http.get_sites', return_value=None) as provider:
        assert request(server, '/api/p32/market-evidence?' + query, cookie=b)[0] == 404
        provider.assert_not_called()
    compare = dict(baseline_session_id=first['session_id'], alternative_session_id=second['session_id'],
                   baseline_event_version=first['event_version'], alternative_event_version=second['event_version'])
    assert request(server, '/api/x1/compare', cookie=a, method='POST', body=compare)[0] == 404
    export_path = path + '/investment-export/'
    export = make_request(first)
    assert request(server, export_path + 'generate', cookie=b, method='POST', body=export)[0] == 404
    status, manifest = request(server, export_path + 'generate', cookie=a, method='POST', body=export)
    assert status == 200, manifest
    ticket = {key: manifest[key] for key in ('operation_id', 'export_id')}
    assert request(server, export_path + 'download', cookie=b, method='POST', body=ticket)[0] == 404
    assert request(server, export_path + 'cancel', cookie=b, method='POST',
                   body={'operation_id': manifest['operation_id']})[0] == 404
    status, data = request(server, export_path + 'download', cookie=a, method='POST', body=ticket)
    assert status == 200 and len(data) == manifest['size']
    assert '심사 요약' in load_workbook(BytesIO(data)).sheetnames


def test_workspace_management(server):
    a, _ = visit(server)
    b, _ = visit(server)
    base = '/api/management/projects'
    assert request(server, base, cookie=a) == (200, [])
    assert request(server, base, cookie=b) == (200, [])
    body = registration()
    status, first = request(server, base, cookie=a, method='POST', body=body)
    assert status == 201, first
    status, second = request(server, base, cookie=b, method='POST', body=body)
    assert status == 201, second
    assert first['id'] != second['id']
    assert request(server, base, cookie=a) == (200, [first])
    assert request(server, base, cookie=b) == (200, [second])
    path = base + '/' + first['id']
    for suffix in ('', '/history', '/baselines/1', '/registration-decision', '/financial-comparison'):
        assert request(server, path + suffix, cookie=b)[0] == 404
    assert request(server, path + '/forecast', cookie=b, method='POST', body=dict(
        expected_version=1, snapshot={}, reason='foreign'))[0] == 404
    assert request(server, path + '/forecast', cookie=a, method='POST', body=dict(
        expected_version=1, snapshot={}, reason='own'))[0] == 200
    assert request(server, base + '?proposal_id=' + body['proposal_id'], cookie=b) == (200, [second])
    assert request(server, base, cookie=b, method='POST', body=dict(body, workspace_id='a' * 64))[0] == 400


def test_homepage_cookie_renewal_preserves_management_scope(server):
    from services.review_ui import alpha_access as policy
    now = 1800000000
    with patch.object(policy, 'time', return_value=now):
        cookie, html = visit(server)
        status, first = request(server, '/api/management/projects', cookie=cookie,
                                method='POST', body=registration())
        assert status == 201
    with patch.object(policy, 'time', return_value=now + policy.WORKSPACE_TTL - policy.WORKSPACE_RENEW_WINDOW):
        status, projects, api_headers = request(server, '/api/management/projects', cookie=cookie, with_headers=True)
        assert status == 200 and projects == [first] and 'Set-Cookie' not in api_headers
        status, refreshed_html, home_headers = request(server, '/', cookie=cookie, with_headers=True)
        assert status == 200 and refreshed_html == html
        renewed = home_headers['Set-Cookie'].split(';')[0]
        assert renewed != cookie
    with patch.object(policy, 'time', return_value=now + policy.WORKSPACE_TTL):
        assert request(server, '/api/management/projects', cookie=cookie)[0] == 401
        assert request(server, '/api/management/projects', cookie=renewed) == (200, [first])
        status, _, new_headers = request(server, '/', cookie=cookie, with_headers=True)
        assert status == 200
        replacement = new_headers['Set-Cookie'].split(';')[0]
        assert request(server, '/api/management/projects', cookie=replacement) == (200, [])
