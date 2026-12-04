"""PF adapter and opt-in PostgreSQL evidence acceptance."""
import os
from pathlib import Path

import pytest

from services.source_geo.pf_ingest import ROOT, bind_site, facility_identity, ingest, key, retained_batches
from services.source_geo.pf_parser import parse_member

DOCUMENT = b'''<html><body><table><tr><td>x</td></tr></table></body></html>'''
REPORT = {'report_nm': '분기보고서 (2026.09)', 'as_of_date': '2026-09-30', 'corp_name': '시공사'}


def test_adapter_uses_current_v3_and_does_not_apply_research_name_filter():
    markup = '''<html><body>
    <table><tr><td>당분기말</td><td>(단위 : 백만원)</td></tr></table>
    <table>
    <tr><th></th><th>본PF1</th><th>본PF2</th><th>합계</th></tr>
    <tr><te eng="Provision of guarantees">보증금액</te><te>90</te><te>10</te><te>100</te></tr>
    <tr><te eng="Debtor">채무자</te><te>고덕조합</te><te>나조합</te><te></te></tr>
    <tr><te eng="Borrowings">대출잔액</te><te>0</te><te>20</te><te>20</te></tr>
    <tr><te eng="Loan period">대출기간</te><te>25.01~27.06</te><te>24.03~26.12</te><te></te></tr>
    </table></body></html>'''
    rows = list(parse_member(markup.encode(), 'example.xml', REPORT))
    found = {row['field']: row for row in rows if row.get('borrower') == '고덕조합'}
    assert found['outstanding_amount']['value'] == 0
    assert found['guaranteed_amount']['value'] == 90_000_000
    assert found['outstanding_amount']['verification_status'] == 'parser_auto_unverified'
    assert found['outstanding_amount']['parser_version'].startswith('r10-a-parse-3')
    assert not list(parse_member(DOCUMENT, 'empty.xml', REPORT))


def test_identity_rejects_amount_only_and_distinguishes_tranches():
    identity = {'borrower': '회사', 'lender': '은행', 'loan_type': 'main',
                'project_id': 'official-site', 'tranche': 'A'}
    facility, _ = facility_identity(identity)
    assert facility
    assert facility_identity({**identity, 'loan_maturity': '2027-01-01'})[0] == facility
    assert facility_identity({**identity, 'tranche': 'B'})[0] != facility
    assert facility_identity({**identity, 'loan_type': 'refinancing'})[0] != facility
    assert facility_identity({'borrower': '회사', 'value': 100}) == (None, None)


def test_research_aliases_and_events():
    rows = [row for _, _, _, _, values in retained_batches(ROOT) for row in values]
    bridge = [r for r in rows if r.get('reviewed_facility') == 'BD-BR']
    assert any(r['field'] == 'outstanding_amount' and r['value'] == 40_000_000_000 for r in bridge)
    assert any(r.get('event_classification') == 'explicitly_confirmed' for r in rows)
    assert any(r.get('event_classification') == 'derived' and not r.get('event_date') for r in rows)
    assert any(r['verification_status'] == 'blocked_fail_closed' and r['value'] is None for r in rows)


