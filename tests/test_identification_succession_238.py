"""#238/#307 검증된 동일 사업지에 한한 R6/R8 근거의 조건부 참조(승계): 과거 참고자료로만 제공하고 현재 관계로 격상하지 않는다."""
import pytest

from services.data_adapter.service import digest
from services.review_ui import identification
from services.source_geo.site_identity import CatalogScope

LEGACY, NEW = ('molit:15160169:' + c * 64 for c in 'ab')
AUTH = 'seoul_cleanup'


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class Db:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=None):
        assert 'site_identity_links' in sql and params == ([NEW, LEGACY],)
        return Rows(self.rows)


def link(edition, site, row, *, official='530900000056X73', authority=AUTH, raw=None, stored=None):
    raw = raw if raw is not None else {'사업명': f'{edition[-4:]}:{row}'}
    attrs = {'official_project_id': official, 'official_authority': authority,
             'catalog_raw_digest': stored if stored is not None else digest(raw)}
    return (edition, site, f'{edition}:{row}', attrs, raw)


def legacy_result(*rows):
    return {'results': list(rows), 'by_catalog': {f'{LEGACY}:7': list(range(len(rows)))}}


def evidence(dataset, status):
    return {'dataset': dataset, 'edition': 'e', 'record_id': '1', 'status': status, 'candidates': [],
            'source_status': 'reference_unverified', 'provenance': {'k': 1}, 'official_identifiers': [],
            'observation': None}


@pytest.fixture
def previous(monkeypatch):
    calls = []

    def load(db, *, scope, include_r6, include_r8, **_):
        calls.append((scope.editions, include_r6, include_r8))
        if state['error']:
            raise ValueError('catalog_edition_missing_or_empty')
        return state['result']

    state = {'error': False, 'result': legacy_result(
        evidence('r6:review', 'supported'), evidence('r8:membership', 'verified'), evidence('pf:site', 'candidate'))}
    monkeypatch.setattr(identification, 'load_and_identify', load)
    state['calls'] = calls
    return state


def succession(rows):
    return identification._succession(Db(rows), NEW, LEGACY)


def test_reviewed_same_project_offers_legacy_r6_r8_as_reference_only(previous):
    result = succession([link(LEGACY, 's1', 7), link(NEW, 's1', 3)])
    assert previous['calls'] == [((LEGACY,), True, True)]
    entry = result[f'{NEW}:3']
    assert entry['from_catalog_id'] == f'{LEGACY}:7' and entry['from_edition'] == LEGACY
    assert [row['dataset'] for row in entry['rows']] == ['r6:review', 'r8:membership']   # PF 등 다른 관측은 승계 대상이 아니다
    assert entry['basis']['official_project_id'] == '530900000056X73' and entry['basis']['site_id'] == 's1'


@pytest.mark.parametrize('rows', [
    pytest.param([link(LEGACY, 's1', 7), link(NEW, 's2', 3)], id='같은 사업지로 검토되지 않은 이름 유사'),
    pytest.param([link(LEGACY, 's1', 7), link(NEW, 's1', 3, official='other')], id='공식 사업 식별자 불일치'),
    pytest.param([link(LEGACY, 's1', 7), link(NEW, 's1', 3, authority='other_registry')], id='기관 불일치'),
    pytest.param([link(LEGACY, 's1', 7, authority=None), link(NEW, 's1', 3, authority=None)], id='양쪽 기관 미확인(None)'),
    pytest.param([link(LEGACY, 's1', 7, authority='  '), link(NEW, 's1', 3, authority='  ')], id='양쪽 기관 빈 값'),
    pytest.param([link(LEGACY, 's1', 7, authority=None), link(NEW, 's1', 3)], id='한쪽만 기관 미확인'),
    pytest.param([link(LEGACY, 's1', 7), link(NEW, 's1', 3, stored='0' * 64)], id='원본 행 해시 불일치(무결성)'),
    pytest.param([link(LEGACY, 's1', 7), link(NEW, 's1', 3), link(NEW, 's1', 4)], id='새 판본에서 한 사업지에 복수 행'),
    pytest.param([link(LEGACY, 's1', 7), link(LEGACY, 's1', 8), link(NEW, 's1', 3)], id='옛 판본에서 한 사업지에 복수 행'),
    pytest.param([link(LEGACY, 's1', 7), link(LEGACY, 's2', 7), link(NEW, 's1', 3)], id='옛 행이 두 사업지에 연결'),
    pytest.param([link(NEW, 's1', 3)], id='옛 판본 연결 없음'),
    pytest.param([link(LEGACY, 's1', 7), link(LEGACY, 's2', 8), link(NEW, 's1', 3), link(NEW, 's2', 3)], id='새 행이 두 사업지에 연결'),
])
def test_unverified_or_ambiguous_links_offer_nothing(previous, rows):
    assert succession(rows) == {}


def test_unloadable_legacy_edition_offers_nothing_instead_of_a_partial_result(previous):
    previous['error'] = True
    assert succession([link(LEGACY, 's1', 7), link(NEW, 's1', 3)]) == {}


def test_references_are_never_current_relationships(monkeypatch, previous):
    entry = succession([link(LEGACY, 's1', 7), link(NEW, 's1', 3)])
    value = {'catalog_editions': [NEW], 'results': [], 'by_catalog': {}, 'succession': entry}
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    monkeypatch.delenv('URF_IDENTIFICATION_SNAPSHOT_FILE', raising=False)
    monkeypatch.setattr(identification, '_cache', identification.OrderedDict())
    monkeypatch.setattr(identification, '_load', lambda edition: value)
    snapshot = identification.project_relationships(f'{NEW}:3')
    assert snapshot['relationships'] == []                          # 현재 판본의 관계로 들어가지 않는다
    references = snapshot['historical_references']
    assert [row['dataset'] for row in references] == ['r6:review', 'r8:membership']
    assert {row['status'] for row in references} == {'historical_reference'}
    assert [row['retained_status'] for row in references] == ['supported', 'verified']   # 원래 상태는 보존
    context = references[0]['succession']
    assert context['scope_revalidated'] is False and context['current_use'] == 'reference_only'
    assert context['from_catalog_id'] == f'{LEGACY}:7'
    other = identification.project_relationships(f'{NEW}:4')
    assert 'historical_references' not in other


def test_consumers_of_verified_r8_rows_do_not_see_references(monkeypatch, previous):
    from services.review_ui import project_regulatory
    rows = [dict(row, status='historical_reference') for row in previous['result']['results']]
    project = {'identification': {'location': {}, 'relationships': [], 'historical_references': rows}, 'regional_evidence': {},
               'catalog_id': f'{NEW}:3'}
    location, parcels = project_regulatory._parcel_references(project)
    assert parcels == []


def test_scope_uses_exact_edition(previous):
    assert CatalogScope((LEGACY,)).editions == (LEGACY,)
