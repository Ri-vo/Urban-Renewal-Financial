"""Read-only re-selection of an edition-bound R3 cost population (Extension E1)."""
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation

STRING = {'type': 'string'}
FILTER_PROPERTIES = {
    **{key: STRING for key in ('date_from', 'date_to', 'province', 'district',
        'project_type', 'contract_regime', 'gfa_min_m2', 'gfa_max_m2',
        'gfa_deviation_percent', 'percentile_min', 'percentile_max')},
    'recent_years': {'type': 'integer'},
    'exclude_samples': {'type': 'array', 'items': STRING},
}
FILTER_SCHEMA = dict(type='object', properties=FILTER_PROPERTIES, additionalProperties=False)
RATE = 'adj_2026_10_krw_m2'


def number(value):
    if not isinstance(value, str) or not value or len(value) > 40:
        raise ValueError('invalid_number')
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError('invalid_number') from None
    if not result.is_finite() or result < 0 or result > Decimal('1e15'):
        raise ValueError('invalid_number')
    return result


def day(value):
    if not isinstance(value, str):
        raise ValueError('invalid_date')
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError('invalid_date')
    return parsed


def validate_filters(filters):
    """Reject any unsupported dimension or malformed/range-conflicting filter."""
    if not isinstance(filters, dict) or not filters:
        raise ValueError('cohort_filters_required')
    unknown = set(filters) - FILTER_PROPERTIES.keys()
    if unknown:
        raise ValueError('unsupported_cohort_filters:' + ','.join(sorted(unknown)))
    for key, value in filters.items():
        if key == 'recent_years':
            if type(value) is not int or not 1 <= value <= 30:
                raise ValueError('invalid_recent_years')
        elif key == 'exclude_samples':
            if (not isinstance(value, list) or not value or len(value) > 128
                    or any(not isinstance(v, str) or not v.strip() or len(v) > 200 for v in value)):
                raise ValueError('invalid_sample_exclusion')
        elif key.startswith('date_'):
            day(value)
        elif key.startswith(('gfa_', 'percentile_')):
            n = number(value)
            if key in ('gfa_deviation_percent', 'percentile_min', 'percentile_max') and n > 100:
                raise ValueError('invalid_percent_range')
        elif not isinstance(value, str) or not value.strip() or len(value) > 100:
            raise ValueError('invalid_cohort_filter')
    if 'project_type' in filters and filters['project_type'] not in (
            'redevelopment', 'reconstruction', 'small_scale', 'urban_env_residential'):
        raise ValueError('unsupported_cohort_project_type')
    if 'contract_regime' in filters and filters['contract_regime'] not in (
            'new_2024_2026', 'amended_legacy_2024_2026'):
        raise ValueError('unsupported_cohort_contract_regime')
    if 'recent_years' in filters and ('date_from' in filters or 'date_to' in filters):
        raise ValueError('conflicting_date_filters')
    for lo, hi, parse in [('date_from', 'date_to', day), ('gfa_min_m2', 'gfa_max_m2', number),
                          ('percentile_min', 'percentile_max', number)]:
        if lo in filters and hi in filters and parse(filters[lo]) > parse(filters[hi]):
            raise ValueError('conflicting_cohort_range')
    return deepcopy(filters)


def quantile(values, percent):
    """Linear interpolation over sorted adjusted rates, inclusive endpoints."""
    pos = Decimal(len(values) - 1) * Decimal(percent) / 100
    i = int(pos)
    return values[i] + (values[min(i + 1, len(values) - 1)] - values[i]) * (pos - i)


def statistics(rows):
    values = sorted(Decimal(str(row[RATE])) for row in rows)
    if not values:
        return dict(minimum=None, maximum=None, median=None, p25=None, p75=None)
    return dict(minimum=values[0], maximum=values[-1], median=quantile(values, 50),
                p25=quantile(values, 25) if len(values) >= 4 else None,
                p75=quantile(values, 75) if len(values) >= 4 else None)


