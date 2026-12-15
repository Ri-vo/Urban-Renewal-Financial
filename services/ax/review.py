"""Standard integrated bid review: consume existing producers without adopting alternatives."""
import json
import logging
from copy import deepcopy
from decimal import Decimal

from services.data_adapter.service import digest
from services.x1_consumer.api import decimal_json
from services.review_ui.project_spatial_evidence import project_spatial_evidence
from services.x1_consumer.fixed_stress import metrics
from services.x1_consumer.comparison import _basis, _comparable_basis
from services.x1_consumer.sessions import SessionError

from .association import association_burden, LIMITATION
from .comparables import collect
from .diagnose import diagnose
from .economics import pf_reference, macro_reference, delta_rows, shortfall_timing
from services.review_ui.macro_evidence import NOTE as MACRO_NOTE
from .evidence import evidence, MARKET_FIELDS
from .preliminary import legal_evidence, preliminary_workflow
from .standard_economics import review_baseline, expected_review_baseline
from .expected_development import eligible_project_rate

LOGGER = logging.getLogger(__name__)


METRICS = {
    'revenue': ('일반분양 수입', 'KRW'),
    'cost_before_finance': ('금융비 전 지원 공사비', 'KRW'),
    'finance_cost': ('금융비용', 'KRW'),
    'scoped_margin_before_finance': ('금융비 전 부분 차액', 'KRW'),
    'scoped_margin_after_finance': ('금융비 후 부분 차액', 'KRW'),
    'construction_cost_coverage_ratio': ('직접공사비 충당률', 'ratio'),
    'construction_and_financing_cost_coverage_ratio': ('공사비·금융비 충당률', 'ratio'),
    'pre_financing_max_cash_shortfall': ('금융비 전 최대 부족액', 'KRW'),
    'maximum_cash_deficit': ('최대 자금부족액', 'KRW'),
    'first_shortfall_month': ('첫 자금부족 시점', 'month'),
    'pre_financing_max_shortfall_month': ('금융비 전 최대 부족 시점', 'month'),
    'maximum_cash_deficit_month': ('최대 자금부족 시점', 'month'),
}


def unavailable(reason, **extra):
    return dict(status='unavailable', reason=reason, **extra)


def attempt(fn):
    try:
        return fn()
    except SessionError as error:
        if error.code in ('risk_baseline_changed', 'session_not_found', 'ax_project_binding_mismatch'):
            raise
        return unavailable(error.code)
    except Exception as error:
        # A producer failure does not erase independent report sections.
        LOGGER.warning('AX report producer failed: %s', type(error).__name__)
        return unavailable('producer_failed')


def current_finance(view):
    run = view.get('result') or {}
    if (view.get('calculation_state') != 'current'
            or (run.get('binding') or {}).get('input_hash') != digest(view['request'])):
        return unavailable('eligible_current_run_required')
    return finance_section(run, 'current_session')


BASELINE_CASH_FLOW = {
    'additional_funding_required': ('추가 조달 필요액', 'KRW'),
    'remaining_funds': ('잔여 자금', 'KRW'),
    'closing_cash': ('기말 자금잔액', 'KRW'),
    'interest_paid': ('월별 이자비용 합계', 'KRW'),
    'first_shortfall_amount': ('첫 자금부족액', 'KRW'),
    'pre_financing_first_shortfall_month': ('금융비 전 첫 부족 시점', 'month'),
}


def finance_section(run, scope, *, standard_baseline=False):
    if not run or run.get('status') not in ('calculated', 'blocked_missing_inputs'):
        return unavailable((run or {}).get('reason') or 'eligible_finance_result_required', scope=scope)
    values = metrics(run)
    gaps = run.get('unavailable_metrics') or {}
    # X1 records ledger-wide dependencies under periods/project_cash_flow.
    inherited_gaps = {
        'pre_financing_max_cash_shortfall': 'project_cash_flow',
        'pre_financing_max_shortfall_month': 'project_cash_flow',
        'maximum_cash_deficit': 'periods',
        'closing_cash': 'periods',
        'interest_paid': 'periods',
        'first_shortfall_amount': 'periods',
        'first_shortfall_month': 'periods',
        'pre_financing_first_shortfall_month': 'project_cash_flow',
        'maximum_cash_deficit_month': 'periods',
        'construction_and_financing_cost_coverage_ratio': 'scoped_margin_after_finance',
    }
    fields = METRICS
    if standard_baseline:
        values['maximum_cash_deficit_month'], timing_status = shortfall_timing(run)
        fields = {**METRICS, **BASELINE_CASH_FLOW}
    rows = []
    for key, (label, unit) in fields.items():
        value = None if key in gaps else values.get(key)
        gap = gaps.get(key) or gaps.get(inherited_gaps.get(key)) or {}
        if (standard_baseline and timing_status == 'no_shortfall'
                and key in ('first_shortfall_month', 'maximum_cash_deficit_month')):
            rows.append(dict(metric=key, label=label, unit=unit, value=None,
                             status='not_applicable', reason='no_modeled_cash_shortfall', missing_inputs=[]))
            continue
        rows.append(dict(metric=key, label=label, unit=unit, value=value,
                         status='supported' if value is not None else 'unavailable',
                         reason=None if value is not None else gap.get('reason') or run.get('reason') or 'metric_unavailable',
                         missing_inputs=gap.get('missing_inputs', []) if value is None else []))
    usable = sum(row['value'] is not None for row in rows)
    return dict(status='supported' if usable == len(rows) else 'partial' if usable else 'unavailable',
                scope=scope, binding=run.get('binding'), rows=rows,
                missing_inputs=run.get('missing_inputs', []),
                unavailable_metrics=gaps, semantic_reason=run.get('semantic_reason'),
                limitations=run.get('limitations', []),
                periods=run.get('periods'), pre_financing_summary=run.get('pre_financing_summary'),
                finance_cost_scenarios=run.get('finance_cost_scenarios'))


def development_rows(plan, quantity, scope):
    """Flatten existing C1 values without recomputing or inferring unknowns."""
    q = quantity or {}
    values = q.get('values') or {}
    specs = (
        ('total_units', '총세대수', 'units'),
        ('general_sale_units', '일반분양 세대수', 'units'),
        ('member_units', '조합원·보류지 세대수', 'units'),
        ('rental_units', '임대 세대수', 'units'),
        ('legal_site_area_m2', '법정 대지면적', 'm2'),
        ('total_gfa_m2', '총연면적', 'm2'),
        ('far_counted_gfa_m2', '용적률 산입 연면적', 'm2'),
        ('mathematical_far_percent', '산술 용적률', 'percent'),
        ('bcr_percent', '건폐율', 'percent'),
        ('construction_basis_area_m2', '공사비 산정 면적', 'm2'),
    )
    return [dict(field=key, label=label, value=values.get(key), unit=unit, scope=scope,
                 status='available' if values.get(key) is not None else 'unavailable',
                 reason=(q.get('issues') or {}).get(key) if values.get(key) is not None else
                        (q.get('issues') or {}).get(key, 'quantity_unavailable'),
                 evidence_status=q.get('evidence_status', plan.get('evidence_status')),
                 evidence_ids=q.get('evidence_ids', plan.get('evidence_ids')),
                 source_version=q.get('source_version', plan.get('source_version')),
                 reference_date=q.get('reference_date', plan.get('reference_date')),
                 plan_id=q.get('plan_id', plan.get('plan_id')),
                 input_snapshot_hash=q.get('input_snapshot_hash'))
            for key, label, unit in specs]


def contract_rows(comparisons):
    rows = []
    for purpose, fields in (
        ('construction_cost', (('total_construction_cost_krw', '공사비 총액', 'KRW'),
                               ('unit_rate_p50_krw_m2', '대표 공사비 단가', 'KRW/m2'))),
        ('construction_duration', (('base_months_p50', '대표 공사기간', 'month'),)),
    ):
        item = (comparisons.get(purpose) or {}).get('evidence') or {}
        classification = item.get('classification', 'unavailable')
        eligible = classification in ('direct_contract_evidence', 'supported_benchmark', 'reference_only')
        for key, label, unit in fields:
            value = item.get(key) if eligible else None
            rows.append(dict(purpose=purpose, field=key, label=label, value=value, unit=unit,
                             status=classification if value is not None else 'unavailable',
                             scope='reference_not_adopted', source_ref=item.get('source_ref'),
                             edition=item.get('edition') or item.get('benchmark_version'),
                             reference_date=item.get('as_of'), sample_n=item.get('sample_n'),
                             area_basis=item.get('area_basis'), vat_basis=item.get('vat_basis'),
                             duration_semantics=item.get('duration_semantics'),
                             requires_user_confirmation=item.get('requires_user_confirmation'),
                             limitations=item.get('limitations', [])))
            if purpose == 'construction_cost' and key == 'unit_rate_p50_krw_m2':
                cohort = (comparisons.get(purpose) or {}).get('benchmark_cohort') or {}
                rows[-1]['cohort_ref'] = cohort.get('cohort_ref')
    return rows


def candidate_development(candidate):
    # Only candidate development inputs and provenance cross this boundary.
    # Economic metrics (including outcomes) are exclusively candidate_economics.
    request = candidate.get('candidate_request') or {}
    if not request:
        return dict(status=candidate.get('status', 'unavailable'), reason=candidate.get('reason'),
                    missing_inputs=candidate.get('missing_inputs', []))
    quantity = candidate.get('quantity')
    return dict(status='available' if quantity else 'partial', scope='unadopted_preliminary_candidate',
                binding=candidate.get('binding'), plan=request.get('plan'), quantity=quantity,
                schedule=request.get('project_schedule'), construction_duration=candidate.get('construction_duration'),
                price_rows=(request.get('scenario') or {}).get('price_rows'),
                price_basis=(candidate.get('assumptions') or {}).get('sale_prices'),
                assumptions=candidate.get('assumptions', {}), evidence=candidate.get('evidence'),
                legal=candidate.get('legal'), legal_constraint_application=candidate.get('legal_constraint_application', []),
                missing_inputs=candidate.get('missing_inputs', []),
                limitations=candidate.get('limitations', []),
                economics_section='candidate_economics')


def next_checks(discovery, candidate, risk):
    rows = [dict(item, producer='#412', scope='current_session')
            for item in risk.get('research_priorities', [])]
    # A fresh different edition is retained only as a reference, never merged.
    found = discovery.get('reference_only') or discovery
    scope = 'different_snapshot_reference' if 'reference_only' in discovery else 'current_session'
    for field in found.get('missing_fields', []):
        rows.append(dict(producer='#408', scope=scope, field=field, state='unconfirmed',
                         reason='evidence_missing', binding=found.get('binding')))
    for field in found.get('unsupported_fields', []):
        rows.append(dict(producer='#408', scope=scope, field=field, state='unsupported',
                         reason='evidence_field_unsupported', binding=found.get('binding')))
    for conflict in found.get('conflicts', []):
        rows.append(dict(producer='#408', scope=scope, field=conflict.get('field'),
                         state=conflict.get('status'), reason=conflict.get('reason'),
                         evidence=conflict, binding=found.get('binding')))
    for field in candidate.get('missing_inputs', []):
        rows.append(dict(producer='#410', scope='unadopted_preliminary_candidate', field=field,
                         state='unconfirmed', reason='candidate_input_missing',
                         binding=candidate.get('binding')))
    return rows


STATUS_LABELS = {
    'supported': '산정 가능', 'available': '자료 확보', 'partial': '일부 자료 확보',
    'unavailable': '자료 부족 또는 미산정', 'blocked': '산정 조건 부족',
    'insufficient_data': '비교 표본 또는 근거 부족', 'insufficient_evidence': '근거 부족',
    'reference_only': '참고 자료 (미채택)', 'not_requested': '별도 대안 미구성',
    'unsupported': '지원 범위 외', 'unsupported_scope': '지원 대상 범위 외',
    'not_applicable': '해당 없음',
    'conflicting': '자료 상충', 'unconfirmed': '미확인',
    'assumed': '가정값', 'observed': '관측 자료',
    'solved': '탐색 범위 내 조건 충족', 'all_feasible': '탐색 범위 전체 충족',
    'infeasible': '탐색 범위 내 충족값 없음', 'incomplete': '탐색 미완료',
    'direct_contract_evidence': '직접 계약 근거', 'supported_benchmark': '비교 사례 근거',
    'conditional': '조건부 참고', 'applied_conditional': '조건부 대안에만 반영',
    'failed': '조회 또는 산정 실패', 'review_required': '추가 확인 필요',
    'comparison_basis_unconfirmed': '비교 기준 미확인',
    'reference_difference': '참고 자료와 차이 있음',
    'updated': '갱신 완료', 'retained': '기존 결과 유지', 'unchanged': '변경 없음',
    'calculated': '산정 완료',
}
REASON_LABELS = {
    'macro_producer_not_connected': '기준·시장금리 자료 연결 미완료',
    'macro_database_mode_unavailable': '금리 자료를 현재 조회할 수 없음',
    'macro_retrieval_failed': '기준·시장금리 자료 조회 실패',
    'macro_observations_unavailable': '조회 기간 내 금리 관측 자료 없음',
    'macro_indicators_incomplete': '일부 참고금리 관측 자료 없음',
    'macro_history_incomplete': '금리 변화량 비교를 위한 과거 관측 자료 부족',
    'association_comparison_binding_required': '비교 기준 및 대안 확인 필요',
    'association_revenue_or_cost_unavailable': '비교 가능한 일반분양 수입 또는 공사비 확인 필요',
    'association_finance_cost_not_comparable': '금융비용 비교 불가: 금융비 제외 부분 변화',
    'association_no_eligible_alternatives': '비교 가능한 대안 없음',
    'finance_cost_scope_unresolved': '금융비용의 포함 범위 확인 필요',
    'finance_cost_range_only': '금융비용은 범위만 확보됨',
    'finance_cost_excluded': '금융비용 제외 조건',
    'eligible_current_run_required': '현재 조건의 유효한 경제성 계산 필요',
    'eligible_finance_result_required': '유효한 경제성 계산 결과 부족',
    'notice_maximum_price_reference_only': '비교 공고 최고가는 가상 참고값이며 예상 분양수입으로 사용하지 않음',
    'candidate_comparison_basis_unconfirmed': '기준안과 대안의 계산 범위·조건 일치 여부 미확인',
    'conditional_schedule_rate_previews_require_eligible_inputs': '일정·금리 영향 분석에 필요한 조건 확인 필요',
    'live_result_only_not_archived': '현재 검토 결과이며 장기 보관이 확인되지 않음',
    'project_identity_conflict': '사업지 식별 자료 상충',
    'producer_failed': '해당 자료 조회 또는 산정 실패',
    'market_retrieval_failed': '지역 시장 자료 조회 실패',
    'area_comparison_retrieval_failed': '전용면적별 시장 비교 조회 실패',
    'district_missing_or_invalid': '비교 대상 시군구 확인 필요',
    'region_missing': '지역 식별 정보 부족',
    'region_or_identity_unconfirmed': '지역 또는 사업지 식별 미확인',
    'contract_history_retrieval_failed': '도급계약 이력 조회 실패',
    'direct_contract_not_benchmark': '직접 계약 근거이므로 통계 집계 표본에 해당하지 않음',
    'benchmark_cohort_not_linked': '공사비 단가 산정에 사용된 비교 사례 목록 미확인',
    'benchmark_cohort_members_missing_or_incompatible': '공사비 비교 사례 일부 누락 또는 산정 기준 불일치',
    'benchmark_cohort_after_reference_date': '검토 기준일 이후 자료는 기존 비교에 포함하지 않음',
    'target_total_gfa_missing': '사업지 총연면적 미확인: 규모 유사 사례 순위 산정 불가',
    'reviewed_supply_snapshot_unavailable': '검토된 공급 자료 판본 조회 불가',
    'reviewed_supply_retrieval_failed': '검토된 공급 자료 조회 실패',
    'no_eligible_initial_supply': '조회 범위에 비교 가능한 신규 분양 사례 없음',
    'market_database_unavailable': '시장 자료 조회 불가',
    'market_edition_incomplete': '시장 자료 판본 구성 불완전',
    'market_read_failed': '공급 공고 탐색 실패',
    'retained_disclosures_unavailable': '도급계약 공시 조회 실패',
    'session_source_snapshot_changed': '기준안과 자료 기준이 달라 이번 검토에 반영하지 않음',
    'finance_cost_shock_basis_unavailable': '확인 가능한 금융비용 금액 또는 월별 이자 조건 부족',
    'finance_cost_shock_no_positive_change': '증가시킬 양의 금융비용 금액 없음',
    'finance_cost_shock_replay_failed': '변경 금융비용 계산 결과 확인 불가',
    'finance_cost_shock_unavailable': '금융비용 변화 산정 불가',
    'construction_shock_unavailable': '공사비 변화 산정 불가',
    'compensation_revenue_or_cost_unavailable': '분양수입 또는 공사비 비교 조건 부족',
    'compensation_revenue_basis_changed': '분양수입 비교 기준 불일치',
    'compensation_finance_cost_unavailable': '금융비용 비교 조건 부족',
    'compensation_margin_unavailable': '기존 부분 차액 산정 불가',
    'compensation_no_positive_cost_change': '보전이 필요한 양의 비용 증가 없음',
    'compensation_candidate_replay_failed': '보전 후보 재계산에서 목표 또는 비용 조건 불일치',
    'complete_general_sale_prices_required': '전체 일반분양 물량·가격 및 수입 산정 기준 확인 필요',
    'construction_duration_payment_basis_unavailable': '기존 공사비 지급 패턴 또는 일정 확인 필요',
    'goal_metric_unavailable': '목표 지표 산정 조건 부족',
    'canonical_calculation_pending': '현재 검토 조건 계산 중',
    'invalid_run_binding': '현재 검토 조건과 계산 결과가 일치하지 않음',
    'source_state_requires_explicit_refresh_or_fallback_selection': '검토에 사용한 자료 갱신 또는 대체 자료 확인 필요',
    'candidate_finance_same_as_baseline': '기준안과 동일한 계산 입력',
    'no_modeled_cash_shortfall': '산정한 기간 내 자금부족 없음',
    'metric_unavailable': '산정에 필요한 자료 또는 조건 부족',
    'quantity_unavailable': '개발 물량 산정 자료 부족',
    'evidence_missing': '원천 자료 확인 필요',
    'candidate_input_missing': '대안 구성에 필요한 조건 확인 필요',
    'comparison_evidence_unavailable': '비교 기준을 충족하는 자료 부족',
    'legal_evidence_unavailable': '사업지 관련 법령 근거 확인 필요',
    'explicit_balance_period_rate_and_linked_interest_required': '차입잔액·기간·금리 및 연동 이자 확인 필요',
    'evidence_field_unsupported': '현재 제공하는 자료 조사 범위에 포함되지 않음',
    'missing_input': '계산에 필요한 입력 자료 부족',
    'no_rate_in_returned_page': '조회 범위에 확인 가능한 PF 금리 없음',
    'verified_member_count_and_allocation_assumptions_required': '조합원 수와 균등 배분 가정 확인 필요',
    'association_component_unavailable_or_inconsistent': '수입·비용의 비교 금액 또는 기준 불일치',
    'current_core_totals_available': '현재 조건에 주요 경제지표가 확보되어 별도 개발 가정 미구성',
    'missing_baseline_inputs': '기준 사업수지 산정에 필요한 입력 자료 부족',
    'risk_baseline_not_calculable': '현재 검토 조건의 기준 사업수지를 산정할 수 없음',
    'not_executed': '미실행',
    'incomplete_budget': '탐색 시간 한도 초과로 중단됨',
    'candidate_budget_exhausted': '후보 평가 시간 한도 초과로 중단됨',
    'execution_budget_exhausted': '실행 시간 한도 초과로 중단됨',
    'no_feasible_candidate': '탐색 범위 내 목표 충족 후보 없음',
}
ASSUMPTION_ORIGIN_LABELS = {
    'ax_default_scenario': '기본 민감도 시나리오',
    'ax_default_largest_volume_row_10_percent_decrease': '최대 물량 주택형 분양가 -10% 가정',
    'standard-economic-reference-1': '표준 경제성 검토 기준',
    'explicit_user_scenario': '사용자 지정 가정',
}
SEARCH_VALUE_LABELS = {
    'bounded_exhaustive_grid': '제한 범위 격자 탐색',
    'analytical_compensation': '해석적 보전 산정',
    'complete': '범위 내 전체 탐색 완료',
    'incomplete': '탐색 미완료',
    'complete_feasible': '탐색 완료 · 목표 충족 후보 발견',
    'complete_infeasible': '탐색 완료 · 목표 충족 후보 없음',
    'incomplete_unavailable': '일부 후보 산정 불가 · 탐색 미완료',
    'candidate_calculation_failed': '후보 계산 실패 · 탐색 미완료',
    'partial': '일부 구간 탐색 완료',
    'not_executed': '미실행',
    'feasible': '목표 충족 후보 발견',
    'infeasible': '탐색 범위 내 충족 후보 없음',
    'missing_baseline_inputs': '기준 사업수지 입력 부족',
    'incomplete_budget': '탐색 시간 한도 초과',
}
SCENARIO_LABELS = {
    'construction_cost': '공사비 변동', 'sale_price': '일부 주택형 분양가격 변동',
    'schedule': '일정 변동', 'interest_rate': '금리 변동',
    'finance_cost': '금융비용 변동', 'sale_price_level': '비용 증가분 보전 분양가',
    'construction_duration': '공사기간 연장',
    'sale_price_level_construction_cost': '공사비 증가분 보전 분양가',
    'sale_price_level_finance_cost': '금융비용 증가분 보전 분양가',
}


