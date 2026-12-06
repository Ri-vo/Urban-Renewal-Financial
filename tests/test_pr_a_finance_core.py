from __future__ import annotations

from copy import deepcopy
from itertools import count

import pytest

from services.review_ui import construction_benchmarks, identification, project_review
from services.review_ui.selection import build_rebound
from services.source_geo.redevelopment_seed import CATALOG_EDITION, reviewed_seed
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import sync_construction_semantic_scope
from services.x1_consumer.sessions import SessionStore


SEED_NUMBERS = {
    'gocheok4': (806, '530900000056X73'),
    'sindang10': (1185, '140900000749O48'),
}

_OP_SEQ = count(1)


def _resolve_benchmark_cmd(current_envelope: dict, cmd_body: dict) -> dict:
    cmd_view = current_envelope['view']
    cmd_rec = construction_benchmarks.recommend_for_session(cmd_view)
    cmd_params = cmd_body.get('params') or {}
    return construction_benchmarks.build_cost_adoption_request(
        cmd_view['request'],
        cmd_rec,
        percentile=cmd_params.get('percentile', 'p50'),
    )


def _op(store: SessionStore, sid: str, view: dict, operation: str, **extra) -> dict:
    reply = store.command(
        sid,
        {
            'operation': operation,
            'operation_id': f'pr-a-op-{next(_OP_SEQ)}',
            'revision': view['revision'],
            **extra,
        },
        benchmark_resolver=_resolve_benchmark_cmd if operation == 'adopt_construction_benchmark' else None,
    )
    return reply['view']


def _edit_and_reattach_screening(store: SessionStore, sid: str, view: dict, new_req: dict) -> dict:
    s_input = deepcopy(view.get('screening_input'))
    s_rule = view.get('rule_id')
    s_mapping = deepcopy(view.get('screening_mapping'))
    edited = _op(store, sid, view, 'edit', request=new_req)
    if s_input is not None and s_rule is not None and s_mapping is not None:
        s_mapping['plan_version'] = edited['request']['plan']['version']
        edited = _op(
            store,
            sid,
            edited,
            'attach_screening',
            input=s_input,
            rule_id=s_rule,
            mapping=s_mapping,
        )
    return edited


def _build_real_selection(monkeypatch: pytest.MonkeyPatch, key: str) -> dict:
    number, official = SEED_NUMBERS[key]
    cid = f'{CATALOG_EDITION}:{number}'
    monkeypatch.setattr(
        identification,
        'project_relationships',
        lambda _: {'state': 'unavailable', 'catalog_edition': CATALOG_EDITION, 'relationships': []},
    )
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    row, site, source, request, spatial, finance = reviewed_seed(cid)

    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    catalog = {
        'raw_fields': row['raw_fields'],
        'reference_date': row['source_snapshot']['reference_date'],
        'url': row['source_snapshot']['url'],
    }
    fields = {
        'site': site,
        'source_version': source['source_version'],
        'request': request,
        'spatial': spatial,
        'finance': finance,
        'legal_notice_evidence': source.get('legal_notice_evidence'),
    }
    evidence = {
        'binding': {'official_project_id': official, 'site_id': site['site_id'], 'review_key': str(number)},
        'fields': fields,
        'observations': [],
        'notices': [],
    }
    monkeypatch.setattr('services.review_ui.project_review.project_evidence', lambda _: (catalog, evidence))

    source_reply, init_request = project_review.inspect_project(cid)
    store = SessionStore(factory=lambda case='synthetic': build_pipeline(case, calculate=False))
    created = store.create(build=lambda: project_review.build_project(source_reply['response'], init_request))
    return {
        'store': store,
        'session_id': created['session_id'],
        'view': created['view'],
        'source_response': source_reply['response'],
    }


def _new_synthetic_store(mutator=None) -> tuple[SessionStore, str, dict]:
    store = SessionStore(factory=lambda case='synthetic': build_pipeline(case, calculate=False))
    created = store.create('synthetic')
    sid = created['session_id']
    v0 = created['view']
    req = deepcopy(v0['request'])
    req['finance']['loan']['interest_mode'] = 'explicit_schedule'
    if mutator is not None:
        mutator(req)
    v1 = _edit_and_reattach_screening(store, sid, v0, req)
    return store, sid, v1


