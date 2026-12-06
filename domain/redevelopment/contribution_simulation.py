"""Deterministic assumption-based estimated rights value and member contribution simulator.

This module implements F10 (Estimated Rights Value and Contribution Simulation) within the
Redevelopment domain. It does not determine actual individual ownership rights or legally
established member contributions, and it never alters DEV1 Finance contracts or results.
"""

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
    """Raised when simulation inputs are malformed or violate plan unit consistency."""


def _round_krw(value: Decimal) -> int:
    return int(value.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def _nonneg_int(value, field: str, *, allow_non_positive_check: bool = False):
    if value is None:
        return None
    if type(value) is not int:
        raise SimulationInputError(f'invalid_integer:{field}')
    if not allow_non_positive_check and value < 0:
        raise SimulationInputError(f'negative_not_allowed:{field}')
    return value


def _ratio_pct(value, field: str = 'member_sale_price_ratio_pct'):
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float) or not isinstance(value, (int, str, Decimal)):
        raise SimulationInputError(f'invalid_decimal:{field}')
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise SimulationInputError(f'invalid_decimal:{field}') from exc
    if not parsed.is_finite() or parsed < 0 or parsed > MAX_RATIO_PCT:
        raise SimulationInputError(f'out_of_range:{field}')
    return parsed


def _validate_housing_type_rows(rows):
    if rows is None:
        return None
    if not isinstance(rows, list):
        raise SimulationInputError('invalid_housing_type_allocations')
    seen = set()
    normalized = []
    for row in rows:
        if not isinstance(row, dict):
            raise SimulationInputError('invalid_housing_type_row')
        type_id = row.get('type_id')
        if not isinstance(type_id, str) or not type_id.strip():
            raise SimulationInputError('invalid_housing_type_id')
        if type_id in seen:
            raise SimulationInputError('duplicate_housing_type_id')
        seen.add(type_id)
        price = _nonneg_int(row.get('general_sale_price_krw'), f'housing_type.{type_id}.general_sale_price_krw')
        units = _nonneg_int(row.get('member_units'), f'housing_type.{type_id}.member_units')
        normalized.append({
            'type_id': type_id,
            'general_sale_price_krw': price,
            'member_units': units,
        })
    return normalized


