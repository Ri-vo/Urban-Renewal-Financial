"""Exercise Review HTTP dispatch without opening a network connection."""
from email.message import Message
from http.client import HTTPResponse
from io import BytesIO
import json
from types import SimpleNamespace

import pytest

from services.review_ui.alpha_access import AlphaAccess, MAX_ACTIVE_REQUESTS
from services.review_ui.server import RequestCapacity
from tests.atlas_parcel_fixture import InProcessHandler, ResponseSocket


ORIGIN = 'https://peak.example'
PROXY_TOKEN = 'a' * 64
EXAMPLE = '/api/x1/examples'
SP2_DATA = '/api/atlas/sp2-synthetic-reference?scenario=valid'
SCHEMAS = ('/api/x1/schema', '/api/x1/comparison-schema', '/api/x1/source-schema', '/api/b2/schema')


class MemoryHandler(InProcessHandler):
    def setup(self):
        super().setup()
        self.connection = SimpleNamespace(settimeout=lambda _: None)


def request(server, path, headers=None, *, method='GET', payload=None):
    body = b'' if payload is None else json.dumps(payload).encode()
    fields = dict(headers or {})
    if payload is not None:
        fields.update({'Content-Type': 'application/json', 'Content-Length': str(len(body))})
    head = '\r\n'.join([f'{method} {path} HTTP/1.0', *(
        f'{key}: {value}' for key, value in fields.items()
    ), '', '']).encode()
    output = BytesIO()
    MemoryHandler((BytesIO(head + body), output), ('127.0.0.1', 0), server)
    output.seek(0)
    response = HTTPResponse(ResponseSocket(output))
    response.begin()
    return response.status, json.load(response)


@pytest.fixture
def visitor():
    access = AlphaAccess(ORIGIN, PROXY_TOKEN, 'b' * 64)
    headers = {'Host': 'peak.example', 'Origin': ORIGIN, 'X-Peak-Proxy-Token': PROXY_TOKEN}
    auth_headers = Message()
    for name, value in headers.items():
        auth_headers[name] = value
    workspace, cookie = access.authorize(auth_headers, 'GET', '/', '127.0.0.1', 18767)
    headers['Cookie'] = cookie.split(';', 1)[0]
    headers['X-Peak-Workspace-Scope'] = access.storage_scope(workspace)
    server = SimpleNamespace(server_port=18767, alpha_access=access, alpha_stores={},
                             alpha_active={}, alpha_request_slots=RequestCapacity(MAX_ACTIVE_REQUESTS),
                             allowed_origins=frozenset((ORIGIN,)))
    return server, headers


@pytest.mark.parametrize('path', [EXAMPLE, EXAMPLE + '?case=synthetic', *SCHEMAS, '/sp2.html', SP2_DATA])
def test_alpha_hides_research_routes_even_for_a_valid_workspace(path, visitor, monkeypatch):
    monkeypatch.setenv('SP2_ENABLE_SYNTHETIC_REFERENCE', '1')
    server, headers = visitor
    assert request(server, path, headers) == (404, {'error': 'not_found'})


def test_alpha_keeps_session_create_and_read(visitor):
    server, headers = visitor
    status, session = request(server, '/api/x1/sessions', headers, method='POST', payload={'case': 'synthetic'})
    assert status == 201, session
    status, saved = request(server, '/api/x1/sessions/' + session['session_id'], headers)
    assert status == 200
    assert saved['session_id'] == session['session_id']
    assert saved['view'] == session['view']


def test_local_examples_keep_smoke_contract():
    server = SimpleNamespace(server_port=18767)
    status, example = request(server, EXAMPLE + '?case=synthetic')
    assert status == 200
    finance = example['result']['economics']
    assert finance['scope'] == 'partial' and finance['scoped_margin_after_finance'] == 412
    assert request(server, EXAMPLE + '?case=invalid')[0] == 400


def test_local_sp2_and_schema_reproduction(monkeypatch):
    server = SimpleNamespace(server_port=18767)
    monkeypatch.delenv('SP2_ENABLE_SYNTHETIC_REFERENCE', raising=False)
    assert request(server, SP2_DATA) == (404, {'error': 'not_found'})
    monkeypatch.setenv('SP2_ENABLE_SYNTHETIC_REFERENCE', '1')
    status, data = request(server, SP2_DATA)
    assert status == 200 and data['source']['source_namespace'] == 'sp2_synthetic_fixture'
    assert data['source']['legal_claim_eligible'] is False
    for path in SCHEMAS:
        status, schema = request(server, path)
        assert status == 200 and schema['$id'].startswith('urn:urban-renewal:')
