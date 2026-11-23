import http.client
import json
import threading
import unittest
from pathlib import Path
from jsonschema import Draft202012Validator
from http.server import ThreadingHTTPServer

from services.management.repository import MemoryRepository
from services.management.service import ManagementService
from services.management.test_store import registration
from services.management.test_service import ledger
from services.review_ui.server import Handler


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        data = json.dumps(body) if body is not None else None
        conn.request(method,path,body=data,headers={'Content-Type':'application/json'} if data else {})
        response=conn.getresponse()
        result=(response.status,json.loads(response.read()))
        conn.close()
        return result

    def assert_schema(self, name, payload):
        doc = json.loads((Path(__file__).parent / 'openapi.json').read_text(encoding='utf-8'))
        schema = {'$ref':'#/components/schemas/'+name, 'components':doc['components']}
        Draft202012Validator(schema).validate(payload)

    def test_schema_contract(self):
        self.server.management_service = ManagementService(MemoryRepository())
        status, project = self.request('POST','/api/management/projects',registration())
        self.assertEqual(status,201)
        self.assert_schema('Project',project)
        self.assert_schema('Registration',registration())
        self.assert_schema('FinanceInput',ledger())
        path='/api/management/projects/'+project['id']
        status, baseline = self.request('GET',path+'/baselines/1')
        self.assertEqual(status,200)
        self.assert_schema('Baseline',baseline)
        status, error = self.request('POST',path+'/forecast',{'expected_version':1})
        self.assertEqual(status,400)
        self.assert_schema('Error',error)
        status, error = self.request('POST',path+'/forecast',dict(expected_version=9,snapshot={},reason='stale'))
        self.assertEqual(status,409)
        self.assert_schema('Error',error)
        payload=dict(expected_version=1,month='2026-06',values={'unknown':{'status':'missing','value':None},'zero':{'status':'confirmed','value':0}},reason='fixture')
        self.assert_schema('ActualRequest',payload)
        status, actual = self.request('POST',path+'/actuals',payload)
        self.assertEqual(status,200)
        self.assert_schema('Actual',actual)
        payload['values']['unknown']['value']=0
        status, error = self.request('POST',path+'/actuals',payload)
        self.assertEqual(status,400)
        self.assert_schema('Error',error)

    def test_finance_response_schema(self):
        self.server.management_service = ManagementService(MemoryRepository())
        reg=registration()
        reg.update(site={'id':'synthetic'},plan_ref='AB',scenario_ref='DEV1-synthetic-benchmark',source_snapshot={'source_version':'synthetic-AB-v1'})
        status, project = self.request('POST','/api/management/projects',reg)
        self.assertEqual(status,201)
        path='/api/management/projects/'+project['id']
        request=ledger()
        status, _ = self.request('POST',path+'/forecast',dict(expected_version=1,snapshot={'finance_input':request},reason='fixture'))
        self.assertEqual(status,200)
        payload=dict(baseline_version=1,forecast_version=2,model='dev1-monthly-1.0',input=request)
        self.assert_schema('CalculationRequest',payload)
        status, result=self.request('POST',path+'/calculations',payload)
        self.assertEqual(status,200)
        self.assert_schema('Calculation',result)
        self.assertEqual(result['binding']['project_id'],project['id'])

    def test_method_validation(self):
        def raw(method, path):
            conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
            conn.request(method, path)
            response = conn.getresponse()
            body = response.read()
            result = response.status, response.getheader('Allow'), json.loads(body) if body else None
            conn.close()
            return result
        base = '/api/management/projects'
        self.assertEqual(raw('DELETE', base)[0], 503)
        self.assertEqual(raw('DELETE', base+'/unknown')[0], 404)
        self.server.management_service = ManagementService(MemoryRepository())
        self.assertEqual(raw('GET', base)[0], 200)
        status, project = self.request('POST', base, registration())
        self.assertEqual(status, 201)
        path = base+'/'+project['id']
        for method in ('DELETE', 'PUT', 'PATCH', 'OPTIONS', 'BREW'):
            status, allow, body = raw(method, base)
            self.assertEqual((status,allow,body), (405,'GET, POST',{'error':'method_not_allowed'}))
        self.assertEqual(raw('HEAD',base), (405,'GET, POST',None))
        self.assertEqual(raw('GET',path+'/forecast')[:2], (405,'POST'))
        self.assertEqual(raw('POST',path+'/history')[:2], (405,'GET'))
        self.assertEqual(raw('DELETE',path+'/not-a-route')[0],404)
        self.assertEqual(raw('GET',path)[0],200)
        status, revision = self.request('POST',path+'/baselines',dict(expected_version=1,snapshot={},reason='fixture'))
        self.assertEqual(status,200)
        self.assert_schema('BaselineRevisionResult',revision)

    def test_disabled_by_default_and_injected_registration(self):
        status, body = self.request('GET','/api/management/projects')
        self.assertEqual((status,body['error']),(503,'management_storage_unconfigured'))
        self.assert_schema('Error',body)
        self.server.management_service = ManagementService(MemoryRepository())
        status, body = self.request('POST','/api/management/projects',registration())
        self.assertEqual(status,201)
        pid=body['id']
        status, body = self.request('POST','/api/management/projects',registration())
        self.assertEqual((status,body['id']),(200,pid))
        status, body = self.request('GET','/api/management/projects/'+pid+'/baselines/1')
        self.assertEqual((status,body['version']),(200,1))
        status, body = self.request('POST','/api/management/projects/'+pid+'/forecast',
                                    dict(expected_version=8,snapshot={},reason='stale'))
        self.assertEqual((status,body['error']),(409,'version_conflict'))

if __name__ == '__main__':
    unittest.main()
