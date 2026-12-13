"""E7-B — Bounded read-only cross-project comparison (max 5 explicitly selected projects)."""
from decimal import Decimal, InvalidOperation
import re
from time import monotonic

from services.review_ui.atlas_catalog import normalize_stage_group
from services.review_ui.project_review import (
    CATALOG_ID,
    build_project,
    initialize_development_plan,
    initialize_project_finance,
    inspect_project,
)
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError

from .comparables import collect
from .review import METRICS, contract_rows, current_finance, development_rows, finance_section

MAX_PROJECTS = 5
MIN_PROJECTS = 2
DEFAULT_BUDGET_SECONDS = 25.0
SESSION_ID_RE = re.compile(r'^[a-f0-9]{32}$')

COMPARE_ALLOWED_FIELDS = {'path', 'projects', 'priorities', 'include_comparisons'}

SCALE_AND_PLAN_FIELDS = (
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

FINANCE_INDICATOR_KEYS = (
    'revenue',
    'cost_before_finance',
    'finance_cost',
    'scoped_margin_before_finance',
    'scoped_margin_after_finance',
    'construction_cost_coverage_ratio',
    'construction_and_financing_cost_coverage_ratio',
    'pre_financing_max_cash_shortfall',
    'maximum_cash_deficit',
    'first_shortfall_month',
    'maximum_cash_deficit_month',
)

PRIORITY_FIELD_MAP = {
    'scale': ('total_units', 'total_gfa_m2', 'legal_site_area_m2'),
    'stage': ('stage_group', 'stage'),
    'revenue': ('revenue', 'general_sale_units'),
    'construction_cost': ('cost_before_finance', 'unit_rate_p50_krw_m2'),
    'duration': ('base_months_p50',),
    'financing': ('finance_cost', 'maximum_cash_deficit'),
    'coverage': ('construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio'),
    'cash_flow': ('pre_financing_max_cash_shortfall', 'maximum_cash_deficit', 'first_shortfall_month'),
    'market': ('market_district_median_krw_m2',),
}


def _to_decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value))
        return dec if dec.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _normalize_target(item):
    if isinstance(item, str):
        token = item.strip()
        if SESSION_ID_RE.fullmatch(token):
            return dict(kind='session', session_id=token, key=f'session:{token}')
        if CATALOG_ID.fullmatch(token):
            return dict(kind='catalog', catalog_id=token, key=f'catalog:{token}')
        raise SessionError('ax_invalid_project_comparison_target', 422)
    if not isinstance(item, dict):
        raise SessionError('ax_invalid_project_comparison_target', 422)
    allowed = {'session_id', 'catalog_id', 'label', 'use_current_session'}
    if set(item) - allowed:
        raise SessionError('ax_invalid_project_comparison_target', 422)
    label = item.get('label')
    if label is not None and (not isinstance(label, str) or not 0 < len(label.strip()) <= 120):
        raise SessionError('ax_invalid_project_comparison_target', 422)
    if item.get('use_current_session') is True:
        return dict(kind='current_session', label=label.strip() if label else None, key='current_session')
    session_id = item.get('session_id')
    catalog_id = item.get('catalog_id')
    if bool(session_id) == bool(catalog_id):
        raise SessionError('ax_invalid_project_comparison_target', 422)
    if session_id:
        if not isinstance(session_id, str) or not SESSION_ID_RE.fullmatch(session_id.strip()):
            raise SessionError('ax_invalid_project_comparison_target', 422)
        sid = session_id.strip()
        return dict(kind='session', session_id=sid, label=label.strip() if label else None, key=f'session:{sid}')
    if not isinstance(catalog_id, str) or not CATALOG_ID.fullmatch(catalog_id.strip()):
        raise SessionError('ax_invalid_project_comparison_target', 422)
    cid = catalog_id.strip()
    return dict(kind='catalog', catalog_id=cid, label=label.strip() if label else None, key=f'catalog:{cid}')


