"""E7-B — Bounded read-only cross-project comparison (2 to 5 explicitly selected projects)."""
from decimal import Decimal, InvalidOperation
import re
from time import monotonic

from services.review_ui.atlas_catalog import normalize_stage_group
from services.review_ui.project_review import (
    CATALOG_ID, build_project, initialize_development_plan,
    initialize_project_finance, inspect_project,
)
from services.x1_consumer.comparison import _basis, _comparable_basis
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError

from .comparables import collect
from .review import contract_rows, current_finance, development_rows

MAX_PROJECTS = 5
MIN_PROJECTS = 2
DEFAULT_BUDGET_SECONDS = 25.0
SESSION_ID_RE = re.compile(r'^[a-f0-9]{32}$')
ALLOWED_FIELDS = {'path', 'projects', 'priorities', 'include_comparisons', 'include_finance'}


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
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
    if not isinstance(item, dict) or set(item) - {'session_id', 'catalog_id', 'label', 'use_current_session'}:
        raise SessionError('ax_invalid_project_comparison_target', 422)
    label = item.get('label')
    if label is not None and (not isinstance(label, str) or not 0 < len(label.strip()) <= 120):
        raise SessionError('ax_invalid_project_comparison_target', 422)
    label = label.strip() if label else None
    if item.get('use_current_session') is True:
        return dict(kind='current_session', label=label, key='current_session')
    sid, cid = item.get('session_id'), item.get('catalog_id')
    if bool(sid) == bool(cid):
        raise SessionError('ax_invalid_project_comparison_target', 422)
    if sid:
        if not isinstance(sid, str) or not SESSION_ID_RE.fullmatch(sid.strip()):
            raise SessionError('ax_invalid_project_comparison_target', 422)
        return dict(kind='session', session_id=sid.strip(), label=label, key=f'session:{sid.strip()}')
    if not isinstance(cid, str) or not CATALOG_ID.fullmatch(cid.strip()):
        raise SessionError('ax_invalid_project_comparison_target', 422)
    return dict(kind='catalog', catalog_id=cid.strip(), label=label, key=f'catalog:{cid.strip()}')


def validate_comparison_intent(intent):
    if not isinstance(intent, dict) or set(intent) - ALLOWED_FIELDS:
        raise SessionError('ax_invalid_project_comparison_input', 422)
    raw = intent.get('projects')
    if not isinstance(raw, list):
        raise SessionError('ax_invalid_project_comparison_input', 422)
    if len(raw) < MIN_PROJECTS:
        raise SessionError('ax_project_comparison_minimum_two_required', 422)
    if len(raw) > MAX_PROJECTS:
        raise SessionError('ax_project_comparison_limit_exceeded', 422)
    targets, seen = [], set()
    for item in raw:
        target = _normalize_target(item)
        if target['key'] in seen:
            raise SessionError('ax_project_comparison_duplicate_target', 422)
        seen.add(target['key'])
        targets.append(target)
    priorities = []
    if intent.get('priorities') is not None:
        if not isinstance(intent['priorities'], list) or len(intent['priorities']) > 8:
            raise SessionError('ax_invalid_project_comparison_input', 422)
        for p in intent['priorities']:
            if not isinstance(p, str) or not 0 < len(p.strip()) <= 80:
                raise SessionError('ax_invalid_project_comparison_input', 422)
            if p.strip() not in priorities:
                priorities.append(p.strip())
    include_comparisons = intent.get('include_comparisons', True)
    include_finance = intent.get('include_finance', True)
    if type(include_comparisons) is not bool or type(include_finance) is not bool:
        raise SessionError('ax_invalid_project_comparison_input', 422)
    return dict(targets=targets, priorities=priorities,
                include_comparisons=include_comparisons, include_finance=include_finance)


