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


def test_analytical_compensation_respects_finance_scope_and_optimality_claim():
    store, envelope = _gocheok_session()
    base_rate = _baseline_rate(envelope)
    higher_rate = base_rate + 100000

    # 1. Finance-inclusive baseline + finance_scope='included' -> uses analytical compensate() as sufficient (not proven min).
    inc_intent = dict(
        path='diagnose',
        construction_rate_krw_m2=str(higher_rate),
        fixed=['development_scale', 'general_sale_units', 'schedule', 'finance_cost'],
        economic_search=dict(
            variables=dict(sale_price_change_bps={}),
            objective=dict(field='sale_price_change_bps', direction='min'),
            constraints=[
                dict(metric='association_burden_change', op='<=', value='0', finance_scope='included'),
            ],
        ),
    )
    res = e2.run_economic_search(store.reverse, envelope, 'op-e2-comp-inc', inc_intent)
    assert res['search_method'] == 'analytical_compensation'
    assert res['status'] == 'supported'
    assert res['search_completeness'] == 'complete'
    assert res['termination_reason'] == 'analytical_sufficient_compensation'
    assert res['counts']['evaluated'] == 1
    assert res['evidence']['finance_calls'] == 2
    assert res['selected_candidate'] is not None
    assert res['selected_candidate']['optimality_claim'] == 'sufficient_compensation_not_proven_minimum'
    assert Decimal(res['selected_candidate']['variable_values']['sale_price_change_bps']) > 0
    assert Decimal(res['selected_candidate']['constraint_results'][0]['actual']) <= 0

    # 2. Finance-inclusive baseline + finance_scope='excluded_not_zero' -> must NOT misuse finance-inclusive compensate().
    excl_intent = dict(
        path='diagnose',
        construction_rate_krw_m2=str(higher_rate),
        fixed=['development_scale', 'general_sale_units', 'schedule', 'finance_cost'],
        economic_search=dict(
            variables=dict(sale_price_change_bps={}),
            objective=dict(field='sale_price_change_bps', direction='min'),
            constraints=[
                dict(metric='association_burden_change', op='<=', value='0', finance_scope='excluded_not_zero'),
            ],
        ),
    )
    excl_res = e2.run_economic_search(store.reverse, envelope, 'op-e2-comp-excl', excl_intent)
    assert excl_res['search_method'] == 'bounded_exhaustive_grid'
    assert excl_res['status'] == 'supported'
    assert excl_res['selected_candidate'] is not None
    assert Decimal(excl_res['selected_candidate']['constraint_results'][0]['actual']) <= 0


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

    # C7: top-level construction cost cannot bypass fixed=['construction_cost'] or allowed_variables.
    with pytest.raises(SessionError) as err:
        e2.validate_economic_search(dict(
            path='diagnose',
            construction_rate_krw_m2='3100000',
            fixed=['construction_cost'],
            economic_search=dict(variables=dict(sale_price_change_bps={})),
        ))
    assert err.value.code == 'ax_search_variable_fixed_or_not_allowed'

    with pytest.raises(SessionError) as err:
        e2.validate_economic_search(dict(
            path='diagnose',
            construction_rate_krw_m2='3100000',
            allowed_variables=['sale_price'],
            economic_search=dict(variables=dict(sale_price_change_bps={})),
        ))
    assert err.value.code == 'ax_search_variable_fixed_or_not_allowed'

    # C7: top-level construction_total_krw on a rate-based baseline is blocked before execution.
    store, envelope = _gocheok_session()
    mismatch = e2.run_economic_search(store.reverse, envelope, 'op-e2-c7', dict(
        path='diagnose',
        construction_total_krw='400000000000',
        economic_search=dict(variables=dict(sale_price_change_bps=dict(values=['0', '500']))),
    ))
    assert mismatch['status'] == 'blocked'
    assert mismatch['termination_reason'] == 'construction_cost_basis_mismatch'


def test_c8_incomplete_search_due_to_failed_candidate_marks_selected_provisional(monkeypatch):
    store, envelope = _gocheok_session()
    base_rate = _baseline_rate(envelope)
    real_apply = e2._apply_candidate

    def fail_one(base_req, base_rev, assignment, fixed):
        if assignment.get('construction_rate_krw_m2') == base_rate + 200000:
            raise ValueError('simulated_candidate_failure')
        return real_apply(base_req, base_rev, assignment, fixed)

    monkeypatch.setattr(e2, '_apply_candidate', fail_one)
    res = e2.run_economic_search(store.reverse, envelope, 'op-e2-c8', dict(
        path='diagnose',
        economic_search=dict(
            variables=dict(
                construction_rate_krw_m2=dict(values=[str(base_rate), str(base_rate + 100000), str(base_rate + 200000)]),
            ),
            objective=dict(field='construction_cost', direction='max'),
        ),
    ))
    assert res['status'] == 'partial'
    assert res['search_completeness'] == 'incomplete'
    assert res['counts']['failed'] == 1
    assert res['counts']['feasible'] == 2
    assert res['selected_candidate'] is not None
    assert res['selected_candidate']['provisional'] is True
    assert all(c['provisional'] is True for c in res['feasible_candidates'])


