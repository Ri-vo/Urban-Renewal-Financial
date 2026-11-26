"""Exploratory housing-model evidence. This module never writes Finance values."""
from collections import Counter, defaultdict
from decimal import Decimal
from statistics import median

from .housing_review import MIN_COMPLEXES, range_diagnostics
from .market import distribution
from .selection import distance_m

# Sensitivities change one primary input at a time. Relaxation is never silent.
SCOPES = {
    'primary': (1000, 5, 24, 2000),
    'narrow_area': (1000, 2, 24, 2000),
    'wider_area': (1000, 10, 24, 2000),
    'nearer': (500, 5, 24, 2000),
    'wider_radius': (1500, 5, 24, 2000),
    'recent_12m': (1000, 5, 12, 2000),
    'recent_6m': (1000, 5, 6, 2000),
    'newer': (1000, 5, 24, 2010),
    'relaxed': (1500, 10, 24, 1980),
}


def neighboring(rows, area, end, scope):
    radius, tolerance, months, year_min = scope
    ordinal = end.year * 12 + end.month - months
    return [row for row in rows if row['date'] <= end
            and row['date'].year * 12 + row['date'].month > ordinal
            and row['distance_m'] <= radius and abs(row['area'] - area) <= tolerance
            and row['year'] >= year_min]


def sample_stats(rows, area, end, scope):
    counts = Counter(row['reb_id'] for row in rows)
    observed = distribution([Decimal(row['price_krw']) for row in rows])
    result = {
        'state': 'housing_type_estimate' if len(counts) >= MIN_COMPLEXES else 'insufficient_sample',
        'observed_transaction_price_krw': observed,
        'transaction_count': len(rows), 'complex_count': len(counts),
        'observation_start': min((row['date'] for row in rows), default=end).isoformat() if rows else None,
        'observation_end': max((row['date'] for row in rows), default=end).isoformat() if rows else None,
        'median_distance_m': round(median(row['distance_m'] for row in rows)) if rows else None,
        'median_build_year': median(row['year'] for row in rows) if rows else None,
        'complex_transaction_counts': dict(sorted(counts.items())),
        'largest_complex_share': round(max(counts.values()) / len(rows), 4) if rows else None,
        'normalized_price_distribution_krw': None,
        'complex_balanced_distribution_krw': None,
        'distance_area_age_recency_weighted_median_krw': None,
    }
    if len(counts) < MIN_COMPLEXES:
        return result
    comparable = [row['price_per_m2'] * area for row in rows]
    by_complex = defaultdict(list)
    weighted = []
    radius, tolerance, _, _ = scope
    for row, price in zip(rows, comparable):
        by_complex[row['reb_id']].append(price)
        # Recency and age downweight older evidence; no new-build premium is inferred.
        age = max(0, row['date'].year - row['year'])
        days = (end - row['date']).days
        weight = 1 / ((1 + row['distance_m'] / radius)
                      * (1 + float(abs(row['area'] - area)) / tolerance)
                      * (1 + age / 20) * (1 + days / 365) * counts[row['reb_id']])
        weighted.append((price, weight))
    weighted.sort()
    half = sum(weight for _, weight in weighted) / 2
    for price, weight in weighted:
        half -= weight
        if half <= 0:
            result['distance_area_age_recency_weighted_median_krw'] = int(round(price))
            break
    result['normalized_price_distribution_krw'] = distribution(comparable)
    result['complex_balanced_distribution_krw'] = distribution(
        [median(values) for values in by_complex.values()])
    return result


def indicative_basis(rows):
    counts = Counter(row['transaction_complex_id'] for row in rows if row['transaction_complex_id'])
    assigned = [row for row in rows if row['transaction_complex_id']]
    enough = len(counts) >= MIN_COMPLEXES
    return {
        'state': 'indicative_basis' if enough else 'insufficient_sample',
        'scope': 'anchor_administrative_district', 'transaction_count': len(assigned),
        'complex_count': len(counts),
        'largest_complex_share': round(max(counts.values()) / len(assigned), 4) if assigned else None,
        'distribution_krw_per_exclusive_m2': distribution([row['price_per_m2'] for row in assigned])
        if enough else None,
    }


def convert_indicative(basis, area, *, hypothetical=False):
    source = (basis or {}).get('distribution_krw_per_exclusive_m2')
    return {
        'state': ('hypothetical_scenario' if hypothetical else 'indicative_conversion')
        if source else 'unavailable',
        'target_exclusive_m2': str(area), 'area_provenance': 'user_defined' if hypothetical else 'published_model',
        'method': 'district_resale_price_per_exclusive_m2_times_area',
        'price_distribution_krw': {key: int(round(Decimal(value) * area)) for key, value in source.items()}
        if source else None,
        'basis': basis,
    }


def housing_evidence(models, area_evidence, rows, site_market, center, anchor, end):
    loc = site_market['comparable_locations']
    eligible = [row for row in rows if row['pnu'] != anchor
                and not any(parcel['pnu'] == anchor for parcel in loc.get(row['reb_id'], {}).get('parcels', ()))]
    spatial = [{**row, 'distance_m': distance_m(center, row['coordinates'])}
               for row in eligible if center and row.get('coordinates')]
    start_ordinal = end.year * 12 + end.month - 24
    district = [r for r in eligible if r['district'] == anchor[:5] and r['date'] <= end
                and r['date'].year * 12 + r['date'].month > start_ordinal and r['year'] >= 2000]
    basis = indicative_basis(district)
    windows = {(w['months'], w['radius_m']): w for w in site_market['windows']
               if w['spatial_scope'] == 'radius'}
    evidence = {}
    for model, value in models.items():
        area = Decimal(value)
        comparisons, samples = {}, {}
        for label, scope in SCOPES.items():
            window = windows.get((scope[2], scope[0]), {})
            samples[label] = neighboring(spatial, area, end, scope)
            sample = sample_stats(samples[label], area, end, scope)
            comparisons[label] = {
                **sample, 'radius_m': scope[0], 'area_tolerance_m2': scope[1],
                'months': scope[2], 'minimum_build_year': scope[3],
                'district_month_coverage': window.get('district_month_coverage'),
            }
        evidence[model] = {
            'target_exclusive_m2': value, 'comparisons': comparisons,
            'indicative': convert_indicative(basis, area),
            'range_diagnostics': range_diagnostics(
                samples['primary'], neighboring(spatial, area, end, (1000, 5, 24, 0)),
                samples['recent_6m'], samples['recent_12m'], area,
            ),
        }
    return {'state': 'exploratory' if models and center else 'target_area_unavailable' if center else 'spatial_unavailable',
            'area_evidence': area_evidence, 'spatial_scope': 'official_notice_anchor' if center else 'unavailable',
            'observation_end': end.isoformat(), 'minimum_comparable_complexes': MIN_COMPLEXES,
            'models': evidence, 'indicative_basis': basis,
            'project_representative_price_krw': None,
            'limitations': ['Existing-apartment resale evidence; no new-build premium or announced sale price.',
                            'Quartiles describe sample dispersion, not prediction intervals.',
                            'Full Site boundary and independent underlying contracts unverified.',
                            'Geocoding selection and district-month gaps can influence the sample.']}, spatial
