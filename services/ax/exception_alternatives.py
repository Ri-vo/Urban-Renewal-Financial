"""E3-B — Conditional hypothetical development alternatives under legal exceptions and incentives."""
from decimal import Decimal, InvalidOperation

from services.review_ui.legal_retrieval import retrieve as retrieve_legal
from services.x1_consumer.fixed_stress import metrics as finance_metrics
from services.x1_consumer.sessions import SessionError

from .preliminary import CONDITIONS, preliminary_workflow

EXCEPTION_ALLOWED_FIELDS = {
    'path', 'conditions', 'fixed', 'fixed_values', 'exception_basis',
    'public_contribution_notes', 'rental_obligation_notes',
}

OBLIGATION_KEYWORDS = (
    ('public_contribution', '공공기여·기부채납', ('공공기여', '기부채납', '기반시설')),
    ('rental_housing_obligation', '임대주택·국민주택규모 의무', ('임대주택', '국민주택규모', '공공임대', '의무')),
    ('far_relaxation_prerequisites', '용적률 완화 전제·심의 조건', ('완화', '특례', '인센티브', '심의', '조례')),
)


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _delta(before, after):
    b, a = _dec(before), _dec(after)
    if b is None or a is None:
        return None
    return str(a - b)


def validate_exception_intent(intent):
    if not isinstance(intent, dict):
        raise SessionError('ax_invalid_exception_alternative_input', 422)
    if set(intent) - EXCEPTION_ALLOWED_FIELDS:
        raise SessionError('ax_invalid_exception_alternative_input', 422)
    conditions = intent.get('conditions')
    if not isinstance(conditions, dict) or not conditions:
        raise SessionError('ax_exception_assumptions_required', 422)
    if set(conditions) - CONDITIONS:
        raise SessionError('ax_unsupported_or_fixed_condition', 422)
    if not (set(conditions) & {'assumed_far_percent', 'assumed_far_gfa_m2', 'assumed_bcr_percent', 'assumed_total_gfa_m2'}):
        raise SessionError('ax_exception_scale_assumption_required', 422)

    fixed = intent.get('fixed') or []
    if not isinstance(fixed, list) or any(not isinstance(k, str) for k in fixed):
        raise SessionError('ax_invalid_exception_alternative_input', 422)

    fixed_values = intent.get('fixed_values') or {}
    if not isinstance(fixed_values, dict):
        raise SessionError('ax_invalid_exception_alternative_input', 422)

    def clean_note(value):
        if value is None:
            return None
        if not isinstance(value, str) or len(value.strip()) > 500:
            raise SessionError('ax_invalid_exception_alternative_input', 422)
        return value.strip() or None

    return dict(
        conditions=dict(conditions),
        fixed=list(fixed),
        fixed_values=dict(fixed_values),
        exception_basis=clean_note(intent.get('exception_basis')),
        public_contribution_notes=clean_note(intent.get('public_contribution_notes')),
        rental_obligation_notes=clean_note(intent.get('rental_obligation_notes')),
    )


def _retrieve_exception_legal_evidence(source, plan):
    topics = ['area_definition', 'development_scale', 'far_relaxation', 'housing_mix']
    if not isinstance(source, dict) or not source.get('records'):
        return dict(
            status='unavailable',
            reason='source_unavailable',
            review_topics=topics,
            provisions=[],
            prerequisites=[],
            unresolved_applicability_conditions=[
                '사업지 원천 정보가 없어 법령·조례 근거를 조회할 수 없습니다.',
            ],
            rule_state='OFF_HOLD',
            needs_expert=True,
            current_legal_threshold=None,
            activation_enabled=False,
        )
    site = source['records'][0]
    ref_date = (plan or {}).get('reference_date') or (source.get('project_review') or {}).get('catalog_date')
    try:
        retrieved = retrieve_legal(
            source,
            site_id=site['site_id'],
            reference_date=ref_date,
            review_topics=topics,
        )
    except Exception:
        return dict(
            status='unavailable',
            reason='legal_retrieval_failed',
            review_topics=topics,
            provisions=[],
            prerequisites=[],
            unresolved_applicability_conditions=[
                '법령·조례 근거 조회에 실패하여 특례 적용 전제를 확인할 수 없습니다.',
            ],
            rule_state='OFF_HOLD',
            needs_expert=True,
            current_legal_threshold=None,
            activation_enabled=False,
        )

    provisions = []
    categories_found = set()
    for item in retrieved.get('provisions') or retrieved.get('references') or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get('text') or item.get('excerpt') or '')
        matched_cats = [
            cat for cat, _, keywords in OBLIGATION_KEYWORDS
            if any(kw in text or kw in str(item.get('title') or '') for kw in keywords)
        ]
        categories_found.update(matched_cats)
        provisions.append(dict(
            law_id=item.get('law_id'),
            title=item.get('title'),
            version_id=item.get('version_id'),
            effective_date=item.get('effective_date'),
            article_effective_date=item.get('article_effective_date'),
            jurisdiction=item.get('jurisdiction'),
            locator=item.get('locator'),
            source_kind=item.get('source_kind'),
            source_url=item.get('source_url'),
            categories=matched_cats,
        ))

    unresolved = [
        '특례·완화 적용 자격, 심의 통과 여부, 경과규정 및 예외 충족 여부는 자동 판정되지 않습니다.',
        '공공기여(기부채납) 비율·산정 방식 및 공공·임대주택 의무 공급 비율은 개별 정비계획 및 조례 심의 확인이 필요합니다.',
    ]
    if retrieved.get('reasons'):
        unresolved.extend(str(r) for r in retrieved['reasons'])

    return dict(
        status=retrieved.get('status', 'reference_only' if provisions else 'unavailable'),
        review_topics=retrieved.get('review_topics', topics),
        jurisdiction=retrieved.get('jurisdiction'),
        provisions=provisions[:25],
        matched_categories=sorted(categories_found),
        prerequisites=[
            '정비계획 결정·변경 및 도시계획위원회/건축위원회 심의 충족 필요',
            '법적 상한 용적률 완화 시 수반되는 공공기여 및 임대주택 의무 비율 확인 필요',
        ],
        unresolved_applicability_conditions=unresolved,
        rule_state='OFF_HOLD',
        needs_expert=True,
        current_legal_threshold=None,
        activation_enabled=False,
        limitations=retrieved.get('limitations') or [],
    )


