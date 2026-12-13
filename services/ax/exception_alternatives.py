"""E3-B — Conditional hypothetical development alternatives under legal exceptions and incentives."""
from decimal import Decimal, InvalidOperation

from services.review_ui.legal_retrieval import retrieve as retrieve_legal
from services.x1_consumer.fixed_stress import metrics as finance_metrics
from services.x1_consumer.sessions import SessionError

from .preliminary import CONDITIONS, preliminary_workflow

ALLOWED_FIELDS = {
    'path', 'conditions', 'fixed', 'fixed_values', 'exception_basis',
    'public_contribution_notes', 'rental_obligation_notes',
}
SCALE_FIELDS = {'assumed_far_percent', 'assumed_far_gfa_m2', 'assumed_bcr_percent', 'assumed_total_gfa_m2'}
ALLOC_FIELDS = {'total_units', 'general_sale', 'member_including_reserved', 'rental', 'housing_units'}

QUANTITY_FIELDS = (
    ('far_counted_gfa_m2', '용적률 산입 연면적', 'm2'),
    ('total_gfa_m2', '총연면적(독립 지원 시)', 'm2'),
    ('mathematical_far_percent', '산술 용적률', 'percent'),
    ('bcr_percent', '건폐율', 'percent'),
    ('total_units', '총세대수', 'units'),
    ('general_sale_units', '일반분양 세대수', 'units'),
    ('member_units', '조합원·보류지 세대수', 'units'),
    ('rental_units', '임대 세대수', 'units'),
)
ECONOMIC_FIELDS = (
    ('revenue', '일반분양 수입', 'KRW'),
    ('cost_before_finance', '직접공사비(금융비 전)', 'KRW'),
    ('finance_cost', '금융비용', 'KRW'),
    ('scoped_margin_before_finance', '금융비 전 부분 차액', 'KRW'),
    ('scoped_margin_after_finance', '금융비 후 부분 차액', 'KRW'),
    ('construction_cost_coverage_ratio', '직접공사비 충당률', 'ratio'),
    ('construction_and_financing_cost_coverage_ratio', '공사비·금융비 충당률', 'ratio'),
)


def _delta(before, after):
    if before is None or after is None or isinstance(before, bool) or isinstance(after, bool):
        return None
    try:
        b, a = Decimal(str(before)), Decimal(str(after))
        return str(a - b) if (b.is_finite() and a.is_finite()) else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def validate_exception_intent(intent):
    if not isinstance(intent, dict) or set(intent) - ALLOWED_FIELDS:
        raise SessionError('ax_invalid_exception_alternative_input', 422)
    conditions = intent.get('conditions')
    if not isinstance(conditions, dict) or not conditions:
        raise SessionError('ax_exception_assumptions_required', 422)
    if set(conditions) - CONDITIONS:
        raise SessionError('ax_unsupported_or_fixed_condition', 422)
    if not (set(conditions) & SCALE_FIELDS):
        raise SessionError('ax_exception_scale_assumption_required', 422)
    fixed = intent.get('fixed') or []
    fixed_values = intent.get('fixed_values') or {}
    if not isinstance(fixed, list) or any(not isinstance(k, str) for k in fixed) or not isinstance(fixed_values, dict):
        raise SessionError('ax_invalid_exception_alternative_input', 422)
    notes = {}
    for key in ('exception_basis', 'public_contribution_notes', 'rental_obligation_notes'):
        val = intent.get(key)
        if val is not None and (not isinstance(val, str) or len(val.strip()) > 500):
            raise SessionError('ax_invalid_exception_alternative_input', 422)
        notes[key] = val.strip() or None if isinstance(val, str) else None
    return dict(conditions=dict(conditions), fixed=list(fixed), fixed_values=dict(fixed_values), **notes)


def _ensure_far_relaxation_legal(preview_legal, source, plan):
    """C5 & S3: reuse preliminary's legal_retrieval output directly; only retrieve if far_relaxation was omitted."""
    if isinstance(preview_legal, dict) and 'far_relaxation' in (preview_legal.get('review_topics') or ()):
        return dict(preview_legal, rule_state='OFF_HOLD', needs_expert=True,
                    current_legal_threshold=None, activation_enabled=False)
    records = (source or {}).get('records') or []
    if not records:
        return dict(status='unavailable', reason='source_unavailable', evidence=[], missing=[],
                    rule_state='OFF_HOLD', needs_expert=True, current_legal_threshold=None, activation_enabled=False)
    ref_date = (plan or {}).get('reference_date') or ((source or {}).get('project_review') or {}).get('catalog_date')
    try:
        raw = retrieve_legal(source, site_id=records[0]['site_id'], reference_date=ref_date,
                             review_topics=['area_definition', 'development_scale', 'far_relaxation', 'housing_mix'])
        return dict(raw, rule_state='OFF_HOLD', needs_expert=True,
                    current_legal_threshold=None, activation_enabled=False)
    except Exception:
        return dict(status='unavailable', reason='legal_retrieval_failed', evidence=[], missing=[],
                    rule_state='OFF_HOLD', needs_expert=True, current_legal_threshold=None, activation_enabled=False)


