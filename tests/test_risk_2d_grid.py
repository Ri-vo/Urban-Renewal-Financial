"""Targeted regression tests for 2D sensitivity analysis (sale price % x construction cost %)."""
from copy import deepcopy
from unittest.mock import patch

import pytest

from services.x1_consumer.api import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.test_bf1_rebinding import call, command, server, session_path


def _setup_store(factory=build_pipeline):
    store = SessionStore(factory)
    session = store.create()
    return store, session['session_id']


def _explicit_total_pipeline(case):
    p = build_pipeline(case, calculate=False)
    p.request['scenario']['construction_rate_krw_m2'] = None
    p.request['p33_construction_total'] = dict(
        value=580, unit='KRW', status='assumed', as_of='2026-11-05',
        note='Synthetic explicit construction total.',
    )
    p.accept(Pipeline.execute(p.begin(), p.screening_service))
    return p


def _multi_row_pipeline(case):
    p = build_pipeline(case, calculate=False)
    # Two eligible rows preserving floor-level price relationships:
    # 1F: 40 units * 1000 = 40,000; 2F: 60 units * 1100 = 66,000; total = 106,000.
    p.request['scenario']['price_rows'] = [
        {'row_id': 'S60-1F', 'type_id': 'S60', 'floor': '1층', 'units': 40, 'price_krw': 1000},
        {'row_id': 'S60-2F', 'type_id': 'S60', 'floor': '2층', 'units': 60, 'price_krw': 1100},
    ]
    p.accept(Pipeline.execute(p.begin(), p.screening_service))
    return p


def _partial_prefinancing_pipeline(case):
    p = build_pipeline(case, calculate=False)
    # Financing schedule unavailable, so only pre-financing revenue, cost, and scoped margin are calculated.
    p.request['finance']['loan']['interest_mode'] = 'opening_balance_rate'
    for row in p.request['finance']['schedule']:
        row['interest_paid'] = None
    p.accept(Pipeline.execute(p.begin(), p.screening_service))
    return p


def test_2d_grid_default_5x5_simultaneous_calculation_and_baseline_reuse():
    store, sid = _setup_store()
    before = store.get(sid)
    baseline = store.risk_baseline(sid)
    assert len(store._sessions) == 1

    sale_pcts = [10, 5, 0, -5, -10]
    cost_pcts = [-10, -5, 0, 5, 10]
    grid = store.run_risk_grid(baseline, 'grid-5x5', sale_pcts, cost_pcts)

    assert grid['state'] == 'finished'
    assert grid['scope'] == 'scenario_only'
    assert grid['sale_price_pcts'] == ['10', '5', '0', '-5', '-10']
    assert grid['construction_cost_pcts'] == ['-10', '-5', '0', '5', '10']
    assert len(grid['cells']) == 25
    assert all(cell['state'] == 'calculated' for cell in grid['cells'])
    assert isinstance(grid['elapsed_ms'], int) and grid['elapsed_ms'] >= 0

    # Original session unchanged and no persistent sessions proliferated.
    assert store.get(sid) == before
    assert len(store._sessions) == 1

    by_coord = {(c['sale_price_pct'], c['construction_cost_pct']): c for c in grid['cells']}

    # Baseline cell (0, 0) reuses baseline calculation with zero delta.
    center = by_coord[('0', '0')]
    assert center['is_baseline'] is True
    assert center['reused_baseline'] is True
    assert center['run']['binding'] == baseline['run']['binding']
    assert center['metrics']['scoped_margin_after_finance'] == dict(
        baseline=412, alternative=412, delta=0, reason=None
    )
    assert center['metrics']['maximum_cash_deficit'] == dict(
        baseline=183, alternative=183, delta=0, reason=None
    )

    # Simultaneous (-10% sale price, +10% construction cost):
    # Baseline: revenue 1000 (100 units * 10 KRW), direct cost 580 (0.02 * 29000 m2), finance 8 -> margin 412.
    # (-10%, +10%): revenue 900 (100 * 9), direct cost 638 (0.022 * 29000), finance 8 -> margin 254 (delta -158).
    worst = by_coord[('-10', '10')]
    assert worst['reused_baseline'] is False
    assert worst['applied_construction_value'] == '0.022'
    assert worst['applied_construction_unit'] == 'KRW/m2'
    assert worst['metrics']['revenue'] == dict(baseline=1000, alternative=900, delta=-100, reason=None)
    assert worst['metrics']['cost_before_finance'] == dict(baseline=580, alternative=638, delta=58, reason=None)
    assert worst['metrics']['scoped_margin_before_finance'] == dict(baseline=420, alternative=262, delta=-158, reason=None)
    assert worst['metrics']['scoped_margin_after_finance'] == dict(baseline=412, alternative=254, delta=-158, reason=None)
    # Verify cash deficit is genuinely calculated (not approximated by summing 1D deltas):
    # 1D (-10% sale) deficit delta = 193 - 183 = +10; 1D (+10% cost) deficit delta = 212 - 183 = +29.
    assert worst['metrics']['maximum_cash_deficit']['alternative'] == 222
    assert worst['metrics']['maximum_cash_deficit']['delta'] == 39

    # Best corner (+10% sale, -10% cost): revenue 1100, cost 522, finance 8 -> margin 570 (delta +158).
    best = by_coord[('10', '-10')]
    assert best['metrics']['revenue']['alternative'] == 1100
    assert best['metrics']['cost_before_finance']['alternative'] == 522
    assert best['metrics']['scoped_margin_after_finance']['alternative'] == 570

    # Idempotent retrieval via get_risk_grid and replay of run_risk_grid
    assert store.get_risk_grid(baseline, 'grid-5x5') == grid
    assert store.run_risk_grid(baseline, 'grid-5x5', sale_pcts, cost_pcts) == grid

    # Same operation_id with different axes raises 409 conflict.
    with pytest.raises(SessionError, match='operation_id_conflict'):
        store.run_risk_grid(baseline, 'grid-5x5', [5, 0, -5], [-5, 0, 5])


