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
