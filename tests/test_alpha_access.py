"""Black-box Alpha ingress simulation; no actual TLS, proxy or remote DB."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from io import BytesIO
import json
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
from openpyxl import load_workbook

from services.review_ui.alpha_access import AlphaAccess
from services.review_ui.server import create_server
from services.review_ui.sources import inspect
from tests.test_investment_export import make_request
from services.management.test_store import registration

ORIGIN = 'https://peak.example.invalid'
TOKEN = 'synthetic-test-only-proxy-secret-00000001'
USERS = frozenset(('alice', 'bob', 'admin'))


@pytest.fixture
def server():
    alpha = AlphaAccess(ORIGIN, USERS, TOKEN, 'admin')
    with create_server('127.0.0.1', 0, origins=frozenset((ORIGIN,)),
                       alpha_access=alpha, management_memory=True) as service:
        thread = Thread(target=service.serve_forever, daemon=True)
        thread.start()
        try:
            yield service
        finally:
            service.shutdown()
            thread.join(5)


def request(server, path, *, user='alice', method='GET', body=None, origin=None, overrides=None):
    headers = {'Host': 'peak.example.invalid'}
    if user is not None:
        headers.update({'X-Peak-User': user, 'X-Peak-Proxy-Token': TOKEN})
    if method != 'GET' or origin is not None:
        headers['Origin'] = origin if origin is not None else ORIGIN
    if body is not None:
        headers['Content-Type'] = 'application/json'
        body = json.dumps(body).encode('utf-8')
    for name, value in (overrides or {}).items():
        if value is None:
            headers.pop(name, None)
        else:
            headers[name] = value
    connection = HTTPConnection('127.0.0.1', server.server_port, timeout=15)
    try:
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        payload = response.read()
        if response.getheader('Content-Type', '').startswith('application/json'):
            payload = json.loads(payload)
        return response.status, payload
    finally:
        connection.close()


def create(server, user):
    status, envelope = request(server, '/api/x1/sessions', method='POST', body={}, user=user)
    assert status == 201, envelope
    return envelope


def command(server, user, envelope, operation):
    status, result = request(server, '/api/x1/sessions/' + envelope['session_id'] + '/commands',
                             method='POST', user=user, body=dict(operation=operation,
                             operation_id=operation + str(envelope['event_version']),
                             revision=envelope['view']['revision']))
    assert status == 200, result
    return result


def test_config_fail_closed():
    with pytest.raises(ValueError):
        AlphaAccess.from_environment({}, frozenset((ORIGIN,)))
    with pytest.raises(ValueError):
        AlphaAccess.from_environment({'URF_ALPHA_USERS': 'alice'}, frozenset((ORIGIN,)))
    with pytest.raises(ValueError):
        AlphaAccess(ORIGIN, USERS, TOKEN, 'unknown')
    assert AlphaAccess.from_environment({}, frozenset(('http://127.0.0.1:8767',))) is None


def test_unauthorized_origin_host_proxy_and_management(server):
    endpoint = '/api/x1/sessions'
    assert request(server, endpoint, user=None, method='POST', body={})[0] == 401
    assert request(server, endpoint, user='unknown', method='POST', body={})[0] == 401
    assert request(server, endpoint, method='POST', body={}, origin='https://evil.invalid')[0] == 403
    assert request(server, endpoint, method='POST', body={}, origin='null')[0] == 403
    assert request(server, endpoint, method='POST', body={}, overrides={'Origin': ''})[0] == 403
    assert request(server, endpoint, method='POST', body={}, overrides={'Origin': None})[0] == 403
    assert request(server, endpoint, method='POST', body={}, overrides={'Host': 'other.invalid'})[0] == 403
    assert request(server, endpoint, method='POST', body={}, overrides={'X-Forwarded-For': '127.0.0.1'})[0] == 403
    assert request(server, endpoint, method='POST', body={}, overrides={'Forwarded': 'proto=https'})[0] == 403
    assert request(server, endpoint, method='POST', body={}, overrides={'X-Peak-Proxy-Token': 'wrong'})[0] == 401
    assert request(server, '/api/review/source', user=None)[0] == 401
    assert request(server, '/api/management/projects', user=None)[0] == 401
    assert request(server, '/api/management/projects', user='alice')[0] == 403
    assert request(server, '/api/management/projects', user='alice', method='POST', body={})[0] == 403
    assert request(server, '/api/management/projects', user='admin')[0] == 200
    for path in ('/health', '/ready', '/sp2.html', '/api/atlas/reference-wms', '/api/x1/schema'):
        assert request(server, path)[0] == 404
    assert request(server, '/health', user=None, overrides={'Host': f'127.0.0.1:{server.server_port}'})[0] == 200


def test_review_and_finance_export_are_owner_bound(server):
    source = inspect('recorded')['response']
    body = dict(source_case='recorded', source_snapshot=source['snapshot_id'],
                site_id=source['records'][0]['site_id'], use_fallback=False, confirm_assumptions=True)
    status, recorded = request(server, '/api/review/sessions', method='POST', body=body)
    assert status == 201, recorded
    path = '/api/x1/sessions/' + recorded['session_id']
    assert request(server, path)[0] == 200
    assert request(server, path, user='bob') == (404, {'error': 'session_not_found'})

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda user: command(server, user, create(server, user), 'calculate'), ('alice', 'bob')))
    assert a['view']['result']['economics']['project_profit'] == 562
    assert b['view']['result']['economics']['project_profit'] == 562
    assert a['session_id'] != b['session_id']
    path = '/api/x1/sessions/' + a['session_id']
    assert request(server, path, user='bob')[0] == 404
    assert request(server, path, user='bob', method='DELETE')[0] == 404
    assert request(server, path + '/commands', user='bob', method='POST', body=dict(
        operation='undo', operation_id='cross-user-undo', revision=a['view']['revision']))[0] == 404
    assert request(server, path + '/risk/baseline', user='bob')[0] == 404
    assert request(server, path + '/reverse/baseline', user='bob')[0] == 404
    status, baseline = request(server, path + '/risk/baseline')
    assert status == 200
    policy = dict(baseline=baseline, profile_id='a' * 32, version=1, conditions=[
        dict(id='cash', metric='closing_cash', scope='project', unit='KRW',
             required=True, lower=dict(value='192', inclusive=True))])
    assert request(server, path + '/policy/evaluate', user='bob', method='POST', body=policy)[0] == 404
    status, evaluated = request(server, path + '/policy/evaluate', method='POST', body=policy)
    assert status == 200 and evaluated['conditions'][0]['status'] == 'met'

    query = urlencode(dict(session_id=a['session_id'], scenario_id=a['view']['request']['scenario']['scenario_id'],
                           event_version=a['event_version'], scope='primary', months=12, property_type='apartment'))
    with patch('services.market_intelligence.http.get_sites', return_value=None) as provider:
        assert request(server, '/api/p32/market-evidence?' + query, user='bob')[0] == 404
        provider.assert_not_called()
        assert request(server, '/api/p32/market-evidence?' + query)[0] == 503
        provider.assert_called_once()
    compare = dict(baseline_session_id=a['session_id'], alternative_session_id=b['session_id'],
                   baseline_event_version=a['event_version'], alternative_event_version=b['event_version'])
    assert request(server, '/api/x1/compare', method='POST', body=compare)[0] == 404
    export_path = path + '/investment-export/'
    export = make_request(a)
    assert request(server, export_path + 'generate', user='bob', method='POST', body=export)[0] == 404
    status, manifest = request(server, export_path + 'generate', method='POST', body=export)
    assert status == 200, manifest
    ticket = {key: manifest[key] for key in ('operation_id', 'export_id')}
    assert request(server, export_path + 'download', user='bob', method='POST', body=ticket)[0] == 404
    assert request(server, export_path + 'cancel', user='bob', method='POST',
                   body={'operation_id': manifest['operation_id']})[0] == 404
    status, xlsx = request(server, export_path + 'download', method='POST', body=ticket)
    assert status == 200
    assert len(xlsx) == manifest['size']
    assert '심사 요약' in load_workbook(BytesIO(xlsx)).sheetnames
    assert request(server, path)[0] == 200



def test_existing_management_data_is_admin_only(server):
    endpoint = '/api/management/projects'
    status, project = request(server, endpoint, user='admin', method='POST', body=registration())
    assert status == 201, project
    path = endpoint + '/' + project['id']
    assert request(server, path, user='admin')[0] == 200
    for suffix in ('', '/history', '/baselines/1', '/registration-decision', '/financial-comparison'):
        assert request(server, path + suffix, user='alice')[0] == 403
    assert request(server, path + '/forecast', user='bob', method='POST', body={})[0] == 403
    assert request(server, path, user='bob', method='DELETE')[0] == 403
    assert request(server, path, user='admin')[1] == project


def test_authenticated_html_scopes_tab_restoration(server, tmp_path):
    (tmp_path / 'index.html').write_text('<html><head></head><body>Peak</body></html>', encoding='utf-8')
    with patch('services.review_ui.server.REACT_BUILD', tmp_path):
        assert request(server, '/', user=None)[0] == 401
        for user in ('alice', 'bob'):
            status, html = request(server, '/', user=user)
            assert status == 200
            scope = AlphaAccess.storage_scope(user)
            assert ('content="' + scope + '"').encode() in html
            assert TOKEN.encode() not in html
            assert AlphaAccess.storage_scope('bob' if user == 'alice' else 'alice').encode() not in html