def _project_meta(view):
    source = view.get('source') or {}
    pr = source.get('project_review') or {}
    ctx = pr.get('catalog_context') or {}
    basic = (pr.get('basic_information') or {}).get('fields') or {}
    site = (source.get('records') or [{}])[0]
    fields = site.get('fields') or {}
    fval = lambda k: fields[k].get('value') if isinstance(fields.get(k), dict) else None
    stage = ctx.get('stage') or fval('stage')
    return dict(
        catalog_id=pr.get('catalog_id'), official_project_id=pr.get('official_project_id'),
        site_id=site.get('site_id'),
        project_name=fval('project_name') or fval('site_name') or basic.get('구역명칭') or site.get('name') or pr.get('catalog_id'),
        province=fval('province') or basic.get('시도'), district=fval('district') or basic.get('시군구'),
        project_type=ctx.get('project_type') or fval('project_type'),
        stage=stage, stage_group=normalize_stage_group(stage) if stage else 'other',
        catalog_date=pr.get('catalog_date'), source_snapshot=source.get('snapshot_id'),
        source_version=source.get('source_version'), identity_conflict=bool(pr.get('identity_conflict')),
    )


def _cross_project_finance_basis(view):
    """R4: extract comparable accounting basis including stream_definitions and VAT/quantity semantics."""
    try:
        basis = _comparable_basis(_basis(view))
    except (KeyError, TypeError, ValueError):
        return None
    qdef = dict(basis.get('quantity_definition') or {})
    qdef.pop('source_version', None)
    streams = {
        kind: {
            k: (v[0], v[1]) if isinstance(v, (tuple, list)) and len(v) >= 2 else v
            for k, v in (basis.get('stream_definitions') or {}).get(kind, {}).items()
        }
        for kind in ('revenues', 'costs')
    }
    base_defs = basis.get('base_definitions') or {}
    required = (
        basis.get('currency'), basis.get('model'), basis.get('contract'),
        basis.get('coverage'), basis.get('interest_mode'),
        qdef.get('area_unit'), qdef.get('scope'),
    )
    if any(not v for v in required) or not base_defs:
        return None
    return dict(
        currency=basis.get('currency'), periods=basis.get('periods'), model=basis.get('model'),
        contract=basis.get('contract'), scope_note=basis.get('scope_note'), coverage=basis.get('coverage'),
        quantity_definition=qdef, semantic_scope=basis.get('semantic_scope'),
        base_definitions=base_defs, stream_definitions=streams,
        interest_mode=basis.get('interest_mode'),
    )


