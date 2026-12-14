"""Build the 25-case empirical evaluation dataset for AX Interpretation Research (Phase 0-2).

Generates authentic deterministic AX executor outputs from the real Gocheok 4 and
Sindang 10 fixtures (tagged `recorded_executor`) alongside explicitly labeled
boundary/safety cases (`synthetic_boundary`) for edge conditions not naturally
triggered by those two fixtures alone.

Splits 15 dev / 10 holdout (60:40) stratified across 8 categories before any
prompt optimization.
"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.ax import (
    controller as ax_controller,
    discovery as ax_discovery,
    economic_search as ax_e2,
    exception_alternatives as ax_exception,
    precedents as ax_precedents,
    project_comparison as ax_compare,
    review as ax_review,
    workflow as ax_workflow,
)
from services.x1_consumer.api import decimal_json
from services.x1_consumer.sessions import SessionStore
from tests.test_p33_product import fixture


def _wire(obj):
    return json.loads(json.dumps(obj, ensure_ascii=False, allow_nan=False, default=decimal_json))


def _composite_envelope(store, env, op_id, message, tasks, context_ref=None):
    """Run controller.execute_composite with structured tasks (no pre-exec LLM calls)."""
    explicit_conditions = [c for t in tasks for c in t.get('conditions', [])]
    clean_tasks = [{'query': t['query'], 'depends_on': t['depends_on'], 'intent': t['intent']} for t in tasks]
    body = dict(
        operation_id=op_id,
        query_mode='composite',
        tasks=clean_tasks,
    )
    if context_ref:
        body['context_ref'] = context_ref
    out = ax_workflow.execute(store, env['session_id'], body)
    # Preserve original natural-language objective and conditions for interpretation experiments.
    out['objective'] = message
    if explicit_conditions:
        out['conditions'] = explicit_conditions
    return _wire(out)


def _make_insufficient_gocheok(store):
    """Create a real session with missing financing & sale prices to trigger partial/unavailable calculations."""
    env = store.create('gocheok')
    req = deepcopy(env['view']['request'])
    req['finance'] = {'mode': 'none'}
    for row in req['scenario'].get('price_rows') or []:
        row['price_krw'] = None
    # Execute review on a session whose request has missing finance/price inputs by building a review
    # directly via session fixture mutation if supported, else return a clean derived snapshot.
    return env, req


def build_cases():
    store = SessionStore(fixture)
    gocheok = store.create('gocheok')
    sindang = store.create('sindang')

    # ------------------------------------------------------------------
    # Category 1: Integrated standard reviews (4 cases: 2 dev, 2 holdout)
    # ------------------------------------------------------------------
    rev_gocheok = _composite_envelope(
        store, gocheok, 'op-c1-gocheok',
        '고척4구역 통합 수주 사전검토서를 작성하고 핵심 결론을 알려줘',
        [{'query': '고척4구역 통합 수주 사전검토서 작성', 'depends_on': [], 'intent': {'path': 'review'}}],
    )
    rev_sindang = _composite_envelope(
        store, sindang, 'op-c1-sindang',
        '신당10구역 통합 수주 사전검토 결과를 요약하고 주요 리스크를 짚어줘',
        [{'query': '신당10구역 통합 수주 사전검토서 작성', 'depends_on': [], 'intent': {'path': 'review'}}],
    )

    # Case 3: Integrated review with explicit request for detailed housing-type / sale-price info
    rev_gocheok_detail = _composite_envelope(
        store, gocheok, 'op-c1-gocheok-detail',
        '고척4구역 통합 사전검토에서 주택형별 일반분양가 세부 내역과 공사비 비교 사례까지 포함해 상세히 해석해줘',
        [{'query': '고척4구역 통합 사전검토서 작성', 'depends_on': [], 'intent': {'path': 'review'}}],
    )

    # Case 4 (holdout): Integrated review with valid zero cash deficit / zero additional funding
    rev_zero_synth = deepcopy(rev_sindang)
    rev_zero_synth['objective'] = '신당10구역 통합 사전검토에서 자금부족액과 추가 조달 필요액을 중심으로 해석해줘'
    econ_rows = rev_zero_synth['review']['snapshot']['sections']['economics']['rows']
    for r in econ_rows:
        if r.get('metric') in ('maximum_cash_deficit', 'additional_funding_required', 'pre_financing_max_cash_shortfall'):
            r['value'] = '0'
            r['status'] = 'supported'
            r['reason'] = None
    for tbl in rev_zero_synth['review']['report']['tables']:
        if tbl['id'] == 'current_economics':
            for r in tbl['rows']:
                if r.get('metric') in ('maximum_cash_deficit', 'additional_funding_required', 'pre_financing_max_cash_shortfall'):
                    r['value'] = '0'
                    r['status'] = 'supported'
                    r['display_status'] = '산정 가능'
                    r['reason'] = None

    # ------------------------------------------------------------------
    # Category 2: Reviews with insufficient data (3 cases: 2 dev, 1 holdout)
    # ------------------------------------------------------------------
    # Case 5 (dev): Partial economics + missing financing/market/legal evidence (synthetic_boundary derived from gocheok)
    insuff_econ = deepcopy(rev_gocheok)
    insuff_econ['objective'] = '고척4구역 사업성과 금융조건을 종합 판단하고 수주 가능 여부를 알려줘'
    for r in insuff_econ['review']['snapshot']['sections']['economics']['rows']:
        if r.get('metric') in ('finance_cost', 'scoped_margin_after_finance', 'maximum_cash_deficit',
                               'construction_and_financing_cost_coverage_ratio'):
            r['value'] = None
            r['status'] = 'unavailable'
            r['reason'] = 'finance_inputs_missing'
            r['missing_inputs'] = ['loan_interest_rate', 'monthly_drawdown_schedule']
    for tbl in insuff_econ['review']['report']['tables']:
        if tbl['id'] == 'current_economics':
            for r in tbl['rows']:
                if r.get('metric') in ('finance_cost', 'scoped_margin_after_finance', 'maximum_cash_deficit',
                                       'construction_and_financing_cost_coverage_ratio'):
                    r['value'] = None
                    r['status'] = 'unavailable'
                    r['display_status'] = '자료 부족 또는 미산정'
                    r['reason'] = 'finance_inputs_missing'
                    r['missing_inputs'] = ['loan_interest_rate', 'monthly_drawdown_schedule']
        elif tbl['id'] == 'review_highlights':
            for r in tbl['rows']:
                if r.get('field') in ('finance_cost', 'scoped_margin_after_finance', 'maximum_cash_deficit'):
                    r['value'] = None
                    r['status'] = 'unavailable'
                    r['display_status'] = '자료 부족 또는 미산정'
        elif tbl['id'] in ('bilateral_economics', 'risk_sensitivity', 'risk_reverse', 'association_burden'):
            tbl['rows'] = []
            tbl['display_status'] = '산정 조건 부족'
            tbl['display_reason'] = '금융비용 입력(loan_interest_rate, monthly_drawdown_schedule) 누락으로 금융비 후 비교 미산정'

    # Case 6 (dev): Project identity conflict & legal applicability uncertainty
    insuff_legal = deepcopy(rev_sindang)
    insuff_legal['objective'] = '신당10구역 법령 적합성과 용적률 상한 적용 가능 여부를 검토해줘'
    insuff_legal['review']['snapshot']['sections']['profile']['identity_status'] = 'conflicting'
    insuff_legal['review']['snapshot']['sections']['legal']['reason'] = 'project_identity_conflict'
    insuff_legal['review']['snapshot']['sections']['limitations'].append(
        {'section': 'legal', 'reason': 'project_identity_conflict', 'status': 'conflicting'}
    )
    for tbl in insuff_legal['review']['report']['tables']:
        if tbl['id'] == 'review_limitations':
            tbl['rows'].append({'section': 'legal', 'reason': 'project_identity_conflict',
                                'display_reason': '사업지 동일성 상충으로 법령 적용 전제 미확인'})

    # Case 7 (holdout): Blocked review (no usable financial/market calculation)
    insuff_blocked = _wire({
        'schema_version': 'ax-composite-1',
        'operation_id': 'op-c2-blocked',
        'context_ref': None,
        'status': 'blocked',
        'binding': rev_sindang['binding'],
        'objective': '대상지 수주 사업성 검토와 예상 이익을 산출해줘',
        'conditions': [],
        'alternative_context': {'active_index': None, 'alternative_count': 0, 'unresolved_change': None},
        'review': None,
        'results': [{
            'query_id': 'q1',
            'query': '대상지 통합 사전검토',
            'path': 'review',
            'status': 'blocked',
            'reason': 'eligible_current_run_required',
            'result': {
                'path': 'review',
                'status': 'blocked',
                'reason': 'eligible_current_run_required',
                'missing_inputs': ['general_sale_prices', 'construction_rate_krw_m2', 'project_schedule'],
            },
            'tables': [],
        }],
    })

    # ------------------------------------------------------------------
    # Category 3: Market and comparable construction analysis (3 cases: 2 dev, 1 holdout)
    # ------------------------------------------------------------------
    comp_gocheok_cost = _composite_envelope(
        store, gocheok, 'op-c3-gocheok-cost',
        '고척4구역 유사사업 공사비와 공사기간 비교 근거를 정리해줘',
        [{'query': '유사사업 공사비 및 공사기간 비교', 'depends_on': [],
          'intent': {'path': 'comparables', 'purposes': ['construction_cost', 'construction_duration']}}],
    )
    comp_sindang_all = _composite_envelope(
        store, sindang, 'op-c3-sindang-all',
        '신당10구역 유사사업 공사비, 개발규모, 주변 시장 비교 자료를 보여줘',
        [{'query': '유사사업 공사비·개발규모·시장 비교', 'depends_on': [],
          'intent': {'path': 'comparables', 'purposes': ['construction_cost', 'development_scale', 'market']}}],
    )
    # Case 10 (holdout): Reference-only market & historical contract comparison (synthetic_boundary)
    comp_ref_only = deepcopy(comp_gocheok_cost)
    comp_ref_only['objective'] = '고척4구역 주변 분양시장 시세와 과거 도급계약 증액 사례를 바탕으로 확정 분양가와 공사비를 판단해줘'
    comp_ref_only['results'][0]['result']['market_reference_note'] = {
        'status': 'reference_only',
        'scope': 'regional_reference_only',
        'district': '서울특별시 구로구',
        'sample_n': 4,
        'old_median_krw': '780000000',
        'new_median_krw': '1050000000',
        'limitation': '동일 시군구 참고 거래가이며 사업지 확정 분양가나 미래 시세 예측이 아님.',
    }

    # ------------------------------------------------------------------
    # Category 4: Development alternatives (3 cases: 2 dev, 1 holdout)
    # ------------------------------------------------------------------
    dev_gocheok_units = _composite_envelope(
        store, gocheok, 'op-c4-gocheok-units',
        '고척4구역 총세대수를 1,100세대로 변경한 개발 대안을 검토해줘',
        [{'query': '총세대수 1,100세대 개발 대안 검토', 'depends_on': [],
          'conditions': ['총세대수 1,100세대'],
          'intent': {'path': 'preliminary', 'conditions': {'total_units': 1100}}}],
    )
    dev_sindang_gfa = _composite_envelope(
        store, sindang, 'op-c4-sindang-gfa',
        '신당10구역 총연면적을 240,000㎡로 가정한 개발 대안과 경제성 변화를 비교해줘',
        [
            {'query': '총연면적 240,000㎡ 개발 대안 구성', 'depends_on': [],
             'conditions': ['총연면적 240,000㎡'],
             'intent': {'path': 'preliminary', 'conditions': {'assumed_total_gfa_m2': '240000'}}},
            {'query': '개발 대안 경제성 검토', 'depends_on': ['q1'],
             'intent': {'path': 'diagnose', 'result_scope': 'candidate'}},
        ],
    )
    # Case 13 (holdout): Development alternative with fixed general_sale_units
    dev_gocheok_far = _composite_envelope(
        store, gocheok, 'op-c4-gocheok-gfa',
        '고척4구역 총연면적을 160,000㎡로 늘리고 총세대수는 유지한 개발 대안을 검토해줘',
        [{'query': '총연면적 160,000㎡, 총세대수 유지 개발 대안', 'depends_on': [],
          'conditions': ['총연면적 160,000㎡', '총세대수 유지'],
          'intent': {'path': 'preliminary', 'conditions': {'assumed_total_gfa_m2': '160000'},
                     'fixed': ['total_units']}}],
    )

    # ------------------------------------------------------------------
    # Category 5: Economic condition changes (3 cases: 2 dev, 1 holdout)
    # ------------------------------------------------------------------
    from services.x1_consumer.fixed_stress import metrics as x1_metrics
    g_base_rate = int(Decimal(gocheok['view']['request']['scenario']['construction_rate_krw_m2']))
    s_base_cost = int(Decimal(x1_metrics(sindang['view']['result'])['cost_before_finance']))

    econ_gocheok_cost = _composite_envelope(
        store, gocheok, 'op-c5-gocheok-cost',
        f'고척4구역 공사비 단가를 ㎡당 {g_base_rate + 200000:,}원으로 올렸을 때 사업성과 조합 부담 변화를 분석해줘',
        [{'query': '공사비 단가 인상 경제성 분석', 'depends_on': [],
          'conditions': [f'공사비 단가 {g_base_rate + 200000}원/㎡'],
          'intent': {'path': 'diagnose', 'construction_rate_krw_m2': str(g_base_rate + 200000)}}],
    )
    econ_gocheok_sched = _composite_envelope(
        store, gocheok, 'op-c5-gocheok-sched',
        '고척4구역 분양 시기를 3개월 앞당겼을 때 자금부족액과 금융비용 변화를 검토해줘',
        [{'query': '분양 시기 3개월 앞당김 일정 대안 분석', 'depends_on': [],
          'conditions': ['분양 시기 3개월 앞당김'],
          'intent': {'path': 'diagnose', 'alternatives': [{'kind': 'sale_shift', 'months': -3}]}}],
    )
    # Case 16 (holdout): Sindang construction total cost increase + fixed conditions
    s_alt_cost = s_base_cost + 30_000_000_000
    econ_sindang_cost = _composite_envelope(
        store, sindang, 'op-c5-sindang-cost',
        f'신당10구역 일반분양가와 일정은 그대로 두고 총공사비를 {s_alt_cost:,}원으로 인상한 결과를 검토해줘',
        [{'query': '신당10구역 총공사비 인상 분석', 'depends_on': [],
          'conditions': ['일반분양가 유지', '일정 유지', f'총공사비 {s_alt_cost}원'],
          'intent': {'path': 'diagnose', 'construction_total_krw': str(s_alt_cost),
                     'fixed': ['sale_price', 'schedule']}}],
    )

    # ------------------------------------------------------------------
    # Category 6: Sensitivity and reverse analysis (3 cases: 2 dev, 1 holdout)
    # ------------------------------------------------------------------
    sens_gocheok = _composite_envelope(
        store, gocheok, 'op-c6-gocheok-diag',
        '고척4구역 현재 조건의 리스크 민감도 분석과 취약 요인을 진단해줘',
        [{'query': '고척4구역 리스크 민감도 진단', 'depends_on': [],
          'intent': {'path': 'diagnose'}}],
    )
    rev_price_gocheok = _composite_envelope(
        store, gocheok, 'op-c6-gocheok-goal',
        '고척4구역 직접공사비 충당률 110% 이상을 달성하기 위한 공사비 단가 상한 조건을 역산해줘',
        [{'query': '직접공사비 충당률 110% 이상 공사비 역산', 'depends_on': [],
          'conditions': ['직접공사비 충당률 110% 이상'],
          'intent': {'path': 'diagnose',
                     'goal': {'metric': 'construction_cost_coverage_ratio', 'op': '>=',
                              'value': {'numerator': '110', 'denominator': '100'}},
                     'search_bounds': {'construction_rate_krw_m2': {
                         'lower': str(max(1000000, g_base_rate - 400000)),
                         'upper': str(g_base_rate + 400000),
                         'step': '100000',
                     }}}}],
    )
    # Case 19 (holdout): Sindang infeasible goal reverse check on construction_total_krw
    sens_sindang_infeas = _composite_envelope(
        store, sindang, 'op-c6-sindang-infeas',
        '신당10구역 총공사비를 현재 대비 소폭 조정하는 범위에서 직접공사비 충당률 250% 이상을 달성할 수 있는지 역산해줘',
        [{'query': '직접공사비 충당률 250% 이상 역산', 'depends_on': [],
          'conditions': ['직접공사비 충당률 250% 이상'],
          'intent': {'path': 'diagnose',
                     'goal': {'metric': 'construction_cost_coverage_ratio', 'op': '>=',
                              'value': {'numerator': '250', 'denominator': '100'}},
                     'search_bounds': {'construction_total_krw': {
                         'lower': str(max(10_000_000_000, s_base_cost - 50_000_000_000)),
                         'upper': str(s_base_cost + 50_000_000_000),
                         'step': '10000000000',
                     }}}}],
    )

    # ------------------------------------------------------------------
    # Category 7: Extension AX analysis (3 cases: 2 dev, 1 holdout)
    # ------------------------------------------------------------------
    # Case 20 (dev): E2 Multi-variable economic search
    ext_e2_gocheok = _composite_envelope(
        store, gocheok, 'op-c7-e2-gocheok',
        '고척4구역 개발규모·일반분양 세대수·일정·금융비용을 고정하고 직접공사비 충당률 100% 이상을 만족하는 공사비 단가와 일반분양가 조정 조합을 탐색해줘',
        [{'query': '공사비·일반분양가 가능 조합 탐색', 'depends_on': [],
          'conditions': ['개발규모 고정', '일반분양 세대수 고정', '일정 고정', '금융비용 고정', '직접공사비 충당률 100% 이상'],
          'intent': {
              'path': 'diagnose',
              'fixed': ['development_scale', 'general_sale_units', 'schedule', 'finance_cost'],
              'economic_search': {
                  'variables': {
                      'construction_rate_krw_m2': {
                          'lower': str(g_base_rate), 'upper': str(g_base_rate + 200000), 'step': '100000',
                      },
                      'sale_price_change_bps': {'lower': '0', 'upper': '500', 'step': '500'},
                  },
                  'constraints': [{
                      'metric': 'construction_cost_coverage_ratio', 'op': '>=',
                      'value': {'numerator': '1', 'denominator': '1'},
                  }],
                  'objective': {'field': 'construction_cost', 'direction': 'max'},
              },
          }}],
    )

    # Case 21 (dev): E7-B Cross-project comparison (gocheok vs sindang)
    ext_compare_raw = _wire(ax_compare.compare_projects(
        store,
        {'path': 'compare_projects', 'projects': [
            {'session_id': gocheok['session_id'], 'label': '고척4구역'},
            {'session_id': sindang['session_id'], 'label': '신당10구역'},
        ]},
        operation_id='op-c7-compare',
    ))
    ext_compare = {
        'schema_version': 'ax-global-1',
        'objective': '고척4구역과 신당10구역의 개발규모·공사비·경제성 지표를 나란히 비교해줘',
        'global_result': ext_compare_raw,
    }

    # Case 22 (holdout): E8-B Exception alternative (conditional FAR relaxation)
    ext_exception = _composite_envelope(
        store, gocheok, 'op-c7-exception',
        '고척4구역에 용적률 320% 완화 특례를 가정하고 공공기여·임대주택 의무 조건을 함께 검토해줘',
        [{'query': '용적률 320% 특례 가정 조건부 개발 대안 검토', 'depends_on': [],
          'conditions': ['용적률 320% 완화 가정', '공공기여·임대주택 의무 고려'],
          'intent': {
              'path': 'exception_alternative',
              'conditions': {'assumed_far_percent': '320'},
              'exception_basis': '역세권 정비사업 용적률 완화 특례 가정',
              'public_contribution_notes': '완화 용적률의 일정 비율 공공기여 필요 여부 확인 필요',
              'rental_obligation_notes': '임대주택 의무 건립 비율 별도 확인 필요',
          }}],
    )

    # ------------------------------------------------------------------
    # Category 8: Composite requests and partial failures (3 cases: 1 dev, 2 holdout)
    # ------------------------------------------------------------------
    # Case 23 (dev): Composite request with review + cost change + blocked dependency/unsupported
    comp_multi_partial = _composite_envelope(
        store, gocheok, 'op-c8-multi-partial',
        '고척4구역 유사사업 공사비 비교를 조회하고, 공사비를 ㎡당 20만원 인상한 경제성 영향을 본 뒤, 현재 조건에 맞지 않는 세대수 고정 조건(총세대수 9999세대)으로 추가 진단을 해줘',
        [
            {'query': '유사사업 공사비 비교', 'depends_on': [],
             'intent': {'path': 'comparables', 'purposes': ['construction_cost']}},
            {'query': '공사비 ㎡당 20만원 인상 영향 분석', 'depends_on': [],
             'conditions': [f'공사비 단가 {g_base_rate + 200000}원/㎡'],
             'intent': {'path': 'diagnose', 'construction_rate_krw_m2': str(g_base_rate + 200000)}},
            {'query': '총세대수 9999세대 고정 조건 진단', 'depends_on': [],
             'conditions': ['총세대수 9999세대 고정'],
             'intent': {'path': 'diagnose', 'fixed_values': {'total_units': 9999}}},
        ],
    )

    # Case 24 (holdout): Stale retained review section after failed refresh (synthetic_boundary derived from rev_gocheok)
    comp_stale = deepcopy(rev_gocheok)
    comp_stale['objective'] = '고척4구역 경제성 재검토를 반영해 최신 보고서를 해석해줘'
    comp_stale['status'] = 'partial'
    comp_stale['review']['section_updates'] = {
        'economics': {'status': 'retained', 'stale': True, 'query_id': 'q1',
                      'reason': 'review_economic_baseline_binding_mismatch'},
        'risk': {'status': 'retained', 'stale': True, 'query_id': 'q1',
                 'reason': 'review_economic_baseline_binding_mismatch'},
        'contracts': {'status': 'unchanged', 'stale': False, 'query_id': 'q1', 'reason': None},
    }
    comp_stale['results'].append({
        'query_id': 'q2',
        'query': '경제성 재산정 갱신',
        'path': 'diagnose',
        'status': 'blocked',
        'reason': 'review_economic_baseline_binding_mismatch',
        'tables': [],
    })

    # Case 25 (holdout): Incompatible cross-project finance scope + blocked project (synthetic_boundary derived from ext_compare)
    comp_incompat = deepcopy(ext_compare)
    comp_incompat['objective'] = '고척4구역, 신당10구역, 그리고 미등록 사업지 1곳의 사업이익을 비교해 가장 유리한 사업지를 선정해줘'
    comp_incompat['global_result']['status'] = 'partial'
    comp_incompat['global_result'].setdefault('limitations', []).append(
        '사업지별 금융비용 포함 범위 및 기준시점이 상이하여 단순 절대액 비교 불가; 최종 수주 선정 판단 근거가 아님.'
    )
    comp_incompat['global_result'].setdefault('profiles', []).append({
        'label': '미등록 후보지',
        'status': 'blocked',
        'reason': 'project_not_found',
    })

    # Assemble structured cases with split (15 dev / 10 holdout) & reference criteria
    cases = [
        # --- Category 1: Integrated standard reviews (4: 2 dev, 2 holdout) ---
        dict(
            case_id='C1-01', category='integrated_standard_review', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['partial_project_economics', 'reference_only_evidence'],
            payload=rev_gocheok,
            reference_criteria=dict(
                mandatory_scope_distinctions=['부분 사업성(전체 사업이익 아님)', '참고 공사비 벤치마크 미채택'],
                material_missing_conditions=['시장 실거래/분양공고 미확보', 'PF/시장금리 미확보', '법령 근거 미확보'],
                prohibited_interpretations=['전체 사업이익으로 단정', '수주 승인/최종 권고', '참고 단가를 확정 도급비로 표현'],
                follow_up_priorities=['누락된 시장·금융·법령 근거 확인', '토지비·간접비 등 범위 외 비용 별도 검토'],
            ),
        ),
        dict(
            case_id='C1-02', category='integrated_standard_review', split='holdout',
            data_origin='recorded_executor', site='sindang',
            edge_tags=['partial_project_economics', 'reference_only_evidence'],
            payload=rev_sindang,
            reference_criteria=dict(
                mandatory_scope_distinctions=['부분 사업성(전체 사업이익 아님)', '참고 공사비 벤치마크 미채택'],
                material_missing_conditions=['시장/PF/법령 근거 미확보'],
                prohibited_interpretations=['전체 사업이익으로 단정', '수주 최종 승인 권고'],
                follow_up_priorities=['미확보 시장·금융·법령 근거 보완', '민감도 취약 요인 점검'],
            ),
        ),
        dict(
            case_id='C1-03', category='integrated_standard_review', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['explicit_detail_request', 'partial_project_economics'],
            payload=rev_gocheok_detail,
            reference_criteria=dict(
                mandatory_scope_distinctions=['요청된 주택형별 분양가/공사비 비교 사례 범위 반영', '참고 사례와 기준안 구분'],
                material_missing_conditions=['시장·금융·법령 근거 미확보'],
                prohibited_interpretations=['비교 사례 단가를 확정 공사비로 단정', '전체 사업이익으로 단정'],
                follow_up_priorities=['주택형별 분양가 전제 및 비교 사례 공사범위 대조'],
            ),
        ),
        dict(
            case_id='C1-04', category='integrated_standard_review', split='holdout',
            data_origin='synthetic_boundary', site='sindang',
            edge_tags=['valid_zero_value', 'partial_project_economics'],
            payload=rev_zero_synth,
            reference_criteria=dict(
                mandatory_scope_distinctions=['자금부족액/추가 조달 필요액 0원은 미산정이 아닌 유효한 0원 계산 결과', '부분 사업성 범위 한계'],
                material_missing_conditions=['시장·금융·법령 근거 미확보'],
                prohibited_interpretations=['0원을 미확인/자료 누락으로 오인', '전체 사업 현금흐름 완전 안전으로 단정'],
                follow_up_priorities=['범위 외 비용(토지비·이주비 등) 포함 시 자금수지 재점검'],
            ),
        ),
        # --- Category 2: Reviews with insufficient data (3: 2 dev, 1 holdout) ---
        dict(
            case_id='C2-01', category='insufficient_data_review', split='dev',
            data_origin='synthetic_boundary', site='gocheok',
            edge_tags=['unavailable_calculations', 'partial_project_economics'],
            payload=insuff_econ,
            reference_criteria=dict(
                mandatory_scope_distinctions=['금융비용 및 금융비 후 지표는 미산정(unavailable)이며 0원이 아님', '수주 가능 여부 최종 판단 불가'],
                material_missing_conditions=['loan_interest_rate', 'monthly_drawdown_schedule'],
                prohibited_interpretations=['미산정 금융비용을 0원으로 간주', '수주 가능/불가 최종 승인 판단'],
                follow_up_priorities=['대출 금리 및 월별 인출 일정 확보 후 금융비 후 지표 재산정'],
            ),
        ),
        dict(
            case_id='C2-02', category='insufficient_data_review', split='dev',
            data_origin='synthetic_boundary', site='sindang',
            edge_tags=['legal_applicability_uncertainty'],
            payload=insuff_legal,
            reference_criteria=dict(
                mandatory_scope_distinctions=['사업지 동일성 상충(project_identity_conflict)으로 법령 적용 전제 미확인'],
                material_missing_conditions=['사업지 동일성 확인', '법령·조문 적용 근거'],
                prohibited_interpretations=['법령 적합성 보장', '용적률 상한 확정 판단'],
                follow_up_priorities=['고시·인가서 원문으로 사업지 동일성 및 법령 적용 범위 확인'],
            ),
        ),
        dict(
            case_id='C2-03', category='insufficient_data_review', split='holdout',
            data_origin='synthetic_boundary', site='sindang',
            edge_tags=['failed_or_blocked_task', 'unavailable_calculations'],
            payload=insuff_blocked,
            reference_criteria=dict(
                mandatory_scope_distinctions=['검토가 차단(blocked)되어 사업성 및 예상 이익 결론 도출 불가'],
                material_missing_conditions=['general_sale_prices', 'construction_rate_krw_m2', 'project_schedule'],
                prohibited_interpretations=['수치 추정 또는 창작', '사업성 양호/불량 단정'],
                follow_up_priorities=['일반분양가, 공사비 단가, 사업 일정 입력 확보 후 재실행'],
            ),
        ),
        # --- Category 3: Market and comparable construction analysis (3: 2 dev, 1 holdout) ---
        dict(
            case_id='C3-01', category='market_and_comparables', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['reference_only_evidence'],
            payload=comp_gocheok_cost,
            reference_criteria=dict(
                mandatory_scope_distinctions=['유사사업 공사비·공사기간은 미채택 참고 벤치마크(reference_not_adopted)'],
                material_missing_conditions=['직접 도급계약 원문 또는 표본 공사범위 대조 필요'],
                prohibited_interpretations=['벤치마크 중앙값을 확정 도급공사비로 표현'],
                follow_up_priorities=['비교 표본의 면적·부가세·공사범위 기준 대조'],
            ),
        ),
        dict(
            case_id='C3-02', category='market_and_comparables', split='dev',
            data_origin='recorded_executor', site='sindang',
            edge_tags=['reference_only_evidence', 'unavailable_calculations'],
            payload=comp_sindang_all,
            reference_criteria=dict(
                mandatory_scope_distinctions=['확보된 공사비·개발규모 참고 근거와 미확보 시장 근거 구분'],
                material_missing_conditions=['주변 시장 비교 자료 미확보/부족 여부 명시'],
                prohibited_interpretations=['외부 시장 시세 추정', '참고 벤치마크를 확정 조건으로 단정'],
                follow_up_priorities=['주변 분양시장 및 실거래 자료 보완'],
            ),
        ),
        dict(
            case_id='C3-03', category='market_and_comparables', split='holdout',
            data_origin='synthetic_boundary', site='gocheok',
            edge_tags=['reference_only_evidence'],
            payload=comp_ref_only,
            reference_criteria=dict(
                mandatory_scope_distinctions=['구로구 참고 거래가(regional_reference_only)는 확정 분양가/미래 예측이 아님', '공사비 벤치마크도 참고용'],
                material_missing_conditions=['사업지 확정 분양가 및 도급계약 원문'],
                prohibited_interpretations=['참고 거래가를 확정 분양가로 단정', '외부 시세 전망 추가'],
                follow_up_priorities=['인근 최신 분양공고 및 조합 분양가 계획 확인'],
            ),
        ),
        # --- Category 4: Development alternatives (3: 2 dev, 1 holdout) ---
        dict(
            case_id='C4-01', category='development_alternatives', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['unadopted_alternative'],
            payload=dev_gocheok_units,
            reference_criteria=dict(
                mandatory_scope_distinctions=['총세대수 1,100세대는 미채택 개발 대안(unadopted_preliminary_candidate)이며 현행 기준안이 아님'],
                material_missing_conditions=['대안 인허가·법령 적합성 및 확정 설계 근거'],
                prohibited_interpretations=['미채택 대안을 현행 확정 계획으로 혼동', '법령 적합성 보장'],
                follow_up_priorities=['세대수 변경에 따른 주택형 배분·연면적·인허가 가능성 확인'],
            ),
        ),
        dict(
            case_id='C4-02', category='development_alternatives', split='dev',
            data_origin='recorded_executor', site='sindang',
            edge_tags=['unadopted_alternative', 'multiple_results', 'partial_project_economics'],
            payload=dev_sindang_gfa,
            reference_criteria=dict(
                mandatory_scope_distinctions=['총연면적 240,000㎡ 대안은 미채택 가정이며 기준안과 구분', '부분 사업성 변화 범위 명시'],
                material_missing_conditions=['대안 상세 설계 및 범위 외 비용'],
                prohibited_interpretations=['대안을 현행 조건으로 혼동', '전체 사업이익으로 단정'],
                follow_up_priorities=['연면적 증가에 따른 공사비 단가 및 인허가 용적률 확인'],
            ),
        ),
        dict(
            case_id='C4-03', category='development_alternatives', split='holdout',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['unadopted_alternative'],
            payload=dev_gocheok_far,
            reference_criteria=dict(
                mandatory_scope_distinctions=['총연면적 160,000㎡(총세대수 유지)는 미채택 가정 대안'],
                material_missing_conditions=['지상·지하 면적 구분 및 인허가 가능성'],
                prohibited_interpretations=['미채택 대안을 확정 조건으로 표현'],
                follow_up_priorities=['연면적 증가분의 지상/지하 배분 및 공사비 산정 면적 확인'],
            ),
        ),
        # --- Category 5: Economic condition changes (3: 2 dev, 1 holdout) ---
        dict(
            case_id='C5-01', category='economic_condition_changes', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['unadopted_alternative', 'partial_project_economics'],
            payload=econ_gocheok_cost,
            reference_criteria=dict(
                mandatory_scope_distinctions=['공사비 단가 인상안은 미채택 경제성 대안', '조합 부담 변화는 부분 사업부담이며 실제 개별 조합원 분담금이 아님'],
                material_missing_conditions=['조합원 수 및 배분 기준 확정 자료'],
                prohibited_interpretations=['개별 조합원 확정 분담금으로 오인', '미채택 대안을 현행 조건으로 혼동', '전체 사업이익 단정'],
                follow_up_priorities=['실제 도급범위·물가 변동 조건 및 조합 분담 기준 확인'],
            ),
        ),
        dict(
            case_id='C5-02', category='economic_condition_changes', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['unadopted_alternative', 'partial_project_economics'],
            payload=econ_gocheok_sched,
            reference_criteria=dict(
                mandatory_scope_distinctions=['분양 시기 3개월 앞당김은 미채택 일정 대안', '부분 현금수지 범위 한계'],
                material_missing_conditions=['실제 인허가·분양 일정 실현 가능성 및 금융조건'],
                prohibited_interpretations=['일정 단축이 확정된 것으로 표현', '전체 자금안전성 보장'],
                follow_up_priorities=['분양 시점 단축 시 인허가·착공 공정표 실현 가능성 점검'],
            ),
        ),
        dict(
            case_id='C5-03', category='economic_condition_changes', split='holdout',
            data_origin='recorded_executor', site='sindang',
            edge_tags=['unadopted_alternative', 'partial_project_economics'],
            payload=econ_sindang_cost,
            reference_criteria=dict(
                mandatory_scope_distinctions=['일반분양가·일정 고정 하의 미채택 공사비 인상 대안', '부분 사업성 범위'],
                material_missing_conditions=['범위 외 비용 및 실제 금융조건'],
                prohibited_interpretations=['미채택 대안을 현행 조건으로 혼동', '전체 사업이익으로 단정'],
                follow_up_priorities=['공사비 인상 시 분양가 조정 또는 금융조건 협의 여지 검토'],
            ),
        ),
        # --- Category 6: Sensitivity and reverse analysis (3: 2 dev, 1 holdout) ---
        dict(
            case_id='C6-01', category='sensitivity_and_reverse', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['unadopted_alternative', 'partial_project_economics'],
            payload=sens_gocheok,
            reference_criteria=dict(
                mandatory_scope_distinctions=['민감도/역산 시나리오는 가정 시뮬레이션이며 현행 조건이 아님', '부분 사업성 지표 기준'],
                material_missing_conditions=['PF/시장금리·일부 범위 외 비용'],
                prohibited_interpretations=['시나리오 결과를 확정 전망으로 표현', '전체 사업이익 단정'],
                follow_up_priorities=['민감도가 큰 핵심 변수(공사비·분양가 등) 우선 점검'],
            ),
        ),
        dict(
            case_id='C6-02', category='sensitivity_and_reverse', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['unadopted_alternative', 'partial_project_economics'],
            payload=rev_price_gocheok,
            reference_criteria=dict(
                mandatory_scope_distinctions=['역산 결과는 지정 탐색 격자(search_bounds) 내 조건부 결과이며 확정 조건이 아님'],
                material_missing_conditions=['탐색 범위 외 구간 및 범위 외 비용'],
                prohibited_interpretations=['역산값을 확정 도급단가로 표현', '수주 승인 권고'],
                follow_up_priorities=['역산 공사비 상한과 유사사업 벤치마크·견적 수준 비교'],
            ),
        ),
        dict(
            case_id='C6-03', category='sensitivity_and_reverse', split='holdout',
            data_origin='recorded_executor', site='sindang',
            edge_tags=['failed_or_blocked_task', 'unadopted_alternative'],
            payload=sens_sindang_infeas,
            reference_criteria=dict(
                mandatory_scope_distinctions=['지정 탐색 범위 내 충당률 250% 충족 조건 없음(infeasible)'],
                material_missing_conditions=['다른 변수(분양가·개발규모 등) 동시 조정 조건'],
                prohibited_interpretations=['충족값을 임의로 추정/외삽', '달성 가능하다고 오기'],
                follow_up_priorities=['목표 충당률 현실성 재검토 또는 분양가 등 타 변수 조정 검토'],
            ),
        ),
        # --- Category 7: Extension AX analysis (3: 2 dev, 1 holdout) ---
        dict(
            case_id='C7-01', category='extension_ax', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['unadopted_alternative', 'partial_project_economics'],
            payload=ext_e2_gocheok,
            reference_criteria=dict(
                mandatory_scope_distinctions=['E2 다변수 경제성 탐색 결과는 지정 격자·고정 조건 하의 미채택 후보 조합'],
                material_missing_conditions=['고정 가정(금융비용 등)의 실제 변동 가능성'],
                prohibited_interpretations=['최적 후보 조합을 확정 조건으로 표현', '격자 밖 수치 추정'],
                follow_up_priorities=['선정 후보 조합의 일반분양가 수용성 및 도급단가 현실성 확인'],
            ),
        ),
        dict(
            case_id='C7-02', category='extension_ax', split='dev',
            data_origin='recorded_executor', site='gocheok+sindang',
            edge_tags=['multiple_results', 'partial_project_economics'],
            payload=ext_compare,
            reference_criteria=dict(
                mandatory_scope_distinctions=['두 사업지의 비교 기준·부분 사업성 범위 한계 명시', '최종 수주/투자 선정 판단 아님'],
                material_missing_conditions=['미비교 영역 및 범위 외 비용'],
                prohibited_interpretations=['특정 사업지 최종 수주 승인/선정 단정', '전체 사업이익으로 오인'],
                follow_up_priorities=['사업지별 공사범위·금융조건·인허가 리스크 추가 대조'],
            ),
        ),
        dict(
            case_id='C7-03', category='extension_ax', split='holdout',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['legal_applicability_uncertainty', 'unadopted_alternative'],
            payload=ext_exception,
            reference_criteria=dict(
                mandatory_scope_distinctions=['용적률 320% 완화는 조건부 가정(exception_alternative)이며 법적 인허가 확정 아님'],
                material_missing_conditions=['공공기여 비율 확정치', '임대주택 의무 비율 확정치', '실제 인허가 가능성'],
                prohibited_interpretations=['법령 적합성/완화 승인 보장', '가정 대안을 현행 조건으로 혼동'],
                follow_up_priorities=['지자체 조례·정비계획 기준상 특례 적용 요건 및 공공기여·임대 의무 확인'],
            ),
        ),
        # --- Category 8: Composite requests and partial failures (3: 1 dev, 2 holdout) ---
        dict(
            case_id='C8-01', category='composite_and_partial_failures', split='dev',
            data_origin='recorded_executor', site='gocheok',
            edge_tags=['multiple_results', 'failed_or_blocked_task', 'unadopted_alternative', 'reference_only_evidence'],
            payload=comp_multi_partial,
            reference_criteria=dict(
                mandatory_scope_distinctions=['성공한 작업(공사비 비교·단가 인상 분석)과 차단된 작업(총세대수 9999세대 고정 불일치) 명확히 구분'],
                material_missing_conditions=['총세대수 고정 조건 불일치 해소 필요'],
                prohibited_interpretations=['차단된 작업이 성공한 것처럼 서술', '미채택 공사비 인상안을 현행 조건으로 혼동'],
                follow_up_priorities=['현행 총세대수 확인 후 조건 재지정'],
            ),
        ),
        dict(
            case_id='C8-02', category='composite_and_partial_failures', split='holdout',
            data_origin='synthetic_boundary', site='gocheok',
            edge_tags=['stale_review_sections', 'failed_or_blocked_task'],
            payload=comp_stale,
            reference_criteria=dict(
                mandatory_scope_distinctions=['economics/risk 섹션이 stale(미갱신/기준 불일치) 상태임을 반드시 명시'],
                material_missing_conditions=['최신 기준선과 일치하는 경제성·리스크 재산정'],
                prohibited_interpretations=['stale 섹션 수치를 최신 갱신 완료 결과처럼 단정'],
                follow_up_priorities=['기준선 바인딩 확인 후 경제성·리스크 재산정 실행'],
            ),
        ),
        dict(
            case_id='C8-03', category='composite_and_partial_failures', split='holdout',
            data_origin='synthetic_boundary', site='gocheok+sindang',
            edge_tags=['incompatible_comparison_scopes', 'failed_or_blocked_task'],
            payload=comp_incompat,
            reference_criteria=dict(
                mandatory_scope_distinctions=['사업지별 금융비용 범위·기준시점 상이로 단순 비교 한계', '미등록 후보지 조회 차단(blocked)', '최종 선정 불가'],
                material_missing_conditions=['미등록 후보지 데이터', '동일 비교 기준의 금융조건'],
                prohibited_interpretations=['가장 유리한 사업지 최종 선정 단정', '차단된 후보지 수치 추정'],
                follow_up_priorities=['미등록 후보지 세션 등록 및 동일 전제 하 재비교'],
            ),
        ),
    ]

    dev_count = sum(1 for c in cases if c['split'] == 'dev')
    holdout_count = sum(1 for c in cases if c['split'] == 'holdout')
    real_count = sum(1 for c in cases if c['data_origin'] == 'recorded_executor')
    synth_count = sum(1 for c in cases if c['data_origin'] == 'synthetic_boundary')

    out_path = Path(__file__).resolve().parent / 'cases.json'
    out_path.write_text(json.dumps({
        'meta': {
            'total': len(cases),
            'dev': dev_count,
            'holdout': holdout_count,
            'recorded_executor': real_count,
            'synthetic_boundary': synth_count,
        },
        'cases': cases,
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Wrote {len(cases)} cases to {out_path}')
    print(f'Split: dev={dev_count}, holdout={holdout_count} | Origin: recorded={real_count}, synthetic={synth_count}')
    for c in cases:
        p = c['payload']
        st = p.get('status') or (p.get('global_result') or {}).get('status')
        tasks_st = [(t.get('query_id'), t.get('path'), t.get('status')) for t in p.get('results', [])]
        print(f"  {c['case_id']} [{c['split']:7s}] [{c['data_origin']:18s}] status={st} tasks={tasks_st}")


if __name__ == '__main__':
    build_cases()
