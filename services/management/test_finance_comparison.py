from copy import deepcopy

import pytest

from .repository import MemoryRepository
from .service import ManagementService
from .test_service import MODEL_VERSION, ledger
from .test_store import registration


@pytest.fixture
def finance_project():
    service = ManagementService(MemoryRepository())
    request = ledger()
    reg = registration()
    reg.update(site={'id': 'synthetic'}, plan_ref='AB', scenario_ref='DEV1-synthetic-benchmark',
               source_snapshot={'source_version': 'synthetic-AB-v1'}, baseline={'finance_input': request})
    project, _ = service.register(reg)
    pid = project['id']
    calculation = service.calculate(pid, dict(
        baseline_version=1, forecast_version=1, model=MODEL_VERSION, input=request,
    ))
    return service, pid, request, calculation


def test_projects_saved_finance_metrics_and_historical_boundary(finance_project):
    service, pid, request, baseline = finance_project
    current_input = deepcopy(request)
    current_input['finance']['schedule'][0]['fees_paid']['value'] = 33
    service.revise(pid, dict(expected_version=1, snapshot={'finance_input': current_input}, reason='fees'))
    stale = service.financial_comparison(pid)['finance']
    assert stale['baseline']['binding']['calculation_id'] == baseline['id']
    assert stale['current']['status'] == 'stale'
    assert stale['current']['periods']['value'] is None
    assert stale['project_profit_delta']['value'] is None

    current = service.calculate(pid, dict(
        baseline_version=1, forecast_version=2, model=MODEL_VERSION, input=current_input,
    ))
    finance = service.financial_comparison(pid)['finance']
    base = finance['baseline']
    latest = finance['current']
    assert latest['binding']['calculation_id'] == current['id']
    assert latest['binding']['input_hash'] != base['binding']['input_hash']
    # Revenue 1350 - non-finance cost 780 - fees 3 - interest (3 + 2).
    assert base['project_profit']['value'] == 562
    assert base['first_shortfall_month']['reason'] == 'no_shortfall'
    assert base['first_shortfall_amount']['value'] == 0
    # Thirty additional fees lower both profit and each closing cash balance by 30.
    assert latest['project_profit']['value'] == 532
    assert finance['project_profit_delta']['value'] == -30
    assert latest['first_shortfall_month']['value'] == '2026-11'
    assert latest['first_shortfall_amount']['value'] == 3
    assert latest['peak_borrowing_balance']['value'] == 300
    # Month-end cash: 10+110-490+100+300-33 = -3;
    # -3+390-145-100-3 = 139; 139+770-145-200-2-400 = 162.
    columns = (
        'month', 'opening_cash', 'opening_debt', 'receipts', 'payments',
        'equity_injection', 'equity_distribution', 'debt_draw', 'principal_repayment',
        'interest_paid', 'fees_paid', 'closing_cash', 'closing_debt', 'cash_deficit',
    )
    assert [tuple(row[key] for key in columns) for row in latest['periods']['value']] == [
        ('2026-11', 10, 0, 110, 490, 100, 0, 300, 0, 0, 33, -3, 300, 3),
        ('2026-12', -3, 300, 390, 145, 0, 0, 0, 100, 3, 0, 139, 200, 0),
        ('2027-01', 139, 200, 770, 145, 0, 400, 0, 200, 2, 0, 162, 0, 0),
    ]
    assert [tuple(row[key] for key in columns) for row in base['periods']['value']] == [
        ('2026-11', 10, 0, 110, 490, 100, 0, 300, 0, 0, 3, 27, 300, 0),
        ('2026-12', 27, 300, 390, 145, 0, 0, 0, 100, 3, 0, 169, 200, 0),
        ('2027-01', 169, 200, 770, 145, 0, 400, 0, 200, 2, 0, 192, 0, 0),
    ]
    assert all(item['status'] == 'unsupported' and item['value'] is None and item['reason']
               for item in finance['unsupported'].values())
    assert service.calculation(pid, baseline['id'], historical=True)['result'] == baseline['result']


