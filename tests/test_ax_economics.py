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
    with pytest.raises(SessionError, match='application_not_available'):
        store.reverse.dispatch(sid, 'apply', dict(approval, confirmed=False))
    applied = store.reverse.dispatch(sid, 'apply', dict(approval, confirmed=True))
    assert applied['session_id'] != sid
    assert applied['view']['request'] == candidate
    assert store.get(sid) == original
    assert store.reverse.dispatch(sid, 'apply', dict(approval, confirmed=True)) == applied