def finance_shock_label(terms):
    """Display the changed input separately from the resulting total cost change."""
    terms = terms or {}
    shock = terms.get('source_finance_shock') or terms
    target = shock.get('shock_target')
    actual = shock.get('actual_finance_cost_change_percent')
    if target not in ('interest_paid', 'finance_cost') or actual is None:
        return None
    subject = '이자비용' if target == 'interest_paid' else '총금융비용'
    fixed = ' (수수료 고정)' if target == 'interest_paid' else ''
    return (f"{subject} +{shock['increase_percent']}% 가정{fixed}; "
            f"총금융비용 재계산 결과 +{Decimal(actual):.2f}%")


# Presentation metadata only. Keep all original IDs, values, units and evidence
# in the wire contract; #414 chooses formatting and renders the detail fields.
METRIC_DISPLAY = {
    'revenue': ('일반분양 수입', '일반분양 물량과 분양가로 산정한 수입입니다. 실제 계약 실적이나 전체 사업 수입은 아닙니다.'),
    'cost_before_finance': ('공사비(금융비용 제외)', '현재 조건에서 산정한 공사비입니다. 도급계약금액이나 전체 사업비와는 다릅니다.'),
    'finance_cost': ('금융비용', '현재 금융조건으로 산정한 비용입니다. 실제 차입약정의 확정 비용은 아닙니다.'),
    'scoped_margin_before_finance': ('일반분양 수입 − 공사비', '일반분양 수입에서 공사비를 뺀 금액입니다. 금융비용·기타 사업비는 제외되며, 전체 사업이익은 아닙니다.'),
    'scoped_margin_after_finance': ('일반분양 수입 − 공사비·금융비용', '일반분양 수입에서 공사비와 금융비용을 뺀 금액입니다. 전체 사업이익은 아닙니다.'),
    'construction_cost_coverage_ratio': ('직접공사비 충당률', '일반분양 수입을 직접공사비로 나눈 비율입니다.'),
    'construction_and_financing_cost_coverage_ratio': ('공사비·금융비 충당률', '일반분양 수입을 공사비와 금융비용 합계로 나눈 비율입니다.'),
    'pre_financing_max_cash_shortfall': ('금융 반영 전 최대 자금부족액', '금융 반영 전 월별 자금부족액의 최댓값입니다. 확정 차입액은 아닙니다.'),
    'maximum_cash_deficit': ('최대 자금부족액', '월별 자금부족액의 최댓값입니다. 실제 조달약정액은 아닙니다.'),
    'first_shortfall_month': ('첫 자금부족 시점', '처음 자금이 부족해지는 사업 월차입니다.'),
    'pre_financing_max_shortfall_month': ('금융 반영 전 최대 부족 시점', '금융 반영 전 자금부족액이 가장 큰 사업 월차입니다.'),
    'maximum_cash_deficit_month': ('최대 자금부족 시점', '자금부족액이 가장 큰 사업 월차입니다.'),
    'additional_funding_required': ('추가 조달 필요액', '현재 자금수지에서 추가로 필요한 조달액입니다.'),
    'remaining_funds': ('잔여 자금', '현재 산정 범위의 잔여 자금입니다. 전체 사업이익은 아닙니다.'),
    'closing_cash': ('기말 자금잔액', '산정 기간 종료 시점의 자금잔액입니다.'),
    'interest_paid': ('월별 이자비용 합계', '산정 기간의 이자 합계입니다. 수수료를 포함한 총금융비용과는 다릅니다.'),
    'first_shortfall_amount': ('첫 자금부족액', '첫 자금부족 월의 부족액입니다.'),
    'pre_financing_first_shortfall_month': ('금융 반영 전 첫 부족 시점', '금융 반영 전 처음 자금이 부족해지는 사업 월차입니다.'),
    'association_burden_change': ('조합 측 부담 변화', '다른 조건을 고정하고 일반분양 수입·공사비·비교 가능한 금융비용으로 산정한 부담 변화입니다. 실제 분담금은 아닙니다.'),
}
FIELD_LABELS = {
    'total_units': '총세대수', 'allocations': '주택 배정', 'areas': '면적',
    'reference_date': '자료 기준일', 'general_sale_units': '일반분양 세대수',
    'general_sale': '일반분양', 'member_units': '조합원·보류지 세대수',
    'member_including_reserved': '조합원·보류지', 'rental_units': '임대 세대수',
    'rental': '임대', 'legal_site_area_m2': '법정 대지면적', 'total_gfa_m2': '총연면적',
    'far_counted_gfa_m2': '용적률 산입 연면적', 'mathematical_far_percent': '계산 용적률',
    'bcr_percent': '건폐율', 'construction_basis_area_m2': '공사비 산정 면적',
    'development_plan': '개발계획', 'housing_models': '주택형별 구성',
    'total_gfa': '총연면적', 'sale_prices': '분양가격', 'general_sale_revenue': '일반분양 수입',
    'public_sale_revenue': '일반분양 수입', 'price_rows': '주택형·층별 분양가격',
    'construction_start': '착공 예정일', 'construction_end': '준공 예정일',
    'construction_rate_krw_m2': '공사비 단가', 'construction_total_krw': '공사비 총액',
    'supply_announcements': '분양 공고', 'construction_contract': '도급계약',
    'construction_cost_amendment': '도급계약 변경', 'construction': '공사비 산정 조건',
    'construction_cost': '공사비', 'construction.vat_basis': '공사비 부가가치세 포함 여부',
    'construction_semantics': '공사비 산정 범위', 'semantic_scope': '수입·비용 산정 범위',
    'construction_duration': '공사기간', 'development_scale': '개발 규모',
    'sale_price': '분양가격', 'general_sale.vat_basis': '분양수입 부가가치세 포함 여부',
    'project_schedule': '사업 일정', 'schedule': '사업 일정', 'finance': '금융 조건',
    'finance_cost': '금융비용', 'interest_rate': '적용 금리',
    'current_calculation': '현재 검토 조건의 사업수지 계산',
    'project_identity': '사업지 식별 정보', 'project_name': '사업명',
    'name': '사업명', 'address': '소재지', 'district': '시군구',
    'project_type': '사업 유형', 'project_stage': '추진 단계', 'stage': '추진 단계',
    'total_construction_cost_krw': '공사비 총액', 'unit_rate_p50_krw_m2': '비교 공사비 단가',
    'base_months_p50': '비교 공사기간', 'association_revenue': '조합 수입',
    'association_expenditure': '조합 지출', 'pre_development_valuation': '종전자산 평가액',
    'post_development_valuation': '종후자산 평가액', 'official_proportional_rate': '공식 비례율',
    'approval_history': '인가 이력',
}
SCOPE_LABELS = {
    'current_session': '현재 검토 조건(기준안)',
    'expected_report': '예상 사업안',
    'current_session_plan': '기준안 개발계획', 'baseline': '기준안',
    'current_session_only': '기준안', 'detached_report_current_inputs': '현재 검토 조건으로 계산한 기준안',
    'unadopted_preliminary_candidate': '검토용 개발 대안(미채택)',
    'unadopted_economic_alternative': '검토용 경제조건 대안(미채택)',
    'economic_alternative_comparison': '기준안·대안 비교',
    'reference_not_adopted': '참고 자료(미반영)', 'different_snapshot_reference': '자료 기준이 다른 참고 자료',
    'project_review_basic_information': '공개 사업 현황 자료',
    'regional_reference_only': '지역 참고 자료', 'unverified_reference_only': '사업지 관련 여부 미확인 참고 자료',
    'national_reference_only': '전국 참고 지표', 'returned_page_only': '일부 조회 결과',
}
UNIT_LABELS = {'KRW': '원', 'KRW/m2': '원/㎡', 'm2': '㎡', 'month': '개월 또는 사업 월차',
               'units': '세대', 'percent': '%', 'annual_percent': '연 %', 'ratio': '비율',
               'KRW_per_member': '원/인', 'date': '날짜'}
PRIORITY_LABELS = {'P1': '우선 확인', 'P2': '추가 확인', 'P3': '참고 근거 확인'}
CHECK_LIMITATIONS = {
    'All other required inputs must also be available.': '다른 필수 조건도 확보되어야 산정할 수 있습니다.',
    'Metric-specific dependency not returned by the current engine.': '어떤 지표에 영향을 주는지는 확인되지 않았습니다.',
    'Related existing engine gaps; this evidence check alone does not resolve them.': '이 자료만 확인한다고 관련 지표가 산정되는 것은 아닙니다.',
}


def field_label(field):
    if not isinstance(field, str):
        return '세부 자료 확인'
    if field in METRIC_DISPLAY:
        return METRIC_DISPLAY[field][0]
    return FIELD_LABELS.get(field, '세부 자료 확인')


def reason_label(reason):
    return REASON_LABELS.get(reason, '상세 근거에서 산정 제한 확인 필요') if isinstance(reason, str) else '상세 근거에서 산정 제한 확인 필요'


def display_row(row):
    """Add reader-facing explanations; original typed values remain intact."""
    out = dict(row)
    state = row.get('status') or row.get('state') or row.get('analysis_status')
    if isinstance(state, str):
        out['display_status'] = STATUS_LABELS.get(state, '상세 근거 확인 필요')
    reason = row.get('reason')
    if reason:
        out['display_reason'] = (REASON_LABELS.get(reason, '상세 근거 및 산정 제한 확인 필요')
                                 if isinstance(reason, str) else '상세 근거 및 산정 제한 확인 필요')
    metric = row.get('metric')
    if isinstance(metric, str) and metric in METRICS:
        out.setdefault('label', METRICS[metric][0])
    field = row.get('field')
    identifier = metric if isinstance(metric, str) else field
    if isinstance(identifier, str):
        label = (METRIC_DISPLAY[identifier][0] if identifier in METRIC_DISPLAY else
                 row.get('label') or field_label(identifier))
        out['display_label'] = label
        if identifier in METRIC_DISPLAY:
            # Existing report consumers can continue using label; Snapshot is untouched.
            out['label'] = label
        if identifier in METRIC_DISPLAY:
            out['display_definition'] = METRIC_DISPLAY[identifier][1]
    elif isinstance(row.get('label'), str):
        out['display_label'] = row['label']
    origin = row.get('assumption_origin')
    if isinstance(origin, str):
        out['display_assumption_origin'] = ASSUMPTION_ORIGIN_LABELS.get(origin, '표준 검토 조건')
    for key in ('scope', 'producer_scope'):
        value = row.get(key)
        if isinstance(value, str):
            out['display_' + key] = SCOPE_LABELS.get(value, '상세 적용 범위 확인')
    if isinstance(row.get('unit'), str):
        out['display_unit'] = UNIT_LABELS.get(row['unit'], '상세 단위 확인')
    if isinstance(row.get('priority'), str):
        out['display_priority'] = PRIORITY_LABELS.get(row['priority'], '추가 확인')
    for key in ('missing_inputs', 'affected_metrics', 'related_missing_inputs'):
        values = row.get(key)
        if isinstance(values, (list, tuple)):
            out['display_' + key] = list(dict.fromkeys(field_label(value) for value in values))
    if isinstance(row.get('reasons'), (list, tuple)):
        out['display_reasons'] = list(dict.fromkeys(reason_label(value) for value in row['reasons'] if value))
    if isinstance(row.get('limitation'), str) and row['limitation'] in CHECK_LIMITATIONS:
        out['display_limitation'] = CHECK_LIMITATIONS[row['limitation']]
    if isinstance(row.get('kind'), str) and row['kind'] in SCENARIO_LABELS:
        out['scenario_label'] = SCENARIO_LABELS[row['kind']]
    if label := finance_shock_label(row.get('terms')):
        out['finance_shock_label'] = label
        if row.get('kind') == 'finance_cost':
            out['scenario_label'] = label
        elif row.get('kind') == 'sale_price_level':
            out['scenario_label'] = '비용 증가분 보전 분양가 — ' + label
    # Nested economic comparisons and association results have their own scope
    # and missing-data reasons; decorate copies, never rewrite source evidence.
    for key in ('comparison', 'components', 'goal_checks'):
        values = row.get(key)
        if isinstance(values, list):
            out['display_' + key] = [display_row(value) for value in values if isinstance(value, dict)]
    if isinstance(row.get('per_member'), dict):
        out['display_per_member'] = dict(display_row(row['per_member']),
            display_label='조합원당 부담 균등 환산',
            display_definition='부분 부담 변화를 확인된 조합원 수로 균등 배분한 참고값입니다. 실제 분담금은 아닙니다.')
    return out


