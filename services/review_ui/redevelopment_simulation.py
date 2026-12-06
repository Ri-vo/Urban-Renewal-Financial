"""Session-bound adapter for F10 Estimated Rights Value and Contribution Simulation."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

from domain.redevelopment import (
    CONTRACT_VERSION,
    DEFAULT_MEMBER_SALE_PRICE_RATIO_PCT,
    SimulationInputError,
    simulate_contribution,
)
from services.market_intelligence.housing_price import convert_indicative
from services.market_intelligence.http import resolve_product_site
from services.market_intelligence.repository import get_sites
from services.x1_consumer.claims import bound_assessment, project_binding, selected_project
from services.x1_consumer.sessions import SessionError

SOURCE_ERRORS = frozenset({'auth_error', 'timeout', 'malformed_response', 'source_failure'})
ALLOWED_OBSERVATION_KINDS = frozenset({
    'observed', 'approved_estimate', 'approved_plan', 'published_plan', 'realized', 'derived',
})
ALLOWED_ASSUMPTION_KEYS = frozenset({
    'member_sale_price_ratio_pct', 'selected_housing_type', 'representative_general_sale_price_krw',
    'confirmed_member_units', 'reserved_units', 'housing_type_member_units',
    'individual_prior_asset_valuation_krw', 'aggregate_prior_asset_valuation_krw',
    'use_official_aggregate_valuation', 'existing_reference_area_m2',
    'other_revenue_krw', 'other_project_costs_krw',
    'general_sale_revenue_krw', 'direct_construction_cost_krw', 'financing_cost_krw',
})


def _round_krw(value: Decimal) -> int:
    return int(value.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def _extract_finance(view):
    source_state = view.get('source_state')
    if source_state in SOURCE_ERRORS:
        return 'source_error', {}, '원천 조회 장애로 재무 결과를 사용할 수 없습니다.'
    if source_state in ('stale', 'version_changed') or (view.get('freshness') or {}).get('retrieval') == 'stale':
        return 'source_stale', {}, '원천 판본이 변경되어 재무 결과를 표시 보류합니다.'

    calc_state = view.get('calculation_state')
    if calc_state in ('calculating', 'error'):
        return calc_state, {}, '재무 계산이 진행 중이거나 오류가 발생했습니다.'

    result = view.get('result')
    req = view['request']
    binding = (result or {}).get('binding') or {}
    binding_ok = result is not None and all(
        binding.get(k) == expected for k, expected in (
            ('contract_version', req.get('contract_version')), ('model_version', req.get('model_version')),
            ('site_id', req['plan'].get('site_id')), ('plan_id', req['plan'].get('plan_id')),
            ('plan_version', req['plan'].get('version')), ('source_version', req['plan'].get('source_version')),
            ('scenario_id', req['scenario'].get('scenario_id')), ('scenario_version', req['scenario'].get('version')),
        )
    )
    if result is not None and (result.get('status') == 'stale' or not binding_ok):
        return 'stale', {}, 'Plan·Scenario 변경으로 직전 계산 결과가 만료되었습니다.'
    if calc_state == 'stale':
        if view.get('request_sequence', 0) > 0:
            return 'stale', {}, '입력이 변경되어 재산정이 필요합니다.'
        return 'uncalculated', {}, '아직 재무 계산이 실행되지 않았습니다.'
    if not result:
        return 'uncalculated', {}, '아직 재무 계산이 실행되지 않았습니다.'

    if result.get('status') == 'calculated':
        if (view.get('finance_safety') or {}).get('support') != 'limited':
            return 'blocked', {}, '현재 금융 구조는 지원 범위 밖입니다.'
        econ = result.get('economics') or {}
        return 'calculated', {
            'general_sale_revenue_krw': econ.get('revenue'),
            'direct_construction_cost_krw': econ.get('cost_before_finance'),
            'financing_cost_krw': econ.get('finance_cost'),
        }, None

    if result.get('semantic_reason'):
        return 'blocked', {}, '금융 의미 확인이 완료되지 않아 부분 재무 값을 사용할 수 없습니다.'

    lines = {row.get('id'): row.get('economic_total') for row in (result.get('lines') or ()) if isinstance(row, dict)}
    fin = (result.get('scoped_metrics') or {}).get('finance_cost')
    return 'blocked_missing_inputs', {
        'general_sale_revenue_krw': lines.get('general_sale') if type(lines.get('general_sale')) is int else None,
        'direct_construction_cost_krw': lines.get('construction') if type(lines.get('construction')) is int else None,
        'financing_cost_krw': fin if type(fin) is int else None,
    }, '부분 산정 결과에서 확인된 항목만 연동됨'


def _housing_type_prices(request):
    rows_by_type = {}
    for row in request['scenario'].get('price_rows') or ():
        if isinstance(row, dict) and isinstance(row.get('type_id'), str):
            rows_by_type.setdefault(row['type_id'], []).append(row)

    prices = {}
    for prod in request['plan'].get('products') or ():
        if not isinstance(prod, dict) or not isinstance(prod.get('type_id'), str):
            continue
        tid = prod['type_id']
        matching = rows_by_type.get(tid, ())
        price = None
        if len(matching) == 1 and type(matching[0].get('price_krw')) is int:
            price = matching[0]['price_krw']
        elif matching and all(type(r.get('price_krw')) is int and type(r.get('units')) is int for r in matching):
            total_u = sum(r['units'] for r in matching)
            if total_u > 0:
                price = _round_krw(Decimal(sum(r['units'] * r['price_krw'] for r in matching)) / Decimal(total_u))
        prices[tid] = price
    return prices


def _eligible_official_valuation(view):
    """P2-1: Reuse X1 claims binding checks and verify unit/scope/unambiguity of aggregate prior valuation."""
    project = selected_project(view)
    if not project or project.get('identity_conflict'):
        return {'status': 'unavailable', 'value': None, 'document_id': None, 'has_aggregate_totals': False}
    if project.get('assessment_binding') and not bound_assessment(view, project):
        return {'status': 'binding_conflict', 'value': None, 'document_id': None, 'has_aggregate_totals': False}
    if project.get('reviewed_binding') and project_binding(view) is None:
        return {'status': 'binding_conflict', 'value': None, 'document_id': None, 'has_aggregate_totals': False}

    observations = project.get('observations') or ()
    has_aggregate_totals = any(
        obs.get('field') in ('association_revenue', 'association_expenditure') for obs in observations
    )

    candidates = []
    for obs in observations:
        if obs.get('field') != 'pre_development_valuation':
            continue
        if obs.get('unit') not in ('원', 'KRW') or obs.get('verification') != 'reviewed':
            continue
        if obs.get('kind') not in ALLOWED_OBSERVATION_KINDS:
            continue
        raw = obs.get('value')
        val = raw if type(raw) is int else None
        if val is None and isinstance(raw, str):
            try:
                d = Decimal(raw.strip())
                if d.is_finite() and d == d.to_integral_value():
                    val = int(d)
            except InvalidOperation:
                val = None
        if val is not None and val > 0:
            candidates.append((val, obs.get('reference_date') or '', obs.get('document_id')))

    if not candidates:
        return {'status': 'missing', 'value': None, 'document_id': None, 'has_aggregate_totals': has_aggregate_totals}
    distinct_values = {item[0] for item in candidates}
    if len(distinct_values) > 1:
        return {'status': 'ambiguous', 'value': None, 'document_id': None, 'has_aggregate_totals': has_aggregate_totals}
    chosen = max(candidates, key=lambda item: item[1])
    return {'status': 'eligible', 'value': chosen[0], 'document_id': chosen[2], 'has_aggregate_totals': has_aggregate_totals}


def _eligible_market_reference(envelope, area_m2_raw):
    """P1-1: Reuse Market resolve_product_site and convert_indicative without adopting insufficient samples."""
    base = {'state': 'unavailable', 'suggested_krw': None, 'indicative_per_m2_krw': None, 'is_official_appraisal': False}
    try:
        sites = get_sites()
        if not sites:
            return base
        scenario_id = envelope['view']['request']['scenario']['scenario_id']
        site_key, _ = resolve_product_site(sites, envelope, scenario_id, allow_reference=True)
        housing = ((sites.get(site_key) or {}).get('indicators') or {}).get('resale_market', {}).get('exploratory_housing_prices') or {}
    except (SessionError, ValueError, KeyError, TypeError):
        return base

    basis = housing.get('indicative_basis') or {}
    if basis.get('state') != 'indicative_basis':
        return base
    per_m2 = (basis.get('distribution_krw_per_exclusive_m2') or {}).get('median')
    if type(per_m2) is not int:
        return base

    if area_m2_raw is None:
        return {'state': 'area_required', 'suggested_krw': None, 'indicative_per_m2_krw': per_m2, 'is_official_appraisal': False}

    area_text = str(area_m2_raw).strip()
    if not re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]{1,4})?', area_text):
        raise SessionError('invalid_redevelopment_simulation_input', 422)
    area = Decimal(area_text)
    if not 10 <= area <= 500:
        raise SessionError('invalid_redevelopment_simulation_input', 422)

    converted = convert_indicative(basis, area, hypothetical=True)
    median_krw = (converted.get('price_distribution_krw') or {}).get('median')
    if converted.get('state') != 'hypothetical_scenario' or type(median_krw) is not int:
        return base
    return {'state': 'eligible', 'suggested_krw': median_krw, 'indicative_per_m2_krw': per_m2, 'is_official_appraisal': False}


def _validate_assumptions(assumptions):
    if assumptions is None:
        return {}
    if not isinstance(assumptions, dict) or set(assumptions) - ALLOWED_ASSUMPTION_KEYS:
        raise SessionError('invalid_redevelopment_simulation_input', 422)
    if 'use_official_aggregate_valuation' in assumptions and type(assumptions['use_official_aggregate_valuation']) is not bool:
        raise SessionError('invalid_redevelopment_simulation_input', 422)
    if 'housing_type_member_units' in assumptions and assumptions['housing_type_member_units'] is not None:
        mapping = assumptions['housing_type_member_units']
        if not isinstance(mapping, dict) or any(not isinstance(k, str) or (v is not None and type(v) is not int) for k, v in mapping.items()):
            raise SessionError('invalid_redevelopment_simulation_input', 422)
    return assumptions


def run_simulation(envelope, assumptions=None):
    """Build session-bound context, validate dependencies, and execute F10 calculation."""
    assumptions = _validate_assumptions(assumptions)
    view = envelope['view']
    req = view['request']
    plan, scenario, result = req['plan'], req['scenario'], view.get('result') or {}
    binding = {
        'session_id': envelope['session_id'], 'event_version': envelope['event_version'],
        'site_id': view['mapping']['site_id'], 'site_version': view['mapping']['site_version'],
        'source_snapshot': view['snapshot_id'], 'plan_id': plan['plan_id'], 'plan_version': plan['version'],
        'scenario_id': scenario['scenario_id'], 'scenario_version': scenario['version'],
        'calculation_state': view['calculation_state'],
        'finance_input_hash': (result.get('binding') or {}).get('input_hash'),
    }

    fin_status, fin_values, fin_note = _extract_finance(view)
    type_prices = _housing_type_prices(req)
    official_val = _eligible_official_valuation(view)
    market_ref = _eligible_market_reference(envelope, assumptions.get('existing_reference_area_m2'))

    if fin_status in ('source_error', 'source_stale', 'stale', 'calculating', 'error'):
        return {
            'contract_version': CONTRACT_VERSION, 'status': fin_status, 'binding': binding,
            'finance_status': fin_status, 'finance_values': {}, 'housing_type_prices': type_prices,
            'official_valuation': official_val, 'market_reference': market_ref,
            'provenance': None, 'simulation': None, 'note': fin_note,
        }

    ratio_val = assumptions['member_sale_price_ratio_pct'] if 'member_sale_price_ratio_pct' in assumptions else str(DEFAULT_MEMBER_SALE_PRICE_RATIO_PCT)
    ratio_prov = 'user_assumption' if ratio_val is not None else 'unknown'

    def resolve_fin(key):
        if fin_values.get(key) is not None:
            return fin_values[key], 'derived_finance'
        if assumptions.get(key) is not None:
            return assumptions[key], 'user_assumption'
        return None, 'unknown'

    gs_rev, gs_prov = resolve_fin('general_sale_revenue_krw')
    con_cost, con_prov = resolve_fin('direct_construction_cost_krw')
    fin_cost, fin_prov = resolve_fin('financing_cost_krw')
    other_rev = assumptions.get('other_revenue_krw')
    other_costs = assumptions.get('other_project_costs_krw')

    use_official = assumptions.get('use_official_aggregate_valuation', True)
    if use_official and official_val['status'] == 'eligible':
        agg_val, agg_prov = official_val['value'], 'official_evidence'
    elif assumptions.get('aggregate_prior_asset_valuation_krw') is not None:
        agg_val, agg_prov = assumptions['aggregate_prior_asset_valuation_krw'], 'user_assumption'
    else:
        agg_val, agg_prov = None, 'unknown'

    if 'individual_prior_asset_valuation_krw' in assumptions:
        indiv_val = assumptions['individual_prior_asset_valuation_krw']
        indiv_prov = 'user_assumption' if indiv_val is not None else 'unknown'
    elif market_ref['state'] == 'eligible':
        indiv_val, indiv_prov = market_ref['suggested_krw'], 'market_reference'
    else:
        indiv_val, indiv_prov = None, 'unknown'

    allocs = plan.get('allocations') or {}
    c1_member_incl = allocs.get('member_including_reserved')
    reserved_units = assumptions.get('reserved_units')
    confirmed_units = assumptions.get('confirmed_member_units')
    member_prov = 'user_assumption' if confirmed_units is not None else (
        'derived_c1' if c1_member_incl is not None and reserved_units is not None else 'unknown'
    )

    type_map = assumptions.get('housing_type_member_units') or {}
    housing_allocs = [{'type_id': tid, 'general_sale_price_krw': type_prices.get(tid), 'member_units': u}
                      for tid, u in type_map.items()] if type_map else None

    selected_type = assumptions.get('selected_housing_type')
    rep_price = assumptions.get('representative_general_sale_price_krw')
    rep_prov = 'user_assumption' if rep_price is not None else 'unknown'
    if rep_price is None and selected_type and type_prices.get(selected_type) is not None:
        rep_price, rep_prov = type_prices[selected_type], 'derived_c1'
    elif rep_price is None and not type_map and len(type_prices) == 1:
        only_tid, only_price = next(iter(type_prices.items()))
        if only_price is not None:
            selected_type, rep_price, rep_prov = only_tid, only_price, 'derived_c1'

    try:
        sim = simulate_contribution({
            'member_sale_price_ratio_pct': ratio_val,
            'housing_type_allocations': housing_allocs,
            'selected_housing_type': selected_type,
            'representative_general_sale_price_krw': rep_price,
            'confirmed_member_units': confirmed_units,
            'reserved_units': reserved_units,
            'c1_member_including_reserved_units': c1_member_incl,
            'rental_units': allocs.get('rental'),
            'general_sale_revenue_krw': gs_rev,
            'other_revenue_krw': other_rev,
            'direct_construction_cost_krw': con_cost,
            'financing_cost_krw': fin_cost,
            'other_project_costs_krw': other_costs,
            'aggregate_prior_asset_valuation_krw': agg_val,
            'individual_prior_asset_valuation_krw': indiv_val,
        })
    except SimulationInputError as exc:
        raise SessionError(str(exc), 422) from None

    provenance = {
        'member_sale_price_ratio_pct': {'value': str(ratio_val) if ratio_val is not None else None, 'source_kind': ratio_prov},
        'confirmed_member_units': {'value': sim['units']['total_confirmed_member_units'], 'source_kind': member_prov},
        'reserved_units': {'value': sim['units']['reserved_units'], 'source_kind': 'user_assumption' if reserved_units is not None else ('derived_c1' if sim['units']['reserved_units'] is not None else 'unknown')},
        'representative_general_sale_price_krw': {'value': rep_price, 'source_kind': rep_prov},
        'general_sale_revenue_krw': {'value': gs_rev, 'source_kind': gs_prov},
        'other_revenue_krw': {'value': other_rev, 'source_kind': 'user_assumption' if other_rev is not None else 'unknown'},
        'direct_construction_cost_krw': {'value': con_cost, 'source_kind': con_prov},
        'financing_cost_krw': {'value': fin_cost, 'source_kind': fin_prov},
        'other_project_costs_krw': {'value': other_costs, 'source_kind': 'user_assumption' if other_costs is not None else 'unknown'},
        'aggregate_prior_asset_valuation_krw': {'value': agg_val, 'source_kind': agg_prov},
        'individual_prior_asset_valuation_krw': {'value': indiv_val, 'source_kind': indiv_prov},
    }

    return {
        'contract_version': CONTRACT_VERSION, 'status': sim['status'], 'binding': binding,
        'finance_status': fin_status, 'finance_values': fin_values, 'housing_type_prices': type_prices,
        'official_valuation': official_val, 'market_reference': market_ref,
        'provenance': provenance, 'simulation': sim, 'note': fin_note,
    }
