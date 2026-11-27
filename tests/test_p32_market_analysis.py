"""Independent synthetic acceptance evidence for P32-FS dynamic read paths."""
import base64
import json
from urllib.parse import urlencode

import pytest

from services.market_intelligence.analysis import OBS_FIELDS
from services.market_intelligence.snapshot import write_snapshot
from tests.atlas_parcel_fixture import InProcessHandler, exchange


SESSION = '82' * 16
IDENTITY = {'official_site_id': 'synthetic-official-313', 'jurisdiction': 'synthetic-gu',
            'business_scope': 'synthetic-full-project', 'administrative_edition': 'notice-2026-03'}


def request(handler=InProcessHandler, **parameters):
    url = '/api/p32/market-evidence?' + urlencode(parameters)
    reply = exchange(url, 18767, handler=handler)
    return reply['status'], json.loads(base64.b64decode(reply['body']))


@pytest.fixture
def captured_market(monkeypatch, tmp_path):
    rows = [(['2026-08-01', '11530', '60.1', str(price), 2010, 'rebA', '11530-41', 700])
            for price in (100, 101, 102, 103)]
    rows += [
        ['2026-03-01', '11530', '62', '10', 2022, 'rebB', '11530-42', 220],
        ['2026-03-17', '11530', '84', '20', 2004, 'rebC', '11530-43', 900],
        ['2026-07-05', '11530', '84', '40', 2025, None, '11530-44', None],
        ['2026-10-07', '11530', '75', '300', 1990, 'rebD', '11530-45', 1240],
        ['2025-09-05', '11530', '76', '250', 2010, 'rebE', '11530-46', 500],
    ]
    entry = {'site': {'official_ref': ['test_source', IDENTITY['official_site_id']]},
             'verified_product_identity': IDENTITY.copy(),
             'indicators': {'resale_market': {'state': 'partial_coverage'}},
             'finance': {'automatic_application': False, 'status': 'evidence_only'},
             '_observations': {'fields': list(OBS_FIELDS), 'district': '11530',
                 'contract_end': '2026-10-31', 'has_anchor': True, 'rows': rows,
                 'complex_names': {'rebA': 'Location A', 'rebB': 'Location B'},
                 'district_months': {'11530': [f'2025{i:02}' for i in (11, 12)] +
                                             [f'2026{i:02}' for i in range(1, 11)]},
                 'districts_by_radius': {key: ['11530'] for key in ('500', '1000', '1500')}}}
    snapshot = {'schema_version': 1, 'sites': {'sample': entry}}
    path = tmp_path / 'market.json'
    write_snapshot(path, snapshot)
    monkeypatch.setenv('P32_MARKET_SNAPSHOT', str(path))
    return path, snapshot


def test_dynamic_price_recomputed_from_rows_and_selection_is_read_only(captured_market):
    path, _ = captured_market
    original_bytes = path.read_bytes()
    status, full = request(site='sample', scope='primary')
    assert status == 200
    result = full['analysis']
    assert result['state'] == 'partial_coverage'
    assert result['contract_window'] == ['2025-11-01', '2026-10-31']
    assert result['filters']['months'] == 12
    assert result['excluded_missing_coordinates'] == 1
    # Pooled [10,20,100,101,102,103] has center 100.5 (half-even), versus [101.5,10,20].
    assert result['summary']['transaction_weighted_krw_per_exclusive_m2']['median'] == 100
    assert result['summary']['complex_weighted_krw_per_exclusive_m2']['median'] == 20
    assert result['summary']['krw_per_target_unit'] is None
    status, edited = request(site='sample', scope='primary', exclude='rebA',
                             evidence_version=result['evidence_version'])
    assert status == 200
    analysis = edited['analysis']
    assert analysis['state'] == 'insufficient_sample'
    assert analysis['summary']['transaction_count'] == 2
    assert analysis['summary']['transaction_weighted_krw_per_exclusive_m2']['median'] == 15
    assert analysis['sample_version'] != result['sample_version']
    assert {x['id']: x['selected'] for x in analysis['complexes']} == {
        'rebA': False, 'rebB': True, 'rebC': True}
    assert request(site='sample', scope='primary', include='rebA')[1]['analysis']['summary']['transaction_count'] == 4
    assert request(site='sample', scope='primary', include='rebD')[0] == 400
    status, narrow = request(site='sample', scope='primary', radius_m='400', area_min='60',
                             area_max='65', age_min='4', age_max='6')
    assert status == 200 and narrow['analysis']['summary']['transaction_count'] == 1
    assert request(site='sample', scope='relaxed')[1]['analysis']['summary']['transaction_count'] == 7
    assert request(site='sample', scope='district')[1]['analysis']['summary']['transaction_count'] == 7
    assert request(site='sample', scope='primary', months='24')[1]['analysis']['summary']['transaction_count'] == 7
    assert request(site='sample', scope='primary', property_type='villa')[1]['analysis']['state'] == 'unsupported'
    assert request(site='sample', scope='primary', area_min='911', area_max='911')[1]['analysis']['state'] == 'empty'
    assert set(full) == {'site', 'indicators', 'finance', 'analysis', 'schema_version'}
    assert full['finance'] == edited['finance']
    assert path.read_bytes() == original_bytes


