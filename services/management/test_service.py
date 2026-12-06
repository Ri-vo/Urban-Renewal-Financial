import unittest
from copy import deepcopy
from domain.finance.dev1_model import MODEL as MODEL_VERSION
from services.x1_consumer.factory import build_pipeline
from unittest.mock import patch
from services.management.repository import MemoryRepository
from services.management.service import ManagementError, ManagementService
from services.management.test_store import registration


def milestone(name, version, predecessors=(), forecast='2026-06-15'):
    return dict(expected_version=version, name=name, category='finance', baseline_date=None,
                forecast_date=forecast, actual_date=None, owner=None, status='planned', evidence=None,
                predecessors=list(predecessors), reason='synthetic')


def ledger():
    return build_pipeline(calculate=False).view()['request']


class BusinessTests(unittest.TestCase):
    def setUp(self):
        self.service = ManagementService(MemoryRepository())
        self.reg = registration()
        self.reg.update(site={'id':'synthetic'}, plan_ref='AB', scenario_ref='DEV1-synthetic-benchmark', source_snapshot={'source_version':'synthetic-AB-v1'})
        self.p, _ = self.service.register(self.reg)
        self.pid = self.p['id']

    def test_registration_revision_and_rollback(self):
        retry, created = self.service.register(self.reg)
        self.assertFalse(created)
        self.assertEqual(retry['id'],self.pid)
        other, _ = self.service.register(registration('p2'))
        self.assertNotEqual(self.pid,other['id'])
        self.service.revise(self.pid,dict(expected_version=1,snapshot={'x':1},reason='edit'))
        with self.assertRaises(ManagementError):
            self.service.revise(self.pid,dict(expected_version=1,snapshot={},reason='stale'))
        p = self.service.get(self.pid)
        self.assertEqual(p['forecast'],{'x':1})
        self.assertEqual(p['baselines'][0]['snapshot']['pf_draw'],'2026-06-15')
        self.service.revise(self.pid,dict(expected_version=1,snapshot={'x':2},reason='revision'),baseline=True)
        self.assertEqual(self.service.get(self.pid)['baselines'][0]['snapshot']['pf_draw'],'2026-06-15')

    def test_baseline_milestone_revision(self):
        item = self.service.milestone(self.pid, milestone('PF', 1))['milestone']
        mid = item['id']
        edit = milestone('PF', 2, forecast='2026-07-15')
        edit.update(actual_date='2026-07-10')
        self.service.milestone(self.pid, edit, mid)
        self.service.revise(self.pid, dict(expected_version=1, snapshot={'revision': 2},
                            milestone_dates={mid:'2026-07-01'}, reason='revision'), baseline=True)
        self.assertNotIn(mid,self.service.baseline(self.pid,1)['milestone_dates'])
        self.assertEqual(self.service.baseline(self.pid,2)['milestone_dates'][mid], '2026-07-01')
        m = self.service.get(self.pid)['milestones'][mid]
        self.assertEqual((m['baseline_version'],m['baseline_date'],m['forecast_date'],m['actual_date']),
                         (2,'2026-07-01','2026-07-15','2026-07-10'))
        self.assertTrue(any(c['entity']=='milestone:'+mid and c['baseline_version']==2 for c in self.service.history(self.pid)))
        with self.assertRaises(ManagementError):
            self.service.revise(self.pid, dict(expected_version=1,snapshot={},reason='stale'),baseline=True)
        self.assertNotIn(mid,self.service.baseline(self.pid,1)['milestone_dates'])
        with self.assertRaises(ManagementError):
            self.service.revise(self.pid,dict(expected_version=2,snapshot={},milestone_dates={'unknown':'2026-07-01'},reason='invalid'),baseline=True)
        self.assertEqual(self.service.get(self.pid)['baseline_version'],2)

    def test_baseline_revision_impacts(self):
        pf = self.service.milestone(self.pid, milestone('PF', 1))['milestone']
        bridge = self.service.milestone(self.pid, milestone('Bridge', 2, [pf['id']]))['milestone']
        other = self.service.milestone(self.pid, milestone('Other', 3))['milestone']
        request = ledger()
        self.service.revise(self.pid, dict(expected_version=4, snapshot={'finance_input':request}, reason='fixture'))
        calc = self.service.calculate(self.pid, dict(baseline_version=1, forecast_version=5, model=MODEL_VERSION, input=request))
        data = dict(expected_version=5, cause='maturity', impact='review', status='open',
                    milestone_id=bridge['id'], change_id=None, finance_ref=calc['id'], owner=None,
                    due_date=None, mitigation_action=None, action_status='open', resolution_evidence=None, reason='fixture')
        risk = self.service.risk(self.pid, data)
        data.update(expected_version=6, milestone_id=other['id'], finance_ref=None)
        unrelated_risk = self.service.risk(self.pid, data)
        result = self.service.revise(self.pid, dict(expected_version=1, snapshot={'version':2},
            milestone_dates={pf['id']:'2026-06-15'}, reason='new baseline'), baseline=True)
        expected = [{'type':'milestone','id':bridge['id']}, {'type':'risk','id':risk['id']},
                    {'type':'finance','id':calc['id']}]
        self.assertCountEqual(result['impacts'], expected)
        self.assertTrue(result['review_required'])
        self.assertNotIn({'type':'risk','id':unrelated_risk['id']}, result['impacts'])
        self.assertEqual(result['milestones'][other['id']]['forecast_date'], other['forecast_date'])
        self.assertEqual(result['milestones'][bridge['id']]['actual_date'], bridge['actual_date'])
        change = next(c for c in self.service.history(self.pid) if c['entity']=='milestone:'+pf['id'] and c['baseline_version']==2)
        self.assertCountEqual(change['impacts'], expected)
        self.assertNotIn(pf['id'], self.service.baseline(self.pid,1)['milestone_dates'])
        result = self.service.revise(self.pid, dict(expected_version=2, snapshot={'version':3},
            milestone_dates={pf['id']:'2026-06-15'}, reason='unchanged'), baseline=True)
        self.assertEqual(result['impacts'], [])
        self.assertFalse(result['review_required'])
        self.assertEqual(self.service.baseline(self.pid,2)['milestone_dates'][pf['id']], '2026-06-15')
        with self.assertRaises(ManagementError):
            self.service.revise(self.pid, dict(expected_version=2,snapshot={},reason='stale'), baseline=True)

    def test_finance_safety_prevents_unsupported_calculation(self):
        inp = ledger()
        inp['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
        self.service.revise(self.pid,dict(expected_version=1,snapshot={'finance_input':inp},reason='finance'))
        with patch('services.management.service.x1_session.calculate') as engine:
            with self.assertRaises(ManagementError) as caught:
                self.service.calculate(self.pid,dict(baseline_version=1,forecast_version=2,model=MODEL_VERSION,input=inp))
            self.assertEqual(caught.exception.code,'finance_inclusive_cost_unsupported')
            engine.assert_not_called()
        with self.assertRaises(ManagementError) as caught:
            self.service.calculate(self.pid,dict(baseline_version=1,forecast_version=2,model='explicit_monthly_ledger_0.1',input=inp))
        self.assertEqual(caught.exception.code,'unsupported_calculation')

    def test_finance_rejects_cross_project_binding(self):
        request = ledger()
        request['plan']['site_id'] = 'other-site'
        self.service.revise(self.pid,dict(expected_version=1,snapshot={'finance_input':request},reason='fixture'))
        with patch('services.management.service.x1_session.calculate') as engine:
            with self.assertRaises(ManagementError):
                self.service.calculate(self.pid,dict(baseline_version=1,forecast_version=2,model=MODEL_VERSION,input=request))
            engine.assert_not_called()

    def test_finance_missing_and_zero(self):
        request = ledger()
        request['finance']['opening_cash'] = None
        self.service.revise(self.pid,dict(expected_version=1,snapshot={'finance_input':request},reason='missing'))
        result = self.service.calculate(self.pid,dict(baseline_version=1,forecast_version=2,model=MODEL_VERSION,input=request))
        self.assertEqual(result['result']['status'],'blocked_missing_inputs')
        self.assertIsNone(result['result']['periods'])
        request['finance']['opening_cash'] = dict(value=0, status='assumed', unit='KRW', note='zero cash test', as_of='2026-11-05')
        request['scenario']['opening_cash_krw'] = 0
        self.service.revise(self.pid,dict(expected_version=2,snapshot={'finance_input':request},reason='zero'))
        result = self.service.calculate(self.pid,dict(baseline_version=1,forecast_version=3,model=MODEL_VERSION,input=request))
        self.assertEqual(result['result']['status'],'calculated')
        self.assertEqual(result['input']['finance']['opening_cash']['value'],0)

    def test_recorded_source_and_assumed_plan_keep_distinct_bindings(self):
        snapshot = 'a' * 64
        observed = 'recorded-catalog-v1'
        reg = deepcopy(self.reg)
        reg.update(proposal_id='recorded-case',
                   source_snapshot={'source_version': observed, 'snapshot_id': snapshot},
                   provenance={'judgment_evidence': {'mode': 'recorded', 'siteId': 'synthetic',
                                                      'sourceVersion': observed, 'snapshot': snapshot}})
        request = ledger()
        request['plan'].update(source_version='assumed-plan@' + observed, evidence_status='assumed')
        reg['baseline']['finance_input'] = request
        project, _ = self.service.register(reg)
        body = dict(baseline_version=1, forecast_version=1, model=MODEL_VERSION, input=request)
        calculation = self.service.calculate(project['id'], body)
        self.assertEqual(calculation['binding']['x1_binding']['source_version'], 'assumed-plan@recorded-catalog-v1')
        self.assertEqual(calculation['result']['status'], 'calculated')
        self.assertFalse(calculation['result']['actual_project_verified'])

        stale = deepcopy(reg)
        stale['proposal_id'] = 'stale-recorded-case'
        stale['provenance']['judgment_evidence']['snapshot'] = 'b' * 64
        other, _ = self.service.register(stale)
        with patch('services.management.service.x1_session.calculate') as engine:
            with self.assertRaises(ManagementError) as caught:
                self.service.calculate(other['id'], body)
            self.assertEqual(caught.exception.code, 'finance_binding_mismatch')
            engine.assert_not_called()

    def test_milestone_risk_actual_finance_and_stale(self):
        pf = self.service.milestone(self.pid,milestone('PF',1))['milestone']
        bridge = self.service.milestone(self.pid,milestone('Bridge',2,[pf['id']],'2026-06-30'))['milestone']
        unrelated = self.service.milestone(self.pid,milestone('Other',3))['milestone']
        risk = dict(expected_version=4,cause='maturity',impact='review',status='open',milestone_id=bridge['id'],
                    change_id=None,finance_ref=None,owner=None,due_date=None,mitigation_action=None,
                    action_status='open',resolution_evidence=None,reason='synthetic')
        risk_item = self.service.risk(self.pid,risk)
        changed = milestone('PF',5,forecast='2026-07-15')
        result = self.service.milestone(self.pid,changed,pf['id'])
        self.assertIn({'type':'milestone','id':bridge['id']},result['impacts'])
        self.assertIn({'type':'risk','id':risk_item['id']},result['impacts'])
        self.assertTrue(result['review_required'])
        self.assertEqual(self.service.get(self.pid)['milestones'][unrelated['id']],unrelated)
        with self.assertRaises(ManagementError):
            self.service.milestone(self.pid,milestone('PF',6,[bridge['id']]),pf['id'])
        self.assertEqual(self.service.get(self.pid)['forecast_version'],6)
        self.service.actual(self.pid,dict(expected_version=6,month='2026-06',values={
            'a':dict(status='missing',value=None),'b':dict(status='confirmed',value=0),
            'c':dict(status='unsupported',value=None)},reason='synthetic'))
        actuals = self.service.get(self.pid)['actuals']['2026-06']['values']
        self.assertIsNone(actuals['a']['value'])
        self.assertEqual(actuals['b']['value'], 0)
        self.assertEqual(actuals['c']['status'], 'unsupported')
        inp=ledger()
        self.service.revise(self.pid,dict(expected_version=7,snapshot={'finance_input':inp},reason='finance'))
        calc=self.service.calculate(self.pid,dict(baseline_version=1,forecast_version=8,model=MODEL_VERSION,input=inp))
        self.assertEqual(calc['result']['status'],'calculated')
        self.assertFalse(calc['result']['actual_project_verified'])
        self.assertEqual(calc['scope'],'scenario_only')
        self.service.revise(self.pid,dict(expected_version=8,snapshot={'finance_input':inp},reason='edit'))
        with self.assertRaises(ManagementError) as caught:
            self.service.calculation(self.pid,calc['id'])
        self.assertEqual(caught.exception.code,'stale_result')
        self.assertEqual(self.service.calculation(self.pid,calc['id'],historical=True),calc)
        self.assertEqual(self.service.get(self.pid)['calculations'][calc['id']]['status'],'stale')
        self.assertNotIn('result',self.service.get(self.pid)['calculations'][calc['id']])
        with self.assertRaises(ManagementError):
            self.service.calculation(self.service.register(registration('p2'))[0]['id'],calc['id'])
        risk.update(expected_version=9,status='closed',resolution_evidence='synthetic-evidence')
        self.assertEqual(self.service.risk(self.pid,risk,risk_item['id'])['status'],'closed')

if __name__ == '__main__':
    unittest.main()
