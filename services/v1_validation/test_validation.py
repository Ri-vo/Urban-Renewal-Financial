from copy import deepcopy
from fractions import Fraction as F
import unittest

from domain.finance import dev1_model
from services.x1_consumer.finance_input import convert_legacy_request

from .oracle import expected, CASES
from .run import audit


class V1Tests(unittest.TestCase):
    def test_baseline_hand_ledger_and_two_independent_perturbations(self):
        base=expected('base')
        self.assertEqual(base['economics']['revenue'],1350)
        self.assertEqual([r['closing_cash'] for r in base['periods']],[27,169,192])
        self.assertEqual(base['economics']['project_profit'],562)
        self.assertEqual(expected('sale_minus_10pct')['closing_cash'],92)
        adverse=expected('construction_plus_50pct')
        self.assertEqual(adverse['closing_cash'],-98)
        self.assertEqual(adverse['maximum_cash_deficit'],118)
        self.assertEqual(adverse['periods'][1]['closing_cash'],-49)
        self.assertEqual([r['payments'] for r in adverse['periods']],[635,218,217])

    def test_interest_and_receipt_timing_have_independent_expected_values(self):
        high=expected('interest_double')
        self.assertEqual([r['interest_paid'] for r in high['periods']],[0,6,4])
        self.assertEqual(high['economics']['project_profit'],557)
        self.assertEqual(high['closing_cash'],187)
        delayed=expected('receipts_delayed')
        self.assertEqual([r['closing_cash'] for r in delayed['periods']],[-83,-271,192])
        self.assertEqual(delayed['maximum_cash_deficit'],271)
        self.assertEqual(delayed['economics'],expected('base')['economics'])
        self.assertEqual(expected('zero_interest')['economics']['finance_cost'],3)

    def test_real_implementations_match_independent_controls_without_legal_promotion(self):
        report=audit()
        self.assertEqual(report['passed'],report['total'])
        self.assertGreater(report['total'],170)
        self.assertIsNone(report['legal_false_pass_rate'])
        self.assertEqual(report['legal_ground_truth_count'],0)
        self.assertFalse(report['separate_human_review_completed'])

    def test_packaged_dev1_matches_v1_independent_controls(self):
        # DEV1 2.0 removes legacy non-general-sale revenues/costs and detailed debt/equity schedules.
        for name in CASES:
            request = convert_legacy_request(deepcopy(__import__('json').loads(
                (__import__('pathlib').Path(__file__).resolve().parents[2] / 'services/x1_consumer/fixtures/synthetic_financed.json').read_text(encoding='utf-8'))))
            from .oracle import case_terms
            price, rate = CASES[name]
            terms = case_terms(name)
            wanted = expected(name)
            request['scenario']['price_rows'][0]['price_krw'] = int(price)
            request['scenario']['construction_rate_krw_m2'] = rate
            request['scenario']['scenario_id'] = 'V1-' + name
            request['finance']['loan']['annual_rate_bps']['value'] = terms['annual_bps']
            request['scenario']['receipt_weights'] = list(terms['receipt_weights'])
            for row, period in zip(request['finance']['schedule'], wanted['periods']):
                row['interest_paid']['value'] = int(period['interest_paid'])
            result = dev1_model.calculate(request, dev1_model.binding(request))
            self.assertEqual(result['status'], 'calculated')
            rev = wanted['economics']['revenue'] - 350
            cost = wanted['economics']['cost_before_finance'] - 200
            fin = wanted['economics']['finance_cost']
            self.assertEqual(result['economics']['revenue'], rev)
            self.assertEqual(result['economics']['cost_before_finance'], cost)
            self.assertEqual(result['economics']['finance_cost'], fin)
            self.assertEqual(result['economics']['scoped_margin_after_finance'], rev - cost - fin)
            self.assertEqual(result['closing_cash'], 10 + rev - cost - fin)

    def test_legacy_opening_balance_rate_reports_dependency_without_zeroing(self):
        legacy = convert_legacy_request(deepcopy(__import__('json').loads(
            (__import__('pathlib').Path(__file__).resolve().parents[2] / 'urban-renewal-data/fixtures/dev1/synthetic_financed.json').read_text(encoding='utf-8'))))
        result = dev1_model.calculate(legacy, dev1_model.binding(legacy))
        self.assertEqual(result['status'], 'blocked_missing_inputs')
        self.assertEqual(result['reason'], 'financing_cost_requires_debt_schedule')
        self.assertEqual(result['financing_cost_dependency'], 'opening_balance_rate_requires_removed_debt_schedule')
        self.assertIsNone(result['economics'])
        self.assertEqual(result['scoped_metrics']['pre_financing_max_cash_shortfall'], 190)

    def test_deliberate_financial_miscalculation_is_detected(self):
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'urban-renewal-data/scripts'))
        import dev1_model as legacy_dev1
        def wrong(request, binding):
            result = deepcopy(legacy_dev1.calculate(request, binding))
            if 'closing_cash' in result:
                result['closing_cash'] += 1
            return result
        report = audit(calculate_fn=wrong)
        failures = [r for r in report['checks'] if not r['passed']]
        self.assertEqual(len(failures), len(CASES) + 1)
        self.assertTrue(all(r['field'] == 'closing_cash' for r in failures))

    def test_explicit_zero_revenue_and_construction_are_not_missing(self):
        sale=expected('zero_sale')
        self.assertEqual(sale['economics']['project_profit'],-438)
        self.assertEqual([r['closing_cash'] for r in sale['periods']],[-73,-231,-808])
        self.assertEqual(sale['maximum_cash_deficit'],808)
        cost=expected('zero_construction')
        self.assertEqual(cost['economics']['project_profit'],1142)
        self.assertEqual(cost['closing_cash'],772)
        large=expected('large_sale')
        self.assertEqual(large['economics']['project_profit'],99999999999562)
        self.assertEqual(large['closing_cash'],99999999999192)
