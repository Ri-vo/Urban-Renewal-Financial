import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from jsonschema import Draft202012Validator

from services.data_adapter.service import DataService, ROOT, VERSION, classify, read_json
from services.data_adapter.consumer import atlas_screening_input
from services.data_adapter._r3.acquisition.http import capture

NOW = '2026-11-05T10:00:00+00:00'


def recorded_capture(name, *, status=200, kind='rest'):
    def run(source, endpoint, params, requested_kind, output, secrets):
        body = (ROOT / 'data/samples' / name).read_bytes()
        output.write_bytes(body)
        return {'source': source, 'endpoint': endpoint, 'retrieved_at': NOW,
                'response_sha256': hashlib.sha256(body).hexdigest(),
                'saved_sha256': hashlib.sha256(body).hexdigest(),
                'http_status': status, **classify(status, body, kind)}
    return run


class AdapterTests(unittest.TestCase):
    def service(self, **kwargs):
        return DataService(now=NOW, **kwargs)

    def live(self, capture_fn, source='buildings', query=None, **kwargs):
        with patch.dict(os.environ, {'DATA_GO_KR_SERVICE_KEY': 'test-secret',
                                     'VWORLD_API_KEY': 'v-test-secret',
                                     'VWORLD_DOMAIN': 'http://localhost'}):
            return self.service(enable_live=True, capture_fn=capture_fn, **kwargs).query(
                source, mode='live', query=query)

    def test_mock_is_deterministic_assumed_and_zero_is_not_missing(self):
        result = self.service().query()
        self.assertEqual(result, self.service().query())
        fields = result['records'][0]['fields']
        self.assertEqual(fields['housing_total']['value'], 0)
        self.assertEqual(fields['housing_total']['evidence']['status'], 'assumed')
        self.assertIsNone(fields['parcel_ids']['value'])
        self.assertEqual(fields['parcel_ids']['evidence']['status'], 'unknown')

    def test_mock_does_not_depend_on_recorded_source_files(self):
        with patch('services.data_adapter.service.read_json', side_effect=FileNotFoundError):
            self.assertEqual(self.service().query()['state'], 'ready')

    def test_inconsistent_feature_counts_are_not_legitimate_empty(self):
        for count in (2, -1, 'unexpected', True):
            body = json.dumps({'type': 'FeatureCollection', 'features': [],
                               'totalFeatures': count}).encode()
            entry = {'http_status': 200, **classify(200, body, 'features')}
            result = self.service()._observations('parcels', body, entry, 'live')
            self.assertEqual(result['state'], 'malformed_response')
            self.assertIsNone(result['records'])

    def test_capture_storage_failure_returns_service_state(self):
        def failure(*args):
            raise PermissionError('storage unavailable')
        self.assertEqual(self.live(failure)['state'], 'source_failure')

    def test_recorded_site_does_not_acquire_parcel_or_price(self):
        r = self.service().query(mode='recorded')
        site = r['records'][0]
        self.assertEqual(site['site_id'], 'seoul:OA-22856:1081')
        self.assertEqual(site['fields']['housing_total']['value'], 983)
        self.assertEqual(site['fields']['housing_sale']['value'], 835)
        self.assertEqual(site['fields']['housing_total']['evidence']['reference_date'], '2026-06-30')
        for key in ('parcel_ids', 'geometry', 'land_price_krw_m2', 'legal_site_area_m2', 'authoritative_rule'):
            self.assertIsNone(site['fields'][key]['value'])
        self.assertEqual(r['freshness']['reference'], 'current')

    def test_buildings_replay_r3_normalization_exactly(self):
        r = self.service().query('buildings', mode='recorded')
        original = read_json(ROOT / 'data/processed/building_dong_observed_sample.json')['records']
        self.assertEqual(len(r['records']), 10)
        self.assertEqual(r['total_count'], 2978)
        for got, expected in zip(r['records'], original):
            for key in got:
                self.assertEqual(got[key]['value'], expected[key])
            self.assertEqual(got['pnu']['evidence']['status'], 'derived')
            self.assertIsNone(got['geometry']['value'])
            self.assertIsNone(got['pnu']['evidence']['reference_date'])
        self.assertEqual(sum(x['site_area_m2']['value'] == 0 for x in r['records']), 7)

    def test_recorded_features_and_legitimate_empty_preserved(self):
        parcels = self.service().query('parcels', mode='recorded')
        self.assertEqual(len(parcels['records']), 3)
        self.assertEqual(len(parcels['lookups']), 9)
        self.assertEqual(sum(x['state'] == 'empty' for x in parcels['lookups']), 6)
        self.assertEqual(len(self.service().query('zones', mode='recorded')['records']), 13)
        land = self.service().query('land_use', mode='recorded')
        self.assertEqual(land['state'], 'empty')
        self.assertEqual(land['records'], [])
        self.assertEqual(land['total_count'], 0)

    def test_recorded_market_auth_error_is_not_empty(self):
        r = self.service().query('market', mode='recorded')
        self.assertEqual(r['state'], 'auth_error')
        self.assertIsNone(r['records'])

    def test_snapshot_bytes_match_original_manifest(self):
        for path in (ROOT / 'reports').glob('*/raw_manifest.json'):
            for entry in read_json(path):
                sample = ROOT / entry.get('sample_path', 'absent')
                if sample.is_file():
                    self.assertEqual(hashlib.sha256(sample.read_bytes()).hexdigest(), entry['saved_sha256'])

    def test_stale_retrieval_and_reference_age_are_separate(self):
        service = DataService(now='2027-11-05T10:00:00+00:00')
        r = service.query(mode='recorded')
        self.assertEqual(r['state'], 'stale')
        self.assertEqual(r['freshness'], {'retrieval': 'stale', 'reference': 'stale'})
        r = service.query('land_use', mode='recorded')
        self.assertEqual(r['state'], 'empty')
        self.assertEqual(r['freshness']['retrieval'], 'stale')
        self.assertEqual(r['freshness']['reference'], 'unknown')

    def test_snapshot_version_change_detected(self):
        with patch('services.data_adapter.service.read_json', return_value={'contract_version': 'r3-v2'}):
            self.assertEqual(self.service().query(mode='recorded')['state'], 'version_changed')
        with patch('services.data_adapter.service.hashlib.sha256') as sha:
            sha.return_value.hexdigest.return_value = 'changed'
            self.assertEqual(self.service().query('parcels', mode='recorded')['state'], 'version_changed')

    def test_live_opt_in_supported_scope_and_credentials(self):
        self.assertEqual(self.service().query(mode='live')['state'], 'disabled')
        self.assertEqual(self.service(enable_live=True).query('zones', mode='live')['state'], 'unsupported')
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.service(enable_live=True).query('buildings', mode='live')['state'], 'auth_error')
        self.assertEqual(self.live(None, source='parcels', query={'pnu': 'bad'})['state'], 'missing_fields')
        self.assertEqual(self.live(None, query={'sigunguCd': '00000'})['state'], 'unsupported')

    def test_live_uses_r3_parser(self):
        r = self.live(recorded_capture('quoted-building-gocheok-dong.txt'))
        self.assertEqual(r['state'], 'ready')
        self.assertEqual(len(r['records']), 10)

    def test_auth_error_and_malformed_body_are_distinct(self):
        r = self.live(recorded_capture('quoted-market.txt', status=403))
        self.assertEqual(r['state'], 'auth_error')
        r = self.live(recorded_capture('quoted-building.txt'))
        self.assertEqual(r['state'], 'malformed_response')

    def test_timeout_and_source_failure_no_secret_leak(self):
        for exc, state in [(requests.Timeout('secret echo'), 'timeout'),
                           (requests.ConnectionError('secret echo'), 'source_failure')]:
            with patch('services.data_adapter._r3.acquisition.http.requests.get', side_effect=exc):
                r = self.live(capture)
            self.assertEqual(r['state'], state)
            self.assertNotIn('secret', json.dumps(r))

    def test_fallback_retains_failure_and_observed_time(self):
        def failed(*args):
            return {'outcome': 'transport_error', 'error_type': 'Timeout'}
        r = self.live(failed, fallback=True)
        self.assertEqual(r['state'], 'timeout')
        self.assertIsNone(r['records'])
        self.assertEqual(r['fallback']['mode'], 'recorded')
        self.assertEqual(r['fallback']['records'][0]['pnu']['evidence']['status'], 'derived')
        self.assertNotEqual(r['fallback']['records'][0]['pnu']['evidence']['retrieved_at'], NOW)
        p = self.live(failed, source='parcels', query={'pnu': '1153010600100010003'}, fallback=True)
        self.assertLessEqual(len(p['fallback']['records']), 1)
        self.assertNotIn('lookups', p['fallback'])
        p = self.live(failed, source='parcels', query={'pnu': '1153010600199999999'}, fallback=True)
        self.assertIsNone(p['fallback']['records'])
        self.assertEqual(p['fallback']['state'], 'missing_fields')

    def test_duplicate_missing_and_zero_with_live_payload(self):
        def fixture(source, endpoint, params, kind, output, secrets):
            item = {'mgmBldrgstPk': 'A', 'platArea': '0'}
            body = json.dumps({'response': {'header': {'resultCode': '00'},
                              'body': {'totalCount': 2, 'items': {'item': [item, item]}}}}).encode()
            output.write_bytes(body)
            return {'source': source, 'endpoint': endpoint, 'retrieved_at': NOW,
                    'response_sha256': hashlib.sha256(body).hexdigest(),
                    'http_status': 200, **classify(200, body, 'rest')}
        r = self.live(fixture)
        self.assertEqual(r['duplicates'], ['A'])
        self.assertEqual(r['state'], 'missing_fields')
        self.assertEqual(len(r['records']), 1)
        self.assertEqual(r['records'][0]['site_area_m2']['value'], 0)
        self.assertIsNone(r['records'][0]['pnu']['value'])

    def test_consumer_contract_identity_version_and_unknown(self):
        for mode in ('mock', 'recorded'):
            r = self.service().query(mode=mode)
            site = r['records'][0]
            c = atlas_screening_input(r, expected_site_id=site['site_id'], expected_version=site['version'])
            self.assertEqual(c['screening_state'], 'needs_data')
            self.assertFalse(c['can_calculate_site_area_or_price'])
            for kwargs in ({'expected_site_id': 'other'}, {'expected_version': 'old'}):
                with self.assertRaises(ValueError):
                    atlas_screening_input(r, **kwargs)
        with self.assertRaises(ValueError):
            atlas_screening_input(self.service().query('parcels', mode='recorded'))
        r['contract_version'] = 'next'
        with self.assertRaises(ValueError):
            atlas_screening_input(r)

    def test_source_version_conflict(self):
        self.assertEqual(self.service().query(expected_source_version='other')['state'], 'version_changed')
        self.assertEqual(self.service().query('buildings', mode='live', expected_source_version='WFS-2.0')['state'], 'version_changed')

    def test_live_parcel_missing_geometry_and_pnu(self):
        def fixture(source, endpoint, params, kind, output, secrets):
            body = json.dumps({'type': 'FeatureCollection', 'features': [
                {'type': 'Feature', 'properties': {}, 'geometry': None}]}).encode()
            output.write_bytes(body)
            return {'source': source, 'endpoint': endpoint, 'retrieved_at': NOW,
                    'http_status': 200, **classify(200, body, kind)}
        result = self.live(fixture, source='parcels', query={'pnu': '1153010600100010003'})
        self.assertEqual(result['state'], 'missing_fields')
        self.assertIsNone(result['records'][0]['geometry']['value'])
        self.assertIsNone(result['records'][0]['pnu']['value'])

    def test_successful_empty_buildings(self):
        def fixture(source, endpoint, params, kind, output, secrets):
            body = b'<response><header><resultCode>00</resultCode></header><body><totalCount>0</totalCount><items/></body></response>'
            output.write_bytes(body)
            return {'source': source, 'endpoint': endpoint, 'retrieved_at': NOW,
                    'http_status': 200, **classify(200, body, kind)}
        result = self.live(fixture)
        self.assertEqual(result['state'], 'empty')
        self.assertEqual(result['records'], [])

    def test_live_scope_and_crs_changes_fail_closed(self):
        for crs, parcel_id, state in [('EPSG:5179', '1153010600100010003', 'version_changed'),
                                      ('EPSG:4326', '1153010600100090000', 'source_failure')]:
            def fixture(source, endpoint, params, kind, output, secrets):
                body = json.dumps({'type': 'FeatureCollection',
                    'crs': {'type': 'name', 'properties': {'name': crs}},
                    'features': [{'type': 'Feature', 'properties': {'pnu': parcel_id},
                                  'geometry': {'type': 'Polygon', 'coordinates': []}}]}).encode()
                output.write_bytes(body)
                return {'source': source, 'endpoint': endpoint, 'retrieved_at': NOW,
                        'http_status': 200, **classify(200, body, kind)}
            result = self.live(fixture, source='parcels', query={'pnu': '1153010600100010003'})
            self.assertEqual(result['state'], state)
            self.assertIsNone(result['records'])

    def test_r3_capture_redacts_echoed_keys(self):
        class Response:
            status_code = 200
            text = '<error>test-secret</error>'
            content = text.encode()
            headers = {}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'body'
            with patch('services.data_adapter._r3.acquisition.http.requests.get', return_value=Response()):
                result = capture('test', 'https://example.test', {'key': 'test-secret'}, 'rest', path, ('test-secret',))
            self.assertNotIn('test-secret', path.read_text())
            self.assertNotIn('test-secret', json.dumps(result))

    def test_json_schema_all_modes_and_handoff_fixtures(self):
        schema = read_json(Path('services/data_adapter/schema.json'))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        with patch('services.data_adapter._r3.acquisition.http.requests.get') as network:
            for source in ('sites', 'buildings', 'parcels', 'zones', 'land_use', 'market'):
                for mode in ('mock', 'recorded', 'live'):
                    validator.validate(self.service().query(source, mode=mode))
            network.assert_not_called()
        for path in Path('tests/fixtures/b1').glob('*.json'):
            validator.validate(read_json(path))

    def test_all_domain_fields_have_provenance(self):
        required = {'source_id', 'source_url', 'reference_date', 'retrieved_at',
                    'spatial_scope', 'unit', 'transformation_version', 'status', 'source_version'}
        for source in ('sites', 'buildings', 'parcels', 'zones'):
            r = self.service().query(source, mode='recorded')
            for record in r['records']:
                fields = record['fields'] if source == 'sites' else record
                for name, value in fields.items():
                    for item in (value.values() if name == 'properties' else [value]):
                        self.assertTrue(required <= item['evidence'].keys())
                        self.assertIsNotNone(item['evidence']['source_id'])
                        self.assertIsNotNone(item['evidence']['retrieved_at'])

    def test_parcel_geometry_matches_preserved_r3_output(self):
        original = read_json(ROOT / 'data/processed/localhost_parcel_zone_sample.json')
        current = self.service().query('parcels', mode='recorded')['records']
        self.assertEqual({r['pnu']['value']: r['geometry']['value'] for r in current},
                         {r['pnu']: r['geometry'] for r in original['parcels']})


if __name__ == '__main__':
    unittest.main()
