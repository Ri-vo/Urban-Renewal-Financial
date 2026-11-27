from copy import deepcopy
from types import SimpleNamespace

import pytest

from .http import dispatch
from .repository import MemoryRepository
from .service import ManagementError, ManagementService
from .test_service import MODEL_VERSION, ledger, milestone
from .test_store import registration


def update(event, value, version):
    return dict(expected_version=version, event=event, date=value, reason='schedule revision')


@pytest.fixture
def project():
    service = ManagementService(MemoryRepository())
    item, _ = service.register(registration())
    return service, item['id']


@pytest.mark.parametrize(('draw_date', 'status', 'reason'), [
    ('2026-07-01', 'review_required', 'expected_draw_after_bridge_maturity'),
    ('2026-06-30', 'condition_not_met', 'expected_draw_on_bridge_maturity'),
    ('2026-06-29', 'condition_not_met', 'expected_draw_before_bridge_maturity'),
    (None, 'undetermined', 'first_pf_expected_draw_missing'),
])
def test_maturity_condition(project, draw_date, status, reason):
    service, pid = project
    original = service.pf_schedule(pid)
    assert original['reason'] == 'both_dates_missing'
    bridge = service.revise_pf_schedule(pid, update('bridge_maturity', '2026-06-30', 1))
    assert bridge['reason'] == 'first_pf_expected_draw_missing'
    result = service.revise_pf_schedule(pid, update('first_pf_expected_draw', draw_date, 2))
    assert result['bridge_maturity'] == '2026-06-30'
    assert result['first_pf_expected_draw'] == draw_date
    assert (result['status'], result['reason']) == (status, reason)
    assert service.pf_schedule(pid) == result
    cleared = service.revise_pf_schedule(pid, update('bridge_maturity', None, result['forecast_version']))
    assert cleared['first_pf_expected_draw'] == draw_date
    assert cleared['reason'] == ('bridge_maturity_missing' if draw_date else 'both_dates_missing')


def test_schedule_http_dispatch_preserves_other_schedules(project):
    service, pid = project
    first = service.milestone(pid, milestone('Construction', 1))['milestone']
    service.milestone(pid, milestone('Handover', 2, [first['id']]))
    before = service.get(pid)
    body = update('first_pf_expected_draw', '2026-07-01', 3)
    handler = SimpleNamespace(
        path=f'/api/management/projects/{pid}/pf-schedule',
        server=SimpleNamespace(management_service=service),
        check_origin=lambda: None, read_body=lambda: body,
        respond=lambda status, data: (status, data),
    )
    status, saved = dispatch(handler, 'POST')
    assert status == 200
    assert dispatch(handler, 'GET') == (200, saved)
    assert saved['status'] == 'undetermined'
    assert saved['forecast_version'] == 4
    assert saved['reason'] == 'bridge_maturity_missing'
    history = service.history(pid)
    assert history[-1]['id'] == saved['change_id']
    assert history[-1]['field'] == 'first_pf_expected_draw'
    assert history[-1]['impacts'] == []
    after = service.get(pid)
    for field in ('milestones', 'forecast', 'baselines'):
        assert after[field] == before[field]
    assert service.revise_pf_schedule(pid, {**body, 'expected_version': 4}) == saved
    assert service.history(pid) == history
    with pytest.raises(ManagementError, match='version_conflict') as conflict:
        service.revise_pf_schedule(pid, body)
    assert conflict.value.status == 409
    assert service.history(pid) == history


@pytest.mark.parametrize(('event', 'value', 'reason'), [
    ('other_event', '2026-06-30', 'invalid_input'),
    ('bridge_maturity', '2026-02-30', 'invalid_date'),
])
def test_invalid_pf_schedule_request_is_atomic(project, event, value, reason):
    service, pid = project
    before = service.pf_schedule(pid)
    history = service.history(pid)
    with pytest.raises(ManagementError, match=reason):
        service.revise_pf_schedule(pid, update(event, value, 1))
    assert service.pf_schedule(pid) == before
    assert service.history(pid) == history


