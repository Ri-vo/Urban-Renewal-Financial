"""Focused contract tests for AX-05's thin candidate transformations."""
from copy import deepcopy
import pytest
from services.ax.economics import rate_request, schedule_request, validate_intent, delta_rows

def evidence(value):
    return dict(value=value, status='assumed', unit='KRW', note='fixture', as_of='2026-12-01')

def request():
    return dict(plan=dict(reference_date='2026-12-01'),
                scenario=dict(periods=['2027-01','2027-02','2027-03'], receipt_weights=['0','0.5','0.5'],
                              payment_weights=['0.5','0.5','0']),
                project_schedule=dict(construction_start='2027-01', construction_end='2027-02',
                                      sale_start='2027-02', payments=[
                                          dict(kind='deposit', month='2027-02', bps=5000),
                                          dict(kind='balance', month='2027-03', bps=5000)]),
                finance=dict(cost_assumption=dict(mode='monthly'), loan=dict(interest_mode='explicit_schedule'),
                             schedule=[dict(month=m, interest_paid=evidence(150), fees_paid=evidence(20))
                                       for m in ('2027-01','2027-02','2027-03')]))

def test_monthly_rate_changes_only_linked_interest_and_keeps_fees():
    baseline=request(); before=deepcopy(baseline)
    terms=dict(kind='interest_rate', baseline_rate_bps=1200, alternative_rate_bps=2400,
               basis='monthly_balance_assumption', source_note='conditional balance assumption',
               monthly_balances=[dict(month='2027-01', balance_krw=10000, linked_interest_krw=100)])
    candidate, basis=rate_request(baseline,terms,set())
    assert baseline == before
    assert candidate['finance']['schedule'][0]['interest_paid']['value'] == 250
    assert candidate['finance']['schedule'][0]['fees_paid'] == baseline['finance']['schedule'][0]['fees_paid']
    assert candidate['finance']['schedule'][1:] == baseline['finance']['schedule'][1:]
    assert basis['delta_interest_krw'] == 100
    with pytest.raises(ValueError,match='baseline_linked_interest_unconfirmed'):
        rate_request(baseline,dict(terms,monthly_balances=[dict(month='2027-01',balance_krw=10000,linked_interest_krw=99)]),set())
    with pytest.raises(ValueError,match='interest_or_finance_cost_fixed'):
        rate_request(baseline,terms,{'finance_cost'})

def test_average_rate_keeps_range_and_no_monthly_allocation():
    baseline=request()
    baseline['finance']['cost_assumption']=dict(mode='range',lower=evidence(500),upper=evidence(700))
    terms=dict(kind='interest_rate',baseline_rate_bps=1200,alternative_rate_bps=0,
               basis='average_balance_assumption',source_note='conditional average',
               average_balance_krw=10000,months=2,linked_interest_krw=200)
    candidate,basis=rate_request(baseline,terms,set())
    assert candidate['finance']['cost_assumption']['lower']['value']==300
    assert candidate['finance']['cost_assumption']['upper']['value']==500
    assert candidate['finance']['schedule']==baseline['finance']['schedule']
    assert basis['allocation']=='total_only'

def test_schedule_horizon_fixed_and_ratio_guard():
    baseline=request(); before=deepcopy(baseline)
    candidate=schedule_request(baseline,dict(kind='sale_shift',months=-1),set())
    assert candidate['project_schedule']['sale_start']=='2027-01'
    assert [p['month'] for p in candidate['project_schedule']['payments']]==['2027-01','2027-02']
    assert baseline==before
    with pytest.raises(ValueError,match='schedule_horizon_overflow'):
        schedule_request(baseline,dict(kind='sale_shift',months=1),set())
    with pytest.raises(ValueError,match='sale_shift_fixed_or_invalid'):
        schedule_request(baseline,dict(kind='sale_shift',months=-1),{'sale_start'})
    candidate=schedule_request(baseline,dict(kind='payment_transfer',from_index=1,to_index=0,bps=500),set())
    assert [p['bps'] for p in candidate['project_schedule']['payments']]==[5500,4500]

def test_default_has_no_goal_and_missing_not_zero():
    assert validate_intent(dict(path='diagnose'))==[]
    assert delta_rows({'finance_cost':None},{'finance_cost':'100'})[0]['delta'] is None