def test_missing_anchor_and_empty_capture_are_distinct(captured_market):
    path, snapshot = captured_market
    empirical = snapshot['sites']['sample']['_observations']
    empirical['has_anchor'] = False
    write_snapshot(path, snapshot)
    assert request(site='sample', scope='primary')[1]['analysis']['reason'] == 'spatial_scope_unavailable'
    assert request(site='sample', scope='district')[1]['analysis']['state'] == 'observed'
    empirical['rows'] = []
    write_snapshot(path, snapshot)
    assert request(site='sample', scope='district')[1]['analysis']['state'] == 'empty'
    empirical['district_months'] = {}
    write_snapshot(path, snapshot)
    assert request(site='sample', scope='district')[1]['analysis']['state'] == 'unavailable'


def test_product_identity_edition_and_session_event_are_required(captured_market):
    path, snapshot = captured_market
    envelope = {
        'session_id': SESSION, 'event_version': 7,
        'view': {'request': {'scenario': {'scenario_id': 'scenario-synthetic'}},
                 'claim_boundary': {'verified_site_identity': {
                     **IDENTITY, 'site_id': 'local-id', 'site_version': 'site-edition',
                     'source_snapshot': 'source-digest', 'source_version': 'source-edition'}}},
    }

    class BoundHandler(InProcessHandler):
        def store(self):
            return self

        def get(self, session):
            assert session == SESSION
            return envelope

    query = {'handler': BoundHandler, 'session_id': SESSION, 'scenario_id': 'scenario-synthetic'}
    status, bound = request(**query, event_version='7')
    assert status == 200
    assert bound['binding'] == {
        'session_id': SESSION, 'scenario_id': 'scenario-synthetic', 'event_version': 7,
        'site_id': 'local-id', 'site_version': 'site-edition', 'source_snapshot': 'source-digest',
        'source_version': 'source-edition',
    }
    assert request(**query, event_version='6') == (409, {'error': 'market_scenario_changed'})
    assert request(**{**query, 'scenario_id': 'another'}) == (409, {'error': 'market_scenario_changed'})
    assert request(**query, site='another') == (409, {'error': 'market_site_changed'})
    assert request(**query, evidence_version='9'*64) == (409, {'error': 'market_evidence_changed'})
    snapshot['sites']['sample']['verified_product_identity']['administrative_edition'] = 'new-edition'
    write_snapshot(path, snapshot)
    assert request(**query) == (409, {'error': 'market_site_binding_unverified'})
    snapshot['sites']['sample'].pop('verified_product_identity')
    write_snapshot(path, snapshot)
    assert request(**query, site='sample') == (409, {'error': 'market_site_binding_unverified'})
    envelope['view']['claim_boundary'].clear()
    assert request(**query) == (409, {'error': 'market_site_binding_unverified'})


def test_atomic_cache_replacement_invalidates_versions_and_malformed_rows_are_unavailable(captured_market):
    path, snapshot = captured_market
    version = request(site='sample', scope='primary')[1]['analysis']['evidence_version']
    observations = snapshot['sites']['sample']['_observations']
    observations['rows'][0][3] = '101'
    write_snapshot(path, snapshot)
    assert request(site='sample', scope='primary', evidence_version=version) == (
        409, {'error': 'market_evidence_changed'})
    observations['rows'][0][3] = 'bad-number'
    write_snapshot(path, snapshot)
    assert request(site='sample', scope='primary') == (503, {'error': 'market_snapshot_unavailable'})
    path.write_bytes(b'{invalid snapshot')
    assert request(site='sample') == (503, {'error': 'market_snapshot_unavailable'})
    path.unlink()
    assert request(site='sample') == (503, {'error': 'market_snapshot_unavailable'})
