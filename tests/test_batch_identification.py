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