def test_goal_bounds_and_fixed_conditions_reject_silent_conflicts():
    from services.x1_consumer.sessions import SessionError
    grid=dict(lower='100',upper='200',step='10')
    with pytest.raises(SessionError):
        validate_intent(dict(path='adjust',search_bounds={'sale_price_krw':grid}))
    with pytest.raises(SessionError):
        validate_intent(dict(path='adjust',goal=dict(metric='maximum_cash_deficit',op='<=',value='100'),
                             fixed=['sale_price'],search_bounds={'sale_price_krw':grid}))

def test_metric_gap_suppresses_unsupported_values():
    row=delta_rows({'finance_cost':'100'},{'finance_cost':'200'},
                   after_gaps={'finance_cost':dict(reason='unavailable')})[0]
    assert row['baseline']=='100'
    assert row['alternative'] is None
    assert row['delta'] is None

def test_fixed_values_match_current_or_block():
    from services.ax.economics import fixed_value_checks
    view=dict(request=request(), quantity_result=dict(values=dict(total_units=120, general_sale_units=80)))
    checks=fixed_value_checks(view,dict(construction_duration=2,total_units=121,general_sale_units=80))
    assert {row['field']:row['status'] for row in checks} == {
        'construction_duration':'met','general_sale_units':'met','total_units':'unmet'}
    assert fixed_value_checks(dict(request=request()),dict(total_units=120))[0]['status']=='unconfirmed'

def test_confirmed_rate_preview_uses_existing_apply_and_preserves_baseline():
    from services.x1_consumer.sessions import SessionStore, SessionError
    from services.x1_consumer.session import calculate, binding
    from tests.test_p33_product import fixture
    store = SessionStore(fixture)
    original = store.create('gocheok')
    sid = original['session_id']
    base = original['view']['request']
    # Exercise the existing preview lifecycle with a changed explicit monthly cost.
    candidate = deepcopy(base)
    candidate['finance']['schedule'][0]['interest_paid']['value'] += 1
    result = calculate(candidate, binding(candidate))
    ref = store.reverse.baseline(sid)['baseline']
    approval = store.reverse.register_ax_preview(ref, 'ax-preview-test', candidate, result)
    from services.ax.review import task_tables
    scenario = dict(kind='interest_rate', status='supported', assumption_origin='explicit_user_scenario',
                    comparison=delta_rows({'finance_cost': '100'}, {'finance_cost': '101'}),
                    approval=approval)
    diagnosis = dict(path='diagnose', binding=dict(run=ref), sensitivity_results=[
        dict(scenario, approval=None), scenario, dict(scenario, stale=True)])
    tables = task_tables(dict(result=diagnosis))
    assert [(table['id'], table.get('approval')) for table in tables] == [
        ('alternative_1', None), ('alternative_2', approval)]
    assert all('approval' not in table for table in task_tables(dict(result=dict(referenced_result=diagnosis))))
    with pytest.raises(SessionError, match='application_not_available'):
        store.reverse.dispatch(sid, 'apply', dict(approval, confirmed=False))
    applied = store.reverse.dispatch(sid, 'apply', dict(approval, confirmed=True))
    assert applied['session_id'] != sid
    assert applied['view']['request'] == candidate
    assert store.get(sid) == original
    assert store.reverse.dispatch(sid, 'apply', dict(approval, confirmed=True)) == applied

    
def test_association_burden_scopes_and_exact_equal_allocation():
    from services.ax.association import association_burden
    before = dict(revenue=5400, cost_before_finance=4480, finance_cost=100)
    after = dict(revenue=5500, cost_before_finance=4680, finance_cost=130)
    binding = dict(session_id='s', event_version=1)
    kwargs = dict(baseline_binding=binding, alternative_ref=dict(operation_id='a'))
    assumptions = dict(member_count=7, source_note='user-confirmed roster',
                       other_conditions_fixed=True, equal_allocation=True)
    result = association_burden(delta_rows(before, after), assumptions=assumptions, **kwargs)
    assert result['delta'] == '130'
    assert result['per_member']['value'] == dict(numerator='130', denominator='7')
    partial = association_burden(delta_rows(before, after, after_gaps={
        'finance_cost': dict(reason='finance_cost_range_only')}), **kwargs)
    assert partial['delta'] == '100' and partial['finance_scope'] == 'excluded_not_zero'
    assert partial['per_member']['value'] is None
    assert association_burden(delta_rows(after, before), **kwargs)['delta'] == '-130'
    assert association_burden(delta_rows(before, before), **kwargs)['delta'] == '0'
    assert association_burden(delta_rows(before, {}), **kwargs)['status'] == 'unavailable'
    assert association_burden(delta_rows(before, after), baseline_binding=None,
                              alternative_ref=kwargs['alternative_ref'])['status'] == 'unavailable'


