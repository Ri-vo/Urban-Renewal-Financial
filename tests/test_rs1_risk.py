from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Event
from unittest.mock import patch

import pytest

from services.x1_consumer.api import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.risk import boundary_candidate
from services.x1_consumer.sessions import SessionError, SessionStore


def setup_store(factory=build_pipeline):
    store = SessionStore(factory)
    session = store.create()
    return store, session['session_id']


def command(store, sid, operation, **fields):
    current = store.get(sid)
    return store.command(sid, dict(operation=operation, operation_id=str(current['event_version']),
                                  revision=current['view']['revision'], **fields))


def test_existing_ab_repeats_against_one_baseline_without_editing_it():
    store, sid = setup_store()
    a = store.get(sid)
    for price in (9, 10, 11):
        b = store.create()
        bid, original = b['session_id'], b['view']
        request = deepcopy(original['request'])
        request['scenario']['price_rows'][0]['price_krw'] = price
        edited = command(store, bid, 'edit', request=request)
        mapping = dict(original['screening_mapping'], plan_version=edited['view']['request']['plan']['version'])
        command(store, bid, 'attach_screening', input=original['screening_input'],
                rule_id=original['rule_id'], mapping=mapping)
        finished = command(store, bid, 'calculate')
        pair = store.compare(sid, bid, a['event_version'], finished['event_version'])['comparison']
        assert pair['metrics']['project_profit']['delta'] == 100 * (price - 10)
        assert a['view']['request']['plan']['version'] != finished['view']['request']['plan']['version']
    assert store.get(sid) == a


@pytest.mark.parametrize('axis,value,control,profit,maximum,first', [
    ('sale_price', 9, 10, 462, 0, None),
    ('construction_cost', '0.03', '0.020', 272, 118, '2026-11'),
    ('interest_rate', 2400, 1200, 557, 0, None),
])
def test_one_field_per_independent_run(axis, value, control, profit, maximum, first):
    store, sid = setup_store()
    a = store.get(sid)
    baseline = store.risk_baseline(sid)
    group = store.run_risk(baseline, 'points', axis, [value, control])
    point, zero = group['points']
    assert all(p['state'] == 'calculated' for p in (point, zero))
    assert point['run_id'] != zero['run_id'] != baseline['run_id']
    assert point['run']['comparison_basis'] == baseline['run']['comparison_basis']
    assert point['run']['mapping'] == baseline['run']['mapping']
    identity = baseline['run']['binding']
    assert {k for k in identity if point['run']['binding'][k] != identity[k]} == (
        {'input_hash'} if axis == 'interest_rate' else {'input_hash', 'scenario_hash'})
    assert zero['run']['binding'] == identity
    assert zero['metrics']['project_profit']['delta'] == 0
    assert zero['metrics']['maximum_cash_deficit']['delta'] == 0
    assert point['metrics']['project_profit']['alternative'] == profit
    assert point['metrics']['maximum_cash_deficit']['alternative'] == maximum
    assert point['metrics']['first_shortfall_month'] == {'baseline': None, 'alternative': first}
    assert store.get(sid) == a
    with pytest.raises(SessionError, match='no_undo_history'):
        command(store, sid, 'undo')
    assert store.get_risk(baseline, 'points') == group


def _explicit_total_pipeline(case):
    p = build_pipeline(case, calculate=False)
    # Same 580 KRW direct cost as 0.02 KRW/m2 x 29000 m2, stated as a document total instead.
    p.request['scenario']['construction_rate_krw_m2'] = None
    p.request['p33_construction_total'] = dict(value=580, unit='KRW', status='assumed', as_of='2026-11-05',
                                               note='Synthetic explicit construction total.')
    p.accept(Pipeline.execute(p.begin(), p.screening_service))
    return p


