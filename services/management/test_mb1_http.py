"""Exercise real Review HTTP parsing and response schemas with injected storage."""
from copy import deepcopy
from http.client import HTTPConnection, HTTPResponse
from http.server import ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from services.review_ui.server import Handler

from .test_registration_decision import registration_flow  # noqa: F401
from .test_store import registration


BASE = '/api/management/projects'
DOC = json.loads(Path(__file__).with_name('openapi.json').read_text(encoding='utf-8'))


class BufferedConnection:
    """Run the same HTTP handler and parser without requiring a loopback socket."""

    def __init__(self, request):
        self.request = request
        self.response = bytearray()

    def makefile(self, mode, *args):
        return BytesIO(self.request if mode == 'rb' and not self.response else self.response)

    def sendall(self, data):
        self.response.extend(data)

    def settimeout(self, timeout):
        pass


@pytest.fixture(params=['buffered', 'loopback'])
def http(request, registration_flow):
    service, sessions, body = registration_flow
    if request.param == 'buffered':
        server = SimpleNamespace(management_service=service, sessions=sessions)

        def exchange(method, path, payload):
            data = json.dumps(payload).encode() if payload is not None else b''
            headers = (f'{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n'
                       f'Content-Type: application/json\r\nContent-Length: {len(data)}\r\n\r\n')
            connection = BufferedConnection(headers.encode() + data)
            Handler(connection, ('127.0.0.1', 0), server)
            response = HTTPResponse(connection)
            response.begin()
            return response.status, json.loads(response.read())

        yield exchange, service, body
        return

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.management_service, server.sessions = service, sessions
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def exchange(method, path, payload):
            connection = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            try:
                data = json.dumps(payload) if payload is not None else None
                connection.request(method, path, data, {'Content-Type': 'application/json'})
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()

        try:
            yield exchange, service, body
        finally:
            server.shutdown()
            thread.join()


def assert_contract(schema, instance):
    Draft202012Validator(
        {**schema, 'components': DOC['components']}, format_checker=FormatChecker(),
    ).validate(instance)


def verify(exchange, method, path, expected=200, body=None, *, valid_request=True):
    pieces = path.split('?', 1)[0].split('/')
    if len(pieces) > 4:
        pieces[4] = '{id}'
    if len(pieces) > 6:
        pieces[6] = {'risks': '{risk_id}', 'calculations': '{calculation_id}', 'baselines': '{version}'}[pieces[5]]
    operation = DOC['paths']['/'.join(pieces)][method.lower()]
    if body is not None and valid_request:
        assert_contract(operation['requestBody']['content']['application/json']['schema'], body)
    status, payload = exchange(method, path, body)
    assert (status, path) == (expected, path), payload
    assert_contract(operation['responses'][str(status)]['content']['application/json']['schema'], payload)
    return payload


def test_mb1_contract_and_atomicity(http, monkeypatch):
    exchange, service, body = http
    basis = dict(scope_id='project_receipts', unit='KRW', **body['source_snapshot'])
    body['baseline']['monthly_ledger'] = [dict(month='2026-11', account='receipts', value=120, comparison_basis=basis)]
    project = verify(exchange, 'POST', BASE, 201, body)
    path = f"{BASE}/{project['id']}"
    decision = verify(exchange, 'GET', path + '/registration-decision')
    assert decision['snapshot']['note'] == 'Review funding'
    calc_request = dict(baseline_version=1, forecast_version=1, model='dev1-monthly-1.0', input=body['baseline']['finance_input'])
    calculation = verify(exchange, 'POST', path + '/calculations', body=calc_request)
    calc_path = path + '/calculations/' + calculation['id']
    actual = dict(expected_version=1, month='2026-11', values={'receipts': {'status':'confirmed','value':0}},
                  reason='posting', comparison_basis={'receipts': basis})
    verify(exchange, 'POST', path + '/actuals', body=actual)
    comparison = verify(exchange, 'GET', path + '/financial-comparison')
    assert comparison['rows'][0]['delta']['actual_minus_baseline']['value'] == -120
    assert comparison['finance']['current']['status'] == 'stale'
    assert comparison['finance']['unsupported']['bridge_loan_balance']['value'] is None
    assert verify(exchange, 'GET', calc_path, 409)['error'] == 'stale_result'
    assert verify(exchange, 'GET', calc_path + '?historical=1') == calculation
    assert calculation['result']['status'] == 'calculated'
    assert verify(exchange, 'GET', path + '/baselines/1/calculations') == {
        'baseline': verify(exchange, 'GET', path + '/baselines/1'), 'calculations': [calculation]}

    schedule = path + '/pf-schedule'
    verify(exchange, 'GET', schedule)
    verify(exchange, 'POST', schedule, body=dict(expected_version=2, event='bridge_maturity',
                                                date='2026-11-30', reason='maturity'))
    delay = dict(expected_version=3, event='first_pf_expected_draw', date='2026-12-01', reason='delay')
    assert verify(exchange, 'POST', schedule, 409, {**delay, 'expected_version': 2})['error'] == 'version_conflict'
    assert verify(exchange, 'POST', schedule, 400, {**delay, 'date': '2026-02-30'},
                  valid_request=False)['error'] == 'invalid_date'
    before = verify(exchange, 'GET', schedule)
    history = verify(exchange, 'GET', path + '/history')
    save = service.record_risk

    def fail(*args):
        save(*args)
        raise RuntimeError('simulated transaction failure')

    with monkeypatch.context() as patch:
        patch.setattr(service, 'record_risk', fail)
        assert verify(exchange, 'POST', schedule, 503, delay)['error'] == 'management_operation_failed'
    assert verify(exchange, 'GET', schedule) == before
    assert verify(exchange, 'GET', path + '/history') == history
    assert verify(exchange, 'GET', path)['risks'] == {}
    linked = verify(exchange, 'POST', schedule, body=delay)
    assert linked['status'] == 'review_required' and linked['risk_id']
    risk = verify(exchange, 'GET', path + '/risks/' + linked['risk_id'])
    assert risk['change_id'] == linked['change_id']
    assert verify(exchange, 'GET', path + '/registration-decision') == decision

    other = verify(exchange, 'POST', BASE, 201, registration('other'))
    other_path = f"{BASE}/{other['id']}"
    assert verify(exchange, 'GET', other_path + '/registration-decision')['status'] == 'unsupported'
    assert verify(exchange, 'GET', other_path + '/risks/' + linked['risk_id'], 404)['error'] == 'not_found'
    assert verify(exchange, 'GET', other_path + '/calculations/' + calculation['id'], 404)['error'] == 'not_found'
    foreign_risk = {key: value for key, value in risk.items() if key not in ('id', 'created_at', 'updated_at')}
    foreign_risk.update(expected_version=1, reason='foreign change link')
    assert verify(exchange, 'POST', other_path + '/risks', 400, foreign_risk)['error'] == 'invalid_reference'
    assert verify(exchange, 'GET', other_path)['risks'] == {}
    cross = deepcopy(body)
    cross['proposal_id'] = 'cross'
    assert verify(exchange, 'POST', BASE, 409, cross)['error'] == 'decision_reference_conflict'

