"""Offline holdout comparisons over existing apartments with known sale prices."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
from statistics import mean, median

import numpy as np

from services.market_intelligence.housing_price import SCOPES, neighboring, sample_stats

CUTOFF = date(2026, 7, 31)


def fold(identifier):
    return int.from_bytes(sha256(identifier.encode()).digest()[:4], 'big') % 5


def features(row):
    return [1., np.log(float(row['area'])), (row['year'] - 2000) / 10,
            row['distance_m'] / 1000, (row['date'] - CUTOFF).days / 365]


def fit_hedonic(rows):
    if len(rows) < 40 or len({row['reb_id'] for row in rows}) < 5:
        return None
    design = np.asarray([features(row) for row in rows])
    target = np.log([row['price_krw'] for row in rows])
    coefficient, _, rank, _ = np.linalg.lstsq(design, target, rcond=None)
    return coefficient if rank == design.shape[1] else None


def evaluate_holdouts(rows):
    past = [row for row in rows if row['date'] <= CUTOFF and row['distance_m'] <= 1500]
    future = [row for row in rows if CUTOFF < row['date'] <= date(2026, 10, 31)
              and row['distance_m'] <= 1000 and row['year'] >= 2000]
    target = sorted(future, key=lambda row: sha256(
        f"{row['date']}:{row['reb_id']}:{row['area']}:{row['price_krw']}".encode()).digest())[:250]
    output = {}
    for mode in ('temporal', 'temporal_unseen_complex'):
        errors = defaultdict(list)
        supported = 0
        in_iqr = 0
        folds = [None] if mode == 'temporal' else range(5)
        training = {excluded: [r for r in past if excluded is None or fold(r['reb_id']) != excluded]
                    for excluded in folds}
        hedonic = {excluded: fit_hedonic(train) for excluded, train in training.items()}
        for row in target:
            excluded = None if mode == 'temporal' else fold(row['reb_id'])
            train = training[excluded]
            if len({r['reb_id'] for r in train}) < 3:
                continue
            region = median(r['price_per_m2'] for r in train) * row['area']
            actual = row['price_krw']
            errors['broad_baseline_all_supported'].append((region, actual))
            scope = SCOPES['primary']
            sample = sample_stats(neighboring(train, row['area'], CUTOFF, scope), row['area'], CUTOFF, scope)
            distribution = sample['normalized_price_distribution_krw']
            if not distribution:
                continue
            supported += 1
            in_iqr += distribution['q1'] <= actual <= distribution['q3']
            methods = {
                'broad_baseline_paired': region,
                'similar_area_observed_median': sample['observed_transaction_price_krw']['median'],
                'area_normalized_median': distribution['median'],
                'complex_balanced_median': sample['complex_balanced_distribution_krw']['median'],
                'distance_area_age_recency_weighted': sample['distance_area_age_recency_weighted_median_krw'],
            }
            coefficient = hedonic[excluded]
            if coefficient is not None:
                # The subject's age is known in this diagnostic only.
                estimate = float(np.exp(np.dot(features(row), coefficient)))
                if np.isfinite(estimate):
                    methods['hedonic_age_known'] = Decimal(str(estimate))
                    methods['broad_baseline_hedonic_paired'] = region
            for name, price in methods.items():
                errors[name].append((price, actual))
        output[mode] = {
            'eligible_holdout_transactions': len(future),
            'tested_transactions': len(target), 'paired_supported_transactions': supported,
            'normalized_iqr_realized_coverage_pct': round(in_iqr * 100 / supported, 2) if supported else None,
            'methods': {name: {
                'n': len(values),
                'mae_krw': round(mean(abs(p - y) for p, y in values)),
                'median_absolute_pct_error': round(float(median(abs(p - y) / Decimal(y) for p, y in values) * 100), 2),
                'mean_signed_pct_error': round(float(mean((p - y) / Decimal(y) for p, y in values) * 100), 2),
            } for name, values in errors.items()},
        }
    return output
