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
        self.assertEqual(result['metrics']['scoped_margin_after_finance']['delta'],-100)
        self.assertEqual(result['metrics']['closing_cash']['delta'],-100)
        self.assertEqual([r['metrics']['receipts']['delta'] for r in result['periods']],[-10,-30,-60])
        self.assertEqual(self.a,original)
        self.assertIn('scenario.price_rows[0].price_krw',result['changed_input_paths'])
        self.assertEqual(result['scope'],'scenario_only')
        self.assertEqual(result['legal_status'],'needs_expert')

    def test_baseline_only_values_survive_beside_suppressed_deltas(self):
        """#295: when only the baseline is fully calculated, keep its own values."""
        b=self.alternative(lambda r:r['finance']['opening_cash'].update(value=None,status='unknown'))
        self.assertEqual(b['result']['missing_inputs'],['opening_cash'])
        result=compare(self.a,b)
        self.assertEqual(result['state'],'comparable')
        self.validator.validate(result)
        # Existing delta contract is unchanged: a one-sided metric has null values and a reason.
        self.assertEqual(result['metrics']['closing_cash'],dict(baseline=None,alternative=None,delta=None,
                                                               reason='missing_or_invalid_numeric_value'))
        self.assertEqual(result['metrics']['revenue'],dict(baseline=1000,alternative=1000,delta=0,reason=None))
        self.assertEqual(result['independent_values'],dict(
            baseline=dict(revenue=1000,cost_before_finance=580,finance_cost=8,
                          scoped_margin_before_finance=420,scoped_margin_after_finance=412,
                          additional_funding_required=0,remaining_funds=412,
                          pre_financing_max_cash_shortfall=190,
                          closing_cash=422,maximum_cash_deficit=183),
            alternative=dict(revenue=1000,cost_before_finance=580,finance_cost=8,
                             scoped_margin_before_finance=420,scoped_margin_after_finance=412,
                             additional_funding_required=0,remaining_funds=412,
                             pre_financing_max_cash_shortfall=190,
                             closing_cash=None,maximum_cash_deficit=None)))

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

    def test_explicit_fee_delta_is_separate_from_operating_economics(self):
        def add_fee(r):
            r['finance']['schedule'][0]['fees_paid']['value'] = 8
        b=self.alternative(add_fee)
        result=compare(self.a,b)
        self.assertEqual(result['metrics']['revenue']['delta'],0)
        self.assertEqual(result['metrics']['finance_cost']['delta'],5)
        self.assertEqual(result['metrics']['scoped_margin_after_finance']['delta'],-5)
        self.assertNotIn('peak_debt_before_repayment', result['metrics'])

    def test_delay_preserves_revenue_profit_but_worsens_early_cash(self):
        b=self.alternative(lambda r:r['scenario'].update(receipt_weights=['0','0','1']))
        result=compare(self.a,b)
        self.assertEqual(result['metrics']['scoped_margin_after_finance']['delta'],0)
        self.assertEqual(result['metrics']['closing_cash']['delta'],0)
        self.assertEqual(result['metrics']['maximum_cash_deficit']['delta'],248)
        self.assertEqual([r['metrics']['closing_cash']['delta'] for r in result['periods']],[-100,-400,0])

    def test_stale_error_and_missing_cost_never_create_zero_delta(self):
        for state in ('stale','error','calculating'):
            b=deepcopy(self.a);b['calculation_state']=state
            result=compare(self.a,b)
            self.assertEqual(result['state'],'not_comparable');self.assertIsNone(result['metrics'])
        def unknown(r):r['finance']['opening_cash'].update(value=None,status='unknown')
        b=self.alternative(unknown)
        result = compare(self.a, b)
        self.assertEqual(result['state'], 'comparable')
        self.assertEqual(result['metrics']['revenue']['delta'], 0)
        self.assertEqual(result['metrics']['cost_before_finance']['delta'], 0)
        self.assertIsNone(result['metrics']['closing_cash']['delta'])
        self.assertEqual(result['periods'], [])

    def test_same_partial_coverage_suppresses_profit_not_known_cash(self):
        a=self.alternative(lambda r:r['budget'].update(coverage='partial'))
        b=deepcopy(a)
        result=compare(a,b)
        self.assertEqual(result['state'],'comparable')
        self.assertNotIn('project_profit', result['metrics'])
        self.assertEqual(result['metrics']['scoped_margin_after_finance']['delta'],0)
        self.validator.validate(result)
        self.assertEqual(result['metrics']['closing_cash']['delta'],0)

    def test_partial_coverage_never_exposes_project_profit_as_an_independent_value(self):
        """#295: project_profit is removed in DEV1 2.0; scoped_margin_after_finance is reported instead."""
        from services.review_ui.investment_projection import MONEY, _comparison
        a=self.alternative(lambda r:r['budget'].update(coverage='partial'))
        self.assertNotIn('project_profit', a['result']['economics'])
        result=compare(a,deepcopy(a))
        self.validator.validate(result)
        self.assertNotIn('project_profit', result['independent_values']['baseline'])
        self.assertEqual(result['independent_values']['baseline']['revenue'],1000)
        self.assertEqual(result['independent_values']['baseline']['cost_before_finance'],580)
        summary=_comparison(result,a,a['request'])[0]
        row=next(row for row in summary['rows'] if row[0]==MONEY['scoped_margin_after_finance'])
        self.assertEqual(row[1:4],(412,412,0))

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
        b=deepcopy(self.a);b['result']['economics']['scoped_margin_after_finance']=True
        result=compare(self.a,b)
        self.assertIsNone(result['metrics']['scoped_margin_after_finance']['delta'])
        self.assertEqual(result['metrics']['scoped_margin_after_finance']['reason'],'missing_or_invalid_numeric_value')

    def test_different_reference_date_blocks_financial_delta(self):
        b=self.alternative(lambda r:r['plan'].update(reference_date='2026-11-04'))
        result=compare(self.a,b)
        self.assertEqual(result['state'],'not_comparable')
        self.assertIsNone(result['metrics'])
        self.validator.validate(result)

    def test_baseline_period_unknown_allows_compatible_construction_cost_comparison(self):
        def clear_periods(r):
            r['scenario']['periods']=None
            r['scenario']['receipt_weights']=None
            r['scenario']['payment_weights']=None
            r['finance']['schedule']=[]
            r['semantic_scope']['cost_finance']['construction']['periods']=[]
        a=self.alternative(clear_periods)
        b=self.alternative(lambda r:r['scenario'].update(construction_rate_krw_m2='7'))
        result=compare(a,b)
        self.assertEqual(result['state'],'comparable')
        self.validator.validate(result)
        self.assertIsNone(result['metrics']['cost_before_finance']['reason'])
        self.assertGreater(result['metrics']['cost_before_finance']['delta'],0)
        self.assertEqual(result['metrics']['closing_cash']['reason'],'baseline_period_unknown')
        self.assertIsNone(result['metrics']['closing_cash']['delta'])
        self.assertIsNone(result['independent_values']['baseline']['closing_cash'])
        self.assertIsInstance(result['independent_values']['alternative']['closing_cash'],int)
        self.assertEqual(result['periods'],[])

    def test_different_project_periods_suppress_monthly_while_preserving_aggregates(self):
        def extend_periods(r):
            y,m=map(int,r['scenario']['periods'][-1].split('-'))
            nxt=f'{y+(m==12):04d}-{(m%12)+1:02d}'
            r['scenario']['periods']=list(r['scenario']['periods'])+[nxt]
            r['scenario']['receipt_weights']=['0.1','0.2','0.3','0.4']
            r['scenario']['payment_weights']=['0.25','0.25','0.25','0.25']
            extra=deepcopy(r['finance']['schedule'][-1]);extra['month']=nxt
            r['finance']['schedule'].append(extra)
            r['semantic_scope']['cost_finance']['construction']['periods']=list(r['scenario']['periods'])
        b=self.alternative(extend_periods)
        result=compare(self.a,b)
        self.assertEqual(result['state'],'comparable')
        self.validator.validate(result)
        self.assertEqual(result['metrics']['revenue']['delta'],0)
        self.assertEqual(result['metrics']['cost_before_finance']['delta'],0)
        self.assertEqual(result['metrics']['scoped_margin_before_finance']['delta'],0)
        self.assertEqual(result['metrics']['closing_cash']['reason'],'incompatible_periods')
        self.assertEqual(result['metrics']['maximum_cash_deficit']['reason'],'incompatible_periods')
        self.assertIsInstance(result['independent_values']['baseline']['closing_cash'],int)
        self.assertIsInstance(result['independent_values']['alternative']['closing_cash'],int)
        self.assertEqual(result['periods'],[])
        # Strict _pair_blocker used by Risk/Sensitivity/Stress must still reject period mismatch.
        from .comparison import _pair_blocker
        self.assertEqual(_pair_blocker(self.a,b),'incompatible_definition_unit_or_horizon')

    def test_missing_financing_keeps_independent_cost_and_revenue_comparable(self):
        def strip_finance(r):
            r['finance']['cost_assumption']=dict(mode='unknown')
            r['finance']['schedule']=[]
            r['finance']['loan']['borrower_id']=None
            r['finance']['loan']['purpose']=None
        b=self.alternative(strip_finance)
        result=compare(self.a,b)
        self.assertEqual(result['state'],'comparable')
        self.validator.validate(result)
        self.assertEqual(result['metrics']['revenue']['delta'],0)
        self.assertEqual(result['metrics']['cost_before_finance']['delta'],0)
        self.assertEqual(result['metrics']['scoped_margin_before_finance']['delta'],0)
        self.assertIsNone(result['metrics']['finance_cost']['delta'])
        self.assertIsNone(result['independent_values']['alternative']['finance_cost'])
        self.assertEqual(result['independent_values']['baseline']['finance_cost'],8)

    def test_incompatible_construction_basis_suppresses_cost_deltas_not_revenue(self):
        def explicit_basis(r):
            r['plan']['construction_basis']='explicit'
            r['plan']['construction_basis_area_m2']='120'
        b=self.alternative(explicit_basis)
        result=compare(self.a,b)
        self.assertEqual(result['state'],'comparable')
        self.validator.validate(result)
        self.assertEqual(result['metrics']['revenue']['delta'],0)
        self.assertEqual(result['metrics']['cost_before_finance']['reason'],'incompatible_construction_cost_basis')
        self.assertIsNone(result['metrics']['cost_before_finance']['delta'])
        self.assertEqual(result['metrics']['scoped_margin_before_finance']['reason'],'incompatible_construction_cost_basis')
        self.assertIsInstance(result['independent_values']['baseline']['cost_before_finance'],int)
        self.assertIsInstance(result['independent_values']['alternative']['cost_before_finance'],int)
        self.assertEqual(result['periods'],[])
        # Export projection preserves honest suppression explanation.
        from services.review_ui.investment_projection import MONEY, _comparison
        summary=_comparison(result,self.a,b['request'])[0]
        cost_row=next(row for row in summary['rows'] if row[0]==MONEY['cost_before_finance'])
        self.assertIsNone(cost_row[3])
        self.assertIn('공사비 산정 기준 불일치',cost_row[5])
