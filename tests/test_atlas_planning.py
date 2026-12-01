import unittest
from unittest.mock import Mock, patch

import requests
from shapely.geometry import box, mapping

from services.review_ui.atlas_designations import lookup_designations
from services.review_ui.atlas_planning import feature_properties, intersection, parse_page, parse_request, response_for


class AtlasPlanningTests(unittest.TestCase):
    def test_invalid_polygon_keeps_valid_features_and_reports_partial(self):
        bounds = (126.85, 37.5, 126.851, 37.501)
        valid = mapping(box(*bounds))
        invalid = {'type': 'Polygon', 'coordinates': [[
            (126.85, 37.5), (126.851, 37.501), (126.85, 37.501),
            (126.851, 37.5), (126.85, 37.5),
        ]]}
        rows = [{'id': str(i), 'geometry': geom, 'properties': {'uname': label}}
                for i, (geom, label) in enumerate(((invalid, 'unknown'), (valid, 'valid')))]
        body = {'response': {'status': 'OK', 'record': {'total': 2, 'current': 2},
                            'page': {'total': 1, 'current': 1},
                            'result': {'featureCollection': {'features': rows}}}}
        with patch('services.review_ui.atlas_planning.atlas_credentials', return_value=('fixture', 'localhost')), \
                patch('services.review_ui.atlas_planning.requests.get',
                      return_value=Mock(status_code=200, json=Mock(return_value=body))):
            result = response_for('LT_C_UQ111', bounds)
        self.assertEqual((result['state'], result['omitted_features']), ('partial', 1))
        self.assertEqual([f['properties']['label'] for f in result['features']], ['valid'])

    def test_plan_notice_requires_the_reviewed_feature_and_geometry(self):
        layer = 'LT_C_UPISUQ161'
        raw = {
            'signgu_se': '41210', 'present_sn': '41210UQ161PS201502020008',
            'ntfc_sn': '41210NTC202505160159', 'dgm_nm': '철산동단독필지',
        }
        # Model the reviewed digest without including provider coordinates in tests.
        geometry = box(126, 37, 127, 38)
        with patch('services.review_ui.atlas_planning.sha256') as digest:
            digest.return_value.hexdigest.return_value = (
                '7d425f09b5903ec4f52571e5480747b10e4809cbaa481154de59f71167ef2ff5'
            )
            result = feature_properties(layer, raw, geometry)
        self.assertTrue(result['notice']['url'].endswith('seq=611925'))
        self.assertIn('2025-05-16', result['notice']['label'])
        self.assertEqual(result['plan_notices']['boundary_status'], 'confirmed')
        self.assertTrue(result['plan_notices']['related'][0]['missing_from_snapshot'])

        result = feature_properties(layer, raw, geometry)
        self.assertIsNone(result['notice'])
        self.assertEqual(result['plan_notices']['boundary_status'], 'related')
        self.assertEqual(len(result['plan_notices']['related']), 2)

        result = feature_properties(layer, dict(raw, present_sn='different'), geometry)
        self.assertIsNone(result['notice'])
        self.assertEqual(result['plan_notices']['boundary_status'], 'unverified')
        self.assertEqual(result['plan_notices']['related'], [])

    def test_failure_states_and_existing_classification(self):
        bounds = (126.85, 37.5, 126.851, 37.501)
        for error, state in [('planning_auth_failed', 'auth_failed'), ('planning_provider_error', 'provider_failed'),
                             ('planning_feature_limit', 'feature_limit'), ('planning_incomplete', 'incomplete'),
                             ('planning_invalid_feature', 'invalid_response')]:
            with self.subTest(state=state), patch('services.review_ui.atlas_planning.retrieve', side_effect=ValueError(error)):
                self.assertEqual(response_for('LT_C_UQ111', bounds)['state'], state)
        with self.assertRaisesRegex(ValueError, 'planning_feature_limit'):
            parse_page({'response': {'status': 'OK', 'record': {'total': 501, 'current': 100},
                                     'page': {'total': 6}}}, 1)
        properties = feature_properties('LT_C_UQ111', {'uname': '준공업지역', 'atrb_se': 'test'}, box(*bounds))
        self.assertEqual((properties['label'], properties['code']), ('준공업지역', 'test'))

    def test_map_projection_keeps_only_rendering_attributes(self):
        from services.review_ui.server import atlas_layer_response
        item = {'type': 'Feature', 'geometry': mapping(box(126, 37, 127, 38)),
                'properties': {'label': '준공업지역', 'code': 'UQ', 'notice_id': 'private-to-detail'}}
        result = atlas_layer_response('view=map&layer=LT_C_UQ111&bbox=126,37,127,38',
                                      lambda query: {'features': [item]})
        self.assertEqual(result['features'][0]['properties'], {'label': '준공업지역', 'code': 'UQ'})

    @patch.dict('os.environ', {'VWORLD_API_KEY': 'fallback', 'VWORLD_DOMAIN': 'https://example.test'}, clear=True)
    def test_planning_uses_legacy_key_fallback(self):
        from services.review_ui.atlas_planning import retrieve
        body = {'response': {'status': 'NOT_FOUND', 'record': {'total': 0, 'current': 0}, 'page': {'total': 0}}}
        retrieve.cache_clear()
        with patch('services.review_ui.atlas_planning.requests.get', return_value=Mock(status_code=200, json=Mock(return_value=body))) as get:
            retrieve('LT_C_UQ111', (126.85, 37.5, 126.851, 37.501), 0)
        self.assertEqual(get.call_args.kwargs['params']['key'], 'fallback')
        self.assertEqual(get.call_args.kwargs['params']['domain'], 'https://example.test')
        retrieve.cache_clear()

    def test_topology(self):
        parcel = box(0, 0, 2, 2)
        self.assertEqual(intersection(parcel, box(0, 0, 3, 3)), 'contained')
        self.assertEqual(intersection(parcel, box(1, 0, 4, 3)), 'overlap')
        self.assertEqual(intersection(parcel, box(2, 0, 4, 2)), 'touching')
        self.assertIsNone(intersection(parcel, box(3, 0, 4, 2)))

    def test_response_is_complete_before_use(self):
        self.assertEqual(parse_page({'response': {
            'status': 'NOT_FOUND', 'record': {'total': '0', 'current': '0'}, 'page': {'total': '0'},
        }}, 1), ([], 0, 0))
        with self.assertRaisesRegex(ValueError, 'planning_auth_failed'):
            parse_page({'response': {'status': 'ERROR', 'error': {'code': 'INVALID_KEY'}}}, 1)
        with self.assertRaisesRegex(ValueError, 'planning_incomplete'):
            parse_page({'response': {'status': 'OK', 'record': {'total': 2, 'current': 1},
                'page': {'total': 1, 'current': 1}, 'result': {'featureCollection': {'features': [{}]}},
            }}, 1)

    def test_bounds_and_unavailable_are_distinct(self):
        layer = 'LT_C_UQ111'
        self.assertEqual(parse_request('layer=LT_C_UQ111&bbox=126,37,127,38')[0], layer)
        with self.assertRaisesRegex(ValueError, 'invalid_planning_layer'):
            parse_request('layer=arbitrary&bbox=126,37,127,38')
        self.assertEqual(response_for(layer, (1, 1, 2, 2))['state'], 'outside')
        self.assertEqual(response_for(layer, (126, 37, 127, 38))['state'], 'zoom_in')
        with patch('services.review_ui.atlas_planning.retrieve', side_effect=requests.Timeout):
            result = response_for(layer, (126.85, 37.5, 126.851, 37.501))
        self.assertEqual((result['state'], result['coverage'], result['features']), ('provider_failed', 'unknown', []))

    @patch.dict('os.environ', {'v_world_api': 'fixture-vworld', 'VWORLD_DOMAIN': 'http://localhost'}, clear=True)
    @patch('services.review_ui.atlas_designations.requests.get')
    def test_ned_incomplete_and_error(self, fetch):
        pnu = '1153010600100630006'
        responses = [{'landUses': {'totalCount': 2, 'field': [{'pnu': pnu}]}},
                     {'landUses': {'resultCode': 'INVALID_KEY'}}, {'landUses': {'totalCount': 0}}]
        fetch.side_effect = [Mock(status_code=200, json=Mock(return_value=body)) for body in responses]
        self.assertEqual([lookup_designations(pnu)['state'] for _ in responses], ['incomplete', 'failed', 'complete'])
        self.assertEqual(fetch.call_args.kwargs['params'], {
            'pnu': pnu, 'format': 'json', 'numOfRows': 100, 'pageNo': 1,
            'key': 'fixture-vworld', 'domain': 'http://localhost',
        })
