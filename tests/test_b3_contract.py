"""B3 counterexamples over current providers, not seven new readiness engines."""
from copy import deepcopy
import json
from pathlib import Path

from services.review_ui.sources import inspect
from services.x1_consumer.api import build_pipeline
from services.x1_consumer.claims import claim_boundary
from services.x1_consumer.comparison import compare
from services.x1_consumer.finance_safety import finance_safety
from services.x1_consumer.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]


def changed_pipeline(change):
    pipeline = build_pipeline()
    original = pipeline.view()
    request = deepcopy(original['request'])
    change(request)
    pipeline.edit(pipeline.revision, request)
    mapping = deepcopy(original['screening_mapping'])
    mapping['plan_version'] = pipeline.request['plan']['version']
    pipeline.attach_screening(pipeline.revision, original['screening_input'], original['rule_id'], mapping)
    assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
    return pipeline


def test_b3_01_source_local_identity_never_establishes_official_crosswalk():
    view = build_pipeline().view()
    # The provider has no official verified-ID input today. A caller assertion is
    # deliberately not a substitute; the genuine verified-ID fixture is Deferred.
    view['mapping']['official_identity_verified'] = True
    claims = claim_boundary(view)
    assert claims['axes']['catalog']['state'] == 'limited'
    for axis in ('official_identity', 'spatial', 'administrative_edition'):
        assert claims['axes'][axis]['state'] == 'unknown'
    assert claims['axes']['legal_applicability']['reason'] == 'needs_expert'
    assert claims['legal_rule_active'] is False
    assert claims['legal_threshold'] is None
    assert claims['axes']['finance_input']['reason'] == 'scenario_only'


def test_b3_02_complete_assumptions_continue_independently_of_legal_hold():
    view = build_pipeline('gocheok_hold').view()
    assert view['calculation_state'] == 'current'
    assert view['result']['status'] == 'calculated'
    assert view['claim_boundary']['axes']['scenario']['reason'] == 'scenario_only'
    assert view['legal_status'] == 'needs_expert'
    assert not view['actual_project_verified']
    assert view['finance_safety']['actual_pf_eligibility'] == 'not_assessed'


def test_b3_03_source_failure_zero_and_recorded_age_are_distinct():
    template = build_pipeline().view()
    actions = {}
    for case in ('empty', 'auth_error', 'timeout', 'source_failure', 'stale', 'version_changed', 'recorded'):
        source = inspect(case)['response']
        view = deepcopy(template)
        view['source'] = source
        view['snapshot_id'] = source['snapshot_id']
        claims = claim_boundary(view)
        catalog = claims['axes']['catalog']
        assert catalog['reason'] == ('filter_empty' if case == 'empty' else
                                     'catalogued_snapshot' if case == 'recorded' else case)
        assert claims['mode'] == source['mode']
        assert claims['limitations'] == source['limitations']
        assert claims['source_snapshot'] == source['snapshot_id']
        actions[case] = catalog['next_action']
        if case == 'recorded':
            assert catalog['source'] and catalog['as_of']
    assert 'filter' in actions['empty'].lower()
    assert actions['empty'] != actions['source_failure']
    assert 'auth' in actions['auth_error'].lower()
    view = deepcopy(template)
    view['source'] = inspect('empty')['response']
    view['source']['freshness']['retrieval'] = 'stale'
    catalog = claim_boundary(view)['axes']['catalog']
    assert catalog['reason'] == 'filter_empty'
    assert 'refresh' in catalog['next_action'].lower()
    assert 'recorded' in actions['recorded'].lower()
    assert 'retry' not in actions['recorded'].lower()
    # No structured geographic coverage evidence exists in B1. Preserve an
    # explicit provider limitation, never translate it to a zero-candidate claim.
    view = deepcopy(template)
    view['source']['limitations'].append('Fixture: geographic coverage is unconfirmed')
    claims = claim_boundary(view)
    assert 'unconfirmed' in claims['limitations'][-1]
    assert claims['axes']['catalog']['state'] == 'limited'


def test_b3_04_missing_required_cost_vs_complete_and_partial_scope():
    from services.x1_consumer.finance_input import convert_legacy_request
    missing = convert_legacy_request(json.loads((ROOT / 'urban-renewal-data/fixtures/dev1/unknown_cost.json').read_text()))
    missing['finance']['loan']['interest_mode'] = 'explicit_schedule'
    missing['finance']['opening_cash'].update(value=None, status='unknown')
    view = changed_pipeline(lambda request: (request.clear(), request.update(missing))).view()
    assert view['claim_boundary']['axes']['finance_input']['reason'] == 'scoped_metrics_available'
    assert view['result']['economics'] is None
    assert view['result']['periods'] is None
    assert 'missing' in view['finance_safety']['next_action'].lower()
    for change in (lambda r: r['scenario'].update(receipt_weights=None),
                   lambda r: r['finance'].update(schedule=None)):
        missing_months = changed_pipeline(change).view()
        assert missing_months['result']['status'] == 'blocked_missing_inputs'
        assert missing_months['result']['periods'] is None
        assert missing_months['result']['economics'] is None
        assert missing_months['result']['missing_inputs']
    complete = build_pipeline().view()
    assert complete['result']['periods'][0]['cash_deficit'] == 183
    assert complete['result']['periods'][2]['cash_deficit'] == 0  # a calculated zero
    partial = changed_pipeline(lambda request: request['budget'].update(coverage='partial')).view()
    comparison = compare(partial, partial)
    assert comparison['state'] == 'comparable'
    assert 'project_profit' not in comparison['metrics']
    assert comparison['metrics']['scoped_margin_after_finance']['delta'] == 0
    assert comparison['metrics']['closing_cash']['delta'] == 0


