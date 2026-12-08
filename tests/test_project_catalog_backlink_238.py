"""#238 같은 사업이 여러 카탈로그 판본에 검증돼 있을 때 site_id 역참조: 활성 판본의 연결이 하나일 때만 해소한다."""
from contextlib import contextmanager

import pytest

from services.review_ui import project_review
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.x1_consumer.sessions import SessionError

OLD, NEW, OTHER = ('molit:15160169:' + c * 64 for c in 'abc')


@pytest.fixture
def backlinks(monkeypatch):
    state = {'rows': [], 'active': NEW}

    @contextmanager
    def connection():
        yield object()

    def active(_db):
        if state['active'] is None:
            raise InventoryUnavailable('catalog_edition_unavailable')
        return [], {}, state['active'], {}

    monkeypatch.setattr(project_review, 'database_mode', lambda: True)
    monkeypatch.setattr(project_review, 'connection', connection)
    monkeypatch.setattr(project_review, 'reviewed_site_backlinks', lambda _db, _site: state['rows'])
    monkeypatch.setattr(project_review, 'catalog_snapshot', active)
    return state


def test_single_link_is_unchanged(backlinks):
    backlinks['rows'] = [(f'{OLD}:7',)]
    assert project_review.project_catalog_id('site-1') == f'{OLD}:7'


def test_multiple_editions_resolve_to_the_active_edition_link(backlinks):
    backlinks['rows'] = [(f'{OLD}:7',), (f'{NEW}:9',)]
    assert project_review.project_catalog_id('site-1') == f'{NEW}:9'


@pytest.mark.parametrize('rows,active', [
    ([(f'{OLD}:7',), (f'{OTHER}:9',)], NEW),            # 활성 판본에 연결 없음: 임의 선택 금지
    ([(f'{NEW}:7',), (f'{NEW}:9',)], NEW),              # 같은 판본 안 복수 연결: 상충
    ([(f'{OLD}:7',), (f'{NEW}:9',)], None),             # 활성 판본 확인 불가
])
def test_unresolvable_multiple_links_still_conflict(backlinks, rows, active):
    backlinks.update(rows=rows, active=active)
    with pytest.raises(SessionError) as error:
        project_review.project_catalog_id('site-1')
    assert (error.value.code, error.value.status) == ('project_catalog_binding_changed', 409)


def test_saved_catalog_ids_bypass_the_lookup(backlinks):
    assert project_review.project_catalog_id(f'catalog:{OLD}:7') == f'{OLD}:7'
