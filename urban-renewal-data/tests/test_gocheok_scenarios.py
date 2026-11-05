import copy
import json
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from build_gocheok_scenarios import build, split_exact

class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        read=lambda p:json.loads((ROOT/p).read_text(encoding='utf-8'))
        cls.a=read('scenarios/gocheok4_sensitivity_assumptions.json')
        cls.d=read('data/gocheok4_dataset.json')
        cls.g=read('data/refinancing_guidelines_202509.json')

    def test_rate_shock_increases_interest(self):
        base=build(self.a,self.a['cases'][0],self.d,self.g)[2]
        shock=build(self.a,self.a['cases'][1],self.d,self.g)[2]
        self.assertGreater(shock['total_interest_krw'],base['total_interest_krw'])

    def test_delay_preserves_receipts_and_increases_peak(self):
        base=build(self.a,self.a['cases'][0],self.d,self.g)[2]
        delay=build(self.a,self.a['cases'][3],self.d,self.g)[2]
        self.assertEqual(base['sale_receipts_krw'],delay['sale_receipts_krw'])
        self.assertGreater(delay['peak_debt_krw'],base['peak_debt_krw'])

    def test_low_facility_exposes_unfunded_shortfall(self):
        g=copy.deepcopy(self.g)
        g['reported_project_pf']['facility_krw']=1
        _,result,summary=build(self.a,self.a['cases'][0],self.d,g)
        self.assertGreater(summary['unfunded_month_end_shortfall_krw'],0)
        self.assertTrue(all(p['closing_debt']<=1 for p in result['periods']))

    def test_delay_outside_horizon_is_not_silently_lost(self):
        case=dict(self.a['cases'][0],all_receipts_delay_months=24)
        with self.assertRaises(ValueError):build(self.a,case,self.d,self.g)

    def test_distribution_preserves_integer_budget(self):
        parts=split_exact(317569000000,39)
        self.assertEqual(sum(parts),317569000000)
        self.assertLessEqual(max(parts)-min(parts),1)

if __name__=='__main__':unittest.main()
