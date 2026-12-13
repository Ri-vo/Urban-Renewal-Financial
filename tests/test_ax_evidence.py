from copy import deepcopy
from unittest.mock import patch

import pytest

from services.ax import evidence as module
from services.ax.workflow import execute
from services.x1_consumer.sessions import SessionError


PROJECT = {
    'catalog_id': 'edition:1', 'assessment_binding': {'site_id': 'site'},
    'basic_information': {'fields': {'구역명칭': '사업', '시도': '서울특별시', '시군구': '구로구'}},
    'observations': [{'field': 'development_plan', 'value': 'observed', 'edition': 'v1'}],
    'unavailable_fields': ['construction_contract'],
    'identification': {'relationships': []},
}
SOURCE = {'snapshot_id': 'snapshot', 'project_review': PROJECT}
ENVELOPE = {'session_id': 'session', 'event_version': 2,
            'view': {'source': SOURCE, 'request': {'plan': {'site_id': 'site'}}}}


class Store:
    reverse = None

    def __init__(self):
        self.envelope = deepcopy(ENVELOPE)

    def get(self, _):
        return deepcopy(self.envelope)


def run(store, fields):
    return execute(store, 'session', {'operation_id': 'one', 'intent': {
        'path': 'evidence', 'catalog_id': 'edition:1', 'required_fields': fields}})


def test_evidence_retrieval_missing_and_session_safety():
    store = Store()
    before = deepcopy(store.envelope)
    with patch.object(module, 'inspect_project', return_value=({'response': deepcopy(SOURCE)}, {})), \
         patch.object(module, 'retained_reference_search', return_value={
             'items': [{'record_id': 'r', 'edition': 'v1'}], 'truncated': False}):
        result = run(store, ['development_plan', 'construction_contract', 'unknown_field'])
    assert result['project_review']['observations'][0]['value'] == 'observed'
    assert result['disclosures']['items'][0]['relationship'] == 'unverified'
    assert result['missing_fields'] == ['construction_contract', 'unknown_field']
    assert result['unsupported_fields'] == ['unknown_field']
    assert store.envelope == before


def test_market_uses_existing_match_and_model_join():
    class DB:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, *args): pass

    rows = [{'name': '사업', 'address': '서울특별시 구로구 고척동 1', 'models': [{'model': '01'}]},
            {'name': '사업', 'address': '서울특별시 구로구 고척동 2', 'models': []}]
    supply = {'state': 'partial', 'count': 2, 'rows': rows}
    with patch.object(module, 'database_mode', return_value=True), \
         patch.object(module, 'connection', return_value=DB()), \
         patch.object(module, 'scoped_editions', return_value={}), \
         patch.object(module, 'pinned_sources', return_value={'housing_models': {'edition_id': 'v'}}), \
         patch.object(module, 'regional_observations', return_value=(supply, {})):
        result = module.market_candidates(['사업'], ['서울특별시 구로구 고척동 1'], '서울특별시 구로구')
    assert result['match_status'] == 'ambiguous'
    assert result['candidates'][0]['models'] == [{'model': '01'}]
    assert all(row['relationship'] == 'unverified' for row in result['candidates'])


def test_binding_and_concurrent_change_rejected():
    store = Store()
    store.envelope['view']['request']['plan']['site_id'] = 'another'
    with pytest.raises(SessionError, match='ax_project_binding_mismatch'):
        run(store, ['development_plan'])
    store = Store()
    def change(_):
        store.envelope['event_version'] += 1
        return {'response': deepcopy(SOURCE)}, {}
    with patch.object(module, 'inspect_project', side_effect=change):
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            run(store, ['development_plan'])


@pytest.mark.parametrize('observation', ['available', 'mismatched', 'failed'])
def test_integrated_review_reads_spatial_once_and_keeps_development_inputs(monkeypatch, observation):
    from services.ax import review as integrated

    envelope = deepcopy(ENVELOPE)
    plan = envelope['view']['request']['plan']
    plan['areas'] = {'legal_site_area_m2': None}
    session_before = deepcopy(envelope)
    calls = []

    def observe(catalog_id):
        calls.append(catalog_id)
        if observation == 'failed':
            raise RuntimeError('spatial unavailable')
        return {
            'catalog_id': catalog_id if observation == 'available' else 'other:1',
            'catalog_edition': 'edition', 'state': 'ready',
            'boundary': {'area_m2': 1200, 'scope': 'reference_boundary', 'source_version': 'ned-v1'},
            'parcels': {'observed_count': 2, 'intersection_area_sum_m2': 800, 'coverage': 'unknown',
                        'state': 'partial', 'scope': 'positive_area_reference_intersection'},
            'zoning': {'scope': 'reference_boundary', 'state': 'ok', 'classifications': ['준주거지역']},
        }

    monkeypatch.setattr(integrated, 'project_spatial_evidence', observe)
    for name in ('collect', 'evidence', 'diagnose', 'pf_reference'):
        monkeypatch.setattr(integrated, name, lambda *args, **kwargs: {})
    from types import SimpleNamespace
    economics = {'rows': [{'metric': 'revenue', 'value': 1}, {'metric': 'cost_before_finance', 'value': 2}]}
    baseline = SimpleNamespace(result={}, provenance={'origin': 'canonical'}, reference={},
                               check_binding=lambda store, bound: None)
    monkeypatch.setattr(integrated, 'review_baseline', lambda *args: baseline)
    monkeypatch.setattr(integrated, 'finance_section', lambda *args, **kwargs: economics)
    result = integrated.review(SimpleNamespace(store=object()), None, envelope, 'op', {'path': 'review'})
    rendered = integrated.report(result['snapshot'])
    table = next(table for table in rendered['tables'] if table['id'] == 'development_conditions')
    rows = {row['field']: row for row in table['rows']}
    assert calls == ['edition:1']
    assert envelope == session_before
    assert rows['legal_site_area_m2']['value'] is None
    assert result['snapshot']['sections']['economics']['rows'] == economics['rows']
    if observation == 'available':
        assert rows['reference_boundary_area_m2']['value'] == 1200
        assert rows['reference_boundary_area_m2']['status'] == 'reference_only'
        assert rows['parcel_intersection_area_sum_m2']['value'] == 800
        assert rows['parcel_intersection_area_sum_m2']['observation_state'] == 'partial'
        assert rows['reference_zoning']['value'] == ['준주거지역']
    else:
        assert 'reference_boundary_area_m2' not in rows
