"""Independent notice ledgers and invalid-input cases for the Review timing pair."""
from copy import deepcopy

import pytest

from services.review_ui.sales_timing import MONTHS, SITE, run_pair


VIEW = dict(mode='recorded', mapping={'site_id': SITE}, source_state='ready')
BASE_RECEIPTS = {
    '2025-05': 5_760_000_000, '2025-06': 52_739_350_000,
    '2025-12': 58_499_350_000, '2026-06': 58_499_350_000,
    '2026-11': 58_499_350_000, '2027-03': 58_499_350_000,
    '2027-08': 58_499_350_000, '2028-01': 58_499_350_000,
    '2028-08': 175_498_050_000,
}


@pytest.fixture
def inputs():
    baseline = dict(contracts={'2025-05': 576}, deposit_second_month_offset=1,
                    balance_month='2028-08', catch_up=None, delay=None)
    return dict(funding=dict(opening_cash=0, construction_payments={'2025-12': 150_000_000_000},
                             loan=None, annual_rate_bps=0), baseline=baseline,
                alternative=deepcopy(baseline))


def ledger(actual, receipts, *, costs=None, draws=None, repayments=None, interest=None):
    costs = {'2025-12': 150_000_000_000} if costs is None else costs
    draws, repayments, interest = draws or {}, repayments or {}, interest or {}
    cash, debt = 0, 0
    for period, row in zip(MONTHS, actual['periods'], strict=True):
        cash += receipts.get(period, 0) - costs.get(period, 0) + draws.get(period, 0) - (
            repayments.get(period, 0) + interest.get(period, 0))
        debt += draws.get(period, 0) - repayments.get(period, 0)
        assert row == dict(month=period, receipts=receipts.get(period, 0), payments=costs.get(period, 0),
                           debt_draw=draws.get(period, 0), interest_paid=interest.get(period, 0),
                           closing_cash=cash, closing_debt=debt, cash_deficit=max(0, -cash))


def test_zero_delay_and_weekend_month_end(inputs):
    inputs['alternative']['delay'] = dict(installment=1, months=0, share_bps=3333)
    result = run_pair(VIEW, inputs)
    for row in result['scenarios'].values():
        ledger(row, BASE_RECEIPTS)
        assert row['first_shortfall_month'] == '2025-12'
        assert row['in_horizon_krw'] == 584_993_500_000
        assert row['deferred_krw'] == 0
    assert result['metrics']['maximum_cash_deficit']['delta'] == 0
    assert [(row['published_date'], row['banking_date']) for row in result['source']['installments'][:3]] == [
        ('2025-11-30', '2025-12-01'), ('2026-05-31', '2026-06-01'), ('2026-10-31', '2026-11-02')]
    assert result['scope'] == 'scenario_only'


def test_partial_delay_whole_won_and_shortfall(inputs):
    inputs['funding']['construction_payments'] = {'2025-12': 100_000_000_000}
    inputs['alternative']['delay'] = dict(installment=1, months=3, share_bps=3333)
    result = run_pair(VIEW, inputs)
    expected = dict(BASE_RECEIPTS, **{'2025-12': 39_001_516_645, '2026-03': 19_497_833_355})
    ledger(result['scenarios']['alternative'], expected, costs={'2025-12': 100_000_000_000})
    assert result['scenarios']['baseline']['first_shortfall_month'] is None
    assert result['scenarios']['alternative']['first_shortfall_month'] == '2025-12'
    assert result['metrics']['maximum_cash_deficit']['delta'] == 2_499_133_355
    assert result['scenarios']['alternative']['in_horizon_krw'] == 584_993_500_000


@pytest.mark.parametrize('side', ['baseline', 'alternative'])
@pytest.mark.parametrize('balance_month', ['2025-05', '2027-12'])
def test_normal_balance_cannot_precede_installments(inputs, side, balance_month):
    inputs[side]['balance_month'] = balance_month
    with pytest.raises(ValueError, match=f'^sales_timing_balance_before_normal_payments_{side}$'):
        run_pair(VIEW, inputs)