def reselect(cohort, filters, *, as_of, target_gfa=None):
    """Filter only the verified original membership; never change the benchmark."""
    filters = validate_filters(filters)
    result = dict(status='unavailable', applied_filters=filters,
                  cohort_ref=deepcopy(cohort.get('cohort_ref')),
                  original_sample_count=cohort.get('sample_count'), filtered_sample_count=None,
                  observations=[], exclusions=[], original_statistics=None, recalculated_statistics=None,
                  unit=None, vat_basis=cohort.get('vat_basis'), area_basis=cohort.get('area_basis'),
                  reference_month=cohort.get('reference_month'),
                  reference_index_value=cohort.get('reference_index_value'),
                  original_benchmark_p50_krw_m2=cohort.get('p50_krw_m2'),
                  original_benchmark_as_of=cohort.get('as_of'),
                  sample_sufficiency='unavailable', recommended_benchmark=False,
                  limitations=['Static retained R3 population only; not a new Finance recommendation.',
                               'Quantiles use linear interpolation; quartiles require at least four observations.',
                               'Percentile thresholds use the original eligible population; ties are included.'])
    if cohort.get('status') != 'reference_only' or not result['cohort_ref']:
        return dict(result, reason=cohort.get('reason') or 'benchmark_cohort_not_linked')
    rows = cohort.get('observations') or []
    ref = result['cohort_ref']
    try:
        compatible = (result['vat_basis'] == 'excluded' and result['area_basis'] == 'total_gfa_m2'
            and result['reference_month'] == '2026-10' and len(rows) == result['original_sample_count']
            and sorted(row['sample_id'] for row in rows) == sorted(ref['sample_ids'])
            and len(set(ref['sample_ids'])) == len(rows)
            and all(row['contract_regime'] == ref['contract_regime'] and row['vat_basis'] == 'excluded'
                    and number(str(row[RATE])) > 0 and number(str(row['total_gfa_m2'])) > 0
                    and day(row['price_reference_date']) <= day(as_of) for row in rows))
    except (KeyError, TypeError, ValueError, ArithmeticError):
        compatible = False
    if not compatible or not rows:
        return dict(result, reason='benchmark_cohort_members_missing_or_incompatible')
    result['unit'] = 'KRW/m2'
    result['original_statistics'] = statistics(rows)
    selected_ids = set()
    for selector in filters.get('exclude_samples', []):
        matches = [row['sample_id'] for row in rows
                   if selector in (row['sample_id'], row.get('project_name'))]
        if len(matches) != 1:
            return dict(result, status='needs_clarification', reason='cohort_sample_not_unique',
                        clarification='제외할 비교 사례의 정확한 이름 또는 표본 ID를 지정해 주세요.')
        selected_ids.add(matches[0])
    low_date = day(filters['date_from']) if 'date_from' in filters else None
    high_date = day(filters['date_to']) if 'date_to' in filters else None
    if 'recent_years' in filters:
        high_date = day(as_of)
        year = high_date.year - filters['recent_years']
        try:
            low_date = high_date.replace(year=year)
        except ValueError:
            low_date = high_date.replace(year=year, day=28)
        result['resolved_date_range'] = dict(date_from=low_date.isoformat(), date_to=high_date.isoformat())
    lo = number(filters['gfa_min_m2']) if 'gfa_min_m2' in filters else None
    hi = number(filters['gfa_max_m2']) if 'gfa_max_m2' in filters else None
    if 'gfa_deviation_percent' in filters:
        try:
            target = number(str(target_gfa))
            if target <= 0:
                raise ValueError('target_missing')
        except ValueError:
            return dict(result, reason='target_total_gfa_missing')
        delta = target * number(filters['gfa_deviation_percent']) / 100
        lo = max(lo, target - delta) if lo is not None else target - delta
        hi = min(hi, target + delta) if hi is not None else target + delta
        result['target_total_gfa_m2'] = target
    values = sorted(Decimal(str(row[RATE])) for row in rows)
    p_lo = quantile(values, number(filters['percentile_min'])) if 'percentile_min' in filters else None
    p_hi = quantile(values, number(filters['percentile_max'])) if 'percentile_max' in filters else None
    result['percentile_thresholds'] = dict(minimum=p_lo, maximum=p_hi)
    retained, exclusions = [], []
    for row in rows:
        reasons = []
        for key in ('province', 'district', 'project_type', 'contract_regime'):
            if key in filters and row.get(key) != filters[key]:
                reasons.append(key + ('_missing' if not row.get(key) else '_mismatch'))
        when, gfa, rate = day(row['price_reference_date']), Decimal(str(row['total_gfa_m2'])), Decimal(str(row[RATE]))
        if (low_date is not None and when < low_date) or (high_date is not None and when > high_date):
            reasons.append('date_outside_range')
        if (lo is not None and gfa < lo) or (hi is not None and gfa > hi):
            reasons.append('gfa_outside_range')
        if (p_lo is not None and rate < p_lo) or (p_hi is not None and rate > p_hi):
            reasons.append('cost_outside_percentile_range')
        if row['sample_id'] in selected_ids:
            reasons.append('explicit_exclusion')
        if reasons:
            exclusions.append(dict(sample_id=row['sample_id'], reasons=reasons))
        else:
            retained.append(deepcopy(row))
    n = len(retained)
    # Conservative descriptive threshold; even adequate subsets are not validated recommendations.
    return dict(result, status='reference_only' if n >= 3 else 'insufficient_data',
                reason=None if n >= 3 else 'filtered_cohort_empty' if not n else 'filtered_cohort_sparse',
                observations=retained, exclusions=exclusions, filtered_sample_count=n,
                recalculated_statistics=statistics(retained),
                sample_sufficiency='descriptive_only' if n >= 3 else 'insufficient')


def select_for_view(view, purpose, filters):
    from .comparables import benchmark_cohort, reference
    from services.review_ui.construction_benchmarks import recommend_for_session

    filters = validate_filters(filters)
    if ((view.get('source') or {}).get('project_review') or {}).get('identity_conflict'):
        return dict(status='unavailable', reason='project_identity_conflict', applied_filters=filters)
    if purpose != 'construction_cost':
        return dict(status='unsupported', reason='duration_population_not_linked', applied_filters=filters)
    recommendation = recommend_for_session(view)
    inputs = recommendation['inputs_used']
    as_of = view['request']['plan']['reference_date']
    cohort = benchmark_cohort(recommendation['cost'], inputs, as_of, reference())
    result = reselect(cohort, filters, as_of=as_of, target_gfa=inputs.get('total_gfa_m2'))
    result['original_benchmark'] = deepcopy(recommendation['cost'])
    if result.get('original_statistics') is not None:
        result['adjustment_basis'] = 'KICT residential CCI, adjusted to retained reference month'
        result['reference_index_series'] = recommendation['cost'].get('reference_index_series')
    return result