@pytest.mark.parametrize('basis,values,unit,original,changed', [
    ('rate', ['0.022', '0.02'], 'KRW/m2', '0.02', {'input_hash', 'scenario_hash'}),
    ('total', [638, 580], 'KRW', 580, {'input_hash'}),
])
def test_construction_cost_plus_ten_percent_uses_the_baseline_pricing_basis(basis, values, unit, original, changed):
    """#302: +10% direct construction cost changes the server run in either pricing basis."""
    store, sid = setup_store(_explicit_total_pipeline if basis == 'total' else build_pipeline)
    a = store.get(sid)
    assert a['view']['result']['economics']['project_profit'] == 562
    baseline = store.risk_baseline(sid)
    point, zero = store.run_risk(baseline, 'cost-10', 'construction_cost', values)['points']
    assert (point['state'], point['unit'], point['baseline_value']) == ('calculated', unit, original)
    assert zero['metrics']['project_profit']['delta'] == 0 and zero['run']['binding'] == baseline['run']['binding']
    identity = baseline['run']['binding']
    assert {k for k in identity if point['run']['binding'][k] != identity[k]} == changed
    # Direct cost 580 x 1.1 = 638 (rate 0.022 x 29000 m2 or total 638).
    # Profit 1350 - (200 + 638) - 8 = 504.
    assert point['metrics']['project_profit'] == dict(baseline=562, alternative=504, delta=-58, reason=None)
    # Payments 0.5/0.25/0.25 with cumulative half-up: 319, 160, 159.
    # Month-end cash 10+110-(200+319)+300-3+100 = -2, then 125, 134 -> largest deficit 2 in 2026-11.
    assert point['metrics']['maximum_cash_deficit'] == dict(baseline=0, alternative=2, delta=2, reason=None)
    assert point['metrics']['first_shortfall_month'] == {'baseline': None, 'alternative': '2026-11'}
    assert point['monthly_deficits'] == [{'month': '2026-11', 'cash_deficit': 2},
                                         {'month': '2026-12', 'cash_deficit': 0},
                                         {'month': '2027-01', 'cash_deficit': 0}]
    assert store.get(sid) == a


def test_total_basis_points_use_the_krw_unit_for_duplicates_and_goals():
    """#302: a KRW total axis never treats a rate-style string as the same point."""
    store, sid = setup_store(_explicit_total_pipeline)
    baseline = store.risk_baseline(sid)
    first, text = store.run_risk(baseline, 'total-text', 'construction_cost', [638, '638'])['points']
    assert first['state'] == 'calculated'
    assert (text['state'], text['reason'], text['unit']) == ('not_calculable', 'invalid_or_missing_point_input', 'KRW')
    # Profit 504 at total 638 and 562 at 580 (see the +10% case); target 530 lies between them.
    group = store.run_risk(baseline, 'total-goal', 'construction_cost', [638, 580],
                           goal={'metric': 'project_profit', 'target': 530})
    high, low = group['points']
    assert group['boundary_candidate'] == dict(left_run_id=low['run_id'], right_run_id=high['run_id'])


