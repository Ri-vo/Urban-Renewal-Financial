from copy import deepcopy

import pytest

from services.review_ui.project_review import build_project, catalog_only_request
from services.review_ui.selection import build_rebound, build_selected, select_source
from services.review_ui.sources import inspect
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.sessions import SessionError, SessionStore


def calculate(pipeline):
    assert pipeline.accept(pipeline.execute(pipeline.begin(), pipeline.screening_service))
    return pipeline.view()['result']


def test_manual_is_incomplete_and_has_no_assumed_financial_inputs():
    p = build_pipeline('manual', calculate=False)
    request = p.view()['request']
    assert request['plan']['site_id'] == 'independent-manual'
    assert request['plan']['products'] is None
    assert request['scenario']['price_rows'] is None
    assert request['finance']['opening_cash']['value'] is None
    assert request['finance']['opening_balance_date'] is None
    assert request['finance']['loan']['interest_mode'] == 'explicit_schedule'
    assert request['finance']['loan']['annual_rate_bps']['value'] is None
    result = calculate(p)
    assert result['status'] == 'blocked_missing_inputs'
    assert 'finance.schedule' in result['missing_inputs']
    assert result['economics'] is None and result['periods'] is None


def test_selected_project_does_not_inherit_synthetic_values():
    response = inspect('recorded')['response']
    source, _ = select_source(dict(source_case='recorded', source_snapshot=response['snapshot_id'],
        site_id=response['records'][0]['site_id'], use_fallback=False, confirm_assumptions=True))
    p = build_selected(source)
    request = p.view()['request']
    assert p.view()['source']['records'] == source['records']
    assert request['plan']['products'] is None and request['scenario']['price_rows'] is None
    assert request['budget']['coverage'] == 'partial'
    assert calculate(p)['status'] == 'blocked_missing_inputs'
    with pytest.raises(SessionError, match='explicit_rebind_fields_required'):
        build_selected(source, origin={})


def test_rebind_transfers_only_explicit_assumptions_and_preserves_source():
    source = inspect('recorded')['response']
    source['records'] = source['records'][:1]
    origin = build_pipeline('illustrative', calculate=False).request
    before = deepcopy(origin)
    target = build_rebound(source, origin, ['construction_rate', 'interest_rate']).request
    assert origin == before
    assert target['scenario']['construction_rate_krw_m2'] == origin['scenario']['construction_rate_krw_m2']
    assert target['finance']['loan']['annual_rate_bps'] == origin['finance']['loan']['annual_rate_bps']
    assert target['plan']['areas']['building_footprint_m2'] is None
    assert target['scenario']['price_rows'] is None
    assert target['finance']['schedule'] == []
    with pytest.raises(SessionError):
        build_rebound(source, origin, ['not_confirmed'])
    destination = deepcopy(target)
    destination['plan']['areas']['building_footprint_m2'] = '1234'
    destination['plan']['evidence_status'] = 'observed'
    original_destination = deepcopy(destination)
    with pytest.raises(SessionError, match='rebind_field_ineligible'):
        build_rebound(source, origin, ['footprint'], destination)
    assert destination == original_destination


def test_catalog_only_and_explicit_illustrative_scenario():
    selected = inspect('recorded')['response']
    selected['records'] = selected['records'][:1]
    request = catalog_only_request(selected['records'][0]['site_id'], '2026-01-01', 'catalog-test')
    p = build_project(selected, request)
    assert calculate(p)['status'] == 'blocked_missing_inputs'
    p = build_pipeline('illustrative', calculate=False)
    assert p.view()['request']['plan']['source_version'] == 'illustrative-v1'
    assert p.view()['request']['scenario']['price_rows'][0]['price_krw'] == 1_000_000_000
    assert len(p.view()['request']['scenario']['periods']) == 36
    result = calculate(p)
    assert result['status'] == 'calculated'
    assert sum(row['interest_paid'] for row in result['periods']) == 8_700_000_000
    assert result['economics']['finance_cost'] == 9_000_000_000
    assert result['economics']['scoped_margin_after_finance'] == 33_000_000_000
    assert result['closing_cash'] == 34_000_000_000
    assert result['maximum_cash_deficit'] == 23_100_000_000
    before = deepcopy(p.view()['request'])
    edited = deepcopy(before)
    edited['scenario']['price_rows'][0]['price_krw'] += 1
    p.edit(p.revision, edited)
    assert p.view()['result'] is None
    p.undo(p.revision)
    assert p.view()['request']['scenario']['price_rows'] == before['scenario']['price_rows']
    assert p.view()['result'] is None


def test_historical_example_still_calculates_and_is_not_real():
    p = build_pipeline('synthetic', calculate=False)
    assert p.view()['mode'] == 'mock'
    assert p.view()['request']['plan']['source_version'] == 'synthetic-AB-v1'
    assert calculate(p)['status'] == 'calculated'


def test_illustrative_recreation_and_baseline_comparison():
    store = SessionStore(lambda case: build_pipeline(case, calculate=False))
    a, b = store.create('illustrative'), store.create('illustrative')
    for session in (a, b):
        sid = session['session_id']
        calculated = store.command(sid, dict(operation='calculate', operation_id='calculate',
                                             revision=session['view']['revision']))
        assert calculated['view']['result']['status'] == 'calculated'
    a, b = store.get(a['session_id']), store.get(b['session_id'])
    comparison = store.compare(a['session_id'], b['session_id'], a['event_version'], b['event_version'])
    assert comparison['comparison']['state'] == 'comparable'
