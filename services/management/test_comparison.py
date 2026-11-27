from copy import deepcopy
from types import SimpleNamespace

import pytest

from .http import dispatch
from .repository import MemoryRepository
from .service import ManagementError, ManagementService
from .test_service import MODEL_VERSION, ledger
from .test_store import registration


BASIS = dict(scope_id='construction', unit='KRW', source_version='v1', snapshot_id='snapshot-1')


def planned(account, value, month='2026-06', basis=BASIS):
    return dict(month=month, account=account, value=value, comparison_basis=basis)


@pytest.fixture
def project():
    service = ManagementService(MemoryRepository())
    reg = registration()
    reg['source_snapshot'] = {key: BASIS[key] for key in ('source_version', 'snapshot_id')}
    reg['baseline']['monthly_ledger'] = [
        planned('receipts', 120), planned('payments', 70), planned('other', 25),
    ]
    item, _ = service.register(reg)
    return service, item['id']


def test_financial_comparison_http_projection(project):
    service, pid = project
    service.revise(pid, dict(expected_version=1, reason='revised', snapshot={'monthly_ledger': [
        planned('receipts', 135), planned('payments', 62), planned('receipts', 40, month='2026-07'),
    ]}))
    actual = service.actual(pid, dict(
        expected_version=2, month='2026-06', reason='posted', evidence='fixture:journal',
        values={'receipts': {'status': 'confirmed', 'value': 0},
                'payments': {'status': 'missing', 'value': None},
                'other': {'status': 'unsupported', 'value': None}},
        comparison_basis={'receipts': BASIS},
    ))
    handler = SimpleNamespace(
        path=f'/api/management/projects/{pid}/financial-comparison',
        server=SimpleNamespace(management_service=service),
        check_origin=lambda: None, respond=lambda status, data: (status, data),
    )
    status, result = dispatch(handler, 'GET')
    assert status == 200
    assert (result['project_id'], result['baseline_version'], result['forecast_version']) == (pid, 1, 3)
    other, payments, receipts, july = result['rows']
    assert receipts['actual']['value'] == 0
    assert receipts['actual']['evidence'] == 'fixture:journal'
    assert receipts['delta']['actual_minus_baseline']['value'] == -120
    assert receipts['delta']['forecast_minus_baseline']['value'] == 15
    assert payments['delta']['forecast_minus_baseline']['value'] == -8
    assert payments['actual']['reason'] == 'actual_not_entered'
    assert other['actual']['status'] == 'unsupported'
    assert july['month'] == '2026-07'
    assert july['delta']['forecast_minus_baseline']['reason'] == 'baseline_not_entered'
    assert result['finance']['actuals_integration']['reason'] == 'actuals_not_in_finance_model'
    assert service.get(pid)['actuals']['2026-06'] == actual
    assert service.get(pid)['forecast'] == {'monthly_ledger': [
        planned('receipts', 135), planned('payments', 62), planned('receipts', 40, month='2026-07'),
    ]}


def test_comparison_blocks_mismatched_sources_and_revisions(project):
    service, pid = project
    service.revise(pid, dict(expected_version=1, reason='revised', snapshot={
        'monthly_ledger': [planned('receipts', 135, basis={**BASIS, 'snapshot_id': 'other'})],
    }))
    service.actual(pid, dict(
        expected_version=2, month='2026-06', reason='posted',
        values={'receipts': {'status': 'confirmed', 'value': 10},
                'payments': {'status': 'confirmed', 'value': 3}},
        comparison_basis={'receipts': BASIS},
    ))
    def deltas():
        return {row['account']: row['delta'] for row in service.financial_comparison(pid)['rows']}

    assert deltas()['receipts']['forecast_minus_baseline']['reason'] == 'comparison_basis_mismatch'
    assert deltas()['payments']['actual_minus_baseline']['reason'] == 'comparison_basis_missing'
    service.revise(pid, dict(expected_version=1, reason='new baseline', snapshot={
        'monthly_ledger': [planned('receipts', 110)],
    }), baseline=True)
    assert deltas()['receipts']['actual_minus_baseline']['reason'] == 'baseline_version_mismatch'
    assert deltas()['receipts']['forecast_minus_baseline']['reason'] == 'baseline_version_mismatch'
    other, _ = service.register(registration('other'))
    assert service.financial_comparison(other['id'])['rows'] == []


@pytest.mark.parametrize('rows', [
    [planned('receipts', 1), planned('receipts', 2)],
    [planned('receipts', 1, month='2026-13')],
    [planned('receipts', 1, basis={**BASIS, 'unit': 'USD'})],
])
def test_invalid_ledger_rolls_back(project, rows):
    service, pid = project
    before = deepcopy(service.get(pid))
    history = service.history(pid)
    with pytest.raises(ManagementError, match='invalid_monthly_ledger'):
        service.revise(pid, dict(expected_version=1, reason='invalid', snapshot={'monthly_ledger': rows}))
    assert service.get(pid) == before
    assert service.history(pid) == history


def test_actuals_do_not_change_dev1_input_or_result():
    service = ManagementService(MemoryRepository())
    request = ledger()
    reg = registration()
    reg.update(
        site={'id': 'synthetic'}, plan_ref='AB', scenario_ref='DEV1-synthetic-benchmark',
        source_snapshot={'source_version': 'synthetic-AB-v1'},
    )
    item, _ = service.register(reg)
    pid = item['id']
    service.revise(pid, dict(expected_version=1, reason='fixture', snapshot={'finance_input': request}))
    calculation = dict(baseline_version=1, forecast_version=2, model=MODEL_VERSION, input=request)
    before = service.calculate(pid, calculation)
    service.actual(pid, dict(
        expected_version=2, month='2026-06', reason='posted',
        values={'receipts': {'status': 'confirmed', 'value': 777}},
    ))
    with pytest.raises(ManagementError, match='stale_result'):
        service.calculation(pid, before['id'])
    after = service.calculate(pid, {**calculation, 'forecast_version': 3})
    assert after['input'] == request
    assert after['result'] == before['result']
