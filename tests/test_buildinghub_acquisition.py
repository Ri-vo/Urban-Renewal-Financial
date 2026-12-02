from datetime import date
import json
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from services.review_ui import buildinghub_acquisition as service

PNU = '1111010100100010000'


@pytest.fixture(autouse=True)
def clear_cache():
    service._cache.clear()
    service._last_refresh.clear()
    yield
    service._cache.clear()
    service._last_refresh.clear()


def row(record_id='a', sha='a', approval='2000-12-31', pnu=PNU):
    return {'pnu': pnu, 'operation': 'register_title', 'record_id': record_id,
            'entity': 'register', 'level': 'building', 'dates': {'useAprDay': approval},
            'provenance': {'row_sha256': sha}}


def event(page=1, total=1, outcome='success'):
    return {'outcome': outcome, 'pagination': {'page': page, 'page_size': 20, 'total': total}}


def test_cache_reuse_refresh_and_age():
    with patch.object(service.hub, 'probe', return_value=(event(), [row()])) as probe, \
            patch.object(service, 'recorded', return_value=([], 'available')):
        body = {'pnus': [PNU, PNU]}
        first = service.query(body, today=date(2025, 12, 30))
        second = service.query(body, today=date(2025, 12, 31))
        refreshed = service.query({**body, 'refresh': True}, today=date(2025, 12, 31))
        repeated_refresh = service.query({**body, 'refresh': True}, today=date(2025, 12, 31))
    assert probe.call_count == 2
    assert len(first['results']) == 1
    assert first['results'][0]['records'][0]['building_age_years'] == 24
    assert second['results'][0]['records'][0]['building_age_years'] == 25
    assert second['results'][0]['cache'] == 'hit'
    assert refreshed['results'][0]['cache'] == 'miss'
    assert repeated_refresh['results'][0]['cache'] == 'hit'


def test_partial_pages_and_conflict_are_preserved():
    pages = [(event(total=21), [row(str(i), str(i)) for i in range(20)]),
             (event(2, 21), [row('0', 'changed')])]
    with patch.object(service.hub, 'probe', side_effect=pages):
        result = service.acquire_one(PNU, 'register_title')
    assert result['complete']
    assert result['conflicting_records']
    assert len(result['records']) == 21


def test_duplicate_deduplication_and_nonmatching_parcel_is_partial():
    with patch.object(service.hub, 'probe', return_value=(event(total=2), [row(), row()])):
        result = service.acquire_one(PNU, 'register_title')
    assert len(result['records']) == 1
    assert not result['conflicting_records']
    service._cache.clear()
    with patch.object(service.hub, 'probe', return_value=(event(total=2), [row(), row('b', 'b', pnu='1111010100100020000')])):
        result = service.acquire_one(PNU, 'register_title')
    assert not result['complete']
    assert result['off_parcel_records'] == 1
    assert len(result['records']) == 1


def test_valid_empty_and_authentication_failure_remain_distinct():
    with patch.object(service.hub, 'probe', return_value=(event(total=0, outcome='empty'), [])):
        empty = service.acquire_one(PNU, 'register_title')
    service._cache.clear()
    with patch.object(service.hub, 'probe', return_value=({'outcome': 'authentication_failure', 'pagination': None}, [])):
        denied = service.acquire_one(PNU, 'register_title')
    assert empty['complete'] and empty['outcomes'] == ['empty']
    assert not denied['complete'] and denied['outcomes'] == ['authentication_failure']


def test_failure_and_partial_rows_are_not_empty_success():
    first = (event(total=21), [row(str(i), str(i)) for i in range(20)])
    failed = ({'outcome': 'quota_failure', 'pagination': None}, [])
    with patch.object(service.hub, 'probe', side_effect=[first, failed]):
        result = service.acquire_one(PNU, 'register_title')
    assert not result['complete']
    assert result['outcomes'] == ['success', 'quota_failure']
    assert len(result['records']) == 20


def test_future_and_missing_approval_do_not_derive_existing_age():
    future = service.observed_record(row(approval='2030-01-01'), date(2025, 1, 1))
    assert future['building_age_years'] is None
    assert future['observation_kind'] == 'register_approval_unknown'
    permit = service.observed_record({**row(), 'entity': 'building_permit'}, date(2025, 1, 1))
    assert permit['observation_kind'] == 'permit_or_approval_not_existing_building'
    assert permit['building_age_years'] is None


def test_saved_partial_record_is_presented_with_its_own_snapshot():
    from pathlib import Path
    path = Path('services/review_ui/data/gocheok4_buildinghub_20261122.json')
    capture = json.loads(path.read_text(encoding='utf-8'))
    page = next(p for p in capture['pages'] if p['records'])
    source = page['records'][0]
    saved = {'snapshot_id': 'saved-snapshot', 'pnu': source['pnu'], 'record': source,
             'retrieved_at': page['retrieved_at']}
    result = service.recorded_observation(saved, source['operation'], date(2026, 12, 2))
    assert result['snapshot_id'] == 'saved-snapshot'
    assert result['record']['values'] == source['values']
    assert result['record']['provenance']['retrieved_at'] == page['retrieved_at']
    assert result['record']['level'] == service.hub.OPS[source['operation']][2]


def test_http_routes_and_api_failure_do_not_block_spatial_summary():
    from services.review_ui.server import Handler
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}'
    def post(path, body):
        request = Request(url + path, json.dumps(body).encode(), {'Content-Type': 'application/json'})
        with urlopen(request, timeout=5) as response:
            return json.load(response)
    try:
        with patch.object(service.hub, 'probe', return_value=({'outcome': 'quota_failure', 'pagination': None}, [])), \
                patch.object(service, 'recorded', return_value=([], 'unavailable')):
            result = post('/api/atlas/buildinghub', {'pnus': [PNU]})
        assert result['results'][0]['outcomes'] == ['quota_failure']
        assert result['recorded_evidence_state'] == 'unavailable'
        with patch('services.review_ui.source_geo_postgres.database_mode', return_value=True), \
                patch('services.review_ui.spatial_summary.summary_body', return_value={'parcel_count': 1}):
            assert post('/api/atlas/spatial-summary', {'pnus': [PNU]})['parcel_count'] == 1
        with pytest.raises(HTTPError) as invalid:
            post('/api/atlas/buildinghub', {'pnus': ['bad']})
        assert invalid.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)


@pytest.mark.parametrize('body', [{}, {'pnus': [PNU], 'operation': []},
    {'pnus': [PNU] * 6}, {'pnus': ['bad']}, {'pnus': [PNU], 'refresh': 1}])
def test_invalid_requests(body):
    with pytest.raises(ValueError):
        service.query(body)
