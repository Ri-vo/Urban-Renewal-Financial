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
    current_input['finance']['schedule'][0]['fees_paid']['value'] = 223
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
    # Baseline explicit schedule (no debt draw/equity injection): 10 + 100 - 290 - 3 = -183 in 2026-11.
    assert base['scoped_margin_after_finance']['value'] == 412
    assert base['first_shortfall_month']['value'] == '2026-11'
    assert base['first_shortfall_amount']['value'] == 183
    # Additional 220 fees lower both margin and each closing cash balance by 220.
    assert latest['scoped_margin_after_finance']['value'] == 192
    assert finance['project_profit_delta']['value'] == -220
    assert latest['first_shortfall_month']['value'] == '2026-11'
    assert latest['first_shortfall_amount']['value'] == 403
    assert 'peak_borrowing_balance' not in latest
    columns = (
        'month', 'opening_cash', 'receipts', 'payments',
        'interest_paid', 'fees_paid', 'closing_cash', 'cash_deficit',
    )
    assert [tuple(row[key] for key in columns) for row in latest['periods']['value']] == [
        ('2026-11', 10, 100, 290, 0, 223, -403, 403),
        ('2026-12', -403, 300, 145, 3, 0, -251, 251),
        ('2027-01', -251, 600, 145, 2, 0, 202, 0),
    ]
    assert [tuple(row[key] for key in columns) for row in base['periods']['value']] == [
        ('2026-11', 10, 100, 290, 0, 3, -183, 183),
        ('2026-12', -183, 300, 145, 3, 0, -31, 31),
        ('2027-01', -31, 600, 145, 2, 0, 422, 0),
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
    assert current['scoped_margin_after_finance']['value'] is None
    assert current['first_shortfall_amount']['value'] is None
    assert current['periods']['value'] is None


def test_opening_balance_rate_dependency_keeps_scoped_revenue_cost_and_shortfall(finance_project):
    """Management passes X1 scoped totals + pre-financing shortfall when opening_balance_rate blocks."""
    service, pid, request, _ = finance_project
    blocked = deepcopy(request)
    blocked['finance']['loan']['interest_mode'] = 'opening_balance_rate'
    for row in blocked['finance']['schedule']:
        row['interest_paid'] = None
    service.revise(pid, dict(expected_version=1, snapshot={'finance_input': blocked}, reason='rate dependency'))
    service.calculate(pid, dict(baseline_version=1, forecast_version=2, model=MODEL_VERSION, input=blocked))
    current = service.financial_comparison(pid)['finance']['current']
    assert current['status'] == 'not_calculated' and current['reason'] == 'financing_cost_requires_debt_schedule'
    assert current['scoped_margin_after_finance']['value'] is None
    assert {k: current['scoped_metrics'][k] for k in (
        'revenue', 'cost_before_finance', 'scoped_margin_before_finance', 'pre_financing_max_cash_shortfall'
    )} == {'revenue': 1000, 'cost_before_finance': 580, 'scoped_margin_before_finance': 420,
           'pre_financing_max_cash_shortfall': 190}
    for name in ('first_shortfall_amount', 'periods'):
        assert current[name]['status'] == 'not_calculated' and current[name]['value'] is None


def test_pre_simplification_cached_calculation_is_invalidated_as_stale(finance_project):
    service, pid, request, baseline = finance_project
    with service.repository.transaction() as state:
        calc = state['projects'][pid]['calculations'][baseline['id']]
        calc['result']['financing_sufficient'] = calc['result'].pop('no_modeled_cash_shortfall')
        calc['result']['closing_debt'] = 0
    finance = service.financial_comparison(pid)['finance']
    assert finance['current']['status'] == 'stale'
    assert finance['current']['reason'] == 'stale_pre_simplification_calculation'
    assert finance['current']['periods']['value'] is None