def test_delay_assign_action_and_recalculate(monkeypatch):
    service = ManagementService(MemoryRepository())
    request = ledger()
    reg = registration()
    reg.update(site={'id': 'synthetic'}, plan_ref='AB', scenario_ref='DEV1-synthetic-benchmark',
               source_snapshot={'source_version': 'synthetic-AB-v1'}, baseline={'finance_input': request})
    project, _ = service.register(reg)
    pid = project['id']
    calculation = dict(baseline_version=1, forecast_version=1, model=MODEL_VERSION, input=request)
    previous = service.calculate(pid, calculation)
    service.revise_pf_schedule(pid, update('bridge_maturity', '2026-11-30', 1))
    delay = update('first_pf_expected_draw', '2026-12-01', 2)
    history = service.history(pid)
    save = service.record_risk

    def fail_after_recording(*args):
        save(*args)
        raise RuntimeError('simulated write failure')

    with monkeypatch.context() as scoped:
        scoped.setattr(service, 'record_risk', fail_after_recording)
        with pytest.raises(RuntimeError, match='simulated write failure'):
            service.revise_pf_schedule(pid, delay)
    assert service.get(pid)['forecast_version'] == 2
    assert service.pf_schedule(pid)['first_pf_expected_draw'] is None
    assert service.get(pid)['risks'] == {}
    assert service.history(pid) == history

    delayed = service.revise_pf_schedule(pid, delay)
    rid = delayed['risk_id']
    risk = service.get(pid)['risks'][rid]
    assert risk['change_id'] == delayed['change_id']
    assert service.history(pid)[-2]['impacts'] == [{'type': 'risk', 'id': rid}]
    assert service.revise_pf_schedule(pid, {**delay, 'expected_version': 3}) == delayed
    finance = service.financial_comparison(pid)['finance']
    assert finance['current']['status'] == 'stale'
    with pytest.raises(ManagementError, match='stale_result'):
        service.calculation(pid, previous['id'])

    action = {key: value for key, value in risk.items() if key not in ('id', 'created_at', 'updated_at')}
    action.update(expected_version=3, owner='Finance team', due_date='2026-11-29',
                  mitigation_action='Review bridge extension', action_status='in_progress', reason='assigned')
    assigned = service.risk(pid, action, rid)
    assert assigned['owner'] == 'Finance team'
    assert assigned['due_date'] == '2026-11-29'
    assert assigned['mitigation_action'] == 'Review bridge extension'
    assert service.history(pid)[-1]['entity'] == 'risk:' + rid
    for version, date, status in (
        (4, '2026-11-30', 'condition_not_met'), (5, '2026-12-02', 'review_required'),
    ):
        updated = service.revise_pf_schedule(pid, update('first_pf_expected_draw', date, version))
        assert (updated['status'], updated['risk_id']) == (status, rid)
        assert service.get(pid)['risks'] == {rid: assigned}
    revised_input = deepcopy(request)
    november, december, _ = revised_input['finance']['schedule']
    november['debt_draw']['value'] = 0
    december['debt_draw']['value'] = 300
    service.revise(pid, dict(expected_version=6, snapshot={'finance_input': revised_input}, reason='draw delayed'))
    refreshed = service.calculate(pid, {**calculation, 'forecast_version': 7, 'input': revised_input})
    assert service.financial_comparison(pid)['finance']['current']['binding']['calculation_id'] == refreshed['id']
    assert refreshed['result']['periods'][0]['cash_deficit'] == 273
    assert service.calculation(pid, previous['id'], historical=True) == previous


def test_delay_without_finance_input_is_uncomputed(project):
    service, pid = project
    service.revise_pf_schedule(pid, update('bridge_maturity', '2026-11-30', 1))
    result = service.revise_pf_schedule(pid, update('first_pf_expected_draw', '2026-12-01', 2))
    assert result['risk_id']
    current = service.financial_comparison(pid)['finance']['current']
    assert current['status'] == 'not_calculated'
    assert current['reason'] == 'finance_input_missing'
