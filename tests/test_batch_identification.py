from services.source_geo.batch_identification import identify, for_catalog
from services.source_geo.site_identity import SiteRef, SiteResolution


def test_candidates_duplicates_and_consumer_lookup():
    catalog = [dict(snapshot_id='edition', source_row=1, project_name='신당 제10구역', jurisdiction=('서울', '중구')),
               dict(snapshot_id='edition', source_row=2, project_name='신당 제10구역', jurisdiction=('서울', '중구'))]
    row = dict(dataset='source', edition='source-edition', record_id='1', names=('신당10구역',), jurisdiction=('서울특별시', '중구'))
    result = identify(catalog, [row, row])
    assert result['duplicate_observations'] == 1
    assert result['results'][0]['status'] == 'ambiguous'
    assert len(for_catalog(result, 'edition:1')) == 1
    assert for_catalog(result, 'another:1') == []


def test_verified_and_conflicting_are_distinct():
    ref = SiteRef('official', '123', 'authority')
    link = dict(catalog_id='edition:1', relation_status='reviewed_project_identity')
    observation = dict(dataset='source', edition='s', record_id='1', names=(), official_ref=ref)
    result = identify([], [observation], [SiteResolution(ref, 'verified', (link,))])
    assert result['results'][0]['status'] == 'verified'
    result = identify([], [observation], [SiteResolution(ref, 'conflicting', (link,))])
    assert result['results'][0]['status'] == 'conflicting'


def test_same_key_with_different_payload_is_rejected():
    import pytest
    first = dict(dataset='d', edition='e', record_id='1', names=('one',))
    second = dict(first, names=('two',))
    with pytest.raises(ValueError, match='conflicting_observation_identity'):
        identify([], [first, second])


def test_address_is_retrieval_only():
    row = dict(snapshot_id='e', source_row=1, project_name='사업', addresses=('서울특별시 중구 신당동 12',))
    obs = dict(dataset='d', edition='x', record_id='1', names=(), addresses=('서울시 중구 신당동 12',))
    result = identify([row], [obs])['results'][0]
    assert result['status'] == 'candidate'
    assert result['candidates'][0]['method'] == 'address'


def test_saved_snapshot_integrity_and_index(tmp_path):
    import json
    import pytest
    from services.source_geo.batch_identification import save_snapshot, read_snapshot
    data = {'contract_version': 'batch-identification-v1', 'results': [
        {'candidates': [{'catalog_id': 'v:1'}], 'record_id': 'one'}],
        'by_catalog': {'v:1': [0]}, 'timings': {'query': 1}}
    path = tmp_path / 'result.json'
    first = save_snapshot(data, path)
    assert save_snapshot(dict(data, timings={'query': 99}), tmp_path / 'again.json') == first
    result = read_snapshot(path)
    assert for_catalog(result, 'v:1')[0]['record_id'] == 'one'
    envelope = json.loads(path.read_text(encoding='utf8'))
    envelope['result']['results'][0]['record_id'] = 'tampered'
    path.write_text(json.dumps(envelope), encoding='utf8')
    with pytest.raises(ValueError, match='invalid_identification_snapshot'):
        read_snapshot(path)


def test_postgres_batch_roundtrip(tmp_path):
    import os
    import pytest
    dsn = os.getenv('SITE_IDENTITY_TEST_DSN')
    if not dsn:
        pytest.skip('requires isolated PostgreSQL')
    import psycopg
    from psycopg.types.json import Jsonb
    from services.source_geo.batch_identification import load_and_identify, save_snapshot, read_snapshot
    from services.source_geo.site_identity import CatalogScope
    with psycopg.connect(dsn) as db, db.transaction(force_rollback=True):
        db.execute('CREATE SCHEMA evidence; CREATE SCHEMA catalog; CREATE SCHEMA pf')
        db.execute('CREATE TABLE evidence.source_snapshots (snapshot_id text, source_id text, status text)')
        db.execute('CREATE TABLE catalog.redevelopment_projects (snapshot_id text, source_row int, province text, district text, project_name text, attributes jsonb)')
        db.execute('CREATE TABLE evidence.contract_disclosures (snapshot_id text, record_key text, project_name text, status text)')
        db.execute('CREATE TABLE pf.observations (snapshot_id text, observation_id text, payload jsonb, facility_id text, receipt_no text)')
        db.execute('CREATE TABLE pf.site_links (observation_id text, link_id text, status text, site_id text, evidence jsonb)')
        db.execute("INSERT INTO evidence.source_snapshots VALUES ('cat','molit','observed'),('src','pf:r10-a:x','observed')")
        db.execute("INSERT INTO catalog.redevelopment_projects VALUES ('cat',1,'서울특별시','중구','신당10구역','{}')")
        db.execute("INSERT INTO pf.observations VALUES ('src','o',%s,'facility','receipt')", (Jsonb({'borrower':'신당10구역','duplicate_locations':['L2']}),))
        db.execute("INSERT INTO pf.site_links VALUES ('o','l','candidate',NULL,%s)", (Jsonb({'sources':[{'catalog_id':'cat:1'}]}),))
        first = load_and_identify(db, scope=CatalogScope(('cat',)), include_r8=False, include_r6=False)
        second = load_and_identify(db, scope=CatalogScope(('cat',)), include_r8=False, include_r6=False)
        assert first['results'] == second['results']
        item = for_catalog(first, 'cat:1')[0]
        assert item['status'] == 'candidate' and item['facility_id'] == 'facility'
        assert item['duplicate_locations'] == ['L2'] and item['prior_links'][0]['status'] == 'candidate'
        path = tmp_path / 'snapshot.json'
        assert save_snapshot(first, path) == save_snapshot(second, tmp_path / 'again.json')
        assert for_catalog(read_snapshot(path), 'cat:1') == [item]


