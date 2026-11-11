"""Observer fixture preflight over real offline Review HTTP; no user observations."""
from copy import deepcopy
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from services.review_ui.server import Handler


class ObservationFixturePreflight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()

    def setUp(self):
        self.created = []

    def tearDown(self):
        for session_id in self.created:
            self.call('/api/x1/sessions/' + session_id, method='DELETE')

    def call(self, path, body=None, *, status=200, method=None):
        request = Request(f'http://127.0.0.1:{self.http.server_port}' + path,
                          None if body is None else json.dumps(body).encode(),
                          {'Content-Type': 'application/json'}, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.status, status)
            return json.load(response)

    def create(self):
        session = self.call('/api/x1/sessions', {'case': 'synthetic'}, status=201)
        self.created.append(session['session_id'])
        return self.command(session, 'calculate')

    def command(self, session, operation, **fields):
        return self.call('/api/x1/sessions/' + session['session_id'] + '/commands', dict(
            operation=operation, operation_id=f"d3-{operation}-{session['event_version']}",
            revision=session['view']['revision'], **fields))

    def risk(self, session, axis, values, operation='d3-points'):
        path = '/api/x1/sessions/' + session['session_id'] + '/risk/'
        baseline = self.call(path + 'baseline')
        group = self.call(path + 'run', dict(baseline=baseline, operation_id=operation,
                          variable=axis, values=values, goal=None))
        self.assertEqual(group['scope'], 'scenario_only')
        self.assertEqual(group, self.call(path + 'result', dict(baseline=baseline, operation_id=operation)))
        self.assertEqual(group['baseline']['run']['source_mode'], 'mock')
        current = self.call('/api/x1/sessions/' + session['session_id'])
        self.assertEqual(current['event_version'], session['event_version'])
        self.assertEqual(current['view'], session['view'])
        self.assertEqual(session['view']['legal_status'], 'needs_expert')
        self.assertFalse(session['view']['actual_project_verified'])
        return path, baseline, group

    def edit_and_calculate(self, session, request):
        view = session['view']
        edited = self.command(session, 'edit', request=request)
        self.assertIsNone(edited['view']['result'])
        mapping = {**view['screening_mapping'], 'plan_version': edited['view']['request']['plan']['version']}
        attached = self.command(edited, 'attach_screening', input=view['screening_input'],
                                rule_id=view['rule_id'], mapping=mapping)
        return self.command(attached, 'calculate')

    def test_T4_one_percentage_point_is_not_a_guaranteed_visible_change(self):
        session = self.create()
        self.assertEqual(session['view']['request']['finance']['loan']['annual_rate_bps']['value'], 1200)
        _, _, group = self.risk(session, 'interest_rate', [1200, 1300, 2400])
        # Existing tiny-KRW DEV1 fixture: 1000 revenue - 430 nonfinance cost - 3 fees.
        # Monthly whole-KRW interest on opening debt 300 then 200: 12% and 13%
        # both round to 3+2; 24% gives 6+4. No expectation is read from the reply.
        self.assertEqual([p['metrics']['project_profit']['alternative'] for p in group['points']], [562, 562, 557])
        self.assertEqual([p['metrics']['project_profit']['delta'] for p in group['points']], [0, 0, -5])
        for point in group['points']:
            self.assertEqual(point['metrics']['maximum_cash_deficit']['alternative'], 0)
            self.assertIsNone(point['metrics']['first_shortfall_month']['alternative'])

    def test_T4_positive_profit_can_coexist_with_monthly_shortfall(self):
        _, _, group = self.risk(self.create(), 'construction_cost', ['0.030'])
        metrics = group['points'][0]['metrics']
        # Existing RS1/FS2 regression expectations, not measured user answers.
        self.assertEqual(metrics['project_profit']['alternative'], 272)
        self.assertEqual(metrics['maximum_cash_deficit']['alternative'], 118)
        self.assertEqual(metrics['first_shortfall_month']['alternative'], '2026-11')

    def test_T5_partial_coverage_suppresses_total_profit_without_zero_filling(self):
        session = self.create()
        request = deepcopy(session['view']['request'])
        request['budget']['coverage'] = 'partial'
        partial = self.edit_and_calculate(session, request)
        _, _, group = self.risk(partial, 'sale_price', [0])
        metrics = group['points'][0]['metrics']
        self.assertEqual(metrics['project_profit'], dict(baseline=None, alternative=None, delta=None, reason='partial_coverage'))
        self.assertEqual(metrics['maximum_cash_deficit']['alternative'], 808)
        self.assertIsNone(group['boundary_candidate'])

    def test_T6_edit_and_undo_require_a_new_baseline(self):
        session = self.create()
        path, baseline, _ = self.risk(session, 'interest_rate', [1200])
        ref = dict(baseline=baseline, operation_id='d3-points')
        edited = self.command(session, 'edit', request=session['view']['request'])
        self.assertIsNone(edited['view']['result'])
        self.assertEqual(self.call(path + 'result', ref, status=409)['error'], 'risk_baseline_changed')
        undone = self.command(edited, 'undo')
        self.assertIsNone(undone['view']['result'])
        self.assertEqual(self.call(path + 'result', ref, status=409)['error'], 'risk_baseline_changed')

    def test_P23_missing_and_duplicate_points_are_not_explicit_zero(self):
        _, _, group = self.risk(self.create(), 'interest_rate', [None, 0, 0])
        missing, zero, duplicate = group['points']
        self.assertEqual(missing['reason'], 'invalid_or_missing_point_input')
        self.assertIsNone(missing['metrics'])
        self.assertEqual(zero['value'], 0)
        self.assertEqual(zero['metrics']['project_profit']['alternative'], 567)
        self.assertEqual(duplicate['reason'], 'duplicate_point')
        self.assertIsNone(duplicate['metrics'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