def validate_comparison_intent(intent):
    if not isinstance(intent, dict):
        raise SessionError('ax_invalid_project_comparison_input', 422)
    if set(intent) - COMPARE_ALLOWED_FIELDS:
        raise SessionError('ax_invalid_project_comparison_input', 422)
    raw_projects = intent.get('projects')
    if not isinstance(raw_projects, list):
        raise SessionError('ax_invalid_project_comparison_input', 422)
    if len(raw_projects) < MIN_PROJECTS:
        raise SessionError('ax_project_comparison_minimum_two_required', 422)
    if len(raw_projects) > MAX_PROJECTS:
        raise SessionError('ax_project_comparison_limit_exceeded', 422)
    targets = []
    seen = set()
    for item in raw_projects:
        target = _normalize_target(item)
        if target['key'] in seen:
            raise SessionError('ax_project_comparison_duplicate_target', 422)
        seen.add(target['key'])
        targets.append(target)

    priorities = []
    raw_priorities = intent.get('priorities')
    if raw_priorities is not None:
        if not isinstance(raw_priorities, list) or len(raw_priorities) > 8:
            raise SessionError('ax_invalid_project_comparison_input', 422)
        for p in raw_priorities:
            if not isinstance(p, str) or not 0 < len(p.strip()) <= 80:
                raise SessionError('ax_invalid_project_comparison_input', 422)
            cleaned = p.strip()
            if cleaned not in priorities:
                priorities.append(cleaned)

    include_comparisons = intent.get('include_comparisons', True)
    if type(include_comparisons) is not bool:
        raise SessionError('ax_invalid_project_comparison_input', 422)
    return dict(targets=targets, priorities=priorities, include_comparisons=include_comparisons)


def _site_metadata(view):
    source = view.get('source') or {}
    project_review = source.get('project_review') or {}
    catalog_ctx = project_review.get('catalog_context') or {}
    records = source.get('records') or []
    site = records[0] if records else {}
    fields = site.get('fields') or {}

    def field_val(name):
        item = fields.get(name)
        return item.get('value') if isinstance(item, dict) else None

    stage = catalog_ctx.get('stage') or field_val('stage')
    return dict(
        catalog_id=project_review.get('catalog_id'),
        official_project_id=project_review.get('official_project_id'),
        site_id=site.get('site_id'),
        project_name=field_val('project_name') or site.get('name') or project_review.get('catalog_id'),
        province=field_val('province'),
        district=field_val('district'),
        project_type=catalog_ctx.get('project_type') or field_val('project_type'),
        stage=stage,
        stage_group=normalize_stage_group(stage) if stage else 'other',
        catalog_date=project_review.get('catalog_date'),
        source_snapshot=source.get('snapshot_id'),
        source_version=source.get('source_version'),
        identity_conflict=bool(project_review.get('identity_conflict')),
    )


