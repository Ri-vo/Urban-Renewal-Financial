from copy import deepcopy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from c1_finance_bridge import run, c1
from run_integration import C1, load, controls, cases


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = load(C1/'fixtures/synthetic_a.json')
        self.plan, self.scenario = self.fixture['plan'], self.fixture['scenario']
        self.funding, self.config, self.expected = controls(self.plan, self.scenario)

    def execute(self):
        return run(self.plan, self.scenario, self.funding, self.config, self.expected)

    def test_actual_C1_AB_independent_expected_cash_and_conservation(self):
        results = cases()
        for name, revenue, cost, first, last in [
            ('synthetic_a', 70000000000, 58000000000, -22000000000, 12000000000),
            ('synthetic_b', 76000000000, 61800000000, -23300000000, 14200000000)]:
            r = results[name]
            self.assertEqual(r['valuation']['sales_revenue_krw'], revenue)
            self.assertEqual(r['valuation']['construction_cost_krw'], cost)
            self.assertEqual(r['cashflow']['periods'][0]['closing_cash'], first)
            self.assertEqual(r['cashflow']['closing_cash'], last)
            self.assertEqual(sum(p['sale_receipts'] for p in r['cashflow']['periods']), revenue)
            self.assertEqual(sum(p['project_payments'] for p in r['cashflow']['periods']), cost)

    def test_underground_changes_cost_only(self):
        before = self.execute()
        self.plan['areas']['below_grade_gfa_m2'] = '9000'
        after = self.execute()
        self.assertEqual(before['valuation']['sales_revenue_krw'], after['valuation']['sales_revenue_krw'])
        self.assertEqual(after['valuation']['construction_cost_krw'] - before['valuation']['construction_cost_krw'], 2000000000)

    def test_missing_actual_dependencies_remain_null(self):
        r = cases()['gocheok_actual_unknown']
        self.assertEqual(r['valuation']['sales_revenue_krw'], 584993500000)
        self.assertIsNone(r['valuation']['construction_cost_krw'])
        self.assertEqual(r['status'], 'blocked_missing_inputs')
        self.assertIsNone(r['cashflow'])

    def test_missing_fees_and_opening_debt_never_zero(self):
        del self.funding['schedule'][0]['fees_paid']
        self.funding['opening_debt'] = {'value': None, 'status': 'unknown'}
        r = self.execute()
        self.assertEqual(r['status'], 'blocked_missing_inputs')
        self.assertIn('opening_debt', r['cashflow']['missing_inputs'])
        self.assertIn('2026-11.fees_paid', r['cashflow']['missing_inputs'])

    def test_stale_identity_source_scenario_and_bool_version(self):
        for key, value in [('plan_version', 2), ('source_version', 'old'),
                           ('scenario_id', 'old'), ('scenario_version', True), ('site_id', 'other')]:
            with self.subTest(key=key):
                expected = dict(self.expected, **{key: value})
                r = run(self.plan, self.scenario, self.funding, self.config, expected)
                self.assertEqual(r['status'], 'stale')
                self.assertIsNone(r['cashflow'])

    def test_C1_rejects_row_counts_and_mixed_sources(self):
        self.scenario['price_rows'][0]['units'] = 101
        with self.assertRaises(c1.ContractError): self.execute()
        self.scenario['price_rows'][0]['units'] = 100
        self.plan['products'][0]['source_version'] = 'other'
        with self.assertRaises(c1.ContractError): self.execute()

    def test_ledger_rejects_period_gaps_and_derived_flow_override(self):
        self.scenario['periods'][1] = self.funding['schedule'][1]['month'] = '2027-01'
        with self.assertRaisesRegex(ValueError, 'contiguous'): self.execute()
        self.setUp()
        self.funding['schedule'][0]['sale_receipts'] = {'value': 0}
        with self.assertRaisesRegex(ValueError, 'override'): self.execute()

    def test_snapshot_immutable_and_all_financing_changes_hashed(self):
        original = deepcopy(self.fixture)
        a = self.execute()
        self.funding['schedule'][0]['fees_paid']['value'] = 1
        b = self.execute()
        self.assertEqual(self.fixture, original)
        self.assertNotEqual(a['run_input_hash'], b['run_input_hash'])
        self.assertEqual(a['quantity_snapshot_hash'], b['quantity_snapshot_hash'])
        self.assertEqual(a['cashflow']['closing_cash'] - b['cashflow']['closing_cash'], 1)

    def test_explicit_document_cost_requires_evidence_and_vat(self):
        self.config.update(construction_pricing='explicit_document_total',
            construction_total={'value': 317569000000, 'status': 'observed', 'source_ref': 'S16:construction-only-VAT-excluded'})
        r = self.execute()
        self.assertEqual(r['valuation']['construction_cost_krw'], 317569000000)
        del self.config['construction_total']['source_ref']
        with self.assertRaisesRegex(ValueError, 'evidence'): self.execute()


if __name__ == '__main__': unittest.main()