def exception_alternative(reverse, context, envelope, operation_id, intent):
    """Execute E3-B conditional hypothetical development alternative preview.

    Preserves ordinary-limit conflict info, C1 consistency checks, and legal/approval
    safeguards (Rule OFF/HOLD, needs_expert=True, current_legal_threshold=None,
    activation_enabled=False, approval=None).
    """
    validated = validate_exception_intent(intent)
    view = envelope['view']
    source = view.get('source') or {}
    baseline_plan = (view.get('request') or {}).get('plan') or {}
    baseline_q = (view.get('quantity_result') or {}).get('values') or {}
    baseline_fin = view.get('result') if view.get('calculation_state') == 'current' else None
    baseline_fin_metrics = finance_metrics(baseline_fin) if baseline_fin and baseline_fin.get('status') in ('calculated', 'blocked_missing_inputs') else {}

    legal_bundle = _retrieve_exception_legal_evidence(source, baseline_plan)

    # Reuse preliminary_workflow as a strictly separated, unadopted conditional preview.
    prelim_intent = dict(
        path='preliminary',
        purposes=['development_scale', 'construction_cost', 'construction_duration', 'public_sale_revenue'],
        conditions=validated['conditions'],
        fixed=validated['fixed'],
        fixed_values=validated['fixed_values'],
    )
    preview = preliminary_workflow(reverse, context, envelope, operation_id, prelim_intent)

    cand_q = (preview.get('quantity') or {}).get('values') or {}
    cand_fin = preview.get('finance')
    cand_fin_metrics = finance_metrics(cand_fin) if cand_fin and cand_fin.get('status') in ('calculated', 'blocked_missing_inputs') else {}

    # Preserve ordinary-limit conflict details from preliminary legal constraint evaluation.
    legal_app = preview.get('legal_constraint_application') or []
    ordinary_limit_conflicts = [
        dict(
            metric=(row.get('constraint') or {}).get('metric'),
            ordinary_reference_value=(row.get('constraint') or {}).get('value'),
            hypothetical_value=row.get('after_value') or row.get('before_value'),
            status=row.get('status'),
            final_check=row.get('final_check'),
            evidence=(row.get('constraint') or {}).get('evidence'),
        )
        for row in legal_app
        if row.get('status') == 'conditional_limit_conflict' or row.get('final_check') == 'above_conditional_limit'
    ]

    # Separate FAR-counted floor area from total gross floor area explicitly.
    quantity_comparison = []
    for key, label, unit in (
        ('far_counted_gfa_m2', '용적률 산입 연면적', 'm2'),
        ('total_gfa_m2', '총연면적(독립 지원 시)', 'm2'),
        ('mathematical_far_percent', '산술 용적률', 'percent'),
        ('bcr_percent', '건폐율', 'percent'),
        ('total_units', '총세대수', 'units'),
        ('general_sale_units', '일반분양 세대수', 'units'),
        ('member_units', '조합원·보류지 세대수', 'units'),
        ('rental_units', '임대 세대수', 'units'),
    ):
        b_val = baseline_q.get(key)
        c_val = cand_q.get(key)
        quantity_comparison.append(dict(
            field=key,
            label=label,
            unit=unit,
            baseline=None if b_val is None else str(b_val),
            hypothetical=None if c_val is None else str(c_val),
            delta=_delta(b_val, c_val),
            distinct_from_far_gfa=(key == 'total_gfa_m2'),
        ))

    economic_comparison = []
    for key, label, unit in (
        ('revenue', '일반분양 수입', 'KRW'),
        ('cost_before_finance', '직접공사비(금융비 전)', 'KRW'),
        ('finance_cost', '금융비용', 'KRW'),
        ('scoped_margin_before_finance', '금융비 전 부분 차액', 'KRW'),
        ('scoped_margin_after_finance', '금융비 후 부분 차액', 'KRW'),
        ('construction_cost_coverage_ratio', '직접공사비 충당률', 'ratio'),
        ('construction_and_financing_cost_coverage_ratio', '공사비·금융비 충당률', 'ratio'),
    ):
        b_val = baseline_fin_metrics.get(key)
        c_val = cand_fin_metrics.get(key)
        economic_comparison.append(dict(
            metric=key,
            label=label,
            unit=unit,
            baseline=None if b_val is None else str(b_val),
            hypothetical=None if c_val is None else str(c_val),
            delta=_delta(b_val, c_val),
            status='comparable' if (b_val is not None and c_val is not None) else (
                'hypothetical_only' if c_val is not None else 'unavailable'
            ),
        ))

    # Guardrail: check whether FAR was increased without explicit housing/allocation inputs.
    far_changed = bool(set(validated['conditions']) & {'assumed_far_percent', 'assumed_far_gfa_m2'})
    alloc_supplied = bool(set(validated['conditions']) & {'total_units', 'general_sale', 'member_including_reserved', 'rental', 'housing_units'})
    saleable_inference_guard = None
    if far_changed and not alloc_supplied:
        saleable_inference_guard = (
            '용적률 완화 가정만으로 추가 일반분양 세대수 또는 분양수입을 자동 추정하지 않습니다. '
            '추가 분양물량 효과는 세대수·배분 입력을 명시적으로 제공한 경우에만 반영됩니다.'
        )

    # Unresolved / uncalculated obligations (public contributions, rental housing, infrastructure).
    uncalculated_obligations = [
        dict(
            obligation='public_contribution_or_land_donation',
            label='공공기여·기부채납 부담',
            status='uncalculated',
            reason='public_contribution_valuation_not_modeled_in_existing_engine',
            user_note=validated['public_contribution_notes'],
        ),
        dict(
            obligation='public_or_rental_housing_obligation',
            label='완화 수반 공공·임대주택 의무 공급 및 인수 조건',
            status='uncalculated',
            reason='mandatory_rental_handover_economics_not_modeled_in_existing_engine',
            user_note=validated['rental_obligation_notes'],
        ),
    ]

    limitations = list(preview.get('limitations') or [])
    limitations.extend([
        '본 결과는 사용자가 명시한 예외·완화 가정에 기반한 조건부 가상 검토(hypothetical preview)이며, 법적 적용 가능성 또는 인가 승인을 의미하지 않습니다.',
        '용적률 산입 연면적(far_counted_gfa_m2)과 총연면적(total_gfa_m2)은 구분하여 산출하며, 총연면적은 독립 입력이 지원될 때만 반영됩니다.',
        '공공기여·기부채납·임대주택 의무 등 미산정 부담이 존재하므로, 일부 수입·공사비 증감만으로 완전한 순경제적 편익(net economic benefit)을 판단할 수 없습니다.',
        '자동 승인·적용·채택을 수행하지 않으며 기존 Rule OFF/HOLD 및 전문가 확인(needs_expert) 경계를 유지합니다.',
    ])
    if saleable_inference_guard:
        limitations.append(saleable_inference_guard)

    has_econ = any(row['hypothetical'] is not None for row in economic_comparison)
    status = 'partial' if (not has_econ or uncalculated_obligations or ordinary_limit_conflicts) else 'supported'

    return dict(
        path='exception_alternative',
        operation_id=operation_id,
        status=status,
        reason='hypothetical_preview_with_uncalculated_obligations',
        read_only=True,
        hypothetical_only=True,
        legally_eligible=False,
        adopted=False,
        approval=None,
        legal_safeguards=dict(
            rule_state='OFF_HOLD',
            needs_expert=True,
            current_legal_threshold=None,
            activation_enabled=False,
            c1_consistency_preserved=True,
        ),
        binding=preview.get('binding'),
        requested_assumptions=dict(
            conditions=validated['conditions'],
            fixed=validated['fixed'],
            fixed_values=validated['fixed_values'],
            exception_basis=validated['exception_basis'],
        ),
        legal_evidence=legal_bundle,
        ordinary_limit_conflicts=ordinary_limit_conflicts,
        quantity_comparison=quantity_comparison,
        economic_comparison=economic_comparison,
        net_economic_benefit_complete=False,
        uncalculated_obligations=uncalculated_obligations,
        saleable_inference_guard=saleable_inference_guard,
        missing_inputs=preview.get('missing_inputs', []),
        limitations=limitations,
    )