def priority_checks(rows, limit=5):
    """Select representative existing checks, not new dependencies or a bid score."""
    rank = {'P1': 0, 'P2': 1, 'P3': 2}
    indexed = [(index, row) for index, row in enumerate(rows, 1)
               if isinstance(row.get('field'), str) and row.get('state') != 'unsupported']
    indexed.sort(key=lambda item: (rank.get(item[1].get('priority'), 3),
                                   field_label(item[1]['field']) == '세부 자료 확인', item[0]))
    selected, seen = [], set()
    if limit <= 0:
        return selected
    for index, row in indexed:
        key = (row.get('scope'), row['field'])
        if key in seen:
            continue
        seen.add(key)
        selected.append(dict(row, source_check_row=index,
                             display_action=field_label(row['field']) + ' 확인',
                             display_limitation=CHECK_LIMITATIONS.get(str(row.get('limitation')),
                                 '관련 지표와 다른 필수 조건도 함께 확인해야 합니다.')))
        if len(selected) >= limit:
            break
    return selected


def review_highlights(sections):
    """Project a few available facts with the original status and calculation scope."""
    rows = []
    for row in sections['profile']['rows']:
        if row.get('field') == 'total_units' and row.get('value') is not None:
            rows.append(dict(row, source_table_id='project_profile'))
            break
    for row in contract_rows(sections['comparisons']):
        if row.get('value') is not None and row.get('field') in ('unit_rate_p50_krw_m2', 'base_months_p50'):
            rows.append(dict(row, source_table_id='contract_benchmark'))
    for table_id, section_key in (('current_economics', 'economics'), ('candidate_economics', 'candidate_economics')):
        section = sections[section_key]
        for row in section.get('rows', []):
            if row.get('metric') in ('revenue', 'cost_before_finance', 'finance_cost',
                                     'scoped_margin_before_finance', 'scoped_margin_after_finance',
                                     'maximum_cash_deficit') and row.get('value') is not None:
                rows.append(dict(row, scope=section.get('scope'), source_table_id=table_id))
    return rows


def standard_evidence(comparison):
    """Select existing typed evidence for display, without new market comparisons."""
    market = (comparison.get('market') or {}).get('area_comparison') or {}
    contracts = comparison.get('construction_cost') or {}
    history = contracts.get('contract_history') or {}
    area_rows, supply_rows, contract_history_rows = [], [], []
    for row in market.get('rows', []):
        old, new = row.get('old') or {}, row.get('new') or {}
        area = dict(area_min_m2=row['area_min_m2'],
                    area_max_exclusive_m2=row['area_max_exclusive_m2'])
        area_rows.append(dict(area, old_count=old.get('transaction_count'),
            new_count=new.get('transaction_count'),
            old_median_krw=(old.get('price_krw') or {}).get('median'),
            new_median_krw=(new.get('price_krw') or {}).get('median'),
            old_price_distribution_krw=old.get('price_krw'),
            new_price_distribution_krw=new.get('price_krw'),
            old_complex_count=old.get('complex_count'), new_complex_count=new.get('complex_count'),
            all_transactions=row.get('all_transactions'),
            old=old, new=new, median_difference_krw=row.get('median_difference_krw'),
            median_difference_krw_per_m2=row.get('median_difference_krw_per_m2'),
            median_difference_pct=row.get('median_difference_pct'),
            status='reference_only' if row.get('median_difference_krw') is not None
                   else 'insufficient_data'))
        for item in row.get('supply', []):
            supply_rows.append(dict(area, **item))
    for item in history.get('histories', []):
        chain = item.get('observations') or []
        if chain:
            contract_history_rows.append(dict(
                project_name=chain[0].get('project_name'), issuer=chain[0].get('issuer'),
                initial=chain[0], latest_retained=chain[-1],
                relationship=item.get('relationship'), links=item.get('links'),
                amount_change=item.get('amount_change'),
                issuer_amount_change=item.get('issuer_amount_change'),
                unit_rate_change=item.get('unit_rate_change'),
                unit_rate_reason=item.get('unit_rate_reason'), reasons=item.get('reasons'),
                status=item.get('state')))
    return dict(market_area_rows=area_rows, supply_rows=supply_rows,
                contract_history_rows=contract_history_rows,
                market_state=market.get('state'), contract_state=history.get('state'))


def scenario_rows(item):
    """Read the three existing Risk result shapes; do not run any calculation."""
    if item.get('comparison'):
        return item['comparison']
    reply = item.get('result') or {}
    stress = reply.get('result') or {}
    if stress.get('state') == 'calculated':
        reasons = stress.get('metric_reasons') or {}
        before, after, delta = (stress.get(k) or {} for k in ('baseline', 'stress', 'delta'))
        return [dict(metric=k, baseline=before.get(k) if not reasons.get(k) else None,
                     alternative=after.get(k) if not reasons.get(k) else None,
                     delta=delta.get(k) if not reasons.get(k) else None,
                     unit=unit, reason=reasons.get(k) or
                     ('metric_unavailable' if before.get(k) is None or after.get(k) is None else None))
                for k, (_, unit) in METRICS.items()]
    points = reply.get('points') or []
    if len(points) == 1 and points[0].get('state') == 'calculated':
        return [dict(row, metric=k, unit=METRICS[k][1])
                for k, row in (points[0].get('metrics') or {}).items()
                if k in METRICS and isinstance(row, dict)]
    return []


def compare_development_finance(view, candidate, economics):
    """Share the same eligibility and notice-reference exclusions in direct and report paths."""
    request = view['request']
    plan = request['plan']
    candidate_finance = (dict(status='not_requested', reason=candidate['reason'])
                         if candidate['status'] == 'not_requested' else
                         attempt(lambda: finance_section(candidate.get('finance'), 'unadopted_preliminary_candidate')))
    # Notice maxima are a distinct hypothetical valuation, never a supported
    # report revenue basis. Keep only independent cost rows in that case.
    if (candidate.get('assumptions') or {}).get('sale_prices', {}).get('basis') == 'comparable_notice_max_advertised_price':
        for row in candidate_finance.get('rows', []):
            if row['metric'] != 'cost_before_finance':
                row.update(value=None, status='unavailable', reason='notice_maximum_price_reference_only')
        candidate_finance.update(periods=None, pre_financing_summary=None, finance_cost_scenarios=None,
                                 status='partial' if any(row['value'] is not None for row in
                                                         candidate_finance.get('rows', [])) else 'unavailable')
        # Mirror the row-level exclusions in the canonical gap contract.
        gaps = dict(candidate_finance.get('unavailable_metrics') or {})
        for row in candidate_finance.get('rows', []):
            if row['reason'] == 'notice_maximum_price_reference_only':
                gaps[row['metric']] = dict(reason=row['reason'], missing_inputs=row['missing_inputs'])
        candidate_finance['unavailable_metrics'] = gaps
    if candidate.get('notice_price_ceiling_revenue_krw') is not None:
        candidate_finance['notice_price_reference'] = dict(
            value=candidate['notice_price_ceiling_revenue_krw'], unit='KRW',
            status='reference_only', basis='comparable_notice_maximum_price_hypothesis',
            limitation='Not approved or verified general sale revenue.')
    # The preliminary producer already ran Finance. Consume only its existing eligible
    # result; do not rerun its unadopted candidate or conflate it with the current run.
    candidate_finance['comparison_to_current'] = []
    candidate_request = candidate.get('candidate_request') or {}
    compatible = False
    if (candidate_request and candidate_finance.get('binding') and economics.get('binding')
            and candidate_request.get('plan', {}).get('site_id') == plan['site_id']
            and (candidate_request.get('p33_construction_total') is None) ==
                (request.get('p33_construction_total') is None)
            and candidate_request.get('finance', {}).get('cost_assumption', {'mode':'monthly'}).get('mode') ==
                request['finance'].get('cost_assumption', {'mode':'monthly'}).get('mode')
            and candidate_finance['binding'].get('input_hash') == digest(candidate_request)):
        try:
            compatible = _comparable_basis(_basis(dict(request=candidate_request))) == _comparable_basis(_basis(view))
        except (ValueError, TypeError, KeyError):
            compatible = False
    if compatible:
        after = {row['metric']: row['value'] for row in candidate_finance.get('rows', [])}
        before = {row['metric']: row['value'] for row in economics.get('rows', []) if row['metric'] in after}
        candidate_finance['comparison_to_current'] = delta_rows(
            before, after, economics.get('unavailable_metrics'), candidate_finance.get('unavailable_metrics'))
    elif candidate_request:
        candidate_finance['comparison_reason'] = (
            (economics.get('baseline_context') or {}).get('reason') or 'candidate_comparison_basis_unconfirmed')
    return candidate_finance


def preliminary_association(view, candidate):
    if ((view.get('source') or {}).get('project_review') or {}).get('identity_conflict'):
        return association_burden([], baseline_binding=None, alternative_ref=None)
    economics = attempt(lambda: current_finance(view))
    compared = attempt(lambda: compare_development_finance(view, candidate, economics))
    return association_burden(compared.get('comparison_to_current', []), baseline_binding=economics.get('binding'),
        alternative_ref=compared.get('binding'), scope=compared.get('scope'),
        terms=candidate.get('requested_conditions'), fixed_conditions=candidate.get('fixed'))


def economic_scenarios(analysis):
    """Select completed, user-requested alternatives from existing comparisons."""
    return [(field, index, row)
            for field in ('sensitivity_results', 'reverse_results')
            for index, row in enumerate(analysis.get(field, []))
            if analysis.get('binding') and not row.get('stale')
            and (row.get('assumption_origin') == 'explicit_user_scenario'
                 or (field == 'reverse_results' and analysis.get('user_goals'))
                 or analysis['binding'].get('origin') == 'unadopted_preliminary_candidate')
            and (row.get('analysis_status') or row.get('status')) in ('supported', 'partial')
            and any(metric.get('alternative') is not None and not metric.get('reason')
                    for metric in scenario_rows(row))]


def report_metric_gaps(sections):
    """Project recorded reasons, distinguishing a missing pair from a missing alternative."""
    baseline = sections['risk']
    rows = [dict(row, scope='baseline', baseline_binding=baseline.get('binding'))
            for row in baseline.get('metric_gaps', [])]
    analysis = sections.get('economic_analysis') or {}
    for field, index, scenario in economic_scenarios(analysis):
        ref = (scenario.get('association_burden') or {}).get('alternative_ref') or dict(
            field=field, index=index, binding=scenario.get('alternative_binding'),
            candidate_input_hash=scenario.get('candidate_input_hash'))
        common = dict(baseline_binding=analysis.get('binding'), alternative_ref=ref,
                      scenario_kind=scenario.get('kind'), terms=scenario.get('terms') or scenario.get('search'))
        unavailable = scenario.get('unavailable_metrics') or {}
        for metric, detail in unavailable.items():
            if isinstance(detail, dict) and detail.get('reason'):
                rows.append(dict(common, metric=metric, reason=detail['reason'],
                                 missing_inputs=detail.get('missing_inputs', []),
                                 scope='unadopted_economic_alternative'))
        for row in scenario_rows(scenario):
            if row.get('reason'):
                rows.append(dict(common, metric=row['metric'], reason=row['reason'],
                                 missing_inputs=row.get('missing_inputs', []),
                                 scope='economic_alternative_comparison'))
    return rows


def economic_alternatives(economics, candidate, risk, binding, explicit=None):
    """At most two report alternatives, sharing existing producer results and baselines."""
    alternatives = []
    if candidate.get('comparison_to_current'):
        baseline_binding = economics.get('baseline_reference') or economics.get('binding')
        alternatives.append(dict(id='development', title='미채택 개발 대안',
            status=candidate.get('status'), baseline_binding=baseline_binding,
            alternative_binding=candidate.get('binding'), scope=candidate.get('scope'),
            rows=candidate['comparison_to_current'],
            association_burden=association_burden(candidate['comparison_to_current'],
                baseline_binding=baseline_binding,
                alternative_ref=candidate.get('binding'),
                scope=candidate.get('scope'))))
    # A default one-variable scenario is not the development candidate.
    items = [('sensitivity_results', index, item)
             for index, item in enumerate(risk.get('sensitivity_results', []))]
    if risk.get('reference_policy'):
        compensation = [('reverse_results', index, item)
                        for index, item in enumerate(risk.get('reverse_results', []))
                        if item.get('kind') == 'sale_price_level' and item.get('comparison')]
        # Prefer the cost shock and its compensation; the complete set remains in Risk.
        if compensation:
            items = compensation + items if alternatives else items[:1] + compensation + items[1:]
    requested = economic_scenarios(explicit or {})
    if requested:
        alternatives.clear()
        items = requested
    producer = explicit if requested else risk
    for field, index, item in items:
        if len(alternatives) >= 2:
            break
        if item.get('stale'):
            continue
        rows = scenario_rows(item)
        if not any(row.get('delta') is not None and not row.get('reason') for row in rows):
            continue
        kind = item.get('kind') or {'sale_price_krw': 'sale_price',
                                   'construction_total_krw': 'construction_cost',
                                   'construction_rate_krw_m2': 'construction_cost'}.get(item.get('variable'))
        identity = ('sale_price_level_' + item['source_scenario'] if kind == 'sale_price_level' else
                    'construction_duration' if item.get('scenario_kind') == 'construction_duration' else kind)
        if requested:
            identity = f'{identity}_{field}_{index}'
        alternative_ref = (item.get('association_burden') or {}).get('alternative_ref') or dict(
            field=field, index=index, binding=item.get('alternative_binding'), terms=item.get('terms'))
        alternatives.append(dict(id=identity, title=SCENARIO_LABELS.get(identity, SCENARIO_LABELS.get(kind, '조건 변동')),
            status=item.get('analysis_status') or item.get('status'), baseline_binding=producer.get('binding'),
            alternative_binding=alternative_ref,
            review_binding=binding, terms=item.get('terms'), fixed_conditions=item.get('fixed_conditions'),
            finance_shock_label=finance_shock_label(item.get('terms')),
            scope=item.get('scope'), assumption_origin=item.get('assumption_origin'),
            rows=rows, producer_ref=dict(section='economic_analysis' if requested else 'risk', field=field, index=index),
            association_burden=item.get('association_burden') or association_burden(
                rows, baseline_binding=producer.get('binding'), alternative_ref=alternative_ref,
                scope=item.get('scope'), terms=item.get('terms'), fixed_conditions=item.get('fixed_conditions'))))
    burdens = [dict(alt['association_burden'], alternative_id=alt['id'], alternative_title=alt['title'])
               for alt in alternatives]
    available = [row for row in burdens if row['status'] in ('supported', 'partial')]
    return dict(status='partial' if alternatives else 'unavailable', alternatives=alternatives,
                contractor_scope='공사비·수입·금융비용 및 비용 충당 참고 (시공사 이익 아님)',
                association=dict(status='supported' if burdens and all(row['status'] == 'supported' for row in burdens)
                                 else 'partial' if available else 'unavailable',
                    reason=None if available else 'association_no_eligible_alternatives',
                    rows=burdens, limitation=LIMITATION))
def spatial_observation_rows(spatial):
    boundary = spatial.get('boundary') or {}
    parcels = spatial.get('parcels') or {}
    zoning = spatial.get('zoning') or {}
    zoning_scope = {
        'reference_boundary': '참고 경계',
        'reference_parcel': '위치 기준 필지',
        'reference_point': '대표 위치',
    }.get(zoning.get('scope'))
    specs = (
        ('reference_boundary_area_m2', '참고 경계 면적', boundary.get('area_m2'), 'm2',
         boundary, 'VWorld NED'),
        ('observed_intersecting_parcels', '조회된 교차 필지', parcels.get('observed_count'), 'parcels',
         parcels, '연속지적도'),
        ('parcel_intersection_area_sum_m2', '관측된 필지 교차 면적 합계',
         parcels.get('intersection_area_sum_m2'), 'm2', parcels, '연속지적도'),
        ('reference_zoning', f'용도지역 ({zoning_scope} 기준)', zoning.get('classifications') or None, None,
         zoning, '용도지역도'),
    )
    return [
        dict(field=field, label=label, value=value, unit=unit, scope=observation.get('scope'),
             status='reference_only', coverage=observation.get('coverage', 'unknown'),
             observation_state=observation.get('state'), source=source,
             source_version=observation.get('source_version') or observation.get('dataset_edition'),
             parcel_sources=observation.get('parcel_sources'),
             source_url=observation.get('source_url'))
        for field, label, value, unit, observation, source in specs if value is not None
    ]


