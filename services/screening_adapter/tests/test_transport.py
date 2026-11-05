import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from jsonschema import Draft202012Validator, ValidationError

from services.screening_adapter.service import ScreeningService
from services.screening_adapter.transport import evaluate_request

ROOT = Path(__file__).resolve().parents[1]


class TransportTests(unittest.TestCase):
    def setUp(self):
        case = json.loads((ROOT / "fixtures/synthetic.json").read_text(encoding="utf-8"))
        self.body = {"input": case["input"], "rule_id": "SC-03"}
        self.service = ScreeningService(synthetic_rules=[case["rule"]])
        self.validator = Draft202012Validator(json.loads((ROOT / "schema.json").read_text(encoding="utf-8")))

    def wire(self, result):
        result = json.loads(json.dumps(result))
        self.validator.validate(result)
        return result

    def assert_code(self, body, code):
        service = Mock()
        with self.assertRaisesRegex(ValueError, "^" + code + "$"):
            evaluate_request(body, service)
        service.evaluate.assert_not_called()

    def test_domain_response_returned_unchanged_and_guards_forwarded(self):
        sentinel = object()
        service = Mock()
        service.evaluate.return_value = sentinel
        body = {**self.body, "expected_site_version": "site-1", "expected_plan_version": "plan-1"}
        self.assertIs(evaluate_request(body, service), sentinel)
        service.evaluate.assert_called_once_with(body["input"], "SC-03", expected_site_version="site-1", expected_plan_version="plan-1")

    def test_missing_and_non_object_request(self):
        for body in (None, [], "secret-input", {}, {"input": {}}, {"rule_id": "SC-03"}):
            self.assert_code(body, "invalid_screening_request")

    def test_rule_activation_previous_and_extra_rejected(self):
        for key in ("rule", "activation", "synthetic_rules", "previous", "unexpected"):
            self.assert_code({**self.body, key: "secret"}, "unsupported_request_fields")
        for key in ("rule", "activation", "unexpected"):
            self.assert_code({**self.body, "input": {**self.body["input"], key: "secret"}}, "unsupported_input_fields")

    def test_bad_input_and_rule_types(self):
        for value in (None, [], 0, "input"):
            self.assert_code({**self.body, "input": value}, "invalid_screening_input")
        for value in (None, True, 3, [], {}, "", "  "):
            self.assert_code({**self.body, "rule_id": value}, "invalid_rule_id")

    def test_explicit_null_and_bad_versions_rejected(self):
        for key in ("expected_site_version", "expected_plan_version"):
            for value in (None, True, 1, [], {}, "", "  "):
                self.assert_code({**self.body, key: value}, "invalid_expected_version")
        for key in ("site_version", "plan_version"):
            for value in (None, False, 0, "", "  "):
                self.assert_code({**self.body, "input": {**self.body["input"], key: value}}, "invalid_input_version")

    def test_synthetic_pass_fail_and_stale_wire_schema(self):
        passed = self.wire(evaluate_request(self.body, self.service))
        self.assertEqual(passed["outcome"], "precheck_pass")
        self.body["input"]["areas"]["building_footprint_m2"]["value"] = "300.01"
        self.assertEqual(self.wire(evaluate_request(self.body, self.service))["outcome"], "precheck_fail")
        stale = self.wire(evaluate_request({**self.body, "expected_plan_version": "plan-2"}, self.service))
        self.assertEqual(stale["state"], "stale")
        self.assertIsNone(stale["result"]["observed_value"])

    def test_unknown_conditional_expert_and_error_wire_schema(self):
        for status, expected in (("conditional", "conditional"), ("approved", "needs_expert")):
            body = copy.deepcopy(self.body)
            body["input"]["exceptions_status"] = status
            self.assertEqual(self.wire(evaluate_request(body, self.service))["state"], expected)
        unknown = self.wire(evaluate_request(self.body, ScreeningService()))
        self.assertEqual(unknown["state"], "unknown")
        self.assertIsNone(unknown["result"])
        with patch("services.screening_adapter.service.evaluate", side_effect=RuntimeError("private detail")):
            error = self.wire(evaluate_request(self.body, self.service))
            self.assertEqual(error["state"], "error")
            self.assertNotIn("private detail", json.dumps(error))

    def test_real_held_outputs_provenance_retained_on_wire(self):
        for case in json.loads((ROOT / "fixtures/gocheok4.json").read_text(encoding="utf-8")):
            response = self.wire(evaluate_request({"input": case["input"], "rule_id": case["rule"]["rule_id"]}, ScreeningService()))
            self.assertEqual(response["state"], "needs_expert")
            self.assertEqual(response["rule_scope"]["active_real_rules"], 0)
            self.assertTrue(response["hold"]["active"])
            self.assertIsNone(response["result"]["threshold"])
            self.assertEqual(len(response["result"]["source_trace"]), 2)
            self.assertEqual(response["binding"]["snapshot_digest"], response["result"]["snapshot_digest"])

    def test_schema_rejects_hold_release_and_missing_binding_trace(self):
        response = self.wire(evaluate_request(self.body, self.service))
        variants = []
        released = copy.deepcopy(response); released["hold"]["active"] = False; variants.append(released)
        active = copy.deepcopy(response); active["rule_scope"]["active_real_rules"] = 1; variants.append(active)
        missing = copy.deepcopy(response); missing["binding"] = None; variants.append(missing)
        trace = copy.deepcopy(response); del trace["result"]["source_trace"][0]["locator"]; variants.append(trace)
        for variant in variants:
            with self.assertRaises(ValidationError):
                self.validator.validate(variant)

    def test_schema_rejects_stale_numeric_reuse_and_unknown_pass_mismatch(self):
        response = self.wire(evaluate_request({**self.body, "expected_plan_version": "changed"}, self.service))
        response["result"]["observed_value"] = "29.99"
        with self.assertRaises(ValidationError):
            self.validator.validate(response)
        response = self.wire(evaluate_request(self.body, self.service))
        response["state"] = response["outcome"] = "unknown"
        with self.assertRaises(ValidationError):
            self.validator.validate(response)
