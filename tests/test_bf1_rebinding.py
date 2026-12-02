"""Loopback BF1 contract tests using the shipped DEV1 and Recorded B1 fixtures."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.server import ThreadingHTTPServer
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from services.data_adapter.service import digest
from services.review_ui.server import Handler
from services.review_ui.sources import inspect
from services.x1_consumer.client import ViewConsumer
from services.x1_consumer.comparison import compare
from services.x1_consumer.pipeline import Pipeline


@pytest.fixture
def server():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield http
        finally:
            http.shutdown()
            thread.join()


def call(server, path, body=None, *, status=200, method=None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(f'http://127.0.0.1:{server.server_port}{path}', data,
                      {'Content-Type': 'application/json'}, method=method)
    if status >= 400:
        with pytest.raises(HTTPError) as failure:
            urlopen(request, timeout=5)
        assert failure.value.code == status
        with failure.value as response:
            return json.load(response)['error']
    with urlopen(request, timeout=5) as response:
        assert response.status == status
        return json.load(response)


def session_path(session):
    return '/api/x1/sessions/' + session['session_id']


def command(server, session, operation, *, status=200, **fields):
    return call(server, session_path(session) + '/commands', dict(
        operation=operation, operation_id=f"{operation}-{session['event_version']}",
        revision=session['view']['revision'], **fields), status=status)


def selection(server, case='recorded', *, fallback=False):
    response = call(server, '/api/review/source?case=' + case)['response']
    source = response['fallback'] if fallback else response
    return dict(source_case=case, source_snapshot=source['snapshot_id'],
                site_id=source['records'][0]['site_id'], use_fallback=fallback, confirm_assumptions=True)


def rebinding(server, origin, fields=('interest_rate',)):
    return dict(**selection(server), rebinding=dict(origin_session_id=origin['session_id'],
                origin_event_version=origin['event_version'], operation_id='confirm-1', fields=list(fields)))


def submit(server, body, status=201):
    return call(server, '/api/review/sessions', body, status=status)


def pair(server, a, b, status=200):
    return call(server, '/api/x1/compare', dict(
        baseline_session_id=a['session_id'], baseline_event_version=a['event_version'],
        alternative_session_id=b['session_id'], alternative_event_version=b['event_version']), status=status)


def edited_run(server, session, change):
    initial = session['view']
    request = deepcopy(initial['request'])
    change(request)
    edited = command(server, session, 'edit', request=request)
    assert edited['view']['result'] is None
    mapping = {**initial['screening_mapping'], 'plan_version': edited['view']['request']['plan']['version']}
    attached = command(server, edited, 'attach_screening', input=initial['screening_input'],
                       rule_id=initial['rule_id'], mapping=mapping)
    return command(server, attached, 'calculate')


def complete_target(server, session):
    """Explicit test-only completion; the production rebind remains incomplete."""
    from services.x1_consumer.factory import build_pipeline
    example = build_pipeline('synthetic', calculate=False).request
    def complete(request):
        transferred = deepcopy(request)
        plan, scenario = deepcopy(example['plan']), deepcopy(example['scenario'])
        for key in ('site_id', 'plan_id', 'version', 'source_version', 'reference_date'):
            plan[key] = request['plan'][key]
        for key in ('site_id', 'plan_id', 'scenario_id', 'plan_version', 'version'):
            scenario[key] = request['scenario'][key]
        request.update(plan=plan, scenario=scenario, budget=deepcopy(example['budget']),
                       finance=deepcopy(example['finance']), semantic_scope=deepcopy(example['semantic_scope']))
        interest = transferred['finance']['loan']['annual_rate_bps']
        if interest['value'] is not None:
            request['finance']['loan']['annual_rate_bps'] = interest
        cost = transferred['scenario']['construction_rate_krw_m2']
        if cost is not None:
            request['scenario']['construction_rate_krw_m2'] = cost
            request['budget']['base_evidence']['construction'] = transferred['budget']['base_evidence']['construction']
        footprint = transferred['plan']['areas']['building_footprint_m2']
        if footprint is not None:
            request['plan']['areas']['building_footprint_m2'] = footprint
    result = edited_run(server, session, complete)
    assert result['view']['result']['status'] == 'calculated'
    return result


def test_confirmed_fields_preserve_identity_provenance_and_unknowns(server):
    def change(request):
        request['scenario']['construction_rate_krw_m2'] = '0.025'
        request['plan']['areas']['building_footprint_m2'] = '3100.5'
        request['finance']['loan']['annual_rate_bps'].update(value=0, note='Origin interest note')
        request['scenario']['opening_cash_krw'] = 25
        request['finance']['opening_cash']['value'] = 25
    initial = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201)
    origin = edited_run(server, initial, change)
    body = rebinding(server, origin, ('interest_rate','construction_rate','footprint'))
    target = submit(server, body); a, b = origin['view'], target['view']; request = b['request']
    assert target['session_id'] != origin['session_id'] and target['event_version'] == 0
    assert target['rebinding'] == body['rebinding'] and target['source_selection']['mapping_verified'] is False
    assert b['snapshot_id'] == body['source_snapshot'] != a['snapshot_id']
    recorded = inspect('recorded')['response']
    assert b['source']['source_version'] == recorded['source_version']
    assert b['source']['records'] == [next(row for row in recorded['records'] if row['site_id'] == body['site_id'])]
    assert b['mapping']['site_id'] == request['plan']['site_id'] == request['scenario']['site_id'] == body['site_id']
    assert request['plan']['plan_id'] != a['request']['plan']['plan_id']
    assert request['scenario']['construction_rate_krw_m2'] == '0.025'
    assert request['budget']['base_evidence']['construction'] == a['request']['budget']['base_evidence']['construction']
    assert request['plan']['areas']['building_footprint_m2'] == '3100.5'
    assert 'confirmed-assumption:' + a['request']['plan']['source_version'] in request['plan']['evidence_ids']
    assert request['finance']['loan']['annual_rate_bps'] == a['request']['finance']['loan']['annual_rate_bps']
    assert request['scenario']['price_rows'] is None and request['scenario']['opening_cash_krw'] is None
    assert request['finance']['opening_cash']['value'] is None and request['finance']['schedule'] == []
    assert request['budget']['costs']['tax']['economic_total']['value'] is None
    assert b['result'] is None and b['calculation_state'] == 'stale'
    assert b['legal_status'] == 'needs_expert' and b['claim_boundary']['legal_threshold'] is None
    assert b['finance_is_legal_approval'] is b['actual_project_verified'] is False
    assert b['finance_safety']['actual_pf_eligibility'] == 'not_assessed'
    assert ViewConsumer(target['session_id']).accept(target)
    assert call(server, session_path(origin))['view'] == a


def test_selection_failures_and_ineligible_inputs_preserve_origin(server):
    origin = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201)
    body = rebinding(server, origin)
    for change, status, error in (
        (dict(confirm_assumptions=False), 400, 'explicit_assumed_mapping_required'),
        (dict(site_id='missing'), 409, 'selected_site_not_found'),
        (dict(source_snapshot='obsolete'), 409, 'source_snapshot_changed'),
        (dict(source_case='timeout'), 409, 'source_not_selectable'),
        (dict(source_case='source_failure'), 409, 'source_not_selectable'),
        (dict(source_case='stale'), 409, 'source_not_selectable'),
        (selection(server, 'mock'), 409, 'rebind_recorded_site_required'),
    ):
        assert submit(server, {**body, **change}, status) == error
    assert len(server.sessions._sessions) == 1 and call(server, session_path(origin)) == origin
    invalid = deepcopy(origin['view']['request']); invalid['finance']['loan']['annual_rate_bps']['status'] = 'observed'
    invalid['finance']['loan']['annual_rate_bps']['source_ref'] = 'test-observation'
    updated = command(server, origin, 'edit', request=invalid)
    assert submit(server, body, 409) == 'rebind_origin_changed'
    assert submit(server, rebinding(server, updated), 422) == 'rebind_field_ineligible'
    assert len(server.sessions._sessions) == 1
    assert call(server, session_path(origin))['view'] == updated['view']


def test_cross_site_comparison_and_in_place_rebinding_rejected(server):
    origin = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201)
    target = submit(server, rebinding(server, origin))
    recorded = complete_target(server, target)
    other = complete_target(server, submit(server, selection(server, 'mock')))
    response = pair(server, recorded, other)['comparison']
    assert (response['state'], response['reason']) == ('not_comparable', 'different_site')
    assert response['metrics'] is response['periods'] is None
    forged = deepcopy(other); forged['view']['result'] = recorded['view']['result']
    assert not ViewConsumer(other['session_id']).accept(forged)
    assert compare(recorded['view'], forged['view'])['reason'] == 'invalid_run_binding'
    assert command(server, origin, 'edit', request=recorded['view']['request'], status=422) == 'plan_identity_not_editable'
    assert submit(server, rebinding(server, recorded), 409) == 'rebind_origin_not_synthetic'


def test_stale_and_incompatible_comparison_conditions(server, monkeypatch):
    def shift_periods(request):
        periods = ['2026-12','2027-01','2027-02']
        request['scenario']['periods'] = periods
        request['finance']['opening_balance_date'] = periods[0] + '-01'
        request['finance']['loan'].update(available_from=periods[0], maturity=periods[-1])
        for period,row in zip(periods,request['finance']['schedule'],strict=True): row['month'] = period
        for item in request['semantic_scope']['cost_finance'].values(): item['periods'] = periods
    origin = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201)
    body = rebinding(server, origin); a = complete_target(server, submit(server, body))
    changes = (lambda r:r['budget'].update(coverage='partial'),
        lambda r:r['budget']['base_evidence']['general_sale'].update(vat_basis='excluded'),
        lambda r:r['budget'].update(scope_note='Different budget scope'),
        lambda r:r['scenario'].update(scenario_id='other-scenario'),
        lambda r:r['plan'].update(source_version='other-source'), shift_periods)
    for i, change in enumerate(changes):
        body['rebinding']['operation_id'] = f'alternative-{i}'
        b = complete_target(server, submit(server, body))
        assert pair(server, a, b)['comparison']['state'] == 'comparable'
        changed = edited_run(server, b, change)
        assert pair(server, a, b, 409) == 'comparison_snapshot_conflict'
        response = pair(server, a, changed)['comparison']
        assert response['reason'] == 'incompatible_definition_unit_or_horizon'
        assert response['metrics'] is response['periods'] is None
    replacement = inspect('recorded'); source = replacement['response']
    source['source_version'] += '-new'; source.pop('snapshot_id'); source['snapshot_id'] = digest(source)
    monkeypatch.setattr('services.review_ui.selection.inspect', lambda _: replacement)
    assert submit(server, body, 409) == 'source_snapshot_changed'
    latest = submit(server, {**body, 'source_snapshot':source['snapshot_id'],
        'rebinding':{**body['rebinding'], 'operation_id':'new-source'}})
    response = pair(server, a, complete_target(server, latest))['comparison']
    assert response['reason'] == 'different_source_snapshot' and response['metrics'] is response['periods'] is None
    for change in (lambda r:r.update(model_version='other-model'), lambda r:r['plan'].update(version=99)):
        forged = deepcopy(a); change(forged['view']['request'])
        blocked = compare(a['view'], forged['view']); assert blocked['metrics'] is blocked['periods'] is None


def test_concurrent_retry_late_response_and_restart(server):
    origin = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201); body = rebinding(server, origin)
    with ThreadPoolExecutor(max_workers=2) as pool: a,b = list(pool.map(lambda _:submit(server,body),range(2)))
    assert a == b and len(server.sessions._sessions) == 2
    conflict = deepcopy(body); conflict.update(selection(server, 'timeout', fallback=True))
    assert submit(server, conflict, 409) == 'operation_id_conflict'
    edited = command(server, a, 'edit', request=a['view']['request'])
    assert edited['view']['result'] is None
    consumer = ViewConsumer(a['session_id']); assert consumer.accept(edited) and not consumer.accept(a)
    assert submit(server, body, 409) == 'rebind_target_changed'
    with ThreadingHTTPServer(('127.0.0.1',0), Handler) as restarted:
        thread = Thread(target=restarted.serve_forever,daemon=True); thread.start()
        try:
            assert submit(restarted,body,404) == 'session_not_found'
            assert call(restarted,session_path(a),status=404) == 'session_not_found'
        finally:
            restarted.shutdown(); thread.join()


def test_capacity_and_creation_failure_keep_origin(server, monkeypatch):
    origin = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201); body = rebinding(server, origin)
    monkeypatch.setattr(server.sessions, 'max_sessions', 1)
    assert submit(server,body,503) == 'session_capacity'
    monkeypatch.setattr(server.sessions, 'max_sessions', 2)
    with monkeypatch.context() as failure:
        from services.x1_consumer.sessions import SessionError
        def reject(*args, **kwargs): raise SessionError('rebind_field_ineligible',422)
        failure.setattr('services.review_ui.selection.build_rebound',reject)
        assert submit(server,body,422) == 'rebind_field_ineligible'
    assert len(server.sessions._sessions) == 1 and call(server, session_path(origin)) == origin
    target = submit(server,body); assert target['view']['result'] is None
    assert call(server,session_path(target),method='DELETE') == {'deleted':True}
    assert submit(server,body,404) == 'session_not_found' and len(server.sessions._sessions) == 1