@pytest.mark.skipif(not os.getenv('PF_TEST_POSTGRES_DSN'), reason='requires isolated Source & Geo PostgreSQL')
def test_database_pipeline(monkeypatch):
    import psycopg
    from services.review_ui.pf_evidence import CONFLICT, query

    dsn = os.environ['PF_TEST_POSTGRES_DSN']
    migration = (Path(__file__).resolve().parents[1] /
                 'services/source_geo/migrations/0007_pf_evidence.sql').read_text()
    migration = migration.removeprefix('BEGIN;').strip().removesuffix('COMMIT;')
    with psycopg.connect(dsn) as db:
        db.execute(migration)
        data = list(retained_batches(ROOT))
        first = ingest(db, data)
        assert first['pf.disclosures'] == len({row[1] for row in data})
        assert first['pf.events'] >= 20
        assert all(k.endswith(':existing') for k in ingest(db, data))
        track, receipt, sha, metadata, rows = data[0]
        with pytest.raises(ValueError, match='immutable_pf_collision'):
            ingest(db, [(track, receipt, sha, {**metadata, 'report_nm': 'contradiction'}, rows)])
        assert db.execute('SELECT count(*) FROM pf.observations').fetchone()[0] == first['pf.observations']
        assert db.execute("SELECT count(*) FROM pf.observations WHERE receipt_no='20240516001454' "
                          "AND facility_id='reviewed:BD-BR' AND field='outstanding_amount' "
                          "AND payload->>'value'='40000000000'").fetchone()[0]
        assert db.execute(f'SELECT count(*) FROM pf.observations o WHERE {CONFLICT}').fetchone()[0] > 0
        db.commit()

    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', dsn)
    assert query('sites', 'missing')[1]['status'] == 'unresolved_site_identity'
    assert query('facilities', 'reviewed:BD-BR')[1]['items']
    status, disclosure = query('disclosures', '20240516001454', limit=3)
    assert status == 200 and disclosure['versions'] and disclosure['next_offset'] == 3
    invalid = query('disclosures', '11111111111111')
    assert invalid[0] == 404


    with psycopg.connect(dsn) as db:
        # A controlled binding fixture uses real catalog rules with a synthetic site.
        db.execute("INSERT INTO catalog.redevelopment_projects "
                   "(snapshot_id,source_row,status,attributes) VALUES ('pf-fixture',1,'observed','{}')")
        db.execute("""INSERT INTO catalog.site_identity_links VALUES
            ('pf-fixture','pf-test-site','pf-fixture:1','reviewed_project_identity',
            '{"official_project_id":"PF-TEST-OFFICIAL"}')""")
        verified, status, _ = bind_site(
            db, receipt, {'source_location': 'fixture#L1'},
            {(receipt, 'fixture#L1'): {'official_project_id': 'PF-TEST-OFFICIAL', 'evidence': 'test review'}})
        assert (verified, status) == ('pf-test-site', 'verified')
        db.execute("""INSERT INTO pf.site_links (link_id,observation_id,site_id,status,evidence)
            SELECT 'pf-fixture-' || observation_id,observation_id,'pf-test-site','verified','{}'
            FROM pf.observations WHERE facility_id IN ('reviewed:BD-BR','reviewed:BD-PF')""")
        db.commit()
    assert len(query('sites', 'PF-TEST-OFFICIAL', 'facilities')[1]['items']) == 2
    assert query('sites', 'pf-fixture:1', 'events')[1]['items']

    # Use the real Review UI entry point, with the runtime role on PostgreSQL.
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from urllib.error import HTTPError
    from urllib.request import urlopen
    import json
    from psycopg.conninfo import make_conninfo
    from services.review_ui.server import Handler

    runtime_dsn = make_conninfo(dsn, user='peak_source_geo_reader')
    with psycopg.connect(runtime_dsn) as reader:
        assert reader.execute('SELECT current_user').fetchone() == ('peak_source_geo_reader',)
        assert reader.execute("""SELECT has_table_privilege(current_user,'pf.observations','SELECT'),
            has_table_privilege(current_user,'pf.observations','INSERT'),
            has_table_privilege(current_user,'pf.observations','UPDATE'),
            has_table_privilege(current_user,'pf.observations','DELETE')""").fetchone() == (True, False, False, False)
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', runtime_dsn)
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}/api/pf'
        try:
            with urlopen(base + '/disclosures/20240516001454?limit=2', timeout=5) as response:
                result = json.load(response)
            assert len(result['items']) == 2 and result['next_offset'] == 2
            with urlopen(base + '/sites/missing/events', timeout=5) as response:
                assert json.load(response)['status'] == 'unresolved_site_identity'
            monkeypatch.delenv('URF_SOURCE_GEO_POSTGRES_DSN')
            with pytest.raises(HTTPError) as failure:
                urlopen(base + '/facilities/reviewed:BD-BR', timeout=5)
            assert failure.value.code == 503
        finally:
            server.shutdown()
            thread.join(5)