def test_2d_grid_explicit_construction_total_mode():
    store, sid = _setup_store(_explicit_total_pipeline)
    baseline = store.risk_baseline(sid)
    grid = store.run_risk_grid(baseline, 'grid-total', [10, 0, -10], [-10, 0, 10])

    assert grid['axes']['construction_cost'] == dict(
        mode='total', unit='KRW', baseline_value=580, available=True
    )
    by_coord = {(c['sale_price_pct'], c['construction_cost_pct']): c for c in grid['cells']}
    cell = by_coord[('-10', '10')]
    assert cell['state'] == 'calculated'
    assert cell['applied_construction_value'] == 638
    assert cell['applied_construction_unit'] == 'KRW'
    assert cell['metrics']['cost_before_finance']['alternative'] == 638
    assert cell['metrics']['scoped_margin_after_finance']['alternative'] == 254


def test_2d_grid_proportional_multi_row_sale_prices_and_unavailable_row_disclosure():
    from services.x1_consumer.risk import inspect_grid_axes

    store, sid = _setup_store(_multi_row_pipeline)
    baseline = store.risk_baseline(sid)
    grid = store.run_risk_grid(baseline, 'grid-multi', [10, 0, -10], [0, 10])

    assert grid['axes']['sale_price'] == dict(
        total_rows=2, eligible_rows=2, unavailable_rows=0, eligible_units=100, available=True
    )
    by_coord = {(c['sale_price_pct'], c['construction_cost_pct']): c for c in grid['cells']}
    # Baseline revenue = 40*1000 + 60*1100 = 106,000.
    # +10% proportional: 40*1100 + 60*1210 = 44,000 + 72,600 = 116,600 (+10,600).
    up = by_coord[('10', '0')]
    assert up['state'] == 'calculated'
    assert up['metrics']['revenue'] == dict(baseline=106000, alternative=116600, delta=10600, reason=None)
    # -10% proportional + 10% cost: revenue = 40*900 + 60*990 = 95,400, cost = 638.
    down = by_coord[('-10', '10')]
    assert down['state'] == 'calculated'
    assert down['metrics']['revenue']['alternative'] == 95400
    assert down['metrics']['cost_before_finance']['alternative'] == 638

    # Explicit disclosure when some price rows are missing price or units.
    partial_req = {
        'scenario': {
            'price_rows': [
                {'row_id': 'R1', 'units': 40, 'price_krw': 1000},
                {'row_id': 'R2', 'units': 10, 'price_krw': None},
                {'row_id': 'R3', 'units': None, 'price_krw': 2000},
            ],
            'construction_rate_krw_m2': '0.02',
        },
    }
    axes = inspect_grid_axes(partial_req)
    assert axes['sale_price'] == dict(
        total_rows=3, eligible_rows=1, unavailable_rows=2, eligible_units=40, available=True
    )


