from dataclasses import asdict, replace
from http.server import HTTPServer
import json
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from services.screening_adapter import ScreeningService
from services.screening_adapter.ratio_evidence import RatioEvidence
from services.x1_consumer.api import Handler


class RatioDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.binding = {'site_id': 'fixture:wondae', 'site_version': 'v1', 'source_snapshot': 'snapshot-1'}
        self.a2 = RatioEvidence(
            site_id=self.binding['site_id'], metric='FAR', scope='A2',
            definition='far_counted_floor_area_over_site_area', edition='2023-215',
            reference_date='2023-10-30', source='https://eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=626458',
            approved_value='404', plan_limit='400', limit_source='https://example.org/plan',
            limit_edition='2021-417', limit_applies_to_edition='2023-215', limit_date='2021-12-30',
            limit_kind='plan_limit', limit_scope='A2', limit_definition='far_counted_floor_area_over_site_area',
            source_verified=True, limit_source_verified=True, far_category_resolved=False)

    def assert_held(self, result, reason):
        self.assertEqual(result['comparison'], {'state': 'non_comparable', 'reason': reason, 'delta': None})
        self.assertEqual(result['legal_status'], 'needs_expert')
        self.assertIsNone(result['legal_threshold'])
        self.assertEqual(result['active_real_rules'], 0)
        self.assertFalse(result['legal_approval'])
        self.assertEqual(result['evidence_status'], 'caller_supplied_unverified')

    def test_http_wondae_a2_three_limits_are_non_comparable(self):
        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            for limit in ('400', '405', '800'):
                with self.subTest(limit=limit):
                    payload = {'ratio_diagnostic': {'binding': self.binding,
                               'evidence': asdict(replace(self.a2, plan_limit=limit))}}
                    request = Request(f'http://127.0.0.1:{server.server_port}/api/b2/evaluate',
                                      json.dumps(payload).encode(), {'Content-Type': 'application/json'})
                    with urlopen(request, timeout=5) as response:
                        self.assertEqual(response.status, 200)
                        result = json.load(response)
                    self.assertEqual(result['contract_version'], 'b2-ratio-diagnostic-1')
                    self.assertEqual(result['binding'], self.binding)
                    self.assertEqual(result['evidence']['approved_value'], '404')
                    self.assertEqual(result['evidence']['plan_limit'], limit)
                    self.assert_held(result, 'far_unit_inconsistency')
            wrong = {'ratio_diagnostic': {'binding': {**self.binding, 'site_id': 'other'},
                                          'evidence': asdict(self.a2)}}
            request = Request(f'http://127.0.0.1:{server.server_port}/api/b2/evaluate',
                              json.dumps(wrong).encode(), {'Content-Type': 'application/json'})
            with self.assertRaises(HTTPError) as error:
                urlopen(request, timeout=5)
            self.assertEqual(error.exception.code, 400)
            error.exception.close()
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=3)

    def test_service_additional_cases_and_binding(self):
        service = ScreeningService()
        a1 = replace(self.a2, scope='A1', limit_scope='A1', approved_value='253', plan_limit='250',
                     far_category_resolved=True, limit_kind='ordinance_baseline')
        self.assert_held(service.evaluate_ratio_diagnostic(self.binding, asdict(a1)), 'incompatible_limit_definition')
        bcr = replace(self.a2, metric='BCR', scope='aggregate', limit_scope='lot', approved_value='18.44',
                      plan_limit='60', definition='footprint_over_site_area', limit_definition='footprint_over_site_area')
        self.assert_held(service.evaluate_ratio_diagnostic(self.binding, asdict(bcr)), 'incompatible_scope')
        far = replace(self.a2, gross_floor_area='439709.775', legal_site_area='102128.70', far_floor_area=None)
        result = service.evaluate_ratio_diagnostic(self.binding, asdict(far))
        self.assertEqual(result['arithmetic']['reason'], 'far_floor_area_missing')
        self.assertIsNone(result['arithmetic']['calculated_percent'])
        self.assertEqual(result['evidence']['gross_floor_area'], '439709.775')
        with self.assertRaises(ValueError):
            service.evaluate_ratio_diagnostic({**self.binding, 'site_id': 'other'}, asdict(self.a2))

    def test_malformed_attestations_and_values_are_rejected(self):
        service = ScreeningService()
        for changes in ({'source_verified': 'true'}, {'plan_limit': 'NaN'}, {'metric': 'other'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                service.evaluate_ratio_diagnostic(self.binding, {**asdict(self.a2), **changes})
