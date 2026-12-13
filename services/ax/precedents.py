"""E3-A — Bounded development and legal precedent comparison over existing evidence."""
from decimal import Decimal, InvalidOperation
from time import monotonic

from services.review_ui.legal_retrieval import retrieve as retrieve_legal
from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations
from services.review_ui.project_review import CATALOG_ID, inspect_project
from services.review_ui.project_spatial_evidence import project_spatial_evidence
from services.x1_consumer.sessions import SessionError

from .comparables import collect
from .project_comparison import compare_project_profiles, load_project_profile

MAX_PRECEDENTS = 5
DEFAULT_MAX_PRECEDENTS = 3
DEFAULT_BUDGET_SECONDS = 25.0

PRECEDENT_ALLOWED_FIELDS = {
    'path', 'precedent_catalog_ids', 'max_precedents',
    'include_completed_scale_references', 'include_legal_provisions', 'topics',
}

ALLOWED_TOPICS = frozenset({'development_scale', 'far_relaxation', 'housing_mix', 'area_definition'})


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def validate_precedent_intent(intent):
    if not isinstance(intent, dict):
        raise SessionError('ax_invalid_precedent_input', 422)
    if set(intent) - PRECEDENT_ALLOWED_FIELDS:
        raise SessionError('ax_invalid_precedent_input', 422)

    raw_ids = intent.get('precedent_catalog_ids') or []
    if not isinstance(raw_ids, list) or len(raw_ids) > MAX_PRECEDENTS:
        raise SessionError('ax_invalid_precedent_input', 422)
    catalog_ids = []
    for item in raw_ids:
        if not isinstance(item, str) or not CATALOG_ID.fullmatch(item.strip()):
            raise SessionError('ax_invalid_precedent_catalog_id', 422)
        cid = item.strip()
        if cid not in catalog_ids:
            catalog_ids.append(cid)

    max_precedents = intent.get('max_precedents', DEFAULT_MAX_PRECEDENTS)
    if type(max_precedents) is not int or not 1 <= max_precedents <= MAX_PRECEDENTS:
        raise SessionError('ax_invalid_precedent_input', 422)

    include_completed = intent.get('include_completed_scale_references', True)
    include_legal = intent.get('include_legal_provisions', True)
    if type(include_completed) is not bool or type(include_legal) is not bool:
        raise SessionError('ax_invalid_precedent_input', 422)

    raw_topics = intent.get('topics')
    if raw_topics is None:
        topics = ['development_scale', 'far_relaxation', 'housing_mix']
    else:
        if (not isinstance(raw_topics, list) or not raw_topics
                or any(not isinstance(t, str) or t not in ALLOWED_TOPICS for t in raw_topics)):
            raise SessionError('ax_invalid_precedent_input', 422)
        topics = sorted(set(raw_topics))

    return dict(
        precedent_catalog_ids=catalog_ids,
        max_precedents=max_precedents,
        include_completed_scale_references=include_completed,
        include_legal_provisions=include_legal,
        topics=topics,
    )


def _extract_regulatory_summary(source):
    if not isinstance(source, dict) or not source.get('records'):
        return dict(status='unavailable', far_observations=None, bcr_observations=None, confirmed_exceptions=[])
    try:
        reg = evaluate_project_regulations(source)
    except Exception:
        return dict(status='unavailable', reason='regulatory_evaluation_failed',
                    far_observations=None, bcr_observations=None, confirmed_exceptions=[])

    # Confirmed exceptions/incentives ONLY when directly supported by project-specific notice/review evidence.
    confirmed_exceptions = []
    project_review = source.get('project_review') or {}
    for notice in project_review.get('notices') or []:
        if not isinstance(notice, dict):
            continue
        text_blob = ' '.join(str(notice.get(k) or '') for k in ('title', 'summary', 'notice_type'))
        if any(token in text_blob for token in ('특례', '완화', '인센티브', '공공기여', '기부채납')):
            confirmed_exceptions.append(dict(
                evidence_category='confirmed_project_specific_legal_evidence',
                source_kind='published_project_notice',
                document_id=notice.get('document_id') or notice.get('id'),
                title=notice.get('title'),
                reference_date=notice.get('reference_date') or notice.get('published_at'),
                note='고시 문서 제목/요약에 관련 표현이 포함됨; 구체적 완화 수치와 적용 조건은 원문 확인 필요.',
            ))

    return dict(
        status=reg.get('status', 'unavailable'),
        far_observations=reg.get('far_percent') or reg.get('far'),
        bcr_observations=reg.get('bcr_percent') or reg.get('bcr'),
        confirmed_exceptions=confirmed_exceptions,
    )


