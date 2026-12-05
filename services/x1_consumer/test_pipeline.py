from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import unittest
from services.data_adapter.service import DataService
from services.screening_adapter import ScreeningService
from .pipeline import Pipeline, ScreeningSnapshotChanged

ROOT = Path(__file__).resolve().parents[2]


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.source = DataService(now='2026-11-05T10:00:00+00:00').query('sites',mode='mock')
        from .finance_input import convert_legacy_request, fixture_scope
        self.request = convert_legacy_request(json.loads((ROOT/'urban-renewal-data/fixtures/dev1/synthetic_financed.json').read_text()))
        self.request['semantic_scope']=fixture_scope(self.request)
        self.fixture = json.loads((ROOT/'services/screening_adapter/fixtures/synthetic.json').read_text())
        self.service = ScreeningService(synthetic_rules=[self.fixture['rule']])
        self.site = self.source['records'][0]
        self.base_mapping = dict(site_id=self.site['site_id'],site_version=self.site['version'],
            snapshot_id=self.source['snapshot_id'],plan_site_id=self.request['plan']['site_id'],
            basis='Synthetic linkage only; no legal membership assertion')
        self.pipeline = Pipeline(self.source,self.request,self.base_mapping,self.service)
        self.attach()

    def attach(self, payload=None):
        p = deepcopy(payload or self.fixture['input'])
        m = dict(source_site_id=self.site['site_id'],source_site_version=self.site['version'],
            source_snapshot=self.source['snapshot_id'],plan_site_id=self.request['plan']['site_id'],
            plan_version=self.pipeline.request['plan']['version'],screening_site_id=p['site_id'],
            screening_site_version=p['site_version'],screening_plan_version=p['plan_version'],
            basis='Explicit test linkage; independently supplied legal areas retained')
        self.pipeline.attach_screening(self.pipeline.revision,p,'SC-03',m)

    def run_current(self):
        return Pipeline.execute(self.pipeline.begin(),self.service)

    def test_actual_modules_end_to_end_and_separate_claims(self):
        self.assertTrue(self.pipeline.accept(self.run_current()))
        v=self.pipeline.view()
        self.assertEqual(v['screening_state'],'precheck_pass')
        self.assertEqual(v['result']['economics']['scoped_margin_after_finance'],412)
        self.assertEqual(v['result']['closing_cash'],522)
        self.assertEqual(Decimal(v['screening']['result']['observed_value']),Decimal('29.99'))
        self.assertTrue(v['screening']['hold']['active'])
        self.assertFalse(v['mapping_verified'])
        self.assertFalse(v['finance_is_legal_approval'])
        self.assertEqual(v['legal_status'],'needs_expert')
        self.assertIsNone(v['source']['records'][0]['fields']['geometry']['value'])

    def test_claim_projection_preserves_independent_axes_and_versions(self):
        from .claims import AXES
        from .client import ViewConsumer
        self.assertTrue(self.pipeline.accept(self.run_current()))
        v = self.pipeline.view(); c = v['claim_boundary']
        self.assertEqual(set(c['axes']), set(AXES))
        self.assertEqual(c['axes']['scenario']['reason'], 'scenario_only')
        self.assertEqual(c['axes']['administrative_edition']['reason'], 'version_unverified')
        self.assertEqual(c['axes']['official_identity']['state'], 'unknown')
        self.assertFalse(c['legal_rule_active']); self.assertIsNone(c['legal_threshold'])
        self.assertEqual(c['source_snapshot'], v['snapshot_id'])
        self.assertTrue(c['axes']['catalog']['source'])
        bad=deepcopy(v); bad['claim_boundary']['axes']['official_identity']['state']='eligible'
        self.assertFalse(ViewConsumer('claim').accept(dict(session_id='claim',event_version=1,view=bad)))
        old=self.run_current()
        self.pipeline.edit(self.pipeline.revision, deepcopy(self.request))
        self.assertFalse(self.pipeline.accept(old))
        c=self.pipeline.view()['claim_boundary']
        self.assertEqual(c['axes']['scenario']['reason'], 'stale')
        self.assertEqual(c['plan_version'], self.pipeline.request['plan']['version'])

    def test_claim_missing_finance_and_source_zero_error_stay_distinct(self):
        from .claims import claim_boundary
        from .finance_input import convert_legacy_request
        request=convert_legacy_request(json.loads((ROOT/'urban-renewal-data/fixtures/dev1/unknown_cost.json').read_text()))
        request['scenario']['construction_rate_krw_m2']=None
        self.pipeline.edit(self.pipeline.revision, request); self.attach()
        self.assertTrue(self.pipeline.accept(self.run_current()))
        self.assertEqual(self.pipeline.view()['claim_boundary']['axes']['finance_input']['reason'], 'scoped_metrics_available')
        for source_state, reason in [('empty','filter_empty'),('auth_error','auth_error'),
                                      ('timeout','timeout'),('stale','stale'),('unsupported','unsupported')]:
            v=self.pipeline.view(); v['source']['state']=source_state;v['source']['records']=[]
            self.assertEqual(claim_boundary(v)['axes']['catalog']['reason'], reason)

    def test_newer_request_and_duplicates(self):
        old=self.run_current(); new=self.run_current()
        self.assertFalse(self.pipeline.accept(old))
        self.assertTrue(self.pipeline.accept(new))
        self.assertFalse(self.pipeline.accept(new))

    def test_edit_and_undo_clear_both_results_and_require_explicit_reattachment(self):
        old=self.run_current(); self.assertTrue(self.pipeline.accept(old))
        self.pipeline.edit(self.pipeline.revision,deepcopy(self.request))
        self.assertIsNone(self.pipeline.view()['screening'])
        self.assertIsNone(self.pipeline.view()['result'])
        with self.assertRaisesRegex(ValueError,'attachment_required'): self.pipeline.begin()
        self.attach(); pending=self.run_current()
        self.pipeline.undo(self.pipeline.revision)
        self.assertFalse(self.pipeline.accept(pending))
        self.assertFalse(self.pipeline.accept(old))
        self.assertIsNone(self.pipeline.view()['screening_input'])

    def test_reattachment_invalidates_old_but_keeps_original_legal_versions(self):
        old=self.run_current(); self.attach()
        self.assertFalse(self.pipeline.accept(old))
        self.assertEqual(self.pipeline.view()['screening_input']['plan_version'],'plan-1')
        self.assertTrue(self.pipeline.accept(self.run_current()))

    def test_bad_mapping_and_invalid_revision_are_atomic(self):
        before=self.pipeline.view()
        with self.assertRaises(ValueError):
            self.pipeline.attach_screening(self.pipeline.revision,self.fixture['input'],'SC-03',{})
        with self.assertRaisesRegex(ValueError,'revision_conflict'):
            self.pipeline.attach_screening(True,self.fixture['input'],'SC-03',{})
        self.assertEqual(before,self.pipeline.view())

    def test_cross_screening_reply_and_wrong_contract_rejected(self):
        reply=self.run_current(); bad=deepcopy(reply)
        bad['screening']['binding']['snapshot_digest']='other'
        self.assertFalse(self.pipeline.accept(bad))
        bad=deepcopy(reply); bad['screening']['contract_version']='wrong'
        self.assertFalse(self.pipeline.accept(bad))
        self.assertTrue(self.pipeline.accept(reply))

    def test_forged_screening_numbers_never_reach_consumer(self):
        reply=self.run_current()
        reply['screening']['result']['observed_value']='0'
        reply['screening']['outcome']='approved'
        self.assertTrue(self.pipeline.accept(reply))
        self.assertEqual(Decimal(self.pipeline.view()['screening']['result']['observed_value']),Decimal('29.99'))

    def test_missing_legal_area_preserved_separate_from_finance(self):
        p=deepcopy(self.fixture['input']);p['areas']['legal_site_area_m2']['value']=None
        self.attach(p)
        self.assertTrue(self.pipeline.accept(self.run_current()))
        v=self.pipeline.view()
        self.assertEqual(v['screening_state'],'unknown')
        self.assertIsNone(v['screening']['result']['observed_value'])
        self.assertEqual(v['result']['closing_cash'],522)

    def test_actual_gocheok_rule_stays_held_through_pipeline(self):
        cases=json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf-8'))
        self.attach(cases[0]['input'])
        self.assertTrue(self.pipeline.accept(self.run_current()))
        v=self.pipeline.view()
        self.assertEqual(v['screening_state'],'needs_expert')
        self.assertEqual(v['screening']['rule_scope']['active_real_rules'],0)
        self.assertIsNone(v['screening']['result']['observed_value'])
        self.assertFalse(v['actual_project_verified'])

    def test_detached_view_and_ticket_do_not_mutate_owned_inputs(self):
        v=self.pipeline.view();v['screening_input']['site_id']='other'
        self.assertEqual(self.pipeline.view()['screening_input']['site_id'],'synthetic:control')
        ticket=self.pipeline.begin();ticket['screening_input']['site_id']='other'
        with self.assertRaises(ScreeningSnapshotChanged):
            Pipeline.execute(ticket,self.service)
        self.assertEqual(self.pipeline.view()['screening_input']['site_id'],'synthetic:control')

    def test_server_rule_change_discards_pending_result(self):
        reply=self.run_current()
        self.service._rules[('synthetic:control','SC-03')]['rule_version']='fixture-2'
        self.assertFalse(self.pipeline.accept(reply))
        self.assertIsNone(self.pipeline.view()['result'])
        self.assertIsNone(self.pipeline.view()['screening'])

    def test_failed_source_blocks_whole_pipeline(self):
        self.pipeline.response['state']='auth_error'
        with self.assertRaisesRegex(ValueError,'source_state_requires'): self.pipeline.begin()
        self.assertIsNone(self.pipeline.view()['screening'])

    def test_finance_missing_cost_stays_blocked_even_with_synthetic_screening_pass(self):
        from .finance_input import convert_legacy_request
        request=convert_legacy_request(json.loads((ROOT/'urban-renewal-data/fixtures/dev1/unknown_cost.json').read_text()))
        request['scenario']['construction_rate_krw_m2']=None
        self.pipeline.edit(self.pipeline.revision,request)
        self.attach()
        self.assertTrue(self.pipeline.accept(self.run_current()))
        v=self.pipeline.view()
        self.assertEqual(v['screening_state'],'precheck_pass')
        self.assertEqual(v['result']['status'],'blocked_missing_inputs')
        self.assertIsNone(v['result']['economics'])


if __name__=='__main__': unittest.main()
