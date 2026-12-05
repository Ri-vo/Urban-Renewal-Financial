from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from http.server import HTTPServer
import json
from pathlib import Path
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from .api import Handler, build_pipeline
from .sessions import SessionError, SessionStore
from .client import ViewConsumer


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.store=SessionStore(lambda case:build_pipeline(case,calculate=False))
        self.initial=self.store.create()
        self.sid=self.initial['session_id']
        self.n=0

    def command(self, operation, **kwargs):
        self.n+=1
        view=self.store.get(self.sid)['view']
        body=dict(operation=operation,operation_id=str(self.n),revision=view['revision'],**kwargs)
        return self.store.command(self.sid,body)

    def test_pending_complete_lifecycle_and_exact_decimal_result(self):
        started=self.command('begin')
        self.assertEqual(started['view']['calculation_state'],'calculating')
        self.assertIsNone(started['view']['result'])
        finished=self.command('complete',job_id=started['job_id'])
        self.assertEqual(finished['view']['calculation_state'],'current')
        self.assertEqual(finished['view']['result']['closing_cash'],522)
        self.assertEqual(finished['view']['screening_state'],'precheck_pass')

    def test_old_job_cannot_replace_newer_pending_result(self):
        a=self.command('begin'); b=self.command('begin')
        with self.assertRaisesRegex(SessionError,'outdated_job'):
            self.command('complete',job_id=a['job_id'])
        self.assertEqual(self.store.get(self.sid)['view']['calculation_state'],'calculating')
        self.assertEqual(self.command('complete',job_id=b['job_id'])['view']['result']['closing_cash'],522)

    def test_idempotent_edit_and_conflicting_key(self):
        request=deepcopy(self.initial['view']['request'])
        body=dict(operation='edit',operation_id='edit-once',revision=self.initial['view']['revision'],request=request)
        first=self.store.command(self.sid,body)
        self.assertEqual(first,self.store.command(self.sid,body))
        self.assertEqual(self.store.get(self.sid)['view']['revision'],first['view']['revision'])
        bad=deepcopy(body);bad['request']['budget']['scope_note']+=' changed'
        with self.assertRaisesRegex(SessionError,'operation_id_conflict'): self.store.command(self.sid,bad)

    def test_edit_undo_reattach_and_recalculate(self):
        original=self.initial['view']
        started=self.command('begin')
        edited=self.command('edit',request=original['request'])
        self.assertIsNone(edited['view']['screening'])
        with self.assertRaisesRegex(SessionError,'job_not_found'): self.command('complete',job_id=started['job_id'])
        with self.assertRaisesRegex(SessionError,'attachment_required'): self.command('calculate')
        undone=self.command('undo')
        self.assertEqual(undone['view']['request']['budget'],original['request']['budget'])
        mapping=deepcopy(original['screening_mapping'])
        mapping['plan_version']=undone['view']['request']['plan']['version']
        self.command('attach_screening',input=original['screening_input'],rule_id=original['rule_id'],mapping=mapping)
        self.assertEqual(self.command('calculate')['view']['result']['closing_cash'],522)

    def test_two_editors_same_revision_only_one_commits(self):
        rev=self.initial['view']['revision'];request=self.initial['view']['request']
        def edit(i):
            try:
                self.store.command(self.sid,dict(operation='edit',operation_id=f'parallel-{i}',revision=rev,request=request))
                return 'ok'
            except SessionError as error: return error.code
        with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(edit,range(2)))
        self.assertCountEqual(results,['ok','revision_conflict'])
        self.assertEqual(self.store.get(self.sid)['view']['revision'],rev+1)

    def test_malformed_commands_and_invalid_edit_do_not_mutate(self):
        initial=self.store.get(self.sid)
        for body in [[], {'operation':[]},dict(operation='undo',operation_id='x',revision=True),
                     dict(operation='undo',operation_id='x',revision=2,extra='x'),
                     dict(operation='edit',operation_id='badedit',revision=2,request={})]:
            with self.assertRaises(SessionError): self.store.command(self.sid,body)
            self.assertEqual(self.store.get(self.sid),initial)

    def test_bounded_storage_and_deleted_session(self):
        bounded=SessionStore(lambda case:build_pipeline(case,calculate=False),max_sessions=1,max_jobs=1,max_commands=1)
        initial=bounded.create();sid=initial['session_id']
        with self.assertRaisesRegex(SessionError,'session_capacity'): bounded.create()
        bounded.command(sid,dict(operation='begin',operation_id='a',revision=initial['view']['revision']))
        with self.assertRaisesRegex(SessionError,'command_capacity'):
            bounded.command(sid,dict(operation='begin',operation_id='b',revision=initial['view']['revision']))
        bounded.delete(sid)
        with self.assertRaisesRegex(SessionError,'session_not_found'): bounded.get(sid)
        self.assertTrue(bounded.create()['session_id'])


class SessionHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=HTTPServer(('127.0.0.1',0),Handler)
        cls.thread=Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}'
        root=Path(__file__).resolve().parents[2]
        registry=Registry()
        for name in ('data_adapter','screening_adapter'):
            schema=json.loads((root/'services'/name/'schema.json').read_text())
            registry=registry.with_resource(schema['$id'],Resource.from_contents(schema))
        schema=json.loads((root/'services/x1_consumer/schema.json').read_text())
        cls.validator=Draft202012Validator(schema,registry=registry)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=2)

    def request(self,path,body=None,method=None,headers=None):
        payload=json.dumps(body).encode() if body is not None else None
        req=Request(self.url+path,data=payload,method=method,headers=headers or {'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=5) as result: return result.status,json.load(result)
        except HTTPError as error:
            with error: return error.code,json.load(error)

    def test_new_analysis_views_conform_to_contract(self):
        for body in ({}, {'case': 'manual'}, {'case': 'illustrative'}):
            code, created = self.request('/api/x1/sessions', body)
            self.assertEqual(code, 201)
            self.validator.validate(created['view'])

        code, view = self.request('/api/x1/examples')
        self.assertEqual(code, 200)
        self.assertEqual(view['request']['plan']['site_id'], 'independent-manual')
        self.assertEqual(view['result']['status'], 'blocked_missing_inputs')

    def test_session_edit_undo_and_explicit_screening_transport(self):
        code,created=self.request('/api/x1/sessions',{'case':'synthetic'})
        self.assertEqual(code,201)
        sid,initial=created['session_id'],created['view'];endpoint=f'/api/x1/sessions/{sid}/commands'
        self.validator.validate(initial)
        consumer=ViewConsumer(sid)
        self.assertTrue(consumer.accept(created))
        def cmd(op,key,view,**extra):
            code,reply=self.request(endpoint,dict(operation=op,operation_id=key,revision=view['revision'],**extra))
            self.assertEqual(code,200,reply)
            self.validator.validate(reply['view'])
            self.assertTrue(consumer.accept(reply))
            return reply
        current=cmd('calculate','calc',initial)['view']
        self.assertEqual(current['result']['closing_cash'],522)
        self.assertEqual(current['result']['quantity']['values']['legal_site_area_m2'],'10000')
        changed=cmd('edit','edit',current,request=current['request'])['view']
        self.assertIsNone(changed['result']);self.assertIsNone(changed['screening'])
        undo=cmd('undo','undo',changed)['view']
        mapping=deepcopy(initial['screening_mapping']);mapping['plan_version']=undo['request']['plan']['version']
        attached=cmd('attach_screening','attach',undo,input=initial['screening_input'],rule_id=initial['rule_id'],mapping=mapping)['view']
        final=cmd('calculate','recalc',attached)['view']
        self.assertEqual(final['result']['closing_cash'],522)
        self.assertEqual(final['legal_status'],'needs_expert')
        self.assertEqual(self.request('/api/x1/sessions/'+sid)[1]['view'],final)
        self.assertEqual(consumer.view(),final)

    def test_conflict_and_invalid_payload_have_safe_errors(self):
        _,created=self.request('/api/x1/sessions',{})
        path=f"/api/x1/sessions/{created['session_id']}/commands"
        code,error=self.request(path,dict(operation='undo',operation_id='x',revision=0))
        self.assertEqual((code,error),(409,{'error':'revision_conflict'}))
        code,error=self.request(path,dict(operation='edit',operation_id='x',revision=created['view']['revision'],request={}))
        self.assertEqual((code,error),(422,{'error':'invalid_session_input'}))

    def test_invalid_json_duplicate_keys_and_cross_origin(self):
        for payload in [b'{"case":"synthetic","case":"gocheok_hold"}', b'{"case":NaN}',b'[]',b'{']:
            req=Request(self.url+'/api/x1/sessions',data=payload,headers={'Content-Type':'application/json'})
            with self.assertRaises(HTTPError) as error: urlopen(req,timeout=5)
            with error.exception: self.assertEqual(error.exception.code,400)
        code,error=self.request('/api/x1/sessions',{},headers={'Content-Type':'application/json','Origin':'https://example.invalid'})
        self.assertEqual((code,error),(403,{'error':'origin_not_allowed'}))

    def test_session_delete_and_wrong_content_type(self):
        _,created=self.request('/api/x1/sessions',{})
        path='/api/x1/sessions/'+created['session_id']
        self.assertEqual(self.request(path,method='DELETE')[0],200)
        self.assertEqual(self.request(path)[0],404)
        self.assertEqual(self.request('/api/x1/sessions',{},headers={'Content-Type':'text/plain'})[0],415)

    def test_b2_http_contract_stale_null_and_rule_injection(self):
        root=Path(__file__).resolve().parents[2]
        payload=json.loads((root/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf-8'))[0]['input']
        schema=json.loads((root/'services/screening_adapter/schema.json').read_text())
        code,result=self.request('/api/b2/evaluate',dict(input=payload,rule_id='SC-03'))
        self.assertEqual(code,200)
        Draft202012Validator(schema).validate(result)
        self.assertEqual(result['state'],'needs_expert')
        self.assertTrue(result['hold']['active'])
        code,result=self.request('/api/b2/evaluate',dict(input=payload,rule_id='SC-03',expected_site_version='changed'))
        self.assertEqual(code,200)
        Draft202012Validator(schema).validate(result)
        self.assertEqual(result['state'],'stale')
        self.assertIsNone(result['result']['observed_value'])
        self.assertIsNone(result['result']['threshold'])
        code,result=self.request('/api/b2/evaluate',dict(input=payload,rule_id='SC-03',activation='approved'))
        self.assertEqual((code,result),(400,{'error':'invalid_screening_request'}))
        self.assertEqual(self.request('/api/b2/schema')[1]['$id'],'urn:urban-renewal:b2-screening-1')

    def test_comparison_http_same_snapshot_and_late_client_conflict(self):
        sessions=[]
        for _ in range(2):
            _,created=self.request('/api/x1/sessions',{'case':'synthetic'})
            _,run=self.request(f"/api/x1/sessions/{created['session_id']}/commands",
                dict(operation='calculate',operation_id='calc',revision=created['view']['revision']))
            sessions.append(run)
        a,b=sessions
        body=dict(baseline_session_id=a['session_id'],alternative_session_id=b['session_id'],
            baseline_event_version=a['event_version'],alternative_event_version=b['event_version'])
        code,result=self.request('/api/x1/compare',body)
        self.assertEqual(code,200)
        self.assertEqual(result['comparison']['state'],'comparable')
        self.assertEqual(result['comparison']['metrics']['closing_cash']['delta'],0)
        _,schema=self.request('/api/x1/comparison-schema')
        Draft202012Validator(schema).validate(result['comparison'])
        self.request(f"/api/x1/sessions/{b['session_id']}/commands",
            dict(operation='edit',operation_id='change',revision=b['view']['revision'],request=b['view']['request']))
        code,result=self.request('/api/x1/compare',body)
        self.assertEqual((code,result),(409,{'error':'comparison_snapshot_conflict'}))

    def test_comparison_http_invalid_or_unknown_session_does_not_succeed_as_zero(self):
        body=dict(baseline_session_id='missing-a',alternative_session_id='missing-b',baseline_event_version=0,alternative_event_version=0)
        self.assertEqual(self.request('/api/x1/compare',body)[0],404)
        body['baseline_event_version']=True
        self.assertEqual(self.request('/api/x1/compare',body),(400,{'error':'invalid_comparison_request'}))
