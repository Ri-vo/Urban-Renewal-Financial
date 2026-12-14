"""Product market filters over a versioned, retained apartment observation set."""
from decimal import Decimal
import re
from datetime import date
from statistics import median
from math import isfinite

from services.data_adapter.service import digest

from .housing_review import MIN_COMPLEXES
from .market import summary


FILTER_KEYS = frozenset(('scope', 'months', 'radius_m', 'area_min', 'area_max',
                         'age_min', 'age_max', 'property_type', 'include', 'exclude'))
RADII = (500, 1000, 1500)
COMPLEX_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')
OBS_FIELDS = ('date', 'district', 'area', 'price_per_m2', 'year', 'reb_id',
              'transaction_complex_id', 'distance_m')


class InvalidComparableSelection(ValueError):
    pass


def parse_filters(query):
    scope = query.get('scope', 'primary')
    if scope not in ('primary', 'relaxed', 'district'):
        raise ValueError('unsupported scope')
    months = query.get('months', '12')
    if months not in ('6', '12', '24'):
        raise ValueError('unsupported period')
    radius = query.get('radius_m')
    if scope == 'district':
        if radius is not None:
            raise ValueError('district scope has no radius')
    else:
        radius = radius or ('1500' if scope == 'relaxed' else '1000')
        if not re.fullmatch(r'[0-9]{1,4}', radius) or not 1 <= int(radius) <= RADII[-1]:
            raise ValueError('unsupported radius')
        radius = int(radius)
    area = [query.get(key, default) for key, default in (('area_min', '59'), ('area_max', '85'))]
    if any(not re.fullmatch(r'[0-9]{1,4}(?:\.[0-9]{1,4})?', value) for value in area):
        raise ValueError('invalid area boundaries')
    area_min, area_max = map(Decimal, area)
    if not 0 <= area_min <= area_max <= 1000 or not area_max:
        raise ValueError('invalid area interval')
    age = [query.get(key) for key in ('age_min', 'age_max')]
    if any(value is not None and (not re.fullmatch(r'[0-9]{1,3}', value) or int(value) > 250)
           for value in age):
        raise ValueError('invalid age')
    age_min, age_max = (int(value) if value is not None else None for value in age)
    if age_min is not None and age_max is not None and age_min > age_max:
        raise ValueError('invalid age interval')
    ids = [query[key].split(',') if key in query else [] for key in ('include', 'exclude')]
    if (any(len(values) > 100 or len(set(values)) != len(values)
            or any(not COMPLEX_ID.fullmatch(value) for value in values) for values in ids)
            or set(ids[0]) & set(ids[1])):
        raise ValueError('invalid comparable selection')
    kind = query.get('property_type', 'apartment')
    if not re.fullmatch(r'[a-z][a-z0-9_-]{0,31}', kind):
        raise ValueError('invalid property type')
    return {
        'scope': scope, 'months': int(months), 'radius_m': radius,
        'area_min': format(area_min.normalize(), 'f'), 'area_max': format(area_max.normalize(), 'f'),
        'age_min': age_min, 'age_max': age_max, 'property_type': kind,
        'include': sorted(ids[0]), 'exclude': sorted(ids[1]),
    }


def evidence_version(entry):
    return entry.get('_evidence_version') or digest({key: value for key, value in entry.items() if key != '_approved_adoption'})


def _scope(evidence, filters):
    if filters['scope'] == 'district':
        return [evidence['district']]
    if not evidence['has_anchor']:
        return None
    envelope_radius = next(radius for radius in RADII if radius >= filters['radius_m'])
    return evidence['districts_by_radius'].get(str(envelope_radius))


def _public_options(base, chosen, metadata):
    kept = {row['id'] for row in chosen}
    return [{**row, **metadata.get(row['id'], {}), 'selected': row['id'] in kept} for row in base]


def _precomputed(entry, filters):
    if (filters['scope'] != 'primary' or filters['radius_m'] not in RADII
            or filters['area_min'] != '59' or filters['area_max'] != '85'
            or filters['age_min'] is not None or filters['age_max'] is not None
            or filters['include'] or filters['exclude']):
        return None
    resale = entry['indicators'].get('resale_market') or {}
    return next((window for window in resale.get('windows', ())
                 if window['spatial_scope'] == 'radius'
                 and window['radius_m'] == filters['radius_m'] and window['months'] == filters['months']
                 and window['filter'] == '59_to_85_from_2000'
                 and 'included_district_months' in window), None)


def _is_eligible_analysis(result):
    stats = result.get('summary') or {}
    return (
        result.get('state') in ('observed', 'partial_coverage')
        and int(stats.get('transaction_count') or 0) >= 3
        and int(stats.get('complex_count') or 0) >= MIN_COMPLEXES
    )


