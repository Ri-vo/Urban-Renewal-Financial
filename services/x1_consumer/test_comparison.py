from copy import deepcopy
import unittest
import json
from pathlib import Path
from jsonschema import Draft202012Validator
from .api import build_pipeline
from .pipeline import Pipeline
from .comparison import compare, comparison_current


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema=json.loads((Path(__file__).parent/'comparison.schema.json').read_text())
        Draft202012Validator.check_schema(schema)
        cls.validator=Draft202012Validator(schema)

    def setUp(self):
        self.a=build_pipeline().view()

    def alternative(self,change):
        pipeline=build_pipeline();original=pipeline.view();request=deepcopy(original['request'])
        change(request)
        pipeline.edit(pipeline.revision,request)
        mapping=deepcopy(original['screening_mapping']);mapping['plan_version']=pipeline.request['plan']['version']
        pipeline.attach_screening(pipeline.revision,original['screening_input'],original['rule_id'],mapping)
        pipeline.accept(Pipeline.execute(pipeline.begin(),pipeline.screening_service))
        return pipeline.view()

    def test_price_delta_and_immutable_baseline(self):
        original=deepcopy(self.a)
        b=self.alternative(lambda r:r['scenario']['price_rows'][0].update(price_krw=9))
        result=compare(self.a,b)
        self.assertEqual(result['state'],'comparable')
        self.validator.validate(result)
        self.assertEqual(result['metrics']['project_profit']['delta'],-100)
        self.assertEqual(result['metrics']['closing_cash']['delta'],-100)
        self.assertEqual([r['metrics']['receipts']['delta'] for r in result['periods']],[-10,-30,-60])
        self.assertEqual(self.a,original)
        self.assertIn('scenario.price_rows[0].price_krw',result['changed_input_paths'])
        self.assertEqual(result['scope'],'scenario_only')
        self.assertEqual(result['legal_status'],'needs_expert')

    def test_baseline_only_values_survive_beside_suppressed_deltas(self):
        """#295: when only the baseline is fully calculated, keep its own values."""
        b=self.alternative(lambda r:r['finance']['loan']['limit'].update(value=200))
        self.assertEqual(b['result']['reason'],'loan_limit_exceeded')
        result=compare(self.a,b)
        self.assertEqual(result['state'],'comparable')
        self.validator.validate(result)
        # Existing delta contract is unchanged: a one-sided metric has null values and a reason.
        self.assertEqual(result['metrics']['project_profit'],dict(baseline=None,alternative=None,delta=None,
                                                                 reason='missing_or_invalid_numeric_value'))
        self.assertEqual(result['metrics']['revenue'],dict(baseline=1350,alternative=1350,delta=0,reason=None))
        # Baseline: revenue 1350, cost 780, finance 0+3+2+3=8, profit 1350-780-8=562,
        # closing cash 10+110-490+100+300-3=27; 27+390-145-100-3=169; 169+770-145-200-2-400=192,
        # no deficit, peak before repayment max(300,300,200)=300.
        # Alternative (limit breach): only the totals that do not depend on the breach.
        self.assertEqual(result['independent_values'],dict(
            baseline=dict(revenue=1350,cost_before_finance=780,finance_cost=8,project_profit=562,
                          closing_cash=192,maximum_cash_deficit=0,peak_debt_before_repayment=300),
            alternative=dict(revenue=1350,cost_before_finance=780,finance_cost=8,project_profit=None,
                             closing_cash=None,maximum_cash_deficit=None,peak_debt_before_repayment=300)))

    def test_comparison_result_and_inputs_are_isolated(self):
        b=deepcopy(self.a)
        original=deepcopy((self.a,b))
        result=compare(self.a,b)
        self.assertEqual((self.a,b),original)
        result['identities'][0]['binding']['plan_version']=-1
        self.assertEqual((self.a,b),original)
        b['result']['binding']['plan_version']=-2
        self.assertNotEqual(result['identities'][1]['binding']['plan_version'],-2)

    def test_invalid_view_metadata_is_rejected(self):
        for key,value in (('contract_version','wrong'),('revision',True),('request_sequence',-1)):
            bad=deepcopy(self.a);bad[key]=value
            self.assertEqual(compare(self.a,bad)['reason'],'invalid_run_binding')

    def test_interest_delta_is_separate_from_operating_economics(self):
        b=self.alternative(lambda r:r['finance']['loan']['annual_rate_bps'].update(value=2400))
        result=compare(self.a,b)
        self.assertEqual(result['metrics']['revenue']['delta'],0)
        self.assertEqual(result['metrics']['finance_cost']['delta'],5)
        self.assertEqual(result['metrics']['project_profit']['delta'],-5)
        self.assertEqual(result['metrics']['peak_debt_before_repayment']['delta'],0)

    def test_delay_preserves_revenue_profit_but_worsens_early_cash(self):
        b=self.alternative(lambda r:r['scenario'].update(receipt_weights=['0','0','1']))
        result=compare(self.a,b)
        self.assertEqual(result['metrics']['project_profit']['delta'],0)
        self.assertEqual(result['metrics']['closing_cash']['delta'],0)
        self.assertEqual(result['metrics']['maximum_cash_deficit']['delta'],271)
        self.assertEqual([r['metrics']['closing_cash']['delta'] for r in result['periods']],[-110,-440,0])

    def test_stale_error_and_missing_cost_never_create_zero_delta(self):
        for state in ('stale','error','calculating'):
            b=deepcopy(self.a);b['calculation_state']=state
            result=compare(self.a,b)
            self.assertEqual(result['state'],'not_comparable');self.assertIsNone(result['metrics'])
        def unknown(r):r['budget']['costs']['tax']['economic_total'].update(value=None,status='unknown')
        b=self.alternative(unknown)
        result = compare(self.a, b)
        self.assertEqual(result['state'], 'comparable')
        self.assertEqual(result['metrics']['revenue']['delta'], 0)
        self.assertIsNone(result['metrics']['cost_before_finance']['delta'])
        self.assertIsNone(result['metrics']['project_profit']['delta'])
        self.assertEqual(result['periods'], [])

    def test_same_partial_coverage_suppresses_profit_not_known_cash(self):
        a=self.alternative(lambda r:r['budget'].update(coverage='partial'))
        b=deepcopy(a)
        result=compare(a,b)
        self.assertEqual(result['state'],'comparable')
        self.assertIsNone(result['metrics']['project_profit']['delta'])
        self.assertEqual(result['metrics']['project_profit']['reason'],'partial_coverage')
        self.validator.validate(result)
        self.assertEqual(result['metrics']['closing_cash']['delta'],0)

    def test_partial_coverage_never_exposes_project_profit_as_an_independent_value(self):
        """#295: the same partial-coverage rule as the delta applies to each run's own profit."""
        from services.review_ui.investment_projection import MONEY, _comparison
        a=self.alternative(lambda r:r['budget'].update(coverage='partial'))
        # The engine already leaves partial-coverage profit null; the comparison must not depend on that.
        self.assertIsNone(a['result']['economics']['project_profit'])
        b=deepcopy(a);b['result']['economics']['project_profit']=562  # 1350-780-8, a full-scope number.
        for pair in ((a,deepcopy(a)),(b,deepcopy(b))):
            result=compare(*pair)
            self.validator.validate(result)
            self.assertEqual({side:values['project_profit'] for side,values in result['independent_values'].items()},
                             dict(baseline=None,alternative=None))
            # Unaffected totals stay: revenue 1350 and cost 780 as in the fully calculated fixture.
            self.assertEqual(result['independent_values']['baseline']['revenue'],1350)
            self.assertEqual(result['independent_values']['baseline']['cost_before_finance'],780)
            summary=_comparison(result,pair[0],pair[1]['request'])[0]
            row=next(row for row in summary['rows'] if row[0]==MONEY['project_profit'])
            self.assertEqual(row[1:4],(None,None,None))

    def test_cross_site_snapshot_and_accounting_definition_blocked(self):
        b=deepcopy(self.a);b['mapping']['site_id']='other'
        self.assertEqual(compare(self.a,b)['reason'],'different_site')
        b=deepcopy(self.a);b['snapshot_id']='other'
        self.assertEqual(compare(self.a,b)['state'],'not_comparable')
        b=self.alternative(lambda r:r['budget'].update(scope_note='Different accounting scope'))
        self.assertEqual(compare(self.a,b)['reason'],'incompatible_definition_unit_or_horizon')

    def test_recalculation_or_edit_invalidates_comparison_snapshot(self):
        result=compare(self.a,self.a)
        self.assertTrue(comparison_current(result,self.a,self.a))
        changed=deepcopy(self.a);changed['request_sequence']+=1
        self.assertFalse(comparison_current(result,self.a,changed))
        changed['calculation_state']='stale';changed['result']=None
        self.assertFalse(comparison_current(result,self.a,changed))

    def test_boolean_numeric_alias_never_becomes_money(self):
        b=deepcopy(self.a);b['result']['economics']['project_profit']=True
        result=compare(self.a,b)
        self.assertIsNone(result['metrics']['project_profit']['delta'])
        self.assertEqual(result['metrics']['project_profit']['reason'],'missing_or_invalid_numeric_value')

    def test_different_reference_date_blocks_financial_delta(self):
        b=self.alternative(lambda r:r['plan'].update(reference_date='2026-11-04'))
        result=compare(self.a,b)
        self.assertEqual(result['state'],'not_comparable')
        self.assertIsNone(result['metrics'])
        self.validator.validate(result)
