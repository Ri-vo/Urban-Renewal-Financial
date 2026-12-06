import pytest

from services.data_adapter.service import digest
from services.source_geo.site_identity import (CandidateSignals, CatalogScope, SiteRef,
    build_candidate_index, candidate_sites, find_candidates, resolve_site, resolve_sites)


class FakeDatabase:
    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    def execute(self, sql, params):
        self.calls += 1
        editions, catalogs, sites, officials = params
        self.result = [row for row in self.rows if row[0] in editions and (
            row[2] in catalogs or row[1] in sites or row[4].get('official_project_id') in officials)]
        return self

    def fetchall(self):
        return self.result


def link(edition, site, ordinal, official='id', status='reviewed_project_identity', **extra):
    raw = {'name': '고척4'}
    attrs = {'official_project_id': official, 'official_authority': 'seoul',
             'catalog_raw_digest': digest(raw), 'evidence_snapshot': 'packet-1', **extra}
    return edition, site, f'{edition}:{ordinal}', status, attrs, raw


def test_batch_scope_namespaces_order_and_integrity():
    rows = [link('v1', 'site', 1), link('v2', 'site', 2, evidence_snapshot='packet-2'),
            link('v1', 'id', 3, 'other')]
    db = FakeDatabase(rows)
    scope = CatalogScope(('v1', 'v2'))
    refs = [SiteRef('internal', 'site'), SiteRef('official', 'id', 'seoul'),
            SiteRef('internal', 'missing'), SiteRef('internal', 'site')]
    result = resolve_sites(db, refs, scope=scope)
    assert db.calls == 1
    assert [item.status for item in result] == ['verified', 'verified', 'missing', 'verified']
    assert result[0] == result[3] == resolve_site(db, refs[0], scope=scope)
    assert [item['evidence']['evidence_snapshot'] for item in result[0].links] == ['packet-1', 'packet-2']
    assert resolve_site(db, SiteRef('official', 'id', 'busan'), scope=scope).status == 'missing'
    assert len(resolve_site(db, refs[0], scope=CatalogScope(('v1',))).links) == 1
    broken = list(rows[0]); broken[4] = {**broken[4], 'catalog_raw_digest': 'wrong'}
    with pytest.raises(ValueError, match='integrity'):
        resolve_site(FakeDatabase([tuple(broken)]), refs[0], scope=scope)
    with pytest.raises(ValueError, match='authority'):
        SiteRef('official', 'id')


def test_ambiguous_conflict_and_candidate():
    scope = CatalogScope(('v1',))
    reference = SiteRef('official', 'id', 'seoul')
    assert resolve_site(FakeDatabase([link('v1', 'a', 1), link('v1', 'b', 2)]), reference, scope=scope).status == 'conflicting'
    candidates = [link('v1', 'a', 1, status='candidate'), link('v1', 'b', 2, status='candidate')]
    assert resolve_site(FakeDatabase(candidates), reference, scope=scope).status == 'ambiguous'
    assert resolve_site(FakeDatabase(candidates[:1]), reference, scope=scope).status == 'candidate'


def test_candidate_index_reuse_and_missing_jurisdiction():
    rows = [{'snapshot_id': 'v1', 'source_row': 1, 'project_name': '고척제4구역 (별칭)', 'jurisdiction': ('서울', '구로구')},
            {'snapshot_id': 'v1', 'source_row': 2, 'project_name': '고척4구역', 'jurisdiction': ('부산', '중구')},
            {'snapshot_id': 'v1', 'source_row': 3, 'project_name': '고척4구역', 'jurisdiction': ()}]
    index = build_candidate_index(iter(rows))
    signals = CandidateSignals(('고척4구역',), ('서울', '구로구'))
    result = find_candidates(index, signals, limit=1)
    assert result.truncated and result.rows == (rows[0],)
    assert find_candidates(index, signals, limit=10) == candidate_sites(rows, signals=signals, limit=10)
    assert [row['source_row'] for row in find_candidates(index, signals, limit=10).rows] == [1, 3]
    assert find_candidates(index, CandidateSignals(('별칭',)), limit=10).rows == (rows[0],)


def test_unknown_authority_is_a_candidate():
    row = link('v1', 'site', 1)
    row[4].pop('official_authority')
    result = resolve_site(FakeDatabase([row]), SiteRef('official', 'id', 'seoul'),
                          scope=CatalogScope(('v1',)))
    assert result.status == 'candidate'
    assert result.links[0]['evidence']['official_project_id'] == 'id'