def test_late_cohort_second_deposit_sets_earliest_balance_month(inputs):
    alternative = inputs['alternative']
    alternative.update(contracts={'2025-05': 575, '2028-07': 1},
                       catch_up='contract_month', balance_month='2028-07')
    with pytest.raises(ValueError, match='^sales_timing_balance_before_normal_payments_alternative$'):
        run_pair(VIEW, inputs)
    alternative['balance_month'] = '2028-08'
    result = run_pair(VIEW, inputs)['scenarios']['alternative']
    assert result['contracted_krw'] == result['in_horizon_krw'] == 584_993_500_000


@pytest.mark.parametrize(('months', 'target', 'deferred'), [
    (2, '2028-03', 0),
    (8, '2028-09', 29_249_675_000),
])
def test_stress_can_collect_after_valid_same_month_balance(inputs, months, target, deferred):
    inputs['alternative'].update(balance_month='2028-01',
                                delay=dict(installment=6, months=months, share_bps=5000))
    result = run_pair(VIEW, inputs)['scenarios']['alternative']
    expected = dict(BASE_RECEIPTS)
    del expected['2028-08']
    expected['2028-01'] = 204_747_725_000  # 30% balance plus 5% remaining installment
    if not deferred:
        expected[target] = 29_249_675_000
    ledger(result, expected)
    assert result['installment_months'][5] == {'2028-01': 29_249_675_000, target: 29_249_675_000}
    assert result['deferred_by_month'] == ({target: deferred} if deferred else {})
    assert result['delay_beyond_horizon_krw'] == deferred
    assert result['in_horizon_krw'] + result['deferred_krw'] == 584_993_500_000


def test_contract_pace_only_and_explicit_catch_up(inputs):
    inputs['alternative']['contracts'] = {'2025-05': 288, '2026-01': 288}
    with pytest.raises(ValueError, match='sales_timing_catch_up_required'):
        run_pair(VIEW, inputs)
    inputs['alternative']['catch_up'] = 'contract_month'
    result = run_pair(VIEW, inputs)
    expected = dict(BASE_RECEIPTS, **{
        '2025-05': 2_880_000_000, '2025-06': 26_369_675_000, '2025-12': 29_249_675_000,
        '2026-01': 32_129_675_000, '2026-02': 26_369_675_000,
    })
    ledger(result['scenarios']['alternative'], expected)
    assert result['metrics']['maximum_cash_deficit']['delta'] == 58_499_350_000
    assert result['scenarios']['alternative']['contracted_units'] == 576


def test_horizon_overflow_and_fixed_loan(inputs):
    inputs['alternative']['delay'] = dict(installment=6, months=8, share_bps=5000)
    inputs['funding']['loan'] = dict(amount=12_000, draw_month='2025-12', repay_month='2026-02')
    inputs['funding']['annual_rate_bps'] = 1200
    result = run_pair(VIEW, inputs)
    expected = dict(BASE_RECEIPTS, **{'2028-01': 29_249_675_000})
    ledger(result['scenarios']['alternative'], expected, draws={'2025-12': 12_000},
           repayments={'2026-02': 12_000}, interest={'2026-01': 120, '2026-02': 120})
    remaining = result['scenarios']['alternative']
    assert remaining['deferred_by_month'] == {'2028-09': 29_249_675_000}
    assert remaining['delay_beyond_horizon_krw'] == 29_249_675_000
    assert remaining['in_horizon_krw'] + remaining['deferred_krw'] == 584_993_500_000
    assert result['metrics']['interest_paid'] == dict(baseline=240, alternative=240, delta=0, reason=None)
    assert result['metrics']['peak_debt_before_repayment']['baseline'] == 12_000
    assert result['metrics']['debt_draw']['baseline'] == 12_000


