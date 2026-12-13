"""E3-A — Bounded development and legal precedent comparison over existing producers."""
from decimal import Decimal, InvalidOperation
from time import monotonic

from domain.quantity import c1_engine
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.legal_retrieval import retrieve as retrieve_legal
from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations
from services.review_ui.project_review import CATALOG_ID, initialize_development_plan, inspect_project
from services.review_ui.project_spatial_evidence import project_spatial_evidence
from services.x1_consumer.sessions import SessionError

from .comparables import collect
from .review import development_rows

MAX_PRECEDENTS = 5
DEFAULT_MAX_PRECEDENTS = 3
DEFAULT_BUDGET_SECONDS = 25.0
ALLOWED_FIELDS = {
    'path', 'precedent_catalog_ids', 'max_precedents',
    'include_completed_scale_references', 'include_legal_provisions', 'topics',
}
ALLOWED_TOPICS = frozenset({'development_scale', 'far_relaxation', 'housing_mix', 'area_definition'})
NOTICE_KEYWORDS = ('특례', '완화', '인센티브', '공공기여', '기부채납')
PRECEDENT_DEV_FIELDS = (
    ('total_units', '총세대수', 'units'),
    ('general_sale_units', '일반분양 세대수', 'units'),
    ('legal_site_area_m2', '법정 대지면적', 'm2'),
    ('total_gfa_m2', '총연면적', 'm2'),
    ('far_counted_gfa_m2', '용적률 산입 연면적', 'm2'),
    ('mathematical_far_percent', '산술 용적률', 'percent'),
    ('bcr_percent', '건폐율', 'percent'),
)


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _plan_origin(evidence_status, *, completed_observation=False):
    if completed_observation:
        return 'observed_outcome'
    if evidence_status in ('observed', 'derived'):
        return 'published_plan'
    if evidence_status == 'assumed':
        return 'preliminary_assumption'
    return 'missing_or_incompatible'


def _compare_dev_indicators(target_rows, prec_rows):
    """R6: lightweight comparison of compatible development indicators without Finance execution."""
    t_map = {r['field']: r for r in target_rows}
    p_map = {r['field']: r for r in prec_rows}
    comparisons, material_differences = [], []
    for field, label, unit in PRECEDENT_DEV_FIELDS:
        t_row, p_row = t_map.get(field) or {}, p_map.get(field) or {}
        t_val, p_val = t_row.get('value'), p_row.get('value')
        t_dec, p_dec = _dec(t_val), _dec(p_val)
        units_ok = t_row.get('unit') == unit and p_row.get('unit') == unit
        if t_dec is not None and p_dec is not None and units_ok:
            diff = p_dec - t_dec
            row = dict(
                field=field, label=label, unit=unit, status='comparable',
                target_value=str(t_dec), target_origin=t_row.get('origin', 'missing_or_incompatible'),
                precedent_value=str(p_dec), precedent_origin=p_row.get('origin', 'missing_or_incompatible'),
                difference=str(diff),
            )
            comparisons.append(row)
            if diff != 0:
                material_differences.append(row)
        else:
            comparisons.append(dict(
                field=field, label=label, unit=unit, status='missing_or_incompatible',
                target_value=None if t_dec is None else str(t_dec),
                target_origin=t_row.get('origin', 'missing_or_incompatible') if t_dec is not None else 'missing_or_incompatible',
                precedent_value=None if p_dec is None else str(p_dec),
                precedent_origin=p_row.get('origin', 'missing_or_incompatible') if p_dec is not None else 'missing_or_incompatible',
                difference=None,
            ))
    return comparisons, material_differences


def validate_precedent_intent(intent):
    if not isinstance(intent, dict) or set(intent) - ALLOWED_FIELDS:
        raise SessionError('ax_invalid_precedent_input', 422)
    raw_ids = intent.get('precedent_catalog_ids') or []
    if not isinstance(raw_ids, list) or len(raw_ids) > MAX_PRECEDENTS:
        raise SessionError('ax_invalid_precedent_input', 422)
    catalog_ids = []
    for item in raw_ids:
        if not isinstance(item, str) or not CATALOG_ID.fullmatch(item.strip()):
            raise SessionError('ax_invalid_precedent_catalog_id', 422)
        if item.strip() not in catalog_ids:
            catalog_ids.append(item.strip())
    max_p = intent.get('max_precedents', DEFAULT_MAX_PRECEDENTS)
    if type(max_p) is not int or not 1 <= max_p <= MAX_PRECEDENTS:
        raise SessionError('ax_invalid_precedent_input', 422)
    inc_comp = intent.get('include_completed_scale_references', True)
    inc_legal = intent.get('include_legal_provisions', True)
    if type(inc_comp) is not bool or type(inc_legal) is not bool:
        raise SessionError('ax_invalid_precedent_input', 422)
    raw_topics = intent.get('topics')
    if raw_topics is None:
        topics = ['development_scale', 'far_relaxation', 'housing_mix']
    elif (isinstance(raw_topics, list) and raw_topics
          and all(isinstance(t, str) and t in ALLOWED_TOPICS for t in raw_topics)):
        topics = sorted(set(raw_topics))
    else:
        raise SessionError('ax_invalid_precedent_input', 422)
    return dict(precedent_catalog_ids=catalog_ids, max_precedents=max_p,
                include_completed_scale_references=inc_comp,
                include_legal_provisions=inc_legal, topics=topics)


