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


def test_selection_with_closed_case_is_rejected_with_the_closed_code(monkeypatch):
    """유효한 snapshot을 쓰므로, 잠금이 없으면 이 입력은 세션 선택에 성공한다(고치기 전에는 실패하는 시험)."""
    from services.review_ui.selection import select_source
    from services.x1_consumer.sessions import SessionError
    monkeypatch.setenv('URF_ENABLE_SOURCE_FIXTURES', '1')
    source = inspect('mock')['response']
    body = {'source_case': 'mock', 'source_snapshot': source['snapshot_id'], 'site_id': source['records'][0]['site_id'],
            'use_fallback': False, 'confirm_assumptions': True}
    selected, _ = select_source(body)
    assert selected['mode'] == 'mock'
    monkeypatch.delenv('URF_ENABLE_SOURCE_FIXTURES')
    with pytest.raises(SessionError) as closed_error:
        select_source(body)
    assert (closed_error.value.code, closed_error.value.status) == ('source_fixture_disabled', 404)
    with pytest.raises(SessionError) as unknown_error:
        select_source({**body, 'source_case': 'nope'})
    assert (unknown_error.value.code, unknown_error.value.status) == ('invalid_source_case', 400)


# --- x1 경로: 같은 합성 사업지(`mock:demo-1`)를 내보내는 다른 진입점도 같은 잠금을 따른다 ---
from services.review_ui.server import Handler as ProductHandler
from services.x1_consumer.factory import CASES as X1_CASES, MOCK_SITE_CASES

NOT_SYNTHETIC_SITE = [case for case in X1_CASES if case not in MOCK_SITE_CASES]


def x1_example(case):
    handler = ProductHandler.__new__(ProductHandler)
    handler.server = SimpleNamespace()
    handler.path = f'/api/x1/examples?case={case}'
    handler.check_origin = lambda: None
    captured = []
    handler.respond = lambda status, body: captured.append((status, body))
    handler.do_GET()
    return captured[-1]


def x1_create(case):
    from services.x1_consumer.sessions import SessionStore, SessionError
    from services.x1_consumer.factory import guarded_pipeline
    store = SessionStore(lambda name: guarded_pipeline(name, calculate=False))
    try:
        return 201, store.create(case)
    except SessionError as error:
        return error.status, {'error': error.code}


@pytest.mark.parametrize('case', MOCK_SITE_CASES)
def test_x1_synthetic_site_cases_are_closed_by_default(closed, case):
    assert x1_example(case) == (404, {'error': 'source_fixture_disabled'})
    assert x1_create(case) == (404, {'error': 'source_fixture_disabled'})


@pytest.mark.parametrize('case', MOCK_SITE_CASES)
def test_x1_synthetic_site_cases_open_only_with_the_explicit_switch(monkeypatch, case):
    monkeypatch.setenv('URF_ENABLE_SOURCE_FIXTURES', '1')
    assert x1_example(case)[0] == 200
    assert x1_create(case)[0] == 201


@pytest.mark.parametrize('case', NOT_SYNTHETIC_SITE)
def test_x1_cases_without_a_synthetic_site_stay_available_when_closed(closed, case):
    if case == 'r5_gocheok_hybrid':
        pytest.skip('r5 입력 자료가 필요한 오프라인 시나리오(이 잠금과 무관)')
    assert x1_example(case)[0] == 200
    assert x1_create(case)[0] == 201


def test_x1_unknown_example_is_still_a_bad_request(closed):
    assert x1_example('nope') == (400, {'error': 'invalid_example_request'})
