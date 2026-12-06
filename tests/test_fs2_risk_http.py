"""Exercise the Review transport against the shipped offline RS1/DEV1 fixture."""
from copy import deepcopy

import pytest

from tests.test_bf1_rebinding import call, command, server, session_path


@pytest.mark.parametrize('axis, values, profit, deficit, month', [
    ('sale_price', [9, 10, 9], 312, 193, '2026-11'),
    ('construction_cost', ['0.03', '0.020', '0.030'], 122, 328, '2026-11'),
])
def test_independent_transport_replay_and_stale(server, axis, values, profit, deficit, month):
    session = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201)
    path = session_path(session) + '/risk/'
    assert call(server, path + 'baseline', status=409) == 'risk_baseline_not_calculable'
    session = command(server, session, 'calculate')
    baseline = call(server, path + 'baseline')
    request = dict(baseline=baseline, operation_id='one', variable=axis, values=values,
                   goal={'metric': 'scoped_margin_after_finance', 'target': 500})
    ref = dict(baseline=baseline, operation_id='one')
    group = call(server, path + 'run', request)
    assert group == call(server, path + 'run', request) == call(server, path + 'result', ref)
    assert group['scope'] == 'scenario_only' and group['baseline'] == baseline
    assert group['baseline']['run']['source_mode'] == 'mock'
    point, zero, duplicate = group['points']
    assert [item['value'] for item in group['points']] == values
    assert point['metrics']['scoped_margin_after_finance']['alternative'] == profit
    assert point['metrics']['maximum_cash_deficit']['alternative'] == deficit
    assert point['metrics']['first_shortfall_month']['alternative'] == month
    assert zero['metrics']['scoped_margin_after_finance']['delta'] == zero['metrics']['maximum_cash_deficit']['delta'] == 0
    assert len({zero['run_id'], point['run_id'], baseline['run_id']}) == 3
    assert duplicate['reason'] == 'duplicate_point' and duplicate['metrics'] is None
    assert group['boundary_candidate'] is None
    assert call(server, path + 'run', dict(request, values=values[:1]), status=409) == 'operation_id_conflict'
    assert call(server, path + 'run', dict(request, second_variable='interest_rate'), status=400) == 'invalid_risk_request'
    interest_group = call(server, path + 'run', dict(
        baseline=baseline, operation_id='interest-unsupported', variable='interest_rate', values=[1200, 2400],
        goal={'metric': 'scoped_margin_after_finance', 'target': 500},
    ))
    assert [p['reason'] for p in interest_group['points']] == [
        'interest_rate_not_used_by_current_mode', 'interest_rate_not_used_by_current_mode',
    ]
    for section, field in [('binding', 'site_id'), ('binding', 'plan_id'),
                           ('comparison_basis', 'periods'), ('comparison_basis', 'scope_note')]:
        wrong = deepcopy(ref)
        wrong['baseline']['run'][section][field] = 'other'
        assert call(server, path + 'result', wrong, status=409) == 'risk_baseline_changed'
    wrong = deepcopy(ref)
    wrong['baseline']['run']['source_snapshot'] = 'other'
    assert call(server, path + 'result', wrong, status=409) == 'risk_baseline_changed'
    other = call(server, '/api/x1/sessions', {'case':'synthetic'}, status=201)
    assert call(server, session_path(other) + '/risk/result', ref, status=400) == 'invalid_risk_request'
    assert call(server, session_path(session))['view'] == session['view']
    edited = command(server, session, 'edit', request=session['view']['request'])
    assert call(server, path + 'result', ref, status=409) == 'risk_baseline_changed'
    command(server, edited, 'undo')
    assert call(server, path + 'result', ref, status=409) == 'risk_baseline_changed'
    call(server, session_path(session), method='DELETE')
    assert call(server, path + 'result', ref, status=404) == 'session_not_found'