def test_1_gocheok4_selection_path_initializes_without_phantom_blockers(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _build_real_selection(monkeypatch, 'gocheok4')
    store: SessionStore = ctx['store']
    sid: str = ctx['session_id']
    initial_view = ctx['view']

    assert initial_view['request']['finance']['loan']['interest_mode'] == 'explicit_schedule'
    assert initial_view['calculation_status'] == 'not_yet_calculated'
    assert initial_view['finance_safety']['calculation_status'] == 'not_yet_calculated'

    calc_view = _op(store, sid, initial_view, 'calculate')
    assert calc_view['calculation_state'] == 'current'
    assert calc_view['calculation_status'] == 'partially_calculated'
    assert calc_view['finance_safety']['support'] == 'partial'
    assert calc_view['finance_safety']['calculation_status'] == 'partially_calculated'

    result = calc_view['result']
    assert result['status'] == 'blocked_missing_inputs'
    assert result.get('semantic_reason') != 'semantic_classification_required'
    assert result['scoped_metrics']['revenue'] == 584993500000
    unavailable = result.get('unavailable_metrics', {})
    assert 'cost_before_finance' in unavailable
    assert 'scenario.construction_rate_krw_m2' in unavailable['cost_before_finance']['missing_inputs']

    fin_rows = initial_view['source']['project_review']['finance']
    rate_row = next(item for item in fin_rows if item.get('unit') == '원/평')
    assert str(rate_row['value']) == '7130000'
    assert initial_view['request']['plan']['areas']['observed_total_gfa_m2'] == '147240.4031'


def test_2_and_3_manual_vs_adopted_construction_cost_and_benchmark_consistency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _build_real_selection(monkeypatch, 'gocheok4')
    store: SessionStore = ctx['store']
    sid: str = ctx['session_id']
    v0 = ctx['view']
    base_req = deepcopy(v0['request'])

    # Path A: Gocheok 4 713만원/평 변경 단가 근거 채택 -> 원/㎡ 환산 (round(7130000 * 121 / 400) = 2156825)
    converted_rate = str(round(7130000 * 121 / 400))
    assert converted_rate == '2156825'

    adopted_req = deepcopy(base_req)
    adopted_req['scenario']['construction_rate_krw_m2'] = converted_rate
    adopted_req.pop('p33_construction_total', None)
    adopted_req['plan']['construction_basis'] = 'total_gfa_m2'
    adopted_req['plan']['construction_basis_area_m2'] = None
    adopted_req['budget']['base_evidence']['construction'] = {
        'status': 'assumed',
        'vat_basis': 'excluded',
        'source_ref': 'redevelopment://gocheok4/amendment',
        'as_of': '2024-02-23',
        'note': 'assumed_from_amendment_rate: 7130000 원/평 -> 2156825 원/㎡',
    }
    sync_construction_semantic_scope(
        adopted_req,
        includes_finance=False,
        preserve_includes_finance=False,
        evidence_ref='redevelopment://gocheok4/amendment',
    )

    v_a = _edit_and_reattach_screening(store, sid, v0, adopted_req)
    v_a = _op(store, sid, v_a, 'calculate')
    res_a = v_a['result']

    # Path B: 동일 수치 직접 입력 (semantic_scope 사전 미존재 상태)
    manual_req = deepcopy(base_req)
    manual_req['scenario']['construction_rate_krw_m2'] = converted_rate
    manual_req.pop('p33_construction_total', None)
    manual_req['plan']['construction_basis'] = 'total_gfa_m2'
    manual_req['plan']['construction_basis_area_m2'] = None
    manual_req['budget']['base_evidence']['construction'] = {
        'status': 'assumed',
        'vat_basis': 'excluded',
        'source_ref': 'user-confirmed-construction',
        'as_of': '2026-12-06',
        'note': 'explicit_user_entry',
    }
    sync_construction_semantic_scope(
        manual_req,
        includes_finance=False,
        preserve_includes_finance=True,
    )

    v_b = _edit_and_reattach_screening(store, sid, v_a, manual_req)
    v_b = _op(store, sid, v_b, 'calculate')
    res_b = v_b['result']

    assert res_a.get('semantic_reason') is None
    assert res_b.get('semantic_reason') is None
    assert res_a['scoped_metrics'] == res_b['scoped_metrics']
    assert res_a['scoped_metrics']['cost_before_finance'] > 0
    assert res_a['scoped_metrics']['scoped_margin_before_finance'] == (
        res_a['scoped_metrics']['revenue'] - res_a['scoped_metrics']['cost_before_finance']
    )
    assert 'construction_cost_coverage_ratio' in res_a['scoped_metrics']

    # Benchmark adoption via real SessionStore command (even when semantic_scope starts absent)
    v_reset = _edit_and_reattach_screening(store, sid, v_b, deepcopy(base_req))
    bench = construction_benchmarks.recommend_for_session(v_reset)
    if bench['cost'].get('unit_rate_p50_krw_m2'):
        s_in = deepcopy(v_reset['screening_input'])
        s_rule = v_reset['rule_id']
        s_map = deepcopy(v_reset['screening_mapping'])
        v_bench = _op(store, sid, v_reset, 'adopt_construction_benchmark', action='apply-cost', params={'percentile': 'p50'})
        if s_in is not None and s_rule is not None and s_map is not None:
            s_map['plan_version'] = v_bench['request']['plan']['version']
            v_bench = _op(store, sid, v_bench, 'attach_screening', input=s_in, rule_id=s_rule, mapping=s_map)
        v_bench = _op(store, sid, v_bench, 'calculate')
        assert v_bench['result'].get('semantic_reason') is None
        assert v_bench['result']['scoped_metrics']['cost_before_finance'] > 0

    # Rebind construction_rate onto destination via selection.build_rebound
    dest_req = deepcopy(base_req)
    sync_construction_semantic_scope(dest_req, includes_finance=True, preserve_includes_finance=False)
    rebound_pipe = build_rebound(ctx['source_response'], manual_req, ['construction_rate'], destination=dest_req)
    rebound_req = rebound_pipe.view()['request']
    assert rebound_req['scenario']['construction_rate_krw_m2'] == converted_rate
    assert rebound_req['semantic_scope']['cost_finance']['construction']['includes_finance'] is False


def test_3_includes_finance_conflict_restricts_only_cost_metrics() -> None:
    def _mutate(req: dict) -> None:
        req['semantic_scope']['cost_finance']['construction']['includes_finance'] = True

    store, sid, v0 = _new_synthetic_store(_mutate)
    calc = _op(store, sid, v0, 'calculate')
    res = calc['result']
    assert res['status'] == 'blocked_missing_inputs'
    assert res['semantic_reason'] == 'finance_inclusive_cost_unsupported'
    assert res['display_only_metrics']['revenue'] > 0
    assert 'cost_before_finance' not in res['display_only_metrics']
    assert 'scoped_margin_before_finance' not in res['display_only_metrics']
    assert 'scoped_metrics' not in res


def test_4_5_and_6_partial_independence_and_progressive_enablement() -> None:
    # Case 5a: Revenue only (construction unknown, no schedule, no finance schedule)
    def _rev_only(req: dict) -> None:
        req['scenario']['construction_rate_krw_m2'] = None
        req['budget']['base_evidence']['construction'] = {
            'status': 'unknown',
            'vat_basis': 'excluded',
            'source_ref': 'user-input-construction',
            'as_of': '2026-12-06',
            'note': 'Unavailable',
        }
        req.pop('project_schedule', None)
        req['scenario']['periods'] = None
        req['finance']['schedule'] = None
        req['semantic_scope']['cost_finance']['construction']['periods'] = []

    store, sid, v0 = _new_synthetic_store(_rev_only)
    rev_view = _op(store, sid, v0, 'calculate')
    assert rev_view['calculation_status'] == 'partially_calculated'
    assert rev_view['finance_safety']['support'] == 'partial'
    assert rev_view['result']['scoped_metrics']['revenue'] > 0
    assert 'cost_before_finance' not in rev_view['result']['scoped_metrics']

    # Case 5b: Cost only (general_sale unpriced, no schedule, no finance schedule)
    def _cost_only(req: dict) -> None:
        if req['scenario'].get('price_rows'):
            for row in req['scenario']['price_rows']:
                row['price_krw'] = None
        req['budget']['base_evidence']['general_sale'] = {
            'status': 'unknown',
            'vat_basis': 'not_applicable',
            'source_ref': 'user-input-general-sale',
            'as_of': '2026-12-06',
            'note': 'Unavailable',
        }
        req.pop('project_schedule', None)
        req['scenario']['periods'] = None
        req['finance']['schedule'] = None
        req['semantic_scope']['cost_finance']['construction']['periods'] = []

    store_c, sid_c, v0_c = _new_synthetic_store(_cost_only)
    cost_view = _op(store_c, sid_c, v0_c, 'calculate')
    assert cost_view['calculation_status'] == 'partially_calculated'
    assert cost_view['result']['scoped_metrics']['cost_before_finance'] > 0
    assert 'revenue' not in cost_view['result']['scoped_metrics']

    # Case 4: Both R and C without schedules or financing costs
    full_req = build_pipeline('synthetic', calculate=False).view()['request']

    def _rc_only(req: dict) -> None:
        req.pop('project_schedule', None)
        req['scenario']['periods'] = None
        req['finance']['schedule'] = None
        req['semantic_scope']['cost_finance']['construction']['periods'] = []

    store_rc, sid_rc, v0_rc = _new_synthetic_store(_rc_only)
    rc_view = _op(store_rc, sid_rc, v0_rc, 'calculate')
    sm = rc_view['result']['scoped_metrics']
    assert rc_view['calculation_status'] == 'partially_calculated'
    assert sm['revenue'] > 0 and sm['cost_before_finance'] > 0
    assert sm['scoped_margin_before_finance'] == sm['revenue'] - sm['cost_before_finance']
    assert 'construction_cost_coverage_ratio' in sm
    assert 'pre_financing_max_cash_shortfall' not in sm

    # Case 6a: Add scenario periods (matching budget allocations) -> enables pre-financing monthly cash flow
    with_sched = deepcopy(rc_view['request'])
    with_sched['scenario']['periods'] = deepcopy(full_req['scenario']['periods'])
    with_sched['budget']['revenues'] = deepcopy(full_req['budget']['revenues'])
    with_sched['budget']['costs'] = deepcopy(full_req['budget']['costs'])
    with_sched['semantic_scope']['cost_finance']['construction']['periods'] = deepcopy(full_req['scenario']['periods'])
    v_sched_edit = _edit_and_reattach_screening(store_rc, sid_rc, rc_view, with_sched)
    sched_view = _op(store_rc, sid_rc, v_sched_edit, 'calculate')
    assert sched_view['result']['project_cash_flow'] is not None
    assert sched_view['result']['pre_financing_summary'] is not None
    assert 'pre_financing_max_cash_shortfall' in sched_view['result']['scoped_metrics']

    # Case 6b: Add financing schedule -> full calculated status
    with_fin = deepcopy(sched_view['request'])
    with_fin['finance']['schedule'] = deepcopy(full_req['finance']['schedule'])
    v_fin_edit = _edit_and_reattach_screening(store_rc, sid_rc, sched_view, with_fin)
    full_view = _op(store_rc, sid_rc, v_fin_edit, 'calculate')
    assert full_view['calculation_status'] == 'calculated'
    assert full_view['finance_safety']['support'] == 'limited'
    assert full_view['result']['status'] == 'calculated'
    assert full_view['result']['economics']['scoped_margin_after_finance'] is not None


def test_7_preserves_unknown_vs_explicit_zero() -> None:
    # Explicit 0 construction total vs unknown construction
    def _zero_c(req: dict) -> None:
        req['p33_construction_total'] = {
            'value': 0,
            'unit': 'KRW',
            'status': 'assumed',
            'source_ref': 'user-confirmed-construction',
            'as_of': '2026-12-06',
            'note': 'explicit_zero',
        }
        req['scenario']['construction_rate_krw_m2'] = None
        req['budget']['base_evidence']['construction'] = {
            'status': 'assumed',
            'vat_basis': 'excluded',
            'source_ref': 'user-confirmed-construction',
            'as_of': '2026-12-06',
            'note': 'explicit_user_entry',
        }
        sync_construction_semantic_scope(req, includes_finance=False, preserve_includes_finance=False)
        req.pop('project_schedule', None)

    store_z, sid_z, v0_z = _new_synthetic_store(_zero_c)
    zero_c_view = _op(store_z, sid_z, v0_z, 'calculate')
    assert zero_c_view['result']['status'] == 'calculated'
    assert zero_c_view['result']['economics']['cost_before_finance'] == 0
    assert zero_c_view['result']['economics']['scoped_margin_before_finance'] == zero_c_view['result']['economics']['revenue']

    # Opening cash = 0 and explicit 0 financing schedule vs missing schedule
    def _zero_f(req: dict) -> None:
        req['finance']['opening_cash']['value'] = 0
        req['scenario']['opening_cash_krw'] = 0
        for row in req['finance']['schedule']:
            row['fees_paid']['value'] = 0
            row['interest_paid']['value'] = 0

    store_zf, sid_zf, v0_zf = _new_synthetic_store(_zero_f)
    zero_f_view = _op(store_zf, sid_zf, v0_zf, 'calculate')
    assert zero_f_view['result']['status'] == 'calculated'
    assert zero_f_view['result']['economics']['finance_cost'] == 0

    def _missing_f(req: dict) -> None:
        req['finance']['schedule'] = None

    store_mf, sid_mf, v0_mf = _new_synthetic_store(_missing_f)
    missing_f_view = _op(store_mf, sid_mf, v0_mf, 'calculate')
    assert missing_f_view['result']['status'] == 'blocked_missing_inputs'
    assert 'finance_cost' not in missing_f_view['result']['scoped_metrics']


def test_8_edit_and_undo_keep_recalculation_required_and_no_stale_mix() -> None:
    store, sid, v0 = _new_synthetic_store()
    assert v0['calculation_status'] == 'not_yet_calculated'

    calc = _op(store, sid, v0, 'calculate')
    assert calc['calculation_status'] == 'calculated'
    orig_cost = calc['result']['economics']['cost_before_finance']

    edited = deepcopy(calc['request'])
    edited['scenario']['construction_rate_krw_m2'] = '4500000'
    edited_view = _edit_and_reattach_screening(store, sid, calc, edited)
    assert edited_view['calculation_state'] == 'stale'
    assert edited_view['calculation_status'] == 'recalculation_required'
    assert edited_view['result'] is None
    assert edited_view['finance_safety']['reason'] == 'stale'

    undone_view = _op(store, sid, edited_view, 'undo')
    assert undone_view['request']['scenario']['construction_rate_krw_m2'] == calc['request']['scenario']['construction_rate_krw_m2']
    assert undone_view['calculation_state'] == 'stale'
    assert undone_view['calculation_status'] == 'recalculation_required'
    assert undone_view['result'] is None

    if undone_view.get('screening_input') is None and calc.get('screening_input') is not None:
        s_map = deepcopy(calc['screening_mapping'])
        s_map['plan_version'] = undone_view['request']['plan']['version']
        undone_view = _op(
            store,
            sid,
            undone_view,
            'attach_screening',
            input=deepcopy(calc['screening_input']),
            rule_id=calc['rule_id'],
            mapping=s_map,
        )
    recalc_view = _op(store, sid, undone_view, 'calculate')
    assert recalc_view['calculation_status'] == 'calculated'
    assert recalc_view['result']['economics']['cost_before_finance'] == orig_cost


def test_9_sindang10_catalog_and_manual_policies(monkeypatch: pytest.MonkeyPatch) -> None:
    # Sindang 10
    ctx = _build_real_selection(monkeypatch, 'sindang10')
    assert ctx['view']['request']['finance']['loan']['interest_mode'] == 'explicit_schedule'
    assert ctx['view']['calculation_status'] == 'not_yet_calculated'
    calc = _op(ctx['store'], ctx['session_id'], ctx['view'], 'calculate')
    assert calc['result'].get('semantic_reason') != 'semantic_classification_required'
    assert calc['calculation_status'] in {'partially_calculated', 'missing_or_conflicting_inputs', 'calculated'}

    # General catalog project (missing sales/cost)
    cat_req = project_review.catalog_only_request('cat-gen-1', '2026-01-01', 'catalog-2026:1')
    assert cat_req['finance']['loan']['interest_mode'] == 'explicit_schedule'

    # Manual / assumed empty start + explicit rate entry
    manual_pipe = build_pipeline('manual', calculate=False)
    manual_v0 = manual_pipe.view()
    assert manual_v0['calculation_status'] == 'not_yet_calculated'
    assert manual_v0['request']['finance']['loan']['interest_mode'] == 'explicit_schedule'
    store = SessionStore(factory=lambda case='synthetic': build_pipeline(case, calculate=False))
    created = store.create('manual')
    m_sid = created['session_id']
    m_view = created['view']
    manual_calc = _op(store, m_sid, m_view, 'calculate')
    assert manual_calc['calculation_status'] in {'missing_or_conflicting_inputs', 'partially_calculated'}
    assert manual_calc['result'].get('semantic_reason') != 'semantic_classification_required'
