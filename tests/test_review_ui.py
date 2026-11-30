"""Actual same-origin handler with X1 requests, financial golden checks and asset boundaries."""
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import unittest
from unittest.mock import patch
from services.review_ui.server import Handler
from services.review_ui.sources import inspect


class ReviewUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.thread=Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(2)

    def api(self,path,body):
        with urlopen(Request(self.url+path,json.dumps(body).encode(),{'Content-Type':'application/json'}),timeout=3) as r:
            return json.load(r)

    def command(self,s,op,**extra):
        return self.api('/api/x1/sessions/'+s['session_id']+'/commands',dict(operation=op,operation_id=op+str(s['event_version']),revision=s['view']['revision'],**extra))

    def test_catalog_review_binds_recorded_projects_without_filling_finance_gaps(self):
        from urllib.parse import urlencode
        from services.review_ui.project_review import CATALOG_EDITION

        def inspect_source(**query):
            url = self.url + '/api/review/project-source?' + urlencode(query)
            with urlopen(url, timeout=10) as response:
                return json.load(response)['response']

        def select(source):
            return dict(source_case='recorded', catalog_id=source['project_review']['catalog_id'],
                        source_snapshot=source['snapshot_id'], site_id=source['records'][0]['site_id'],
                        use_fallback=False, confirm_assumptions=True)

        gocheok = inspect_source(catalog_id=f'{CATALOG_EDITION}:806')
        sindang = inspect_source(catalog_id=f'{CATALOG_EDITION}:1185')
        for site_id, expected in (('seoul:OA-22856:1081', gocheok), ('seoul:OA-22856:2065', sindang)):
            self.assertEqual(inspect_source(site_id=site_id), expected)
        for unsupported_query in ({'catalog_id': f'{CATALOG_EDITION}:1161'}, {'site_id': 'seoul:OA-22856:1'}):
            with self.assertRaises(HTTPError) as unsupported:
                inspect_source(**unsupported_query)
            self.assertEqual(unsupported.exception.code, 404)
        with self.assertRaises(HTTPError) as invalid:
            inspect_source(catalog_id=f'{CATALOG_EDITION}:806', site_id='seoul:OA-22856:1081')
        self.assertEqual(invalid.exception.code, 400)
        for mismatch in ({'catalog_id': select(sindang)['catalog_id']}, {'site_id': select(sindang)['site_id']},
                         {'source_snapshot': '0' * 64}):
            with self.assertRaises(HTTPError) as rejected:
                self.api('/api/review/sessions', {**select(gocheok), **mismatch})
            self.assertEqual(rejected.exception.code, 409)

        first = self.api('/api/review/sessions', select(gocheok))
        second = self.api('/api/review/sessions', select(sindang))
        initial = first['view']['request']
        self.assertEqual(initial['plan']['areas']['building_footprint_m2'], '6820.3287')
        self.assertEqual(initial['plan']['areas']['legal_site_area_m2'], '33672.80')
        self.assertEqual(initial['plan']['areas']['observed_total_gfa_m2'], '147240.4031')
        self.assertIsNone(initial['plan']['construction_basis_area_m2'])
        self.assertEqual(initial['plan']['products'][0]['private_m2'], '59.9816')
        self.assertEqual(sum(row['price_krw'] * row['units'] for row in initial['scenario']['price_rows']),
                         584_993_500_000)
        first['view']['request']['plan']['areas']['building_footprint_m2'] = '6900'
        edited = self.command(first, 'edit', request=first['view']['request'])
        screening = first['view']
        attached = self.command(edited, 'attach_screening', input=screening['screening_input'],
                                rule_id=screening['rule_id'], mapping={**screening['screening_mapping'],
                                    'plan_version': edited['view']['request']['plan']['version']})
        for session in (attached, second):
            reply = self.command(session, 'calculate')['view']
            self.assertEqual(reply['result']['status'], 'blocked_missing_inputs')
            self.assertIsNone(reply['result']['periods'])
            self.assertEqual(reply['legal_status'], 'needs_expert')
            self.assertIsNone(reply['claim_boundary']['legal_threshold'])
            self.assertNotIn('verified_site_identity', reply['claim_boundary'])
        plan = second['view']['request']['plan']
        self.assertEqual(plan['total_units'], 1426)
        self.assertEqual(plan['allocations'], dict(general_sale=None, member_including_reserved=None, rental=261))
        self.assertIsNone(plan['products'])
        self.assertIsNone(plan['areas']['building_footprint_m2'])
        self.assertIsNone(second['view']['request']['scenario']['price_rows'])

    def test_catalog_review_preserves_source_failure_in_postgres_mode(self):
        from urllib.parse import urlencode
        from services.review_ui.project_review import CATALOG_EDITION

        catalog_id = CATALOG_EDITION + ':806'
        with patch.dict('os.environ', {'URF_SOURCE_GEO_MODE': 'postgres', 'URF_SOURCE_GEO_POSTGRES_DSN': ''}):
            with self.assertRaises(HTTPError) as failure:
                urlopen(self.url + '/api/review/project-source?' + urlencode({'catalog_id': catalog_id}), timeout=3)
            self.assertEqual(failure.exception.code, 503)
            self.assertEqual(json.load(failure.exception)['error'], 'project_evidence_unavailable')
            selection = dict(source_case='recorded', catalog_id=catalog_id, site_id='seoul:OA-22856:1081',
                             source_snapshot='0' * 64, use_fallback=False, confirm_assumptions=True)
            with self.assertRaises(HTTPError) as failure:
                self.api('/api/review/sessions', selection)
            self.assertEqual(failure.exception.code, 503)
            self.assertEqual(json.load(failure.exception)['error'], 'project_evidence_unavailable')

    def test_react_entry_and_assets_preserve_security_and_api_routes(self):
        with TemporaryDirectory() as directory:
            build = Path(directory)
            with patch('services.review_ui.server.REACT_BUILD', build):
                with self.assertRaises(HTTPError) as unavailable:
                    urlopen(self.url+'/', timeout=3)
                self.assertEqual(unavailable.exception.code, 503)
                self.assertEqual(json.load(unavailable.exception)['error'], 'frontend_not_built')
                with urlopen(self.url+'/api/review/source?case=empty', timeout=3) as response:
                    self.assertEqual(json.load(response)['response']['records'], [])

                (build/'index.html').write_text('React entry', encoding='utf-8')
                (build/'assets').mkdir()
                (build/'assets'/'index-HASH.js').write_text('/* bundled */', encoding='utf-8')
                (build/'assets'/'index-HASH.css').write_text('/* bundled */', encoding='utf-8')
                (build/'private.js').write_text('/* outside assets */', encoding='utf-8')
                for path, content_type in (
                    ('/', 'text/html'), ('/assets/index-HASH.js', 'text/javascript'),
                    ('/assets/index-HASH.css', 'text/css'),
                ):
                    with urlopen(self.url+path, timeout=3) as response:
                        self.assertEqual(response.url, self.url+path)
                        self.assertEqual(response.headers.get_content_type(), content_type)
                        self.assertEqual(response.headers['Cache-Control'], 'no-store')
                        self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
                        self.assertIn("connect-src 'self'", response.headers['Content-Security-Policy'])
                        self.assertIn("script-src 'self'", response.headers['Content-Security-Policy'])
                for path in (
                    '/legacy/', '/candidate/', '/app.js', '/state.js', '/style.css',
                    '/assets/missing.js', '/assets/%2e%2e/private.js',
                ):
                    with self.assertRaises(HTTPError) as missing:
                        urlopen(self.url+path, timeout=3)
                    self.assertEqual(missing.exception.code, 404)

    def test_actual_ui_transport_edit_reattach_compute_and_delta(self):
        a=self.command(self.api('/api/x1/sessions',{}),'calculate')
        b=self.api('/api/x1/sessions',{})
        template=b['view'];request=json.loads(json.dumps(template['request']))
        request['scenario']['price_rows'][0]['price_krw']=9
        b=self.command(b,'edit',request=request)
        self.assertIsNone(b['view']['result'])
        mapping=template['screening_mapping'];mapping['plan_version']=b['view']['request']['plan']['version']
        b=self.command(b,'attach_screening',input=template['screening_input'],rule_id=template['rule_id'],mapping=mapping)
        b=self.command(b,'calculate')
        result=self.api('/api/x1/compare',dict(baseline_session_id=a['session_id'],alternative_session_id=b['session_id'],baseline_event_version=a['event_version'],alternative_event_version=b['event_version']))['comparison']
        self.assertEqual(result['metrics']['closing_cash']['delta'],-100)
        self.assertEqual(result['metrics']['project_profit']['alternative'],462)
        b=self.command(b,'undo')
        self.assertIsNone(b['view']['result'])
        self.assertEqual(b['view']['legal_status'],'needs_expert')

    def test_p35_uses_current_server_run_and_rejects_stale_baseline(self):
        s = self.command(self.api('/api/x1/sessions', {}), 'calculate')
        path = '/api/x1/sessions/' + s['session_id']
        with urlopen(self.url + path + '/risk/baseline', timeout=3) as response:
            baseline = json.load(response)
        body = dict(baseline=baseline, profile_id='a' * 32, version=1, conditions=[
            dict(id='cash', metric='closing_cash', scope='project', unit='KRW', required=True,
                 lower=dict(value='192', inclusive=True))])
        # P35 uses Risk's baseline contract, not the optional P33 operation or
        # P32 adoption provider; neither needs to be available for this call.
        with patch('services.x1_consumer.p33.ReverseOperations.baseline', side_effect=RuntimeError('unavailable')):
            with patch.dict('sys.modules', {'services.market_intelligence.adoption': None}):
                reply = self.api(path + '/policy/evaluate', body)
        self.assertEqual(reply['conditions'][0]['actual'], '192')
        self.assertEqual(reply['conditions'][0]['status'], 'met')
        # The synthetic fixture independently specifies revenue 1350, costs 780,
        # finance cost 8: 1350 - 780 - 8 = 562, and final debt 0.
        body['conditions'] = [
            dict(id='profit', metric='project_profit', scope='project', unit='KRW', required=True,
                 lower=dict(value='563', inclusive=True)),
            dict(id='debt', metric='closing_debt', scope='project', unit='KRW', required=False,
                 upper=dict(value='0', inclusive=True)),
        ]
        second = self.api(path + '/policy/evaluate', body)
        self.assertEqual([(x['actual'], x['status']) for x in second['conditions']], [('562', 'not_met'), ('0', 'met')])
        self.assertEqual(second['conditions'][0]['gaps'], {'lower': '-1'})
        body['conditions'] = [dict(id='ratio', metric='profit_margin', scope='project', unit='ratio', required=True,
                                   lower=dict(value='2/5', inclusive=True), upper=dict(value='5/12', inclusive=True)),
                              dict(id='peak', metric='peak_debt_before_repayment', scope='project', unit='KRW', required=True,
                                   upper=dict(value='300', inclusive=True))]
        added = self.api(path + '/policy/evaluate', body)
        self.assertEqual(added['contract'], 'p35-evaluation-2')
        self.assertEqual(added['conditions'][0]['actual'], '281/675')
        self.assertEqual(added['conditions'][0]['gaps'], {'lower': '11/675', 'upper': '1/2700'})
        self.assertEqual(added['conditions'][1]['actual'], '300')
        other = self.command(self.api('/api/x1/sessions', {}), 'calculate')
        with self.assertRaises(HTTPError) as isolated:
            self.api('/api/x1/sessions/' + other['session_id'] + '/policy/evaluate', body)
        self.assertEqual(isolated.exception.code, 400)
        self.command(s, 'calculate')
        with self.assertRaises(HTTPError) as stale:
            self.api(path + '/policy/evaluate', body)
        self.assertEqual(stale.exception.code, 409)

    def test_gocheok_stays_needs_expert_with_synthetic_finance(self):
        s=self.command(self.api('/api/x1/sessions',{'case':'gocheok_hold'}),'calculate')
        self.assertEqual(s['view']['legal_status'],'needs_expert')
        self.assertFalse(s['view']['actual_project_verified'])
        self.assertEqual(s['view']['screening']['rule_scope']['active_real_rules'],0)

    def test_source_empty_failure_stale_and_explicit_fallback_are_distinct(self):
        self.assertEqual(inspect('empty')['response']['records'],[])
        for case in ('auth_error','timeout','source_failure'):
            r=inspect(case)
            self.assertTrue(r['simulated'])
            self.assertEqual(r['response']['state'],case)
            self.assertIsNone(r['response']['records'])
            self.assertFalse(r['view']['can_select'])
            self.assertEqual(r['response']['fallback']['mode'],'recorded')
            self.assertFalse(r['financial_mapping_verified'])
        r=inspect('stale')
        self.assertEqual(r['response']['freshness']['retrieval'],'stale')
        self.assertFalse(r['view']['can_select'])
        self.assertFalse(inspect('version_changed')['view']['can_select'])

    def test_recorded_evidence_keeps_dates_scope_and_unknown_geometry(self):
        r=inspect('recorded')
        self.assertFalse(r['simulated'])
        record=r['response']['records'][0]
        self.assertTrue(record['fields']['site_name']['evidence']['retrieved_at'])
        self.assertEqual(record['fields']['site_name']['evidence']['status'],'observed')
        self.assertIsNone(record['fields']['geometry']['value'])
        with urlopen(self.url+'/api/review/source?case=recorded',timeout=3) as http:
            self.assertEqual(json.load(http)['response']['snapshot_id'],r['response']['snapshot_id'])

    def test_source_default_is_recorded_and_mock_requires_explicit_case(self):
        for suffix, expected in (('', 'recorded'), ('?case=recorded', 'recorded'), ('?case=mock', 'mock')):
            with urlopen(self.url+'/api/review/source'+suffix, timeout=3) as response:
                self.assertEqual(json.load(response), inspect(expected))
        for suffix in ('?case=', '?case=recorded&case=mock', '?unexpected=1'):
            with self.assertRaises(HTTPError) as invalid:
                urlopen(self.url+'/api/review/source'+suffix, timeout=3)
            self.assertEqual(invalid.exception.code, 400)

    def test_selected_site_http_endpoint_uses_real_identity_and_existing_finance(self):
        source=inspect('recorded')['response'];site=source['records'][0]
        body=dict(source_case='recorded',source_snapshot=source['snapshot_id'],site_id=site['site_id'],
                  use_fallback=False,confirm_assumptions=True)
        s=self.api('/api/review/sessions',body)
        self.assertEqual(s['source_selection']['site_id'],site['site_id'])
        current=self.command(s,'calculate')
        self.assertEqual(current['view']['result']['binding']['site_id'],site['site_id'])
        self.assertEqual(current['view']['snapshot_id'],source['snapshot_id'])
        self.assertEqual(current['view']['mode'],'recorded')
        self.assertEqual(current['view']['result']['closing_cash'],192)
        self.assertEqual(current['view']['legal_status'],'needs_expert')


if __name__=='__main__':unittest.main()