def _notice_reference_candidates(source):
    """C8: notice keyword hits are reference candidates only, never confirmed exception application."""
    notices = ((source or {}).get('project_review') or {}).get('notices') or []
    return [
        dict(
            evidence_category='notice_reference_candidate',
            document_id=n.get('document_id') or n.get('id'),
            title=n.get('title'),
            reference_date=n.get('reference_date') or n.get('published_at'),
            note='고시 제목·요약에 관련 표현이 포함된 참고 후보이며 실제 특례 적용 확정 근거가 아닙니다.',
        )
        for n in notices if isinstance(n, dict)
        and any(kw in ' '.join(str(n.get(k) or '') for k in ('title', 'summary', 'notice_type'))
                for kw in NOTICE_KEYWORDS)
    ]


def _legal_bundle(source, plan, topics):
    """C5: consume legal_retrieval.retrieve() directly without duplicating its evidence schema."""
    records = (source or {}).get('records') or []
    if not records:
        return dict(status='unavailable', reason='source_unavailable', evidence=[], missing=[],
                    legal_constraints=None, needs_expert=True, activation_enabled=False, current_legal_threshold=None)
    ref_date = (plan or {}).get('reference_date') or ((source or {}).get('project_review') or {}).get('catalog_date')
    try:
        raw = retrieve_legal(source, site_id=records[0]['site_id'], reference_date=ref_date, review_topics=topics)
    except Exception:
        return dict(status='unavailable', reason='legal_retrieval_failed', evidence=[], missing=[],
                    legal_constraints=None, needs_expert=True, activation_enabled=False, current_legal_threshold=None)
    return dict(raw, needs_expert=True, activation_enabled=False, current_legal_threshold=None)


def _safe_spatial(catalog_id):
    if not catalog_id or not CATALOG_ID.fullmatch(catalog_id):
        return dict(status='unavailable', reason='catalog_id_missing')
    try:
        return project_spatial_evidence(catalog_id, include_quantities=False)
    except Exception:
        return dict(status='unavailable', reason='spatial_evidence_unavailable')


def _safe_regulatory(source):
    try:
        return evaluate_project_regulations(source)
    except Exception:
        return dict(binding=dict(status='unavailable'), spatial={}, ratios={},
                    legal_status='needs_expert', legal_approval=False)


def _load_catalog_precedent(catalog_id, target_rows):
    """S3, C8, R6: single inspect_project() call, C1 quantities + development_rows comparison."""
    try:
        reply, request = inspect_project(catalog_id)
    except (SessionError, InventoryUnavailable) as error:
        return dict(
            precedent_kind='catalog_project_lookup_failed', status='unavailable',
            reason=getattr(error, 'code', None) or str(error),
            identity_status='unresolved', identity_verified=False,
            project=dict(catalog_id=catalog_id),
            development_comparison=[], material_differences=[],
            confirmed_exceptions_status='unavailable', confirmed_exceptions_or_incentives=[],
        )
    source = reply['response']
    pr = source.get('project_review') or {}
    site = (source.get('records') or [{}])[0]
    req = initialize_development_plan(source, request)
    try:
        quantity = c1_engine.calculate(req['plan'])
    except (c1_engine.ContractError, ValueError, TypeError):
        quantity = None
    prec_rows = [
        dict(r, origin=_plan_origin(r.get('evidence_status')))
        for r in development_rows(req['plan'], quantity or {}, 'catalog_precedent')
    ]
    dev_comp, mat_diffs = _compare_dev_indicators(target_rows, prec_rows)
    reg = _safe_regulatory(source)
    spatial = _safe_spatial(catalog_id)
    identity_conflict = bool(pr.get('identity_conflict'))
    reg_binding_status = (reg.get('binding') or {}).get('status')
    identity_verified = (not identity_conflict and reg_binding_status == 'verified'
                         and bool(pr.get('official_project_id')))
    return dict(
        precedent_kind='catalog_project',
        status='partial' if identity_conflict or quantity is None else 'supported',
        selection_rationale='explicitly_selected_catalog_precedent',
        identity_verified=identity_verified,
        identity_status=('conflicting' if identity_conflict else
                         'verified' if identity_verified else 'unverified'),
        project=dict(
            catalog_id=catalog_id, official_project_id=pr.get('official_project_id'),
            site_id=site.get('site_id'), catalog_context=pr.get('catalog_context'),
            catalog_date=pr.get('catalog_date'),
        ),
        development_quantity=(quantity or {}).get('values'),
        development_comparison=dev_comp,
        material_differences=mat_diffs,
        spatial_evidence=spatial,
        regulatory_evaluation=reg,
        notice_reference_candidates=_notice_reference_candidates(source),
        confirmed_exceptions_or_incentives=[],
        confirmed_exceptions_status='none_confirmed',
        unverified_applicability=[
            '유사 사업지의 고시·계획 수치가 대상 사업지에 동일하게 인가·완화 적용됨을 보장하지 않습니다.',
            '특례 적용 여부와 공공기여 조건은 인허가 원문과 전문가 검토(needs_expert)가 필요합니다.',
        ],
    )