def test_source_snapshot_identity_is_order_independent():
    assert key({'a': 1, 'b': 2}) == key({'b': 2, 'a': 1})


def test_candidate_query_uses_catalog_identifier_without_verifying_identity():
    from contextlib import contextmanager
    from services.review_ui.pf_evidence import query, ROUTE

    class Result:
        def fetchall(self):
            return []

    class DB:
        def __init__(self):
            self.calls = []
        def execute(self, sql, params=()):
            self.calls.append((sql, params))
            return Result()

    db = DB()
    @contextmanager
    def connect():
        yield db

    status, result = query('sites', 'edition:42', 'candidates', limit=10, connect=connect)
    assert status == 200 and result['items'] == []
    assert result['requested_site_id'] == 'edition:42'
    sql, params = db.calls[-1]
    assert "l.status IN ('candidate','ambiguous')" in sql
    assert "l.evidence->'candidates'" in sql
    assert params == ('edition:42', 'edition:42', 11, 0)
    assert ROUTE.fullmatch('/api/pf/sites/edition:42/candidates')


def test_search_filters_are_parameterized_and_deterministically_paginated():
    from contextlib import contextmanager
    from services.review_ui.pf_evidence import search

    class DB:
        calls = []
        def execute(self, sql, params=()):
            self.calls.append((sql, params))
            return self
        def fetchall(self):
            return []
    db = DB()
    @contextmanager
    def connect():
        yield db
    status, result = search({'borrower': "가%_조합", 'field': 'interest_rate'},
                            offset=5, limit=2, connect=connect)
    assert status == 200 and result['next_offset'] is None
    sql, params = db.calls[-1]
    assert 'strpos(lower(' in sql and 'o.field = %s' in sql
    assert 'ORDER BY o.as_of_date DESC NULLS LAST, o.observation_id' in sql
    assert params == ('가%_조합', 'interest_rate', 3, 5)
    with pytest.raises(ValueError):
        search({}, connect=connect)
    with pytest.raises(ValueError):
        search({'unknown': 'x'}, connect=connect)


def test_empty_pages_distinguish_no_evidence_no_match_and_exhausted_page():
    """#305: legacy status stays no_disclosure_evidence; empty_reason explains why the page is empty."""
    from contextlib import contextmanager
    from services.review_ui.pf_evidence import query, search

    class DB:
        def __init__(self, any_observation):
            self.any_observation, self.calls, self.last = any_observation, [], None
        def execute(self, sql, params=()):
            self.calls.append(sql)
            self.last = sql
            return self
        def fetchall(self):
            return []
        def fetchone(self):
            assert 'EXISTS (SELECT 1 FROM pf.observations)' in self.last
            return (self.any_observation,)

    def run(db, **kwargs):
        @contextmanager
        def connect():
            yield db
        return search({'borrower': '조합'}, connect=connect, **kwargs)[1]

    empty_store, populated = DB(False), DB(True)
    assert run(empty_store)['empty_reason'] == 'no_evidence'
    assert run(populated)['empty_reason'] == 'no_match'
    exhausted = DB(True)
    response = run(exhausted, offset=30, limit=30)
    assert response['empty_reason'] == 'page_exhausted' and response['next_offset'] is None
    assert not any('EXISTS (SELECT 1 FROM pf.observations)' in sql for sql in exhausted.calls)
    for response in (run(empty_store), run(populated), response):
        assert response['status'] == 'no_disclosure_evidence' and response['absence_implies_no_debt'] is False

    class Disclosure:
        """Scoped lookup: the disclosure exists, its observation pages are empty, no existence query runs."""
        def execute(self, sql, params=()):
            assert 'EXISTS (SELECT 1 FROM pf.observations)' not in sql
            return self
        def fetchone(self):
            return ({'receipt_no': 'x'},)
        def fetchall(self):
            return []

    @contextmanager
    def disclosure():
        yield Disclosure()
    assert query('disclosures', 'x', connect=disclosure)[1]['empty_reason'] == 'no_evidence'
    assert query('disclosures', 'x', offset=30, connect=disclosure)[1]['empty_reason'] == 'page_exhausted'


