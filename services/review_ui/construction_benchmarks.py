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
    build_construction_payment_weights,
    resolve_combined_assumptions,
    select_direct_contracts_from_project,
)
from domain.quantity import c1_engine as c1
from services.x1_consumer.sessions import SessionError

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
    records = source.get('records') or []
    if records and isinstance(records[0], dict):
        ptype = ((records[0].get('fields') or {}).get('project_type') or {}).get('value')
        if isinstance(ptype, str) and ptype.strip():
            return ptype.strip()
    return None


def _extract_households(plan: dict, result: dict | None, project_review: dict | None) -> int | None:
    if isinstance(plan.get('total_units'), int):
        return plan['total_units']
    q_units = ((result or {}).get('quantity') or {}).get('values', {}).get('total_units')
    if isinstance(q_units, int):
        return q_units
    if isinstance(project_review, dict):
        basic = (project_review.get('basic_information') or {}).get('fields') or {}
        for key in ('계획세대수', '총세대수', '세대수'):
            raw = basic.get(key)
            if isinstance(raw, int):
                return raw
            if isinstance(raw, str):
                cleaned = re.sub(r'[^\d]', '', raw)
                if cleaned:
                    return int(cleaned)
    return None


def _extract_total_gfa_m2(plan: dict, result: dict | None) -> str | float | int | None:
    # Strictly use total_gfa_m2 (never substitute far_counted_gfa_m2).
    q_values = ((result or {}).get('quantity') or {}).get('values') or {}
    if q_values.get('total_gfa_m2') is not None:
        return q_values['total_gfa_m2']
    try:
        computed = c1.calculate(plan).get('values', {}).get('total_gfa_m2')
        if computed is not None:
            return str(computed)
    except (c1.ContractError, TypeError, ValueError):
        pass
    areas = plan.get('areas') or {}
    for key in ('observed_total_gfa_m2', 'assumed_total_gfa_m2'):
        if areas.get(key) is not None:
            return areas[key]
    return None


def recommend_for_session(view: dict, *, contract_regime: str = 'new_2024_2026') -> dict:
    """Compute R1-R3 cost and duration benchmark recommendations from current session state."""
    source = view.get('source') or {}
    request = view.get('request') or {}
    result = view.get('result')
    plan = request.get('plan') or {}
    project_review = source.get('project_review')

    province = _extract_province(source, project_review)
    households = _extract_households(plan, result, project_review)
    project_type = _extract_project_type(plan, source, project_review)
    total_gfa_m2 = _extract_total_gfa_m2(plan, result)
    above_floors = plan.get('max_above_ground_floors')
    below_floors = plan.get('max_underground_floors')

    direct_cost, direct_duration = select_direct_contracts_from_project(project_review)
    resolved = resolve_combined_assumptions(
        province=province,
        project_type=project_type,
        households=households,
        total_gfa_m2=total_gfa_m2,
        above_floors=above_floors,
        below_floors=below_floors,
        contract_regime=contract_regime,
        direct_cost_contract=direct_cost,
        direct_duration_contract=direct_duration,
    )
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
) -> dict:
    """Apply a user-confirmed benchmark cost rate into ReviewRequest without double-counting."""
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
        'confirmation': 'user',
    }
    next_req['budget']['base_evidence']['construction'] = {
        'status': 'assumed',
        'source_ref': cost['source_ref'],
        'as_of': cost['as_of'],
        'vat_basis': 'excluded',
        'note': json.dumps(provenance_payload, ensure_ascii=False),
    }
    scope = next_req.get('semantic_scope')
    if isinstance(scope, dict):
        cf = scope.get('cost_finance')
        if isinstance(cf, dict) and isinstance(cf.get('construction'), dict):
            cf['construction']['vat_basis'] = 'excluded'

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


def _zero_evidence(today: str) -> dict:
    return {
        'value': 0,
        'status': 'assumed',
        'unit': 'KRW',
        'as_of': today,
        'note': '공사기간 벤치마크 적용으로 추가된 월의 초기 0원 가정입니다.',
    }


