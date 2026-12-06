
import base64
import json
from urllib.parse import urlencode

from domain.site_parcel_membership import MembershipService
from services.review_ui.server import Handler
from tests.atlas_parcel_fixture import (
    CANDIDATE, CROSSING, EDITION, FIXED_VIEWPORT, InProcessHandler, exchange, synthetic_membership_repository,
    write_synthetic_extract,
)

SITE = 'seoul:OA-22856:1081'


def get(route, *, handler=InProcessHandler, **params):
    query = '?' + urlencode(params) if params else ''
    reply = exchange(f'/api/atlas/{route}{query}', 18767, handler=handler)
    return reply['status'], json.loads(base64.b64decode(reply['body']))


def test_geojson_and_address_keep_legacy_identity_contract():
    status, data = get('candidate-outlines')
    assert status == 200 and data['state'] == 'ok'
    assert data['source_edition'] == EDITION and data['inventory_mode'] == 'synthetic'
    feature, = data['features']
    assert feature['properties']['site_id'] == SITE and feature['properties']['pnu'] == CANDIDATE
    assert feature['properties']['membership']['mode'] == 'synthetic'

    status, data = get('parcels', bbox=','.join(map(str, FIXED_VIEWPORT)), zoom=17)
    assert status == 200 and data['coverage'] == 'full'
    matched = {feature['properties']['pnu']: feature['properties'] for feature in data['features']}
    assert matched[CANDIDATE]['site_id'] == SITE
    assert matched[CROSSING]['site_id'] is None
    status, data = get('address-search', pnu=CROSSING)
    assert status == 200 and data['state'] == 'matched'
    properties = data['features'][0]['properties']
    assert properties['pnu'] == CROSSING and properties['site_id'] is None
    assert properties['membership'] == matched[CROSSING]['membership']
    assert len(properties['membership']['relationships']) == 2
    assert get('parcel-details', pnu=CROSSING, edition='old') == (409, {'error': 'parcel_selection_stale'})


def test_site_outlines_and_evidence_lookup_are_independent_of_inventory():
    status, data = get('candidate-outlines', site_id=SITE)
    assert status == 200 and data['queried_site_id'] == SITE
    assert {feature['properties']['pnu'] for feature in data['features']} == {CANDIDATE, CROSSING}
    current = next(feature['properties'] for feature in data['features'] if feature['properties']['pnu'] == CROSSING)
    assert current['membership']['relationships'][0]['official_membership']['status'] == 'success'
    assert current['site_id'] is None
    assert get('membership', pnu=CROSSING)[1]['relationships'][0]['official_membership']['status'] == 'blocked'
    assert get('membership', site_id='unknown')[1] == {'state': 'missing', 'mode': 'synthetic', 'relationships': []}
    assert get('membership', pnu='1153010600309110000')[0] == 400
    assert get('membership', pnu=CROSSING, parcel_edition=EDITION)[0] == 400

    class NoDatabase(InProcessHandler):
        atlas_inventory = Handler.atlas_inventory
        atlas_membership = Handler.atlas_membership

    # Disable local extracts/DSNs without touching the operator environment.
    original = get('membership', handler=NoDatabase, source_version='incheon:2025-309')
    assert original[0] == 200 and len(original[1]['relationships']) == 37
    assert original[1]['mode'] == 'recorded'


def test_missing_explicit_extract_is_503_even_for_an_empty_site(monkeypatch, tmp_path):
    monkeypatch.setenv('ATLAS_PARCEL_EXTRACT', str(tmp_path / 'missing.geojson'))
    monkeypatch.delenv('ATLAS_PARCEL_INDEX', raising=False)
    monkeypatch.delenv('ATLAS_POSTGIS_DSN', raising=False)

    class NoDatabase(InProcessHandler):
        atlas_inventory = Handler.atlas_inventory
        atlas_membership = Handler.atlas_membership

    for params in ({}, {'site_id': 'unknown'}):
        status, data = get('candidate-outlines', handler=NoDatabase, **params)
        assert status == 503 and data['state'] == 'query_failed'
        assert data['features'] == [] and data['error'] == 'inventory_unavailable'
    assert get('parcels', handler=NoDatabase, bbox=','.join(map(str, FIXED_VIEWPORT)), zoom=17)[0] == 503
    assert get('address-search', handler=NoDatabase, pnu=CROSSING)[0] == 503