def compare_precedents(store, envelope, operation_id, intent, *, deadline=None):
    """Execute E3-A bounded development and legal precedent comparison."""
    validated = validate_precedent_intent(intent)
    effective_deadline = deadline if deadline is not None else (monotonic() + DEFAULT_BUDGET_SECONDS)

    view = envelope['view']
    source = view.get('source') or {}
    plan = (view.get('request') or {}).get('plan') or {}
    target_cid = (source.get('project_review') or {}).get('catalog_id')
    target_rows = [
        dict(r, origin=_plan_origin(r.get('evidence_status')))
        for r in development_rows(plan, view.get('quantity_result') or {}, 'current_session')
    ]

    target = dict(
        catalog_id=target_cid,
        development_quantity=(view.get('quantity_result') or {}).get('values'),
        development_origin=_plan_origin(plan.get('evidence_status')),
        spatial_evidence=_safe_spatial(target_cid),
        regulatory_evaluation=_safe_regulatory(source),
        notice_reference_candidates=_notice_reference_candidates(source),
    )
    legal = (_legal_bundle(source, plan, validated['topics'])
             if validated['include_legal_provisions'] else dict(status='not_requested', evidence=[]))

    precedents, budget_exhausted = [], False
    for cid in validated['precedent_catalog_ids']:
        if len(precedents) >= validated['max_precedents']:
            break
        if cid == target_cid:
            continue
        if monotonic() >= effective_deadline:
            budget_exhausted = True
            break
        precedents.append(_load_catalog_precedent(cid, target_rows))

    remaining = validated['max_precedents'] - len(precedents)
    if validated['include_completed_scale_references'] and remaining > 0 and monotonic() < effective_deadline:
        try:
            scale = collect(view, {'development_scale'}).get('development_scale') or {}
        except Exception:
            scale = {}
        for obs in (scale.get('observations') or [])[:remaining]:
            obs_rows = [
                dict(field='total_units', unit='units', value=obs.get('households'), origin='observed_outcome'),
                dict(field='total_gfa_m2', unit='m2', value=obs.get('gross_floor_area_m2'), origin='observed_outcome'),
            ]
            dev_comp, mat_diffs = _compare_dev_indicators(target_rows, obs_rows)
            precedents.append(dict(
                precedent_kind='completed_apartment_scale_observation',
                status='reference_only',
                identity_verified=False,
                identity_status='not_applicable_completed_apartment',
                selection_rationale=scale.get('selection_rationale'),
                observation=obs,
                development_comparison=dev_comp,
                material_differences=mat_diffs,
                confirmed_exceptions_or_incentives=[],
                confirmed_exceptions_status='not_established_by_scale_observation',
                unverified_applicability=[
                    '준공 아파트의 관측 개발규모는 참고 관측치이며 법적 특례·완화 적용을 입증하지 않습니다.',
                    '정비사업 카탈로그 사업지와의 추정 식별자 매핑을 수행하지 않습니다.',
                ],
            ))

    limitations = [
        '별도 법령 선례 DB 없이 기존 유사사업·공간·규제·법령 조회 경로를 재사용합니다.',
        '관측 개발결과(준공 사례), 고시 개발계획, 잠정 가정, 일반 법령 조문, 사업지별 확인 특례, 미검증 적용 가능성을 구분합니다.',
        '유사한 개발규모나 결과만으로 법적 허용성·특례 적용의 동등성을 추론하지 않습니다.',
        '법적 적용 가능성 및 인허가 충족 여부는 전문가 검토(needs_expert)가 필요합니다.',
    ]
    if budget_exhausted:
        limitations.append('실행 시간 예산 초과로 일부 선례 조회를 중단했습니다.')

    usable = [p for p in precedents if p.get('status') in ('supported', 'partial', 'reference_only')]
    if not usable and not (legal.get('evidence')):
        status, reason = 'insufficient_evidence', 'no_eligible_precedents_or_legal_evidence'
    elif budget_exhausted or len(usable) < len(precedents) or not usable:
        status = 'partial'
        reason = 'execution_budget_exhausted' if budget_exhausted else 'partial_precedent_evidence'
    else:
        status, reason = 'supported', None

    return dict(
        path='precedents', operation_id=operation_id, status=status, reason=reason, read_only=True,
        binding=dict(session_id=envelope.get('session_id'), event_version=envelope.get('event_version'),
                     catalog_id=target_cid),
        target_project=target, precedent_count=len(precedents), precedents=precedents,
        general_legal_evidence=legal, limitations=limitations,
    )
