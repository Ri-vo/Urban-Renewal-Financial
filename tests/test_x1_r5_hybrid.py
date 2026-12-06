"""Regression for the explicit R5->X1 semantic adapter (not Recorded UI import)."""
from copy import deepcopy
import json
from unittest.mock import patch

import pytest

from domain.finance.dev1_model import binding
from services.x1_consumer.api import build_pipeline
from services.x1_consumer.r5_hybrid import R5_INPUT, classified_r5_request
from services.x1_consumer.sessions import SessionError, SessionStore
from services.x1_consumer.pipeline import Pipeline


def test_fixed_r5_request_has_only_explicit_semantic_classification():
    raw = json.loads(R5_INPUT.read_text(encoding='utf-8'))
    request = classified_r5_request()
    assert 'semantic_scope' not in raw
    assert set(request['budget']['base_evidence']) == {'general_sale', 'construction'}
    assert request['budget']['revenues'] == {}
    assert request['budget']['costs'] == {}
    assert request['semantic_scope']['revenue_kinds'] == {}
    assert list(request['semantic_scope']['cost_finance']) == ['construction']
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
    assert view['result']['status'] == 'blocked_missing_inputs'
    assert view['result']['reason'] == 'financing_cost_requires_debt_schedule'
    assert view['result']['financing_cost_dependency'] == 'opening_balance_rate_requires_removed_debt_schedule'
    assert view['result']['economics'] is None
    assert view['result']['scoped_metrics']['revenue'] == 584_993_500_000
    assert view['result']['pre_financing_summary']['maximum_cash_shortfall'] == 7_500_000_000

    store = SessionStore(lambda case: build_pipeline(case, calculate=False))
    created = store.create('r5_gocheok_hybrid')
    sid = created['session_id']
    assert created['view']['calculation_state'] == 'stale'
    # The API uses calculate=False for new sessions; establish the baseline
    # through the store's normal existing calculation command.
    result = store.command(sid, dict(operation='calculate', operation_id='r5-calc', revision=created['view']['revision']))
    assert result['view']['result']['status'] == 'blocked_missing_inputs'
    assert result['view']['result']['reason'] == 'financing_cost_requires_debt_schedule'
    baseline = store.risk_baseline(sid)
    group = store.run_risk(baseline, 'r5-cost', 'construction_cost', ['3000000', '3300000'])
    assert [point['state'] for point in group['points']] == ['calculated', 'calculated']
    assert group['points'][1]['metrics']['cost_before_finance']['delta'] == 30_000_000_000
    assert group['points'][1]['metrics']['scoped_margin_after_finance']['reason'] == 'missing_or_invalid_numeric_value'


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


def test_r5_rejects_changed_finance_even_with_regenerated_binding(monkeypatch, tmp_path):
    from services.x1_consumer import r5_hybrid

    request = json.loads(R5_INPUT.read_text(encoding='utf-8'))
    request['finance']['loan']['annual_rate_bps']['value'] = 700
    input_path = tmp_path / 'baseline_input.json'
    binding_path = tmp_path / 'baseline_binding.json'
    input_path.write_text(json.dumps(request, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    from services.x1_consumer.finance_input import convert_legacy_request
    binding_path.write_text(json.dumps(binding(convert_legacy_request(request))), encoding='utf-8')
    monkeypatch.setattr(r5_hybrid, 'R5_INPUT', input_path)
    monkeypatch.setattr(r5_hybrid, 'R5_BINDING', binding_path)

    with pytest.raises(SessionError) as failure:
        build_pipeline('r5_gocheok_hybrid', calculate=False)
    assert failure.value.code == 'r5_fixed_source_or_scope_changed'
    assert failure.value.status == 400


def test_r5_missing_fixed_source_has_specific_reason(monkeypatch, tmp_path):
    from services.x1_consumer import r5_hybrid

    monkeypatch.setattr(r5_hybrid, 'R5_INPUT', tmp_path / 'missing.json')
    with pytest.raises(SessionError, match='r5_fixed_source_unavailable'):
        build_pipeline('r5_gocheok_hybrid', calculate=False)


def test_r5_first_row_alternative_provenance_is_assumed_not_original_notice():
    store = SessionStore(lambda case: build_pipeline(case, calculate=True))
    session = store.create('r5_gocheok_hybrid')
    baseline = store.risk_baseline(session['session_id'])
    base_evidence = session['view']['request']['budget']['base_evidence']['general_sale']
    assert base_evidence['status'] == 'derived'
    capture = []
    run = Pipeline.execute

    def execute(ticket, service):
        reply = run(ticket, service)
        capture.append(reply['finance']['result'])
        return reply

    with patch.object(Pipeline, 'execute', side_effect=execute):
        point, = store.run_risk(baseline, 'r5-first-row', 'sale_price', [1_053_470_000])['points']
    assert point['state'] == 'calculated'
    assert point['metrics']['revenue']['delta'] == 95_770_000
    assert point['metrics']['scoped_margin_after_finance']['reason'] == 'missing_or_invalid_numeric_value'
    line = next(item for item in capture[0]['lines'] if item['id'] == 'general_sale')
    assert line['economic_total'] == 585_089_270_000
    assert line['provenance']['status'] == 'assumed'
    assert line['provenance']['source_ref'] == base_evidence['source_ref']
    assert 'first price row S01-1 changed from 957700000 to 1053470000' in line['provenance']['note']
    assert 'baseline evidence only' in line['provenance']['note']
    assert store.get(session['session_id']) == session