def test_matching_blocked_calculation_does_not_fall_back_to_old_values(finance_project):
    service, pid, request, _ = finance_project
    blocked = deepcopy(request)
    blocked['finance']['opening_cash'] = None
    service.revise(pid, dict(expected_version=1, snapshot={'finance_input': blocked}, reason='missing'))
    service.calculate(pid, dict(
        baseline_version=1, forecast_version=2, model=MODEL_VERSION, input=blocked,
    ))
    current = service.financial_comparison(pid)['finance']['current']
    assert current['status'] == 'not_calculated'
    assert current['missing_inputs']
    assert current['project_profit']['value'] is None
    assert current['first_shortfall_amount']['value'] is None
    assert current['periods']['value'] is None


def test_month_end_and_pre_repayment_peaks_are_separate_metrics(finance_project):
    """#298: a same-month draw and repayment separates the two peak definitions."""
    service, pid, request, _ = finance_project
    current_input = deepcopy(request)
    december = current_input['finance']['schedule'][1]
    december['debt_draw']['value'] = 100
    december['principal_repayment']['value'] = 200
    service.revise(pid, dict(expected_version=1, snapshot={'finance_input': current_input}, reason='draw and repay'))
    service.calculate(pid, dict(baseline_version=1, forecast_version=2, model=MODEL_VERSION, input=current_input))
    finance = service.financial_comparison(pid)['finance']
    base, latest = finance['baseline'], finance['current']
    # Month-end debt 300 / 300+100-200=200 / 200-200=0 -> max 300.
    assert latest['peak_borrowing_balance']['value'] == 300
    assert latest['peak_borrowing_balance']['definition'] == 'maximum_month_end_closing_debt'
    # Before repayment 0+300 / 300+100 / 200+0 -> max 400.
    assert latest['peak_debt_before_repayment'] == dict(
        status='confirmed', value=400, reason=None, unit='KRW',
        definition='maximum_opening_debt_plus_draw_before_repayment')
    # Baseline schedule draws 300 once and only repays later: both definitions give 300.
    assert base['peak_borrowing_balance']['value'] == base['peak_debt_before_repayment']['value'] == 300
    # The extra 100 draw is repaid in the same month: interest and cash are unchanged.
    assert latest['project_profit']['value'] == base['project_profit']['value'] == 562


def test_loan_limit_violation_keeps_scoped_revenue_and_cost(finance_project):
    """#296: Management passes the X1 independent totals of a limit breach unchanged."""
    service, pid, request, _ = finance_project
    breach = deepcopy(request)
    breach['finance']['loan']['limit']['value'] = 200
    service.revise(pid, dict(expected_version=1, snapshot={'finance_input': breach}, reason='limit'))
    service.calculate(pid, dict(baseline_version=1, forecast_version=2, model=MODEL_VERSION, input=breach))
    current = service.financial_comparison(pid)['finance']['current']
    assert current['status'] == 'not_calculated' and current['reason'] == 'loan_limit_exceeded'
    assert current['project_profit']['value'] is None
    # Revenue 1350, cost before finance 780, margin 570 (see the baseline test arithmetic).
    assert {k: current['scoped_metrics'][k] for k in ('revenue', 'cost_before_finance', 'scoped_margin_before_finance')} == {
        'revenue': 1350, 'cost_before_finance': 780, 'scoped_margin_before_finance': 570}
    # #295: the scoped pre-repayment peak fills its own cell (same definition), not 미산정.
    # Schedule draws 300 in the first month: max(0+300, 300+0, 200+0) = 300, above the 200 limit.
    assert current['scoped_metrics']['peak_debt_before_repayment'] == 300
    assert current['peak_debt_before_repayment'] == dict(
        status='confirmed', value=300, reason=None, unit='KRW',
        definition='maximum_opening_debt_plus_draw_before_repayment')
    # The month-end peak and the other cells stay not calculated.
    for name in ('peak_borrowing_balance', 'first_shortfall_amount', 'periods'):
        assert current[name]['status'] == 'not_calculated' and current[name]['value'] is None