def test_b3_05_unsupported_error_and_true_zero_have_different_remedies():
    for mutation, reason in (
        (lambda r: r['semantic_scope']['revenue_kinds'].update(member='refundable'),
         'refundability_unresolved'),
        (lambda r: r['semantic_scope']['cost_finance']['construction'].update(includes_finance=True),
         'finance_inclusive_cost_unsupported'),
    ):
        view = changed_pipeline(mutation).view()
        safety = view['finance_safety']
        assert safety['reason'] == reason
        assert ('unresolved' if reason == 'refundability_unresolved' else 'model') in safety['next_action'].lower()
        if reason != 'refundability_unresolved':
            assert 'collect' not in safety['next_action'].lower()
        assert view['result']['economics'] is None
        assert view['claim_boundary']['axes']['finance_input']['next_action'] == safety['next_action']
    pipeline = build_pipeline()
    ticket = pipeline.begin()
    assert pipeline.abort(ticket, 'calculation_failed')
    view = pipeline.view()
    assert view['finance_safety']['reason'] == 'error'
    assert 'development' in view['finance_safety']['next_action'].lower()
    assert view['result'] is None
    for code, action in (('calculation_cancelled', 'restart'),
                         ('calculation_snapshot_changed', 'refresh')):
        assert pipeline.abort(pipeline.begin(), code)
        view = pipeline.view()
        safety = view['finance_safety']
        assert safety['reason'] == 'error'
        assert action in safety['next_action'].lower()
        assert 'development' not in safety['next_action'].lower()
        assert view['claim_boundary']['axes']['scenario']['next_action'] == safety['next_action']
        assert view['result'] is None
    zero = build_pipeline().view()
    assert zero['result']['periods'][0]['cash_deficit'] == 183
    assert zero['result']['periods'][2]['cash_deficit'] == 0
    assert zero['finance_safety']['reason'] == 'scenario_only_declared_scope'
    assert 'distribution_eligibility' in zero['finance_safety']['unsupported']
    assert zero['finance_safety']['distribution_eligibility'] == 'not_assessed'


def test_b3_06_edit_undo_invalidates_runs_without_claiming_ownership_of_ui_notes():
    pipeline = build_pipeline()
    old = pipeline.view()
    reply = Pipeline.execute(pipeline.begin(), pipeline.screening_service)
    pipeline.edit(pipeline.revision, deepcopy(pipeline.request))
    assert not pipeline.accept(reply)
    pipeline.undo(pipeline.revision)
    view = pipeline.view()
    assert view['result'] is None
    assert view['calculation_state'] == 'stale'
    assert view['request']['budget'] == old['request']['budget']
    assert view['request']['plan']['version'] > old['request']['plan']['version']
    assert 'recalculate' in view['finance_safety']['next_action'].lower()
    assert compare(old, view)['metrics'] is None
    # Manual decision/memo are client-owned; frontend/tests/state.integration.ts
    # already verifies input-only restore and memo preservation. No server CRM.


def test_b3_07_cross_site_accounting_scope_and_horizon_never_get_delta():
    baseline = build_pipeline().view()
    other = deepcopy(baseline)
    other['mapping']['site_id'] = 'other'
    pairs = [(other, 'different_site')]
    scope = changed_pipeline(lambda r: r['budget'].update(scope_note='Different accounting scope')).view()
    pairs.append((scope, 'incompatible_definition_unit_or_horizon'))

    def shift_horizon(request):
        periods = ['2026-12', '2027-01', '2027-02']
        request['scenario']['periods'] = periods
        request['finance']['opening_balance_date'] = '2026-12-01'
        request['finance']['loan']['maturity'] = periods[-1]
        for month, row in zip(periods, request['finance']['schedule']):
            row['month'] = month
        for entry in request['semantic_scope']['cost_finance'].values():
            entry['periods'] = periods.copy()

    horizon = changed_pipeline(shift_horizon).view()
    pairs.append((horizon, 'incompatible_definition_unit_or_horizon'))
    for alternative, reason in pairs:
        comparison = compare(baseline, alternative)
        assert comparison['state'] == 'not_comparable'
        assert comparison['reason'] == reason
        assert comparison['metrics'] is None and comparison['periods'] is None