def build_duration_adoption_request(
    request: dict,
    recommendation: dict,
    *,
    construction_start: str,
    duration_source: str = 'p50',
    payment_template: str = 'uniform',
    fill_new_months_zero: bool = True,
) -> dict:
    """Apply a user-confirmed benchmark duration + start month into periods and payment_weights."""
    if not isinstance(construction_start, str) or not MONTH_RE.fullmatch(construction_start):
        raise SessionError('invalid_construction_start_month', 422)
    if duration_source not in ('p50', 'p75', 'recent_p50', 'recent_p75'):
        raise SessionError('invalid_duration_source', 422)
    if payment_template not in ('uniform', 's_curve'):
        raise SessionError('invalid_payment_template', 422)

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

    next_req = deepcopy(request)
    scenario = next_req['scenario']
    old_periods = list(scenario.get('periods') or [])
    if old_periods:
        new_start = min(old_periods[0], construction_start)
        new_end = max(old_periods[-1], construction_end)
    else:
        new_start, new_end = construction_start, construction_end
    new_periods = _month_range(new_start, new_end)

    construction_months = _month_range(construction_start, construction_end)
    template_weights = build_construction_payment_weights(months, template=payment_template)
    construction_weight_map = dict(zip(construction_months, template_weights))
    scenario['periods'] = new_periods
    scenario['payment_weights'] = [construction_weight_map.get(m, '0.000000') for m in new_periods]

    old_index = {m: i for i, m in enumerate(old_periods)}
    old_receipt = list(scenario.get('receipt_weights') or [])
    if old_receipt and len(old_receipt) == len(old_periods):
        scenario['receipt_weights'] = [
            old_receipt[old_index[m]] if m in old_index else ('0' if fill_new_months_zero else None)
            for m in new_periods
        ]
    else:
        scenario['receipt_weights'] = [None] * len(new_periods)

    budget = next_req['budget']
    for side in ('revenues', 'costs'):
        for item in budget[side].values():
            old_w = item.get('weights')
            if isinstance(old_w, list) and len(old_w) == len(old_periods):
                item['weights'] = [
                    old_w[old_index[m]] if m in old_index else ('0' if fill_new_months_zero else None)
                    for m in new_periods
                ]
            else:
                item['weights'] = [None] * len(new_periods)

    finance = next_req['finance']
    old_schedule = {row['month']: row for row in (finance.get('schedule') or []) if isinstance(row, dict)}
    today = date.today().isoformat()
    flow_keys = ('equity_injection', 'debt_draw', 'principal_repayment', 'fees_paid', 'equity_distribution')
    new_schedule = []
    for m in new_periods:
        if m in old_schedule:
            new_schedule.append(old_schedule[m])
        else:
            row = {'month': m, 'interest_paid': None}
            for k in flow_keys:
                row[k] = _zero_evidence(today) if fill_new_months_zero else {
                    'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': today, 'note': '미입력 월입니다.',
                }
            new_schedule.append(row)
    finance['schedule'] = new_schedule
    if not finance.get('opening_balance_date'):
        finance['opening_balance_date'] = f'{new_periods[0]}-01'
    loan = finance['loan']
    if not loan.get('available_from'):
        loan['available_from'] = new_periods[0]
    if not loan.get('maturity'):
        loan['maturity'] = new_periods[-1]

    scope = next_req.get('semantic_scope')
    if isinstance(scope, dict) and isinstance(scope.get('cost_finance'), dict):
        for entry in scope['cost_finance'].values():
            if isinstance(entry, dict):
                entry['periods'] = list(new_periods)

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
        'payment_weight_template': payment_template,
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

        current_request = envelope['view']['request']
        if action == 'apply-cost':
            next_request = build_cost_adoption_request(
                current_request,
                recommendation,
                percentile=body.get('percentile', 'p50'),
            )
        elif action == 'apply-duration':
            next_request = build_duration_adoption_request(
                current_request,
                recommendation,
                construction_start=body.get('construction_start', ''),
                duration_source=body.get('duration_source', 'p50'),
                payment_template=body.get('payment_template', 'uniform'),
                fill_new_months_zero=bool(body.get('fill_new_months_zero', True)),
            )
        else:
            raise SessionError('invalid_benchmark_request', 404)

        updated = store.command(
            session_id,
            {
                'operation': 'edit',
                'operation_id': operation_id,
                'revision': revision,
                'request': next_request,
            },
            wait_for=handler.wait_for_operation,
        )
        return handler.respond(200, updated)
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except (KeyError, TypeError, ValueError) as error:
        return handler.respond(422, {'error': str(error) or 'invalid_benchmark_request'})
