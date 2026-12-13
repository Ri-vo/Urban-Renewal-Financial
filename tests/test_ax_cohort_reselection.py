"""Targeted Extension E1 checks; no operational data or model calls."""
from copy import deepcopy
from decimal import Decimal
import json

import pytest

from services.ax import comparables, cohort_reselection as e1, query, review, preliminary
from domain.finance.construction_benchmarks import resolve_cost_assumption


def original():
    data = comparables.reference()
    item = resolve_cost_assumption(province='서울특별시', project_type='redevelopment',
                                  total_gfa_m2=200000)
    as_of = '2026-12-13'
    return comparables.benchmark_cohort(item, {'total_gfa_m2': '200000'}, as_of, data)


def test_reselection_exact_retained_population_and_statistics():
    cohort = original()
    before = deepcopy(cohort)
    assert cohort['sample_count'] == 17
    result = e1.reselect(cohort, {'gfa_deviation_percent': '20'}, as_of='2026-12-13',
                         target_gfa='200000')
    expected = [row for row in cohort['observations'] if 160000 <= row['total_gfa_m2'] <= 240000]
    assert result['observations'] == expected
    assert result['original_sample_count'] == 17
    assert result['filtered_sample_count'] == len(expected)
    assert len(result['exclusions']) + len(expected) == 17
    values = sorted(Decimal(str(row[e1.RATE])) for row in expected)
    if values:
        from statistics import median
        assert result['recalculated_statistics']['median'] == median(values)
        assert result['recalculated_statistics']['minimum'] == min(values)
        assert result['recalculated_statistics']['maximum'] == max(values)
    assert not result['recommended_benchmark']
    assert cohort == before


def test_percentile_and_explicit_exclusion():
    cohort = original()
    result = e1.reselect(cohort, {'percentile_min': '75'}, as_of='2026-12-13')
    assert result['percentile_thresholds']['minimum'] == result['original_statistics']['p75']
    assert all(row[e1.RATE] >= result['percentile_thresholds']['minimum']
               for row in result['observations'])
    sample = cohort['observations'][0]['sample_id']
    excluded = e1.reselect(cohort, {'exclude_samples': [sample]}, as_of='2026-12-13')
    assert excluded['filtered_sample_count'] == 16
    assert excluded['exclusions'] == [dict(sample_id=sample, reasons=['explicit_exclusion'])]
    assert e1.reselect(cohort, {'exclude_samples': ['unknown']}, as_of='2026-12-13')['status'] == 'needs_clarification'


def test_empty_sparse_and_incompatible():
    cohort = original()
    empty = e1.reselect(cohort, {'gfa_max_m2': '0'}, as_of='2026-12-13')
    assert empty['status'] == 'insufficient_data'
    assert empty['filtered_sample_count'] == 0 and empty['recalculated_statistics']['median'] is None
    keep = cohort['observations'][0]
    sparse = e1.reselect(cohort, {'exclude_samples': [r['sample_id'] for r in cohort['observations'][1:]]},
                         as_of='2026-12-13')
    assert sparse['status'] == 'insufficient_data'
    assert sparse['recalculated_statistics']['median'] == keep[e1.RATE]
    assert sparse['recalculated_statistics']['p25'] is None
    bad = deepcopy(cohort)
    bad['observations'][0]['vat_basis'] = 'included'
    assert e1.reselect(bad, {'recent_years': 2}, as_of='2026-12-13')['status'] == 'unavailable'
    with pytest.raises(ValueError, match='unsupported_cohort_filters'):
        e1.reselect(cohort, {'households': '1000'}, as_of='2026-12-13')


@pytest.mark.parametrize('field,value,quote', [
    ('recent_years', 2, '최근 2년 계약만'),
    ('gfa_deviation_percent', '20', '총연면적 차이가 20% 이내'),
    ('percentile_min', '75', '공사비 상위 25%'),
    ('exclude_samples', ['COST-003'], 'COST-003 제외'),
])
def test_routing_contract(field, value, quote):
    intent = dict(path='comparables', purposes=['construction_cost'], cohort_filters={field: value})
    raw = dict(query_id='q1', disposition='routable', intent_json=json.dumps(intent), clarification='')
    result = query._validate_route(raw, {'id': 'q1'},
                                   [dict(kind='explicit', field=field, quote=quote)], quote, set())
    assert result == dict(disposition='routable', intent=intent)


def test_unsupported_routing_filter():
    intent = dict(path='comparables', purposes=['construction_cost'], cohort_filters={'contractor': 'A'})
    raw = dict(query_id='q1', disposition='routable', intent_json=json.dumps(intent), clarification='')
    result = query._validate_route(raw, {'id': 'q1'}, [], '', set())
    assert result['disposition'] == 'unsupported' and 'contractor' in result['reason']


def test_structured_comparison_preserves_view_and_report(monkeypatch):
    cohort = original()
    monkeypatch.setattr(preliminary, 'select_for_view',
                        lambda view, purpose, filters: e1.reselect(cohort, filters, as_of='2026-12-13'))
    envelope = dict(session_id='s', event_version=1, view={'request': {'finance': {'rate': 123}}})
    before = deepcopy(envelope)
    result = preliminary.comparable_workflow(None, None, envelope, 'op',
        dict(path='comparables', purposes=['construction_cost'], cohort_filters={'recent_years': 2}))
    assert result['operation'] == 'cohort_reselection'
    assert envelope == before
    task = dict(path='comparables', status=result['status'], result=result)
    previous = {'snapshot': {'sections': {'comparisons': {'construction_cost': {'original': True}}}}}
    assert review.update_composite_review(envelope['view'], previous, [task]) is previous
    tables = {t['id']: t for t in review.task_tables(task)}
    assert tables.keys() >= {'cohort_statistics', 'cohort_retained', 'cohort_excluded'}
    assert {c['key'] for c in tables['cohort_statistics']['display_columns']} >= {'original', 'recalculated'}
    assert {c['key'] for c in tables['cohort_retained']['display_columns']} >= {'sample_id', e1.RATE}
