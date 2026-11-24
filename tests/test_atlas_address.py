from urllib.error import HTTPError

import pytest

from services.review_ui.atlas_address import search_response


@pytest.mark.parametrize(('provider_status', 'state', 'reason'), [
    (401, 'address_service_unavailable', 'access_denied'),
    (403, 'address_service_unavailable', 'access_denied'),
    (429, 'address_retryable', 'rate_limited'),
    (503, 'address_retryable', 'provider_http_failure'),
])
def test_road_provider_failure_is_distinct(provider_status, state, reason):
    def provider(_):
        raise HTTPError('https://example.com', provider_status, 'test', None, None)

    status, body = search_response(None, '서울특별시 종로구 세종대로 209', provider)
    assert status == 200 and body['state'] == state and body['reason'] == reason and body['features'] == []


@pytest.mark.parametrize(('rows', 'state'), [([], 'unmatched'), (None, 'unmatched'),
                                               ({}, 'address_service_unavailable'), ('', 'address_service_unavailable')])
def test_only_actual_empty_road_rows_count_as_no_matches(rows, state):
    def provider(_):
        return {'results': {'common': {'errorCode': '0'}, 'juso': rows}}

    status, body = search_response(None, '서울특별시 종로구 세종대로 209', provider)
    assert status == 200 and body['state'] == state
