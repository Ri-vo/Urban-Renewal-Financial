from copy import deepcopy
import json
import unittest
from .api import build_pipeline, decimal_json
from .client import ViewConsumer
from .sessions import SessionStore


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.store=SessionStore(lambda case:build_pipeline(case,calculate=False))
        self.initial=self.wire(self.store.create())
        self.sid=self.initial['session_id'];self.client=ViewConsumer(self.sid)

    @staticmethod
    def wire(value): return json.loads(json.dumps(value,default=decimal_json))

    def cmd(self,op,key,**extra):
        view=self.store.get(self.sid)['view']
        return self.wire(self.store.command(self.sid,dict(operation=op,operation_id=key,revision=view['revision'],**extra)))

    def test_same_revision_pending_then_current_and_delayed_pending_rejected(self):
        self.assertTrue(self.client.accept(self.initial))
        pending=self.cmd('begin','begin')
        complete=self.cmd('complete','complete',job_id=pending['job_id'])
        self.assertTrue(self.client.accept(pending))
        self.assertTrue(self.client.accept(complete))
        self.assertFalse(self.client.accept(pending))
        self.assertEqual(self.client.view()['calculation_state'],'current')
        self.assertEqual(self.client.view()['result']['closing_cash'],192)

    def test_late_idempotent_replay_does_not_undo_edit(self):
        calculated=self.cmd('calculate','calc')
        edited=self.cmd('edit','edit',request=calculated['view']['request'])
        self.assertTrue(self.client.accept(edited))
        self.assertFalse(self.client.accept(calculated))
        self.assertIsNone(self.client.view()['result'])
        self.assertIsNone(self.client.view()['screening'])

    def test_cross_session_snapshot_and_boolean_event_rejected(self):
        self.assertTrue(self.client.accept(self.initial))
        reply=self.cmd('calculate','calc')
        for key,value in [('session_id','other'),('event_version',True)]:
            bad=deepcopy(reply);bad[key]=value
            self.assertFalse(self.client.accept(bad))
        bad=deepcopy(reply);bad['view']['snapshot_id']='other'
        self.assertFalse(self.client.accept(bad))
        self.assertTrue(self.client.accept(reply))
        detached=self.client.view();detached['result']=None
        self.assertIsNotNone(self.client.view()['result'])

    def test_wrong_financial_binding_or_legal_promotion_rejected(self):
        reply=self.cmd('calculate','calc')
        bad=deepcopy(reply);bad['view']['result']['binding']['plan_version']=999
        self.assertFalse(self.client.accept(bad))
        bad=deepcopy(reply);bad['view']['screening']['hold']['legal_approval']=True
        self.assertFalse(self.client.accept(bad))
        bad=deepcopy(reply);bad['view']['screening']['binding']['site_version']='other'
        self.assertFalse(self.client.accept(bad))
        self.assertTrue(self.client.accept(reply))
