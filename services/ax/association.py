"""Read-only change in the supported association funding burden, not F10."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction

LIMITATION = ('일반분양 수입·지원 공사비·지원 금융비용 변화만 비교합니다. '
              '기타 수입·사업비·배분조건은 반영하지 않으며, 이 조건들이 고정된 경우의 부분 변화 참고값입니다. 실제 분담금이나 전체 사업수지가 아닙니다.')
COMPONENTS = ('revenue', 'cost_before_finance', 'finance_cost')


def amount(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        v = Decimal(str(value))
        return Fraction(v) if v.is_finite() else None
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        return None


def wire(value):
    if value is None:
        return None
    if value.denominator == 1:
        return str(value.numerator)
    return dict(numerator=str(value.numerator), denominator=str(value.denominator))


def valid_assumptions(value):
    return (isinstance(value, dict)
            and set(value) == {'member_count', 'source_note', 'other_conditions_fixed', 'equal_allocation'}
            and type(value['member_count']) is int and 0 < value['member_count'] <= 10000000
            and isinstance(value['source_note'], str) and 0 < len(value['source_note'].strip()) <= 300
            and value['other_conditions_fixed'] is True and value['equal_allocation'] is True)


def scenario_rows(item):
    """Read existing producer comparisons; never initiate another run."""
    if item.get('status') in ('blocked', 'unsupported', 'unavailable'):
        return []
    if item.get('comparison'):
        return item['comparison']
    reply = item.get('result') or {}
    stress = reply.get('result') or {}
    if stress.get('state') == 'calculated':
        reasons = stress.get('metric_reasons') or {}
        before, after, delta = (stress.get(k) or {} for k in ('baseline', 'stress', 'delta'))
        return [dict(metric=k, baseline=before.get(k), alternative=after.get(k),
                     delta=delta.get(k), unit='KRW', reason=reasons.get(k))
                for k in COMPONENTS]
    points = reply.get('points') or []
    if len(points) == 1 and points[0].get('state') == 'calculated':
        return [dict(row, metric=k, unit='KRW')
                for k, row in (points[0].get('metrics') or {}).items()
                if k in COMPONENTS and isinstance(row, dict)]
    return []


def association_burden(rows, *, baseline_binding, alternative_ref, scope=None,
                       terms=None, fixed_conditions=None, assumptions=None):
    """Consume only an already eligible, bound comparison. All arithmetic is exact."""
    base = dict(metric='association_burden_change', unit='KRW', status='unavailable',
                reason=None, value=None, baseline=None, alternative=None, delta=None,
                baseline_binding=baseline_binding, alternative_ref=alternative_ref,
                producer_scope=scope, terms=terms, fixed_conditions=fixed_conditions,
                limitation=LIMITATION, components=[], finance_scope=None,
                per_member=dict(status='unavailable', reason='verified_member_count_and_allocation_assumptions_required',
                                unit='KRW_per_member', value=None))
    if not baseline_binding or not alternative_ref:
        return dict(base, reason='association_comparison_binding_required')
    usable = {}
    for key in COMPONENTS:
        matches = [row for row in rows if row.get('metric') == key]
        row = matches[0] if len(matches) == 1 else {}
        a, b, d = (amount(row.get(k)) for k in ('baseline', 'alternative', 'delta'))
        reason = row.get('reason')
        if len(matches) != 1 or row.get('unit') != 'KRW' or None in (a, b, d) or b-a != d or a < 0 or b < 0:
            reason = reason or 'association_component_unavailable_or_inconsistent'
        base['components'].append(dict(metric=key, unit='KRW', baseline=row.get('baseline'),
                                       alternative=row.get('alternative'), delta=row.get('delta'),
                                       reason=reason, missing_inputs=row.get('missing_inputs', [])))
        if not reason:
            usable[key] = (a, b, d)
    if not {'revenue', 'cost_before_finance'} <= usable.keys():
        return dict(base, reason='association_revenue_or_cost_unavailable')
    included = 'finance_cost' in usable
    result = tuple(usable['cost_before_finance'][i] - usable['revenue'][i]
                   + (usable['finance_cost'][i] if included else Fraction(0)) for i in range(3))
    base.update(status='supported' if included else 'partial',
                reason=None if included else 'association_finance_cost_not_comparable',
                finance_scope='included' if included else 'excluded_not_zero',
                baseline=wire(result[0]), alternative=wire(result[1]), delta=wire(result[2]),
                value=wire(result[2]))
    if valid_assumptions(assumptions):
        base['per_member'] = dict(status='reference_only', reason=None, unit='KRW_per_member',
                                  value=wire(result[2] / assumptions['member_count']),
                                  assumptions=dict(assumptions, member_count_origin='user_confirmed_not_system_verified'),
                                  finance_scope=base['finance_scope'],
                                  limitation='명시한 조합원 수 및 전액 균등 배분 가정의 참고 변화량이며 실제 분담금이 아님.')
    return base
