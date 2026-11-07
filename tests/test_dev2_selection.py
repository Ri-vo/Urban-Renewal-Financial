from copy import deepcopy
import unittest
from services.review_ui.selection import select_source,build_selected
from services.review_ui.sources import inspect
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError,SessionStore


class Dev2SelectionTests(unittest.TestCase):
    def body(self,case='recorded',fallback=False):
        r=inspect(case)['response'];r=r['fallback'] if fallback else r
        return dict(source_case=case,source_snapshot=r['snapshot_id'],site_id=r['records'][0]['site_id'],
                    use_fallback=fallback,confirm_assumptions=True)

    def test_recorded_identity_survives_real_calculation_without_promoting_financial_values(self):
        body=self.body();source,context=select_source(body);p=build_selected(source)
        initial=p.view();request=deepcopy(initial['request'])
        self.assertEqual(request['plan']['site_id'],body['site_id'])
        self.assertEqual(request['scenario']['site_id'],body['site_id'])
        self.assertEqual(initial['snapshot_id'],body['source_snapshot'])
        self.assertEqual(request['plan']['evidence_status'],'assumed')
        self.assertEqual(request['plan']['products'][0]['units'],100)
        self.assertNotEqual(source['records'][0]['fields']['housing_total']['value'],100)
        self.assertIsNone(source['records'][0]['fields']['geometry']['value'])
        self.assertTrue(p.accept(Pipeline.execute(p.begin(),p.screening_service)))
        current=p.view()
        self.assertEqual(current['result']['binding']['site_id'],body['site_id'])
        self.assertEqual(current['result']['closing_cash'],192)
        self.assertEqual(current['legal_status'],'needs_expert')
        self.assertFalse(context['mapping_verified'])
        request['scenario']['price_rows'][0]['price_krw']=9
        p.edit(p.revision,request)
        self.assertIsNone(p.view()['result'])
        mapping=deepcopy(initial['screening_mapping']);mapping['plan_version']=p.request['plan']['version']
        p.attach_screening(p.revision,initial['screening_input'],initial['rule_id'],mapping)
        p.accept(Pipeline.execute(p.begin(),p.screening_service))
        self.assertEqual(p.view()['result']['closing_cash'],92)
        p.undo(p.revision)
        self.assertIsNone(p.view()['result'])
        self.assertEqual(p.view()['mapping']['site_id'],body['site_id'])

    def test_explicit_fallback_keeps_original_error_context(self):
        source,context=select_source(self.body('auth_error',True))
        self.assertEqual(source['mode'],'recorded')
        self.assertEqual(context['original_state'],'auth_error')
        self.assertTrue(context['use_fallback'])
        self.assertEqual(context['source_snapshot'],source['snapshot_id'])

    def test_unacknowledged_wrong_site_or_snapshot_and_injected_values_are_rejected(self):
        body=self.body()
        for field,value in [('confirm_assumptions',False),('use_fallback',1),('site_id','other'),('source_snapshot','old')]:
            bad={**body,field:value}
            with self.subTest(field=field),self.assertRaises(SessionError):select_source(bad)
        with self.assertRaises(SessionError):select_source({**body,'legal_site_area_m2':10000})

    def test_empty_failure_and_stale_never_become_selected_sites(self):
        for case in ('empty','auth_error','timeout','source_failure','stale','version_changed'):
            with self.subTest(case=case),self.assertRaises(SessionError):
                select_source(dict(source_case=case,site_id='x',source_snapshot='x',use_fallback=False,confirm_assumptions=True))

    def test_exact_session_events_conflicts_and_outdated_jobs_remain_guarded(self):
        source,_=select_source(self.body());store=SessionStore(lambda case:build_selected(source))
        a=store.create();sid=a['session_id']
        begun=store.command(sid,dict(operation='begin',operation_id='job',revision=a['view']['revision']))
        edited=store.command(sid,dict(operation='edit',operation_id='edit',revision=begun['view']['revision'],request=a['view']['request']))
        with self.assertRaises(SessionError):
            store.command(sid,dict(operation='complete',operation_id='late',revision=edited['view']['revision'],job_id=begun['job_id']))
        self.assertIsNone(store.get(sid)['view']['result'])
        with self.assertRaises(SessionError):store.compare(sid,sid,0,0)
