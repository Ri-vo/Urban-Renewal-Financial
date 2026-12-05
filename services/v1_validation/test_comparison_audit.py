from copy import deepcopy
import unittest
from .comparison_audit import audit_comparison
from .oracle import CASES


class IndependentDeltaTests(unittest.TestCase):
    def test_actual_comparison_matches_separately_derived_ledger(self):
        r=audit_comparison()
        self.assertEqual(r['passed'],r['total'])
        self.assertGreater(r['total'],900)
        self.assertEqual(r['legal_ground_truth_count'],0)
        self.assertIsNone(r['legal_false_pass_rate'])

    def test_incorrect_comparison_delta_is_detected_in_every_financial_case(self):
        from services.x1_consumer.comparison import compare
        def wrong(a,b):
            r=deepcopy(compare(a,b))
            if r['metrics'] and r['metrics']['scoped_margin_after_finance']['delta'] is not None:
                r['metrics']['scoped_margin_after_finance']['delta']+=1
            return r
        r=audit_comparison(compare_fn=wrong)
        failed=[c for c in r['checks'] if not c['passed']]
        self.assertEqual(len(failed),len(CASES)+1)
        self.assertEqual({c['field'] for c in failed},{'metrics.scoped_margin_after_finance.delta','scoped_margin_delta'})
