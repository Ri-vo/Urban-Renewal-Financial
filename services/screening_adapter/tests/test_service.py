import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from services.screening_adapter import ScreeningService
from services.screening_adapter.historical_r2 import R2_PATH, historical_r2_bytes

ROOT = Path(__file__).resolve().parents[1]


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "fixtures/synthetic.json").read_text(encoding="utf-8"))
        self.rule = self.case["rule"]
        self.data = self.case["input"]
        self.service = ScreeningService(synthetic_rules=[self.rule])

    def run_case(self, **kwargs):
        return self.service.evaluate(self.data, "SC-03", **kwargs)

    def test_normal_boundary_exceed_independent_expectations(self):
        # 1000m2 site, 30% limit: <=300 passes; 300.0001 exceeds.
        for footprint, expected in (("299.9", "precheck_pass"), ("300", "precheck_pass"),
                                    ("300.0001", "precheck_fail")):
            with self.subTest(footprint=footprint):
                self.data["areas"]["building_footprint_m2"]["value"] = footprint
                result = self.run_case()
                self.assertEqual(result["outcome"], expected)
                self.assertTrue(result["hold"]["active"])

    def test_real_rules_zero_and_both_needs_expert(self):
        service = ScreeningService()
        for case in json.loads((ROOT / "fixtures/gocheok4.json").read_text(encoding="utf-8")):
            result = service.evaluate(case["input"], case["rule"]["rule_id"])
            self.assertEqual(service.active_real_rule_count, 0)
            self.assertEqual(result["outcome"], "needs_expert")
            self.assertIsNone(result["result"]["observed_value"])
            self.assertIsNone(result["result"]["threshold"])
            self.assertIn("rule_not_activated", result["result"]["reasons"])
            self.assertEqual(len(result["result"]["source_trace"]), 2)

    def test_missing_null_not_zero(self):
        self.data["areas"]["building_footprint_m2"]["value"] = None
        result = self.run_case()
        self.assertEqual(result["outcome"], "unknown")
        self.assertIsNone(result["result"]["observed_value"])

    def test_special_and_conditional(self):
        for status, expected in (("approved", "needs_expert"), ("conditional", "conditional")):
            self.data["exceptions_status"] = status
            result = self.run_case()
            self.assertEqual(result["outcome"], expected)
            self.assertIsNone(result["result"]["threshold"])

    def test_mixed_zone(self):
        self.data["zoning"].append("second-zone")
        self.assertEqual(self.run_case()["outcome"], "needs_expert")

    def test_expired_rule_review_horizon(self):
        self.data["review_as_of"] = "2026-11-06"
        result = self.run_case()
        self.assertEqual((result["state"], result["outcome"]), ("stale", "unknown"))
        self.assertIsNone(result["result"]["threshold"])

    def test_changed_plan_and_expected_version(self):
        for kwargs in ({"expected_plan_version": "plan-2"}, {"expected_site_version": "site-2"}):
            result = self.run_case(**kwargs)
            self.assertEqual(result["state"], "stale")
            self.assertIsNone(result["result"]["observed_value"])

    def test_late_same_version_value_change(self):
        previous = self.run_case()
        self.data["areas"]["building_footprint_m2"]["value"] = "400"
        result = self.service.accept(previous, self.data, "SC-03")
        self.assertEqual(result["state"], "stale")
        self.assertIsNone(result["result"]["observed_value"])
        self.assertEqual(self.run_case()["outcome"], "precheck_fail")

    def test_late_evidence_change(self):
        previous = self.run_case()
        self.data["evidence"][0]["sha256"] = "b" * 64
        self.assertEqual(self.service.accept(previous, self.data, "SC-03")["state"], "stale")

    def test_rule_version_changes_invalidate_response(self):
        previous = self.run_case()
        self.rule["rule_version"] = "fixture-2"
        service = ScreeningService(synthetic_rules=[self.rule])
        self.assertEqual(service.accept(previous, self.data, "SC-03")["state"], "stale")

    def test_provenance_and_binding_retained(self):
        manifest = json.loads((ROOT / "PROVENANCE.json").read_text(encoding="utf-8"))
        for entry in manifest["files"]:
            source = historical_r2_bytes() if entry["upstream_path"] == R2_PATH else (ROOT / entry["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(source).hexdigest(), entry["sha256"])
        result = self.run_case()
        self.assertEqual(result["binding"]["plan_version"], "plan-1")
        self.assertEqual(result["result"]["jurisdiction_code"], "11530")
        self.assertEqual(result["rule_scope"]["effective_from"], "2026-11-01")
        self.assertEqual(result["result"]["source_trace"][0]["sha256"], "a" * 64)
        self.assertEqual(result["result"]["legal_evidence_ids"], tuple(self.rule["legal_evidence_ids"]))

    def test_no_caller_rule_activation(self):
        self.data["rule"] = {"activation": "reviewed"}
        self.assertEqual(self.run_case()["state"], "error")
        for rule in ({**self.rule, "activation": "reviewed"}, {**self.rule, "site_id": "real-site"}):
            with self.assertRaises(ValueError):
                ScreeningService(synthetic_rules=[rule])

    def test_bad_shape_safe_error_and_no_old_result(self):
        for value in (None, {}, {**self.data, "areas": None}, {**self.data, "parcel_ids": "parcel"},
                      {**self.data, "evidence": [{"evidence_id": None}]}):
            result = self.service.evaluate(value, "SC-03")
            self.assertIn(result["state"], ("error", "unknown"))
            self.assertIsNone(result["result"])

    def test_engine_error_safe(self):
        with patch("services.screening_adapter.service.evaluate", side_effect=RuntimeError("private detail")):
            result = self.run_case()
            self.assertEqual(result["state"], "error")
            self.assertNotIn("private detail", json.dumps(result))
            self.assertIsNone(result["result"])

    def test_unknown_scope(self):
        self.assertEqual(ScreeningService().evaluate(self.data, "SC-03")["errors"], ["unsupported_scope"])

    def test_response_values_not_trusted(self):
        previous = self.run_case()
        previous["result"]["observed_value"] = "FAKE"
        result = self.service.accept(previous, self.data, "SC-03")
        self.assertNotEqual(result["result"]["observed_value"], "FAKE")

    def test_mutating_constructor_rules_does_not_activate(self):
        self.rule["activation"] = "reviewed"
        self.assertEqual(self.run_case()["outcome"], "precheck_pass")
        self.assertEqual(self.service.active_real_rule_count, 0)


if __name__ == "__main__":
    unittest.main()