def market_analysis(entry, filters, version, *, target_area=None):
    base = {'state': 'unavailable', 'reason': 'normalized_capture_unavailable',
            'evidence_version': version, 'filters': filters, 'summary': None, 'complexes': [],
            'sample_version': None}
    if filters['property_type'] != 'apartment':
        return {**base, 'state': 'unsupported', 'reason': 'property_type_outside_apartment_capture'}
    evidence = entry.get('_observations')
    if not evidence or evidence.get('fields') != list(OBS_FIELDS):
        return base
    allow_fallback = (target_area is None and filters['scope'] != 'district'
                      and not filters['include'] and not filters['exclude'])
    required = _scope(evidence, filters)
    if not required:
        return {**base, 'reason': 'spatial_scope_unavailable'}
    end = date.fromisoformat(evidence['contract_end'])
    year, month = divmod(end.year * 12 + end.month - filters['months'], 12)
    start = date(year, month + 1, 1)
    coverage = {key: sum(start.strftime('%Y%m') <= m <= end.strftime('%Y%m')
                         for m in evidence['district_months'].get(key, ())) for key in required}
    if not any(coverage.values()):
        return {**base, 'reason': 'district_months_unavailable', 'included_district_months': coverage}
    start_text, end_text = start.isoformat(), end.isoformat()
    by_verified = filters['scope'] != 'district'
    min_year = 1980 if filters['scope'] == 'relaxed' else 2000
    cached = _precomputed(entry, filters) if target_area is None else None
    if (cached and cached['included_district_months'] == coverage
            and (cached['start'], cached['end']) == (start_text, end_text)):
        options = cached['complexes']
        places = entry['indicators']['resale_market'].get('comparable_locations', {})
        meta = {key: {'name': evidence['complex_names'].get(key, key),
                      'distance_m': places.get(key, {}).get('distance_m')}
                for key in (row['id'] for row in options)}
        missing = cached['unlocated_transactions_in_required_districts']
        incomplete = any(count < filters['months'] for count in coverage.values()) or bool(missing)
        state = ('partial_coverage' if incomplete else 'empty') if not cached['transaction_count'] else (
            'insufficient_sample' if cached['complex_count'] < MIN_COMPLEXES else
            'partial_coverage' if incomplete else 'observed')
        keys = ('transaction_count', 'complex_count', 'largest_complex_transaction_count',
                'transaction_weighted_krw_per_exclusive_m2', 'complex_weighted_krw_per_exclusive_m2',
                'krw_per_target_unit')
        return {
            **base, 'state': state, 'reason': 'incomplete_district_or_location_coverage' if incomplete else None,
            'summary': {key: cached[key] for key in keys}, 'complexes': _public_options(options, options, meta),
            'sample_version': digest([version, filters]), 'included_district_months': coverage,
            'excluded_missing_coordinates': missing, 'contract_window': [start_text, end_text],
            'spatial_basis': 'official_notice_anchor', 'minimum_build_year': min_year, 'calculation': 'precomputed',
        }
    area_min, area_max = Decimal(filters['area_min']), Decimal(filters['area_max'])
    available, missing_coordinates, distances = [], 0, {}
    for when, district, area, price, year, reb_id, molit_id, distance in evidence['rows']:
        if (district not in coverage or not start_text <= when <= end_text or year < min_year
                or not area_min <= Decimal(area) <= area_max):
            continue
        age = int(when[:4]) - year
        if ((filters['age_min'] is not None and age < filters['age_min'])
                or (filters['age_max'] is not None and age > filters['age_max'])):
            continue
        if by_verified and (distance is None or not reb_id):
            missing_coordinates += 1
            continue
        if by_verified and distance > filters['radius_m']:
            continue
        key = reb_id if by_verified else molit_id
        if not key:
            continue
        normalized_price = Decimal(price)
        if (not normalized_price.is_finite() or normalized_price <= 0
                or distance is not None and (not isfinite(distance) or distance < 0)):
            raise ValueError('invalid normalized observation')
        available.append({'reb_id': reb_id, 'transaction_complex_id': molit_id,
                          'price_per_m2': normalized_price, 'key': key})
        if by_verified:
            distances[key] = distance
    included, excluded = set(filters['include']), set(filters['exclude'])
    known = {row['key'] for row in available}
    invalid = (included | excluded) - known
    if invalid:
        raise InvalidComparableSelection('comparable selection outside filtered scope')
    selected = [row for row in available if row['key'] not in excluded
                and (not included or row['key'] in included)]
    stats = summary(selected, by_verified_complex=by_verified)
    if target_area is not None:
        stats['target_median_krw'] = (int(round(median(row['price_per_m2'] for row in selected) * target_area))
                                      if stats['complex_count'] >= MIN_COMPLEXES else None)
    selected_complexes = stats.pop('complexes')
    all_complexes = summary(available, by_verified_complex=by_verified)['complexes'] if included or excluded else selected_complexes
    metadata = {key: {'name': name, **({'distance_m': round(distances[key])} if key in distances else {})}
                for key, name in evidence['complex_names'].items() if key in known}
    full = all(months == filters['months'] for months in coverage.values())
    incomplete = not full or bool(missing_coordinates)
    state = ('partial_coverage' if incomplete else 'empty') if not selected else (
        'insufficient_sample' if stats['complex_count'] < MIN_COMPLEXES else
        'partial_coverage' if incomplete else 'observed')
    result = {
        **base, 'state': state, 'reason': 'incomplete_district_or_location_coverage' if incomplete else None,
        'summary': stats, 'complexes': _public_options(all_complexes, selected_complexes, metadata),
        'sample_version': digest([version, filters]), 'included_district_months': coverage,
        'excluded_missing_coordinates': missing_coordinates, 'contract_window': [start_text, end_text],
        'spatial_basis': 'official_notice_anchor' if by_verified else 'anchor_administrative_district',
        'minimum_build_year': min_year, 'calculation': 'normalized_observations',
    }
    if allow_fallback and not _is_eligible_analysis(result) and evidence.get('district'):
        fallback = market_analysis(entry, {**filters, 'scope': 'district', 'radius_m': None}, version)
        if _is_eligible_analysis(fallback):
            return {**fallback, 'geographic_basis': 'district_fallback', 'fallback_used': True,
                    'effective_scope': 'district', 'effective_radius_m': None,
                    'fallback_reason': state}
    return result
