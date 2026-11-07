from copy import deepcopy
from fractions import Fraction
from http.server import HTTPServer
import hashlib
import json
from pathlib import Path
import sys
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request,urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from real_site import (HERE,ROOT,load_packet,backend_case,configured_backend,
                       source_at_reference,activation_disposition)
from legal_api import document_comparison
from services.screening_adapter import ScreeningService
from services.screening_adapter.transport import evaluate_request
from services.x1_consumer.api import Handler
from services.data_adapter.service import DataService
from jsonschema import Draft202012Validator


class RealSiteTests(unittest.TestCase):
    def setUp(self):
        self.packet=load_packet()
        self.case=backend_case(self.packet)
        self.service=configured_backend(self.packet)

    def test_actual_domain_path_preserves_source_and_blocks_activation(self):
        reply=evaluate_request({'input':self.case['input'],'rule_id':'SC-03'},self.service)
        self.assertEqual(reply['outcome'],'needs_expert')
        self.assertEqual(reply['result']['site_id'],'myeonmok7:lot1')
        self.assertEqual(len(reply['result']['source_trace']),7)
        self.assertIn('rule_not_activated',reply['result']['reasons'])
        self.assertIsNone(reply['result']['threshold'])
        self.assertIsNone(reply['result']['observed_value'])
        self.assertEqual(self.service.active_real_rule_count,0)
        self.assertFalse(activation_disposition(self.packet,reply)['activation_enabled'])
        schema=json.loads((ROOT/'services/screening_adapter/schema.json').read_text(encoding='utf8'))
        Draft202012Validator(schema).validate(json.loads(json.dumps(reply)))

    def test_areas_not_derived_from_ratio_or_district(self):
        for rule_id in ('SC-03','SC-04'):
            case=backend_case(self.packet,rule_id)
            self.assertTrue(all(a['value'] is None for a in case['input']['areas'].values()))
            self.assertEqual(case['input']['parcel_ids'],[])
            self.assertEqual(case['rule']['effective_from'],'')
            self.assertIsNone(case['rule']['threshold_percent'])

    def test_inactive_constructor_rejects_every_activation_route(self):
        for changed in ({'activation':'reviewed'},{'activation':'synthetic'},
                        {'threshold_percent':'50'},{'threshold_percent':'0'},
                        {'reviewed_by':'reviewer'},{'reviewed_at':'2026-08-13'},
                        {'site_id':'synthetic:pretend'},{'rule_version':''}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                ScreeningService(inactive_rules=[{**self.case['rule'],**changed}])

    def test_inactive_contract_duplicate_and_detachment(self):
        for bad in [None,{}, {**self.case['rule'],'unexpected':True}]:
            with self.assertRaises(ValueError):ScreeningService(inactive_rules=[bad])
        with self.assertRaises(ValueError):ScreeningService(inactive_rules=[self.case['rule']]*2)
        rule=deepcopy(self.case['rule']);service=ScreeningService(inactive_rules=[rule])
        rule['activation']='reviewed';rule['threshold_percent']='50'
        self.assertEqual(service.evaluate(self.case['input'],'SC-03')['outcome'],'needs_expert')

    def test_independent_rg2_document_oracles(self):
        # Reused RG2 T1/T2/T3/T5 constants, independently checked with rational math.
        for area,footprint,residual,expected in [
            ('50565.4','25281.7','-100',True),
            ('50565.4','25282.7','0',True),
            ('50565.4','25282.7001','0.01',False),
            ('50565.4','25290.2','750',False),
        ]:
            exact=Fraction(footprint)*100-Fraction(area)*50
            self.assertEqual(exact,Fraction(residual))
            actual=document_comparison(footprint,area,'50')
            self.assertEqual(actual['within_documented_limit'],expected)
            self.assertIsNone(actual['current_legal_threshold'])
        self.assertEqual(Fraction('50580.4')*50/100,Fraction('25290.2'))

    def test_historical_source_date_is_not_applicability(self):
        laws=json.loads((HERE/'fixtures/real_site_legal_sources.json').read_text(encoding='utf8'))
        before=next(l for l in laws if l['capture_id']=='planning_decree_at_notice_body')
        self.assertEqual(before['effective_date'],'2026-07-01')
        self.assertEqual(source_at_reference(before,'2026-08-13')['status'],'LIMITED')
        self.assertEqual(source_at_reference({'effective_date':'2026-09-18'},'2026-08-13')['status'],'BLOCKED')
        self.assertIsNone(self.packet['legally_controlling_reference_date'])

    def test_conflict_and_invalid_area_are_not_pass(self):
        for modify in ('conflict','unit','unknown'):
            data=deepcopy(self.case['input'])
            if modify=='conflict':data['source_conflict']=True
            if modify=='unit':data['areas']['legal_site_area_m2']['unit']='ha'
            if modify=='unknown':data['evidence'][0]['state']='unknown'
            result=self.service.evaluate(data,'SC-03')['result']
            self.assertNotIn(result['outcome'],('precheck_pass','precheck_fail'))
            self.assertIsNone(result['observed_value'])

    def test_existing_consumer_guard_marks_changed_source_stale(self):
        previous=self.service.evaluate(self.case['input'],'SC-03')
        changed=deepcopy(self.case['input']);changed['evidence'][0]['sha256']='0'*64
        current=self.service.accept(previous,changed,'SC-03')
        self.assertEqual(current['state'],'stale')
        self.assertIsNone(current['result']['threshold'])

    def test_plan_revision_and_cross_lot_scope(self):
        changed=deepcopy(self.case['input']);changed['plan_version']='old-edition'
        self.assertEqual(self.service.evaluate(changed,'SC-03')['state'],'stale')
        changed['site_id']='myeonmok7:lot2'
        self.assertEqual(self.service.evaluate(changed,'SC-03')['errors'],['unsupported_scope'])

    def test_same_source_kinds_do_not_override_project_plan(self):
        o=self.packet['observations']
        self.assertNotEqual(o['general_municipal_far_percent'],o['planning_far_limit_percent'])
        self.assertEqual(o['document_legal_upper_far_percent'],'300.00')
        self.assertIsNone(backend_case(self.packet,'SC-04')['rule']['threshold_percent'])

    def test_notice_excerpt_integrity(self):
        original=self.packet['sources'][0]
        excerpt=(HERE/'fixtures/mm7_notice_excerpt.txt').read_bytes()
        self.assertEqual(hashlib.sha256(excerpt).hexdigest(),original['excerpt_sha256'])
        self.assertIn('19.62',excerpt.decode('utf8'))
        self.assertIsNone(original['legal_effective_date'])

    def test_existing_gocheok_backend_and_b1_source(self):
        case=json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf8'))[0]
        reply=self.service.evaluate(case['input'],'SC-03')
        self.assertEqual(reply['outcome'],'needs_expert')
        self.assertIsNone(reply['result']['threshold'])
        source=DataService(now='2026-11-05T10:00:00+00:00').query('sites',mode='recorded')
        self.assertTrue(source['records'])
        self.assertEqual(source['records'][0]['fields']['site_name']['value'],'고척4')
        self.assertIsNone(source['records'][0]['fields']['legal_site_area_m2']['value'])

    def test_actual_x1_b2_http_route_and_injection_rejection(self):
        server=HTTPServer(('127.0.0.1',0),Handler)
        server.screening_service=self.service
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        endpoint=f'http://127.0.0.1:{server.server_port}/api/b2/evaluate'
        try:
            body={'input':self.case['input'],'rule_id':'SC-03'}
            req=Request(endpoint,json.dumps(body).encode(),{'Content-Type':'application/json'})
            with urlopen(req,timeout=5) as response:
                self.assertEqual(response.status,200);actual=json.load(response)
            self.assertEqual(actual['outcome'],'needs_expert')
            self.assertEqual(actual['result']['site_id'],self.packet['site_id'])
            bad={**body,'activation':{'enabled':True}}
            req=Request(endpoint,json.dumps(bad).encode(),{'Content-Type':'application/json'})
            with self.assertRaises(HTTPError) as error:urlopen(req,timeout=5)
            self.assertEqual(error.exception.code,400)
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)


if __name__=='__main__':unittest.main()