def _extract_profile(view, *, binding, retained_review=None, retained_baseline=None,
                     include_comparisons=True, include_finance=True):
    meta = _project_meta(view)
    snapshot = (retained_review or {}).get('snapshot') or {}
    sections = snapshot.get('sections') or {}
    reused_snapshot = bool(snapshot.get('snapshot_hash'))

    development = sections.get('development') or {}
    expected = reused_snapshot and (snapshot.get('input_basis') or {}).get('current_plan_scope') == 'expected_report'
    plan = (development.get('current_plan') if reused_snapshot else None) or (view.get('request') or {}).get('plan') or {}
    quantity = development.get('current_quantity') if reused_snapshot else view.get('quantity_result')
    if quantity is None and not expected:
        quantity = view.get('quantity_result')
    scope = development.get('current_scope') or binding.get('source_origin', 'ephemeral')
    dev_rows = development_rows(plan, quantity or {}, scope)
    # Reuse per-field origin from the already rendered, identity-bound report.
    if reused_snapshot:
        table = next((t for t in (retained_review.get('report') or {}).get('tables', [])
                      if t['id'] == 'development_conditions'), {})
        indexed = {row['field']: row for row in table.get('rows', [])
                   if row.get('scope') == scope and row.get('field')}
        dev_rows = [indexed.get(row['field'], row) for row in dev_rows]
    finance_view = view
    if expected:
        # Never compare expected monetary results with the original session's accounting basis.
        ref = (sections.get('economics') or {}).get('baseline_reference')
        finance_view = (retained_baseline.view if retained_baseline is not None
                        and retained_baseline.reference == ref else None)

    # C6: consume sections['economics'] from eligible Review Snapshot; never fall back to stale view['result'].
    if not include_finance:
        economics = dict(status='not_requested', rows=[], limitations=[])
    elif reused_snapshot and isinstance(sections.get('economics'), dict):
        economics = sections['economics']
    else:
        economics = current_finance(view)

    # C7: consume standard market['area_comparison'] directly from collect(..., standard=True).
    if reused_snapshot and isinstance(sections.get('comparisons'), dict):
        comparisons = sections['comparisons']
    elif include_comparisons:
        try:
            comparisons = collect(view, {'construction_cost', 'construction_duration', 'market'}, standard=True)
        except Exception:
            comparisons = {}
    else:
        comparisons = {}

    c_rows = contract_rows(comparisons) if comparisons else []
    market_area = ((comparisons.get('market') or {}).get('area_comparison') or {}) if comparisons else {}

    limitations = list(economics.get('limitations') or [])
    if meta['identity_conflict']:
        limitations.append('사업지 식별자 상충이 존재하여 일부 근거 및 재무 지표 비교가 제한됩니다.')
    if not reused_snapshot and include_finance:
        limitations.append('기존 Review Snapshot이 없어 현재 적격 자료 기준 읽기 전용 조회를 수행했습니다.')

    # C1: merge binding cleanly without duplicate catalog_id kwarg.
    merged_binding = {
        **binding,
        'reused_snapshot': reused_snapshot,
        'snapshot_hash': snapshot.get('snapshot_hash'),
        'catalog_id': meta['catalog_id'],
        'official_project_id': meta['official_project_id'],
        'source_snapshot': meta['source_snapshot'],
        'source_version': meta['source_version'],
    }
    return dict(
        status='supported' if economics.get('status') == 'supported' else 'partial',
        binding=merged_binding,
        project=meta,
        plan_definition=dict(
            area_unit=plan.get('area_unit'), scope=plan.get('scope'),
            area_partition=plan.get('area_partition'), construction_basis=plan.get('construction_basis'),
        ),
        development_rows=dev_rows,
        contract_rows=c_rows,
        economics=dict(
            status=economics.get('status'), reason=economics.get('reason'),
            scope=economics.get('scope'), binding=economics.get('binding'),
            baseline_context=economics.get('baseline_context'),
            missing_inputs=economics.get('missing_inputs', []),
            rows=economics.get('rows', []),
            comparable_basis=_cross_project_finance_basis(finance_view) if finance_view is not None
                and economics.get('status') in ('supported', 'partial') else None,
        ),
        market=dict(
            state=market_area.get('state', 'unavailable'),
            reason=market_area.get('market_reason'),
            period=market_area.get('period'),
            cohort_basis=market_area.get('cohort_basis'),
            sample_version=market_area.get('sample_version'),
            rows=market_area.get('rows', []),
            limitations=market_area.get('limitations', []),
        ),
        limitations=limitations,
    )


def _blocked_profile(target, reason, message):
    return dict(
        status='blocked', reason=reason,
        binding=dict(source_origin=target['kind'], catalog_id=target.get('catalog_id'),
                     session_id=target.get('session_id'), label=target.get('label')),
        project=dict(catalog_id=target.get('catalog_id'),
                     project_name=target.get('label') or target.get('catalog_id') or target.get('session_id')),
        development_rows=[], contract_rows=[],
        economics=dict(status='unavailable', reason=reason, rows=[], comparable_basis=None),
        market=dict(state='unavailable', reason=reason, rows=[]),
        limitations=[message],
    )


def _retained_baseline(store, envelope, retained):
    baseline = retained.get('report_baseline')
    if baseline is not None:
        try:
            baseline.check_binding(store, envelope)
        except SessionError:
            return None
    return baseline


