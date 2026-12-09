"""#247 운영 조회의 DB 조건별 응답: 미설정·접속 실패·잘못된 모드는 명시적 자료 불가이고, 파일(CSV)이나 합성 자료로
대신 답하지 않는다. 정상 DB의 빈 결과는 실패와 구분된다.

DB 미설정·접속 불가는 모의 없이 실제 연결 경로로 확인한다(127.0.0.1:1은 즉시 거절된다).
"""
from types import SimpleNamespace

import pytest

from services.review_ui.server import Handler

CATALOG = '/api/atlas/catalog?page_size=1'
SITE_SOURCE = '/api/review/project-source?site_id=seoul:OA-22856:1081'
PROJECTS = '/api/atlas/projects'
UNREACHABLE = 'postgresql://reader:unused@127.0.0.1:1/source_geo'


def get(path):
    handler = Handler.__new__(Handler)
    handler.server = SimpleNamespace()  # do_GET이 server의 인증 진입 설정을 읽는다
    handler.path = path
    handler.check_origin = lambda: None
    handler.respond = lambda status, body: (status, body)
    return handler.do_GET()


@pytest.fixture
def mode(monkeypatch):
    def configure(value=None, dsn=None):
        for key in ('URF_SOURCE_GEO_MODE', 'URF_SOURCE_GEO_POSTGRES_DSN', 'URF_SOURCE_GEO_POSTGRES_DSN_FILE'):
            monkeypatch.delenv(key, raising=False)
        if value is not None:
            monkeypatch.setenv('URF_SOURCE_GEO_MODE', value)
        if dsn is not None:
            monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', dsn)
    return configure


@pytest.mark.parametrize('value,dsn', [
    (None, None),                    # 서버 기본값(postgres)인데 DSN 없음
    ('postgres', None),              # DB 미설정
    ('postgres', UNREACHABLE),       # DB 접속 실패
    ('bogus', None),                 # 잘못된 모드는 조용히 파일로 떨어지지 않는다
])
def test_unconfigured_or_failed_database_is_explicitly_unavailable(mode, value, dsn):
    mode(value, dsn)
    assert get(CATALOG) == (503, {'error': 'catalog_unavailable'})
    assert get(PROJECTS) == (503, {'error': 'atlas_projects_unavailable'})
    assert get(SITE_SOURCE) == (503, {'error': 'project_evidence_unavailable'})


def test_file_mode_never_answers_catalog_from_csv(mode):
    mode('file')
    assert get(CATALOG) == (503, {'error': 'catalog_unavailable'})
    # 사업지 역참조도 파일로 추정하지 않고 자료 없음으로 답한다.
    assert get(SITE_SOURCE) == (404, {'error': 'project_review_unavailable'})


def test_healthy_database_empty_result_is_not_a_failure(mode, monkeypatch):
    mode('postgres', UNREACHABLE)
    empty = {'state': 'empty', 'total': 0, 'records': []}
    monkeypatch.setattr('services.review_ui.source_geo_postgres.catalog', lambda query: empty)
    assert get(CATALOG) == (200, empty)


def test_database_invalid_query_and_internal_failure_stay_distinct(mode, monkeypatch):
    mode('postgres', UNREACHABLE)

    def invalid(query):
        raise ValueError('invalid_catalog_query')

    def broken(query):
        raise OSError('database went away')

    monkeypatch.setattr('services.review_ui.source_geo_postgres.catalog', invalid)
    assert get(CATALOG) == (400, {'error': 'invalid_catalog_query'})
    monkeypatch.setattr('services.review_ui.source_geo_postgres.catalog', broken)
    assert get(CATALOG) == (503, {'error': 'catalog_unavailable'})


def test_offline_r5_example_reports_unavailable_source_instead_of_crashing(mode):
    """기록 자료를 읽을 수 없는 DB 모드에서 R5 예시는 TypeError(500)가 아니라 명시적 자료 불가 오류다."""
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionError

    mode('postgres')
    with pytest.raises(SessionError, match='r5_recorded_source_unavailable'):
        build_pipeline('r5_gocheok_hybrid', calculate=False)