def test_mb1_workflow(http):
    exchange, _, body = http
    basis = dict(scope_id='project_receipts', unit='KRW', **body['source_snapshot'])
    row = dict(month='2026-11', account='receipts', value=120, comparison_basis=basis)
    request = body['baseline']['finance_input']
    body['baseline']['monthly_ledger'] = [row]
    project = verify(exchange, 'POST', BASE, 201, body)
    path = f"{BASE}/{project['id']}"
    original = verify(exchange, 'GET', path + '/registration-decision')
    assert original['status'] == 'captured'
    calc = dict(baseline_version=1, forecast_version=1, model='dev1-monthly-1.0', input=request)
    verify(exchange, 'POST', path + '/calculations', body=calc)
    verify(exchange, 'POST', path + '/actuals', body=dict(
        expected_version=1, month='2026-11', values={'receipts': dict(status='confirmed', value=0)},
        comparison_basis={'receipts': basis}, reason='post confirmed actual',
    ))
    summary = verify(exchange, 'GET', path + '/financial-comparison')
    assert [summary['rows'][0][key]['value'] for key in ('baseline', 'actual', 'forecast')] == [120, 0, 120]
    verify(exchange, 'POST', path + '/pf-schedule', body=dict(
        expected_version=2, event='bridge_maturity', date='2026-11-30', reason='bridge maturity',
    ))
    delay = verify(exchange, 'POST', path + '/pf-schedule', body=dict(
        expected_version=3, event='first_pf_expected_draw', date='2026-12-01', reason='PF delay',
    ))
    assert delay['status'] == 'review_required'
    risk_path = path + '/risks/' + delay['risk_id']
    risk = verify(exchange, 'GET', risk_path)
    action = {key: value for key, value in risk.items() if key not in ('id', 'created_at', 'updated_at')}
    action.update(expected_version=4, owner='Finance team', due_date='2026-11-29',
                  mitigation_action='Review bridge extension', action_status='in_progress', reason='assign')
    risk = verify(exchange, 'POST', risk_path, body=action)
    for key in ('owner', 'due_date', 'mitigation_action', 'action_status'):
        assert risk[key] == action[key]
    assert verify(exchange, 'GET', path + '/financial-comparison')['finance']['current']['status'] == 'stale'
    revised = deepcopy(request)
    revised['finance']['schedule'][0]['debt_draw']['value'] = 0
    revised['finance']['schedule'][1]['debt_draw']['value'] = 300
    verify(exchange, 'POST', path + '/forecast', body=dict(
        expected_version=5, reason='shift draw', snapshot=dict(finance_input=revised, monthly_ledger=[{**row, 'value': 135}]),
    ))
    latest = verify(exchange, 'POST', path + '/calculations', body={**calc, 'forecast_version': 6, 'input': revised})
    summary = verify(exchange, 'GET', path + '/financial-comparison')
    assert summary['rows'][0]['delta']['forecast_minus_baseline']['value'] == 15
    assert summary['finance']['current']['binding']['calculation_id'] == latest['id']
    assert summary['finance']['current']['first_shortfall_amount']['value'] == 273
    assert verify(exchange, 'GET', path + '/registration-decision') == original


def test_mb1_openapi_schemas_are_valid():
    for name in ('FinancialComparison', 'PFScheduleRequest', 'PFSchedule', 'RegistrationDecision'):
        Draft202012Validator.check_schema({
            '$ref': '#/components/schemas/' + name, 'components': DOC['components'],
        })
        Draft202012Validator.check_schema(DOC['components']['schemas'][name])
