"""Schema and fail-closed claims for selected Pipeline identity evidence."""
from copy import deepcopy
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from services.review_ui.selection import build_selected
from services.review_ui.sources import inspect
from services.x1_consumer.claims import claim_boundary
from tests.site_identity_fixture import synthetic_catalog


B1 = Draft202012Validator(json.loads(
    (Path(__file__).resolve().parents[1] / 'services/data_adapter/schema.json').read_text(encoding='utf-8')
))


def test_recorded_candidate_has_observed_catalog_code_and_no_identity_attestation():
    source = inspect('recorded')['response']
    B1.validate(source)
    record, = source['records']
    assert record['site_id'] == 'seoul:OA-22856:1081'
    assert record['fields']['source_code']['evidence']['status'] == 'observed'
    claim = build_selected(source).view()['claim_boundary']
    assert claim['axes']['official_identity']['state'] == 'unknown'
    assert claim['axes']['administrative_edition']['state'] == 'unknown'
    assert 'verified_site_identity' not in claim


def test_b1_provenance_is_independent_from_x1_identity_and_rejects_incomplete_evidence():
    source = synthetic_catalog()
    B1.validate(source)
    source['records'] = [source['records'][0]]
    record, = source['records']
    view = build_selected(source).view()
    claim = view['claim_boundary']
    assert claim['verified_site_identity'] == record['verified_site_identity']
    assert record['fields']['source_code']['evidence']['status'] == 'assumed'
    assert {claim['axes'][axis]['state'] for axis in ('official_identity', 'administrative_edition')} == {'eligible'}
    assert claim['axes']['legal_applicability']['state'] == 'blocked'
    assert claim['legal_threshold'] is None
    assert not view['actual_project_verified']

    stale = deepcopy(view)
    stale['source']['freshness']['reference'] = 'stale'
    assert claim_boundary(stale)['axes']['official_identity']['reason'] == 'identity_source_not_current'
    record['verified_site_identity']['source_refs'] = []
    assert not B1.is_valid(source)
    assert build_selected(source).view()['claim_boundary']['axes']['official_identity']['reason'] == 'identity_evidence_incomplete'