def test_association_rejects_inconsistent_rows_and_unconfirmed_count():
    from services.ax.association import association_burden, valid_assumptions
    rows = delta_rows(dict(revenue=100, cost_before_finance=80, finance_cost=5),
                      dict(revenue=110, cost_before_finance=90, finance_cost=5))
    kwargs = dict(baseline_binding={'run': 'base'}, alternative_ref={'run': 'alt'})
    assert not valid_assumptions(dict(member_count=10, source_note='housing units',
                                     other_conditions_fixed=True, equal_allocation=False))
    revenue_row = next(row for row in rows if row['metric'] == 'revenue')
    assert association_burden(rows + [revenue_row], **kwargs)['status'] == 'unavailable'
    next(row for row in rows if row['metric'] == 'revenue')['delta'] = '999'
    assert association_burden(rows, **kwargs)['status'] == 'unavailable'


def test_association_user_confirmation_requires_positive_count_and_both_assumptions():
    from services.ax.association import valid_assumptions
    confirmed = dict(member_count=700, source_note='confirmed association roster',
                     other_conditions_fixed=True, equal_allocation=True)
    assert valid_assumptions(confirmed)
    for invalid in (dict(confirmed, member_count=0), dict(confirmed, member_count=True),
                    dict(confirmed, source_note=''), dict(confirmed, other_conditions_fixed=False),
                    dict(confirmed, equal_allocation=False)):
        assert not valid_assumptions(invalid)



def test_legacy_adjust_association_assumptions_preserve_grid_and_operation(monkeypatch):
    from services.ax import workflow
    from services.x1_consumer.sessions import SessionError

    metric = workflow.METRIC
    context = dict(baseline=dict(session_id='s', event_version=1),
                   rows=[dict(id='r', value='100', units=1)],
                   current=dict(metrics={metric: None}), coverage={}, assumptions={})
    envelope = dict(session_id='s', event_version=1, view=dict(
        request=dict(scenario=dict(price_rows=[dict(type_id='84A', floor=2)])),
        result={}))
    calls = []

    class Reverse:
        def baseline(self, session_id):
            return context

        def dispatch(self, session_id, action, payload):
            calls.append((session_id, action, payload))
            return dict(status='solved', best='120', candidate_hash='candidate',
                        baseline_impact=dict(metrics=dict(revenue='100', cost_before_finance='120', finance_cost='10')),
                        candidate=dict(metrics=dict(revenue='120', cost_before_finance='120', finance_cost='10')))

    class Store:
        reverse = Reverse()

        def get(self, session_id):
            return envelope

    def unexpected_diagnosis(*args, **kwargs):
        pytest.fail('member assumptions must not change the legacy adjustment path')

    monkeypatch.setattr(workflow, 'diagnose', unexpected_diagnosis)
    intent = dict(path='adjust', housing_type='84A', floor='2', lower='100', upper='140', step='10')
    assumptions = dict(member_count=5, source_note='confirmed roster',
                       other_conditions_fixed=True, equal_allocation=True)
    store = Store()
    plain = workflow.execute(store, 's', dict(operation_id='same-op', intent=intent))
    confirmed = workflow.execute(store, 's', dict(operation_id='same-op',
                                 intent=dict(intent, association_assumptions=assumptions)))
    assert len(calls) == 2 and calls[0] == calls[1]
    assert plain['search'] == confirmed['search']
    assert plain['approval'] == confirmed['approval']
    assert plain['minimum_grid_price'] == confirmed['minimum_grid_price'] == '120'
    assert plain['association_burden']['per_member']['value'] is None
    assert confirmed['association_burden']['per_member']['value'] == '-4'
    with pytest.raises(SessionError):
        workflow.execute(store, 's', dict(operation_id='invalid-op',
                         intent=dict(intent, association_assumptions=dict(assumptions, member_count=0))))
    assert len(calls) == 2
