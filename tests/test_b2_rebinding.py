from copy import deepcopy

from tests.test_bf1_rebinding import server, call, selection, submit, session_path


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