def exception_alternative(reverse, context, envelope, operation_id, intent):
    """Execute E3-B conditional hypothetical preview reusing preliminary_workflow directly."""
    validated = validate_exception_intent(intent)
    view = envelope['view']
    source = view.get('source') or {}
    baseline_q = (view.get('quantity_result') or {}).get('values') or {}
    baseline_fin = view.get('result') if view.get('calculation_state') == 'current' else None
    base_metrics = (finance_metrics(baseline_fin)
                    if baseline_fin and baseline_fin.get('status') in ('calculated', 'blocked_missing_inputs') else {})

    preview = preliminary_workflow(reverse, context, envelope, operation_id, dict(
        path='preliminary',
        purposes=['development_scale', 'construction_cost', 'construction_duration', 'public_sale_revenue'],
        conditions=validated['conditions'],
        fixed=validated['fixed'],
        fixed_values=validated['fixed_values'],
    ))

    legal = _ensure_far_relaxation_legal(preview.get('legal'), source, (view.get('request') or {}).get('plan'))
    cand_q_obj = preview.get('quantity') or {}
    cand_q = cand_q_obj.get('values') or {}
    cand_fin = preview.get('finance')
    cand_metrics = (finance_metrics(cand_fin)
                    if cand_fin and cand_fin.get('status') in ('calculated', 'blocked_missing_inputs') else {})

    ordinary_limit_conflicts = [
        dict(
            metric=(row.get('constraint') or {}).get('metric'),
            ordinary_reference_value=(row.get('constraint') or {}).get('value'),
            hypothetical_value=row.get('after_value') or row.get('before_value'),
            status=row.get('status'),
            final_check=row.get('final_check'),
            evidence=(row.get('constraint') or {}).get('evidence'),
        )
        for row in (preview.get('legal_constraint_application') or [])
        if row.get('status') == 'conditional_limit_conflict' or row.get('final_check') == 'above_conditional_limit'
    ]

    quantity_comparison = [
        dict(field=k, label=label, unit=unit,
             baseline=None if baseline_q.get(k) is None else str(baseline_q[k]),
             hypothetical=None if cand_q.get(k) is None else str(cand_q[k]),
             delta=_delta(baseline_q.get(k), cand_q.get(k)),
             distinct_from_far_gfa=(k == 'total_gfa_m2'))
        for k, label, unit in QUANTITY_FIELDS
    ]
    economic_comparison = [
        dict(metric=k, label=label, unit=unit,
             baseline=None if base_metrics.get(k) is None else str(base_metrics[k]),
             hypothetical=None if cand_metrics.get(k) is None else str(cand_metrics[k]),
             delta=_delta(base_metrics.get(k), cand_metrics.get(k)),
             status=('comparable' if (base_metrics.get(k) is not None and cand_metrics.get(k) is not None)
                     else 'hypothetical_only' if cand_metrics.get(k) is not None else 'unavailable'))
        for k, label, unit in ECONOMIC_FIELDS
    ]

    saleable_guard = (
        '용적률 완화 가정만으로 추가 일반분양 세대수 또는 분양수입을 자동 추정하지 않습니다.'
        if (set(validated['conditions']) & {'assumed_far_percent', 'assumed_far_gfa_m2'}
            and not (set(validated['conditions']) & ALLOC_FIELDS)) else None
    )
    uncalculated_obligations = [
        dict(obligation='public_contribution_or_land_donation', label='공공기여·기부채납 부담',
             status='uncalculated', reason='public_contribution_valuation_not_modeled',
             user_note=validated['public_contribution_notes']),
        dict(obligation='public_or_rental_housing_obligation', label='공공·임대주택 의무 공급 및 인수 조건',
             status='uncalculated', reason='mandatory_rental_handover_economics_not_modeled',
             user_note=validated['rental_obligation_notes']),
    ]
    limitations = list(preview.get('limitations') or []) + [
        '명시된 예외·완화 가정에 기반한 조건부 가상 검토(hypothetical preview)이며 법적 적격성이나 인가 승인이 아닙니다.',
        '용적률 산입 연면적(far_counted_gfa_m2)과 총연면적(total_gfa_m2)을 구분하며 공공기여·임대 의무 미산정으로 순경제적 편익은 미완성입니다.',
        '자동 승인·적용·채택을 수행하지 않으며 Rule OFF/HOLD 및 전문가 확인(needs_expert) 경계를 유지합니다.',
    ]
    if saleable_guard:
        limitations.append(saleable_guard)

    preliminary_status = preview.get('status')
    quantity_status = ('unavailable' if not cand_q_obj else
                       'complete' if not cand_q_obj.get('issues') else 'partial')
    finance_status = (cand_fin or {}).get('status') or 'unavailable'
    usable_alternative = bool(cand_q_obj and cand_q_obj.get('values')) and preliminary_status != 'insufficient_evidence'

    status = 'partial' if usable_alternative else 'blocked'
    reason = ('hypothetical_preview_with_uncalculated_obligations' if usable_alternative
              else 'conditional_alternative_calculation_unavailable')

    return dict(
        path='exception_alternative', operation_id=operation_id,
        status=status, reason=reason,
        read_only=True, hypothetical_only=True,
        legal_eligibility='unassessed', legally_eligible=None,
        adopted=False, approval=None,
        legal_safeguards=dict(
            rule_state='OFF_HOLD', needs_expert=True, current_legal_threshold=None,
            activation_enabled=False,
            preliminary_status=preliminary_status,
            quantity_status=quantity_status,
            finance_status=finance_status,
        ),
        binding=preview.get('binding'),
        requested_assumptions=dict(
            conditions=validated['conditions'], fixed=validated['fixed'],
            fixed_values=validated['fixed_values'], exception_basis=validated['exception_basis'],
        ),
        legal_evidence=legal,
        ordinary_limit_conflicts=ordinary_limit_conflicts,
        quantity_comparison=quantity_comparison,
        economic_comparison=economic_comparison,
        net_economic_benefit_complete=False,
        uncalculated_obligations=uncalculated_obligations,
        saleable_inference_guard=saleable_guard,
        missing_inputs=preview.get('missing_inputs', []),
        limitations=limitations,
    )
