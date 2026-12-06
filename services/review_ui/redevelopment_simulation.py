"""Session-bound adapter for F10 Estimated Rights Value and Contribution Simulation."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import reduce

from domain.redevelopment import (
    CONTRACT_VERSION,
    DEFAULT_MEMBER_SALE_PRICE_RATIO_PCT,
    SimulationInputError,
    simulate_contribution,
)
from services.x1_consumer.sessions import SessionError

DENIED_RIGHTS = frozenset({'restricted', 'denied', 'revoked', 'expired', 'internal_only'})
SOURCE_ERRORS = frozenset({'auth_error', 'timeout', 'malformed_response', 'source_failure'})
ALLOWED_ASSUMPTION_KEYS = frozenset({
    'member_sale_price_ratio_pct',
    'selected_housing_type',
    'representative_general_sale_price_krw',
    'confirmed_member_units',
    'reserved_units',
    'housing_type_member_units',
    'individual_prior_asset_valuation_krw',
    'aggregate_prior_asset_valuation_krw',
    'use_official_aggregate_valuation',
    'other_revenue_krw',
    'other_project_costs_krw',
    'general_sale_revenue_krw',
    'direct_construction_cost_krw',
    'financing_cost_krw',
})


def _round_krw(value: Decimal) -> int:
    return int(value.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def _can_read_official_evidence(view) -> bool:
    source = view.get('source') or {}
    project = source.get('project_review')
    if not project or project.get('identity_conflict'):
        return False
    if source.get('usage_rights') in DENIED_RIGHTS:
        return False
    site_id = (view.get('mapping') or {}).get('site_id')
    for record in source.get('records') or ():
        if record.get('site_id') == site_id and record.get('usage_rights') in DENIED_RIGHTS:
            return False
    return True


def _binding_matches_request(result, request) -> bool:
    binding = (result or {}).get('binding')
    if not isinstance(binding, dict):
        return False
    plan = request['plan']
    scenario = request['scenario']
    return (
        binding.get('contract_version') == request.get('contract_version')
        and binding.get('model_version') == request.get('model_version')
        and binding.get('site_id') == plan.get('site_id')
        and binding.get('plan_id') == plan.get('plan_id')
        and binding.get('plan_version') == plan.get('version')
        and binding.get('source_version') == plan.get('source_version')
        and binding.get('scenario_id') == scenario.get('scenario_id')
        and binding.get('scenario_version') == scenario.get('version')
    )


def _extract_finance(view):
    source_state = view.get('source_state')
    freshness = view.get('freshness') or {}
    if source_state in SOURCE_ERRORS:
        return {'status': 'source_error', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': '원천 조회 장애로 재무 결과를 사용할 수 없습니다.'}
    if source_state in ('stale', 'version_changed') or freshness.get('retrieval') == 'stale':
        return {'status': 'source_stale', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': '원천 판본이 변경되어 재무 결과를 표시 보류합니다.'}

    calc_state = view.get('calculation_state')
    result = view.get('result')
    req_seq = view.get('request_sequence', 0)

    if calc_state == 'calculating':
        return {'status': 'calculating', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': '재무 계산이 진행 중입니다.'}
    if calc_state == 'error':
        return {'status': 'error', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': '재무 계산 오류가 발생해 결과를 사용할 수 없습니다.'}

    if result is not None and (result.get('status') == 'stale' or not _binding_matches_request(result, view['request'])):
        return {'status': 'stale', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': 'Plan·Scenario 변경으로 직전 계산 결과가 만료되었습니다. 재산정 후 시뮬레이션하세요.'}

    if calc_state == 'stale':
        if req_seq > 0:
            return {'status': 'stale', 'general_sale_revenue_krw': None,
                    'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                    'note': '입력이 변경되어 재산정이 필요합니다. 재산정 후 시뮬레이션하세요.'}
        return {'status': 'uncalculated', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': '아직 재무 계산이 실행되지 않았습니다.'}

    if not result:
        return {'status': 'uncalculated', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': '아직 재무 계산이 실행되지 않았습니다.'}

    if result.get('status') == 'calculated':
        if (view.get('finance_safety') or {}).get('support') != 'limited':
            return {'status': 'blocked', 'general_sale_revenue_krw': None,
                    'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                    'note': '현재 금융 구조는 지원 범위 밖입니다.'}
        econ = result.get('economics') or {}
        return {
            'status': 'calculated',
            'general_sale_revenue_krw': econ.get('revenue'),
            'direct_construction_cost_krw': econ.get('cost_before_finance'),
            'financing_cost_krw': econ.get('finance_cost'),
            'note': '현재 유효 Run(dev1-financial-2.0) 계산 결과에서 자동 연동됨',
        }

    # blocked_missing_inputs: reuse non-semantic partial lines/scoped metrics only when clean.
    if result.get('semantic_reason'):
        return {'status': 'blocked', 'general_sale_revenue_krw': None,
                'direct_construction_cost_krw': None, 'financing_cost_krw': None,
                'note': '금융 의미 확인이 완료되지 않아 부분 재무 값을 사용할 수 없습니다.'}

    lines = {row.get('id'): row for row in (result.get('lines') or ()) if isinstance(row, dict)}
    scoped = result.get('scoped_metrics') or {}
    gs = (lines.get('general_sale') or {}).get('economic_total')
    con = (lines.get('construction') or {}).get('economic_total')
    fin = scoped.get('finance_cost')
    return {
        'status': 'blocked_missing_inputs',
        'general_sale_revenue_krw': gs if type(gs) is int else None,
        'direct_construction_cost_krw': con if type(con) is int else None,
        'financing_cost_krw': fin if type(fin) is int else None,
        'note': '부분 산정 결과에서 확인된 항목만 연동됨; 미산정 항목은 재산정 또는 가정 입력 필요',
    }


def _extract_c1(view):
    request = view['request']
    plan = request['plan']
    scenario = request['scenario']
    allocations = plan.get('allocations') or {}
    products = plan.get('products') or []
    price_rows = scenario.get('price_rows') or []

    rows_by_type = {}
    for row in price_rows:
        if isinstance(row, dict) and isinstance(row.get('type_id'), str):
            rows_by_type.setdefault(row['type_id'], []).append(row)

    housing_types = []
    for prod in products:
        if not isinstance(prod, dict) or not isinstance(prod.get('type_id'), str):
            continue
        type_id = prod['type_id']
        matching = rows_by_type.get(type_id, [])
        avg_price = None
        price_basis = 'unavailable'
        if matching:
            if len(matching) == 1 and type(matching[0].get('price_krw')) is int:
                avg_price = matching[0]['price_krw']
                price_basis = 'scenario_price_row'
            elif all(type(r.get('price_krw')) is int and type(r.get('units')) is int for r in matching):
                total_u = sum(r['units'] for r in matching)
                if total_u > 0:
                    total_amt = sum(r['units'] * r['price_krw'] for r in matching)
                    avg_price = _round_krw(Decimal(total_amt) / Decimal(total_u))
                    price_basis = 'scenario_weighted_average'
        housing_types.append({
            'type_id': type_id,
            'permit_type_id': prod.get('permit_type_id'),
            'general_sale_units': prod.get('units'),
            'private_m2': prod.get('private_m2'),
            'supply_m2': prod.get('supply_m2'),
            'general_sale_price_krw': avg_price,
            'price_basis': price_basis,
        })

    general_sale_units = allocations.get('general_sale')
    if general_sale_units is None and products and all(type(p.get('units')) is int for p in products):
        general_sale_units = sum(p['units'] for p in products)

    return {
        'total_units': plan.get('total_units'),
        'general_sale_units': general_sale_units,
        'member_including_reserved_units': allocations.get('member_including_reserved'),
        'rental_units': allocations.get('rental'),
        'housing_types': housing_types,
        'housing_type_member_allocations_available': False,
        'note': 'C1 개발계획 물량 연동(임대세대는 일반분양·조합원 분양에서 제외)',
    }


def _parse_int_observation(value):
    if type(value) is int:
        return value
    if isinstance(value, str):
        try:
            d = Decimal(value.strip())
            if d.is_finite() and d == d.to_integral_value():
                return int(d)
        except InvalidOperation:
            return None
    return None


def _extract_official_evidence(view):
    if not _can_read_official_evidence(view):
        return {
            'available': False,
            'pre_development_valuation': None,
            'association_revenue': None,
            'association_expenditure': None,
            'official_proportional_rate': None,
        }
    observations = (view['source'].get('project_review') or {}).get('observations') or []

    def first_obs(field_name):
        for obs in observations:
            if obs.get('field') == field_name:
                return obs
        return None

    pre_obs = first_obs('pre_development_valuation')
    rev_obs = first_obs('association_revenue')
    exp_obs = first_obs('association_expenditure')
    rate_obs = first_obs('official_proportional_rate')

    def pack(obs, *, numeric=True, scope_note=None):
        if not obs:
            return None
        val = _parse_int_observation(obs.get('value')) if numeric else obs.get('value')
        return {
            'value': val,
            'raw_value': obs.get('value'),
            'unit': obs.get('unit'),
            'document_id': obs.get('document_id'),
            'reference_date': obs.get('reference_date'),
            'scope': obs.get('scope'),
            'kind': obs.get('kind'),
            'limitation': obs.get('limitation_detail') or obs.get('limitation'),
            'scope_note': scope_note,
        }

    pre_packed = pack(pre_obs)
    rev_packed = pack(
        rev_obs,
        scope_note='공식 조합 수입 총액은 일반·조합원 분양 등을 포괄하므로 중복 계상을 막기 위해 기타 수입에 자동 합산하지 않습니다.',
    )
    if rev_packed is not None:
        rev_packed['scope_compatible_as_other_revenue'] = False
    exp_packed = pack(
        exp_obs,
        scope_note='공식 조합 사업비 총액은 공사비·금융비를 포괄하므로 중복 계상을 막기 위해 기타 사업비에 자동 합산하지 않습니다.',
    )
    if exp_packed is not None:
        exp_packed['scope_compatible_as_other_costs'] = False
    rate_packed = pack(rate_obs, numeric=False)

    return {
        'available': any(x is not None for x in (pre_packed, rev_packed, exp_packed, rate_packed)),
        'pre_development_valuation': pre_packed,
        'association_revenue': rev_packed,
        'association_expenditure': exp_packed,
        'official_proportional_rate': rate_packed,
    }


def _extract_market_reference(envelope, c1_info):
    unavailable = {
        'state': 'unavailable',
        'models': [],
        'indicative_per_m2_krw': None,
        'suggested_individual_prior_asset_valuation_krw': None,
        'suggested_basis': None,
        'is_official_appraisal': False,
        'note': '연결된 기존 주택 실거래 참고 스냅샷이 없습니다. 개별 종전자산 추정액을 직접 입력하세요.',
    }
    try:
        from services.market_intelligence.http import resolve_product_site
        from services.market_intelligence.repository import get_sites

        sites = get_sites()
        if not sites:
            return unavailable
        scenario_id = envelope['view']['request']['scenario']['scenario_id']
        site_key, _ = resolve_product_site(sites, envelope, scenario_id, allow_reference=True)
        entry = sites.get(site_key) or {}
    except (SessionError, ValueError, KeyError, TypeError, ImportError):
        return unavailable

    resale = (entry.get('indicators') or {}).get('resale_market') or {}
    housing = resale.get('exploratory_housing_prices') or {}
    raw_models = housing.get('models') or {}
    models = []
    for model_key, model_data in raw_models.items():
        primary = ((model_data or {}).get('comparisons') or {}).get('primary') or {}
        norm_med = (primary.get('normalized_price_distribution_krw') or {}).get('median')
        obs_med = (primary.get('observed_transaction_price_krw') or {}).get('median')
        weighted_med = primary.get('distance_area_age_recency_weighted_median_krw')
        ref_price = norm_med if type(norm_med) is int else (obs_med if type(obs_med) is int else None)
        if ref_price is None and type(weighted_med) is int:
            ref_price = weighted_med
        models.append({
            'house_type': model_key,
            'target_exclusive_m2': model_data.get('target_exclusive_m2'),
            'median_krw': ref_price,
            'transaction_count': primary.get('transaction_count'),
            'complex_count': primary.get('complex_count'),
            'observation_start': primary.get('observation_start'),
            'observation_end': primary.get('observation_end'),
        })

    basis = housing.get('indicative_basis') or {}
    per_m2 = (basis.get('distribution_krw_per_exclusive_m2') or {}).get('median')
    if type(per_m2) is not int:
        per_m2 = None

    suggested = None
    suggested_basis = None
    for m in models:
        if m['median_krw'] is not None:
            suggested = m['median_krw']
            suggested_basis = f"주변 기존 아파트 실거래 중위 참고가격 ({m['house_type']})"
            break
    if suggested is None and per_m2 is not None:
        first_area = next(
            (ht.get('private_m2') for ht in c1_info['housing_types'] if ht.get('private_m2') is not None),
            None,
        )
        if first_area is not None:
            try:
                suggested = _round_krw(Decimal(per_m2) * Decimal(str(first_area)))
                suggested_basis = f'자치구 ㎡당 기존 주택 실거래 중위 참고가격 × 전용 {first_area}㎡'
            except InvalidOperation:
                suggested = None

    if not models and suggested is None and per_m2 is None:
        return unavailable

    return {
        'state': 'available',
        'site_key': site_key,
        'models': models,
        'indicative_per_m2_krw': per_m2,
        'suggested_individual_prior_asset_valuation_krw': suggested,
        'suggested_basis': suggested_basis,
        'is_official_appraisal': False,
        'note': '기존 주택 실거래 참고가격(편집 가능 가정)이며 공식 종전자산 감정평가액이 아닙니다.',
    }


def _session_binding(envelope):
    view = envelope['view']
    request = view['request']
    plan = request['plan']
    scenario = request['scenario']
    result = view.get('result') or {}
    return {
        'session_id': envelope['session_id'],
        'event_version': envelope['event_version'],
        'site_id': view['mapping']['site_id'],
        'site_version': view['mapping']['site_version'],
        'source_snapshot': view['snapshot_id'],
        'plan_id': plan['plan_id'],
        'plan_version': plan['version'],
        'scenario_id': scenario['scenario_id'],
        'scenario_version': scenario['version'],
        'calculation_state': view['calculation_state'],
        'finance_input_hash': (result.get('binding') or {}).get('input_hash'),
    }


def validate_assumptions_payload(assumptions):
    if assumptions is None:
        return {}
    if not isinstance(assumptions, dict):
        raise SessionError('invalid_redevelopment_simulation_input', 422)
    unknown = set(assumptions) - ALLOWED_ASSUMPTION_KEYS
    if unknown:
        raise SessionError('invalid_redevelopment_simulation_input', 422)
    if 'use_official_aggregate_valuation' in assumptions and type(assumptions['use_official_aggregate_valuation']) is not bool:
        raise SessionError('invalid_redevelopment_simulation_input', 422)
    if 'housing_type_member_units' in assumptions and assumptions['housing_type_member_units'] is not None:
        mapping = assumptions['housing_type_member_units']
        if not isinstance(mapping, dict) or any(
            not isinstance(k, str) or (v is not None and type(v) is not int)
            for k, v in mapping.items()
        ):
            raise SessionError('invalid_redevelopment_simulation_input', 422)
    return assumptions


def run_simulation(envelope, assumptions=None):
    """Build session-bound context, merge assumptions safely, and execute F10 calculation."""
    assumptions = validate_assumptions_payload(assumptions)
    binding = _session_binding(envelope)
    c1_info = _extract_c1(envelope['view'])
    finance_info = _extract_finance(envelope['view'])
    official_info = _extract_official_evidence(envelope['view'])
    market_info = _extract_market_reference(envelope, c1_info)

    # Invalidate / block simulation when source or Finance binding is stale or in error.
    fin_status = finance_info['status']
    if fin_status in ('source_error', 'source_stale', 'stale', 'calculating', 'error'):
        return {
            'contract_version': CONTRACT_VERSION,
            'status': fin_status,
            'binding': binding,
            'c1': c1_info,
            'finance': finance_info,
            'official_evidence': official_info,
            'market_reference': market_info,
            'provenance': None,
            'simulation': None,
            'note': finance_info['note'],
        }

    # 1. Member sale price ratio (%) — default 80% is an explicit editable assumption, not empirical average.
    if 'member_sale_price_ratio_pct' in assumptions:
        ratio_val = assumptions['member_sale_price_ratio_pct']
        ratio_prov = 'user_assumption' if ratio_val is not None else 'unknown'
        ratio_note = '사용자 편집 가정 비율'
    else:
        ratio_val = str(DEFAULT_MEMBER_SALE_PRICE_RATIO_PCT)
        ratio_prov = 'user_assumption'
        ratio_note = '초기 가정(80%) · 편집 가능하며 시장 평균 실증값이 아님'

    # 2. General-sale revenue, direct construction cost, financing cost (Finance one-way dependency).
    def resolve_finance_item(fin_key, assump_key, label):
        fin_val = finance_info[fin_key]
        if fin_val is not None:
            return fin_val, 'derived_finance', f'{label} (Finance 결과 자동 연동)'
        if assump_key in assumptions and assumptions[assump_key] is not None:
            return assumptions[assump_key], 'user_assumption', f'{label} (Finance 미산정으로 사용자 가정 입력)'
        return None, 'unknown', f'{label} 미확인 (Finance 산정 또는 가정 입력 필요)'

    gs_rev, gs_rev_prov, gs_rev_note = resolve_finance_item('general_sale_revenue_krw', 'general_sale_revenue_krw', '일반분양 수입')
    con_cost, con_cost_prov, con_cost_note = resolve_finance_item('direct_construction_cost_krw', 'direct_construction_cost_krw', '직접공사비')
    fin_cost, fin_cost_prov, fin_cost_note = resolve_finance_item('financing_cost_krw', 'financing_cost_krw', '금융비용')

    # 3. Other revenue & other project costs (never silently default missing inputs to 0; avoid double-counting).
    other_rev = assumptions.get('other_revenue_krw')
    other_rev_prov = 'user_assumption' if other_rev is not None else 'unknown'
    other_costs = assumptions.get('other_project_costs_krw')
    other_costs_prov = 'user_assumption' if other_costs is not None else 'unknown'

    # 4. Aggregate prior asset valuation — prioritize official evidence for the same project.
    use_official_agg = assumptions.get('use_official_aggregate_valuation', True)
    official_pre = (official_info.get('pre_development_valuation') or {}).get('value')
    if use_official_agg and official_pre is not None:
        agg_val = official_pre
        agg_prov = 'official_evidence'
        agg_note = f"공식 근거 우선 적용 ({official_info['pre_development_valuation']['document_id']})"
    elif 'aggregate_prior_asset_valuation_krw' in assumptions and assumptions['aggregate_prior_asset_valuation_krw'] is not None:
        agg_val = assumptions['aggregate_prior_asset_valuation_krw']
        agg_prov = 'user_assumption'
        agg_note = '사용자 입력 종전자산 평가총액 가정'
    else:
        agg_val = None
        agg_prov = 'unknown'
        agg_note = '공식 종전자산 평가총액 미확인 · 사용자 가정 입력 필요'

    # 5. Individual prior asset valuation — never copy aggregate valuation; use Market reference if available.
    if 'individual_prior_asset_valuation_krw' in assumptions:
        indiv_val = assumptions['individual_prior_asset_valuation_krw']
        indiv_prov = 'user_assumption' if indiv_val is not None else 'unknown'
        indiv_note = '사용자 입력 개별 종전자산 추정액 (공식 감정평가액 아님)'
    elif market_info.get('suggested_individual_prior_asset_valuation_krw') is not None:
        indiv_val = market_info['suggested_individual_prior_asset_valuation_krw']
        indiv_prov = 'market_reference'
        indiv_note = f"{market_info['suggested_basis']} · 공식 감정평가액 아님"
    else:
        indiv_val = None
        indiv_prov = 'unknown'
        indiv_note = '개별 종전자산 추정액 미확인 · 직접 입력 필요'

    # 6. Member allocations & housing-type pricing (distinguish reserved units & rental units).
    c1_member_incl = c1_info['member_including_reserved_units']
    reserved_units = assumptions.get('reserved_units')
    if 'confirmed_member_units' in assumptions:
        confirmed_member_units = assumptions['confirmed_member_units']
        member_units_prov = 'user_assumption' if confirmed_member_units is not None else 'unknown'
    elif c1_member_incl is not None and reserved_units is not None:
        confirmed_member_units = c1_member_incl - reserved_units
        member_units_prov = 'derived_c1'
    else:
        confirmed_member_units = None
        member_units_prov = 'unknown'

    type_member_map = assumptions.get('housing_type_member_units') or {}
    housing_type_allocations = None
    if type_member_map:
        c1_price_by_type = {ht['type_id']: ht['general_sale_price_krw'] for ht in c1_info['housing_types']}
        housing_type_allocations = [
            {
                'type_id': type_id,
                'general_sale_price_krw': c1_price_by_type.get(type_id),
                'member_units': units,
            }
            for type_id, units in type_member_map.items()
        ]

    selected_housing_type = assumptions.get('selected_housing_type')
    rep_price = assumptions.get('representative_general_sale_price_krw')
    rep_price_prov = 'user_assumption' if rep_price is not None else 'unknown'
    if rep_price is None and selected_housing_type is not None:
        matched = next((ht for ht in c1_info['housing_types'] if ht['type_id'] == selected_housing_type), None)
        if matched and matched['general_sale_price_krw'] is not None:
            rep_price = matched['general_sale_price_krw']
            rep_price_prov = 'derived_c1'
    elif rep_price is None and not type_member_map and len(c1_info['housing_types']) == 1:
        only_ht = c1_info['housing_types'][0]
        if only_ht['general_sale_price_krw'] is not None:
            selected_housing_type = only_ht['type_id']
            rep_price = only_ht['general_sale_price_krw']
            rep_price_prov = 'derived_c1'

    try:
        simulation = simulate_contribution({
            'member_sale_price_ratio_pct': ratio_val,
            'housing_type_allocations': housing_type_allocations,
            'selected_housing_type': selected_housing_type,
            'representative_general_sale_price_krw': rep_price,
            'confirmed_member_units': confirmed_member_units,
            'reserved_units': reserved_units,
            'c1_member_including_reserved_units': c1_member_incl,
            'rental_units': c1_info['rental_units'],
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
        'member_sale_price_ratio_pct': {'value': str(ratio_val) if ratio_val is not None else None, 'source_kind': ratio_prov, 'note': ratio_note},
        'confirmed_member_units': {'value': simulation['units']['total_confirmed_member_units'], 'source_kind': member_units_prov},
        'reserved_units': {'value': reserved_units, 'source_kind': 'user_assumption' if reserved_units is not None else 'unknown'},
        'representative_general_sale_price_krw': {'value': rep_price, 'source_kind': rep_price_prov},
        'general_sale_revenue_krw': {'value': gs_rev, 'source_kind': gs_rev_prov, 'note': gs_rev_note},
        'other_revenue_krw': {'value': other_rev, 'source_kind': other_rev_prov},
        'direct_construction_cost_krw': {'value': con_cost, 'source_kind': con_cost_prov, 'note': con_cost_note},
        'financing_cost_krw': {'value': fin_cost, 'source_kind': fin_cost_prov, 'note': fin_cost_note},
        'other_project_costs_krw': {'value': other_costs, 'source_kind': other_costs_prov},
        'aggregate_prior_asset_valuation_krw': {'value': agg_val, 'source_kind': agg_prov, 'note': agg_note},
        'individual_prior_asset_valuation_krw': {'value': indiv_val, 'source_kind': indiv_prov, 'note': indiv_note},
    }

    return {
        'contract_version': CONTRACT_VERSION,
        'status': simulation['status'],
        'binding': binding,
        'c1': c1_info,
        'finance': finance_info,
        'official_evidence': official_info,
        'market_reference': market_info,
        'provenance': provenance,
        'simulation': simulation,
        'note': None,
    }