def load_project_profile(target, *, store=None, active_envelope=None,
                         include_comparisons=True, include_finance=True):
    """Load one bounded project profile without creating persistent sessions."""
    kind = target['kind']
    if kind == 'current_session':
        if active_envelope is None:
            return _blocked_profile(target, 'active_session_required', '현재 활성 검토 세션이 없습니다.')
        retained = (store.ax_review_context(active_envelope, None) if store is not None else None) or {}
        binding = dict(source_origin='active_session', session_id=active_envelope.get('session_id'),
                       event_version=active_envelope.get('event_version'), label=target.get('label'))
        return _extract_profile(active_envelope['view'], binding=binding, retained_review=retained.get('review'),
                                retained_baseline=_retained_baseline(store, active_envelope, retained),
                                include_comparisons=include_comparisons, include_finance=include_finance)

    if kind == 'session':
        if store is None:
            return _blocked_profile(target, 'session_store_unavailable', '세션 저장소에 접근할 수 없습니다.')
        try:
            envelope = store.get(target['session_id'])
        except SessionError as error:
            return _blocked_profile(target, error.code, f'세션 조회 실패({error.code}).')
        retained = store.ax_review_context(envelope, None) or {}
        binding = dict(source_origin='existing_session', session_id=envelope.get('session_id'),
                       event_version=envelope.get('event_version'), label=target.get('label'))
        return _extract_profile(envelope['view'], binding=binding, retained_review=retained.get('review'),
                                retained_baseline=_retained_baseline(store, envelope, retained),
                                include_comparisons=include_comparisons, include_finance=include_finance)

    catalog_id = target['catalog_id']
    try:
        reply, request = inspect_project(catalog_id)
        source = reply['response']
        request = initialize_development_plan(source, request)
        if include_finance:
            request = initialize_project_finance(source, request)
        pipeline = build_project(source, request)
        if include_finance:
            pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        view = pipeline.view()
    except SessionError as error:
        return _blocked_profile(target, error.code, f'사업지 검토 자료 조회 실패({error.code}).')
    except Exception:
        return _blocked_profile(target, 'project_review_execution_failed', '읽기 전용 임시 검토 실행에 실패했습니다.')
    binding = dict(source_origin='ephemeral_catalog', catalog_id=catalog_id, session_id=None, label=target.get('label'))
    return _extract_profile(view, binding=binding, retained_review=None,
                            include_comparisons=include_comparisons, include_finance=include_finance)


def _compare_metric_group(profiles, extractor, *, category):
    """Compare one producer row family with strict basis-compatibility checking (C9)."""
    ordered_keys, meta_by_key = [], {}
    per_project = []
    for p in profiles:
        mapping = extractor(p)
        per_project.append(mapping)
        for key, item in mapping.items():
            if key not in meta_by_key:
                ordered_keys.append(key)
                meta_by_key[key] = (item['label'], item['unit'])

    rows, incompatible, unavailable, partial = [], [], [], []
    for key in ordered_keys:
        label, unit = meta_by_key[key]
        entries, avail, bases, missing_basis = [], [], [], False
        origins = set()
        for idx, (p, mapping) in enumerate(zip(profiles, per_project), 1):
            item = mapping.get(key) or {}
            val = item.get('value')
            entry = dict(
                project_index=idx,
                project_name=(p.get('project') or {}).get('project_name') or f'사업지 {idx}',
                catalog_id=(p.get('binding') or {}).get('catalog_id'),
                value=val, unit=item.get('unit') or unit,
                status=item.get('status', 'unavailable'),
                value_origin=item.get('origin', 'unavailable'),
                reason=item.get('reason'),
            )
            entries.append(entry)
            if val is not None:
                avail.append(entry)
                origins.add(entry['value_origin'])
                basis = item.get('compat_basis')
                if basis is None:
                    missing_basis = True
                elif basis not in bases:
                    bases.append(basis)

        if not avail:
            status, reason, summary = 'unavailable', 'no_project_has_indicator', None
            unavailable.append(key)
        elif missing_basis or len(bases) > 1:
            status = 'incompatible'
            reason = 'compatibility_basis_missing' if missing_basis else 'incompatible_unit_scope_or_basis'
            summary = None
            incompatible.append(dict(indicator=key, label=label, reason=reason))
        else:
            status = 'comparable' if len(avail) == len(profiles) else 'partially_supported'
            reason = None if status == 'comparable' else 'missing_in_some_projects'
            if status == 'partially_supported':
                partial.append(key)
            nums = [(_dec(e['value']), e['project_name']) for e in avail if _dec(e['value']) is not None]
            if len(nums) >= 2:
                lo, hi = min(nums, key=lambda x: x[0]), max(nums, key=lambda x: x[0])
                summary = dict(
                    min=dict(value=str(lo[0]), project_name=lo[1]),
                    max=dict(value=str(hi[0]), project_name=hi[1]),
                    spread=str(hi[0] - lo[0]),
                    mixed_origins=len(origins) > 1, origins=sorted(origins),
                )
            else:
                summary = None
        rows.append(dict(
            indicator=key, category=category, label=label, unit=unit,
            comparison_status=status, reason=reason,
            mixed_origins=len(origins) > 1, values=entries, numeric_summary=summary,
        ))
    return rows, incompatible, unavailable, partial


