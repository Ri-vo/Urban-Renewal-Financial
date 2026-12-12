"""Standard integrated bid review: consume existing producers without adopting alternatives."""
import json
from copy import deepcopy
from decimal import Decimal

from services.data_adapter.service import digest
from services.x1_consumer.api import decimal_json
from services.x1_consumer.fixed_stress import metrics
from services.x1_consumer.comparison import _basis, _comparable_basis
from services.x1_consumer.sessions import SessionError

from .association import association_burden, LIMITATION
from .comparables import collect
from .diagnose import diagnose
from .economics import pf_reference, macro_reference, delta_rows, shortfall_timing
from services.review_ui.macro_evidence import NOTE as MACRO_NOTE
from .evidence import evidence
from .preliminary import legal_evidence, preliminary_workflow
from .standard_economics import review_baseline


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
    except Exception:
        # A producer failure does not erase independent report sections.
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
}
REASON_LABELS = {
    'macro_producer_not_connected': '기준·시장금리 자료 연결 미완료',
    'macro_database_mode_unavailable': 'Macro 금리 DB 조회 모드 미지원',
    'macro_retrieval_failed': 'Macro 금리 자료 조회 실패',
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
    'benchmark_cohort_not_linked': '해당 벤치마크 판본의 실제 집계 표본 연결 미확인',
    'benchmark_cohort_members_missing_or_incompatible': '실제 집계 표본 일부 누락 또는 기준 불일치',
    'benchmark_cohort_after_reference_date': '검토 기준일 이후 판본으로 집계 표본을 연결하지 않음',
    'target_total_gfa_missing': '사업지 총연면적 미확인: 규모 유사 사례 순위 산정 불가',
    'reviewed_supply_snapshot_unavailable': '검토된 공급 자료 판본 조회 불가',
    'reviewed_supply_retrieval_failed': '검토된 공급 자료 조회 실패',
    'no_eligible_initial_supply': '정상 조회 범위 내 적격 최초 공급 사례 없음',
    'market_database_unavailable': '시장 자료 DB 조회 불가',
    'market_edition_incomplete': '시장 자료 판본 구성 불완전',
    'market_read_failed': '공급 공고 탐색 실패',
    'retained_disclosures_unavailable': '보존 도급공시 조회 실패',
    'session_source_snapshot_changed': '조회 판본 변경: 현재 기준안과 결합하지 않음',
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
    'complete_general_sale_prices_required': '전체 일반분양 가격·물량 및 수입 결속 필요',
    'construction_duration_payment_basis_unavailable': '기존 공사비 지급 패턴 또는 일정 확인 필요',
    'goal_metric_unavailable': '목표 지표 산정 조건 부족',
    'canonical_calculation_pending': '세션 계산 진행 중',
    'invalid_run_binding': '세션 입력 또는 계산 결과 결속 불일치',
    'source_state_requires_explicit_refresh_or_fallback_selection': '세션 원천 자료 갱신 또는 대체 자료 확인 필요',
    'candidate_finance_same_as_baseline': '기준안과 동일한 계산 입력',
    'no_modeled_cash_shortfall': '산정한 기간 내 자금부족 없음',
    'metric_unavailable': '산정에 필요한 자료 또는 조건 부족',
    'quantity_unavailable': '개발 물량 산정 자료 부족',
    'evidence_missing': '원천 자료 확인 필요',
    'candidate_input_missing': '대안 구성에 필요한 조건 확인 필요',
    'comparison_evidence_unavailable': '비교에 필요한 적격 자료 부족',
    'legal_evidence_unavailable': '사업지 관련 법령 근거 확인 필요',
    'explicit_balance_period_rate_and_linked_interest_required': '차입잔액·기간·금리 및 연동 이자 확인 필요',
    'current_core_totals_available': '현재 조건에 주요 경제지표가 확보되어 별도 개발 가정 미구성',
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
    if isinstance(row.get('kind'), str) and row['kind'] in SCENARIO_LABELS:
        out['scenario_label'] = SCENARIO_LABELS[row['kind']]
    if label := finance_shock_label(row.get('terms')):
        out['finance_shock_label'] = label
        if row.get('kind') == 'finance_cost':
            out['scenario_label'] = label
        elif row.get('kind') == 'sale_price_level':
            out['scenario_label'] = '비용 증가분 보전 분양가 — ' + label
    return out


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
    quantities = development_rows(development['current_plan'], development.get('current_quantity'),
                                  'current_session')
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
    tables = [
        dict(id='project_profile', title='사업 규모 및 현황', rows=profile['rows']),
        dict(id='market_transactions', title='지역 실거래 표본 (조회 페이지)',
             rows=analysis.get('observations') or [], sample=analysis.get('summary'),
             state=('unavailable' if market.get('reason') == 'market_retrieval_failed' or market_failure
                    else analysis.get('state') or market.get('state')),
             reason=market.get('reason') or market_failure,
             period=analysis.get('period'),
             sources=observed.get('sources'), filters=observed.get('filters')),
        dict(id='market_supply', title='검토된 최초 공급 사례', rows=[
            dict(source=item.get('source'), public_sale_units=item.get('public_sale_units'),
                 **model) for item in supply for model in item.get('models', [])],
             state=reviewed_supply.get('state'), reason=reviewed_supply.get('reason'),
             sample_count=reviewed_supply.get('sample_count')),
        dict(id='contract_disclosures', title='미확인 도급공시 참고 후보',
             rows=disclosures.get('items', []),
             state=disclosures.get('state', evidence_section.get('status')),
             reason=disclosures.get('reason') or evidence_section.get('reason'),
             scope='unverified_reference_only'),
        dict(id='contract_observations', title='사업지 도급계약·공사비 변경 보존 근거',
             rows=[row for row in project_observations if row.get('field') in (
                 'construction_contract', 'construction_cost_amendment')], binding=snapshot['binding']),
        dict(id='contract_benchmark', title='도급·공사기간 비교 근거',
             rows=contract_rows(comparison)),
        dict(id='development_conditions', title='현재·미채택 후보 개발조건', rows=quantities,
             candidate_status=candidate['status'], candidate_reason=candidate.get('reason'),
             candidate_binding=candidate.get('binding')),
        dict(id='current_economics', title='현재 검토조건의 지원 경제지표',
             rows=sections['economics'].get('rows', []),
             binding=sections['economics'].get('binding'), status=sections['economics'].get('status'),
             reason=sections['economics'].get('reason'), missing_inputs=sections['economics'].get('missing_inputs', []),
             baseline_context=sections['economics'].get('baseline_context'),
             calculation_note={
                 'detached_report': '현재 세션 입력으로 보고서용 계산을 수행했습니다. 세션 저장 및 채택 상태는 유지됩니다.',
                 'canonical': '현재 세션에 결속된 기존 계산 결과를 재사용했습니다.',
                 'canonical_pending': '현재 세션의 계산이 진행 중입니다. 완료 후 다시 검토할 수 있습니다.',
             }.get((sections['economics'].get('baseline_context') or {}).get('origin'))),
        dict(id='candidate_economics', title='미채택 개략 후보의 지원 경제지표',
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
        dict(id='risk_reverse', title='현재 조건 역산 검토',
             rows=sections['risk'].get('reverse_results', []),
             reference_policy=sections['risk'].get('reference_policy'),
             note='지원 경제지표의 참고 경계 및 비용 증가분 보전 조건. 수주 승인 기준 또는 시장가격 예측이 아님.',
             status=sections['risk'].get('status') if sections['risk'].get('status') in ('unavailable', 'blocked') else None,
             reason=sections['risk'].get('reason')),
        dict(id='pf_rates', title='PF 참고 금리 관측',
             rows=sections['pf'].get('observations', []),
             status=sections['pf'].get('status'), reason=sections['pf'].get('reason')),
        dict(id='next_checks', title='추가 확인 및 재검토',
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
        dict(id='contract_benchmark_cohort', title='대표 공사비 단가의 실제 집계 표본 중 규모 유사 사례',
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
        dict(id='contract_benchmark_population', title='대표 공사비 중앙값의 전체 집계 표본',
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
        dict(id='association_evidence', title='조합·사업 규모 관련 보존 근거',
             rows=[row for row in project_observations if row.get('field') in (
                 'association_revenue', 'association_expenditure', 'pre_development_valuation',
                 'post_development_valuation', 'official_proportional_rate', 'approval_history',
                 'member_units', 'total_units', 'general_sale_units')],
             binding=snapshot['binding']),
        dict(id='legal_observations', title='사업지 규제 관측 근거',
             rows=[dict(row, observation_group=group)
                   for group in ('observations', 'registry_observations') for row in far.get(group, [])],
             status=far.get('status') or 'unavailable', reasons=far.get('reasons', []),
             conflicts=far.get('conflicts', []), binding=regulatory.get('binding'),
             applicability=legal.get('applicability')),
        dict(id='risk_alternative', title='미채택 대안 경제성 및 위험',
             rows=[dict(row, baseline_binding=sections['economic_analysis']['binding'])
                   for _, _, row in economic_scenarios(sections.get('economic_analysis', {}))]),
        dict(id='contract_cost_cases', title='별도 유사사업 원시·시점 보정 공사비 참고 (집계 표본과 구분)',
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
        dict(id='market_discovery', title='미확인 공급 공고 탐색 후보',
             rows=[dict(item, scope='unverified_reference_only') for item in supply_discovery.get('candidates', [])],
             state=supply_discovery.get('state', evidence_section.get('status')),
             reason=supply_discovery.get('reason') or evidence_section.get('reason'),
             binding=evidence_section.get('binding'), sources=supply_discovery.get('sources'),
             match_status=supply_discovery.get('match_status'), count=supply_discovery.get('count'),
             searched_rows=supply_discovery.get('searched_rows'), truncated=supply_discovery.get('truncated'),
             housing_models_state=supply_discovery.get('housing_models_state'),
             note='이름·주소 탐색 후보이며 사업지와의 관계 미확인. 개발 및 경제 산정에 자동 반영하지 않음.'),
        dict(id='development_assumptions', title='미채택 개발안의 가정 및 근거',
             rows=[dict(field=field, assumption=detail,
                        status=detail.get('status') if isinstance(detail, dict) else None,
                        scope='unadopted_preliminary_candidate', binding=candidate.get('binding'))
                   for field, detail in (candidate.get('assumptions') or {}).items()],
             state=candidate.get('status'), reason=candidate.get('reason'),
             missing_inputs=candidate.get('missing_inputs', []), limitations=candidate.get('limitations', []),
             note='가정과 원천 근거는 실제 확정 조건이 아님.'),
        dict(id='development_schedule', title='현재·미채택 후보 일정 및 공사기간 근거',
             rows=[dict(scope=scope, schedule=schedule, construction_duration=duration,
                        binding=scope_binding, status='available' if schedule or duration else 'unavailable')
                   for scope, schedule, duration, scope_binding in (
                       [('current_session', development.get('current_schedule'),
                         development.get('current_construction_duration'), snapshot.get('binding'))] +
                       ([('unadopted_preliminary_candidate', candidate.get('schedule'),
                          candidate.get('construction_duration'), candidate.get('binding'))]
                        if candidate.get('plan') else []))],
             candidate_status=candidate.get('status'), candidate_reason=candidate.get('reason'),
             note='기존 일정과 공사기간 비교 근거를 구분하며 미채택 후보의 확정 일정을 의미하지 않음.'),
        dict(id='development_housing_mix', title='기준안·미채택 대안 주택형 및 분양 물량',
             rows=[dict(row, scope=scope) for scope, plan in (
                 ('current_session', development['current_plan']),
                 ('unadopted_preliminary_candidate', candidate.get('plan') or {}))
                   for row in (plan.get('products') or [])],
             note='기준안과 미채택 대안의 주택형 구성. 미확인 물량을 임의 산정하지 않음.'),
        dict(id='development_sale_price', title='기준안·미채택 대안 분양가격 조건',
             rows=[dict(row, scope=scope) for scope, price_rows in (
                 ('current_session', development.get('current_price_rows')),
                 ('unadopted_preliminary_candidate', candidate.get('price_rows')))
                   for row in (price_rows or [])], candidate_price_basis=candidate.get('price_basis'),
             note='비교 공고 최고가 가정은 미채택 참고값이며 확정 분양가나 지원 예상수입이 아님.'),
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
        dict(id='bilateral_economics', title='기준안과 제한 대안의 경제조건 비교',
             rows=[dict(row, alternative_id=alt['id'], alternative_title=alt['title'])
                   for alt in bilateral['alternatives'] for row in alt['rows']],
             alternatives=[{k:v for k,v in alt.items() if k != 'rows'}
                           for alt in bilateral['alternatives']],
             note=bilateral['contractor_scope']),
        dict(id='association_burden', title='조합 측 사업부담 변화',
             rows=bilateral['association']['rows'] or [bilateral['association']],
             status=bilateral['association']['status'], reason=bilateral['association']['reason'],
             note=bilateral['association']['limitation']),
        dict(id='risk_assumptions', title='취약 가정과 확인할 조건',
             rows=sections['risk'].get('assumption_findings', [])),
        dict(id='risk_metric_gaps', title='기준안·미채택 대안 미산정 지표 및 필요한 자료',
             rows=report_metric_gaps(sections),
             note='기준안 미산정, 대안 자체 미산정, 비교 불가 사유를 구분합니다. 비교 불가만으로 대안 입력 부족을 단정하지 않습니다.'),
    ])
    # Optional reference observations are shown only when actually returned.
    optional_market_ids = {'market_competition', 'market_resupply', 'market_discovery'}
    tables = [table for table in tables if table['id'] not in optional_market_ids or table['rows']]
    extra_market_ids = [table['id'] for table in tables if table['id'] in optional_market_ids]
    for table in tables:
        table['rows'] = [display_row(row) for row in table['rows']]
        table.update(display_row({k:v for k,v in table.items() if k in ('status','state','reason')}))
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
    # Page-level points are not a full transaction distribution.
    points = [dict(x=row['exclusive_m2'], y=row['price_krw'], observation_id=row['id'])
              for row in analysis.get('observations', [])
              if row.get('exclusive_m2') is not None and row.get('price_krw') is not None
              and row.get('id') is not None]
    if points:
        charts.append(dict(id='transaction_page', table_id='market_transactions', kind='scatter', x_unit='m2', y_unit='KRW',
                           points=points, scope='returned_page_only',
                           sample_version=analysis.get('sample_version'),
                           sources=observed.get('sources'), period=analysis.get('period')))
    periods = sections['economics'].get('periods') or []
    cash_points = [dict(x=row['month'], y=row['cash_deficit']) for row in periods
                   if row.get('month') is not None and row.get('cash_deficit') is not None]
    if cash_points:
        charts.append(dict(id='current_cash_deficit', table_id='current_economics', kind='line', x_unit='month', y_unit='KRW',
                           points=cash_points, scope=sections['economics'].get('scope', 'current_session_only'),
                           binding=sections['economics'].get('binding'),
                           baseline_reference=sections['economics'].get('baseline_reference')))
    return dict(title='통합 수주 사전검토서 (Standard)', tables=tables, charts=charts,
                sections=[
                    dict(id='profile', table_ids=['project_profile'], title='사업 규모 및 현황', source_sections=['profile', 'evidence']),
                    dict(id='market', table_ids=['market_age_area','market_area_supply','market_transactions','market_supply'] + extra_market_ids, title='분양시장', source_sections=['comparisons', 'standard_evidence', 'evidence']),
                    dict(id='contracts', table_ids=['contract_benchmark','contract_history','contract_benchmark_cohort','contract_benchmark_population','contract_cost_cases','contract_observations','contract_disclosures'], title='유사사업 및 도급조건', source_sections=['comparisons', 'evidence']),
                    dict(id='development', table_ids=['development_conditions','development_quantity_evidence','association_evidence','development_housing_mix','development_sale_price','development_assumptions','development_schedule','legal_evidence','legal_constraints','legal_observations'], title='개발계획 및 법률 근거', source_sections=['development', 'legal']),
                    dict(id='financing', table_ids=['macro_reference','pf_rates'], title='외부 경제환경 및 PF', source_sections=['macro', 'pf']),
                    dict(id='economics', table_ids=['bilateral_economics','current_economics','candidate_economics','association_burden'], title='건설사·조합 경제조건', source_sections=['economics', 'candidate_economics', 'bilateral']),
                    dict(id='risk', table_ids=['risk_sensitivity','risk_reverse','risk_assumptions','risk_metric_gaps','risk_alternative'], title='자금부담 및 위험', source_sections=['risk']),
                    dict(id='summary', table_ids=['next_checks','review_limitations'], title='종합 및 후속 확인', source_sections=['next_checks', 'limitations'])])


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
    comparisons, failures = {}, []
    if not identity_conflict:
        for purposes in ({'construction_cost', 'construction_duration', 'development_scale'}, {'market'}):
            result = attempt(lambda: collect(view, purposes, standard=True))
            if result.get('status') == 'unavailable':
                failures.append(dict(purposes=sorted(purposes), reason=result['reason']))
            else:
                comparisons.update(result)
    else:
        failures.append(dict(reason='project_identity_conflict'))
    discovery = unavailable('catalog_id_missing')
    if catalog_id and not identity_conflict:
        discovery = attempt(lambda: evidence(reverse, None, envelope, operation_id,
                            dict(path='evidence', catalog_id=catalog_id, required_fields=[
                                'development_plan', 'construction_contract', 'supply_announcements', 'housing_models'])))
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
    # A separate preliminary preview is useful only if a core total is absent.
    present = {row['metric'] for row in economics.get('rows', []) if row['value'] is not None}
    candidate = (unavailable('project_identity_conflict') if identity_conflict else
                 dict(status='not_requested', reason='current_core_totals_available'))
    quantity_values = (view.get('quantity_result') or {}).get('values') or {}
    needs_development = any(quantity_values.get(k) is None for k in
                            ('total_units', 'general_sale_units', 'total_gfa_m2'))
    if not identity_conflict and (needs_development or not {'revenue', 'cost_before_finance'} <= present):
        candidate = attempt(lambda: preliminary_workflow(
            reverse, None, envelope, operation_id,
            dict(path='preliminary', purposes=['construction_cost', 'construction_duration',
                                               'development_scale', 'market', 'public_sale_revenue']),
            shared_comparisons=comparisons, report_baseline=baseline))
    if candidate.get('candidate_request') == request:
        candidate_finance = dict(status='not_requested', reason='candidate_finance_same_as_baseline')
    else:
        candidate_finance = compare_development_finance(view, candidate, economics)
    pf = unavailable('project_identity_conflict') if identity_conflict else attempt(lambda: pf_reference(catalog_id))
    macro = attempt(macro_reference)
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
                    development=dict(current_plan=plan, current_quantity=view.get('quantity_result'),
                                     current_schedule=request.get('project_schedule'),
                                     current_construction_duration=(request.get('construction_benchmark') or {}).get('duration'),
                                     current_price_rows=(request.get('scenario') or {}).get('price_rows'),
                                     candidate=candidate_development(candidate)),
                    legal=legal, macro=macro, pf=pf,
                    economics=economics, candidate_economics=candidate_finance,
                    risk=risk, next_checks=next_checks(discovery, candidate, risk), limitations=limits)
    snapshot = dict(schema_version='ax-review-standard-1', binding=binding, sections=sections,
                    scope='live_read_only_review', archived=False,
                    retention=dict(mode='live_only', management_registration_required=True,
                                   complete_archive_verified=False),
                    input_basis=dict(current_input_hash=binding['input_hash'],
                                     candidate_input_hash=(candidate_finance.get('binding') or {}).get('input_hash'),
                                     current_plan_scope='session_plan', candidate_adopted=False))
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
    if (candidate_sink is not None and candidate.get('quantity')
            and candidate.get('candidate_request') != request):
        candidate_sink.append(candidate)
    return result


# Report section IDs used by #414 to mark retained data after a failed refresh.
COMPOSITE_SECTIONS = {
    'comparables': {'market': ('market',), 'construction_cost': ('contracts',),
                    'construction_duration': ('contracts',), 'development_scale': ('development',)},
    'preliminary': ('development', 'economics', 'summary'),
    'diagnose': ('risk', 'economics', 'summary'),
    'adjust': ('risk', 'economics', 'summary'),
    'evidence': ('contracts', 'market', 'summary'),
    'review': (),
}


def update_composite_review(view, previous, tasks):
    """Apply compatible producer outputs to the existing live snapshot and renderer."""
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
        targets = COMPOSITE_SECTIONS.get(path, ())
        if item.get('economic_change_requested') and not targets:
            targets = ('economics', 'risk', 'summary')
        if path == 'comparables':
            targets = tuple({section for purpose in item.get('purposes', [])
                             for section in targets.get(purpose, ())})
        if not targets or (result.get('reused_alternative') and not result.get('selected_alternative')):
            continue
        eligible = item['status'] in ('supported', 'partial')
        reason = item.get('reason') or 'eligible_replacement_unavailable'
        binding = result.get('binding') or {}
        if path == 'diagnose' and binding.get('origin') == 'unadopted_preliminary_candidate':
            targets = ('economics', 'risk', 'summary')
        if eligible and path == 'comparables':
            for purpose, product in result['purposes'].items():
                state = result['outcomes'][purpose]
                if state in ('supported_benchmark', 'direct_contract_evidence', 'reference_only'):
                    sections['comparisons'][purpose] = product
                elif state == 'partial':
                    # Keep the entire prior evidence group on a failed sub-read;
                    # fields within a purpose can share a dataset edition.
                    failed = any(isinstance(value, dict) and (
                                     value.get('state') in ('unavailable', 'failed', 'blocked')
                                     or value.get('market_state') in ('unavailable', 'failed', 'blocked'))
                                 for value in product.values())
                    if failed and purpose in sections['comparisons']:
                        eligible = False
                    else:
                        sections['comparisons'][purpose] = product
                else:
                    eligible = False
            sections['standard_evidence'] = standard_evidence(sections['comparisons'])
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
                for field in ('disclosures', 'market'):
                    if (result.get(field) or {}).get('state') == 'unavailable' and old.get(field):
                        sections['evidence'][field] = old[field]
                        eligible = False
            else:
                reason = 'session_source_snapshot_changed'
        elif eligible and path == 'preliminary':
            eligible = bool(result.get('quantity'))
            if eligible:
                candidate_request = result['candidate_request']
                old_hash = snapshot['input_basis'].get('candidate_input_hash')
                new_hash = digest(candidate_request)
                economics = compare_development_finance(
                    view, result, sections['economics'])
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
                any(row.get('analysis_status') in ('supported', 'partial')
                    for key in ('sensitivity_results', 'reverse_results') for row in result.get(key, [])))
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
                                retained.append(row)
                            elif all(fresh.get('analysis_status') not in ('supported', 'partial') for fresh in matches):
                                retained.append(dict(row, stale=True, replacement_reason=matches[0].get('reason')))
                    risk[key] = [{field: value for field, value in row.items() if field != 'approval'}
                                 for row in replacement + retained]
                sections['risk'] = risk
        for section in targets:
            changes[section] = dict(status='updated' if eligible else 'retained',
                                    stale=not eligible, query_id=item['query_id'],
                                    reason=None if eligible else reason)
    if any(item.get('path') == 'review' and not item.get('presentation_only') and item['status'] in ('blocked', 'failed') for item in tasks):
        for section in updated['report']['sections']:
            changes.setdefault(section['id'], dict(status='retained', stale=True,
                                                   reason='standard_review_refresh_failed'))
    sections['bilateral'] = economic_alternatives(
        sections['economics'], sections['candidate_economics'], sections['risk'], snapshot['binding'],
        sections.get('economic_analysis'))
    sections['next_checks'] = next_checks(sections['evidence'], sections['development']['candidate'], sections['risk'])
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
        if change['stale'] or change == review_result.get('section_updates', {}).get(section):
            continue
        if all(old_tables.get(table_id) == new_tables.get(table_id) for table_id in section_ids.get(section, [])):
            change['status'] = 'unchanged'
    return dict(updated, snapshot=snapshot, report=rendered, section_updates=changes)
