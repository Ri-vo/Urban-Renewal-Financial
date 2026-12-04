"""#244 E2-02: the server selects baseline-bound historical calculations in one read."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from jsonschema import Draft202012Validator

from services.management.repository import MemoryRepository
from services.management.service import ManagementError, ManagementService
from services.management.test_store import registration
from services.review_ui.server import Handler

BASE_INPUT = {'plan': {'version': 1}, 'finance': {'debt': 0}}


def calculation(pid, cid, forecast_version, *, status='calculated', baseline_version=1, finance_input=BASE_INPUT,
                project_id=None):
    return dict(id=cid, binding=dict(project_id=project_id or pid, baseline_version=baseline_version,
                                     forecast_version=forecast_version, model_version='dev1-monthly-1.0',
                                     input_hash='0' * 64, x1_binding={}),
                input=dict(finance_input), result={'status': status, 'binding': {}},
                scope='scenario_only', actual_pf_eligibility='not_assessed',
                distribution_eligibility='not_assessed', timestamp='2026-12-04T00:00:0%dZ' % forecast_version)


class BaselineCalculationTests(unittest.TestCase):
    def setUp(self):
        self.repository = MemoryRepository()
        self.service = ManagementService(self.repository)
        entry = registration()
        entry['baseline'] = dict(entry['baseline'], finance_input=BASE_INPUT)
        self.pid = self.service.register(entry)[0]['id']

    def inject(self, forecast_version, *calculations):
        with self.repository.transaction() as state:
            project = state['projects'][self.pid]
            project['forecast_version'] = forecast_version
            for item in calculations:
                project['calculations'][item['id']] = item

    def test_selects_only_calculated_baseline_input_results_newest_first(self):
        pid = self.pid
        older = calculation(pid, 'a' * 32, 1)
        newer = calculation(pid, 'b' * 32, 2)
        self.inject(4, older, newer,
                    calculation(pid, 'c' * 32, 3, finance_input={'plan': {'version': 2}, 'finance': {'debt': 9}}),
                    calculation(pid, 'd' * 32, 4, status='blocked_missing_inputs'),
                    calculation(pid, 'e' * 32, 5),
                    calculation(pid, 'f' * 32, 2, baseline_version=2),
                    calculation(pid, '1' * 32, 2, project_id='0' * 32),
                    calculation(pid, '2' * 32, 0))
        reply = self.service.baseline_calculations(pid, 1)
        self.assertEqual(reply['baseline'], self.service.baseline(pid, 1))
        self.assertEqual([item['id'] for item in reply['calculations']], [newer['id'], older['id']])
        self.assertEqual(reply['calculations'][0], newer)

    def test_skips_newest_mismatch_and_blocked_to_reach_an_older_calculated_result(self):
        pid = self.pid
        self.inject(3, calculation(pid, 'a' * 32, 1),
                    calculation(pid, 'b' * 32, 2, status='blocked_missing_inputs'),
                    calculation(pid, 'c' * 32, 3, finance_input={'plan': {'version': 2}}))
        self.assertEqual([item['id'] for item in self.service.baseline_calculations(pid, 1)['calculations']], ['a' * 32])

    def test_empty_and_unknown_versions(self):
        self.assertEqual(self.service.baseline_calculations(self.pid, 1)['calculations'], [])
        with self.assertRaises(ManagementError) as raised:
            self.service.baseline_calculations(self.pid, 2)
        self.assertEqual(raised.exception.status, 404)


class BaselineCalculationHttpTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.server.management_service = ManagementService(MemoryRepository())

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        data = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=data, headers={'Content-Type': 'application/json'} if data else {})
        response = conn.getresponse()
        result = (response.status, json.loads(response.read()))
        conn.close()
        return result

    def test_route_contract_and_query_rejection(self):
        status, project = self.request('POST', '/api/management/projects', registration())
        self.assertEqual(status, 201)
        path = '/api/management/projects/' + project['id'] + '/baselines/1/calculations'
        status, body = self.request('GET', path)
        self.assertEqual(status, 200)
        doc = json.loads((Path(__file__).parent / 'openapi.json').read_text(encoding='utf-8'))
        operation = doc['paths']['/api/management/projects/{id}/baselines/{version}/calculations']['get']
        schema = dict(operation['responses']['200']['content']['application/json']['schema'], components=doc['components'])
        Draft202012Validator(schema).validate(body)
        self.assertEqual(body, {'baseline': self.request('GET', path.removesuffix('/calculations'))[1], 'calculations': []})
        self.assertEqual(self.request('GET', path + '?historical=1'), (400, {'error': 'invalid_query'}))
        self.assertEqual(self.request('GET', path.replace('/1/', '/x/')), (400, {'error': 'invalid_input'}))
        self.assertEqual(self.request('GET', path.replace('/1/', '/9/'))[0], 404)
        self.assertEqual(self.request('POST', path, {})[0], 405)


if __name__ == '__main__':
    unittest.main()
