"""Deterministic F10 Estimated Rights Value and Member Contribution simulator."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

CONTRACT_VERSION = 'redevelopment-contribution-simulation-1'
DEFAULT_MEMBER_SALE_PRICE_RATIO_PCT = Decimal('80')
MAX_RATIO_PCT = Decimal('500')

DISCLAIMERS = (
    '가정 기반 추정 시뮬레이션 결과이며 실제 개별 소유권·법적 확정 분담금을 산정하지 않습니다.',
    '초기 조합원 분양가 비율(80%)은 편집 가능한 시뮬레이션 가정이며 실증된 시장 평균값이 아닙니다.',
    '시장 실거래 참고 가격은 공식 종전자산 감정평가액이 아니며, 조합 전체 종전자산 평가총액을 개별 조합원에 직접 적용하지 않습니다.',
)


class SimulationInputError(ValueError):
    """Raised when simulation inputs are malformed or violate plan unit conservation."""


def _round_krw(value: Decimal) -> int:
    return int(value.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def _nonneg_int(value, field: str, *, allow_non_positive: bool = False):
    if value is None:
        return None
    if type(value) is not int:
        raise SimulationInputError(f'invalid_integer:{field}')
    if not allow_non_positive and value < 0:
        raise SimulationInputError(f'negative_not_allowed:{field}')
    return value


def _ratio_pct(value):
    if value is None:
        return None
    if isinstance(value, (bool, float)) or not isinstance(value, (int, str, Decimal)):
        raise SimulationInputError('invalid_decimal:member_sale_price_ratio_pct')
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise SimulationInputError('invalid_decimal:member_sale_price_ratio_pct') from exc
    if not parsed.is_finite() or parsed < 0 or parsed > MAX_RATIO_PCT:
        raise SimulationInputError('out_of_range:member_sale_price_ratio_pct')
    return parsed


def _parse_housing_rows(rows):
    if rows is None:
        return None
    if not isinstance(rows, list):
        raise SimulationInputError('invalid_housing_type_allocations')
    seen, parsed = set(), []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('type_id'), str) or not row['type_id'].strip():
            raise SimulationInputError('invalid_housing_type_row')
        tid = row['type_id']
        if tid in seen:
            raise SimulationInputError('duplicate_housing_type_id')
        seen.add(tid)
        parsed.append({
            'type_id': tid,
            'general_sale_price_krw': _nonneg_int(row.get('general_sale_price_krw'), f'housing_type.{tid}.price'),
            'member_units': _nonneg_int(row.get('member_units'), f'housing_type.{tid}.member_units'),
        })
    return parsed


def _uncalculable(reason, missing_inputs, pricing_mode, units):
    return {
        'contract_version': CONTRACT_VERSION, 'status': 'uncalculable', 'reason': reason,
        'missing_inputs': missing_inputs, 'pricing_mode': pricing_mode, 'units': units,
        'housing_type_breakdown': None, 'outputs': None, 'disclaimers': list(DISCLAIMERS),
    }


def simulate_contribution(payload: dict) -> dict:
    """Compute estimated proportional rate, rights value, and member contribution deterministically."""
    if not isinstance(payload, dict):
        raise SimulationInputError('payload_must_be_dict')

    ratio_pct = _ratio_pct(payload.get('member_sale_price_ratio_pct'))
    housing_rows = _parse_housing_rows(payload.get('housing_type_allocations'))
    selected_type = payload.get('selected_housing_type')
    if selected_type is not None and (not isinstance(selected_type, str) or not selected_type.strip()):
        raise SimulationInputError('invalid_selected_housing_type')

    rep_price = _nonneg_int(payload.get('representative_general_sale_price_krw'), 'representative_general_sale_price_krw')
    confirmed_units = _nonneg_int(payload.get('confirmed_member_units'), 'confirmed_member_units')
    reserved_units = _nonneg_int(payload.get('reserved_units'), 'reserved_units')
    c1_member_total = _nonneg_int(payload.get('c1_member_including_reserved_units'), 'c1_member_including_reserved_units')
    rental_units = _nonneg_int(payload.get('rental_units'), 'rental_units')

    gs_rev = _nonneg_int(payload.get('general_sale_revenue_krw'), 'general_sale_revenue_krw')
    other_rev = _nonneg_int(payload.get('other_revenue_krw'), 'other_revenue_krw')
    con_cost = _nonneg_int(payload.get('direct_construction_cost_krw'), 'direct_construction_cost_krw')
    fin_cost = _nonneg_int(payload.get('financing_cost_krw'), 'financing_cost_krw')
    other_costs = _nonneg_int(payload.get('other_project_costs_krw'), 'other_project_costs_krw')
    agg_val = _nonneg_int(payload.get('aggregate_prior_asset_valuation_krw'), 'aggregate_prior_asset_valuation_krw', allow_non_positive=True)
    indiv_val = _nonneg_int(payload.get('individual_prior_asset_valuation_krw'), 'individual_prior_asset_valuation_krw')

    # P1-3: Enforce C1 member allocation conservation when C1 total is known.
    if c1_member_total is not None:
        if reserved_units is not None and reserved_units > c1_member_total:
            raise SimulationInputError('reserved_units_exceed_c1_allocation')
        if confirmed_units is not None and confirmed_units > c1_member_total:
            raise SimulationInputError('member_units_exceed_c1_allocation')
        if reserved_units is not None and confirmed_units is None:
            confirmed_units = c1_member_total - reserved_units
        elif confirmed_units is not None and reserved_units is None:
            reserved_units = c1_member_total - confirmed_units
        elif confirmed_units is not None and reserved_units is not None and confirmed_units + reserved_units != c1_member_total:
            raise SimulationInputError('member_allocation_conservation_mismatch')

    use_type_mode = bool(housing_rows and any(row['member_units'] is not None for row in housing_rows))
    pricing_mode = 'by_housing_type' if use_type_mode else 'representative_price'
    missing = ['member_sale_price_ratio_pct'] if ratio_pct is None else []

    selected_row = None
    if use_type_mode:
        if any(row['member_units'] is None for row in housing_rows):
            missing.append('housing_type_member_units')
        else:
            row_sum = sum(row['member_units'] for row in housing_rows)
            if confirmed_units is not None and row_sum != confirmed_units:
                raise SimulationInputError('member_type_units_mismatch_confirmed_units')
            if c1_member_total is not None:
                expected = c1_member_total - (reserved_units or 0)
                if row_sum != expected:
                    raise SimulationInputError('member_allocation_conservation_mismatch')
            confirmed_units = row_sum
        if any(row['general_sale_price_krw'] is None for row in housing_rows if (row['member_units'] or 0) > 0):
            missing.append('housing_type_general_sale_price_krw')
        if selected_type is not None:
            selected_row = next((r for r in housing_rows if r['type_id'] == selected_type), None)
            if selected_row is None:
                raise SimulationInputError('unknown_selected_housing_type')
        elif len(housing_rows) == 1:
            selected_row = housing_rows[0]
        if selected_row is None and rep_price is None:
            missing.append('selected_housing_type')
        elif selected_row is not None and selected_row['general_sale_price_krw'] is None and rep_price is None:
            missing.append('selected_housing_type_general_sale_price_krw')
    else:
        if confirmed_units is None:
            missing.append('confirmed_member_units')
        if rep_price is None:
            missing.append('representative_general_sale_price_krw')

    for name, val in (
        ('general_sale_revenue_krw', gs_rev), ('other_revenue_krw', other_rev),
        ('direct_construction_cost_krw', con_cost), ('financing_cost_krw', fin_cost),
        ('other_project_costs_krw', other_costs),
        ('aggregate_prior_asset_valuation_krw', agg_val), ('individual_prior_asset_valuation_krw', indiv_val),
    ):
        if val is None:
            missing.append(name)

    units_summary = {
        'total_confirmed_member_units': confirmed_units,
        'reserved_units': reserved_units,
        'c1_member_including_reserved_units': c1_member_total,
        'rental_units_excluded': rental_units,
    }
    if agg_val is not None and agg_val <= 0:
        return _uncalculable('non_positive_aggregate_prior_asset_valuation', missing, pricing_mode, units_summary)
    if missing:
        return _uncalculable('missing_required_inputs', missing, pricing_mode, units_summary)

    with localcontext() as ctx:
        ctx.prec = 80
        factor = ratio_pct / Decimal('100')
        breakdown = None
        if use_type_mode:
            breakdown, member_rev, selected_member_price = [], 0, None
            for row in housing_rows:
                p = row['general_sale_price_krw']
                m_price = _round_krw(Decimal(p) * factor) if p is not None else None
                r_rev = row['member_units'] * m_price if m_price is not None else 0
                member_rev += r_rev
                breakdown.append({'type_id': row['type_id'], 'member_units': row['member_units'],
                                  'general_sale_price_krw': p, 'member_sale_price_krw': m_price,
                                  'member_sale_revenue_krw': r_rev if m_price is not None else None})
                if selected_row is not None and row['type_id'] == selected_row['type_id']:
                    selected_member_price = m_price
            member_price = selected_member_price if selected_member_price is not None else _round_krw(Decimal(rep_price) * factor)
        else:
            member_price = _round_krw(Decimal(rep_price) * factor)
            member_rev = confirmed_units * member_price

        total_rev = gs_rev + member_rev + other_rev
        total_cost = con_cost + fin_cost + other_costs
        net_balance = total_rev - total_cost
        exact_rate = Decimal(net_balance) / Decimal(agg_val) * Decimal('100')
        display_rate = exact_rate.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        rights_value = _round_krw(Decimal(indiv_val) * exact_rate / Decimal('100'))
        contribution = member_price - rights_value

    return {
        'contract_version': CONTRACT_VERSION, 'status': 'calculated', 'reason': None, 'missing_inputs': [],
        'pricing_mode': pricing_mode, 'units': units_summary, 'housing_type_breakdown': breakdown,
        'outputs': {
            'association_member_sale_price_krw': member_price,
            'association_member_sale_revenue_krw': member_rev,
            'estimated_total_revenue_krw': total_rev,
            'estimated_total_project_cost_krw': total_cost,
            'net_project_balance_krw': net_balance,
            'estimated_proportional_rate_pct': format(display_rate, 'f'),
            'estimated_proportional_rate_exact_pct': format(exact_rate.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP), 'f'),
            'estimated_rights_value_krw': rights_value,
            'estimated_member_contribution_krw': contribution,
            'is_project_shortfall': exact_rate < 0,
            'proportional_rate_direction': 'shortfall' if exact_rate < 0 else ('zero' if exact_rate == 0 else 'surplus'),
            'contribution_direction': 'refund_direction' if contribution < 0 else ('zero' if contribution == 0 else 'additional_payment'),
        },
        'disclaimers': list(DISCLAIMERS),
    }
