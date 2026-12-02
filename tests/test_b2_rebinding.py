from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor

from tests.test_bf1_rebinding import server, call, selection, submit, session_path, command
from services.review_ui.selection import build_rebound
from services.review_ui.project_review import catalog_only_request
from services.review_ui.sources import inspect
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.sessions import SessionError
import pytest


def test_explicit_transfer_and_retries_keep_origin(server):
    origin = call(server, '/api/x1/sessions', {'case': 'illustrative'}, status=201)
    before = deepcopy(origin)
    body = {**selection(server), 'rebinding': {'origin_session_id': origin['session_id'],
        'origin_event_version': 0, 'operation_id': 'b2-test', 'fields': ['interest_rate']}}
    target = submit(server, body)
    request = target['view']['request']
    assert target['view']['result'] is None
    assert request['finance']['loan']['annual_rate_bps'] == origin['view']['request']['finance']['loan']['annual_rate_bps']
    assert request['scenario']['construction_rate_krw_m2'] is None
    assert request['scenario']['price_rows'] is None
    assert request['finance']['schedule'] == []
    assert submit(server, body)['session_id'] == target['session_id']
    assert call(server, session_path(origin)) == before
    altered = deepcopy(body); altered['rebinding']['fields'] = ['footprint']
    assert submit(server, altered, status=409) == 'operation_id_conflict'
    assert call(server, session_path(origin)) == before


def test_rejects_unconfirmed_or_unavailable_fields_without_creating_destination(server):
    origin = call(server, '/api/x1/sessions', {'case': 'manual'}, status=201)
    body = {**selection(server), 'rebinding': {'origin_session_id': origin['session_id'],
        'origin_event_version': 0, 'operation_id': 'b2-empty', 'fields': ['interest_rate']}}
    assert submit(server, body, status=422) == 'rebind_field_ineligible'
    assert call(server, session_path(origin)) == origin
    body['rebinding']['fields'] = []
    assert submit(server, body, status=400) == 'invalid_rebind_fields'
    assert call(server, session_path(origin)) == origin


def test_catalog_only_rebind_remains_incomplete(server, monkeypatch):
    from services.source_geo.redevelopment_seed import CATALOG_EDITION
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    catalog_id = CATALOG_EDITION + ':1161'
    source = call(server, '/api/review/project-source?catalog_id=' + catalog_id)['response']
    origin = call(server, '/api/x1/sessions', {'case': 'illustrative'}, status=201)
    body = dict(source_case='recorded', source_snapshot=source['snapshot_id'],
        site_id=source['records'][0]['site_id'], catalog_id=catalog_id, use_fallback=False,
        confirm_assumptions=True, rebinding=dict(origin_session_id=origin['session_id'],
        origin_event_version=0, operation_id='catalog-test', fields=['interest_rate']))
    target = submit(server, body)
    assert target['view']['source']['project_review']['status'] == 'catalog_only'
    assert target['view']['request']['finance']['loan']['annual_rate_bps']['value'] == 1200
    assert target['view']['request']['plan']['products'] is None
    assert target['view']['result'] is None
    assert call(server, session_path(origin)) == origin


def test_concurrent_retry_stale_origin_and_capacity(server, monkeypatch):
    origin = call(server, '/api/x1/sessions', {'case': 'illustrative'}, status=201)
    body = {**selection(server), 'rebinding': {'origin_session_id': origin['session_id'],
        'origin_event_version': 0, 'operation_id': 'b2-race', 'fields': ['interest_rate']}}
    monkeypatch.setattr(server.sessions, 'max_sessions', 1)
    assert submit(server, body, status=503) == 'session_capacity'
    assert call(server, session_path(origin)) == origin
    monkeypatch.setattr(server.sessions, 'max_sessions', 3)
    with ThreadPoolExecutor(max_workers=2) as pool:
        targets = list(pool.map(lambda _: submit(server, body), range(2)))
    assert targets[0] == targets[1]
    changed = command(server, origin, 'edit', request=origin['view']['request'])
    assert submit(server, body, status=409) == 'rebind_origin_changed'
    refreshed = call(server, session_path(origin))
    assert refreshed['view'] == changed['view'] and refreshed['event_version'] == changed['event_version']


def test_rebinding_does_not_create_session_for_changed_snapshot(server):
    origin = call(server, '/api/x1/sessions', {'case': 'illustrative'}, status=201)
    body = {**selection(server), 'rebinding': {'origin_session_id': origin['session_id'],
        'origin_event_version': 0, 'operation_id': 'b2-stale', 'fields': ['interest_rate']}}
    body['source_snapshot'] = 'obsolete'
    assert submit(server, body, status=409) == 'source_snapshot_changed'
    assert len(server.sessions._sessions) == 1
    assert call(server, session_path(origin)) == origin


def test_price_transfer_requires_matching_missing_row_and_preserves_observations():
    source = inspect('recorded')['response']; source['records'] = source['records'][:1]
    site_id = source['records'][0]['site_id']
    origin = build_pipeline('synthetic', calculate=False).request
    target = catalog_only_request(site_id, '2026-01-01', 'test-catalog')
    target['plan']['products'] = deepcopy(origin['plan']['products'])
    target['scenario']['price_rows'] = deepcopy(origin['scenario']['price_rows'])
    target['scenario']['price_rows'][0]['price_krw'] = None
    accepted = build_rebound(source, origin, ['sale_price'], target).request
    assert accepted['scenario']['price_rows'][0]['price_krw'] == origin['scenario']['price_rows'][0]['price_krw']
    assert accepted['budget']['base_evidence']['general_sale'] == origin['budget']['base_evidence']['general_sale']
    assert target['scenario']['price_rows'][0]['price_krw'] is None
    different = deepcopy(target); different['scenario']['price_rows'][0]['type_id'] = 'other'
    different['plan']['products'][0]['type_id'] = 'other'
    with pytest.raises(SessionError, match='rebind_field_ineligible'):
        build_rebound(source, origin, ['sale_price'], different)
    observed = deepcopy(target); observed['scenario']['price_rows'][0]['price_krw'] = 900
    observed['budget']['base_evidence']['general_sale']['status'] = 'observed'
    before = deepcopy(observed)
    with pytest.raises(SessionError, match='rebind_field_ineligible'):
        build_rebound(source, origin, ['sale_price'], observed)
    assert observed == before