def display_columns(rows):
    columns = {
        'display_label': '항목', 'value': '값', 'display_unit': '단위',
        'display_status': '확인 상태', 'display_reason': '산정 제한',
        'display_scope': '적용 범위', 'display_definition': '의미',
        'baseline': '기준안', 'alternative': '대안', 'delta': '증감',
        'display_missing_inputs': '추가 확인 자료', 'display_affected_metrics': '관련 지표',
        'display_reasons': '확인 사유', 'display_priority': '확인 우선순위',
        'display_limitation': '해석 시 유의사항', 'scenario_label': '변경 조건',
        'alternative_title': '대안', 'project_name': '사업명', 'issuer': '공시 기업',
        'sample_n': '비교 표본 수', 'reference_date': '자료 기준일',
        'old_count': '노후주택 거래 건수', 'new_count': '신축주택 거래 건수',
        'old_median_krw': '노후주택 거래가 중앙값', 'new_median_krw': '신축주택 거래가 중앙값',
        'median_difference_krw': '거래가 중앙값 차이', 'median_difference_pct': '가격 차이 비율',
        'area_min_m2': '전용면적 하한(㎡)', 'area_max_exclusive_m2': '전용면적 상한 미만(㎡)',
        'gfa_difference_m2': '총연면적 차이(㎡)', 'source_check_row': '전체 목록 번호',
        'display_action': '확인할 사항', 'observation_date': '관측일',
        'rate_percent': '연 금리(%)', 'exclusive_m2': '전용면적(㎡)',
        'price_krw': '가격(원)', 'units': '세대수', 'public_sale_units': '일반분양 세대수',
        'name': '명칭', 'source_url': '출처', 'law_name': '법령명', 'article_title': '조문 제목',
        'article_number': '조문 번호', 'article_no': '조문 번호',
        'source_date': '출처 기준일', 'evidence_refs': '근거 참조', 'evidence_status': '자료 유형',
        'display_producer_scope': '산정 근거', 'source': '출처', 'display_assumption_origin': '조건 출처',
        'assumption': '가정', 'schedule': '일정', 'construction_duration': '공사기간',
        'households': '세대수', 'gross_floor_area_m2': '연면적(㎡)', 'use_approval_date': '사용승인일',
        'evidence_ids': '근거 식별자', 'source_version': '자료 판본', 'snapshot_id': '관측 판본', 'revision': '관측 수정 번호',
        'as_of': '자료 기준일', 'effective_date': '시행일',
    }
    present = {key for row in rows for key in row}
    return [dict(key=key, label=label) for key, label in columns.items() if key in present]


def extension_tables(result, add):
    """Project Extension payloads onto the existing AX table contract."""
    def table(key, heading, rows, note=None, **labels):
        add(key, heading, rows, note, columns=[dict(key=k, label=v) for k, v in labels.items()])

    path = result['path']
    note = ' '.join(result.get('limitations') or [])
    if path == 'discover':
        page = result['pagination']
        table('discovery_summary', '사업지 탐색 범위', [
            dict(label='전체 일치 사업지', value=page['total']),
            dict(label='조회 페이지', value=page['page']),
            dict(label='다음 페이지 있음', value=page['has_more']),
        ], note, label='항목', value='값')
        table('discovery_candidates', '탐색 후보', [
            dict(row, catalog_id=row.get('canonical_catalog_id') or row.get('catalog_id'),
                 household_status=row['household_evidence']['status'],
                 household_conflicts=row['household_evidence'].get('conflict_values'))
            for row in result['candidates']
        ], project_name='사업명', catalog_id='카탈로그 ID', province='시도', district='시군구',
              project_type='사업유형', stage='추진단계', households='관측 계획세대수',
              household_status='세대수 확인 상태', household_conflicts='상충 세대수',
              location_state='위치 확인 상태', verification='사업지 확인 상태')
        table('discovery_conditions', '필터에 반영되지 않은 조건', [
            *result['unsupported_conditions'], *result['deferred_analysis_conditions'],
        ], condition='조건', status='상태', reason='사유')
        table('discovery_sources', '카탈로그 근거', result.get('reference_dates', []),
              source='출처', reference_date='기준일')
    elif path == 'compare_projects':
        overview, _ = result['tables']
        table(overview['id'], overview['title'], overview['rows'], note,
              project_name='사업명', catalog_id='카탈로그 ID', province='시도', district='시군구',
              project_type='사업유형', stage='추진단계', status='조회 상태')
        table('cross_project_indicators', '사업지별 주요 지표 비교', [
            dict(entry, label=row['label'], comparison_status=row['comparison_status'],
                 comparison_reason=row['reason'])
            for row in result['indicator_comparisons'] for entry in row['values']
        ], label='지표', project_name='사업명', value='값', unit='단위', value_origin='자료 구분',
              comparison_status='비교 가능 여부', comparison_reason='비교 제한', reason='자료 제한')
        table('cross_project_market', '사업지별 시장 비교', [
            dict(entry, area=row['area_min_m2'], comparison_status=row['comparison_status'])
            for row in result['market_area_comparisons'] for entry in row['values']
        ], area='전용면적 하한(㎡)', project_name='사업명', median_krw_per_m2='중앙값(원/㎡)',
              transaction_count='거래 건수', period='기간', scope='범위', comparison_status='비교 가능 여부')
    elif path == 'precedents':
        legal = result['general_legal_evidence']
        cases = result['precedents']
        def case_name(case):
            project = case.get('project') or {}
            observation = case.get('observation') or {}
            return ((project.get('catalog_context') or {}).get('project_name') or project.get('catalog_id')
                    or observation.get('name') or observation.get('project_name') or case['precedent_kind'])

        projects = [('검토 대상', result['target_project']), *[(case_name(c), c) for c in cases]]
        table('precedent_summary', '개발·법령 선례 범위', [
            dict(label='선례 수', value=result['precedent_count']),
            dict(label='일반 법령 근거 상태', value=legal['status']),
        ], note, label='항목', value='값')
        table('precedent_cases', '확인된 선례와 참고 관측', [
            dict(case, name=case_name(case)) for case in cases
        ], name='선례', precedent_kind='자료 구분', identity_status='식별 상태',
              status='조회 상태', reason='사유', confirmed_exceptions_status='특례 확인 상태',
              unverified_applicability='적용 한계')
        table('precedent_indicators', '대상과 선례의 개발규모 비교', [
            dict(row, name=case_name(case)) for case in cases for row in case['development_comparison']
        ], name='선례', label='지표', target_value='대상', target_origin='대상 자료 구분',
              precedent_value='선례 값', precedent_origin='선례 자료 구분',
              difference='증감', unit='단위', status='비교 상태')
        table('precedent_spatial', '대상·선례 도시계획 및 공간 관측', [
            dict(row, name=name)
            for name, project in projects
            for row in spatial_observation_rows(project.get('spatial_evidence') or {})
        ], name='사업지', label='관측 항목', value='값', unit='단위', scope='적용 범위',
              coverage='포괄 범위', source_version='판본', source_url='출처')
        table('precedent_regulation', '대상·선례 용적률 및 건폐율 관측', [
            dict(name=name, metric=metric, origin=origin, published_percent=row['published_percent'],
                 status=ratio['status'], edition=(row.get('evidence') or {}).get('edition') or row.get('edition'),
                 reference_date=(row.get('evidence') or {}).get('reference_date'),
                 source_url=(row.get('evidence') or {}).get('source'))
            for name, project in projects
            for metric, ratio in (project.get('regulatory_evaluation') or {}).get('ratios', {}).items()
            for group, origin in [('observations', '고시'), ('registry_observations', '필지 대장')]
            for row in ratio[group]
        ], name='사업지', metric='항목', origin='자료 구분', published_percent='관측 비율(%)',
              status='확인 상태', edition='판본', reference_date='기준일', source_url='출처')
        table('precedent_notices', '고시 원문 확인 후보', [
            dict(row, name=name, notice_note=row['note'])
            for name, project in projects
            for row in project.get('notice_reference_candidates', [])
        ], name='사업지', title='고시', reference_date='기준일', document_id='문서 ID', notice_note='확인 한계')
    elif path == 'exception_alternative':
        legal = result['legal_evidence']
        assumptions = result['requested_assumptions']
        boundary = '조건부 가상 검토 · 법적 적격성 미평가 · 전문가 확인 필요 · 적용 보류(OFF/HOLD) · 순경제적 편익 미산정'
        table('exception_assumptions', '조건부 개발 대안의 요청 조건', [
            *(dict(label=key, value=value) for key, value in assumptions['conditions'].items()),
            *(dict(label=f'고정 조건: {key}', value=(assumptions.get('fixed_values') or {}).get(key, '기준안 유지'))
              for key in dict.fromkeys([*(assumptions.get('fixed') or []), *(assumptions.get('fixed_values') or {})])),
            dict(label='예외 가정 근거', value=assumptions['exception_basis']),
            dict(label='추가 확인 입력', value=result['missing_inputs']),
        ], ' '.join(filter(None, (boundary, result['saleable_inference_guard']))), label='조건', value='값')
        table('exception_quantity', '기준안과 조건부 개발 대안', result['quantity_comparison'],
              label='항목', baseline='기준안', hypothetical='조건부 대안', delta='증감', unit='단위')
        table('exception_economics', '조건부 대안의 경제성 참고 비교', result['economic_comparison'],
              label='지표', baseline='기준안', hypothetical='조건부 대안', delta='증감', unit='단위', status='비교 상태')
        table('exception_conflicts', '일반 기준과의 충돌', result['ordinary_limit_conflicts'],
              metric='항목', ordinary_reference_value='일반 기준', hypothetical_value='가정값',
              status='상태', final_check='확인 결과')
        table('exception_obligations', '미산정 부담 및 전문가 확인', result['uncalculated_obligations'],
              label='부담', status='상태', reason='사유', user_note='요청 조건')
    elif path == 'reassess':
        def cell(value):
            return json.dumps(value, ensure_ascii=False, default=str) if isinstance(value, (dict, list)) else value

        binding = result.get('project_binding') or {}
        impact = result.get('impact_analysis') or {}
        table('reassessment_summary', '등록 사업 재검토 범위', [
            dict(label='비교 기준선 버전', value=binding.get('baseline_version')),
            dict(label='비교 대상', value=binding.get('compare_against')),
            dict(label='등록 의사결정 기록', value=(result.get('registration_decision') or {}).get('status')),
            dict(label='재계산 상태', value=impact.get('recalculation_reason')),
            dict(label='영향받는 검토', value=impact.get('affected_workflows')),
            dict(label='재검토 사유', value=result.get('reassessment_reasons')),
        ], note, label='항목', value='값')
        for key, title, rows in (
            ('reassessment_inputs', '등록 기준선 대비 입력 변화', result.get('field_changes', [])),
            ('reassessment_indicators', '등록 기준선 대비 사업성 변화', result.get('indicator_comparisons', [])),
        ):
            table(key, title, [
                dict(row, label=FIELD_LABELS.get(row['field'], row['field']),
                     previous=cell(row['previous']), current=cell(row['current'])) for row in rows
            ], field='항목 ID', display_label='항목', previous='기존', current='현재',
                  absolute_change='증감', relative_change_pct='증감률(%)', change_state='변경 상태', reason='사유')
    if path in ('precedents', 'exception_alternative'):
        table('extension_legal', '일반 법령·조문 참고', legal.get('evidence', []),
              topic='검토 주제', title='법령', locator='조문', method='조회 방식',
              article_effective_date='조문 시행일', version_id='판본', source_url='출처')


def task_tables(task):
    """Render standalone executor results without constructing a new review or running producers."""
    result = task.get('result') or {}
    if result.get('document'):
        return result['document']['tables']
    if result.get('report'):
        return []
    referenced = bool(result.get('referenced_result') or result.get('reused_alternative'))
    if result.get('referenced_result'):
        result = result['referenced_result']
    path = result.get('path') or task.get('path')
    tables = []

    def add(key, title, rows, note=None, approval=None, columns=None):
        rows = [display_row(row) for row in rows if isinstance(row, dict)]
        if rows:
            tables.append(dict(id=key, title=title, rows=rows,
                               display_columns=columns or display_columns(rows),
                               **({'note': note} if note else {}),
                               **({'approval': approval} if approval and not referenced else {})))

    if result.get('path') in ('discover', 'compare_projects', 'reassess', 'precedents', 'exception_alternative'):
        extension_tables(result, add)
    elif path == 'preliminary':
        request = result.get('candidate_request') or {}
        add('development', '기준안과 미채택 대안 개발조건',
            development_rows(result.get('baseline_plan') or {}, result.get('baseline_quantity'), 'current_session') +
            (development_rows(request['plan'], result.get('quantity'), 'unadopted_preliminary_candidate')
             if request.get('plan') else []), approval=result.get('approval') if request.get('plan') else None)
        if result.get('association_burden'):
            add('association', '조합 측 사업부담 변화', [result['association_burden']], LIMITATION)
        metrics = [('construction_cost_krw', '공사비'), ('public_sale_revenue_krw', '일반분양 수입')]
        add('development_economics', '미채택 개발 대안 조건', [
            dict(label=label, value=result[key], unit='KRW', scope='unadopted_preliminary_candidate')
            for key, label in metrics if result.get(key) is not None])
    elif path in ('adjust', 'diagnose'):
        if result.get('operation') == 'economic_search':
            executed = (task.get('status') in ('supported', 'partial', 'solved', 'all_feasible', 'infeasible')
                        and result.get('search_completeness') != 'not_executed')
            if executed:
                counts = result.get('counts') or {}
                term = result.get('termination_reason')
                add('economic_search_summary', '경제조건 다변수 탐색 요약 · 미채택 참고 결과', [
                    dict(label='탐색 방식', value=SEARCH_VALUE_LABELS.get(result.get('search_method'), '조건부 범위 탐색')),
                    dict(label='탐색 상태', value=SEARCH_VALUE_LABELS.get(result.get('search_completeness'), '탐색 상태 확인 필요')),
                    dict(label='탐색 결과', value=SEARCH_VALUE_LABELS.get(result.get('search_outcome'), '결과 확인')),
                    *([dict(label='종료 사유', value=REASON_LABELS.get(term, SEARCH_VALUE_LABELS.get(term, '탐색 종료')))] if term else []),
                    dict(label='평가 후보 수', value=counts.get('evaluated'), unit='count'),
                    dict(label='충족 후보 수', value=counts.get('feasible'), unit='count'),
                    dict(label='미충족 후보 수', value=counts.get('infeasible'), unit='count'),
                    *([dict(label='산정 불가 후보 수', value=counts['unavailable'], unit='count')] if counts.get('unavailable') else []),
                    *([dict(label='계산 실패 후보 수', value=counts['failed'], unit='count')] if counts.get('failed') else []),
                ], note='유한 격자 기반 조건부 참고 탐색 결과이며 자동 승인·채택 또는 전역 최적해를 의미하지 않습니다.')
            selected = result.get('selected_candidate')
            if executed and selected:
                add('economic_search_comparison', '선정 후보 경제성 비교 · 미채택 대안',
                    selected.get('comparison') or [])
                if selected.get('association_burden'):
                    add('economic_search_association', '선정 후보 조합 측 사업부담 변화',
                        [selected['association_burden']], LIMITATION)
            candidates = (result.get('feasible_candidates') or []) if executed else []
            if candidates:
                var_labels = {
                    'construction_rate_krw_m2': '공사비 단가(원/㎡)',
                    'construction_total_krw': '총공사비(원)',
                    'sale_price_krw': '분양가(원)',
                    'sale_price_change_bps': '분양가 변동(bps)',
                    'interest_rate_bps': '금리(bps)',
                }
                scope_labels = {
                    'excluded_not_zero': '금융비 제외(0원 아님)',
                    'included': '금융비 포함',
                    'partial': '부분 포함',
                }
                add('economic_search_candidates', '대표 충족 후보 조합 (최대 5건)', [
                    dict(candidate_id=c['candidate_id'],
                         variables=', '.join(f"{var_labels.get(k, k)} {v}" for k, v in (c.get('variable_values') or {}).items()),
                         objective_value=c.get('objective_value'),
                         association_burden_delta=(c.get('association_burden') or {}).get('delta'),
                         finance_scope=scope_labels.get((c.get('association_burden') or {}).get('finance_scope'),
                                                        (c.get('association_burden') or {}).get('finance_scope')),
                         provisional=c.get('provisional'))
                    for c in candidates
                ], columns=[dict(key=key, label=label) for key, label in (
                    ('candidate_id', '후보 ID'), ('variables', '변경 조건'), ('objective_value', '목표값'),
                    ('association_burden_delta', '조합 부담 증감'), ('finance_scope', '산정 범위'),
                    ('provisional', '잠정 결과'),
                )])
        for index, (_, _, scenario) in enumerate(economic_scenarios(result), 1):
            title = finance_shock_label(scenario.get('terms')) or SCENARIO_LABELS.get(scenario.get('kind'), '조건 변동')
            add('alternative_' + str(index), title + ' · 미채택 대안', scenario_rows(scenario),
                approval=scenario.get('approval'))
            if scenario.get('association_burden'):
                add('association_' + str(index), '조합 측 사업부담 변화', [scenario['association_burden']], LIMITATION)
        add('economic_candidate', '미채택 대안의 개략 사업수지',
            (result.get('candidate_economics') or {}).get('rows') or [])
    elif path == 'comparables':
        purposes = result.get('purposes') or {}
        if result.get('operation') == 'cohort_reselection':
            for purpose, product in purposes.items():
                selection = product['cohort_reselection']
                def columns(**labels):
                    return [dict(key=key, label=label) for key, label in labels.items()]

                reason = selection.get('reason')
                note = {
                    'filtered_cohort_empty': '조건에 맞는 표본이 없습니다.',
                    'filtered_cohort_sparse': '표본이 부족합니다. 권장 단가로 사용할 수 없습니다.',
                    'duration_population_not_linked': '기존 공사기간 벤치마크의 적격 표본 연결이 확인되지 않았습니다.',
                    'direct_contract_not_benchmark': '개별 도급 관측치는 비교 모집단이 아닙니다.',
                    'target_total_gfa_missing': '대상 사업의 총연면적을 확인해야 합니다.',
                    'benchmark_cohort_not_linked': '기존 벤치마크의 적격 모집단을 확인할 수 없습니다.',
                    'benchmark_cohort_members_missing_or_incompatible': '표본 누락 또는 산정 기준 불일치로 재산정할 수 없습니다.',
                    'benchmark_cohort_after_reference_date': '검토 기준일에 해당 모집단을 사용할 수 없습니다.',
                    'project_identity_conflict': '대상 사업의 식별 관계를 확인해야 합니다.',
                }.get(reason, reason)
                stats = [dict(label='표본 수', original=selection.get('original_sample_count'),
                              recalculated=selection.get('filtered_sample_count'), unit='건')]
                stats.extend(dict(label=label, original=(selection.get('original_statistics') or {}).get(key),
                                  recalculated=(selection.get('recalculated_statistics') or {}).get(key),
                                  unit=selection.get('unit'))
                             for key, label in (('minimum', '최솟값'), ('p25', '하위 25% (P25)'),
                                                ('median', '중앙값 (P50)'), ('p75', '상위 25% 경계 (P75)'),
                                                ('maximum', '최댓값')))
                add('cohort_statistics', '비교 모집단 재선정 · 미채택 참고 통계', stats,
                    note or '기존 단가 및 Finance 기준안은 변경하지 않습니다.',
                    columns=columns(display_label='항목', original='기존 모집단',
                                    recalculated='재선정 모집단', unit='단위'))
                add('cohort_retained', '재선정 비교 사례', selection.get('observations', []),
                    columns=columns(sample_id='표본 ID', project_name='사업명', province='시도',
                                    district='시군구', price_reference_date='가격 기준일',
                                    total_gfa_m2='총연면적(㎡)', adj_2026_10_krw_m2='보정 공사비(원/㎡)',
                                    source_url='출처'))
                add('cohort_excluded', '제외 사례 및 사유', selection.get('exclusions', []),
                    columns=columns(sample_id='표본 ID', reasons='제외 사유'))
            return tables
        contract_items = contract_rows(purposes)
        cost_product = purposes.get('construction_cost') or {}
        expected_total = cost_product.get('expected_total')
        for row in contract_items:
            # Standalone comparison displays the numeric benchmark without
            # implying a pending approval; only the modeled total is expected.
            if row['field'] == 'total_construction_cost_krw' and expected_total:
                row.update(scope='expected_report', value_origin='assumed',
                           total_gfa_m2=expected_total['total_gfa_m2'],
                           area_evidence=expected_total.get('area_evidence'))
            elif row['field'] == 'total_construction_cost_krw' and row['value'] is not None and row['status'] != 'direct_contract_evidence':
                row.update(scope='expected_report', value_origin='assumed')
                if row.get('area_basis') == 'total_gfa_m2':
                    row['total_gfa_m2'] = (cost_product.get('inputs_used') or {}).get('total_gfa_m2')
            if row['field'] == 'total_construction_cost_krw' and cost_product.get('expected_cost_proxy'):
                row['expected_cost_proxy'] = cost_product['expected_cost_proxy']
        add('contract_benchmarks', '도급·공사기간 비교 근거', contract_items)
        cohort_rows = ((purposes.get('construction_cost') or {}).get('benchmark_cohort') or {}).get('observations') or []
        if cohort_rows:
            add('contract_benchmark_cohort', '유사 도급 사례 (상위 비교 사례)', cohort_rows[:12],
                columns=[dict(key=k, label=v) for k, v in (
                    ('project_name', '사업지'), ('district', '지역'), ('total_gfa_m2', '총연면적'),
                    ('adj_2026_10_krw_m2', '보정 단가'), ('price_reference_date', '가격 기준일'), ('source_url', '출처'),
                )])
        market = purposes.get('market') or {}
        observed = ((market.get('observations') or {}).get('analysis') or {}).get('observations') or []
        add('transactions', '주변 실거래 사례', observed)
        add('supply', '비교 가능한 신규 분양 사례', [
            dict(source=item.get('source'), public_sale_units=item.get('public_sale_units'), **model)
            for item in (market.get('reviewed_supply') or {}).get('prototypes', []) for model in item.get('models', [])])
        add('development_comparison', '개발 규모 비교 근거',
            (purposes.get('development_scale') or {}).get('observations') or [])
    elif path == 'evidence':
        project = result.get('project_review') or {}
        add('project_evidence', '사업지 관련 확인 자료', project.get('observations') or [])
        add('disclosures', '사업지 관련 여부 미확인 도급공시', (result.get('disclosures') or {}).get('items') or [])
        market = result.get('market') or {}
        add('market_evidence', '분양시장 참고 자료', market.get('candidates') or [])
    return tables