@pytest.mark.parametrize('side', ['revenue', 'cost'])
def test_partial_run_with_semantic_error_is_not_a_risk_baseline(side):
    """#296: RISK_HANDOFF -- semantically blocked baselines use risk_baseline_not_calculable, partial or not."""
    def factory(case):
        p = build_pipeline(case, calculate=False)
        # Missing opening cash keeps the run partial, so the debt-path scoped metrics survive.
        p.request['finance']['opening_cash'] = dict(value=None, status='unknown', unit='KRW', as_of='2026-11-05')
        if side == 'revenue':
            p.request['semantic_scope']['revenue_kinds']['member'] = 'refundable'
        else:
            p.request['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
        p.accept(Pipeline.execute(p.begin(), p.screening_service))
        return p
    store, sid = setup_store(factory)
    result = store.get(sid)['view']['result']
    assert result['semantic_reason'] and result['scoped_metrics']['finance_cost'] == 8
    with pytest.raises(SessionError) as error:
        store.risk_baseline(sid)
    assert (error.value.code, error.value.status) == ("risk_baseline_not_calculable", 409)
    # A reference obtained elsewhere (e.g. the P33 reverse baseline) cannot run Risk either.
    from services.x1_consumer.risk import baseline_reference
    ref = baseline_reference(store.get(sid))
    with pytest.raises(SessionError) as error:
        store.run_risk(ref, 'semantic', 'sale_price', [11])
    assert (error.value.code, error.value.status) == ("risk_baseline_not_calculable", 409)


def test_risk_validates_the_detached_baseline_at_group_boundaries_only():
    from services.x1_consumer import comparison, risk

    store, sid = setup_store()
    baseline = store.risk_baseline(sid)

    def is_alternative(view):
        return view['result']['binding'] != baseline['run']['binding']

    with (patch.object(comparison, 'valid_view', wraps=comparison.valid_view) as validate,
          patch.object(risk, 'prepare_baseline', wraps=risk.prepare_baseline) as prepare):
        group = store.run_risk(baseline, 'reuse-baseline', 'sale_price', [8, 9, 11])

    assert all(point['state'] == 'calculated' for point in group['points'])
    assert prepare.call_count == 1
    assert sum(is_alternative(call.args[0]) for call in validate.call_args_list) == 3
    assert validate.call_count == 5  # Two baseline checks plus three alternatives.
    assert store.risk_baseline(sid) == baseline


def test_missing_explicit_zero_duplicates_and_operation_replay():
    store, sid = setup_store()
    baseline = store.risk_baseline(sid)
    values = [None, 0, 0, True, 2400]
    group = store.run_risk(baseline, 'interest', 'interest_rate', values)
    assert [p['reason'] for p in group['points']] == [
        'invalid_or_missing_point_input', None, 'duplicate_point', 'invalid_or_missing_point_input', None]
    assert group['points'][1]['metrics']['project_profit']['alternative'] == 567
    assert group['points'][0]['metrics'] is None
    assert group['points'][2]['run_id'] is None
    assert group == store.run_risk(baseline, 'interest', 'interest_rate', values)
    group['points'].clear()
    assert len(store.get_risk(baseline, 'interest')['points']) == 5
    with pytest.raises(SessionError, match='operation_id_conflict'):
        store.run_risk(baseline, 'interest', 'interest_rate', [0])
    with pytest.raises(SessionError, match='invalid_risk_request'):
        store.run_risk(baseline, 'two-axes', ['sale_price', 'interest_rate'], [0])
    with pytest.raises(SessionError, match='invalid_risk_request'):
        store.run_risk(baseline, 'full-request', 'sale_price', [{'price': 0, 'rate': 0}])


@pytest.mark.parametrize('mode', ['partial', 'unknown', 'unsupported'])
def test_existing_coverage_and_semantic_suppression(mode):
    def factory(case):
        p = build_pipeline(case, calculate=False)
        if mode == 'partial':
            p.request['budget']['coverage'] = 'partial'
        elif mode == 'unknown':
            p.request['budget']['costs']['tax']['economic_total'].update(value=None, status='unknown')
        else:
            p.request['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
        p.accept(Pipeline.execute(p.begin(), p.screening_service))
        return p

    store, sid = setup_store(factory)
    if mode == 'unsupported':
        with pytest.raises(SessionError, match='risk_baseline_not_calculable'):
            store.risk_baseline(sid)
        return
    baseline = store.risk_baseline(sid)
    group = store.run_risk(baseline, 'partial', 'sale_price', [0, 10],
                           goal={'metric': 'project_profit', 'target': 0})
    point = group['points'][0]
    if mode == 'unknown':
        assert point['metrics']['revenue']['alternative'] is not None
        assert point['metrics']['maximum_cash_deficit']['alternative'] is None
        assert point['monthly_deficits'] == []
        assert group['boundary_candidate'] is None
        return
    assert point['metrics']['project_profit'] == dict(baseline=None, alternative=None, delta=None,
                                                     reason='partial_coverage')
    assert point['metrics']['maximum_cash_deficit']['alternative'] == 808
    assert group['boundary_candidate'] is None


def test_binding_rejects_other_session_and_changed_context():
    store, sid = setup_store()
    baseline = store.risk_baseline(sid)
    store.run_risk(baseline, 'result', 'sale_price', [0])
    other = store.create()
    for field, value in [('session_id', other['session_id']), ('run_id', 'other')]:
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            store.get_risk(dict(baseline, **{field: value}), 'result')
    for section, field in [('binding', 'site_id'), ('binding', 'plan_id'), ('binding', 'model_version'),
                           ('binding', 'input_hash'), ('comparison_basis', 'coverage'),
                           ('comparison_basis', 'periods'), ('comparison_basis', 'reference_date')]:
        wrong = deepcopy(baseline)
        wrong['run'][section][field] = 'other'
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            store.get_risk(wrong, 'result')
    wrong = deepcopy(baseline)
    wrong['run']['source_snapshot'] = 'other'
    with pytest.raises(SessionError, match='risk_baseline_changed'):
        store.get_risk(wrong, 'result')
    command(store, sid, 'edit', request=store.get(sid)['view']['request'])
    command(store, sid, 'undo')
    with pytest.raises(SessionError, match='risk_baseline_changed'):
        store.get_risk(baseline, 'result')


def test_point_failure_timeout_incomplete_ledger_and_mismatched_run_are_isolated():
    store, sid = setup_store()
    baseline = store.risk_baseline(sid)
    execute = Pipeline.execute
    previous = None

    def mixed(ticket, service):
        nonlocal previous
        price = ticket['finance']['request']['scenario']['price_rows'][0]['price_krw']
        if price == 7:
            raise RuntimeError('internal')
        if price == 8:
            raise TimeoutError()
        if price == 11:
            return previous
        reply = execute(ticket, service)
        if price == 9:
            del reply['finance']['result']['periods'][0]['cash_deficit']
        if price == 10:
            previous = deepcopy(reply)
        return reply

    with patch.object(Pipeline, 'execute', side_effect=mixed):
        group = store.run_risk(baseline, 'mixed', 'sale_price', [7, 8, 9, 10, 11, 12],
                               goal={'metric': 'project_profit', 'target': 500})
    assert [p['reason'] for p in group['points']] == [
        'calculation_failed', 'calculation_timeout', 'invalid_or_incomplete_run', None,
        'invalid_run_binding', None]
    assert all(p['metrics'] is None for p in group['points'] if p['reason'])
    assert group['boundary_candidate'] is None


def test_late_completion_cannot_publish_after_a_new_current_run():
    store, sid = setup_store()
    baseline = store.risk_baseline(sid)
    execute = Pipeline.execute
    entered, release = Event(), Event()

    def delayed(ticket, service):
        if ticket['finance']['request']['scenario']['price_rows'][0]['price_krw'] == 0:
            entered.set()
            assert release.wait(5)
        return execute(ticket, service)

    with patch.object(Pipeline, 'execute', side_effect=delayed), ThreadPoolExecutor() as pool:
        old = pool.submit(store.run_risk, baseline, 'same-op', 'sale_price', [0])
        try:
            assert entered.wait(5)
            pending = store.run_risk(baseline, 'same-op', 'sale_price', [0])
            assert pending['state'] == 'calculating' and pending['points'] is None
            command(store, sid, 'calculate')
            new_baseline = store.risk_baseline(sid)
            newer = store.run_risk(new_baseline, 'same-op', 'sale_price', [10])
        finally:
            release.set()
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            old.result(timeout=5)
    assert store.get_risk(new_baseline, 'same-op') == newer


def test_boundary_only_links_sampled_transition_and_refuses_nonmonotonic_points():
    store, sid = setup_store()
    baseline = store.risk_baseline(sid)
    goal = {'metric': 'project_profit', 'target': 0}
    group = store.run_risk(baseline, 'goal', 'sale_price', [10, 0, 9], goal=goal)
    high, low, middle = group['points']
    assert group['boundary_candidate'] == dict(left_run_id=low['run_id'], right_run_id=middle['run_id'])
    high['metrics']['project_profit']['alternative'] = -1
    assert boundary_candidate('sale_price', group['points'], goal) is None


def test_changed_sale_price_is_assumed_and_keeps_original_source_separate():
    """A Risk alternative cannot masquerade as an observed source price."""
    from services.x1_consumer.comparison import compare

    store, sid = setup_store()
    original = store.get(sid)
    base_evidence = original['view']['request']['budget']['base_evidence']['general_sale']
    baseline = store.risk_baseline(sid)
    observed_results = []
    execute = Pipeline.execute

    def capture(ticket, service):
        reply = execute(ticket, service)
        observed_results.append(reply['finance']['result'])
        return reply

    with patch.object(Pipeline, 'execute', side_effect=capture):
        group = store.run_risk(baseline, 'provenance', 'sale_price', [9, 10])
    changed, unchanged = group['points']
    assert changed['state'] == unchanged['state'] == 'calculated'
    assert observed_results[0]['lines']
    changed_line = next(line for line in observed_results[0]['lines'] if line['id'] == 'general_sale')
    reference_line = next(line for line in observed_results[1]['lines'] if line['id'] == 'general_sale')
    assert changed_line['provenance']['status'] == 'assumed'
    assert changed_line['provenance']['source_ref'] == base_evidence['source_ref']
    assert 'baseline evidence only' in changed_line['provenance']['note']
    assert 'first price row' in changed_line['provenance']['note']
    assert reference_line['provenance'] == base_evidence | {
        'c1_binding': reference_line['provenance']['c1_binding']
    }
    assert store.get(sid) == original
    assert changed['metrics']['project_profit']['delta'] == -100
    assert unchanged['metrics']['project_profit']['delta'] == 0


def test_pf_rate_baseline_revalidated_and_risk_points_are_scenario_assumptions(monkeypatch):
    from services.review_ui import pf_adoption
    from services.x1_consumer.risk import run_point, prepare_baseline
    from tests.test_pf_adoption import fixture

    pipeline = build_pipeline()
    original = pipeline.view()
    item, _, selection = fixture()
    item.update(facility_id=None, site_links=[], official_links=[])
    item['observation'].update(field='interest_rate', value='12', unit='percent', borrower=None)
    loader = lambda _: deepcopy(item)
    validate = pf_adoption.validate_bound
    monkeypatch.setattr(pf_adoption, 'validate_bound', lambda view: validate(view, loader=loader))
    selection.update(target='interest_rate', mode='user_confirmed_reference', information_cutoff='2026-04-01',
                     revision=original['revision'])
    envelope={'session_id':'test','event_version':0,'view':original}
    preview=pf_adoption.evaluate(envelope, selection, loader=loader)
    candidate=pf_adoption.apply_candidate(envelope, {'selection':selection,'confirmed':True,
        'confirmation_token':preview['confirmation_token']}, loader=loader)
    pipeline.adopt_pf(pipeline.revision,candidate)
    mapping=deepcopy(original['screening_mapping']); mapping['plan_version']=pipeline.request['plan']['version']
    pipeline.attach_screening(pipeline.revision,original['screening_input'],original['rule_id'],mapping)
    pipeline.accept(Pipeline.execute(pipeline.begin(),pipeline.screening_service))
    baseline=pipeline.view()
    point=run_point(baseline,pipeline.screening_service,'interest_rate',2400,'case',baseline_context=prepare_baseline(baseline))
    assert point['state']=='calculated',point
    assert point['metrics']['project_profit']['delta']==-5
    assert baseline['request']['finance']['loan']['annual_rate_bps']['source_ref'].startswith('pf:')
    item['conflicting']=True
    stale=run_point(baseline,pipeline.screening_service,'interest_rate',2400,'stale',baseline_context=prepare_baseline(baseline))
    assert stale['reason']=='pf_evidence_changed_or_unavailable' and stale['metrics'] is None


def test_loan_limit_reduction_reports_incompatible_planned_borrowing():
    store,sid=setup_store(); baseline=store.risk_baseline(sid)
    result=store.run_risk(baseline,'limit','loan_limit',[0])['points'][0]
    assert result['state']=='not_calculable'
    assert result['reason']=='loan_limit_below_scheduled_borrowing'
    assert result['metrics'] is None


def test_loan_limit_control_and_reduction_above_planned_debt_calculate():
    store,sid=setup_store(); baseline=store.risk_baseline(sid)
    view=store.get(sid)['view']; limit=view['request']['finance']['loan']['limit']['value']
    peak=max(row['opening_debt']+row['debt_draw'] for row in view['result']['periods'])
    assert peak <= limit
    points=store.run_risk(baseline,'limit-valid','loan_limit',[peak,limit])['points']
    assert points[0]['state']=='calculated',points[0]
    assert points[0]['metrics']['maximum_cash_deficit']['delta']==0
    assert points[-1]['state'] in ('calculated','not_calculable')
