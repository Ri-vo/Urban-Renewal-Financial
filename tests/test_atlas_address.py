import base64
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from services.review_ui.atlas_address import official_address_search, parse_search, search_response
from tests.atlas_parcel_fixture import GYEONGGI, InProcessHandler, exchange


@pytest.mark.parametrize(('provider_status', 'state', 'reason'), [
    (401, 'address_service_unavailable', 'access_denied'),
    (403, 'address_service_unavailable', 'access_denied'),
    (429, 'address_retryable', 'rate_limited'),
    (503, 'address_retryable', 'provider_http_failure'),
])
def test_road_provider_failure_is_distinct(provider_status, state, reason):
    def provider(_, page):
        raise HTTPError('https://example.com', provider_status, 'test', None, None)

    status, body = search_response(None, '서울특별시 종로구 세종대로 209', provider)
    assert status == 200 and body['state'] == state and body['reason'] == reason and body['features'] == []


@pytest.mark.parametrize(('rows', 'state'), [([], 'unmatched'), (None, 'unmatched'),
                                               ({}, 'address_service_unavailable'), ('', 'address_service_unavailable')])
def test_only_actual_empty_road_rows_count_as_no_matches(rows, state):
    def provider(_, page):
        return {'results': {'common': {'errorCode': '0', 'totalCount': '0', 'currentPage': page, 'countPerPage': 20}, 'juso': rows}}

    status, body = search_response(None, '서울특별시 종로구 세종대로 209', provider)
    assert status == 200 and body['state'] == state


def test_road_pages_keep_provider_counts_and_pnu_until_exhausted():
    keyword = '세종대로 209'
    pages = []
    class Handler(InProcessHandler):
        def atlas_address_search(self, q, page):
            assert q == keyword
            pages.append(page)
            candidate = dict(roadAddr=keyword, jibunAddr='합성 지번', admCd=GYEONGGI[:10],
                             mtYn='0', lnbrMnnm='123', lnbrSlno='4')
            common = dict(errorCode='0', totalCount='21', currentPage=page, countPerPage='20')
            return {'results': {'common': common, 'juso': [candidate] * {1: 20, 2: 1, 3: 0}[page]}}

    def request(**params):
        response = exchange('/api/atlas/address-search?' + urlencode(params), 8767, handler=Handler)
        assert response['status'] == 200
        return json.loads(base64.b64decode(response['body']))

    first = request(q=keyword)
    assert pages == [1]
    assert len(first['candidates']) == 20
    assert first['pagination'] == dict(page=1, page_size=20, total_count=21, has_next=True)
    second = request(q=keyword, page=2)
    assert second['state'] == 'candidates' and second['candidates'][0]['pnu'] == GYEONGGI
    assert second['pagination'] == dict(page=2, page_size=20, total_count=21, has_next=False)
    chosen = request(pnu=second['candidates'][0]['pnu'])
    assert chosen['features'][0]['properties']['pnu'] == GYEONGGI
    exhausted = request(q=keyword, page=3)
    assert exhausted['state'] == 'address_page_exhausted' and exhausted['pagination']['total_count'] == 21
    assert pages == [1, 2, 3]


@pytest.mark.parametrize('raw', ['0', '-1', '1.5', '1&page=2', '', '1000000000'])
def test_invalid_page_fails_before_provider_request(raw):
    with pytest.raises(ValueError, match='invalid_address_query'):
        parse_search(f'q=road&page={raw}')


def test_official_request_uses_requested_page_at_fixed_limit(monkeypatch):
    from io import BytesIO

    def opener(request, *, timeout):
        params = parse_qs(urlsplit(request.full_url).query)
        assert params['currentPage'] == ['2'] and params['countPerPage'] == ['20']
        assert params['keyword'] == ['세종대로 209'] and timeout == 4
        return BytesIO(b'{}')
    monkeypatch.setenv('ATLAS_JUSO_SEARCH_KEY', 'fixture')
    monkeypatch.delenv('road_add_search_api', raising=False)
    monkeypatch.setattr('services.review_ui.atlas_address.urlopen', opener)
    assert official_address_search('세종대로 209', 2) == {}


@pytest.mark.parametrize(('code', 'returned_page', 'state'), [
    ('E0015', 2, 'address_search_limit'), ('0', 1, 'address_service_unavailable'),
])
def test_range_limit_and_invalid_provider_page_are_distinct(code, returned_page, state):
    def provider(_, page):
        return {'results': {'common': dict(errorCode=code, totalCount='0', currentPage=returned_page,
                                           countPerPage=20), 'juso': []}}
    assert search_response(None, '세종대로 209', provider, page=2)[1]['state'] == state
