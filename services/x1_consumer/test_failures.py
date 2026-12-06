from copy import deepcopy
from http.server import HTTPServer
import json
from pathlib import Path
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from .api import Handler, build_pipeline, decimal_json
from .client import ViewConsumer
from .pipeline import Pipeline
from .sessions import SessionError, SessionStore


def wire(value):
    return json.loads(json.dumps(value,default=decimal_json))


def view_validator():
    root=Path(__file__).resolve().parents[2]
    registry=Registry()
    for module in ('data_adapter','screening_adapter'):
        schema=json.loads((root/'services'/module/'schema.json').read_text())
        registry=registry.with_resource(schema['$id'],Resource.from_contents(schema))
    return Draft202012Validator(json.loads((root/'services/x1_consumer/schema.json').read_text()),registry=registry)


class FailureTests(unittest.TestCase):
    def setUp(self):
        self.store=SessionStore(lambda case:build_pipeline(case,calculate=False))
        created=self.store.create();self.sid=created['session_id']
        self.client=ViewConsumer(self.sid);self.client.accept(wire(created));self.n=0

    def cmd(self,op,**fields):
        self.n+=1
        body=dict(operation=op,operation_id=str(self.n),revision=self.store.get(self.sid)['view']['revision'],**fields)
        return self.store.command(self.sid,body)

    def check_error(self,reply,code):
        reply=wire(reply);view=reply['view']
        view_validator().validate(view)
        self.assertEqual(view['calculation_state'],'error')
        self.assertEqual(view['calculation_error'],dict(code=code,retryable=True))
        self.assertIsNone(view['result']);self.assertIsNone(view['screening'])
        self.assertTrue(self.client.accept(reply))
        self.assertNotIn('private-failure-details',json.dumps(reply))

    def test_failure_replaces_previous_numbers_and_new_retry_recovers(self):
        self.assertTrue(self.client.accept(wire(self.cmd('calculate'))))
        with patch.object(Pipeline,'execute',side_effect=RuntimeError('private-failure-details')):
            failed=self.cmd('calculate')
        self.check_error(failed,'calculation_failed')
        current=wire(self.cmd('calculate'))
        self.assertTrue(self.client.accept(current))
        self.assertEqual(current['view']['result']['closing_cash'],422)
        self.assertIsNone(current['view']['calculation_error'])
        self.assertFalse(self.client.accept(wire(failed)))

    def test_failed_job_is_terminal_and_duplicate_command_does_not_reexecute(self):
        pending=self.cmd('begin')
        body=dict(operation='complete',operation_id='complete-once',revision=pending['view']['revision'],job_id=pending['job_id'])
        with patch.object(Pipeline,'execute',side_effect=RuntimeError('private-failure-details')) as execute:
            failed=self.store.command(self.sid,body)
            self.assertEqual(failed,self.store.command(self.sid,body))
            self.assertEqual(execute.call_count,1)
        self.check_error(failed,'calculation_failed')
        with self.assertRaisesRegex(SessionError,'job_not_found'): self.cmd('complete',job_id=pending['job_id'])

    def test_cancel_invalidates_pending_and_late_completion(self):
        pending=self.cmd('begin')
        self.check_error(self.cmd('cancel',job_id=pending['job_id']),'calculation_cancelled')
        with self.assertRaisesRegex(SessionError,'job_not_found'): self.cmd('complete',job_id=pending['job_id'])
        self.assertEqual(self.cmd('calculate')['view']['result']['closing_cash'],422)

    def test_old_cancel_or_old_completion_never_runs_or_cancels_current_job(self):
        a=self.cmd('begin');b=self.cmd('begin')
        with patch.object(Pipeline,'execute',side_effect=RuntimeError('must-not-run')) as execute:
            with self.assertRaisesRegex(SessionError,'outdated_job'): self.cmd('cancel',job_id=a['job_id'])
            self.assertEqual(execute.call_count,0)
        self.assertEqual(self.store.get(self.sid)['view']['calculation_state'],'calculating')
        self.assertEqual(self.cmd('complete',job_id=b['job_id'])['view']['result']['closing_cash'],422)

    def test_changed_response_binding_discards_both_numbers(self):
        execute=Pipeline.execute
        def wrong_binding(ticket,service):
            reply=execute(ticket,service)
            reply['finance']['result']['binding']['plan_version']=999
            return reply
        with patch.object(Pipeline,'execute',side_effect=wrong_binding):
            self.check_error(self.cmd('calculate'),'calculation_snapshot_changed')
        self.assertEqual(self.cmd('calculate')['view']['result']['closing_cash'],422)

    def test_b2_engine_error_keeps_finance_as_separate_assumed_simulation(self):
        from services.screening_adapter import ScreeningService
        with (patch.object(ScreeningService,'snapshot_binding',return_value=None),
              patch('services.screening_adapter.service.evaluate',side_effect=RuntimeError('private-failure-details'))):
            reply=wire(self.cmd('calculate'))
        view_validator().validate(reply['view'])
        self.assertTrue(self.client.accept(reply))
        self.assertEqual(reply['view']['screening_state'],'error')
        self.assertIsNone(reply['view']['screening']['result'])
        self.assertEqual(reply['view']['result']['closing_cash'],422)
        self.assertFalse(reply['view']['finance_is_legal_approval'])
        self.assertNotIn('private-failure-details',json.dumps(reply))

    def test_schema_and_consumer_reject_error_with_old_numeric_result(self):
        result=wire(self.cmd('calculate'))
        broken=deepcopy(result)
        broken['view']['calculation_state']='error'
        broken['view']['calculation_error']=dict(code='calculation_failed',retryable=True)
        self.assertTrue(list(view_validator().iter_errors(broken['view'])))
        self.assertFalse(self.client.accept(broken))

    def test_rule_change_between_begin_and_execution_requires_new_request(self):
        pending=self.cmd('begin')
        pipeline=self.store._sessions[self.sid]
        pipeline.screening_service._rules[('synthetic:control','SC-03')]['rule_version']='fixture-new'
        self.check_error(self.cmd('complete',job_id=pending['job_id']),'calculation_snapshot_changed')
        current=self.cmd('calculate')['view']
        self.assertEqual(current['screening']['binding']['rule_version'],'fixture-new')
        self.assertEqual(current['result']['closing_cash'],422)


class FailureHttpTests(unittest.TestCase):
    def test_http_calculation_failure_and_retry_are_visible_to_real_consumer(self):
        server=HTTPServer(('127.0.0.1',0),Handler)
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}'
        def post(path,body):
            request=Request(url+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
            with urlopen(request,timeout=5) as response:
                self.assertEqual(response.status,201 if path=='/api/x1/sessions' else 200)
                return json.load(response)
        try:
            created=post('/api/x1/sessions',{'case':'synthetic'})
            client=ViewConsumer(created['session_id']);self.assertTrue(client.accept(created))
            path=f"/api/x1/sessions/{created['session_id']}/commands"
            command=dict(operation='calculate',operation_id='fail',revision=created['view']['revision'])
            with patch.object(Pipeline,'execute',side_effect=RuntimeError('private-failure-details')):
                failed=post(path,command)
            view_validator().validate(failed['view'])
            self.assertTrue(client.accept(failed))
            self.assertEqual(client.view()['calculation_state'],'error')
            command['operation_id']='retry'
            current=post(path,command)
            self.assertTrue(client.accept(current))
            self.assertEqual(client.view()['result']['closing_cash'],422)
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)