def test_2d_grid_supports_partial_prefinancing_without_financing_schedule():
    store, sid = _setup_store(_partial_prefinancing_pipeline)
    baseline = store.risk_baseline(sid)
    grid = store.run_risk_grid(baseline, 'grid-partial', [10, 0, -10], [-10, 0, 10])

    assert grid['state'] == 'finished'
    assert all(c['state'] == 'calculated' for c in grid['cells'])
    by_coord = {(c['sale_price_pct'], c['construction_cost_pct']): c for c in grid['cells']}
    cell = by_coord[('-10', '10')]
    # Pre-financing metrics are calculated; cash deficit is explicitly unavailable (not zero!).
    assert cell['metrics']['revenue'] == dict(baseline=1000, alternative=900, delta=-100, reason=None)
    assert cell['metrics']['cost_before_finance'] == dict(baseline=580, alternative=638, delta=58, reason=None)
    assert cell['metrics']['scoped_margin_before_finance'] == dict(baseline=420, alternative=262, delta=-158, reason=None)
    assert cell['metrics']['maximum_cash_deficit']['alternative'] is None
    assert cell['metrics']['maximum_cash_deficit']['reason'] is not None
    assert cell['metrics']['first_shortfall_status'] == dict(baseline='not_calculated', alternative='not_calculated')


def test_2d_grid_isolates_individual_cell_failures_and_enforces_limits():
    store, sid = _setup_store()
    baseline = store.risk_baseline(sid)

    # Grid size limits enforced.
    with pytest.raises(SessionError, match='invalid_risk_request'):
        store.run_risk_grid(baseline, 'too-wide', list(range(-20, 30, 5)), [0])  # 10 points > 9
    with pytest.raises(SessionError, match='invalid_risk_request'):
        store.run_risk_grid(baseline, 'too-many', [20, 15, 10, 5, 0, -5, -10, -15], [-15, -10, -5, 0, 5, 10, 15])  # 56 > 49
    with pytest.raises(SessionError, match='invalid_risk_request'):
        store.run_risk_grid(baseline, 'dupes', [5, 5], [0])

    # Individual cell failure does not discard successful cells.
    real_execute = Pipeline.execute
    calls = {'n': 0}

    def flaky_execute(ticket, screening_service):
        calls['n'] += 1
        if calls['n'] == 2:
            raise TimeoutError('simulated timeout')
        return real_execute(ticket, screening_service)

    with patch.object(Pipeline, 'execute', side_effect=flaky_execute):
        grid = store.run_risk_grid(baseline, 'flaky-grid', [10, 0, -10], [0, 10])

    states = [c['state'] for c in grid['cells']]
    assert states.count('calculated') == 5
    assert states.count('error') == 1
    failed = next(c for c in grid['cells'] if c['state'] == 'error')
    assert failed['reason'] == 'calculation_timeout'
    assert failed['metrics'] is None


def test_2d_grid_http_endpoint_roundtrip(server):
    session = call(server, '/api/x1/sessions', {'case': 'synthetic'}, status=201)
    session = command(server, session, 'calculate')
    path = session_path(session) + '/risk/'
    baseline = call(server, path + 'baseline')

    body = {
        'baseline': baseline,
        'operation_id': 'http-grid-1',
        'sale_price_pcts': [10, 0, -10],
        'construction_cost_pcts': [-10, 0, 10],
    }
    grid = call(server, path + 'grid/run', body)
    assert grid['state'] == 'finished'
    assert len(grid['cells']) == 9

    fetched = call(server, path + 'grid/result', {'baseline': baseline, 'operation_id': 'http-grid-1'})
    assert fetched == grid

    # Invalid extra key rejected
    assert call(server, path + 'grid/run', dict(body, extra=1), status=400) == 'invalid_risk_request'
    # Stale baseline rejected after edit
    edited_req = deepcopy(session['view']['request'])
    edited_req['scenario']['price_rows'][0]['price_krw'] = 11
    command(server, session, 'edit', request=edited_req)
    assert call(server, path + 'grid/result', {'baseline': baseline, 'operation_id': 'http-grid-1'}, status=409) == 'risk_baseline_changed'
