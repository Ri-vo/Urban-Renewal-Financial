from copy import deepcopy
import json
from pathlib import Path
import unittest
from services.data_adapter.service import DataService
from services.x1_consumer.session import Session, source_view

ROOT = Path(__file__).resolve().parents[2]


class X1Tests(unittest.TestCase):
    def setUp(self):
        self.response = DataService(now='2026-11-05T10:00:00+00:00').query('sites',mode='mock')
        self.request = json.loads((ROOT/'urban-renewal-data/fixtures/dev1/synthetic_financed.json').read_text())
        site = self.response['records'][0]
        self.mapping = dict(site_id=site['site_id'],site_version=site['version'],
            snapshot_id=self.response['snapshot_id'],plan_site_id=self.request['plan']['site_id'],
            basis='Explicit synthetic integration mapping; not observed legal membership')
        self.session = Session(self.response,self.request,self.mapping)

    def test_actual_B1_to_DEV1_consumer(self):
        ticket = self.session.begin()
        self.assertTrue(self.session.accept(Session.execute(ticket)))
        v = self.session.view()
        self.assertEqual(v['result']['closing_cash'],192)
        self.assertEqual(v['result']['economics']['project_profit'],562)
        self.assertEqual(v['legal_status'],'needs_expert')
        self.assertEqual(v['mode'],'mock')

    def test_unknown_geometry_and_zero_are_preserved(self):
        fields = self.session.view()['source']['records'][0]['fields']
        self.assertIsNone(fields['geometry']['value'])
        self.assertEqual(fields['geometry']['evidence']['status'],'unknown')
        self.assertEqual(fields['housing_total']['value'],0)
        self.assertEqual(fields['housing_total']['evidence']['status'],'assumed')

    def test_out_of_order_and_duplicate(self):
        a,b = self.session.begin(),self.session.begin()
        self.assertFalse(self.session.accept(Session.execute(a)))
        reply = Session.execute(b)
        self.assertTrue(self.session.accept(reply))
        self.assertFalse(self.session.accept(reply))

    def test_edit_undo_invalidate_and_monotonic_versions(self):
        old = self.session.begin()
        candidate = deepcopy(self.request)
        candidate['budget']['scope_note'] += ' changed'
        self.session.edit(1,candidate)
        self.assertFalse(self.session.accept(Session.execute(old)))
        changed = self.session.begin()
        self.session.undo(2)
        self.assertFalse(self.session.accept(Session.execute(changed)))
        v = self.session.view()
        self.assertEqual(v['revision'],3)
        self.assertEqual(v['request']['plan']['version'],self.request['plan']['version']+2)
        self.assertEqual(v['request']['budget'],self.request['budget'])

    def test_revision_conflict_and_cross_site_mapping(self):
        with self.assertRaisesRegex(ValueError,'revision_conflict'):
            self.session.edit(True,self.request)
        bad = dict(self.mapping,site_id='other')
        with self.assertRaisesRegex(ValueError,'mapping'):
            Session(self.response,self.request,bad)

    def test_returned_snapshot_is_detached(self):
        v = self.session.view()
        v['source']['records'][0]['fields']['geometry']['value'] = 'bad'
        self.assertIsNone(self.session.view()['source']['records'][0]['fields']['geometry']['value'])

    def test_unknown_cost_is_not_zero(self):
        self.request = json.loads((ROOT/'urban-renewal-data/fixtures/dev1/unknown_cost.json').read_text())
        s = Session(self.response,self.request,self.mapping)
        self.assertTrue(s.accept(Session.execute(s.begin())))
        self.assertEqual(s.view()['result']['status'],'blocked_missing_inputs')
        self.assertIsNone(s.view()['result']['economics'])

    def test_stale_source_blocked(self):
        self.response['state'] = 'stale'
        s = Session(self.response,self.request,self.mapping)
        with self.assertRaisesRegex(ValueError,'source_state'):
            s.begin()

    def test_recorded_source_evidence_not_promoted_to_plan_values(self):
        r = DataService(now='2026-11-05T10:00:00+00:00').query('sites',mode='recorded')
        site = r['records'][0]
        m = dict(self.mapping, site_id=site['site_id'], site_version=site['version'], snapshot_id=r['snapshot_id'],
                 basis='Recorded site identity attached to synthetic scenario; no observed plan enrichment')
        s = Session(r,self.request,m)
        self.assertTrue(s.accept(Session.execute(s.begin())))
        v = s.view()
        self.assertEqual(v['mode'],'recorded')
        self.assertEqual(v['source'],r)
        self.assertEqual(v['request']['plan'],self.request['plan'])
        self.assertFalse(v['result']['actual_project_verified'])

    def test_all_source_error_states_preserved_without_implicit_fallback(self):
        for state in ('auth_error','timeout','source_failure','malformed_response','empty','version_changed'):
            r = deepcopy(self.response)
            r.update(state=state,records=[] if state=='empty' else None, mode='live')
            r['fallback'] = deepcopy(self.response)
            v = source_view(r)
            self.assertEqual(v['state'],state)
            self.assertEqual(v['mode'],'live')
            self.assertFalse(v['can_select'])
            self.assertEqual(v['fallback'],r['fallback'])
            self.assertEqual(v['sites'],r['records'])

    def test_boolean_and_cross_snapshot_response_rejected(self):
        reply = Session.execute(self.session.begin())
        for key, value in [('sequence',True),('revision',True),('source_snapshot','other')]:
            bad = deepcopy(reply)
            bad[key] = value
            self.assertFalse(self.session.accept(bad))
        self.assertTrue(self.session.accept(reply))

    def test_invalid_edit_is_atomic(self):
        before = self.session.view()
        bad = deepcopy(self.request)
        bad['plan']['area_unit'] = 'pyeong'
        with self.assertRaises(ValueError):
            self.session.edit(1,bad)
        self.assertEqual(self.session.view(),before)


if __name__ == '__main__': unittest.main()