def test_c6_explicit_e2_condition_bounds_and_boundaries():
    # 1. Sale-price percent upper limit: must match 500 bps, cannot exceed or use default policy.
    q_pct = dict(id='q1', conditions=['일반분양가 5% 이내 인상'])
    ok_intent = dict(path='diagnose', economic_search=dict(
        variables=dict(sale_price_change_bps=dict(lower='0', upper='500', step='100')),
    ))
    assert query._validate_route(dict(disposition='routable', intent=ok_intent, clarification=''),
                                 q_pct, q_pct['conditions'], q_pct['conditions'][0], set())['disposition'] == 'routable'

    for bad_spec in (dict(lower='0', upper='1000', step='100'), {}):
        bad_intent = dict(path='diagnose', economic_search=dict(variables=dict(sale_price_change_bps=bad_spec)))
        with pytest.raises(SessionError):
            query._validate_route(dict(disposition='routable', intent=bad_intent, clarification=''),
                                  q_pct, q_pct['conditions'], q_pct['conditions'][0], set())

    # 2. Interest-rate change must NOT be accepted as finance_cost_change_bps.
    q_rate = dict(id='q1', conditions=['금리 1% 인상'])
    bad_rate_intent = dict(path='diagnose', economic_search=dict(
        variables=dict(finance_cost_change_bps=dict(values=['100'])),
    ))
    with pytest.raises(SessionError):
        query._validate_route(dict(disposition='routable', intent=bad_rate_intent, clarification=''),
                              q_rate, q_rate['conditions'], q_rate['conditions'][0], set())

    # 3. Actual individual member contribution is rejected as unsupported.
    q_actual = dict(id='q1', conditions=['실제 조합원 개별 분담금 1억원 이하'])
    ab_intent = dict(path='diagnose', economic_search=dict(
        variables=dict(sale_price_change_bps={}),
        constraints=[dict(metric='association_burden_change', op='<=', value='100000000')],
    ))
    res_actual = query._validate_route(dict(disposition='routable', intent=ab_intent, clarification=''),
                                       q_actual, q_actual['conditions'], q_actual['conditions'][0], set())
    assert res_actual == dict(disposition='unsupported', reason='actual_member_contribution_not_supported')

    # 4. Schedule shift limit cannot exceed stated months.
    q_sched = dict(id='q1', conditions=['분양 일정 2개월 이내 조정'])
    ok_sched = dict(path='diagnose', economic_search=dict(variables=dict(sale_shift_months=dict(values=['-2', '0', '2']))))
    assert query._validate_route(dict(disposition='routable', intent=ok_sched, clarification=''),
                                 q_sched, q_sched['conditions'], q_sched['conditions'][0], set())['disposition'] == 'routable'
    bad_sched = dict(path='diagnose', economic_search=dict(variables=dict(sale_shift_months=dict(values=['-3', '0', '3']))))
    with pytest.raises(SessionError):
        query._validate_route(dict(disposition='routable', intent=bad_sched, clarification=''),
                              q_sched, q_sched['conditions'], q_sched['conditions'][0], set())

    # 5. Association burden "늘리지 않고" requires op='<=' and value='0'.
    q_ab = dict(id='q1', conditions=['조합 부담을 늘리지 않고'])
    bad_ab = dict(path='diagnose', economic_search=dict(
        variables=dict(sale_price_change_bps={}),
        constraints=[dict(metric='association_burden_change', op='<=', value='50000000')],
    ))
    with pytest.raises(SessionError):
        query._validate_route(dict(disposition='routable', intent=bad_ab, clarification=''),
                              q_ab, q_ab['conditions'], q_ab['conditions'][0], set())


def test_c9_coverage_ratio_goal_verification_handles_110_percent():
    q_cov = dict(id='q1', conditions=['공사비 충당률 110% 이상', '분양가와 공사비 조합'])
    ok_cov = dict(path='diagnose', economic_search=dict(
        variables=dict(construction_rate_krw_m2={}, sale_price_change_bps={}),
        constraints=[dict(metric='construction_cost_coverage_ratio', op='>=',
                          value=dict(numerator='11', denominator='10'))],
    ))
    assert query._validate_route(dict(disposition='routable', intent=ok_cov, clarification=''),
                                 q_cov, q_cov['conditions'], q_cov['conditions'][0], set())['disposition'] == 'routable'

    bad_cov = dict(path='diagnose', economic_search=dict(
        variables=dict(construction_rate_krw_m2={}, sale_price_change_bps={}),
        constraints=[dict(metric='construction_cost_coverage_ratio', op='>=',
                          value=dict(numerator='1', denominator='1'))],
    ))
    with pytest.raises(SessionError):
        query._validate_route(dict(disposition='routable', intent=bad_cov, clarification=''),
                              q_cov, q_cov['conditions'], q_cov['conditions'][0], set())


