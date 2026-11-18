import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from domain.screening.r2_engine import evaluate, from_payload
from audit_sources import reconcile_bcr
from run import replay


class RealCaseTests(unittest.TestCase):
    def test_real_case_bcr_and_far_remain_unjudged(self):
        for result in replay():
            self.assertEqual(result["outcome"], "needs_expert")
            self.assertEqual(result["freshness"], "unverified")
            self.assertIsNone(result["threshold"])
            self.assertIsNone(result["observed_value"])
            self.assertIn("rule_not_activated", result["reasons"])
            self.assertIn("mixed_or_unverified_zoning", result["reasons"])

    def test_gocheok_total_gfa_never_substitutes_far(self):
        fixtures = json.loads((ROOT.parents[1] / "services/screening_adapter/fixtures/gocheok4.json").read_text(encoding="utf-8"))
        rule, data = from_payload(fixtures[1])
        self.assertIsNone(data.areas["far_counted_gfa_m2"].value)
        self.assertIn("invalid_area:far_counted_gfa_m2", evaluate(rule, data).reasons)

    def test_2014_limit_cannot_unlock_current_case(self):
        fixtures = json.loads((ROOT.parents[1] / "services/screening_adapter/fixtures/gocheok4.json").read_text(encoding="utf-8"))
        for case, threshold in zip(fixtures, ("30", "270")):
            rule, data = from_payload(case)
            result = evaluate(replace(rule, threshold_percent=threshold, plan_version="2014-87"), data)
            self.assertEqual(result.outcome, "unknown")
            self.assertEqual(result.freshness, "stale")
            self.assertIsNone(result.threshold)

    def test_observed_bcr_rounding_is_not_legal_pass(self):
        result = reconcile_bcr("33672.80", "6820.3287", "20.25")
        self.assertTrue(result["rounding_consistent"])
        self.assertEqual(result["rounded_percent"], "20.25")
        self.assertEqual(result["legal_outcome"], "unknown")
        self.assertFalse(reconcile_bcr("33672.80", "6820.3287", "20.26")["rounding_consistent"])

    def test_replay_has_evidence_for_both_official_formats(self):
        for result in replay():
            self.assertEqual({e["evidence_id"] for e in result["source_trace"]},
                             {"guro_notice_attachment_1", "guro_gazette_attachment_2"})
            for e in result["source_trace"]:
                self.assertEqual(len(e["sha256"]), 64)
                self.assertTrue(e["locator"])


if __name__ == "__main__":
    unittest.main()