def test_official_index_and_ambiguity_are_preserved(tmp_path):
    from services.source_geo.batch_identification import for_official, save_snapshot, read_snapshot
    ref = SiteRef('official', 'x', 'authority')
    row = {'snapshot_id': 'e', 'source_row': 1, 'project_name': 'name'}
    obs = {'dataset': 'd', 'edition': 's', 'record_id': 'o', 'names': (), 'official_ref': ref,
           'official_identifiers': [{'authority': 'authority', 'value': 'x'}]}
    link = {'catalog_id': 'e:1', 'relation_status': 'unverified'}
    outcome = identify([row], [obs], [SiteResolution(ref, 'ambiguous', (link,))])
    assert outcome['results'][0]['status'] == 'ambiguous'
    outcome.update(contract_version='batch-identification-v1', by_catalog={'e:1': [0]},
                   by_official={'["authority","x"]': [0]})
    path = tmp_path / 'snapshot.json'
    save_snapshot(outcome, path)
    assert for_official(read_snapshot(path), 'authority', 'x')[0]['status'] == 'ambiguous'
    assert for_official(read_snapshot(path), 'wrong', 'x') == []


def test_pf_prior_sources_are_scoped_to_the_observation():
    from services.source_geo.batch_candidate_evidence import eligible_pf_priors

    valid = dict(catalog_id='e:805', source='experiments/r10-c1/case_matrix.csv:C1-C10',
                 source_project='서울 광진구 자양5구역')
    contaminated = dict(catalog_id='e:1248', source='experiments/r10-c3/case_matrix.csv:C3-C06',
                        source_project='서울 마포구 합정7구역')
    prior = [dict(status='ambiguous', evidence={'sources': [valid, contaminated]})]
    case = dict(reference=valid['source'], name=valid['source_project'])
    assert eligible_pf_priors({'borrower': '자양파이브피에프브이'}, case, {}, prior) == ([valid], False)
    assert eligible_pf_priors({'borrower': '빌더스개발원'}, None, {}, prior) == ([], False)
    assert prior[0]['evidence']['sources'] == [valid, contaminated]


def _pf_row(key, site=None, borrower=None, facility=None, status='matched_expected'):
    return dict(dataset='pf:r10-c1', edition='locked', record_id=key, names=(site or borrower or '',),
                facility_id=facility, observation={'source_site': site, 'borrower': borrower},
                provenance={'source_location': f'notice.xml#L{key}'}, source_status=status)


def _catalog_row(key, name, district='광진구', kind='2)재개발(도시정비)'):
    return dict(snapshot_id='catalog', source_row=key, project_name=name,
                jurisdiction=('서울특별시', district), project_type=kind)


def test_explicit_project_labels_preserve_district_type_and_subdistrict():
    catalog = [_catalog_row(1, '자양5재정비촉진'), _catalog_row(2, '자양5재정비촉진', district='구로구'),
               _catalog_row(3, '봉천제4-1-3', district='관악구'),
               _catalog_row(4, '봉천제4-1-3', district='관악구', kind='재건축'),
               _catalog_row(5, '반포주공1단지(1,2,4주구)', district='서초구')]
    inputs = [_pf_row('1', site='서울 광진구 자양동 680-81 일대 자양5구역'),
              _pf_row('2', borrower='봉천제4의1의3구역주택재개발정비사업조합'),
              _pf_row('3', site='서울 광진구 자양5구역제2지구'),
              _pf_row('4', borrower='반포주공1단지주택재건축정비사업조합'),
              _pf_row('5', site='서울 광진구 자양5구역', status='mismatch_or_missing')]
    rows = identify(catalog, inputs)['results']
    assert [(r['status'], [c['catalog_id'] for c in r['candidates']]) for r in rows] == [
        ('candidate', ['catalog:1']), ('candidate', ['catalog:3']),
        ('missing', []), ('missing', []), ('missing', []),
    ]


