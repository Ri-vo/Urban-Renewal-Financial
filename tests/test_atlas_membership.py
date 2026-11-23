
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest

from domain.site_parcel_membership import MembershipService, compare_parcel_sets, valid_pnu
from services.review_ui.r8_membership import FileEvidenceRepository, checked_json, recorded_membership

FIXTURE = Path(__file__).with_name('fixtures') / 'atlas_membership.json'
FIXTURE_SHA = '1cc6b443eb50f54d2298726f3686bdb87b30dbdb71c3c373c16ef5758a764ff4'
PN = '1153010600109110000'
SITE = 'seoul:OA-22856:1081'
EDITION = 'atlas-pilot-fixture-v1'
VERSION = 'synthetic:notice-1'


def synthetic_repository():
    return FileEvidenceRepository.synthetic(FIXTURE, FIXTURE_SHA)


def test_source_hash_checked_before_parsing(tmp_path):
    tampered = tmp_path / 'record.json'
    tampered.write_bytes(FIXTURE.read_bytes() + b' ')
    with pytest.raises(ValueError, match='evidence_hash_mismatch'):
        FileEvidenceRepository.synthetic(tampered, FIXTURE_SHA)
    assert checked_json(tampered, sha256(tampered.read_bytes()).hexdigest())['schema_version'] == 'atlas-membership-fixture-v1'


@pytest.mark.parametrize('value', [None, 1153010600109110000, '1' * 18, '1153010600309110000',
                                   '1153010600100000000', '１' * 19])
def test_invalid_pnu(value):
    assert valid_pnu(value) is None


def test_archived_regressions():
    service = recorded_membership()
    daeheung, = service.lookup(pnu='3014010500103850015')['relationships']
    assert daeheung['pnu_identity']['status'] == 'success'
    assert daeheung['reference_overlap'] == {
        'status': 'failure', 'reason': 'no_positive_area_reference_intersection',
    }
    assert daeheung['official_membership']['status'] == 'blocked'
    guwol = service.lookup(source_version='incheon:2025-309')
    assert guwol['state'] == 'incomplete' and guwol['mode'] == 'recorded'
    assert len({row['pnu'] for row in guwol['relationships']}) == 37
    for row in guwol['relationships']:
        assert row['pnu_identity']['status'] == row['reference_overlap']['status'] == 'success'
        assert row['official_schedule'] == dict(status='success', reason='listed_in_official_residential_table_only')
        assert row['official_membership']['status'] == row['complete_parcel_set']['status'] == 'blocked'
        assert row['provenance'][0]['version'] == 'd495398392d7189924ad128ebbc2ce16bc5c81e6'


def test_multiple_candidates_and_independent_official_claims():
    repo = synthetic_repository()
    result = MembershipService(repo).lookup(pnu=PN, parcel_edition=EDITION)
    primary, second = result['relationships']
    assert result['mode'] == 'synthetic'
    assert primary['official_membership']['status'] == primary['complete_parcel_set']['status'] == 'success'
    assert second['official_schedule']['status'] == 'unavailable'
    assert second['official_membership']['status'] == 'blocked'
    assert second['complete_parcel_set']['status'] == 'untested'
    assert [row.site_id for row in repo.evidence(pnu=PN, source_version=VERSION)] == [SITE, second['site_id']]
    assert MembershipService(repo).lookup(pnu=PN, parcel_edition='older')['relationships'][0]['official_membership'] == {
        'status': 'blocked', 'reason': 'parcel_edition_unverified_or_stale',
    }


def test_mismatched_and_conflicting_versions_block_official_success():
    source = synthetic_repository()
    row = source.evidence(pnu=PN, site_id=SITE)[0]
    parcel_set = source.parcel_set(SITE, VERSION)
    for rows, sets, expected in [
        ([replace(row, schedule_version='other')], [replace(parcel_set, schedule_version='other')],
         'missing_or_mismatched_official_schedule_version'),
        ([row, replace(row, source_version='other')], [parcel_set], 'conflicting_source_versions'),
    ]:
        result, = MembershipService(FileEvidenceRepository(rows, sets)).lookup(
            site_id=SITE, source_version=VERSION, parcel_edition=EDITION,
        )['relationships']
        for key in ('official_membership', 'complete_parcel_set'):
            assert result[key] == dict(status='blocked', reason=expected)


def test_missing_and_unavailable_evidence_are_not_negative_determinations():
    lookup = {'pnu': '3014010500103850015'}
    assert MembershipService(synthetic_repository()).lookup(**lookup) == {
        'state': 'missing', 'mode': 'synthetic', 'relationships': [],
    }
    for state in ('unavailable', 'invalid'):
        assert MembershipService(None, state).lookup(**lookup) == {
            'state': state, 'mode': None, 'relationships': [],
        }


def test_complete_schedule_compares_exact_pnu_sets():
    args = dict(boundary_version=VERSION, schedule_version=VERSION)
    assert compare_parcel_sets([PN], [PN], **args)['complete'] is True
    assert compare_parcel_sets([PN], [PN, PN], **args)['complete'] is False
    assert compare_parcel_sets([], [PN], **args)['missing'] == [PN]
