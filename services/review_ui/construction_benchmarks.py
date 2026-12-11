"""Session-level R1-R3 construction cost & duration benchmark recommendation and adoption."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from decimal import Decimal
import json
import re
from urllib.parse import urlsplit

from domain.finance.construction_benchmarks import (
    BENCHMARK_VERSION,
    resolve_combined_assumptions,
    select_best_construction_cost_evidence,
)
from domain.quantity import c1_engine as c1
from services.x1_consumer.finance_input import sync_construction_semantic_scope
from services.x1_consumer.sessions import SessionError
from .project_review import conflicting_notice_area_keys, is_excluded_official_observation

MONTH_RE = re.compile(r'^(?!0000)\d{4}-(0[1-9]|1[0-2])$')
MAX_PERIODS = 120


def _add_months(ym: str, delta: int) -> str:
    year, month = map(int, ym.split('-'))
    total = year * 12 + (month - 1) + delta
    return f'{total // 12:04d}-{total % 12 + 1:02d}'


def _month_range(start: str, end: str) -> list[str]:
    sy, sm = map(int, start.split('-'))
    ey, em = map(int, end.split('-'))
    count = (ey - sy) * 12 + em - sm + 1
    if count < 1 or count > MAX_PERIODS:
        raise SessionError('benchmark_schedule_exceeds_120_months', 422)
    return [_add_months(start, i) for i in range(count)]


def _extract_province(source: dict, project_review: dict | None) -> str | None:
    if isinstance(project_review, dict):
        basic = (project_review.get('basic_information') or {}).get('fields') or {}
        for key in ('시도', '시도명', '시군구', '소재지'):
            val = basic.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        reg_addr = (project_review.get('regional_evidence') or {}).get('address') or {}
        for key in ('sido', 'sigungu', 'address'):
            val = reg_addr.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        vicinity = (project_review.get('vicinity') or {}).get('address')
        if isinstance(vicinity, str) and vicinity.strip():
            return vicinity.strip()
    records = source.get('records') or []
    if records and isinstance(records[0], dict):
        district = ((records[0].get('fields') or {}).get('district') or {}).get('value')
        if isinstance(district, str) and district.strip():
            return district.strip()
    return None


def _extract_project_type(plan: dict, source: dict, project_review: dict | None) -> str | None:
    if isinstance(plan.get('project_scope_type'), str) and plan['project_scope_type'].strip():
        return plan['project_scope_type'].strip()
    if isinstance(project_review, dict):
        cat_type = (project_review.get('catalog_context') or {}).get('project_type')
        if isinstance(cat_type, str) and cat_type.strip():
            return cat_type.strip()
        reg_fields = (project_review.get('regional_evidence') or {}).get('fields') or {}
        reg_type = (reg_fields.get('project_type') or {}).get('value')
        if isinstance(reg_type, str) and reg_type.strip():
            return reg_type.strip()
    records = source.get('records') or []
    if records and isinstance(records[0], dict):
        ptype = ((records[0].get('fields') or {}).get('project_type') or {}).get('value')
        if isinstance(ptype, str) and ptype.strip():
            return ptype.strip()
    return None


def _compute_plan_quantities(plan: dict) -> dict:
    try:
        return c1.calculate(plan).get('values') or {}
    except (c1.ContractError, TypeError, ValueError):
        return {}


def _parse_positive_int(raw) -> int | None:
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        cleaned = re.sub(r'[^\d]', '', raw)
        if cleaned:
            return int(cleaned)
    return None


def _extract_households(plan: dict, plan_values: dict, project_review: dict | None) -> int | None:
    if isinstance(plan.get('total_units'), int):
        return plan['total_units']
    if isinstance(plan_values.get('total_units'), int):
        return plan_values['total_units']
    if isinstance(project_review, dict):
        reg_units = (((project_review.get('regional_evidence') or {}).get('assumptions') or {}).get('total_units') or {}).get('value')
        if isinstance(reg_units, int):
            return reg_units
        basic = (project_review.get('basic_information') or {}).get('fields') or {}
        for key in ('공급 예정 세대수', '계획세대수', '총세대수', '세대수'):
            parsed = _parse_positive_int(basic.get(key))
            if parsed is not None:
                return parsed
    return None


def _extract_total_gfa_m2(plan: dict, plan_values: dict, project_review: dict | None) -> str | float | int | None:
    # Always use the latest committed DevelopmentPlan (never stale calculation results),
    # and strictly use total_gfa_m2 (never substitute far_counted_gfa_m2).
    if plan_values.get('total_gfa_m2') is not None:
        return str(plan_values['total_gfa_m2'])
    areas = plan.get('areas') or {}
    for key in ('observed_total_gfa_m2', 'assumed_total_gfa_m2'):
        if areas.get(key) is not None:
            return areas[key]
    # Never fall back to historical official observations after a revised plan has been edited,
    # switched to assumed/FAR/component mode, or intentionally invalidated total_gfa_m2.
    plan_edited = (
        plan.get('version', 1) != 1
        or plan.get('evidence_status') == 'assumed'
        or plan.get('area_partition') != 'unknown'
        or any(
            areas.get(k) is not None
            for k in (
                'observed_total_gfa_m2', 'assumed_total_gfa_m2', 'assumed_far_gfa_m2',
                'assumed_far_percent', 'other_residential_far_m2', 'commercial_far_m2',
                'above_grade_excluded_m2', 'below_grade_gfa_m2',
            )
        )
    )
    if plan_edited or not isinstance(project_review, dict) or project_review.get('identity_conflict'):
        return None
    notices_meta = (project_review.get('regulatory_evidence') or {}).get('administrative_notices') or {}
    if 'observed_total_gfa_m2' in conflicting_notice_area_keys(notices_meta):
        return None
    candidates: list[tuple[str, str]] = []
    for obs in project_review.get('observations') or []:
        if is_excluded_official_observation(obs):
            continue
        if (
            obs.get('kind') == 'approved_plan'
            and obs.get('verification') == 'reviewed'
            and (obs.get('field') == 'gross_floor_area_m2' or obs.get('label') == '총연면적')
            and obs.get('value') is not None
        ):
            try:
                dec = Decimal(str(obs['value']))
                if dec.is_finite() and dec > 0:
                    candidates.append((str(obs.get('reference_date') or ''), str(obs['value']).strip()))
            except Exception:
                continue
    if not candidates:
        return None
    latest_date = max(ref for ref, _ in candidates)
    latest_values = {Decimal(val): val for ref, val in candidates if ref == latest_date}
    return next(iter(latest_values.values())) if len(latest_values) == 1 else None


def _extract_floors(plan: dict, project_review: dict | None) -> tuple[int | None, int | None]:
    above = plan.get('max_above_ground_floors')
    below = plan.get('max_underground_floors')
    if isinstance(project_review, dict):
        basic = (project_review.get('basic_information') or {}).get('fields') or {}
        if above is None:
            for key in ('최고 지상층수', '지상층수'):
                parsed = _parse_positive_int(basic.get(key))
                if parsed is not None and parsed >= 1:
                    above = parsed
                    break
        if below is None:
            for key in ('최고 지하층수', '지하층수'):
                parsed = _parse_positive_int(basic.get(key))
                if parsed is not None:
                    below = parsed
                    break
    return above, below


def recommend_for_session(view: dict, *, contract_regime: str = 'new_2024_2026',
                          use_direct_cost: bool = True) -> dict:
    """Compute R1-R3 cost and duration benchmark recommendations from latest committed session state."""
    source = view.get('source') or {}
    request = view.get('request') or {}
    plan = request.get('plan') or {}
    project_review = source.get('project_review')
    plan_values = _compute_plan_quantities(plan)

    province = _extract_province(source, project_review)
    households = _extract_households(plan, plan_values, project_review)
    project_type = _extract_project_type(plan, source, project_review)
    total_gfa_m2 = _extract_total_gfa_m2(plan, plan_values, project_review)
    above_floors, below_floors = _extract_floors(plan, project_review)

    cost_kind, best_cost, direct_duration, unconfirmed_candidates = select_best_construction_cost_evidence(project_review)
    direct_cost_contract = None
    if cost_kind == 'total':
        direct_cost_contract = best_cost
    elif cost_kind == 'unit_rate' and best_cost is not None:
        direct_cost_contract = {
            'classification': 'direct_contract_evidence',
            'source_classification': best_cost.get('classification'),
            'evidence_status': best_cost.get('evidence_status') or 'observed',
            'requires_user_confirmation': True,
            'pricing_mode': 'direct_unit_rate_evidence',
            'field': best_cost.get('field'),
            'kind': best_cost.get('kind'),
            'unit_rate_p50_krw_m2': float(best_cost['converted_rate_krw_m2']),
            'total_construction_cost_krw': None,
            'vat_basis': best_cost.get('vat_basis') or 'unknown',
            'area_basis': 'explicit_or_total_gfa_required',
            'document_id': best_cost.get('document_id'),
            'edition': best_cost.get('edition'),
            'source_ref': best_cost['source_url'],
            'as_of': best_cost.get('reference_date'),
            'warnings': [],
            'limitations': [
                '직접 관측된 공사비 단가 근거가 존재하며, 산정 기준면적·VAT·금융비 포함 여부는 별도 확인이 필요합니다.',
            ],
            'fallback_trace': ['matched_direct_unit_rate_evidence'],
        }
    resolved = resolve_combined_assumptions(
        province=province,
        project_type=project_type,
        households=households,
        total_gfa_m2=total_gfa_m2,
        above_floors=above_floors,
        below_floors=below_floors,
        contract_regime=contract_regime,
        direct_cost_contract=direct_cost_contract if use_direct_cost else None,
        direct_duration_contract=direct_duration,
    )
    resolved['unconfirmed_contract_candidates'] = unconfirmed_candidates
    resolved['inputs_used'] = {
        'province': province,
        'project_type': project_type,
        'households': households,
        'total_gfa_m2': str(total_gfa_m2) if total_gfa_m2 is not None else None,
        'above_floors': above_floors,
        'below_floors': below_floors,
        'contract_regime': contract_regime,
    }
    return resolved


def build_cost_adoption_request(
    request: dict,
    recommendation: dict,
    *,
    percentile: str = 'p50',
    preserve_construction_basis: bool = False,
    confirmation: str = 'user',
) -> dict:
    """Apply a benchmark cost rate into ReviewRequest without double-counting."""
    if percentile not in ('p50', 'p75'):
        raise SessionError('invalid_benchmark_percentile', 422)
    cost = recommendation['cost']
    if cost['classification'] == 'direct_contract_evidence':
        raise SessionError('direct_contract_evidence_takes_precedence', 422)
    if cost['classification'] not in ('supported_benchmark', 'reference_only'):
        raise SessionError('benchmark_cost_insufficient_data', 422)

    rate = cost['unit_rate_p75_krw_m2'] if percentile == 'p75' else cost['unit_rate_p50_krw_m2']
    if rate is None:
        raise SessionError('benchmark_cost_insufficient_data', 422)

    next_req = deepcopy(request)
    next_req.pop('p33_construction_total', None)
    next_req['scenario']['construction_rate_krw_m2'] = str(rate)
    if not preserve_construction_basis:
        next_req['plan']['construction_basis'] = 'total_gfa_m2'

    provenance_payload = {
        'benchmark_version': cost['benchmark_version'],
        'classification': cost['classification'],
        'selected_tier': cost['selected_tier'],
        'selected_key': cost['selected_key'],
        'contract_regime': cost['contract_regime'],
        'percentile': percentile,
        'unit_rate_krw_m2': rate,
        'area_basis': cost['area_basis'],
        'vat_basis': cost['vat_basis'],
        'reference_month': cost['reference_month'],
        'reference_index_value': cost['reference_index_value'],
        'sample_n': cost['sample_n'],
        'p25_krw_m2': cost['unit_rate_p25_krw_m2'],
        'p50_krw_m2': cost['unit_rate_p50_krw_m2'],
        'p75_krw_m2': cost['unit_rate_p75_krw_m2'],
        'warnings': cost['warnings'],
        'confirmation': confirmation,
    }
    next_req['budget']['base_evidence']['construction'] = {
        'status': 'assumed',
        'source_ref': cost['source_ref'],
        'as_of': cost['as_of'],
        'vat_basis': 'excluded',
        'note': json.dumps(provenance_payload, ensure_ascii=False),
    }
    sync_construction_semantic_scope(
        next_req,
        includes_finance=False,
        preserve_includes_finance=False,
        evidence_ref=cost['source_ref'],
        create_if_missing=True,
    )

    existing_meta = deepcopy(next_req.get('construction_benchmark') or {})
    existing_meta['benchmark_version'] = BENCHMARK_VERSION
    existing_meta['cost'] = {
        **provenance_payload,
        'source_provenance': cost['source_provenance'],
        'reference_index_series': cost['reference_index_series'],
        'p10_krw_m2': cost['unit_rate_p10_krw_m2'],
        'p90_krw_m2': cost['unit_rate_p90_krw_m2'],
        'limitations': cost['limitations'],
    }
    next_req['construction_benchmark'] = existing_meta
    return next_req


def build_duration_adoption_request(
    request: dict,
    recommendation: dict,
    *,
    construction_start: str,
    duration_source: str = 'p50',
) -> dict:
    """Apply user-confirmed benchmark duration into project_schedule & periods while preserving existing weights and unknown months."""
    if not isinstance(construction_start, str) or not MONTH_RE.fullmatch(construction_start):
        raise SessionError('invalid_construction_start_month', 422)
    if duration_source not in ('p50', 'p75', 'recent_p50', 'recent_p75'):
        raise SessionError('invalid_duration_source', 422)

    dur = recommendation['duration']
    if dur['classification'] == 'direct_contract_evidence':
        raise SessionError('direct_contract_evidence_takes_precedence', 422)
    if dur['classification'] not in ('supported_benchmark', 'reference_only'):
        raise SessionError('benchmark_duration_insufficient_data', 422)

    raw_months = {
        'p50': dur['base_months_p50'],
        'p75': dur['p75_months'],
        'recent_p50': dur['recent_2020_2026_p50_months'],
        'recent_p75': dur['recent_2020_2026_p75_months'],
    }[duration_source]
    if raw_months is None:
        raise SessionError('benchmark_duration_insufficient_data', 422)
    months = round(float(raw_months))
    construction_end = _add_months(construction_start, months - 1)

    next_req = extend_request_periods(request, construction_start, construction_end)
    existing_schedule = dict(next_req.get('project_schedule') or {})
    next_req['project_schedule'] = {
        'construction_start': construction_start,
        'construction_end': construction_end,
        'sale_start': existing_schedule.get('sale_start'),
        'payments': existing_schedule.get('payments'),
    }

    existing_meta = deepcopy(next_req.get('construction_benchmark') or {})
    existing_meta['benchmark_version'] = BENCHMARK_VERSION
    existing_meta['duration'] = {
        'benchmark_version': dur['benchmark_version'],
        'classification': dur['classification'],
        'rule_id': dur['rule_id'],
        'cell_key': dur['cell_key'],
        'duration_source': duration_source,
        'adopted_months': months,
        'construction_start': construction_start,
        'construction_end': construction_end,
        'primary_cohort': dur['primary_cohort'],
        'recent_sensitivity_cohort': dur['recent_sensitivity_cohort'],
        'duration_semantics': dur['duration_semantics'],
        'sample_n': dur['sample_n'],
        'p10_months': dur['p10_months'],
        'p25_months': dur['p25_months'],
        'base_months_p50': dur['base_months_p50'],
        'p75_months': dur['p75_months'],
        'p90_months': dur['p90_months'],
        'recent_2020_2026_n': dur['recent_2020_2026_n'],
        'recent_2020_2026_p50_months': dur['recent_2020_2026_p50_months'],
        'recent_2020_2026_p75_months': dur['recent_2020_2026_p75_months'],
        'as_of': dur['as_of'],
        'source_ref': dur['source_ref'],
        'source_provenance': dur['source_provenance'],
        'warnings': dur['warnings'],
        'limitations': dur['limitations'],
        'confirmation': 'user',
    }
    next_req['construction_benchmark'] = existing_meta
    return next_req


def extend_request_periods(request: dict, start_month: str, end_month: str) -> dict:
    """Extend or initialize scenario.periods and aligned schedule/weights while keeping new months unknown."""
    next_req = deepcopy(request)
    scenario = next_req['scenario']
    old_periods = list(scenario.get('periods') or [])
    if old_periods:
        new_start = min(old_periods[0], start_month)
        new_end = max(old_periods[-1], end_month)
    else:
        new_start, new_end = start_month, end_month
    new_periods = _month_range(new_start, new_end)
    scenario['periods'] = new_periods

    old_index = {m: i for i, m in enumerate(old_periods)}
    for weight_key in ('payment_weights', 'receipt_weights'):
        old_w = list(scenario.get(weight_key) or [])
        if old_w and len(old_w) == len(old_periods):
            scenario[weight_key] = [old_w[old_index[m]] if m in old_index else None for m in new_periods]
        else:
            scenario[weight_key] = [None] * len(new_periods)

    budget = next_req['budget']
    for side in ('revenues', 'costs'):
        for item in budget[side].values():
            old_w = item.get('weights')
            if isinstance(old_w, list) and len(old_w) == len(old_periods):
                item['weights'] = [old_w[old_index[m]] if m in old_index else None for m in new_periods]
            else:
                item['weights'] = [None] * len(new_periods)

    finance = next_req['finance']
    old_schedule = {row['month']: row for row in (finance.get('schedule') or []) if isinstance(row, dict)}
    today = date.today().isoformat()
    is_rate = isinstance(finance.get('loan'), dict) and finance['loan'].get('interest_mode') == 'opening_balance_rate'
    flow_keys = ('fees_paid',) if is_rate else ('fees_paid', 'interest_paid')
    new_schedule = []
    for m in new_periods:
        if m in old_schedule:
            new_schedule.append(old_schedule[m])
        else:
            row = {'month': m, **({'interest_paid': None} if is_rate else {})}
            for k in flow_keys:
                row[k] = {
                    'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': today,
                    'note': '기간 확장으로 추가된 미입력 월입니다.',
                }
            new_schedule.append(row)
    finance['schedule'] = new_schedule
    if not old_periods and (finance.get('opening_cash') or {}).get('status') == 'unknown':
        finance['opening_balance_date'] = new_periods[0] + '-01'
    elif old_periods and new_periods[0] != old_periods[0] and (finance.get('opening_cash') or {}).get('status') == 'unknown':
        finance['opening_balance_date'] = new_periods[0] + '-01'

    scope = next_req.get('semantic_scope')
    if isinstance(scope, dict) and isinstance(scope.get('cost_finance'), dict):
        for entry in scope['cost_finance'].values():
            if isinstance(entry, dict):
                entry['periods'] = list(new_periods)
    return next_req


def dispatch(handler, session_id: str, action: str):
    try:
        handler.check_origin()
        if urlsplit(handler.path).query:
            raise SessionError('invalid_benchmark_request')
        body = handler.read_body()
        if not isinstance(body, dict):
            raise SessionError('invalid_benchmark_request')
        store = handler.store()
        envelope = store.get(session_id)
        regime = body.get('contract_regime', 'new_2024_2026')
        recommendation = recommend_for_session(envelope['view'], contract_regime=regime)
        if action == 'recommend':
            return handler.respond(200, recommendation)

        if body.get('confirmed') is not True:
            raise SessionError('user_confirmation_required', 422)
        revision = body.get('revision')
        operation_id = body.get('operation_id')
        if type(revision) is not int or not isinstance(operation_id, str) or not operation_id.strip():
            raise SessionError('invalid_benchmark_request')

        def _resolve_benchmark(current_envelope, cmd_body):
            cmd_view = current_envelope['view']
            cmd_regime = (cmd_body.get('params') or {}).get('contract_regime', 'new_2024_2026')
            cmd_rec = recommend_for_session(cmd_view, contract_regime=cmd_regime)
            cmd_req = cmd_view['request']
            cmd_action = cmd_body['action']
            cmd_params = cmd_body.get('params') or {}
            if cmd_action == 'apply-cost':
                return build_cost_adoption_request(
                    cmd_req,
                    cmd_rec,
                    percentile=cmd_params.get('percentile', 'p50'),
                )
            if cmd_action == 'apply-duration':
                return build_duration_adoption_request(
                    cmd_req,
                    cmd_rec,
                    construction_start=cmd_params.get('construction_start', ''),
                    duration_source=cmd_params.get('duration_source', 'p50'),
                )
            raise SessionError('invalid_benchmark_request', 404)

        if action not in ('apply-cost', 'apply-duration'):
            raise SessionError('invalid_benchmark_request', 404)

        updated = store.command(
            session_id,
            {
                'operation': 'adopt_construction_benchmark',
                'operation_id': operation_id,
                'revision': revision,
                'action': action,
                'params': {
                    'contract_regime': regime,
                    'percentile': body.get('percentile', 'p50'),
                    'construction_start': body.get('construction_start', ''),
                    'duration_source': body.get('duration_source', 'p50'),
                },
            },
            benchmark_resolver=_resolve_benchmark,
            wait_for=handler.wait_for_operation,
        )
        return handler.respond(200, updated)
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except (KeyError, TypeError, ValueError) as error:
        return handler.respond(422, {'error': str(error) or 'invalid_benchmark_request'})
