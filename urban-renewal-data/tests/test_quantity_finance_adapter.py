import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from quantity_finance_adapter import adapt_quantities,calculate_run,allocate
from validate_quantity_finance import fixture,assumed

class AdapterTests(unittest.TestCase):
    def test_c1_documented_AB_cashflows(self):
        for units,gfa,version,first,final in [(100,'29000',1,-22000000000,12000000000),
                                            (110,'30900',2,-23300000000,14200000000)]:
            q,s,e=fixture(units,gfa,version)
            r=calculate_run(q,s,e)
            self.assertEqual(r['cashflow']['periods'][0]['closing_cash'],first)
            self.assertEqual(r['cashflow']['closing_cash'],final)

    def test_underground_changes_cost_without_revenue(self):
        q,s,e=fixture();base=adapt_quantities(q,e)
        q['construction']['construction_basis_area_m2']=assumed('30000')
        changed=adapt_quantities(q,e)
        self.assertEqual(base['financial_inputs']['potential_sales_revenue_krw'],changed['financial_inputs']['potential_sales_revenue_krw'])
        self.assertEqual(changed['financial_inputs']['construction_cost_krw']-base['financial_inputs']['construction_cost_krw'],2000000000)

    def test_stale_plan_and_scenario_rejected(self):
        q,s,e=fixture();new=dict(e,plan_version=2)
        self.assertEqual(calculate_run(q,s,new)['status'],'stale')
        s['plan_id']='other'
        self.assertEqual(calculate_run(q,s,e)['status'],'stale')

    def test_unknown_price_not_zero(self):
        q,s,e=fixture();q['products'][0]['sale_unit_price_krw']={'value':None,'status':'unknown'}
        r=calculate_run(q,s,e)
        self.assertEqual(r['status'],'blocked_missing_inputs')
        self.assertIsNone(r['adapter_result']['financial_inputs']['potential_sales_revenue_krw'])
        self.assertIsNone(r['cashflow'])

    def test_missing_fee_does_not_become_zero(self):
        q,s,e=fixture();del s['timing'][0]['fees_paid']
        r=calculate_run(q,s,e)
        self.assertEqual(r['status'],'blocked_missing_inputs')
        self.assertIn('2026-01.fees_paid',r['cashflow']['missing_inputs'])

    def test_versions_units_duplicates_and_area_basis(self):
        for change in ['source','unit','duplicate','basis']:
            q,s,e=fixture()
            if change=='source':q['products'][0]['source_version']='different'
            if change=='unit':q['area_unit']='pyeong'
            if change=='duplicate':q['products'].append(copy.deepcopy(q['products'][0]))
            if change=='basis':del q['construction']['construction_basis_definition']
            with self.assertRaises(ValueError):adapt_quantities(q,e)

    def test_allocation_no_negative_rounding_or_lost_money(self):
        self.assertEqual(allocate(2,['0.3','0.3','0.4']),[1,0,1])
        with self.assertRaises(ValueError):allocate(100,['0.5','0.4'])

    def test_edit_changes_snapshot_hash_without_mutating_prior_run(self):
        q,s,e=fixture();first=calculate_run(q,s,e)
        q['products'][0]['sale_quantity']=assumed(110)
        second=calculate_run(q,s,e)
        self.assertNotEqual(first['input_snapshot_hash'],second['input_snapshot_hash'])
        self.assertEqual(first['adapter_result']['financial_inputs']['potential_sales_revenue_krw'],70000000000)
        self.assertEqual(second['adapter_result']['financial_inputs']['potential_sales_revenue_krw'],76000000000)

if __name__=='__main__':unittest.main()