def test_c10_explicit_direction_exact_value_vs_permitted_range():
    def _route_es(quote, variables):
        intent = dict(path='diagnose', economic_search=dict(variables=variables))
        return query._validate_route(dict(disposition='routable', intent=intent, clarification=''),
                                     dict(id='q1', conditions=[quote]), [quote], quote, set())

    # 1. Sale-price percentages: exact +500 / -500 vs ranges 0..+500 / -500..0
    assert _route_es('Increase sale prices by 5%',
                     dict(sale_price_change_bps=dict(values=['500'])))['disposition'] == 'routable'
    for bad in (dict(lower='0', upper='500', step='100'), dict(lower='-500', upper='500', step='500'),
                dict(values=['-500']), {}):
        with pytest.raises(SessionError):
            _route_es('Increase sale prices by 5%', dict(sale_price_change_bps=bad))

    assert _route_es('Decrease sale prices by 5%',
                     dict(sale_price_change_bps=dict(values=['-500'])))['disposition'] == 'routable'
    for bad in (dict(values=['500']), dict(lower='-500', upper='0', step='100')):
        with pytest.raises(SessionError):
            _route_es('Decrease sale prices by 5%', dict(sale_price_change_bps=bad))

    assert _route_es('Increase sale prices by up to 5%',
                     dict(sale_price_change_bps=dict(lower='0', upper='500', step='100')))['disposition'] == 'routable'
    for bad in (dict(lower='-500', upper='500', step='100'), dict(lower='0', upper='1000', step='100')):
        with pytest.raises(SessionError):
            _route_es('Increase sale prices by up to 5%', dict(sale_price_change_bps=bad))

    assert _route_es('Decrease sale prices by up to 5%',
                     dict(sale_price_change_bps=dict(lower='-500', upper='0', step='100')))['disposition'] == 'routable'
    for bad in (dict(lower='-500', upper='500', step='100'), dict(lower='0', upper='500', step='100')):
        with pytest.raises(SessionError):
            _route_es('Decrease sale prices by up to 5%', dict(sale_price_change_bps=bad))

    # Financing-cost percentage follows the exact same semantics.
    assert _route_es('Decrease financing cost by 5%',
                     dict(finance_cost_change_bps=dict(values=['-500'])))['disposition'] == 'routable'
    with pytest.raises(SessionError):
        _route_es('Decrease financing cost by 5%',
                  dict(finance_cost_change_bps=dict(lower='-500', upper='0', step='100')))

    # 2. Schedule shifts: exact -2 / +2 vs ranges -2..0 / -2..+2
    assert _route_es('Advance the sale schedule by two months',
                     dict(sale_shift_months=dict(values=['-2'])))['disposition'] == 'routable'
    for bad in (dict(values=['-2', '-1', '0']), dict(values=['2']), dict(values=['-2', '2']), {}):
        with pytest.raises(SessionError):
            _route_es('Advance the sale schedule by two months', dict(sale_shift_months=bad))

    assert _route_es('Delay the sale schedule by two months',
                     dict(sale_shift_months=dict(values=['2'])))['disposition'] == 'routable'
    for bad in (dict(values=['0', '1', '2']), dict(values=['-2'])):
        with pytest.raises(SessionError):
            _route_es('Delay the sale schedule by two months', dict(sale_shift_months=bad))

    assert _route_es('Advance the sale schedule by up to two months',
                     dict(sale_shift_months=dict(values=['-2', '-1', '0'])))['disposition'] == 'routable'
    for bad in (dict(values=['-2', '0', '2']), dict(values=['0', '1', '2']), dict(values=['-3', '0'])):
        with pytest.raises(SessionError):
            _route_es('Advance the sale schedule by up to two months', dict(sale_shift_months=bad))

    assert _route_es('Adjust the schedule within two months',
                     dict(sale_shift_months=dict(values=['-2', '0', '2'])))['disposition'] == 'routable'
    with pytest.raises(SessionError):
        _route_es('Adjust the schedule within two months', dict(sale_shift_months=dict(values=['-3', '0', '3'])))

    # Construction duration shifts behave equivalently and reject mismatched variable.
    assert _route_es('공사기간 2개월 단축',
                     dict(construction_duration_shift_months=dict(values=['-2'])))['disposition'] == 'routable'
    with pytest.raises(SessionError):
        _route_es('공사기간 2개월 단축', dict(sale_shift_months=dict(values=['-2'])))

    # Unclear direction for single adjustment requests clarification via ambiguous disposition.
    amb = _route_es('일반분양가 5% 조정', dict(sale_price_change_bps=dict(values=['500'])))
    assert amb['disposition'] == 'ambiguous'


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