def test_partial_contract_cohort_rounding_and_unsold_inventory(inputs):
    inputs['alternative']['contracts'] = {'2025-05': 1, '2025-06': 1}
    result = run_pair(VIEW, inputs)['scenarios']['alternative']
    assert result['contracted_krw'] == 2_031_227_431
    assert result['remaining_units'] == 574
    assert result['in_horizon_krw'] == 2_031_227_431
    assert result['deferred_krw'] == 0


@pytest.mark.parametrize(('patch', 'code'), [
    ({'contracts': {'2025-05': 575, '2025-06': 2}}, 'supply_exceeded'),
    ({'contracts': {'2025-05': True}}, 'invalid_contracts'),
    ({'contracts': {'2025-05': -1}}, 'invalid_contracts'),
    ({'contracts': {'2025-04': 1}}, 'month_out_of_range'),
    ({'delay': {'installment': 7, 'months': 1, 'share_bps': 1}}, 'invalid_delay'),
    ({'delay': {'installment': 6, 'months': -1, 'share_bps': 1}}, 'invalid_delay'),
    ({'delay': {'installment': 1, 'months': 1, 'share_bps': 10001}}, 'invalid_delay'),
    ({'deposit_second_month_offset': None}, 'deposit_assumption_required'),
])
def test_invalid_scenario(inputs, patch, code):
    inputs['alternative'].update(patch)
    with pytest.raises(ValueError, match='sales_timing_' + code):
        run_pair(VIEW, inputs)


def test_ineligible_site_or_funding(inputs):
    with pytest.raises(ValueError, match='source_unavailable'):
        run_pair(dict(VIEW, mode='mock'), inputs)
    inputs['funding']['loan'] = {'amount': 1, 'draw_month': '2025-06', 'repay_month': '2025-05'}
    with pytest.raises(ValueError, match='invalid_loan'):
        run_pair(VIEW, inputs)


def test_request_uses_selected_session_snapshot_and_rejects_stale_event(inputs):
    import json
    from email.message import Message
    from io import BytesIO
    from types import SimpleNamespace

    from services.review_ui.selection import build_selected, select_source
    from services.review_ui.server import Handler
    from services.review_ui.sources import inspect

    catalog = inspect('recorded')['response']
    source, _ = select_source(dict(source_case='recorded', source_snapshot=catalog['snapshot_id'],
                                   site_id=SITE, use_fallback=False, confirm_assumptions=True))
    handler = Handler.__new__(Handler)
    handler.server = SimpleNamespace(server_port=8767)
    handler.connection = SimpleNamespace(settimeout=lambda timeout: None)
    session = handler.store().create(build=lambda: build_selected(source))
    handler.path = '/api/x1/sessions/' + session['session_id'] + '/sales-timing'
    responses = []
    handler.respond = lambda status, response: responses.append((status, response))

    def post(event):
        raw = json.dumps(dict(event_version=event, inputs=inputs)).encode()
        handler.headers = Message()
        handler.headers['Content-Type'] = 'application/json'
        handler.headers['Content-Length'] = str(len(raw))
        handler.rfile = BytesIO(raw)
        handler.do_POST()
        return responses[-1]

    status, result = post(0)
    assert status == 200
    assert result['source_snapshot'] == catalog['snapshot_id']
    assert result['session_id'] == session['session_id']
    assert result['inputs'] == inputs
    for side in ('baseline', 'alternative'):
        inputs[side]['balance_month'] = '2025-05'
        assert post(0) == (422, {'error': f'sales_timing_balance_before_normal_payments_{side}'})
        inputs[side]['balance_month'] = '2028-08'
    assert post(0)[0] == 200
    view = session['view']
    handler.store().command(session['session_id'], dict(operation='edit', operation_id='edit',
        revision=view['revision'], request=view['request']))
    assert post(0) == (409, {'error': 'sales_timing_session_changed'})