def test_postgres_batch_contract():
    import os
    dsn = os.getenv('SITE_IDENTITY_TEST_DSN')
    if not dsn:
        pytest.skip('requires isolated PostgreSQL')
    import psycopg
    from psycopg.types.json import Jsonb
    row = link('pg-v1', 'site', 1)
    with psycopg.connect(dsn) as db, db.transaction(force_rollback=True):
        db.execute('CREATE SCHEMA catalog')
        db.execute('CREATE TABLE catalog.redevelopment_projects (snapshot_id text, source_row integer, attributes jsonb)')
        db.execute('CREATE TABLE catalog.site_identity_links (snapshot_id text, site_key text, source_key text, relation_status text, attributes jsonb)')
        db.execute('INSERT INTO catalog.redevelopment_projects VALUES (%s,%s,%s)', (row[0], 1, Jsonb(row[5])))
        db.execute('INSERT INTO catalog.site_identity_links VALUES (%s,%s,%s,%s,%s)', (*row[:4], Jsonb(row[4])))
        scope = CatalogScope(('pg-v1',))
        refs = [SiteRef('internal', 'site'), SiteRef('catalog', 'pg-v1:1'), SiteRef('internal', 'absent')]
        assert [item.status for item in resolve_sites(db, refs, scope=scope)] == ['verified', 'verified', 'missing']
        assert resolve_site(db, refs[0], scope=CatalogScope(('other',))).status == 'missing'


def test_nationwide_aliases_and_partial_jurisdiction():
    from services.source_geo.site_identity import JURISDICTION_ALIASES
    from domain.korean_identifiers import jurisdiction_key
    for short, full in [('서울', '서울특별시'), ('부산', '부산광역시'), ('경기', '경기도'),
                        ('전북', '전북특별자치도'), ('강원도', '강원특별자치도'), ('제주', '제주특별자치도')]:
        assert jurisdiction_key((short, '중구'), aliases=JURISDICTION_ALIASES) == jurisdiction_key((full, '중구'), aliases=JURISDICTION_ALIASES)
    rows = [{'snapshot_id': 'v', 'source_row': i, 'project_name': '같은사업', 'jurisdiction': location}
            for i, location in enumerate([('경기', '광주시'), ('경기도', '광주시'), ('광주광역시', None), (None, '광주시')])]
    result = candidate_sites(rows, signals=CandidateSignals(('같은사업',), ('경기도', '광주시')), limit=10)
    assert [row['source_row'] for row in result.rows] == [0, 1, 3]
    assert not candidate_sites(rows, signals=CandidateSignals(('같은사업',), ('경기도', '광주광역시')), limit=10).rows


def test_scope_outside_differs_from_missing():
    db = FakeDatabase([])
    with pytest.raises(ValueError, match='catalog_edition_out_of_scope'):
        resolve_site(db, SiteRef('catalog', 'v2:1'), scope=CatalogScope(('v1',)))
    assert db.calls == 0
    assert resolve_site(db, SiteRef('catalog', 'v1:1'), scope=CatalogScope(('v1',))).status == 'missing'


def test_authorities_and_distinct_provider_ids():
    rows = [link('v1', 'site', 1, 'alpha', official_authority='a'),
            link('v2', 'site', 2, 'beta', official_authority='b'),
            link('v2', 'other', 3, 'alpha', official_authority='b')]
    db = FakeDatabase(rows)
    scope = CatalogScope(('v1', 'v2'))
    assert resolve_site(db, SiteRef('internal', 'site'), scope=scope).status == 'verified'
    assert resolve_site(db, SiteRef('official', 'alpha', 'a'), scope=scope).links[0]['site_id'] == 'site'
    assert resolve_site(db, SiteRef('official', 'alpha', 'b'), scope=scope).links[0]['site_id'] == 'other'
    conflicting = rows[:2] + [link('v2', 'site', 4, 'changed', official_authority='a')]
    assert resolve_site(FakeDatabase(conflicting), SiteRef('internal', 'site'), scope=scope).status == 'verified'


def test_batch_indexes_rows_once():
    class CountedAttributes(dict):
        calls = 0
        def get(self, key, default=None):
            type(self).calls += 1
            return super().get(key, default)
    rows = []
    for i in range(200):
        row = list(link('v1', f'site-{i}', i))
        row[4] = CountedAttributes(row[4])
        rows.append(tuple(row))
    refs = [SiteRef('internal', f'site-{i}') for i in range(200)]
    db = FakeDatabase(rows)
    result = resolve_sites(db, refs + refs, scope=CatalogScope(('v1',)))
    assert db.calls == 1 and len(result) == 400
    assert CountedAttributes.calls < 3000