def _extract_spatial_summary(catalog_id):
    if not catalog_id or not CATALOG_ID.fullmatch(catalog_id):
        return dict(status='unavailable', reason='verified_catalog_id_required', zoning=[], planning=[])
    try:
        spatial = project_spatial_evidence(catalog_id, include_quantities=False)
    except Exception:
        return dict(status='unavailable', reason='spatial_evidence_unavailable', zoning=[], planning=[])
    if not isinstance(spatial, dict):
        return dict(status='unavailable', reason='spatial_evidence_unavailable', zoning=[], planning=[])
    planning = spatial.get('planning') or {}
    zoning = planning.get('zoning') or planning.get('zones') or spatial.get('zoning') or []
    return dict(
        status=spatial.get('status', 'partial' if planning else 'unavailable'),
        location_status=(spatial.get('location') or {}).get('status'),
        zoning=zoning if isinstance(zoning, list) else [zoning],
        planning_layers=sorted(planning.keys()) if isinstance(planning, dict) else [],
    )


def _extract_legal_provisions(source, plan, topics):
    if not isinstance(source, dict) or not source.get('records'):
        return dict(status='unavailable', reason='source_unavailable', provisions=[], limitations=[])
    try:
        site = source['records'][0]
        ref_date = (plan or {}).get('reference_date') or (source.get('project_review') or {}).get('catalog_date')
        result = retrieve_legal(
            source,
            site_id=site['site_id'],
            reference_date=ref_date,
            review_topics=topics,
        )
    except Exception:
        return dict(
            status='unavailable',
            reason='legal_retrieval_failed',
            provisions=[],
            limitations=['법령·조례 근거 조회에 실패했습니다.'],
        )
    provisions = []
    for item in result.get('provisions') or result.get('references') or []:
        if not isinstance(item, dict):
            continue
        provisions.append(dict(
            evidence_category='general_legal_provisions',
            law_id=item.get('law_id'),
            title=item.get('title'),
            version_id=item.get('version_id'),
            effective_date=item.get('effective_date'),
            jurisdiction=item.get('jurisdiction'),
            locator=item.get('locator'),
            source_kind=item.get('source_kind'),
            source_url=item.get('source_url'),
        ))
    return dict(
        status=result.get('status', 'reference_only' if provisions else 'unavailable'),
        review_topics=result.get('review_topics', topics),
        jurisdiction=result.get('jurisdiction'),
        provisions=provisions[:20],
        needs_expert=True,
        activation_enabled=False,
        current_legal_threshold=None,
        limitations=result.get('limitations') or result.get('reasons') or [],
    )


def _material_differences(target_profile, precedent_entry):
    diffs = []
    t_ind = target_profile.get('indicators') or {}
    t_proj = target_profile.get('project') or {}
    p_scale = precedent_entry.get('development_scale') or {}

    for key, label, unit in (
        ('total_units', '총세대수', 'units'),
        ('total_gfa_m2', '총연면적', 'm2'),
        ('legal_site_area_m2', '대지면적', 'm2'),
        ('mathematical_far_percent', '용적률', 'percent'),
        ('bcr_percent', '건폐율', 'percent'),
    ):
        t_val = _dec((t_ind.get(key) or {}).get('value'))
        p_val = _dec(p_scale.get(key))
        if t_val is not None and p_val is not None and t_val != p_val:
            diffs.append(dict(
                field=key,
                label=label,
                unit=unit,
                target_value=str(t_val),
                precedent_value=str(p_val),
                difference=str(p_val - t_val),
            ))
    p_meta = precedent_entry.get('project') or {}
    if t_proj.get('district') and p_meta.get('district') and t_proj['district'] != p_meta['district']:
        diffs.append(dict(
            field='district', label='시군구', unit=None,
            target_value=t_proj['district'], precedent_value=p_meta['district'],
        ))
    if t_proj.get('stage') and p_meta.get('stage') and t_proj['stage'] != p_meta['stage']:
        diffs.append(dict(
            field='stage', label='추진단계', unit=None,
            target_value=t_proj['stage'], precedent_value=p_meta['stage'],
        ))
    return diffs