def test_reviewed_facility_share_requires_location_borrower_and_no_contradiction():
    catalog = [_catalog_row(1, '자양5재정비촉진')]
    donor = _pf_row('1', '서울 광진구 자양5구역', '자양파이브피에프브이㈜', 'reviewed:facility')
    same = _pf_row('2', borrower='자양파이브피에프브이', facility='reviewed:facility')
    other_borrower = _pf_row('3', borrower='자양5구역피에프브이', facility='reviewed:facility')
    other_facility = _pf_row('4', borrower='자양파이브피에프브이', facility='matched:facility')
    blocked = _pf_row('5', borrower='자양파이브피에프브이', facility='reviewed:facility', status='blocked_fail_closed')
    rows = identify(catalog, [same, other_borrower, other_facility, blocked, donor])['results']
    assert [r['status'] for r in rows] == ['candidate', 'missing', 'missing', 'missing', 'candidate']
    candidate, = rows[0]['candidates']
    assert candidate['method'] == 'reviewed_facility_candidate'
    assert candidate['candidate_evidence'][0]['record_id'] == '1'
    assert candidate['candidate_evidence'][0]['edition'] == 'locked'
    conflict = _pf_row('6', '경기 이천시 부발읍 아미리 737-6 일원', facility='reviewed:facility')
    assert identify(catalog, [donor, conflict, same])['results'][2]['status'] == 'missing'


def test_retained_zone_actors_require_exact_catalog_and_case_table_bytes():
    from hashlib import sha256
    from pathlib import Path
    from services.source_geo.batch_candidate_evidence import retained_zone_actors
    from services.source_geo.pf_site_mapping import retained_cases
    from services.source_geo.redevelopment_seed import CATALOG_EDITION

    root = Path(__file__).resolve().parents[1] / 'experiments'
    path = 'experiments/r10-c1/case_matrix.csv'
    hashes = {path: sha256((root.parent / path).read_bytes()).hexdigest()}
    cases, _ = retained_cases(root)
    site = dict(_catalog_row(805, '자양5재정비촉진'), snapshot_id=CATALOG_EDITION)
    assert not retained_zone_actors([_catalog_row(805, site['project_name'])], cases, hashes)
    assert not retained_zone_actors([site], cases, {})
    actors = retained_zone_actors([site], cases, hashes)
    one = _pf_row('1', borrower='자양파이브피에프브이(주)')
    two = _pf_row('2', borrower='자양5구역피에프브이')
    wrong = _pf_row('3', site='서울 서울시 다른 사업지', borrower='자양파이브피에프브이')
    rows = identify([site], [one, two, wrong], zone_actors=actors)['results']
    assert [r['status'] for r in rows] == ['candidate', 'candidate', 'missing']
    assert [r['candidates'][0]['candidate_evidence'][0]['case_id'] for r in rows[:2]] == [
        'C1-C10', 'C1-C10adj',
    ]
    assert rows[0]['facility_id'] is None and rows[1]['facility_id'] is None


def test_legal_association_display_variants_keep_lot_and_project_qualifiers():
    catalog = [_catalog_row(1, '수택E'), _catalog_row(2, '도마·변동1'),
               _catalog_row(3, '사창제2공구B블럭', kind='재건축'),
               _catalog_row(4, '사창제2공구A블럭', kind='재건축'),
               _catalog_row(5, '주공4단지구역', district='과천시', kind='재건축'),
               _catalog_row(6, '주공4단지구역', district='의왕시', kind='재건축'),
               _catalog_row(7, '불광제5'), _catalog_row(8, '뉴타운맨션삼호아파트', kind='재건축'),
               _catalog_row(9, '가락삼익맨숀', kind='재건축')]
    labels = ('수택E구역주택재개발정비사업조합', '도마변동1재정비촉진구역주택재개발정비사업조합',
              '사창제2공구비블럭주택재건축정비사업조합', '과천주공4단지주택재건축정비사업조합',
              '불광동제5구역재개발사업조합', '뉴타운맨션삼호아파트지구 주택재건축정비사업조합',
              '가락삼익맨숀아파트재건축정비사업조합')
    inputs = [_pf_row(str(i), borrower=label) for i, label in enumerate(labels)]
    result = identify(catalog, inputs)['results']
    assert [[c['catalog_id'] for c in r['candidates']] for r in result] == [
        ['catalog:1'], ['catalog:2'], ['catalog:3'], ['catalog:5'], ['catalog:7'], ['catalog:8'], ['catalog:9'],
    ]
