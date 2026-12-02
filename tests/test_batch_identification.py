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