def test_no_config_keeps_recorded_evidence_but_parcel_inventory_unavailable(monkeypatch):
    for key in ('ATLAS_PARCEL_EXTRACT', 'ATLAS_PARCEL_INDEX', 'ATLAS_POSTGIS_DSN'):
        monkeypatch.delenv(key, raising=False)

    class NoInventory(InProcessHandler):
        atlas_inventory = Handler.atlas_inventory
        atlas_membership = Handler.atlas_membership

    status, data = get('candidate-outlines', handler=NoInventory, site_id=SITE)
    assert status == 503 and data['error'] == 'inventory_unconfigured'
    assert data['features'] == []
    status, data = get('parcels', handler=NoInventory, bbox=','.join(map(str, FIXED_VIEWPORT)), zoom=17)
    assert status == 503 and data['error'] == 'inventory_unconfigured'
    assert get('address-search', handler=NoInventory, pnu=CANDIDATE)[0] == 503
    status, catalog = get('catalog', handler=NoInventory)
    assert status == 200 and catalog['state'] == 'ready'
    assert catalog['mode'] == 'catalog_only' and catalog['total_snapshot_records'] == catalog['total'] == 1566
    assert len(catalog['records']) == 20
    assert all(row['pnu'] is None and row['geometry'] is None for row in catalog['records'])
    assert get('membership', handler=NoInventory, source_version='incheon:2025-309')[0] == 200


def test_explicit_local_extract_serves_fixture_pnu_without_database(monkeypatch, tmp_path):
    extract = write_synthetic_extract(tmp_path / 'synthetic.geojson')
    monkeypatch.setenv('ATLAS_PARCEL_EXTRACT', str(extract))
    for key in ('ATLAS_PARCEL_INDEX', 'ATLAS_POSTGIS_DSN'):
        monkeypatch.delenv(key, raising=False)

    class DefaultInventory(InProcessHandler):
        atlas_inventory = Handler.atlas_inventory
        atlas_membership = Handler.atlas_membership

    payload = json.loads(extract.read_text(encoding='utf-8'))
    expected = payload['features'][0]
    pnu = expected['properties']['pnu']
    status, data = get('address-search', handler=DefaultInventory, pnu=pnu)
    assert status == 200 and data['state'] == 'matched'
    feature, = data['features']
    assert feature['geometry'] == expected['geometry']
    assert feature['properties']['pnu'] == pnu
    assert feature['properties']['source_edition'] == expected['properties']['source_edition']
    assert get('parcel-details', handler=DefaultInventory, pnu=pnu, edition='stale')[0] == 409
    status, data = get('parcels', handler=DefaultInventory, bbox=','.join(map(str, FIXED_VIEWPORT)), zoom=17)
    assert status == 200 and data['inventory_mode'] == 'file' and data['coverage'] == 'unknown'


def test_repository_protocol_substitution_produces_same_api():
    source = synthetic_membership_repository()

    class AlternateRepository:
        mode = source.mode

        def evidence(self, **criteria):
            return tuple(row for row in source.evidence() if all(
                value is None or getattr(row, key) == value for key, value in criteria.items()
            ))

        def parcel_set(self, site_id, source_version):
            return source.parcel_set(site_id, source_version)

    class AlternateHandler(InProcessHandler):
        def atlas_membership(self):
            return MembershipService(AlternateRepository())

    for route, params in [('membership', {'pnu': CROSSING}), ('candidate-outlines', {'site_id': SITE}),
                          ('address-search', {'pnu': CROSSING})]:
        assert get(route, handler=AlternateHandler, **params) == get(route, **params)


def test_display_http_is_separate_from_membership_and_preserves_detail():
    class NoMembershipForDisplay(InProcessHandler):
        def atlas_membership(self):
            raise AssertionError('display should not load membership')
    status, data = get('display-parcels', handler=NoMembershipForDisplay,
                       bbox=','.join(map(str, FIXED_VIEWPORT)), zoom=15)
    assert status == 200 and data['state'] == 'ok' and data['geometry_role'] == 'display_only'
    assert {item['properties']['pnu'] for item in data['features']} == {CANDIDATE, CROSSING}
    assert all('membership' not in item['properties'] and item['properties']['source_edition'] == EDITION
               for item in data['features'])
    assert get('display-parcels', bbox='bad', zoom=15)[0] == 400