def _extract_market_summary(comparisons):
    market = (comparisons or {}).get('market') or {}
    std = market.get('standard') or market
    rows = std.get('rows') or []
    medians = []
    for row in rows:
        all_tx = row.get('all_transactions') or {}
        val = _to_decimal(all_tx.get('median_price_per_m2_krw') or all_tx.get('median_krw_per_m2'))
        if val is not None:
            medians.append(val)
    if medians:
        medians.sort()
        mid = medians[len(medians) // 2]
        return dict(
            status=std.get('state') or 'partial',
            value=str(mid),
            unit='KRW/exclusive_m2',
            value_origin='observed',
            basis=dict(
                period=std.get('period'),
                scope=(std.get('cohort_basis') or {}).get('scope', 'district'),
                area_band_count=len(rows),
                sample_version=std.get('sample_version'),
            ),
            limitations=std.get('limitations', []),
        )
    return dict(
        status='unavailable',
        value=None,
        unit='KRW/exclusive_m2',
        value_origin='unavailable',
        reason=std.get('market_reason') or market.get('reason') or 'market_evidence_unavailable',
        basis={},
        limitations=std.get('limitations', []),
    )


def _extract_profile_from_view(view, *, binding, retained_review=None, include_comparisons=True):
    """Extract normalized comparison indicators from a view and optional retained review snapshot."""
    meta = _site_metadata(view)
    request = view.get('request') or {}
    plan = request.get('plan') or {}
    quantity = view.get('quantity_result') or {}
    plan_origin = plan.get('evidence_status') or 'unknown'
    if plan_origin not in ('observed', 'assumed', 'derived'):
        plan_origin = 'assumed' if plan.get('evidence_status') == 'assumed' else 'observed' if plan.get('evidence_status') == 'observed' else 'unknown'

    dev_rows = development_rows(plan, quantity, binding.get('source_origin', 'ephemeral'))
    dev_map = {row['field']: row for row in dev_rows}

    snapshot = (retained_review or {}).get('snapshot') or {}
    sections = snapshot.get('sections') or {}
    reused_snapshot = bool(snapshot.get('snapshot_hash'))

    # Finance: prefer retained snapshot current_finance or current view result.
    finance = sections.get('finance') if reused_snapshot and sections.get('finance') else current_finance(view)
    if finance.get('status') == 'unavailable' and view.get('result'):
        finance = finance_section(view['result'], binding.get('source_origin', 'ephemeral'))
    finance_rows_map = {row['metric']: row for row in (finance.get('rows') or [])}

    # Comparisons (construction cost/duration benchmarks & market evidence).
    comparisons = {}
    if reused_snapshot and sections.get('comparisons'):
        comparisons = sections['comparisons']
    elif include_comparisons:
        try:
            comparisons = collect(view, purposes={'construction_cost', 'construction_duration', 'market'})
        except Exception:
            comparisons = {}
    c_rows = contract_rows(comparisons) if comparisons else []
    contract_map = {row['field']: row for row in c_rows}
    market_summary = _extract_market_summary(comparisons)

    indicators = {}
    # 1. Scale & development plan quantities
    for key, label, unit in SCALE_AND_PLAN_FIELDS:
        row = dev_map.get(key) or {}
        val = row.get('value')
        ev_status = row.get('evidence_status') or plan_origin
        origin = 'observed' if ev_status == 'observed' else ('assumed' if ev_status == 'assumed' else 'calculated')
        indicators[key] = dict(
            category='development_plan',
            label=label,
            value=val,
            unit=unit,
            status='available' if val is not None else 'unavailable',
            value_origin=origin if val is not None else 'unavailable',
            reason=None if val is not None else row.get('reason', 'quantity_unavailable'),
            basis=dict(
                source_version=row.get('source_version'),
                reference_date=row.get('reference_date'),
                evidence_status=ev_status,
            ),
        )

    # 2. Construction cost & duration reference benchmarks / direct contracts
    for key, label, unit in (
        ('unit_rate_p50_krw_m2', '대표 공사비 단가', 'KRW/m2'),
        ('total_construction_cost_krw', '공사비 총액(근거)', 'KRW'),
        ('base_months_p50', '대표 공사기간', 'month'),
    ):
        row = contract_map.get(key) or {}
        val = row.get('value')
        row_status = row.get('status', 'unavailable')
        origin = ('observed' if row_status == 'direct_contract_evidence'
                  else 'reference_only' if val is not None else 'unavailable')
        indicators[key] = dict(
            category='construction_reference',
            label=label,
            value=val,
            unit=unit,
            status=row_status if val is not None else 'unavailable',
            value_origin=origin,
            reason=None if val is not None else 'benchmark_or_contract_unavailable',
            basis=dict(
                area_basis=row.get('area_basis'),
                vat_basis=row.get('vat_basis'),
                duration_semantics=row.get('duration_semantics'),
                edition=row.get('edition'),
                reference_date=row.get('reference_date'),
                scope=row.get('scope'),
            ),
        )

    # 3. Market evidence
    indicators['market_district_median_krw_m2'] = dict(
        category='market_evidence',
        label='주변 시군구 실거래 중위단가',
        value=market_summary['value'],
        unit=market_summary['unit'],
        status=market_summary['status'],
        value_origin=market_summary['value_origin'],
        reason=market_summary.get('reason'),
        basis=market_summary.get('basis', {}),
    )

    # 4. Finance & cash-flow indicators (always distinguished as calculated)
    finance_binding = finance.get('binding') or {}
    for key in FINANCE_INDICATOR_KEYS:
        label, unit = METRICS[key]
        row = finance_rows_map.get(key) or {}
        val = row.get('value')
        row_status = row.get('status', 'unavailable')
        indicators[key] = dict(
            category='finance',
            label=label,
            value=val,
            unit=unit,
            status=row_status,
            value_origin='calculated' if val is not None else 'unavailable',
            reason=row.get('reason') if val is None else None,
            missing_inputs=row.get('missing_inputs', []) if val is None else [],
            basis=dict(
                finance_scope=finance.get('scope'),
                model_version=finance_binding.get('model_version'),
                input_hash=finance_binding.get('input_hash'),
            ),
        )

    limitations = list(finance.get('limitations') or [])
    if meta.get('identity_conflict'):
        limitations.append('사업지 식별자 상충이 존재하여 일부 근거 및 재무 지표 비교가 제한됩니다.')
    if not reused_snapshot:
        limitations.append('기존 Review Snapshot이 없어 현재 적격 자료 기준으로 읽기 전용 임시 검토를 수행했습니다.')
    if finance.get('missing_inputs'):
        limitations.append(f"미확보 재무 입력: {', '.join(str(x) for x in finance['missing_inputs'][:8])}")

    return dict(
        status='supported' if finance.get('status') == 'supported' else 'partial',
        binding=dict(
            **binding,
            reused_snapshot=reused_snapshot,
            snapshot_hash=snapshot.get('snapshot_hash'),
            catalog_id=meta['catalog_id'],
            official_project_id=meta['official_project_id'],
            source_snapshot=meta['source_snapshot'],
            source_version=meta['source_version'],
        ),
        project=meta,
        indicators=indicators,
        evidence_availability=dict(
            reused_snapshot=reused_snapshot,
            plan_evidence_status=plan.get('evidence_status'),
            quantity_status=quantity.get('status'),
            finance_status=finance.get('status'),
            missing_finance_inputs=finance.get('missing_inputs', []),
            market_status=market_summary['status'],
        ),
        limitations=limitations,
    )


def load_project_profile(target, *, store=None, active_envelope=None, include_comparisons=True):
    """Load one bounded project profile without creating persistent sessions.

    Reuses an eligible Review Snapshot when available; otherwise runs ephemeral
    in-memory ProjectReview + C1/Finance pipeline over the pinned catalog ID.
    """
    kind = target['kind']
    if kind == 'current_session':
        if active_envelope is None:
            return dict(
                status='blocked',
                reason='active_session_required',
                binding=dict(source_origin='current_session'),
                project=dict(project_name=target.get('label')),
                indicators={},
                limitations=['현재 활성 검토 세션이 없어 해당 대상을 불러올 수 없습니다.'],
            )
        retained = (store.ax_review_context(active_envelope, None) if store is not None else None) or {}
        binding = dict(
            source_origin='active_session',
            session_id=active_envelope.get('session_id'),
            event_version=active_envelope.get('event_version'),
            label=target.get('label'),
        )
        return _extract_profile_from_view(
            active_envelope['view'],
            binding=binding,
            retained_review=retained.get('review'),
            include_comparisons=include_comparisons,
        )

    if kind == 'session':
        if store is None:
            return dict(
                status='blocked',
                reason='session_store_unavailable',
                binding=dict(source_origin='session', session_id=target['session_id']),
                project=dict(project_name=target.get('label')),
                indicators={},
                limitations=['세션 저장소에 접근할 수 없어 해당 세션을 불러올 수 없습니다.'],
            )
        try:
            envelope = store.get(target['session_id'])
        except SessionError as error:
            return dict(
                status='blocked',
                reason=error.code,
                binding=dict(source_origin='session', session_id=target['session_id']),
                project=dict(project_name=target.get('label')),
                indicators={},
                limitations=[f"세션 조회 실패({error.code})."],
            )
        retained = store.ax_review_context(envelope, None) or {}
        binding = dict(
            source_origin='existing_session',
            session_id=envelope.get('session_id'),
            event_version=envelope.get('event_version'),
            label=target.get('label'),
        )
        return _extract_profile_from_view(
            envelope['view'],
            binding=binding,
            retained_review=retained.get('review'),
            include_comparisons=include_comparisons,
        )

    # kind == 'catalog': ephemeral read-only ProjectReview execution (never persisted to store)
    catalog_id = target['catalog_id']
    try:
        reply, request = inspect_project(catalog_id)
        source = reply['response']
        request = initialize_development_plan(source, request)
        request = initialize_project_finance(source, request)
        pipeline = build_project(source, request)
        pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        view = pipeline.view()
    except SessionError as error:
        return dict(
            status='blocked',
            reason=error.code,
            binding=dict(source_origin='ephemeral_catalog', catalog_id=catalog_id, label=target.get('label')),
            project=dict(catalog_id=catalog_id, project_name=target.get('label') or catalog_id),
            indicators={},
            limitations=[f"사업지 검토 자료 조회 실패({error.code})."],
        )
    except Exception:
        return dict(
            status='blocked',
            reason='project_review_execution_failed',
            binding=dict(source_origin='ephemeral_catalog', catalog_id=catalog_id, label=target.get('label')),
            project=dict(catalog_id=catalog_id, project_name=target.get('label') or catalog_id),
            indicators={},
            limitations=['사업지 읽기 전용 임시 검토 실행 중 오류가 발생했습니다.'],
        )
    binding = dict(
        source_origin='ephemeral_catalog',
        catalog_id=catalog_id,
        session_id=None,
        label=target.get('label'),
    )
    return _extract_profile_from_view(
        view,
        binding=binding,
        retained_review=None,
        include_comparisons=include_comparisons,
    )


def _compatibility_key(indicator_key, cell):
    """Return a comparability signature for an indicator value."""
    basis = cell.get('basis') or {}
    unit = cell.get('unit')
    if indicator_key in ('unit_rate_p50_krw_m2', 'total_construction_cost_krw'):
        return (unit, basis.get('area_basis'), basis.get('vat_basis'))
    if indicator_key == 'base_months_p50':
        return (unit, basis.get('duration_semantics'))
    if indicator_key == 'market_district_median_krw_m2':
        return (unit, basis.get('scope'), basis.get('period'))
    if cell.get('category') == 'finance':
        return (unit, basis.get('model_version'))
    return (unit,)


def compare_project_profiles(profiles, *, priorities=None):
    """Build compatibility-checked cross-project comparison rows and presentation tables.

    Never computes aggregate scores or automated investment rankings.
    """
    all_keys = (
        [k for k, _, _ in SCALE_AND_PLAN_FIELDS]
        + ['unit_rate_p50_krw_m2', 'total_construction_cost_krw', 'base_months_p50', 'market_district_median_krw_m2']
        + list(FINANCE_INDICATOR_KEYS)
    )
    indicator_comparisons = []
    incompatible_indicators = []
    unavailable_indicators = []
    partially_supported_indicators = []

    for key in all_keys:
        entries = []
        available_entries = []
        compat_keys = set()
        origins = set()
        label = key
        unit = None
        category = None
        for idx, profile in enumerate(profiles):
            cell = (profile.get('indicators') or {}).get(key) or {}
            if cell.get('label'):
                label = cell['label']
            if cell.get('unit'):
                unit = cell['unit']
            if cell.get('category'):
                category = cell['category']
            val = cell.get('value')
            entry = dict(
                project_index=idx + 1,
                project_name=(profile.get('project') or {}).get('project_name') or f'사업지 {idx + 1}',
                catalog_id=(profile.get('binding') or {}).get('catalog_id'),
                value=val,
                unit=cell.get('unit'),
                status=cell.get('status', 'unavailable'),
                value_origin=cell.get('value_origin', 'unavailable'),
                reason=cell.get('reason'),
                basis=cell.get('basis', {}),
            )
            entries.append(entry)
            if val is not None:
                available_entries.append(entry)
                compat_keys.add(_compatibility_key(key, cell))
                origins.add(entry['value_origin'])

        if len(available_entries) == 0:
            comp_status = 'unavailable'
            comp_reason = 'no_project_has_indicator'
            unavailable_indicators.append(key)
            numeric_summary = None
        elif len(compat_keys) > 1:
            comp_status = 'incompatible'
            comp_reason = 'incompatible_unit_scope_or_basis'
            incompatible_indicators.append(dict(
                indicator=key,
                label=label,
                reason=comp_reason,
                observed_bases=[list(ck) for ck in sorted(compat_keys, key=str)],
            ))
            numeric_summary = None
        else:
            if len(available_entries) == len(profiles):
                comp_status = 'comparable'
                comp_reason = None
            else:
                comp_status = 'partially_supported'
                comp_reason = 'missing_in_some_projects'
                partially_supported_indicators.append(key)
            nums = [(_to_decimal(e['value']), e['project_name']) for e in available_entries]
            nums = [(n, name) for n, name in nums if n is not None]
            if len(nums) >= 2:
                min_pair = min(nums, key=lambda pair: pair[0])
                max_pair = max(nums, key=lambda pair: pair[0])
                numeric_summary = dict(
                    min=dict(value=str(min_pair[0]), project_name=min_pair[1]),
                    max=dict(value=str(max_pair[0]), project_name=max_pair[1]),
                    spread=str(max_pair[0] - min_pair[0]),
                    mixed_origins=len(origins) > 1,
                    origins=sorted(origins),
                )
            else:
                numeric_summary = None

        indicator_comparisons.append(dict(
            indicator=key,
            category=category,
            label=label,
            unit=unit,
            comparison_status=comp_status,
            reason=comp_reason,
            mixed_origins=len(origins) > 1,
            values=entries,
            numeric_summary=numeric_summary,
        ))

    qualitative_notes = []
    by_key = {row['indicator']: row for row in indicator_comparisons}
    for priority in priorities or ():
        mapped_keys = PRIORITY_FIELD_MAP.get(priority.casefold(), ())
        related = [by_key[k] for k in mapped_keys if k in by_key]
        qualitative_notes.append(dict(
            priority=priority,
            comparable_indicators=[r['indicator'] for r in related if r['comparison_status'] in ('comparable', 'partially_supported')],
            unavailable_or_incompatible=[r['indicator'] for r in related if r['comparison_status'] in ('unavailable', 'incompatible')],
            note=(
                f"우선 검토 기준 '{priority}'에 대해 호환 가능한 지표만 병렬 비교하며, 종합 점수나 자동 순위를 산정하지 않습니다."
                + (' (일부 사업지의 자료 누락은 경제성 열위를 의미하지 않습니다.)' if any(
                    r['comparison_status'] in ('unavailable', 'partially_supported') for r in related
                ) else '')
            ),
        ))

    # Reuse AX presentation table structure.
    overview_rows = [
        dict(
            project_name=(p.get('project') or {}).get('project_name'),
            catalog_id=(p.get('binding') or {}).get('catalog_id'),
            province=(p.get('project') or {}).get('province'),
            district=(p.get('project') or {}).get('district'),
            project_type=(p.get('project') or {}).get('project_type'),
            stage=(p.get('project') or {}).get('stage'),
            stage_group=(p.get('project') or {}).get('stage_group'),
            status=p.get('status'),
            reused_snapshot=(p.get('binding') or {}).get('reused_snapshot'),
        )
        for p in profiles
    ]
    metric_table_rows = [
        dict(
            indicator=row['indicator'],
            label=row['label'],
            unit=row['unit'],
            comparison_status=row['comparison_status'],
            values=[dict(project_name=v['project_name'], value=v['value'], origin=v['value_origin'], status=v['status'])
                    for v in row['values']],
        )
        for row in indicator_comparisons
    ]
    tables = [
        dict(
            id='cross_project_overview',
            title='비교 대상 사업지 개요',
            columns=['project_name', 'catalog_id', 'province', 'district', 'project_type', 'stage', 'status'],
            rows=overview_rows,
        ),
        dict(
            id='cross_project_indicators',
            title='사업지별 주요 지표 비교',
            columns=['indicator', 'label', 'unit', 'comparison_status', 'values'],
            rows=metric_table_rows,
        ),
    ]

    return dict(
        indicator_comparisons=indicator_comparisons,
        incompatible_indicators=incompatible_indicators,
        unavailable_indicators=unavailable_indicators,
        partially_supported_indicators=partially_supported_indicators,
        qualitative_priority_comparison=qualitative_notes,
        tables=tables,
    )


def compare_projects(store, intent, *, operation_id=None, active_envelope=None, deadline=None):
    """Execute E7-B read-only cross-project comparison for 2 to 5 explicitly selected projects."""
    validated = validate_comparison_intent(intent)
    effective_deadline = deadline if deadline is not None else (monotonic() + DEFAULT_BUDGET_SECONDS)

    profiles = []
    budget_exhausted = False
    for target in validated['targets']:
        if monotonic() >= effective_deadline:
            budget_exhausted = True
            profiles.append(dict(
                status='blocked',
                reason='execution_budget_exhausted',
                binding=dict(source_origin=target['kind'], catalog_id=target.get('catalog_id'),
                             session_id=target.get('session_id'), label=target.get('label')),
                project=dict(catalog_id=target.get('catalog_id'), project_name=target.get('label') or target.get('catalog_id')),
                indicators={},
                limitations=['실행 시간 예산 초과로 해당 사업지 자료 조회를 중단했습니다.'],
            ))
            continue
        profiles.append(load_project_profile(
            target,
            store=store,
            active_envelope=active_envelope,
            include_comparisons=validated['include_comparisons'],
        ))

    loaded_count = sum(1 for p in profiles if p['status'] in ('supported', 'partial'))
    comparison = compare_project_profiles(profiles, priorities=validated['priorities'])

    limitations = [
        '각 사업지는 독립적인 원천·세션 결속을 유지하며, 기존 X1 동일 사업지 결속 규칙을 변경하지 않습니다.',
        '관측 사업지 속성, 잠정 가정값, 계산 결과를 구분하며 단위·범위·기준이 호환되는 수치만 비교합니다.',
        '근거 누락 또는 미산정 상태는 경제성 열위로 해석하지 않으며, 종합 점수나 자동 투자 순위를 산출하지 않습니다.',
        '읽기 전용 비교이며 신규 영구 세션이나 기준안 변경을 생성하지 않습니다.',
    ]
    if budget_exhausted:
        limitations.append('일부 사업지는 실행 예산 초과로 조회되지 않아 부분 비교 결과만 반환합니다.')

    if loaded_count == 0:
        status = 'blocked'
        reason = 'no_comparable_projects_loaded'
    elif loaded_count < len(profiles) or comparison['incompatible_indicators'] or comparison['partially_supported_indicators']:
        status = 'partial'
        reason = 'execution_budget_exhausted' if budget_exhausted else 'partial_project_evidence_or_compatibility'
    else:
        status = 'supported'
        reason = None

    return dict(
        path='compare_projects',
        operation_id=operation_id,
        status=status,
        reason=reason,
        read_only=True,
        project_count=len(profiles),
        loaded_project_count=loaded_count,
        priorities=validated['priorities'],
        projects=profiles,
        **comparison,
        limitations=limitations,
    )