def _compare_market_bands(profiles):
    """Compare equivalent area bands only when period and cohort_basis match (C7, C9)."""
    band_keys = sorted({r['area_min_m2'] for p in profiles for r in (p.get('market') or {}).get('rows', [])
                        if r.get('area_min_m2') is not None})
    comparisons = []
    for band in band_keys:
        entries, avail_medians, bases, missing_basis = [], [], [], False
        for idx, p in enumerate(profiles, 1):
            mkt = p.get('market') or {}
            row = next((r for r in mkt.get('rows', []) if r.get('area_min_m2') == band), None)
            tx = (row or {}).get('all_transactions') or {}
            med = (tx.get('krw_per_exclusive_m2') or {}).get('median')
            entries.append(dict(
                project_index=idx, project_name=(p.get('project') or {}).get('project_name') or f'사업지 {idx}',
                median_krw_per_m2=med, transaction_count=tx.get('transaction_count'),
                period=mkt.get('period'), scope=(mkt.get('cohort_basis') or {}).get('scope'),
            ))
            if med is not None:
                avail_medians.append((_dec(med), entries[-1]['project_name']))
                if not mkt.get('period') or not mkt.get('cohort_basis'):
                    missing_basis = True
                else:
                    sig = (mkt['period'], (mkt['cohort_basis'] or {}).get('scope'),
                           (mkt['cohort_basis'] or {}).get('difference_unit'))
                    if sig not in bases:
                        bases.append(sig)
        status = ('unavailable' if not avail_medians else
                  'incompatible' if (missing_basis or len(bases) > 1) else
                  'comparable' if len(avail_medians) == len(profiles) else 'partially_supported')
        comparisons.append(dict(
            area_min_m2=band, area_max_exclusive_m2=band + 5, unit='KRW/exclusive_m2',
            comparison_status=status, values=entries,
        ))
    return comparisons


def compare_project_profiles(profiles, *, priorities=None):
    """Build compatibility-checked cross-project comparison rows and AX tables."""
    def dev_map(p):
        pdef = p.get('plan_definition') or {}
        out = {}
        for r in p.get('development_rows', []):
            field, unit = r['field'], r.get('unit')
            if not unit:
                cbasis = None
            elif field == 'construction_basis_area_m2':
                cbasis = (unit, field, pdef.get('area_unit'), pdef.get('construction_basis')) if pdef.get('construction_basis') else None
            elif unit == 'm2':
                cbasis = (unit, field, pdef.get('area_unit'), pdef.get('area_partition')) if pdef.get('area_unit') else None
            else:
                cbasis = (unit, field)
            out[field] = dict(
                label=r['label'], unit=unit, value=r['value'], status=r['status'], reason=r.get('reason'),
                origin='observed' if (r.get('value_origin') or r.get('evidence_status')) == 'observed' else (
                    'assumed' if (r.get('value_origin') or r.get('evidence_status')) == 'assumed' else 'calculated'),
                compat_basis=cbasis,
            )
        return out

    def contract_map(p):
        out = {}
        for r in p.get('contract_rows', []):
            basis = ((r['unit'], r.get('area_basis'), r.get('vat_basis'))
                     if r['purpose'] == 'construction_cost' and r.get('area_basis') and r.get('vat_basis')
                     else (r['unit'], r.get('duration_semantics'))
                     if r['purpose'] == 'construction_duration' and r.get('duration_semantics') else None)
            out[r['field']] = dict(
                label=r['label'], unit=r['unit'], value=r['value'], status=r['status'],
                origin='observed' if r['status'] == 'direct_contract_evidence' else (
                    'reference_only' if r['value'] is not None else 'unavailable'),
                compat_basis=basis,
            )
        return out

    def econ_map(p):
        econ = p.get('economics') or {}
        cbasis = econ.get('comparable_basis')
        return {
            r['metric']: dict(
                label=r['label'], unit=r['unit'], value=r['value'], status=r['status'], reason=r.get('reason'),
                origin=(r.get('value_origin') or 'calculated') if r['value'] is not None else 'unavailable',
                compat_basis=(r['unit'], cbasis) if (cbasis is not None and r.get('unit')) else None,
            )
            for r in econ.get('rows', [])
        }

    indicators, incompatible, unavailable, partial = [], [], [], []
    for extractor, cat in ((dev_map, 'development_plan'), (contract_map, 'construction_reference'), (econ_map, 'finance')):
        rows, inc, unav, part = _compare_metric_group(profiles, extractor, category=cat)
        indicators.extend(rows)
        incompatible.extend(inc)
        unavailable.extend(unav)
        partial.extend(part)

    market_band_comparisons = _compare_market_bands(profiles)
    qualitative = [
        dict(
            priority=priority,
            note=f"우선 기준 '{priority}'에 대해 호환 지표만 병렬 비교하며 종합 점수나 자동 순위를 산출하지 않습니다.",
        )
        for priority in (priorities or ())
    ]
    tables = [
        dict(
            id='cross_project_overview', title='비교 대상 사업지 개요',
            columns=['project_name', 'catalog_id', 'province', 'district', 'project_type', 'stage', 'status'],
            rows=[dict(
                project_name=(p.get('project') or {}).get('project_name'),
                catalog_id=(p.get('binding') or {}).get('catalog_id'),
                province=(p.get('project') or {}).get('province'),
                district=(p.get('project') or {}).get('district'),
                project_type=(p.get('project') or {}).get('project_type'),
                stage=(p.get('project') or {}).get('stage'),
                status=p.get('status'),
                reused_snapshot=(p.get('binding') or {}).get('reused_snapshot'),
            ) for p in profiles],
        ),
        dict(
            id='cross_project_indicators', title='사업지별 주요 지표 비교',
            columns=['indicator', 'label', 'unit', 'comparison_status', 'values'],
            rows=[dict(indicator=r['indicator'], label=r['label'], unit=r['unit'],
                       comparison_status=r['comparison_status'], values=r['values'])
                  for r in indicators],
        ),
    ]
    return dict(
        indicator_comparisons=indicators,
        market_area_comparisons=market_band_comparisons,
        incompatible_indicators=incompatible,
        unavailable_indicators=unavailable,
        partially_supported_indicators=partial,
        qualitative_priority_comparison=qualitative,
        tables=tables,
    )