def expected_financing_rate_table(expected):
    """Project only the rate actually used by the detached financing calculation."""
    financing = ((expected.get('assumptions') or {}).get('financing') or {})
    rate_bps = financing.get('rate_bps')
    if type(rate_bps) is not int:
        return None
    rate_evidence = financing.get('rate_evidence') or {}
    source = rate_evidence.get('source') or {}
    rate_basis = {
        'existing_rate': '기존 입력 금리',
        'eligible_project_pf_rate': '해당 사업 적격 PF 금리',
        'ecos_cd91_plus_standard_spread': 'CD 91일 + 표준 가산금리',
        'standard_scenario': '표준 금리 가정',
    }.get(rate_evidence.get('basis'), '예상 금융비용 계산 근거')
    if type(rate_evidence.get('spread_bps')) is int:
        rate_basis += f" ({rate_evidence['spread_bps']}bp)"
    rate_row = dict(field='applied_financing_rate', label='예상 적용 금리',
                    value=str(Decimal(rate_bps) / 100), unit='annual_percent',
                    status='available', scope='expected_report', value_origin='assumed',
                    rate_basis=rate_basis, rate_evidence=rate_evidence,
                    reference_date=source.get('observation_date') or source.get('reference_date')
                    or source.get('as_of_date') or source.get('as_of') or rate_evidence.get('reference_date'))
    return dict(id='expected_financing_rate', title='예상 금융비용 적용 금리',
                       rows=[display_row(rate_row)],
                       display_columns=[dict(key=key, label=label) for key, label in (
                           ('display_label', '항목'), ('value', '금리'), ('rate_basis', '산정 근거'),
                           ('reference_date', '자료 기준일'))])


