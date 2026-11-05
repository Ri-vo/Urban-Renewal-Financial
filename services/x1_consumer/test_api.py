from copy import deepcopy
from http.server import HTTPServer
import json
from pathlib import Path
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from .api import CASES, Handler, example, decimal_json

ROOT=Path(__file__).resolve().parents[2]


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=HTTPServer(('127.0.0.1',0),Handler)
        cls.thread=Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}'
        schema=json.loads((ROOT/'services/x1_consumer/schema.json').read_text())
        b1=json.loads((ROOT/'services/data_adapter/schema.json').read_text())
        registry=Registry().with_resource(b1['$id'],Resource.from_contents(b1))
        b2=json.loads((ROOT/'services/screening_adapter/schema.json').read_text())
        registry=registry.with_resource(b2['$id'],Resource.from_contents(b2))
        Draft202012Validator.check_schema(schema)
        cls.validator=Draft202012Validator(schema,registry=registry)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=2)

    def test_all_example_states_conform_to_actual_b1_and_x1_schema(self):
        for case in CASES:
            with self.subTest(case=case):
                self.validator.validate(json.loads(json.dumps(example(case),default=decimal_json)))

    def test_schema_rejects_unknown_as_zero_and_legal_promotion(self):
        for key,value in [('legal_status','approved'),('mapping_verified',True),('revision',True)]:
            state=json.loads(json.dumps(example(),default=decimal_json))
            self.validator.validate(state)
            state[key]=value
            self.assertTrue(list(self.validator.iter_errors(state)))
        state=example('edited');state['result']={}
        self.assertTrue(list(self.validator.iter_errors(state)))

    def test_loopback_http_consumes_real_pipeline(self):
        for case,state in [('synthetic','precheck_pass'),('missing_area','unknown'),('gocheok_hold','needs_expert'),('edited','needs_data'),('undo','needs_data')]:
            with urlopen(self.url+'/api/x1/examples?case='+case,timeout=5) as r:
                self.assertEqual(r.status,200)
                self.assertEqual(r.headers['Cache-Control'],'no-store')
                body=json.load(r)
            self.validator.validate(body)
            self.assertEqual(body['screening_state'],state)

    def test_bad_query_and_unknown_route(self):
        for path,status in [('/api/x1/examples?case=no',400),('/api/x1/examples?case=synthetic&case=undo',400),('/api/x1/examples?secret=x',400),('/no',404)]:
            with self.assertRaises(HTTPError) as error: urlopen(self.url+path,timeout=5)
            self.assertEqual(error.exception.code,status)
            error.exception.close()

    def test_schema_and_health_endpoints(self):
        with urlopen(self.url+'/api/x1/schema',timeout=5) as r: self.assertEqual(json.load(r)['$id'],'urn:urban-renewal:x1-pipeline-candidate-1')
        with urlopen(self.url+'/health',timeout=5) as r: self.assertFalse(json.load(r)['production'])
