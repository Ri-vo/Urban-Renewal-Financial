"""Targeted Extension AX E2 tests using existing deterministic X1 Finance fixtures."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction

import pytest

from services.ax import controller, economic_search as e2, query, review, workflow
from services.ax.standard_economics import scale_prices
from services.data_adapter.service import digest
from services.x1_consumer.session import binding, calculate
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.test_p33_product import fixture


def _gocheok_session():
    store = SessionStore(fixture)
    envelope = store.create('gocheok')
    return store, envelope


def _baseline_rate(envelope):
    return int(Decimal(envelope['view']['request']['scenario']['construction_rate_krw_m2']))


def test_combined_cost_and_proportional_price_matches_direct_x1_calculation():
    store, envelope = _gocheok_session()
    original_snapshot = deepcopy(envelope)
    base_rate = _baseline_rate(envelope)
    target_rate = base_rate + 100000
    intent = dict(
        path='diagnose',
        fixed=['development_scale', 'general_sale_units', 'schedule', 'finance_cost'],
        economic_search=dict(
            variables=dict(
                construction_rate_krw_m2=dict(lower=str(base_rate), upper=str(target_rate), step='100000'),
                sale_price_change_bps=dict(lower='0', upper='500', step='500'),
            ),
            constraints=[
                dict(metric='construction_cost_coverage_ratio', op='>=',
                     value=dict(numerator='1', denominator='1')),
            ],
            objective=dict(field='construction_cost', direction='max'),
        ),
    )
    res = e2.run_economic_search(store.reverse, envelope, 'op-e2-1', intent)
    assert res['status'] == 'supported'
    assert res['search_outcome'] == 'complete_feasible'
    assert res['search_completeness'] == 'complete'
    assert res['counts']['requested'] == 4
    assert res['counts']['evaluated'] == 4
    assert res['counts']['deduplicated'] >= 1  # baseline point reused from cache
    assert res['approval'] is None

    # Compare the (target_rate, +500 bps) candidate directly against X1 Finance calculate().
    direct_req = deepcopy(envelope['view']['request'])
    direct_req['scenario']['construction_rate_krw_m2'] = str(target_rate)
    direct_req['budget']['base_evidence']['construction'].update(
        status='assumed',
        note='AX E2 bounded economic search assumption; prior evidence is baseline context only.',
        source_ref=None,
    )
    if isinstance(direct_req.get('construction_benchmark'), dict):
        direct_req['construction_benchmark'].pop('cost', None)
    base_rev = int(envelope['view']['result']['economics']['revenue'])
    scale_prices(direct_req, Fraction(10500, 10000), base_rev)
    direct_result = calculate(direct_req, binding(direct_req))

    match = next(
        c for c in res['feasible_candidates']
        if c['variable_values'] == dict(construction_rate_krw_m2=str(target_rate), sale_price_change_bps='500')
    )
    assert match['candidate_input_hash'] == digest(direct_req)
    comp_by_metric = {row['metric']: row for row in match['comparison']}
    assert comp_by_metric['revenue']['alternative'] == str(direct_result['economics']['revenue'])
    assert comp_by_metric['cost_before_finance']['alternative'] == str(direct_result['economics']['cost_before_finance'])

    # Canonical session and approval registry remain untouched.
    assert store.get(envelope['session_id']) == original_snapshot
    assert not store.reverse.operations


def test_association_burden_constraint_and_objective_selection():
    store, envelope = _gocheok_session()
    base_rate = _baseline_rate(envelope)
    intent = dict(
        path='diagnose',
        fixed=['development_scale', 'general_sale_units', 'schedule', 'finance_cost'],
        economic_search=dict(
            variables=dict(
                construction_rate_krw_m2=dict(
                    lower=str(base_rate), upper=str(base_rate + 200000), step='100000'
                ),
                sale_price_change_bps=dict(lower='0', upper='1000', step='500'),
            ),
            objective=dict(field='construction_cost', direction='max'),
            constraints=[
                dict(metric='association_burden_change', op='<=', value='0',
                     finance_scope='excluded_not_zero'),
            ],
        ),
    )
    res = e2.run_economic_search(store.reverse, envelope, 'op-e2-2', intent)
    assert res['status'] == 'supported'
    assert res['search_outcome'] == 'complete_feasible'
    selected = res['selected_candidate']
    assert selected is not None
    # Selected candidate must satisfy association_burden_change <= 0.
    burden_check = selected['constraint_results'][0]
    assert burden_check['metric'] == 'association_burden_change'
    assert burden_check['status'] == 'met'
    assert Decimal(burden_check['actual']) <= 0
    # Objective maximizes construction_cost among feasible candidates.
    selected_cost = Decimal(selected['objective_value'])
    for cand in res['feasible_candidates']:
        assert Decimal(cand['objective_value']) <= selected_cost


def test_analytical_compensation_shortcut_reuses_standard_compensate():
    store, envelope = _gocheok_session()
    base_rate = _baseline_rate(envelope)
    higher_rate = base_rate + 100000
    intent = dict(
        path='diagnose',
        construction_rate_krw_m2=str(higher_rate),
        fixed=['development_scale', 'general_sale_units', 'schedule', 'finance_cost'],
        economic_search=dict(
            variables=dict(sale_price_change_bps={}),
            objective=dict(field='sale_price_change_bps', direction='min'),
            constraints=[
                dict(metric='association_burden_change', op='<=', value='0',
                     finance_scope='excluded_not_zero'),
            ],
        ),
    )
    res = e2.run_economic_search(store.reverse, envelope, 'op-e2-comp', intent)
    assert res['search_method'] == 'analytical_compensation'
    assert res['status'] == 'supported'
    assert res['search_completeness'] == 'complete'
    assert res['termination_reason'] == 'analytical_solution'
    assert res['counts']['evaluated'] == 2
    assert res['selected_candidate'] is not None
    assert Decimal(res['selected_candidate']['variable_values']['sale_price_change_bps']) > 0
    assert Decimal(res['selected_candidate']['constraint_results'][0]['actual']) <= 0


def _detached_baseline(view):
    class _Baseline:
        provenance = dict(origin='detached_report', reason=None)
        reference = dict(origin='detached_report')

        def __init__(self, v):
            self.view = v

        def check_binding(self, _store, _env):
            return None

    return _Baseline(view)


def test_unavailable_finance_scope_never_satisfies_included_burden_constraint():
    from services.review_ui.project_review import build_project
    from services.x1_consumer.pipeline import Pipeline

    store, envelope = _gocheok_session()
    base_rate = _baseline_rate(envelope)
    # Build a genuine contract-valid view with financing cost excluded (finance_scope == 'excluded_not_zero').
    req_no_fin = deepcopy(envelope['view']['request'])
    req_no_fin['finance']['cost_assumption'] = dict(mode='excluded')
    fork = build_project(envelope['view']['source'], req_no_fin)
    assert fork.accept(Pipeline.execute(fork.begin(), fork.screening_service))
    no_fin_view = fork.view()
    assert 'finance_cost' in (no_fin_view['result'].get('unavailable_metrics') or {})

    intent = dict(
        path='diagnose',
        fixed=['development_scale', 'general_sale_units', 'schedule', 'finance_cost'],
        economic_search=dict(
            variables=dict(
                construction_rate_krw_m2=dict(values=[str(base_rate), str(base_rate + 100000)]),
            ),
            constraints=[
                dict(metric='association_burden_change', op='<=', value='0', finance_scope='included'),
            ],
        ),
    )
    res = e2.run_economic_search(store.reverse, envelope, 'op-e2-unavail', intent,
                                 standard_baseline=_detached_baseline(no_fin_view))
    assert res['status'] == 'partial'
    assert res['search_outcome'] == 'incomplete_unavailable'
    assert res['counts']['feasible'] == 0
    assert res['counts']['infeasible'] == 0
    assert res['counts']['unavailable'] == 2
    assert res['selected_candidate'] is None


def test_complete_infeasibility_vs_budget_and_deadline_incompleteness():
    store, envelope = _gocheok_session()
    base_rate = _baseline_rate(envelope)

    # 1. Complete infeasibility: impossible coverage ratio >= 1000/1
    infeasible_intent = dict(
        path='diagnose',
        economic_search=dict(
            variables=dict(
                construction_rate_krw_m2=dict(values=[str(base_rate), str(base_rate + 100000)]),
            ),
            constraints=[
                dict(metric='construction_cost_coverage_ratio', op='>=',
                     value=dict(numerator='1000', denominator='1')),
            ],
        ),
    )
    infeas = e2.run_economic_search(store.reverse, envelope, 'op-e2-infeas', infeasible_intent)
    assert infeas['status'] == 'supported'
    assert infeas['search_outcome'] == 'complete_infeasible'
    assert infeas['search_completeness'] == 'complete'
    assert infeas['counts']['infeasible'] == 2
    assert infeas['counts']['unavailable'] == 0
    assert infeas['selected_candidate'] is None

    # 2. Budget exceeded: 9 x 9 = 81 > 64 -> must NOT silently shrink domain
    oversized_intent = dict(
        path='diagnose',
        economic_search=dict(
            variables=dict(
                construction_rate_krw_m2=dict(lower=str(base_rate), upper=str(base_rate + 800000), step='100000'),
                sale_price_change_bps=dict(lower='0', upper='800', step='100'),
            ),
        ),
    )
    over = e2.run_economic_search(store.reverse, envelope, 'op-e2-over', oversized_intent)
    assert over['status'] == 'blocked'
    assert over['search_outcome'] == 'incomplete_budget'
    assert over['search_completeness'] == 'not_executed'
    assert over['termination_reason'] == 'candidate_budget_exceeded'
    assert over['counts']['requested'] == 81
    assert over['counts']['evaluated'] == 0

    # 3. Deadline already expired -> early termination with provisional flag
    expired = e2.run_economic_search(store.reverse, envelope, 'op-e2-deadline', infeasible_intent, deadline=0.0)
    assert expired['status'] == 'partial'
    assert expired['search_outcome'] == 'incomplete_budget'
    assert expired['search_completeness'] == 'incomplete'
    assert expired['termination_reason'] == 'deadline_exceeded'
    # Verify slot was released after early termination.
    assert store.reverse.slots.acquire(blocking=False)
    store.reverse.slots.release()


def test_validation_guards_max_vars_fixed_conflicts_and_deferred_vars():
    # > 2 variables rejected
    with pytest.raises(SessionError) as err:
        e2.validate_economic_search(dict(
            path='diagnose',
            economic_search=dict(variables=dict(
                construction_rate_krw_m2={},
                sale_price_change_bps={},
                sale_shift_months={},
            )),
        ))
    assert err.value.code == 'ax_invalid_economic_search_variables'

    # Simultaneous unit rate and total construction cost rejected
    with pytest.raises(SessionError) as err:
        e2.validate_economic_search(dict(
            path='diagnose',
            economic_search=dict(variables=dict(
                construction_rate_krw_m2={},
                construction_total_krw={},
            )),
        ))
    assert err.value.code == 'ax_conflicting_construction_cost_variables'

    # Fixed variable conflict rejected
    with pytest.raises(SessionError) as err:
        e2.validate_economic_search(dict(
            path='diagnose',
            fixed=['sale_price'],
            economic_search=dict(variables=dict(sale_price_change_bps={})),
        ))
    assert err.value.code == 'ax_search_variable_fixed_or_not_allowed'

    # Unsupported / deferred variable rejected
    with pytest.raises(SessionError) as err:
        e2.validate_economic_search(dict(
            path='diagnose',
            economic_search=dict(variables=dict(total_units={})),
        ))
    assert err.value.code == 'ax_unsupported_economic_search_variable'

    # Combining legacy search_bounds with economic_search rejected
    with pytest.raises(SessionError) as err:
        e2.validate_economic_search(dict(
            path='diagnose',
            search_bounds=dict(construction_rate_krw_m2=dict(lower='1', upper='2', step='1')),
            economic_search=dict(variables=dict(sale_price_change_bps={})),
        ))
    assert err.value.code == 'ax_conflicting_economic_search'


def test_schedule_and_finance_cost_search_and_table_rendering():
    store, envelope = _gocheok_session()
    base_fin = int(envelope['view']['result']['economics']['finance_cost'])

    # Build a schedule-enabled view from gocheok's periods for schedule search verification.
    sched_view = deepcopy(envelope['view'])
    periods = sched_view['request']['scenario']['periods']
    sched_view['request']['project_schedule'] = dict(
        construction_start=periods[0],
        construction_end=periods[-1],
        sale_start=periods[1],
        payments=[
            dict(kind='deposit', month=periods[1], bps=5000),
            dict(kind='balance', month=periods[-2], bps=5000),
        ],
    )
    sched_view['result'] = calculate(sched_view['request'], binding(sched_view['request']))

    # Schedule search: minimize maximum_cash_deficit via sale_shift_months & construction_payment_pattern
    sched_intent = dict(
        path='diagnose',
        fixed=['construction_cost', 'sale_price'],
        economic_search=dict(
            variables=dict(
                sale_shift_months=dict(values=['-1', '0', '1']),
                construction_payment_pattern=dict(values=['uniform', 'mid_concentrated']),
            ),
            objective=dict(field='maximum_cash_deficit', direction='min'),
        ),
    )
    sched_res = e2.run_economic_search(store.reverse, envelope, 'op-e2-sched', sched_intent,
                                       standard_baseline=_detached_baseline(sched_view))
    assert sched_res['status'] == 'supported'
    assert sched_res['counts']['requested'] == 6
    assert sched_res['counts']['feasible'] == 6
    assert len(sched_res['feasible_candidates']) == e2.MAX_REPRESENTATIVES

    # Financing cost constraint search: finance_cost <= base_fin * 1.05
    fin_intent = dict(
        path='diagnose',
        economic_search=dict(
            variables=dict(
                finance_cost_change_bps=dict(values=['-500', '0', '1000']),
            ),
            constraints=[
                dict(metric='finance_cost', op='<=', value=str(int(base_fin * 1.05))),
            ],
        ),
    )
    fin_res = e2.run_economic_search(store.reverse, envelope, 'op-e2-fin', fin_intent)
    assert fin_res['status'] == 'supported'
    assert fin_res['counts']['feasible'] >= 1
    assert all(c['variable_values']['finance_cost_change_bps'] in ('-500', '0')
               for c in fin_res['feasible_candidates'])

    # Standalone task_tables rendering reuses comparison and association tables.
    tables = {t['id']: t for t in review.task_tables(dict(path='diagnose', result=sched_res))}
    assert {'economic_search_summary', 'economic_search_comparison',
            'economic_search_association', 'economic_search_candidates'} <= tables.keys()


def test_natural_language_routing_and_composite_execution(monkeypatch):
    store, envelope = _gocheok_session()
    base_rate = _baseline_rate(envelope)
    es_intent = dict(
        path='diagnose',
        fixed=['development_scale', 'general_sale_units'],
        economic_search=dict(
            variables=dict(
                construction_rate_krw_m2=dict(values=[str(base_rate), str(base_rate + 100000)]),
                sale_price_change_bps=dict(values=['0', '500']),
            ),
            objective=dict(field='construction_cost', direction='max'),
            constraints=[
                dict(metric='association_burden_change', op='<=', value='0',
                     finance_scope='excluded_not_zero'),
            ],
        ),
    )

    # 1. Verify simplified Query Module _validate_route accepts valid E2 conditions and rejects unsupported ones.
    q_ok = dict(
        id='q1',
        source_quotes=['조합 부담을 늘리지 않고 공사비와 일반분양가 조합을 탐색해 줘'],
        conditions=['조합 부담을 늘리지 않고', '공사비와 일반분양가 조합'],
    )
    routed = query._validate_route(dict(disposition='routable', intent=es_intent, clarification=''),
                                   q_ok, q_ok['conditions'], q_ok['source_quotes'][0], set())
    assert routed['disposition'] == 'routable'

    q_bad = dict(
        id='q1',
        source_quotes=['법인세율 25%로 조합 부담을 늘리지 않고 최대 공사비를 찾아 줘'],
        conditions=['법인세율 25%', '조합 부담을 늘리지 않고'],
    )
    rejected = query._validate_route(dict(disposition='routable', intent=es_intent, clarification=''),
                                     q_bad, q_bad['conditions'], q_bad['source_quotes'][0], set())
    assert rejected == dict(disposition='unsupported', reason='explicit_condition_binding_not_supported')

    # 2. Verify composite structured execution through controller + workflow.
    result = controller.execute_composite(
        store, envelope, 'op-comp-e2', '', workflow.execute_intent,
        structured=True,
        tasks=[dict(query='공사비·분양가 조합 탐색', depends_on=[], intent=es_intent)],
    )
    assert result['status'] == 'supported'
    assert result['alternative_context']['unresolved_change'] is None
    assert result['results'][0]['result']['operation'] == 'economic_search'
    assert result['results'][0]['result']['selected_candidate'] is not None
    assert any(t['id'] == 'economic_search_summary' for t in result['results'][0]['tables'])