def report(snapshot):
    """Fixed section order and explicit chart/table datasets, no model-generated facts."""
    sections = snapshot['sections']
    profile = sections['profile']
    comparison = sections['comparisons']
    evidence_section = sections['evidence']
    disclosures = evidence_section.get('disclosures') or {}
    market = comparison.get('market') or {}
    observed = market.get('observations') or {}
    analysis = observed.get('analysis') or {}
    market_failure = next((item.get('reason') for item in sections['limitations']
                           if 'market' in item.get('purposes', []) or
                           item.get('reason') == 'project_identity_conflict'), None)
    reviewed_supply = market.get('reviewed_supply') or dict(
        state='unsupported' if market.get('reason') == 'region_missing' else 'unavailable',
        reason=market_failure or market.get('reason') or 'comparison_evidence_unavailable')
    supply = reviewed_supply.get('prototypes') or []
    supply_discovery = evidence_section.get('market') or {}
    development = sections['development']
    candidate = development['candidate']
    current_scope = development.get('current_scope', 'current_session')
    expected = development.get('expected') or {}
    quantities = development_rows(development['current_plan'], development.get('current_quantity'),
                                  current_scope)
    if expected:
        assumptions = expected.get('assumptions') or {}
        original = (development.get('session_quantity') or {}).get('values') or {}
        for row in quantities:
            key = row['field']
            if row.get('value') is not None and original.get(key) != row['value']:
                published = {'mathematical_far_percent': 'far_percent', 'bcr_percent': 'bcr_percent'}
                ratio = ((assumptions.get('published_plan_ratios') or {}).get('source') or {}).get(published.get(key))
                row['value_origin'] = 'observed' if ratio else 'assumed'
                if ratio:
                    evidence = ratio.get('evidence') or {}
                    row.update(reference_date=evidence.get('reference_date'), source_url=evidence.get('source_url'))
                detail = (assumptions.get('expected_allocations') or assumptions.get('regional_planned_allocations') if key in (
                    'total_units', 'general_sale_units', 'member_units', 'rental_units') else
                    assumptions.get('reference_site_area') if key == 'legal_site_area_m2' else
                    assumptions.get('total_gfa') if key == 'total_gfa_m2' else None) or {}
                if key == 'total_units' and not detail:
                    detail = assumptions.get('catalog_total_units') or {}
                source = detail.get('source') or {}
                if not isinstance(source, dict):
                    source = {}
                if source.get('reference_date'):
                    row['reference_date'] = source['reference_date']
                elif detail and not source.get('reference_date'):
                    row['reference_date'] = None
                if isinstance(source, dict) and source.get('source_url'):
                    row['source_url'] = source['source_url']
                if key == 'legal_site_area_m2' and assumptions.get('reference_site_area'):
                    row['label'] = '대지면적'
            elif row.get('value') is not None:
                row['value_origin'] = (development.get('session_quantity') or {}).get('evidence_status') or 'observed'
    # Keep reference ratios distinct from arithmetic ratios when no area exists.
    for metric, detail in (development.get('ratio_references') or {}).items():
        key = 'mathematical_far_percent' if metric == 'far_percent' else 'bcr_percent'
        row = next((row for row in quantities if row['field'] == key), None)
        if not row:
            continue
        evidence = detail.get('source') or {}
        if row['value'] is None:
            quantities.append(dict(field='expected_' + metric, label=detail['label'], value=detail['value'],
                unit='percent', scope='expected_report', status='available', value_origin=detail['status'],
                reference_date=evidence.get('reference_date') or evidence.get('effective_date'),
                source_url=evidence.get('source_url'), basis=detail['basis']))
        elif expected and detail.get('applied'):
            row.update(label=detail['label'], value_origin=detail['status'],
                       reference_date=evidence.get('reference_date') or evidence.get('effective_date'),
                       source_url=evidence.get('source_url'), basis=detail['basis'])
    if candidate.get('plan'):
        quantities.extend(development_rows(candidate['plan'], candidate.get('quantity'),
                                           'unadopted_preliminary_candidate'))
    standard = sections['standard_evidence']
    area_meta = (market.get('area_comparison') or {})
    history_meta = (comparison.get('construction_cost') or {}).get('contract_history') or {}
    historical = (comparison.get('construction_cost') or {}).get('historical_reference') or {}
    cohort = (comparison.get('construction_cost') or {}).get('benchmark_cohort') or {}
    cohort_cases = {row['sample_id']: row for row in cohort.get('observations', [])}
    legal = sections['legal']
    project_observations = (profile.get('project') or {}).get('observations') or []
    regulatory = legal.get('observations') or {}
    far = (regulatory.get('ratios') or {}).get('FAR') or {}
    legal_current = legal.get('current_advisory') or {}
    legal_candidate = legal.get('advisory') or {}
    bilateral = sections['bilateral']
    quantities.extend(spatial_observation_rows(development.get('spatial_reference') or {}))
    tables = [
        dict(id='project_profile', title='사업 규모 및 현황', rows=profile['rows']),
        dict(id='market_transactions', title='주변 실거래 사례 (일부 조회 결과)',
             rows=analysis.get('observations') or [], sample=analysis.get('summary'),
             state=('unavailable' if market.get('reason') == 'market_retrieval_failed' or market_failure
                    else analysis.get('state') or market.get('state')),
             reason=market.get('reason') or market_failure,
             period=analysis.get('period'),
             sources=observed.get('sources'), filters=observed.get('filters')),
        dict(id='market_supply', title='비교 가능한 신규 분양 사례', rows=[
            dict(source=item.get('source'), public_sale_units=item.get('public_sale_units'),
                 **model) for item in supply for model in item.get('models', [])],
             state=reviewed_supply.get('state'), reason=reviewed_supply.get('reason'),
             sample_count=reviewed_supply.get('sample_count')),
        dict(id='contract_disclosures', title='사업지 관련 여부 미확인 도급공시',
             rows=disclosures.get('items', []),
             state=disclosures.get('state', evidence_section.get('status')),
             reason=disclosures.get('reason') or evidence_section.get('reason'),
             scope='unverified_reference_only'),
        dict(id='contract_observations', title='사업지 도급계약 및 공사비 변경 자료',
             rows=[row for row in project_observations if row.get('field') in (
                 'construction_contract', 'construction_cost_amendment')], binding=snapshot['binding']),
        dict(id='contract_benchmark', title='도급·공사기간 비교 근거',
             rows=contract_rows(comparison)),
        dict(id='development_conditions', title='예상 개발계획' if expected else '기준안과 검토용 개발 대안', rows=quantities,
             candidate_status=candidate['status'], candidate_reason=candidate.get('reason'),
             candidate_binding=candidate.get('binding')),
        dict(id='current_economics', title='예상 사업수지' if expected else '기준안의 개략 사업수지',
             rows=sections['economics'].get('rows', []),
             binding=sections['economics'].get('binding'), status=sections['economics'].get('status'),
             reason=sections['economics'].get('reason'), missing_inputs=sections['economics'].get('missing_inputs', []),
             baseline_context=sections['economics'].get('baseline_context'),
             calculation_note=None if expected else {
                 'detached_report': '현재 검토 조건으로 계산했습니다. 기존에 저장한 조건은 변경하지 않았습니다.',
                 'canonical': '현재 검토 조건과 일치하는 기존 계산 결과입니다.',
                 'canonical_pending': '현재 검토 조건을 계산 중입니다. 완료 후 다시 검토할 수 있습니다.',
             }.get((sections['economics'].get('baseline_context') or {}).get('origin'))),
        dict(id='candidate_economics', title='검토용 대안의 개략 사업수지',
             rows=sections['candidate_economics'].get('rows', []),
             notice_price_reference=sections['candidate_economics'].get('notice_price_reference'),
             binding=sections['candidate_economics'].get('binding'),
             comparison=sections['candidate_economics'].get('comparison_to_current', []),
             comparison_reason=sections['candidate_economics'].get('comparison_reason'),
             status=sections['candidate_economics'].get('status'),
             reason=sections['candidate_economics'].get('reason'),
             missing_inputs=sections['candidate_economics'].get('missing_inputs', []),
             **({'candidate_analysis': sections['candidate_analysis']} if 'candidate_analysis' in sections else {})),
        dict(id='risk_sensitivity', title='현재 조건 민감도 검토',
             rows=sections['risk'].get('sensitivity_results', []),
             status=sections['risk'].get('status'), reason=sections['risk'].get('reason')),
        dict(id='risk_reverse', title='비용 충당·증가분 보전에 필요한 조건',
             rows=sections['risk'].get('reverse_results', []),
             reference_policy=sections['risk'].get('reference_policy'),
             note='개략 사업수지에서 비용을 충당하거나 비용 증가분을 보전하기 위한 참고 조건입니다. 수주 승인 기준이나 시장가격 예측은 아닙니다.',
             status=sections['risk'].get('status') if sections['risk'].get('status') in ('unavailable', 'blocked') else None,
             reason=sections['risk'].get('reason')),
        dict(id='pf_rates', title='PF 참고 금리 관측',
             rows=sections['pf'].get('observations', []),
             status=sections['pf'].get('status'), reason=sections['pf'].get('reason')),
        dict(id='review_highlights', title='주요 확인 수치',
             rows=review_highlights(sections),
             note='현재 보고서에 포함된 확인·계산·참고 수치입니다. 기준안, 미채택 대안 및 자료의 갱신 상태를 구분해 확인하세요. 수주 승인 판단이나 전체 사업이익이 아닙니다.'),
        dict(id='priority_checks', title='우선 확인 사항',
             rows=priority_checks(sections['next_checks']),
             total_check_count=len(sections['next_checks']),
             note='기존 확인 우선순위에 따라 최대 5개 대표 항목을 표시합니다. 번호는 전체 확인 목록의 행 번호이며, 전체 목록과 산정 제한은 별도로 확인할 수 있습니다.'),
        dict(id='next_checks', title='전체 추가 확인 및 재검토 목록',
             rows=sections['next_checks']),
        dict(id='review_limitations', title='자료 및 기능의 한계', rows=sections['limitations']),
    ]
    tables.extend([
        dict(id='market_age_area', title='전용면적별 주변 노후·신축 거래가격 및 차이',
             rows=standard['market_area_rows'],
             state=area_meta.get('market_state') or standard['market_state'] or ('unavailable' if market_failure else None),
             reason=area_meta.get('market_reason') or area_meta.get('reason') or market_failure,
             period=area_meta.get('period'), sample_version=area_meta.get('sample_version'),
             sources=area_meta.get('market_sources'), filters=area_meta.get('filters'),
             cohort_basis=area_meta.get('cohort_basis'), coverage=area_meta.get('district_months'),
             note='주변 노후·신축 참고 집단의 거래가격 차이이며 개별 자산의 감정평가액이나 미래 가치가 아님.'),
        dict(id='market_area_supply', title='전용면적별 최초 공급 물량 및 공고 최고가격',
             rows=standard['supply_rows'], state=area_meta.get('supply_state') or reviewed_supply.get('state'),
             reason=reviewed_supply.get('reason'),
             sample_count=area_meta.get('supply_sample_count'),
             note='일반·특별공급 물량이며 실제 계약률이나 미래 수요가 아님.'),
        dict(id='contract_history', title='최초·변경 도급계약 비교',
             rows=standard['contract_history_rows'], state=standard['contract_state'],
             reason=history_meta.get('reason'),
             sample_count=history_meta.get('sample_count'), comparable_count=history_meta.get('comparable_count'),
             note='동일 계약 및 금액 범위가 확인된 경우의 명목 증감. 공사범위·물가 차이를 제거한 값이 아님.'),
        dict(id='contract_benchmark_cohort', title='공사비 단가 비교에 사용된 사업 중 규모가 비슷한 사례',
             rows=[dict(cohort_cases[match['sample_id']],
                        gfa_difference_m2=match['gfa_difference_m2'])
                   for match in cohort.get('closest', [])],
             state=cohort.get('closest_status') or cohort.get('status') or 'unavailable',
             reason=cohort.get('closest_reason') or cohort.get('reason'),
             cohort_ref=cohort.get('cohort_ref'), sample_count=cohort.get('sample_count'),
             p50_krw_m2=cohort.get('p50_krw_m2'), reference_month=cohort.get('reference_month'),
             reference_index_value=cohort.get('reference_index_value'), as_of=cohort.get('as_of'),
             area_basis=cohort.get('area_basis'), vat_basis=cohort.get('vat_basis'),
             target_total_gfa_m2=cohort.get('target_total_gfa_m2'),
             selection_basis=cohort.get('selection_basis'),
             note='기존 중앙값의 집계 표본 중 총연면적 차이가 작은 최대 3건. 전체 집계 표본은 구조화 비교 근거에 보존하며, 3건의 중앙값을 새로 계산하지 않음.'),
        dict(id='contract_benchmark_population', title='공사비 단가 중앙값 산정에 사용된 전체 사례',
             rows=cohort.get('observations', []), status=cohort.get('status') or 'unavailable',
             reason=cohort.get('reason'), cohort_ref=cohort.get('cohort_ref'),
             sample_count=cohort.get('sample_count'), p50_krw_m2=cohort.get('p50_krw_m2'),
             reference_month=cohort.get('reference_month'), reference_index_value=cohort.get('reference_index_value'),
             as_of=cohort.get('as_of'), area_basis=cohort.get('area_basis'), vat_basis=cohort.get('vat_basis')),
        dict(id='development_quantity_evidence', title='기준안·미채택 개발 대안의 일반분양 물량 근거',
             rows=[dict(row, assumptions=(candidate.get('assumptions') or {}) if
                        row['scope'] == 'unadopted_preliminary_candidate' else None)
                   for row in quantities if row['field'] == 'general_sale_units'],
             observations=[row for row in project_observations if row.get('field') in (
                 'general_sale_units', 'development_plan', 'housing_models')],
             candidate_evidence=candidate.get('evidence'),
             binding=snapshot['binding'], candidate_binding=candidate.get('binding')),
        dict(id='association_evidence', title='조합 및 사업 규모 확인 자료',
             rows=[row for row in project_observations if row.get('field') in (
                 'association_revenue', 'association_expenditure', 'pre_development_valuation',
                 'post_development_valuation', 'official_proportional_rate', 'approval_history',
                 'member_units', 'total_units', 'general_sale_units')],
             binding=snapshot['binding']),
        dict(id='legal_observations', title='사업지 관련 도시계획·규제 자료',
             rows=[dict(row, observation_group=group)
                   for group in ('observations', 'registry_observations') for row in far.get(group, [])],
             status=far.get('status') or 'unavailable', reasons=far.get('reasons', []),
             conflicts=far.get('conflicts', []), binding=regulatory.get('binding'),
             applicability=legal.get('applicability')),
        dict(id='risk_alternative', title='검토용 대안의 개략 사업수지와 위험',
             rows=[dict(row, baseline_binding=sections['economic_analysis']['binding'])
                   for _, _, row in economic_scenarios(sections.get('economic_analysis', {}))]),
        dict(id='contract_cost_cases', title='별도 유사사업의 계약 당시·물가 보정 공사비 (중앙값 산정 사례와 별도)',
             rows=historical.get('observations', []), edition=historical.get('edition'),
             reference_month=historical.get('reference_month'), sample_count=historical.get('sample_count'),
             unit=historical.get('unit'), area_basis=historical.get('area_basis')),
        dict(id='market_competition', title='청약 경쟁률 참고 관측',
             rows=[dict(item, scope='regional_reference_only') for item in reviewed_supply.get('competition', [])],
             state='reference_only' if reviewed_supply.get('competition') else
                   'unavailable' if reviewed_supply.get('state') == 'unavailable' else 'insufficient_data',
             reason=reviewed_supply.get('reason') if reviewed_supply.get('state') == 'unavailable' else None,
             note='관측 청약 경쟁률이며 실제 분양계약률이나 미래 수요가 아님.'),
        dict(id='market_resupply', title='잔여·재공급 참고 관측',
             rows=[dict(item, scope='regional_reference_only') for item in reviewed_supply.get('remaining_or_resupply', [])],
             state='reference_only' if reviewed_supply.get('remaining_or_resupply') else
                   'unavailable' if reviewed_supply.get('state') == 'unavailable' else 'insufficient_data',
             reason=reviewed_supply.get('reason') if reviewed_supply.get('state') == 'unavailable' else None,
             note='최초 공급 물량과 합산하지 않으며 실제 미계약 물량 전체를 의미하지 않음.'),
        dict(id='market_discovery', title='사업지 관련 여부 미확인 분양 공고',
             rows=[dict(item, scope='unverified_reference_only') for item in supply_discovery.get('candidates', [])],
             state=supply_discovery.get('state', evidence_section.get('status')),
             reason=supply_discovery.get('reason') or evidence_section.get('reason'),
             binding=evidence_section.get('binding'), sources=supply_discovery.get('sources'),
             match_status=supply_discovery.get('match_status'), count=supply_discovery.get('count'),
             searched_rows=supply_discovery.get('searched_rows'), truncated=supply_discovery.get('truncated'),
             housing_models_state=supply_discovery.get('housing_models_state'),
             note='이름·주소 탐색 후보이며 사업지와의 관계 미확인. 개발 및 경제 산정에 자동 반영하지 않음.'),
        dict(id='development_assumptions', title='개발계획 산정 근거' if expected else '검토용 개발 대안의 가정 및 근거',
             rows=[dict(field=field, assumption=detail,
                        status=detail.get('status') if isinstance(detail, dict) else None,
                        scope=assumption_scope, binding=product.get('binding'))
                   for assumption_scope, product in ((current_scope, expected), ('unadopted_preliminary_candidate', candidate))
                   for field, detail in (product.get('assumptions') or {}).items()],
             state=(expected or candidate).get('status'), reason=(expected or candidate).get('reason'),
             missing_inputs=(expected or candidate).get('missing_inputs', []),
             limitations=(expected or candidate).get('limitations', [])),
        dict(id='development_schedule', title='기준안과 검토용 대안의 일정 및 공사기간',
             rows=[dict(scope=scope, schedule=schedule, construction_duration=duration,
                        binding=scope_binding, status='available' if schedule or duration else 'unavailable')
                   for scope, schedule, duration, scope_binding in (
                       [(current_scope, development.get('current_schedule'),
                         development.get('current_construction_duration'), snapshot.get('binding'))] +
                       ([('unadopted_preliminary_candidate', candidate.get('schedule'),
                          candidate.get('construction_duration'), candidate.get('binding'))]
                        if candidate.get('plan') else []))],
             candidate_status=candidate.get('status'), candidate_reason=candidate.get('reason'),
             note=None if expected else '기존 일정과 공사기간 비교 근거를 구분하며 미채택 후보의 확정 일정을 의미하지 않음.'),
        dict(id='development_housing_mix', title='기준안·미채택 대안 주택형 및 분양 물량',
             rows=[dict(row, scope=scope) for scope, plan in (
                 (current_scope, development['current_plan']),
                 ('unadopted_preliminary_candidate', candidate.get('plan') or {}))
                   for row in (plan.get('products') or [])],
             note=None if expected else '기준안과 미채택 대안의 주택형 구성.'),
        dict(id='development_sale_price', title='기준안·미채택 대안 분양가격 조건',
             rows=[dict(row, scope=scope) for scope, price_rows in (
                 (current_scope, development.get('current_price_rows')),
                 ('unadopted_preliminary_candidate', candidate.get('price_rows')))
                   for row in (price_rows or [])], candidate_price_basis=candidate.get('price_basis'),
             note=None if expected else '비교 공고의 최고 분양가는 참고값입니다.'),
        dict(id='legal_evidence', title='현재 사업지 관련 법령·조문 참고',
             rows=legal_current.get('evidence', []), state=legal_current.get('status'),
             binding=legal_current.get('binding'), note='법적 적용 여부 및 적합성은 별도 전문 검토 필요.'),
        dict(id='legal_constraints', title='개발조건 관련 조건부 용적률·건폐율 근거',
             rows=(legal_current.get('legal_constraints') or {}).get('constraints', []),
             missing=(legal_current.get('legal_constraints') or {}).get('missing', []),
             spatial_context=legal_current.get('site_regulatory_context'),
             candidate_constraints=(legal_candidate.get('legal_constraints') or {}).get('constraints', []),
             candidate_application=legal.get('constraint_application', []),
             note='일반 조례 기준의 조건부 참고. 전체 사업지 적용 및 예외·완화 여부 미확인.'),
        dict(id='macro_reference', title='기준금리·시장금리 및 외부 비용환경',
             rows=sections['macro'].get('observations', []), status=sections['macro']['status'],
              reason=sections['macro'].get('reason'), reference_date=sections['macro'].get('reference_date'),
              note=MACRO_NOTE),
        dict(id='bilateral_economics', title='기준안과 검토용 대안의 경제조건 비교',
             rows=[dict(row, alternative_id=alt['id'], alternative_title=alt['title'])
                   for alt in bilateral['alternatives'] for row in alt['rows']],
             alternatives=[{k:v for k,v in alt.items() if k != 'rows'}
                           for alt in bilateral['alternatives']],
             note=bilateral['contractor_scope']),
        dict(id='association_burden', title='조합 측 사업부담 변화',
             rows=bilateral['association']['rows'] or [bilateral['association']],
             status=bilateral['association']['status'], reason=bilateral['association']['reason'],
             note=bilateral['association']['limitation']),
        dict(id='risk_assumptions', title='추가 검증이 필요한 가정과 조건',
             rows=sections['risk'].get('assumption_findings', [])),
        dict(id='risk_metric_gaps', title='산정하지 못한 지표와 추가 확인 자료',
             rows=report_metric_gaps(sections),
             note='기준안 미산정, 대안 자체 미산정, 비교 불가 사유를 구분합니다. 비교 불가만으로 대안 입력 부족을 단정하지 않습니다.'),
    ])
    # User-facing notes do not change the authoritative association calculation scope.
    next(table for table in tables if table['id'] == 'association_burden')['note'] = (
        '일반분양 수입·공사비 및 비교 가능한 금융비용의 변화만 비교합니다. '
        '기타 수입·사업비·배분조건이 동일하다는 가정의 부분 변화이며 실제 분담금이나 전체 사업수지가 아닙니다.')
    # Optional reference observations are shown only when actually returned.
    optional_market_ids = {'market_competition', 'market_resupply', 'market_discovery'}
    tables = [table for table in tables if table['id'] not in optional_market_ids or table['rows']]
    extra_market_ids = [table['id'] for table in tables if table['id'] in optional_market_ids]
    for table in tables:
        table['rows'] = [display_row(row) for row in table['rows']]
        table.update(display_row({k:v for k,v in table.items() if k in ('status','state','reason','scope','unit','missing_inputs')}))
        # Frontend may use these column names instead of exposing transport keys.
        # Other keys remain available in the detailed typed result.
        if table['id'] == 'legal_evidence':
            # Legal sources are references, not alternatives awaiting adoption.
            # Preserve the original evidence and applicability flags in each row.
            columns = (
                ('title', '법령명'), ('locator', '조문·원문 위치'),
                ('text', '조문 내용'), ('effective_date', '시행일'),
                ('reference_date', '자료 기준일'), ('source_url', '원문'),
            )
            table['display_columns'] = [dict(key=key, label=label) for key, label in columns]
        else:
            table['display_columns'] = display_columns(table['rows'])
    charts = []
    for series in sections['macro'].get('series', []):
        points = [dict(x=row['observation_date'], y=float(row['rate_percent']),
                       snapshot_id=row['snapshot_id'], revision=row['revision'])
                  for row in series['observations']]
        if points:
            charts.append(dict(id='macro_' + series['indicator_id'], table_id='macro_reference',
                               title=series['label'], kind='line', x_unit='date', y_unit='annual_percent',
                               points=points, scope='national_reference_only',
                               period=dict(start=sections['macro'].get('period_start'),
                                           end=sections['macro'].get('reference_date'))))
    # Use the same wide-area selection as the old/new comparison, not a second query.
    area_comparison = market.get('area_comparison') or {}
    chart_sample = area_comparison.get('chart_sample') or []
    points = []
    for row in (chart_sample or analysis.get('observations', []))[:100]:
        if row.get('exclusive_m2') is None or row.get('price_krw') is None or row.get('id') is None:
            continue
        try:
            age = int(str(row.get('date'))[:4]) - int(row.get('build_year'))
        except (TypeError, ValueError):
            age = -1
        cohort = 'new' if 0 <= age <= 5 else 'old' if age >= 21 else 'other' if age >= 6 else 'unknown'
        points.append(dict(x=row['exclusive_m2'], y=row['price_krw'], observation_id=row['id'],
                           cohort=cohort, name=row.get('name'), build_year=row.get('build_year')))
    if points:
        charts.append(dict(id='transaction_page', table_id='market_transactions', title='전용면적별 실거래가격 분포', kind='scatter', x_unit='m2', y_unit='KRW',
                           points=points, scope='district_chart_sample' if chart_sample else 'returned_page_only',
                           sample_version=area_comparison.get('sample_version') if chart_sample else analysis.get('sample_version'),
                           sources=area_comparison.get('market_sources') if chart_sample else observed.get('sources'),
                           period=area_comparison.get('period') if chart_sample else analysis.get('period')))
    applied_rate = expected_financing_rate_table(expected)
    if applied_rate:
        tables.append(applied_rate)
    periods = sections['economics'].get('periods') or []
    if periods and expected:
        tables.append(dict(id='expected_monthly_cash_flow', title='예상 월별 자금수지',
                           scope='expected_report', binding=sections['economics'].get('binding'),
                           rows=[{key: row[key] for key in ('month', 'receipts', 'payments', 'financing_cost',
                                                          'closing_cash', 'cash_deficit')} for row in periods],
                           display_columns=[dict(key=key, label=label) for key, label in (
                               ('month', '월'), ('receipts', '분양 수입 (원)'), ('payments', '공사비 (원)'),
                               ('financing_cost', '금융비용 (원)'), ('closing_cash', '월말 자금 (원)'),
                               ('cash_deficit', '자금부족액 (원)'))]))
    cash_points = [dict(x=row['month'], y=row['cash_deficit']) for row in periods
                   if row.get('month') is not None and row.get('cash_deficit') is not None]
    if cash_points:
        charts.append(dict(id='current_cash_deficit', table_id='current_economics', title='기준안 월별 자금부족액', kind='line', x_unit='month', y_unit='KRW',
                           points=cash_points, scope=sections['economics'].get('scope', 'current_session_only'),
                           binding=sections['economics'].get('binding'),
                           baseline_reference=sections['economics'].get('baseline_reference')))
    return dict(title='통합 수주 사전검토서', tables=tables, charts=charts,
                sections=[
                    dict(id='profile', table_ids=['project_profile'], title='사업 규모 및 현황', source_sections=['profile', 'evidence']),
                    dict(id='market', table_ids=['market_age_area','market_area_supply','market_transactions','market_supply'] + extra_market_ids, title='분양시장', source_sections=['comparisons', 'standard_evidence', 'evidence']),
                    dict(id='contracts', table_ids=['contract_benchmark','contract_history','contract_benchmark_cohort','contract_benchmark_population','contract_cost_cases','contract_observations','contract_disclosures'], title='유사사업 및 도급조건', source_sections=['comparisons', 'evidence']),
                    dict(id='development', table_ids=['development_conditions','development_quantity_evidence','association_evidence','development_housing_mix','development_sale_price','development_assumptions','development_schedule','legal_evidence','legal_constraints','legal_observations'], title='개발계획 및 법률 근거', source_sections=['development', 'legal']),
                    dict(id='financing', table_ids=['macro_reference','pf_rates'] + (['expected_financing_rate'] if applied_rate else []),
                         title='외부 경제환경 및 PF', source_sections=['macro', 'pf', 'development']),
                    dict(id='economics', table_ids=['bilateral_economics','current_economics','candidate_economics','association_burden']
                         + (['expected_monthly_cash_flow'] if periods and expected else []), title='건설사·조합 경제조건', source_sections=['economics', 'candidate_economics', 'bilateral']),
                    dict(id='risk', table_ids=['risk_sensitivity','risk_reverse','risk_assumptions','risk_metric_gaps','risk_alternative'], title='자금부담 및 위험', source_sections=['risk']),
                    dict(id='summary', table_ids=['review_highlights','priority_checks','next_checks','review_limitations'], title='종합 및 후속 확인', source_sections=['next_checks', 'limitations'])])