def simulate_contribution(payload: dict) -> dict:
    """Compute estimated proportional rate, rights value, and member contribution deterministically."""
    if not isinstance(payload, dict):
        raise SimulationInputError('payload_must_be_dict')

    ratio_pct = _ratio_pct(payload.get('member_sale_price_ratio_pct'))
    housing_rows = _validate_housing_type_rows(payload.get('housing_type_allocations'))
    selected_housing_type = payload.get('selected_housing_type')
    if selected_housing_type is not None and (not isinstance(selected_housing_type, str) or not selected_housing_type.strip()):
        raise SimulationInputError('invalid_selected_housing_type')

    representative_price = _nonneg_int(
        payload.get('representative_general_sale_price_krw'),
        'representative_general_sale_price_krw',
    )
    confirmed_member_units = _nonneg_int(payload.get('confirmed_member_units'), 'confirmed_member_units')
    reserved_units = _nonneg_int(payload.get('reserved_units'), 'reserved_units')
    c1_member_including_reserved = _nonneg_int(
        payload.get('c1_member_including_reserved_units'),
        'c1_member_including_reserved_units',
    )
    rental_units = _nonneg_int(payload.get('rental_units'), 'rental_units')

    general_sale_revenue = _nonneg_int(payload.get('general_sale_revenue_krw'), 'general_sale_revenue_krw')
    other_revenue = _nonneg_int(payload.get('other_revenue_krw'), 'other_revenue_krw')
    direct_construction_cost = _nonneg_int(payload.get('direct_construction_cost_krw'), 'direct_construction_cost_krw')
    financing_cost = _nonneg_int(payload.get('financing_cost_krw'), 'financing_cost_krw')
    other_project_costs = _nonneg_int(payload.get('other_project_costs_krw'), 'other_project_costs_krw')

    aggregate_prior_valuation = _nonneg_int(
        payload.get('aggregate_prior_asset_valuation_krw'),
        'aggregate_prior_asset_valuation_krw',
        allow_non_positive_check=True,
    )
    individual_prior_valuation = _nonneg_int(
        payload.get('individual_prior_asset_valuation_krw'),
        'individual_prior_asset_valuation_krw',
    )

    if c1_member_including_reserved is not None:
        if reserved_units is not None and reserved_units > c1_member_including_reserved:
            raise SimulationInputError('reserved_units_exceed_c1_allocation')
        if confirmed_member_units is not None and confirmed_member_units > c1_member_including_reserved:
            raise SimulationInputError('member_units_exceed_c1_allocation')
        if (
            confirmed_member_units is not None
            and reserved_units is not None
            and confirmed_member_units + reserved_units > c1_member_including_reserved
        ):
            raise SimulationInputError('member_units_exceed_c1_allocation')

    use_type_mode = bool(housing_rows and any(row['member_units'] is not None for row in housing_rows))
    pricing_mode = 'by_housing_type' if use_type_mode else 'representative_price'

    missing_inputs = []
    if ratio_pct is None:
        missing_inputs.append('member_sale_price_ratio_pct')

    total_member_units = confirmed_member_units
    if use_type_mode:
        if any(row['member_units'] is None for row in housing_rows):
            missing_inputs.append('housing_type_member_units')
        else:
            row_unit_sum = sum(row['member_units'] for row in housing_rows)
            if confirmed_member_units is not None and row_unit_sum != confirmed_member_units:
                raise SimulationInputError('member_type_units_mismatch_confirmed_units')
            if c1_member_including_reserved is not None:
                if row_unit_sum > c1_member_including_reserved:
                    raise SimulationInputError('member_units_exceed_c1_allocation')
                if reserved_units is not None and row_unit_sum + reserved_units > c1_member_including_reserved:
                    raise SimulationInputError('member_units_exceed_c1_allocation')
            total_member_units = row_unit_sum
        if any(row['general_sale_price_krw'] is None for row in housing_rows if (row['member_units'] or 0) > 0):
            missing_inputs.append('housing_type_general_sale_price_krw')

        selected_row = None
        if selected_housing_type is not None:
            selected_row = next((row for row in housing_rows if row['type_id'] == selected_housing_type), None)
            if selected_row is None:
                raise SimulationInputError('unknown_selected_housing_type')
        elif len(housing_rows) == 1:
            selected_row = housing_rows[0]

        if selected_row is None:
            if representative_price is None:
                missing_inputs.append('selected_housing_type')
        elif selected_row['general_sale_price_krw'] is None and representative_price is None:
            missing_inputs.append('selected_housing_type_general_sale_price_krw')
    else:
        if confirmed_member_units is None:
            missing_inputs.append('confirmed_member_units')
        if representative_price is None:
            missing_inputs.append('representative_general_sale_price_krw')

    for name, value in (
        ('general_sale_revenue_krw', general_sale_revenue),
        ('other_revenue_krw', other_revenue),
        ('direct_construction_cost_krw', direct_construction_cost),
        ('financing_cost_krw', financing_cost),
        ('other_project_costs_krw', other_project_costs),
        ('aggregate_prior_asset_valuation_krw', aggregate_prior_valuation),
        ('individual_prior_asset_valuation_krw', individual_prior_valuation),
    ):
        if value is None:
            missing_inputs.append(name)

    base_units = {
        'total_confirmed_member_units': total_member_units,
        'reserved_units': reserved_units,
        'c1_member_including_reserved_units': c1_member_including_reserved,
        'rental_units_excluded': rental_units,
    }

    if aggregate_prior_valuation is not None and aggregate_prior_valuation <= 0:
        return {
            'contract_version': CONTRACT_VERSION,
            'status': 'uncalculable',
            'reason': 'non_positive_aggregate_prior_asset_valuation',
            'missing_inputs': missing_inputs,
            'pricing_mode': pricing_mode,
            'units': base_units,
            'housing_type_breakdown': None,
            'outputs': None,
            'disclaimers': list(DISCLAIMERS),
        }

    if missing_inputs:
        return {
            'contract_version': CONTRACT_VERSION,
            'status': 'uncalculable',
            'reason': 'missing_required_inputs',
            'missing_inputs': missing_inputs,
            'pricing_mode': pricing_mode,
            'units': base_units,
            'housing_type_breakdown': None,
            'outputs': None,
            'disclaimers': list(DISCLAIMERS),
        }

    with localcontext() as ctx:
        ctx.prec = 80
        ratio_factor = ratio_pct / Decimal('100')
        breakdown = None
        if use_type_mode:
            breakdown = []
            member_sale_revenue = 0
            selected_member_sale_price = None
            for row in housing_rows:
                base_price = row['general_sale_price_krw']
                member_price = _round_krw(Decimal(base_price) * ratio_factor) if base_price is not None else None
                units = row['member_units']
                row_rev = units * member_price if member_price is not None else 0
                member_sale_revenue += row_rev
                breakdown.append({
                    'type_id': row['type_id'],
                    'member_units': units,
                    'general_sale_price_krw': base_price,
                    'member_sale_price_krw': member_price,
                    'member_sale_revenue_krw': row_rev if member_price is not None else None,
                })
                if selected_row is not None and row['type_id'] == selected_row['type_id']:
                    selected_member_sale_price = member_price
            if selected_member_sale_price is None:
                selected_member_sale_price = _round_krw(Decimal(representative_price) * ratio_factor)
            member_sale_price = selected_member_sale_price
        else:
            member_sale_price = _round_krw(Decimal(representative_price) * ratio_factor)
            member_sale_revenue = confirmed_member_units * member_sale_price

        total_revenue = general_sale_revenue + member_sale_revenue + other_revenue
        total_project_cost = direct_construction_cost + financing_cost + other_project_costs
        net_balance = total_revenue - total_project_cost
        exact_rate_pct = Decimal(net_balance) / Decimal(aggregate_prior_valuation) * Decimal('100')
        display_rate_pct = exact_rate_pct.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        estimated_rights_value = _round_krw(Decimal(individual_prior_valuation) * exact_rate_pct / Decimal('100'))
        estimated_member_contribution = member_sale_price - estimated_rights_value

    rate_direction = 'shortfall' if exact_rate_pct < 0 else ('zero' if exact_rate_pct == 0 else 'surplus')
    contribution_direction = (
        'refund_direction'
        if estimated_member_contribution < 0
        else ('zero' if estimated_member_contribution == 0 else 'additional_payment')
    )

    return {
        'contract_version': CONTRACT_VERSION,
        'status': 'calculated',
        'reason': None,
        'missing_inputs': [],
        'pricing_mode': pricing_mode,
        'units': base_units,
        'housing_type_breakdown': breakdown,
        'outputs': {
            'association_member_sale_price_krw': member_sale_price,
            'association_member_sale_revenue_krw': member_sale_revenue,
            'estimated_total_revenue_krw': total_revenue,
            'estimated_total_project_cost_krw': total_project_cost,
            'net_project_balance_krw': net_balance,
            'estimated_proportional_rate_pct': format(display_rate_pct, 'f'),
            'estimated_proportional_rate_exact_pct': format(
                exact_rate_pct.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP), 'f'
            ),
            'estimated_rights_value_krw': estimated_rights_value,
            'estimated_member_contribution_krw': estimated_member_contribution,
            'is_project_shortfall': exact_rate_pct < 0,
            'proportional_rate_direction': rate_direction,
            'contribution_direction': contribution_direction,
        },
        'disclaimers': list(DISCLAIMERS),
    }
