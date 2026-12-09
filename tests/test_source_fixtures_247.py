"""#247 제품 서버의 원천 사례: 보존 기록(recorded)만 공급하고, 합성(mock)·장애 시뮬레이션 사례는
`URF_ENABLE_SOURCE_FIXTURES=1`을 명시한 시험·데모에서만 열린다.

장애 시뮬레이션 사례는 실제 조회 결과가 아니므로 제품 서버가 기본으로 내놓으면 합성 자료가 실제 자료처럼
보일 수 있다. 닫힌 상태는 '없는 사례'(400)와 구분되는 404 `source_fixture_disabled`다.
"""
from types import SimpleNamespace

import pytest

from services.review_ui.server import Handler
from services.review_ui.sources import CASES, inspect

SIMULATED = [case for case in CASES if case != 'recorded']


def get(path):
    handler = Handler.__new__(Handler)
    handler.server = SimpleNamespace()
    handler.path = path
    handler.check_origin = lambda: None
    handler.respond = lambda status, body: (status, body)
    return handler.do_GET()


@pytest.fixture
def closed(monkeypatch):
    monkeypatch.delenv('URF_ENABLE_SOURCE_FIXTURES', raising=False)


@pytest.mark.parametrize('case', SIMULATED)
def test_product_server_does_not_supply_simulated_cases(closed, case):
    assert get(f'/api/review/source?case={case}') == (404, {'error': 'source_fixture_disabled'})


def test_unknown_case_is_still_a_bad_request_not_a_closed_fixture(closed):
    assert get('/api/review/source?case=nope') == (400, {'error': 'invalid_source_case'})


def test_recorded_case_is_unaffected_when_fixtures_are_closed(closed):
    status, body = get('/api/review/source?case=recorded')
    assert status == 200
    assert body['fixture_case'] == 'recorded' and body['simulated'] is False


@pytest.mark.parametrize('value', ['', '0', 'true', 'yes'])
def test_only_the_literal_one_opens_fixtures(monkeypatch, value):
    monkeypatch.setenv('URF_ENABLE_SOURCE_FIXTURES', value)
    with pytest.raises(ValueError, match='source_fixture_disabled'):
        inspect('mock')


@pytest.mark.parametrize('case', SIMULATED)
def test_explicit_opt_in_restores_simulated_cases_for_tests(monkeypatch, case):
    monkeypatch.setenv('URF_ENABLE_SOURCE_FIXTURES', '1')
    status, body = get(f'/api/review/source?case={case}')
    assert status == 200
    assert body['fixture_case'] == case
    assert body['simulated'] is (case != 'mock')


def test_selection_with_closed_case_is_rejected_before_a_session_is_built(closed):
    from services.review_ui.selection import select_source
    from services.x1_consumer.sessions import SessionError
    with pytest.raises(SessionError):
        select_source({'source_case': 'mock', 'source_snapshot': '0' * 64, 'site_id': 'mock:demo-1',
                       'use_fallback': False, 'confirm_assumptions': True})