DETAIL_TABLES = {'contract_history', 'contract_observations', 'contract_disclosures', 'contract_cost_cases',
                 'contract_benchmark_population', 'association_burden', 'association_evidence'}


def select_report(full_report, *, section_ids=(), table_ids=(), row_number=None):
    """Project an existing server-bound report; never call a producer.

    The caller owns authorization and snapshot binding. Omission is a
    presentation choice, not a change to review results or their availability.
    """
    if (not isinstance(section_ids, (list, tuple)) or not isinstance(table_ids, (list, tuple))
            or not (section_ids or table_ids)
            or any(not isinstance(value, str) for value in (*section_ids, *table_ids))):
        raise SessionError('ax_invalid_report_selection', 422)
    sections = full_report['sections']
    tables = full_report['tables']
    known_sections = {section['id'] for section in sections}
    known_tables = {table['id'] for table in tables}
    if set(section_ids) - known_sections or set(table_ids) - known_tables:
        raise SessionError('ax_invalid_report_selection', 422)
    selected = set(table_ids)
    for section in sections:
        if section['id'] in section_ids:
            selected.update(section['table_ids'])
    projected = []
    partial = []
    for section in sections:
        ids = [value for value in section['table_ids'] if value in selected]
        if ids:
            projected.append(dict(section, table_ids=ids))
            if len(ids) != len(section['table_ids']):
                partial.append(section['id'])
    selected_tables = [table for table in tables if table['id'] in selected]
    if row_number is not None:
        if (section_ids or len(selected_tables) != 1 or selected_tables[0]['id'] not in DETAIL_TABLES
                or type(row_number) is not int or not 1 <= row_number <= len(selected_tables[0]['rows'])):
            raise SessionError('ax_invalid_report_selection', 422)
        selected_tables = [dict(selected_tables[0], rows=[selected_tables[0]['rows'][row_number - 1]])]
    return dict(full_report, sections=projected, tables=selected_tables,
                charts=[chart for chart in full_report['charts'] if row_number is None and chart.get('table_id') in selected],
                selection=dict(scope='presentation_only', complete=selected == known_tables and row_number is None,
                               row_number=row_number,
                               selected_section_ids=[section['id'] for section in projected],
                               selected_table_ids=[table['id'] for table in tables if table['id'] in selected],
                               partial_section_ids=partial,
                               omitted_section_ids=[section['id'] for section in sections
                                                    if section['id'] not in {item['id'] for item in projected}],
                               omitted_table_ids=[table['id'] for table in tables if table['id'] not in selected],
                               note='표시 범위만 선택했으며 생략된 부분의 검토 결과는 변경하지 않음.'))


def review(reverse, context, envelope, operation_id, intent, *, candidate_sink=None, baseline_sink=None):
    if set(intent) != {'path'}:
        raise SessionError('ax_invalid_review_input')
    view = envelope['view']
    request = view['request']
    plan = request['plan']
    source = view.get('source') or {}
    project = source.get('project_review') or {}
    catalog_id = project.get('catalog_id')
    binding = dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                   revision=view.get('revision'), request_sequence=view.get('request_sequence'),
                   source_snapshot=view.get('snapshot_id'), source_version=source.get('source_version'), site_id=plan.get('site_id'),
                   catalog_id=catalog_id, reference_date=plan.get('reference_date'),
                   input_hash=digest(request))
    identity_conflict = bool(project.get('identity_conflict'))
    profile = dict(status='partial' if project else 'unavailable', project=project,
                   identity_status='conflicting' if identity_conflict else 'review_required',
                   rows=[dict(field=field, value=plan.get(field), scope='current_session_plan',
                              evidence_status=plan.get('evidence_status'),
                              status='available' if plan.get(field) is not None else 'unavailable')
                         for field in ('total_units', 'allocations', 'areas', 'reference_date')])
    for field, value in ((project.get('basic_information') or {}).get('fields') or {}).items():
        profile['rows'].append(dict(field=field, value=value, scope='project_review_basic_information',
                                    status='reference_only' if identity_conflict else
                                           'available' if value is not None else 'unavailable'))
    vicinity = project.get('vicinity')
    address = vicinity.get('address') if isinstance(vicinity, dict) else vicinity
    if not identity_conflict and isinstance(address, str) and address.strip():
        profile['rows'].append(dict(field='address', value=address, scope='project_review_basic_information',
                                    status='reference_only', reference_date=project.get('catalog_date')))
    comparisons, failures = {}, []
    if not identity_conflict:
        for purposes in ({'construction_cost', 'construction_duration', 'development_scale'}, {'market'}):
            result = attempt(lambda: collect(view, purposes, standard=True, expected_report=True))
            if result.get('status') == 'unavailable':
                failures.append(dict(purposes=sorted(purposes), reason=result['reason']))
            else:
                comparisons.update(result)
    else:
        failures.append(dict(reason='project_identity_conflict'))
    spatial = dict(state='unavailable')
    if catalog_id and not identity_conflict:
        observed_spatial = attempt(lambda: project_spatial_evidence(catalog_id))
        if (observed_spatial.get('catalog_id') == catalog_id
                and observed_spatial.get('catalog_edition') == catalog_id.rpartition(':')[0]):
            spatial = observed_spatial | {'retrieval': 'current_reference_lookup'}
    # Reuse the already identity-bound Atlas location; no additional lookup.
    address_fields = ('address', '위치', '소재지', '주소', '지번주소', '사업지 주소', '대표주소')
    if not identity_conflict and not any(
            row['field'] in address_fields and isinstance(row.get('value'), str) and row['value'].strip()
            for row in profile['rows']):
        location = spatial.get('location') or {}
        regional = project.get('regional_evidence') or {}
        regional_address = (regional.get('address') or {}) if regional.get('catalog_id') == catalog_id else {}
        for value, origin in (
                (location.get('address'), location),
                (regional_address.get('normalized_lot'), regional.get('source') or {}),
                (regional_address.get('raw'), regional.get('source') or {})):
            if isinstance(value, str) and value.strip():
                profile['rows'].append(dict(field='address', value=value.strip(),
                    scope='project_review_basic_information', status='reference_only',
                    reference_date=origin.get('reference_date'), source_url=origin.get('source_url')))
                break
    discovery = unavailable('catalog_id_missing')
    if catalog_id and not identity_conflict:
        discovery = attempt(lambda: evidence(reverse, None, envelope, operation_id,
                            dict(path='evidence', catalog_id=catalog_id, required_fields=[
                                'development_plan', 'construction_contract', 'supply_announcements', 'housing_models']), spatial=spatial))
        if (discovery.get('binding') or {}).get('retrieved_snapshot') not in (None, binding['source_snapshot']):
            discovery.pop('operation_id', None)
            discovery = dict(status='unavailable', reason='session_source_snapshot_changed',
                             reference_only=discovery)
    if identity_conflict:
        discovery = unavailable('project_identity_conflict')
    baseline = review_baseline(reverse.store, envelope, binding)
    provenance = baseline.provenance
    scope = 'detached_report_current_inputs' if provenance['origin'] == 'detached_report' else 'current_session'
    economics = (finance_section(baseline.result, scope, standard_baseline=True)
                 if baseline.result is not None else unavailable(provenance['reason'], rows=[
                     dict(metric=key, label=label, unit=unit, value=None, status='unavailable',
                          reason=provenance['reason'], missing_inputs=[])
                     for key, (label, unit) in {**METRICS, **BASELINE_CASH_FLOW}.items()]))
    economics['baseline_context'] = provenance
    economics['baseline_reference'] = baseline.reference
    if baseline.result is not None:
        economics.update(project_cash_flow=baseline.result.get('project_cash_flow'),
                         no_modeled_cash_shortfall=baseline.result.get('no_modeled_cash_shortfall'))
    pf = unavailable('project_identity_conflict') if identity_conflict else attempt(lambda: pf_reference(catalog_id))
    macro = attempt(macro_reference)
    present = {row['metric'] for row in economics.get('rows', []) if row['value'] is not None}
    candidate = (unavailable('project_identity_conflict') if identity_conflict else
                 dict(status='not_requested', reason='current_core_totals_available'))
    quantity_values = (view.get('quantity_result') or {}).get('values') or {}
    needs_development = any(quantity_values.get(k) is None for k in
                            ('total_units', 'general_sale_units', 'legal_site_area_m2', 'total_gfa_m2',
                             'mathematical_far_percent', 'bcr_percent'))
    needs_finance = not {'finance_cost', 'maximum_cash_deficit'} <= present
    schedule = request.get('project_schedule') or {}
    has_duration = ((request.get('construction_benchmark') or {}).get('duration')
                    or (schedule.get('construction_start') and schedule.get('construction_end')))
    if not identity_conflict and (needs_development or needs_finance or not has_duration
                                  or not {'revenue', 'cost_before_finance'} <= present):
        project_rate = attempt(lambda: eligible_project_rate(envelope, pf)) if needs_finance else {}
        candidate = attempt(lambda: preliminary_workflow(
            reverse, None, envelope, operation_id,
            dict(path='preliminary', purposes=['construction_cost', 'construction_duration',
                                               'development_scale', 'market', 'public_sale_revenue']),
            shared_comparisons=comparisons, report_baseline=baseline,
            expected_report=True, spatial=spatial, macro=macro,
            project_pf=project_rate if project_rate.get('value') is not None else None))
    if candidate.get('candidate_request'):
        proposed = expected_review_baseline(envelope, baseline, candidate)
        if proposed is not baseline:
            proposed_rows = finance_section(proposed.result, 'expected_report', standard_baseline=True)['rows']
            proposed_present = {row['metric'] for row in proposed_rows if row['value'] is not None}
            # Input preservation is checked by expected_review_baseline.
            # Dependent metrics may legitimately change or disappear after
            # completing the schedule (for example, no shortfall month).
            protected = present & {'revenue', 'cost_before_finance', 'finance_cost', 'maximum_cash_deficit'}
            if protected <= proposed_present:
                baseline = proposed
            else:
                LOGGER.info('AX expected baseline omitted previously available metrics: %s',
                            sorted(protected - proposed_present))
    expected = baseline.provenance.get('report_basis') == 'expected_report'
    report_request = baseline.view['request'] if expected else request
    report_quantity = baseline.view['quantity_result'] if expected else view.get('quantity_result')
    report_prices = report_request['scenario'].get('price_rows')
    if expected:
        economics = finance_section(baseline.result, 'expected_report', standard_baseline=True)
        base_evidence = report_request['budget']['base_evidence']
        assumptions = candidate.get('assumptions') or {}
        price_status = base_evidence.get('general_sale', {}).get('status')
        total_finance = (report_request['finance'].get('cost_assumption') or {}).get('total') or {}
        origins = {
            'revenue': 'assumed' if assumptions.get('housing_units') else price_status,
            'cost_before_finance': base_evidence.get('construction', {}).get('status'),
            'finance_cost': 'assumed' if assumptions.get('financing') else total_finance.get('status'),
        }
        previous_prices = {row['row_id']: row for row in request['scenario'].get('price_rows') or []}
        old_price_status = request['budget']['base_evidence'].get('general_sale', {}).get('status')
        benchmarks = (report_request.get('sale_price_benchmarks') or {}).get('rows') or {}
        if report_prices:
            report_prices = [dict(row, value_origin=(
                {'observed': 'observed', 'market_assumed': 'assumed'}.get(
                    (benchmarks.get(row['row_id']) or {}).get('value_kind'))
                or (old_price_status if row == previous_prices.get(row['row_id']) else price_status)
            )) if row.get('price_krw') is not None else row for row in report_prices]
        for row in economics['rows']:
            row['scope'] = 'expected_report'
            origin = origins.get(row['metric'], 'assumed' if (
                'assumed' in origins.values() or assumptions.get('project_schedule')) else None)
            if row.get('value') is not None and origin in ('observed', 'assumed'):
                row['value_origin'] = origin
        economics.update(baseline_context=baseline.provenance, baseline_reference=baseline.reference,
                         project_cash_flow=baseline.result.get('project_cash_flow'),
                         no_modeled_cash_shortfall=baseline.result.get('no_modeled_cash_shortfall'))
        candidate_finance = dict(status='not_requested', reason='expected_report_baseline')
        for row in profile['rows']:
            if row['scope'] == 'current_session_plan' and row['field'] in ('total_units', 'allocations', 'areas'):
                if row.get('value') != report_request['plan'].get(row['field']):
                    row.update(value=report_request['plan'].get(row['field']), scope='expected_report',
                               evidence_status='assumed', value_origin='assumed', status='available')
    elif candidate.get('candidate_request') == request:
        candidate_finance = dict(status='not_requested', reason='candidate_finance_same_as_baseline')
    else:
        candidate_finance = compare_development_finance(view, candidate, economics)
    risk = attempt(lambda: diagnose(reverse, None, envelope, operation_id, dict(path='diagnose'),
                                   shared_comparisons=(comparisons, failures), shared_pf=pf,
                                   shared_macro=macro, allow_approval=False,
                                   standard_review=True, standard_baseline=baseline))
    # Producer operation IDs are transport metadata, not part of the review content.
    for item in (discovery, candidate, risk):
        item.pop('operation_id', None)
    # The default report never promotes a diagnosis preview into an approval action.
    for item in risk.get('reverse_results', []) + risk.get('sensitivity_results', []):
        item.pop('approval', None)
    candidate_legal = candidate.get('legal') or {}
    # The default preliminary producer asks for the same site, date and legal topics.
    # Reuse only that exact reference; never adopt its candidate constraint application.
    if identity_conflict:
        current_legal = unavailable('project_identity_conflict')
    elif (candidate_legal.get('site_id') == plan.get('site_id') and
          candidate_legal.get('reference_date') == plan.get('reference_date') and
          set(candidate_legal.get('review_topics') or []) == {'development_scale', 'area_definition', 'housing_mix'}):
        current_legal = candidate_legal
    else:
        current_legal = attempt(lambda: legal_evidence(source, plan,
                               {'development_scale', 'public_sale_revenue'}, {}))
    legal = dict(status='partial' if project.get('regulatory_evaluations') or
                 current_legal.get('evidence') or candidate.get('legal') else 'unavailable',
                 current_advisory=current_legal,
                 observations=project.get('regulatory_evaluations'), applicability='needs_expert',
                 advisory=candidate.get('legal'),
                 constraint_application=candidate.get('legal_constraint_application', []),
                 reason=None if current_legal.get('evidence') else current_legal.get('reason') or 'legal_evidence_unavailable')
    limits = [
        *([dict(section='macro', reason=macro.get('reason') or macro['status'])]
          if macro['status'] != 'available' else []),
        *([dict(section='legal', reason=legal['reason'])] if legal['reason'] else []),
        dict(section='risk', reason='conditional_schedule_rate_previews_require_eligible_inputs'),
        dict(section='snapshot', reason='live_result_only_not_archived'),
    ] + failures
    for name, item in (('evidence', discovery), ('economics', economics),
                       ('development_candidate', candidate), ('candidate_economics', candidate_finance),
                       ('risk', risk), ('pf', pf)):
        if item.get('status') in ('unavailable', 'blocked'):
            limits.append(dict(section=name, reason=item.get('reason') or item['status']))
    standard = standard_evidence(comparisons)
    bilateral = economic_alternatives(economics, candidate_finance, risk, binding)
    if bilateral['association']['reason']:
        limits.append(dict(section='economics', reason=bilateral['association']['reason']))
    for row in bilateral['association']['rows']:
        if row['reason'] and row['reason'] != bilateral['association']['reason']:
            limits.append(dict(section='economics', reason=row['reason'], alternative_id=row['alternative_id']))
    market = comparisons.get('market') or {}
    area = market.get('area_comparison') or {}
    supply = market.get('reviewed_supply') or {}
    history = (comparisons.get('construction_cost') or {}).get('contract_history') or {}
    for name, state, reason in (
            ('market_transactions', 'unavailable' if market.get('reason') == 'market_retrieval_failed' else market.get('state'), market.get('reason')),
            ('market_area', area.get('market_state') or area.get('state'),
             area.get('market_reason') or area.get('reason')),
            ('market_supply', supply.get('state'), supply.get('reason')),
            ('contract_history', history.get('state'), history.get('reason')),
            ('market_discovery', (discovery.get('market') or {}).get('state'),
             (discovery.get('market') or {}).get('reason')),
            ('contract_disclosures', (discovery.get('disclosures') or {}).get('state'),
             (discovery.get('disclosures') or {}).get('reason'))):
        if reason:
            limits.append(dict(section=name, status=state, reason=reason))
        elif state in ('unavailable', 'unsupported', 'insufficient_data', 'blocked'):
            limits.append(dict(section=name, status=state, reason='comparison_evidence_unavailable'))
    sections = dict(profile=profile, evidence=discovery, comparisons=comparisons,
                    standard_evidence=standard, bilateral=bilateral,
                    development=dict(current_plan=report_request['plan'], current_quantity=report_quantity,
                                     current_schedule=report_request.get('project_schedule'),
                                     current_construction_duration=((report_request.get('construction_benchmark') or {}).get('duration')
                                         or ({'adopted_months': candidate['assumptions']['project_schedule']['construction_months'],
                                              'classification': 'standard_scenario'}
                                             if expected and candidate['assumptions'].get('project_schedule') else None)),
                                     current_price_rows=report_prices,
                                     candidate=(dict(status='not_requested', reason='expected_report_baseline')
                                                if expected else candidate_development(candidate)),
                                     spatial_reference=spatial,
                                     ratio_references=(candidate.get('assumptions') or {}).get('expected_ratios', {}),
                                     **(dict(current_scope='expected_report', expected=candidate_development(candidate),
                                             session_quantity=view.get('quantity_result')) if expected else {})),
                    legal=legal, macro=macro, pf=pf,
                    economics=economics, candidate_economics=candidate_finance,
                    risk=risk, next_checks=next_checks(discovery, candidate, risk), limitations=limits)
    snapshot = dict(schema_version='ax-review-standard-1', binding=binding, sections=sections,
                    scope='live_read_only_review', archived=False,
                    retention=dict(mode='live_only', management_registration_required=True,
                                   complete_archive_verified=False),
                    input_basis=dict(current_input_hash=digest(report_request),
                                     candidate_input_hash=(candidate_finance.get('binding') or {}).get('input_hash'),
                                     current_plan_scope='expected_report' if expected else 'session_plan',
                                     candidate_adopted=False,
                                     **(dict(session_input_hash=binding['input_hash']) if expected else {})))
    # Use a content hash, not a new persistence service or a claimed historical record.
    # Existing producer output may contain Decimal. Hash the exact API wire form.
    snapshot = json.loads(json.dumps(snapshot, ensure_ascii=False, allow_nan=False,
                                     default=decimal_json))
    snapshot['snapshot_hash'] = digest(snapshot)
    # A nonempty producer envelope or a reference date alone is not usable data.
    comparable_values = any((item.get('evidence') or item).get('classification') in
                            ('direct_contract_evidence', 'supported_benchmark', 'reference_only')
                            for item in comparisons.values())
    market = comparisons.get('market') or {}
    market_analysis = (market.get('observations') or {}).get('analysis') or {}
    market_values = bool(market_analysis.get('observations') or
                         (market.get('reviewed_supply') or {}).get('prototypes') or
                         (market.get('area_comparison') or {}).get('rows') or
                         ((comparisons.get('construction_cost') or {}).get('contract_history') or {}).get('histories'))
    profile_values = any(row['value'] not in (None, '', [], {}) for row in profile['rows']
                         if row['field'] not in ('reference_date', 'allocations', 'areas'))
    has_values = bool(profile_values or comparable_values or market_values or
                      any(row['value'] is not None for item in (economics, candidate_finance)
                          for row in item.get('rows', [])) or pf.get('observations') or current_legal.get('evidence'))
    result = dict(path='review', status='partial' if has_values else 'blocked', status_scope='standard_report',
                  operation_id=operation_id, snapshot=snapshot, report=report(snapshot))
    baseline.check_binding(reverse.store, envelope)
    if baseline_sink is not None and has_values:
        baseline_sink.append(baseline)
    if (candidate_sink is not None and not expected and candidate.get('quantity')
            and candidate.get('candidate_request') != request):
        candidate_sink.append(candidate)
    return result