def compare_precedents(store, envelope, operation_id, intent, *, deadline=None):
    """Execute E3-A bounded development and legal precedent comparison."""
    validated = validate_precedent_intent(intent)
    effective_deadline = deadline if deadline is not None else (monotonic() + DEFAULT_BUDGET_SECONDS)

    view = envelope['view']
    source = view.get('source') or {}
    plan = (view.get('request') or {}).get('plan') or {}
    target_catalog_id = (source.get('project_review') or {}).get('catalog_id')

    target_profile = load_project_profile(
        dict(kind='current_session', key='current_session'),
        store=store,
        active_envelope=envelope,
        include_comparisons=False,
    )
    target_spatial = _extract_spatial_summary(target_catalog_id)
    target_regulatory = _extract_regulatory_summary(source)
    target_legal = (
        _extract_legal_provisions(source, plan, validated['topics'])
        if validated['include_legal_provisions'] else dict(status='not_requested', provisions=[])
    )

    precedents = []
    verified_profiles = [target_profile]
    budget_exhausted = False

    # 1. Explicitly selected catalog precedents (verified project identity only)
    for cid in validated['precedent_catalog_ids']:
        if len(precedents) >= validated['max_precedents']:
            break
        if cid == target_catalog_id:
            continue
        if monotonic() >= effective_deadline:
            budget_exhausted = True
            break
        profile = load_project_profile(
            dict(kind='catalog', catalog_id=cid, key=f'catalog:{cid}'),
            store=store,
            include_comparisons=False,
        )
        p_spatial = _extract_spatial_summary(cid)
        p_reg = dict(status='unavailable', far_observations=None, bcr_observations=None, confirmed_exceptions=[])
        p_notices = []
        try:
            reply, _ = inspect_project(cid)
            p_source = reply['response']
            p_reg = _extract_regulatory_summary(p_source)
            p_notices = (p_source.get('project_review') or {}).get('notices') or []
        except Exception:
            pass

        ind = profile.get('indicators') or {}
        dev_scale = {
            k: (ind.get(k) or {}).get('value')
            for k in ('total_units', 'general_sale_units', 'member_units', 'rental_units',
                      'legal_site_area_m2', 'total_gfa_m2', 'far_counted_gfa_m2',
                      'mathematical_far_percent', 'bcr_percent')
        }
        entry = dict(
            precedent_kind='verified_catalog_project',
            identity_verified=True,
            selection_rationale='explicitly_selected_verified_catalog_precedent',
            evidence_categories=['published_project_plans', 'observed_development_outcomes'],
            project=profile.get('project') or dict(catalog_id=cid),
            development_scale=dev_scale,
            zoning_and_planning=p_spatial,
            published_plans=dict(
                notice_count=len(p_notices),
                notices=[dict(title=n.get('title'), reference_date=n.get('reference_date')) for n in p_notices[:5]],
            ),
            regulatory_observations=dict(
                status=p_reg.get('status'),
                far_observations=p_reg.get('far_observations'),
                bcr_observations=p_reg.get('bcr_observations'),
            ),
            confirmed_exceptions_or_incentives=p_reg.get('confirmed_exceptions', []),
            confirmed_exceptions_status=(
                'project_specific_notice_evidence' if p_reg.get('confirmed_exceptions') else 'none_confirmed'
            ),
            unverified_applicability=[
                '유사 사업지의 고시·계획 수치가 대상 사업지에 동일하게 인가 또는 완화 적용됨을 보장하지 않습니다.',
                '구체적 완화 요건·공공기여 비율·심의 결과는 개별 인허가 원문과 전문가 검토가 필요합니다.',
            ],
        )
        entry['material_differences'] = _material_differences(target_profile, entry)
        precedents.append(entry)
        if profile.get('status') in ('supported', 'partial'):
            verified_profiles.append(profile)

    # 2. Completed apartment scale reference observations from existing comparables.py
    # NEVER speculatively mapped to redevelopment catalog IDs; NEVER implies legal exception applied.
    remaining_slots = validated['max_precedents'] - len(precedents)
    if validated['include_completed_scale_references'] and remaining_slots > 0 and monotonic() < effective_deadline:
        try:
            scale_comp = collect(view, {'development_scale'}).get('development_scale') or {}
        except Exception:
            scale_comp = {}
        for sample in (scale_comp.get('samples') or scale_comp.get('observations') or [])[:remaining_slots]:
            if not isinstance(sample, dict):
                continue
            entry = dict(
                precedent_kind='completed_apartment_scale_observation',
                identity_verified=False,
                selection_rationale='existing_development_scale_comparable_reference',
                evidence_categories=['observed_development_outcomes'],
                project=dict(
                    project_name=sample.get('project_name') or sample.get('name') or sample.get('complex_name'),
                    province=sample.get('province'),
                    district=sample.get('district'),
                    use_approval_date=sample.get('use_approval_date'),
                ),
                development_scale=dict(
                    total_units=sample.get('households'),
                    total_gfa_m2=sample.get('gross_floor_area_m2'),
                    legal_site_area_m2=sample.get('site_area_m2'),
                    mathematical_far_percent=sample.get('far_percent'),
                    bcr_percent=sample.get('bcr_percent'),
                ),
                zoning_and_planning=dict(
                    status='not_retrieved',
                    reason='completed_apartment_observation_no_speculative_catalog_mapping',
                ),
                published_plans=dict(
                    status='not_retrieved',
                    reason='completed_apartment_observation_no_speculative_catalog_mapping',
                ),
                regulatory_observations=dict(
                    status='not_applicable',
                    reason='completed_apartment_scale_does_not_establish_legal_exception',
                ),
                confirmed_exceptions_or_incentives=[],
                confirmed_exceptions_status='not_established_by_scale_observation',
                unverified_applicability=[
                    '준공 아파트의 관측 개발규모는 참고 관측치이며, 법적 특례·완화 적용 여부를 입증하지 않습니다.',
                    '정비사업 카탈로그 사업지와의 추정 식별자 매핑을 수행하지 않습니다.',
                ],
            )
            entry['material_differences'] = _material_differences(target_profile, entry)
            precedents.append(entry)

    # Reuse E7-B cross-project comparison layer when verified catalog precedents exist.
    cross_comparison = (
        compare_project_profiles(verified_profiles) if len(verified_profiles) >= 2 else None
    )

    limitations = [
        '별도의 법적 선례 데이터베이스를 구축하지 않고 기존 유사사업·공간·규제·법령 조회 경로만 재사용합니다.',
        '관측 개발결과(준공 사례), 고시 개발계획, 일반 법령·조례 조문, 사업지별 확인 특례 근거, 미검증 적용 가능성을 명확히 구분합니다.',
        '준공 아파트의 관측 개발규모만으로는 법적 완화·특례 적용을 단정할 수 없으며 추정 식별자 매핑을 수행하지 않습니다.',
        '법적 적용 가능성 및 인허가 충족 여부는 전문가 검토(needs_expert)가 필요합니다.',
    ]
    if budget_exhausted:
        limitations.append('실행 시간 예산 초과로 일부 선례 조회를 중단했습니다.')

    if not precedents and target_legal.get('status') == 'unavailable':
        status = 'insufficient_evidence'
        reason = 'no_eligible_precedents_or_legal_provisions'
    elif not precedents or budget_exhausted or target_spatial.get('status') == 'unavailable':
        status = 'partial'
        reason = 'execution_budget_exhausted' if budget_exhausted else 'partial_precedent_or_spatial_evidence'
    else:
        status = 'supported'
        reason = None

    return dict(
        path='precedents',
        operation_id=operation_id,
        status=status,
        reason=reason,
        read_only=True,
        binding=dict(
            session_id=envelope.get('session_id'),
            event_version=envelope.get('event_version'),
            catalog_id=target_catalog_id,
        ),
        target_project=dict(
            project=target_profile.get('project'),
            zoning_and_planning=target_spatial,
            regulatory_observations=target_regulatory,
            evidence_availability=target_profile.get('evidence_availability'),
        ),
        precedent_count=len(precedents),
        precedents=precedents,
        cross_project_comparison=cross_comparison,
        general_legal_provisions=target_legal,
        limitations=limitations,
    )
