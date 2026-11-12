"""Regression for the explicit R5->X1 semantic adapter (not Recorded UI import)."""
from copy import deepcopy
import json

import pytest

from services.x1_consumer.api import build_pipeline
from services.x1_consumer.r5_hybrid import R5_INPUT, classified_r5_request
from services.x1_consumer.sessions import SessionStore


def test_fixed_r5_request_has_only_explicit_semantic_classification():
    raw = json.loads(R5_INPUT.read_text(encoding='utf-8'))
    request = classified_r5_request()
    assert 'semantic_scope' not in raw
    assert {key: value for key, value in request.items() if key != 'semantic_scope'} == raw
    assert request['semantic_scope']['revenue_kinds'] == {
        key: 'unknown' for key in raw['budget']['revenues']
    }
    assert all(value['includes_finance'] is False
               for value in request['semantic_scope']['cost_finance'].values())
    assert request['budget']['coverage'] == 'partial'


def test_r5_explicit_offline_entry_runs_without_promoting_site_or_finance():
    instance = build_pipeline('r5_gocheok_hybrid')
    view = instance.view()
    assert view['mode'] == 'recorded'
    assert view['mapping_verified'] is False
    assert view['legal_status'] == 'needs_expert'
    assert view['claim_boundary']['legal_rule_active'] is False
    assert view['actual_project_verified'] is False
    assert view['mapping']['plan_site_id'] == 'gocheok4'
    assert view['mapping']['site_id'] != 'gocheok4'
    assert view['result']['status'] == 'calculated'
    assert view['result']['closing_cash'] == 280_118_500_000
    assert view['result']['economics']['scope'] == 'partial'
    assert view['result']['economics']['project_profit'] is None

    store = SessionStore(lambda case: build_pipeline(case, calculate=False))
    created = store.create('r5_gocheok_hybrid')
    sid = created['session_id']
    assert created['view']['calculation_state'] == 'stale'
    # The API uses calculate=False for new sessions; establish the baseline
    # through the store's normal existing calculation command.
    result = store.command(sid, dict(operation='calculate', operation_id='r5-calc', revision=created['view']['revision']))
    assert result['view']['result']['status'] == 'calculated'
    baseline = store.risk_baseline(sid)
    group = store.run_risk(baseline, 'r5-rate', 'interest_rate', [500, 700])
    assert [point['state'] for point in group['points']] == ['calculated', 'calculated']
    delta = group['points'][1]['metrics']['maximum_cash_deficit']
    assert delta['alternative'] == 0
    assert group['points'][1]['metrics']['project_profit']['reason'] == 'partial_coverage'


def test_r5_classification_rejects_a_modified_fixed_fixture(monkeypatch, tmp_path):
    from services.x1_consumer import r5_hybrid

    raw = json.loads(R5_INPUT.read_text(encoding='utf-8'))
    altered = deepcopy(raw)
    altered['scenario']['price_rows'][0]['price_krw'] += 1
    path = tmp_path / 'changed-r5.json'
    path.write_text(json.dumps(altered), encoding='utf-8')
    monkeypatch.setattr(r5_hybrid, 'R5_INPUT', path)
    with pytest.raises(ValueError, match='r5_fixed_source_or_scope_changed'):
        classified_r5_request()
