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


@pytest.mark.parametrize('field,filters,quote,expected', [
    ('gfa_min_m2', {'gfa_min_m2': '100000', 'gfa_max_m2': '200000'}, '10만~20만㎡', True),
    ('gfa_min_m2', {'gfa_min_m2': '150000', 'gfa_max_m2': '250000'}, '10만~20만㎡', False),
    ('gfa_max_m2', {'gfa_min_m2': '100000', 'gfa_max_m2': '250000'}, '10~20만㎡', False),
    ('gfa_min_m2', {'gfa_min_m2': '100000', 'gfa_max_m2': '200000'}, '10~20만㎡', True),
    ('gfa_max_m2', {'gfa_max_m2': '200000'}, '200,000㎡ 이하', True),
    ('gfa_min_m2', {'gfa_min_m2': '200000'}, '200,000㎡ 이하', False),
    ('date_from', {'date_from': '2025-01-01', 'date_to': '2026-10-31'},
     '2025-01-01~2026-10-31', True),
    ('date_to', {'date_from': '2025-01-01', 'date_to': '2026-09-30'},
     '2025-01-01~2026-10-31', False),
    ('date_from', {'date_from': '2025-01-01'}, '2025년 1월 1일 이후', True),
    ('date_from', {'date_from': '2025-01-01'}, '2025년쯤', None),
    ('province', {'province': '서울특별시'}, '서울만', True),
    ('province', {'province': '경기도'}, '서울만', False),
    ('district', {'district': '동작구'}, '동작구만', True),
    ('district', {'district': '서초구'}, '동작구만', None),
    ('project_type', {'project_type': 'reconstruction'}, '재개발만', False),
    ('project_type', {'project_type': 'urban_env_residential'}, '도시정비형 재개발', True),
    ('contract_regime', {'contract_regime': 'new_2024_2026'}, '신규 계약만', True),
    ('contract_regime', {'contract_regime': 'amended_legacy_2024_2026'}, '신규 계약만', False),
    ('percentile_min', {'percentile_min': '75'}, '상위 25%', True),
    ('percentile_max', {'percentile_max': '25'}, '상위 25%', False),
])
def test_explicit_cohort_quote_validation(field, filters, quote, expected):
    assert query._cohort_quote_matches(field, quote, filters) is expected


def test_cohort_route_rejects_incorrect_range():
    from services.x1_consumer.sessions import SessionError
    quote = '10만~20만㎡'
    intent = dict(path='comparables', purposes=['construction_cost'],
                  cohort_filters={'gfa_min_m2': '150000', 'gfa_max_m2': '250000'})
    raw = dict(query_id='q1', disposition='routable', intent_json=json.dumps(intent), clarification='')
    with pytest.raises(SessionError):
        query._validate_route(raw, {'id': 'q1'},
                              [dict(kind='explicit', field='gfa_min_m2', quote=quote)], quote, set())


@pytest.mark.parametrize('state,reason,expected', [
    ('unavailable', 'target_total_gfa_missing', 'blocked'),
    ('unavailable', 'benchmark_cohort_not_linked', 'blocked'),
    ('unavailable', 'direct_contract_not_benchmark', 'blocked'),
    ('unsupported', 'duration_population_not_linked', 'unsupported'),
    ('insufficient_data', 'filtered_cohort_sparse', 'partial'),
])
def test_cohort_executor_status_mapping(monkeypatch, state, reason, expected):
    monkeypatch.setattr(preliminary, 'select_for_view', lambda *args: dict(status=state, reason=reason))
    envelope = dict(session_id='s', event_version=1, view={})
    result = preliminary.comparable_workflow(None, None, envelope, 'op',
        dict(path='comparables', purposes=['construction_cost'], cohort_filters={'recent_years': 2}))
    assert result['status'] == expected
    assert result['reason'] == reason


def test_direct_contract_has_no_reselection_cost_basis():
    result = e1.reselect(dict(status='not_applicable', reason='direct_contract_not_benchmark'),
                         {'recent_years': 2}, as_of='2026-12-13')
    assert result['unit'] is None
    assert result['reference_month'] is None
    assert result['original_statistics'] is None
