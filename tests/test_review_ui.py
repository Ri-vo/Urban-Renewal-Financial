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

    def test_assets_have_same_origin_security_and_no_remote_dependencies(self):
        for path in ('/','/app.js','/state.js','/style.css'):
            with urlopen(self.url+path,timeout=3) as r:
                self.assertEqual(r.status,200)
                self.assertEqual(r.headers['X-Content-Type-Options'],'nosniff')
                self.assertIn("connect-src 'self'",r.headers['Content-Security-Policy'])
                self.assertNotIn(b'https://cdn',r.read())

    def test_candidate_entry_is_opt_in_and_preserves_legacy_and_api_routes(self):
        with self.assertRaises(HTTPError) as disabled:
            urlopen(self.url+'/candidate/', timeout=3)
        self.assertEqual(disabled.exception.code, 404)

        with TemporaryDirectory() as directory:
            build = Path(directory)
            (build/'index.html').write_text('React entry', encoding='utf-8')
            (build/'assets').mkdir()
            (build/'assets'/'index-HASH.js').write_text('/* bundled */', encoding='utf-8')
            (build/'private.js').write_text('/* outside assets */', encoding='utf-8')
            with patch.object(self.server, 'react_candidate', True, create=True), patch(
                'services.review_ui.server.REACT_BUILD', build
            ):
                with urlopen(self.url+'/', timeout=3) as response:
                    self.assertEqual(response.url, self.url+'/candidate/')
                    self.assertEqual(response.read(), b'React entry')
                    self.assertEqual(response.headers['Cache-Control'], 'no-store')
                with urlopen(self.url+'/candidate/assets/index-HASH.js', timeout=3) as response:
                    self.assertEqual(response.headers.get_content_type(), 'text/javascript')
                    self.assertIn("script-src 'self'", response.headers['Content-Security-Policy'])
                with urlopen(self.url+'/legacy/', timeout=3) as response:
                    self.assertIn(b'src="/app.js"', response.read())
                with urlopen(self.url+'/api/review/source?case=empty', timeout=3) as response:
                    self.assertEqual(json.load(response)['response']['records'], [])
                for path in ('missing.js', '%2e%2e/private.js'):
                    with self.assertRaises(HTTPError) as missing:
                        urlopen(self.url+'/candidate/assets/'+path, timeout=3)
                    self.assertEqual(missing.exception.code, 404)

        with urlopen(self.url+'/', timeout=3) as response:
            self.assertIn(b'src="/app.js"', response.read())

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