def test_catalog_candidates_use_package_e_exact_observation_editions(monkeypatch):
    from contextlib import contextmanager
    from services.review_ui import pf_evidence

    catalog_id = 'molit:15160169:' + 'a' * 64 + ':805'
    key = ('b' * 64, 'pf:r10-c1:retained-edition')
    row = {'record_id': key[0], 'edition': key[1], 'dataset': 'pf:r10-c1', 'status': 'ambiguous',
           'source_status': 'matched_expected', 'provenance': {'source_location': 'source#L8'}}
    monkeypatch.setattr(pf_evidence, 'project_relationships', lambda identifier: {
        'state': 'ready', 'relationships': [row], 'catalog_edition': identifier.rpartition(':')[0],
    })

    class DB:
        def execute(self, sql, params=()):
            if not params:
                return
            assert 'unnest' in sql
            assert params == ([key[0]], [key[1]], 2, 1)
            return self

        def fetchall(self):
            return [({'observation_id': key[0], 'snapshot_id': key[1],
                      'observation': {}, 'metadata': {}, 'site_links': []},)]

    @contextmanager
    def connect():
        yield DB()

    status, response = pf_evidence.query('sites', 'catalog:' + catalog_id, 'candidates',
                                         limit=1, offset=1, connect=connect)
    assert status == 200 and response['scope'] == 'project'
    assert response['items'][0]['project_relationship']['status'] == 'ambiguous'
    assert response['items'][0]['site_links'] == []


@pytest.mark.skipif(not os.getenv('PF_EXISTING_POSTGRES_DSN'), reason='requires existing PF evidence PostgreSQL')
def test_existing_database_search_and_candidate_queries(monkeypatch):
    import psycopg
    from contextlib import contextmanager
    from services.review_ui.pf_evidence import search, query
    dsn = os.environ['PF_EXISTING_POSTGRES_DSN']
    @contextmanager
    def connect():
        with psycopg.connect(dsn) as db:
            yield db
    with connect() as db:
        borrower = db.execute("SELECT payload->>'borrower' FROM pf.observations WHERE payload->>'borrower' IS NOT NULL ORDER BY observation_id LIMIT 1").fetchone()[0]
        candidate = db.execute("SELECT evidence->'candidates'->>0 FROM pf.site_links WHERE status IN ('candidate','ambiguous') AND jsonb_array_length(COALESCE(evidence->'candidates','[]')) > 0 ORDER BY link_id LIMIT 1").fetchone()[0]
    _, first = search({'borrower': borrower}, limit=1, connect=connect)
    assert len(first['items']) == 1
    if first['next_offset'] is not None:
        _, second = search({'borrower': borrower}, limit=1, offset=first['next_offset'], connect=connect)
        assert first['items'][0]['observation_id'] != second['items'][0]['observation_id']
    _, matches = query('sites', candidate, 'candidates', limit=10, connect=connect)
    assert matches['items']
    assert all(any(link['status'] in ('candidate', 'ambiguous') for link in row['site_links']) for row in matches['items'])


def test_pf_schedule_risk_reuses_mb1_condition_without_persisting():
    from urllib.parse import urlsplit
    from services.review_ui.pf_evidence import dispatch
    class Handler:
        def check_origin(self): pass
        def respond(self, status, data): return status, data
    handler = Handler()
    _, on_time = dispatch(handler, urlsplit('/api/pf/schedule-risk?bridge_maturity=2026-06-30&first_pf_expected_draw=2026-06-30'))
    _, late = dispatch(handler, urlsplit('/api/pf/schedule-risk?bridge_maturity=2026-06-30&first_pf_expected_draw=2026-07-01'))
    _, missing = dispatch(handler, urlsplit('/api/pf/schedule-risk?bridge_maturity=&first_pf_expected_draw=2026-07-01'))
    assert on_time['status'] == 'condition_not_met'
    assert late['status'] == 'review_required'
    assert missing['status'] == 'undetermined'
    assert dispatch(handler, urlsplit('/api/pf/schedule-risk?bridge_maturity=bad&first_pf_expected_draw='))[0] == 400
