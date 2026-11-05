import copy
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from cashflow_model import evaluate

class CashflowTest(unittest.TestCase):
    def setUp(self):
        self.sample=json.loads((ROOT/'scenarios/synthetic_ledger_test.json').read_text(encoding='utf-8'))
    def test_cash_and_debt_conservation(self):
        r=evaluate(self.sample)
        self.assertEqual(r['closing_cash'],38200000)
        self.assertEqual(r['closing_debt'],0)
        self.assertEqual(r['total_project_cash_net'],20000000)
        self.assertEqual(r['total_interest_paid'],1800000)
        for p in r['periods']:
            self.assertEqual(p['closing_cash'],p['opening_cash']+p['project_cf']+p['funding_cf'])
    def test_missing_is_not_zero(self):
        self.sample['schedule'][1]['project_payments']={'value':None,'status':'unknown'}
        r=evaluate(self.sample)
        self.assertEqual(r['status'],'blocked_missing_inputs')
        self.assertIsNone(r['closing_cash'])
    def test_shortfall_is_exposed_without_auto_borrowing(self):
        self.sample['schedule'][2]['sale_receipts']['value']=50000000
        r=evaluate(self.sample)
        self.assertEqual(r['closing_cash'],-11800000)
        self.assertEqual(r['maximum_month_end_cash_shortfall'],11800000)
        self.assertEqual(r['closing_debt'],0)
    def test_overpayment_rejected(self):
        self.sample['schedule'][2]['principal_repayment']['value']=70000000
        with self.assertRaises(ValueError):evaluate(self.sample)
    def test_duplicate_month_rejected(self):
        self.sample['schedule'][1]['month']=self.sample['schedule'][0]['month']
        with self.assertRaises(ValueError):evaluate(self.sample)
    def test_real_project_stays_blocked(self):
        s=json.loads((ROOT/'scenarios/gocheok4_actual_template.json').read_text(encoding='utf-8'))
        self.assertEqual(evaluate(s)['status'],'blocked_missing_inputs')

if __name__=='__main__':unittest.main()
