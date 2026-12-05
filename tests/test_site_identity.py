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


def _gates(claim, view):
    """Run the real market lookup and PF adoption gates with an X1 claim boundary."""
    from services.market_intelligence.http import resolve_product_site
    from services.review_ui.pf_adoption import evaluate
    from services.x1_consumer.claims import IDENTITY_VALUES
    from services.x1_consumer.sessions import SessionError
    from tests.test_pf_adoption import fixture

    official = 'synthetic-official-A'
    identity = {key: value for key, value in claim.get('verified_site_identity', {}).items()
                if key in IDENTITY_VALUES} or {'official_site_id': official}
    sites = {'market-site': {'verified_product_identity': {**identity, 'official_site_id': official},
                             'site': {'official_ref': ['synthetic', official]}}}
    scenario = view['request']['scenario']['scenario_id']
    market_view = {**view, 'claim_boundary': claim}
    try:
        market = resolve_product_site(sites, {'session_id': 's', 'event_version': 0, 'view': market_view},
                                      scenario, allow_reference=True)[0]
    except SessionError as error:
        market = error.code
    item, envelope, selection = fixture()
    item['official_links'] = [['site1', official]]
    envelope['view']['claim_boundary'] = claim
    pf = 'verified_site_binding_required' not in evaluate(envelope, selection, loader=lambda _: item)['reasons']
    return market, pf


def test_explicit_rights_restriction_closes_identity_market_and_pf_gates():
    source = synthetic_catalog()
    source['records'] = [source['records'][0]]
    view = build_selected(source).view()
    allowed = claim_boundary(view)
    assert allowed['verified_site_identity']
    assert _gates(allowed, view) == ('market-site', True)

    for holder in ('source', 'record'):
        for rights in (None, 'unverified', 'unknown'):
            changed = deepcopy(view)
            target = changed['source'] if holder == 'source' else changed['source']['records'][0]
            target['usage_rights'] = rights
            claim = claim_boundary(changed)
            assert claim['verified_site_identity'] == allowed['verified_site_identity']
            assert _gates(claim, changed) == ('market-site', True)
        for rights in ('restricted', 'denied', 'revoked', 'expired'):
            changed = deepcopy(view)
            target = changed['source'] if holder == 'source' else changed['source']['records'][0]
            target['usage_rights'] = rights
            claim = claim_boundary(changed)
            assert 'verified_site_identity' not in claim
            assert {axis: (claim['axes'][axis]['state'], claim['axes'][axis]['reason'])
                    for axis in ('official_identity', 'administrative_edition')} == {
                'official_identity': ('unknown', 'official_crosswalk_unverified'),
                'administrative_edition': ('unknown', 'version_unverified')}
            assert _gates(claim, changed) == ('market_site_binding_unverified', False)

    # A restriction on catalog field provenance does not revoke the separate identity attestation.
    changed = deepcopy(view)
    changed['source']['records'][0]['fields']['source_code']['evidence']['usage_rights'] = 'restricted'
    assert claim_boundary(changed)['verified_site_identity'] == allowed['verified_site_identity']