# Report section IDs used by #414 to mark retained data after a failed refresh.
COMPOSITE_SECTIONS = {
    'comparables': {'market': ('market',), 'construction_cost': ('contracts',),
                    'construction_duration': ('contracts',), 'development_scale': ('development',)},
    'preliminary': ('development', 'economics'),
    'diagnose': ('risk',),
    'adjust': ('risk', 'economics'),
    'evidence': ('contracts', 'market'),
    'review': (),
}


def update_composite_review(view, previous, tasks, operation_id=None):
    """Apply compatible producer outputs to the existing live snapshot and renderer."""
    tasks = [task for task in tasks if not task.get('presentation_only') and not task.get('cohort_reselection')
             and not task.get('result', {}).get('referenced_result')
             and task.get('result', {}).get('operation') != 'cohort_reselection'
             and task.get('result', {}).get('operation') != 'economic_search']
    latest = next((index for index in range(len(tasks) - 1, -1, -1)
                   if tasks[index].get('result', {}).get('snapshot')
                   and (tasks[index]['status'] in ('supported', 'partial') or previous is None)), None)
    review_result = previous if latest is None else tasks[latest]['result']
    if latest is not None:
        tasks = tasks[latest + 1:]
    if not review_result:
        return None
    if not any(task.get('economic_change_requested')
               or COMPOSITE_SECTIONS.get(task.get('path')) and (not task.get('result', {}).get('reused_alternative')
                    or task['result'].get('selected_alternative'))
               or task.get('path') == 'review' and not task.get('presentation_only') and task['status'] in ('failed', 'blocked')
               for task in tasks):
        return review_result
    updated = deepcopy(review_result)
    snapshot = updated['snapshot']
    sections = snapshot['sections']
    changes = dict(updated.get('section_updates', {}))
    for item in tasks:
        result = item.get('result') or {}
        path = item.get('path')
        if path == 'review' and item['status'] in ('blocked', 'failed'):
            for section in updated['report']['sections']:
                changes[section['id']] = dict(status='retained', stale=True, query_id=item['query_id'],
                                              operation_id=operation_id, reason='standard_review_refresh_failed')
            continue
        targets = COMPOSITE_SECTIONS.get(path, ())
        if item.get('economic_change_requested') or path == 'diagnose' and (
                result.get('binding') or {}).get('origin') == 'unadopted_preliminary_candidate':
            targets = ('economics', 'risk')
        if path == 'comparables':
            targets = tuple({section for purpose in item.get('purposes', [])
                             for section in targets.get(purpose, ())})
        elif path == 'evidence':
            requested = set(item.get('required_fields', []))
            targets = tuple(section for section, matches in (
                ('contracts', 'construction_contract' in requested), ('market', bool(MARKET_FIELDS & requested)),
            ) if matches)
        if item['status'] in ('needs_clarification', 'out_of_scope'):
            continue
        if not targets or (result.get('reused_alternative') and not result.get('selected_alternative')):
            continue
        eligible = item['status'] in ('supported', 'partial')
        outcomes = {}
        reason = item.get('reason') or 'eligible_replacement_unavailable'
        binding = result.get('binding') or {}
        if eligible and path == 'comparables':
            for purpose, product in result['purposes'].items():
                state = result['outcomes'][purpose]
                if state in ('supported_benchmark', 'direct_contract_evidence', 'reference_only'):
                    sections['comparisons'][purpose] = product
                    success = True
                elif state == 'partial':
                    # Keep the entire prior evidence group on a failed sub-read;
                    # fields within a purpose can share a dataset edition.
                    failed = any(isinstance(value, dict) and (
                                     value.get('state') in ('unavailable', 'failed', 'blocked')
                                     or value.get('market_state') in ('unavailable', 'failed', 'blocked'))
                                 for value in product.values())
                    success = not (failed and purpose in sections['comparisons'])
                    if success:
                        sections['comparisons'][purpose] = product
                else:
                    if purpose not in sections['comparisons']:
                        continue
                    success = False
                for section in COMPOSITE_SECTIONS['comparables'].get(purpose, ()):
                    outcomes[section] = outcomes.get(section, True) and success
            sections['standard_evidence'] = standard_evidence(sections['comparisons'])
            targets = tuple(outcomes)
        elif eligible and path == 'evidence':
            eligible = binding.get('retrieved_snapshot') == snapshot['binding']['source_snapshot']
            if eligible:
                old = sections['evidence']
                requested = set(item.get('required_fields', []))
                sections['evidence'] = dict(old, **{key: value for key, value in result.items()
                    if key not in ('disclosures', 'market') or value.get('state') != 'not_requested'})
                for field in ('missing_fields', 'unsupported_fields'):
                    sections['evidence'][field] = list(dict.fromkeys(
                        [name for name in old.get(field, []) if name not in requested] + result.get(field, [])))
                for field, section in (('disclosures', 'contracts'), ('market', 'market')):
                    state = (result.get(field) or {}).get('state')
                    if state in (None, 'not_requested'):
                        continue
                    outcomes[section] = True
                    previous_data = (old.get(field) or {})
                    if state in ('unavailable', 'failed', 'blocked') and (
                            previous_data.get('items') or previous_data.get('candidates')):
                        sections['evidence'][field] = old[field]
                        outcomes[section] = False
                targets = tuple(outcomes)
            else:
                reason = 'session_source_snapshot_changed'
        elif eligible and path == 'preliminary':
            eligible = bool(result.get('quantity'))
            expected = snapshot['input_basis'].get('current_plan_scope') == 'expected_report'
            if expected and (result.get('report_baseline_reference') != sections['economics'].get('baseline_reference')
                             or not isinstance(result.get('report_candidate_economics'), dict)):
                eligible = False
                reason = 'review_economic_baseline_binding_mismatch'
            if eligible:
                candidate_request = result['candidate_request']
                old_hash = snapshot['input_basis'].get('candidate_input_hash')
                new_hash = digest(candidate_request)
                economics = (result['report_candidate_economics'] if expected else
                             compare_development_finance(view, result, sections['economics']))
                if old_hash != new_hash:
                    sections.pop('candidate_analysis', None)
                    sections.pop('economic_analysis', None)
                snapshot['input_basis']['candidate_input_hash'] = new_hash
                sections['development']['candidate'] = candidate_development(result)
                sections['candidate_economics'] = economics
                sections['legal'].update(advisory=result.get('legal'),
                                         constraint_application=result.get('legal_constraint_application', []))
        elif eligible and path == 'diagnose' and binding.get('origin') == 'unadopted_preliminary_candidate':
            eligible = binding.get('input_hash') == snapshot['input_basis'].get('candidate_input_hash')
            if eligible and item.get('economic_change_requested') and not economic_scenarios(result):
                eligible = False
            if eligible:
                # Preserve baseline tables and canonical risk. Candidate scenarios
                # carry their own binding and are consumed with candidate economics.
                if not result.get('reused_alternative'):
                    sections['candidate_analysis'] = result
                if economic_scenarios(result):
                    sections['economic_analysis'] = result
                else:
                    targets = ('economics',)
                if (result.get('candidate_economics') or {}).get('rows'):
                    economics = result['candidate_economics']
                    economics = dict(economics, comparison_to_current=sections['candidate_economics'].get(
                        'comparison_to_current', []))
                    sections['candidate_economics'] = economics
            else:
                reason = 'review_candidate_binding_mismatch'
        elif eligible and path in ('diagnose', 'adjust'):
            run = (binding.get('run') or {}).get('run') or {}
            reference = sections['economics'].get('baseline_reference') or {}
            bound = (reference.get('origin') == 'canonical' and bool(run)
                     and run.get('binding') == reference.get('calculation_binding')
                     and run.get('request_sequence') == reference.get('calculation_sequence')) or (
                         reference.get('origin') == 'detached_report'
                         and binding.get('report_baseline') == reference)
            requested = bool(result.get('explicit_economic_analysis') or item.get('economic_change_requested'))
            eligible = bound and (bool(economic_scenarios(result)) if requested else
                                  any(result.get(key) for key in ('sensitivity_results', 'reverse_results')))
            if not bound:
                reason = 'review_economic_baseline_binding_mismatch'
            if eligible and requested:
                sections['economic_analysis'] = dict(result,
                    sensitivity_results=[{key: value for key, value in row.items() if key != 'approval'}
                                         for row in result.get('sensitivity_results', [])],
                    reverse_results=[{key: value for key, value in row.items() if key != 'approval'}
                                     for row in result.get('reverse_results', [])])
            elif eligible:
                old = sections['risk']
                risk = dict(result)
                compatible = (old.get('binding', {}).get('run') == binding.get('run')
                              and old.get('binding', {}).get('report_baseline') == binding.get('report_baseline')
                              and old.get('fixed_conditions') == result.get('fixed_conditions'))
                partial_refresh = False
                for key in ('sensitivity_results', 'reverse_results'):
                    replacement = result.get(key, [])
                    retained = []
                    if compatible:
                        for row in old.get(key, []):
                            matches = [fresh for fresh in replacement
                                       if (fresh.get('kind'), fresh.get('variable'), fresh.get('row_id'),
                                           fresh.get('terms'), fresh.get('search')) ==
                                          (row.get('kind'), row.get('variable'), row.get('row_id'),
                                           row.get('terms'), row.get('search'))]
                            if not matches:
                                retained.append(dict(row, stale=True)
                                                if changes.get('risk', {}).get('stale') else row)
                            elif all(fresh.get('analysis_status') not in ('supported', 'partial') for fresh in matches):
                                retained.append(dict(row, stale=True, replacement_reason=matches[0].get('reason')))
                                partial_refresh = True
                    risk[key] = [{field: value for field, value in row.items() if field != 'approval'}
                                 for row in replacement + retained]
                sections['risk'] = risk
                if partial_refresh:
                    changes['risk'] = dict(status='partial', stale=False, query_id=item['query_id'],
                                           operation_id=operation_id, reason=reason)
                    targets = tuple(section for section in targets if section != 'risk')
        for section in targets:
            success = outcomes.get(section, eligible)
            if outcomes and section not in outcomes:
                continue
            changes[section] = dict(status='updated' if success else 'retained',
                                    stale=not success, query_id=item['query_id'], operation_id=operation_id,
                                    reason=None if success else reason)
    if changes == updated.get('section_updates', {}) and sections == review_result['snapshot']['sections']:
        return review_result
    sections['bilateral'] = economic_alternatives(
        sections['economics'], sections['candidate_economics'], sections['risk'], snapshot['binding'],
        sections.get('economic_analysis'))
    sections['next_checks'] = next_checks(sections['evidence'], sections['development']['candidate'], sections['risk'])
    if sections['development'].get('expected'):
        sections['next_checks'].extend(next_checks({}, sections['development']['expected'], {}))
    if sections.get('economic_analysis'):
        sections['next_checks'].extend(dict(row, scope='unadopted_economic_alternative')
                                       for row in sections['economic_analysis'].get('research_priorities', []))
    sections['limitations'] = [item for item in sections['limitations']
                              if not item.get('composite_update') and
                              not str(item.get('reason')).startswith('association_')]
    association = sections['bilateral']['association']
    sections['limitations'].extend(dict(section='economics', reason=row['reason'],
                                        alternative_id=row.get('alternative_id'))
                                   for row in association['rows'] or [association] if row.get('reason'))
    sections['limitations'].extend(dict(change, section=section, composite_update=True)
                                   for section, change in changes.items() if change['stale'])
    snapshot.pop('snapshot_hash', None)
    snapshot = json.loads(json.dumps(snapshot, ensure_ascii=False, allow_nan=False, default=decimal_json))
    snapshot['snapshot_hash'] = digest(snapshot)
    rendered = report(snapshot)
    old_tables = {table['id']: table for table in review_result['report']['tables']}
    new_tables = {table['id']: table for table in rendered['tables']}
    section_ids = {section['id']: section['table_ids'] for section in rendered['sections']}
    for section, change in changes.items():
        if change['status'] != 'updated' or change == review_result.get('section_updates', {}).get(section):
            continue
        if all(old_tables.get(table_id) == new_tables.get(table_id) for table_id in section_ids.get(section, [])):
            change['status'] = 'unchanged'
    return dict(updated, snapshot=snapshot, report=rendered, section_updates=changes)