def compare_projects(store, intent, *, operation_id=None, active_envelope=None, deadline=None):
    """Execute E7-B read-only cross-project comparison for 2 to 5 explicitly selected projects."""
    validated = validate_comparison_intent(intent)
    effective_deadline = deadline if deadline is not None else (monotonic() + DEFAULT_BUDGET_SECONDS)

    profiles, budget_exhausted = [], False
    for target in validated['targets']:
        if monotonic() >= effective_deadline:
            budget_exhausted = True
            profiles.append(_blocked_profile(target, 'execution_budget_exhausted', '실행 시간 예산 초과로 조회를 중단했습니다.'))
            continue
        profiles.append(load_project_profile(
            target, store=store, active_envelope=active_envelope,
            include_comparisons=validated['include_comparisons'],
            include_finance=validated['include_finance'],
        ))

    loaded = sum(1 for p in profiles if p['status'] in ('supported', 'partial'))
    comparison = compare_project_profiles(profiles, priorities=validated['priorities'])
    limitations = [
        '각 사업지는 독립 원천·세션 결속을 유지하며 기존 X1 동일 사업지 결속 규칙을 변경하지 않습니다.',
        '관측 속성, 잠정 가정, 계산 결과를 구분하며 단위·범위·기준이 호환되는 수치만 비교합니다.',
        '근거 누락은 경제성 열위를 의미하지 않으며 종합 점수나 자동 투자 순위를 산출하지 않습니다.',
        '읽기 전용 비교이며 신규 영구 세션이나 기준안 변경을 생성하지 않습니다.',
    ]
    if budget_exhausted:
        limitations.append('일부 사업지는 실행 예산 초과로 조회되지 않아 부분 비교 결과만 반환합니다.')

    status = ('blocked' if loaded == 0 else
              'partial' if (loaded < len(profiles) or comparison['incompatible_indicators']
                            or comparison['partially_supported_indicators']) else 'supported')
    reason = ('no_comparable_projects_loaded' if loaded == 0 else
              'execution_budget_exhausted' if budget_exhausted else
              'partial_project_evidence_or_compatibility' if status == 'partial' else None)
    return dict(
        path='compare_projects', operation_id=operation_id, status=status, reason=reason,
        read_only=True, project_count=len(profiles), loaded_project_count=loaded,
        priorities=validated['priorities'], projects=profiles, **comparison, limitations=limitations,
    )
