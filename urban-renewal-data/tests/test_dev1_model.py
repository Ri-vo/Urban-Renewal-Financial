from copy import deepcopy
import csv
from decimal import localcontext
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from dev1_model import MODEL, CONTRACT, FLOWS, calculate, binding, ContractError
from dev1_reference import reference


class DEV1Tests(unittest.TestCase):
    def setUp(self):
        self.request = json.loads((ROOT/'fixtures/dev1/synthetic_financed.json').read_text())

    def run_model(self):
        return calculate(self.request, binding(self.request))

    def ev(self, value, unit='KRW'):
        return dict(value=value, unit=unit, status='assumed', note='explicit test assumption', as_of='2026-11-05')

    def assert_reference(self):
        actual, expected = self.run_model(), reference(self.request)
        self.assertEqual(actual['status'], 'calculated')
        for row, ref in zip(actual['periods'], expected['periods']):
            self.assertEqual({k: row[k] for k in ref}, ref)
        for key, refkey in [('revenue', 'revenue'), ('cost_before_finance', 'cost'),
                            ('finance_cost', 'finance_cost'), ('project_profit', 'profit')]:
            self.assertEqual(actual['economics'][key], expected[refkey])
        return actual

    def test_independent_table_and_fraction_benchmark(self):
        r = self.assert_reference()
        with (ROOT/'fixtures/dev1/reference_monthly.csv').open() as handle:
            for actual, expected in zip(r['periods'], csv.DictReader(handle)):
                for key, value in expected.items():
                    self.assertEqual(actual[key], value if key == 'month' else int(value))
        self.assertEqual(r['economics']['project_profit'], 562)
        self.assertEqual(r['closing_cash'], 192)
        self.assertEqual(r['closing_debt'], 0)
        self.assertEqual(r['economics']['revenue'], 1350)
        self.assertEqual(sum(x['receipts'] for x in r['periods']), 1270)

    def test_independent_grid_interest_prices_cost_and_allocations(self):
        for rate in (0, 600, 1200, 1800):
            for price in (1, 10, 13):
                for cost_rate in ('0.0199', '0.02'):
                    with self.subTest(rate=rate, price=price, cost_rate=cost_rate):
                        self.request['finance']['loan']['annual_rate_bps']['value'] = rate
                        self.request['scenario']['price_rows'][0]['price_krw'] = price
                        self.request['scenario']['construction_rate_krw_m2'] = cost_rate
                        self.assert_reference()

    def test_reconciliation_cash_debt_equity_conservation(self):
        r = self.run_model()
        for line in r['lines']:
            self.assertEqual(sum(line['allocations']), line['cash_total'])
            self.assertTrue(all(n >= 0 for n in line['allocations']))
        for row in r['periods']:
            self.assertEqual(row['closing_cash'], row['opening_cash'] + row['project_cf'] + row['financing_cf'] + row['equity_cf'])
            self.assertEqual(row['closing_debt'], row['opening_debt'] + row['debt_draw'] - row['principal_repayment'])
            self.assertEqual(row['investor_cf'], -row['equity_cf'])
        self.assertEqual(sum(x['project_cf'] for x in r['periods']), 490)
        self.assertEqual(sum(x['investor_cf'] for x in r['periods']), 300)

    def test_missing_inputs_never_zero(self):
        for location, key in [('finance', 'opening_debt'), ('loan', 'limit'), ('costs', 'tax'), ('row', 'fees_paid')]:
            with self.subTest(location=location):
                self.setUp()
                target = dict(finance=self.request['finance'], loan=self.request['finance']['loan'],
                              costs=self.request['budget']['costs'], row=self.request['finance']['schedule'][0])[location]
                target[key] = None
                r = self.run_model()
                self.assertEqual(r['status'], 'blocked_missing_inputs')
                self.assertIsNone(r['economics'])
                self.assertIsNone(r['periods'])
        self.setUp()
        self.request['finance']['opening_cash'] = self.ev(None)
        self.assertEqual(self.run_model()['status'], 'blocked_missing_inputs')

    def test_unknown_and_missing_price_or_weight(self):
        for key in ('commercial_price_krw_m2', 'construction_rate_krw_m2', 'price_rows', 'receipt_weights'):
            self.setUp()
            self.request['scenario'][key] = None
            self.assertEqual(self.run_model()['status'], 'blocked_missing_inputs')
        self.setUp()
        self.request['budget']['costs']['tax']['cash_total'] = dict(self.ev(None), status='unknown')
        self.assertEqual(self.run_model()['status'], 'blocked_missing_inputs')
        self.setUp()
        self.request['scenario']['receipt_weights'][0] = None
        self.assertEqual(self.run_model()['status'], 'blocked_missing_inputs')

    def test_invalid_values_units_and_evidence(self):
        for value in (True, -1, 1.5, '1'):
            self.setUp()
            self.request['finance']['opening_debt']['value'] = value
            with self.assertRaises(ContractError): self.run_model()
        for key, val in [('unit', '억원'), ('status', 'estimated'), ('as_of', '2026-02-30'), ('note', '')]:
            self.setUp()
            self.request['finance']['opening_debt'][key] = val
            with self.assertRaises(ContractError): self.run_model()
        self.setUp()
        self.request['finance']['opening_debt'].update(status='unknown', value=0)
        with self.assertRaisesRegex(ContractError, 'unknown_must_be_null'): self.run_model()

    def test_versions_hashes_identity_and_stale_acceptance(self):
        original = deepcopy(self.request)
        expected = binding(self.request)
        self.run_model()
        self.assertEqual(self.request, original)
        changes = [lambda r: r['finance']['schedule'][0]['fees_paid'].update(value=4),
                   lambda r: r['plan'].update(source_version='new'),
                   lambda r: r['scenario'].update(version=2),
                   lambda r: r['budget'].update(scope_note='new assumption')]
        for change in changes:
            self.request = deepcopy(original)
            change(self.request)
            self.assertEqual(calculate(self.request, expected)['status'], 'stale')
        self.request = deepcopy(original)
        expected['plan_version'] = True
        self.assertEqual(calculate(self.request, expected)['status'], 'stale')
        for field in ('model_version', 'contract_version'):
            self.setUp()
            self.request[field] = 'unsupported'
            with self.assertRaisesRegex(ContractError, 'unsupported'): self.run_model()

    def test_invalid_dates_gaps_and_schedule_boundaries(self):
        self.request['finance']['opening_balance_date'] = '2026-10-31'
        with self.assertRaisesRegex(ContractError, 'opening_balances'): self.run_model()
        self.setUp()
        for bad in ('0000-01', '2026-1', '2026-13', '2026-02-30'):
            self.setUp()
            self.request['finance']['loan']['maturity'] = bad
            with self.assertRaises(ContractError): self.run_model()
        self.setUp()
        self.request['scenario']['periods'][2] = '2027-02'
        with self.assertRaisesRegex(ContractError, 'contiguous'): self.run_model()
        self.setUp()
        self.request['finance']['schedule'].pop()
        with self.assertRaisesRegex(ContractError, 'schedule'): self.run_model()
        self.setUp()
        self.request['finance']['loan']['available_from'] = '2026-12'
        with self.assertRaisesRegex(ContractError, 'outside_loan_window'): self.run_model()
        self.setUp()
        self.request['finance']['loan']['maturity'] = '2026-12'
        self.assertTrue(self.run_model()['periods'][1]['maturity_unpaid'])

    def test_zero_debt_and_insufficient_financing(self):
        f = self.request['finance']
        f['loan']['limit']['value'] = f['loan']['annual_rate_bps']['value'] = 0
        for row in f['schedule']:
            row['debt_draw']['value'] = row['principal_repayment']['value'] = 0
        r = self.run_model()
        self.assertEqual(r['closing_debt'], 0)
        self.assertEqual(sum(p['interest_paid'] for p in r['periods']), 0)
        self.assertFalse(r['financing_sufficient'])
        self.assertEqual(r['periods'][0]['cash_deficit'], 273)

    def test_limits_repayment_and_nonrevolving_capacity(self):
        self.request['finance']['loan']['limit']['value'] = 299
        with self.assertRaisesRegex(ContractError, 'limit'): self.run_model()
        self.setUp()
        self.request['finance']['schedule'][0]['principal_repayment']['value'] = 301
        with self.assertRaisesRegex(ContractError, 'repayment'): self.run_model()
        self.setUp()
        f = self.request['finance']
        f['loan']['limit']['value'] = 300
        f['schedule'][2]['debt_draw']['value'] = 100
        with self.assertRaisesRegex(ContractError, 'limit'): self.run_model()
        f['loan']['revolving'] = True
        self.assertEqual(self.run_model()['closing_debt'], 100)

    def test_explicit_interest_and_no_override(self):
        self.request['finance']['schedule'][0]['interest_paid'] = self.ev(1)
        with self.assertRaisesRegex(ContractError, 'overridden'): self.run_model()
        self.request['finance']['loan']['interest_mode'] = 'explicit_schedule'
        for row, interest in zip(self.request['finance']['schedule'], (1, 4, 2)):
            row['interest_paid'] = self.ev(interest)
        self.assertEqual(self.run_model()['economics']['finance_cost'], 10)

    def test_partial_profit_and_provenance_preserved(self):
        self.request['budget']['coverage'] = 'partial'
        r = self.run_model()
        self.assertIsNone(r['economics']['project_profit'])
        self.assertEqual(r['economics']['scoped_margin_after_finance'], 562)
        self.assertEqual(r['input_snapshot'], self.request)
        r['input_snapshot']['finance']['opening_cash']['value'] = 0
        self.assertEqual(self.request['finance']['opening_cash']['value'], 10)

    def test_explicit_category_coverage_and_unsupported_fields(self):
        del self.request['budget']['costs']['tax']
        with self.assertRaises(ContractError): self.run_model()
        self.setUp()
        self.request['finance']['loan']['tranches'] = []
        with self.assertRaises(ContractError): self.run_model()
        self.setUp()
        self.request['finance']['schedule'][0] = 'malformed row'
        with self.assertRaisesRegex(ContractError, 'schedule'): self.run_model()

    def test_bad_allocation_and_opening_mirror(self):
        for weights in (['0.5', '0.5'], ['0.5', '0.5', '0.5'], ['-1', '1', '1'], ['NaN', '0', '1']):
            self.setUp()
            self.request['budget']['revenues']['member']['weights'] = weights
            with self.assertRaises(ValueError): self.run_model()
        self.setUp()
        self.request['finance']['opening_cash']['value'] = 11
        with self.assertRaisesRegex(ContractError, 'opening_cash_mismatch'): self.run_model()

    def test_one_month_horizon_half_won_interest_and_maturity(self):
        s, f = self.request['scenario'], self.request['finance']
        s['periods'], s['receipt_weights'], s['payment_weights'] = ['2026-11'], ['1'], ['1']
        for group in ('revenues', 'costs'):
            for stream in self.request['budget'][group].values(): stream['weights'] = ['1']
        f['schedule'] = f['schedule'][:1]
        f['loan']['maturity'] = '2026-11'
        f['opening_debt']['value'] = 50
        row = self.run_model()['periods'][0]
        self.assertEqual(row['interest_paid'], 1)  # 50 * 12% / 12 = 0.5, half-up
        self.assertEqual(row['closing_debt'], 350)
        self.assertTrue(row['maturity_unpaid'])

    def test_environment_decimal_precision_independence(self):
        expected = self.run_model()
        with localcontext() as ctx:
            ctx.prec = 3
            self.assertEqual(self.run_model(), expected)


if __name__ == '__main__':
    unittest.main()
