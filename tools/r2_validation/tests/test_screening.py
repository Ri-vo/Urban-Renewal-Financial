import json
import sys
import unittest
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from domain.screening.r2_engine import Area, evaluate, from_payload, invalidate
from helpers import baseline


class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.rule, self.data = baseline()

    def result(self, rule=None, data=None):
        return evaluate(rule or self.rule, data or self.data, allow_synthetic=True)

    def assertBlocked(self, result, freshness=None):
        self.assertIn(result.outcome, ("unknown", "needs_expert", "conditional"))
        self.assertIsNone(result.observed_value)
        self.assertIsNone(result.threshold)
        self.assertIsNone(result.comparison)
        if freshness:
            self.assertEqual(result.freshness, freshness)

    def test_golden_independent_expectations(self):
        cases = json.loads((ROOT / "fixtures/golden_cases.json").read_text(encoding="utf-8"))
        for case in cases:
            with self.subTest(case=case["id"]):
                rule, data = baseline(case["rule"])
                areas = dict(data.areas)
                areas[rule.numerator] = replace(areas[rule.numerator], value=case["numerator"])
                result = self.result(rule, replace(data, areas=areas))
                self.assertEqual(result.outcome, case["expected"])
                if "observed" in case:
                    self.assertEqual(Decimal(result.observed_value), Decimal(case["observed"]))
                if case["expected"] == "unknown":
                    self.assertBlocked(result)

    def test_synthetic_disabled_by_default(self):
        self.assertBlocked(evaluate(self.rule, self.data))

    def test_unactivated_real_rule_even_when_synthetic_allowed(self):
        self.assertBlocked(self.result(replace(self.rule, activation="unverified")))

    def test_fixture_cannot_be_applied_to_real_site(self):
        self.assertBlocked(self.result(data=replace(self.data, site_id="gocheok4")))

    def test_missing_area(self):
        self.assertBlocked(self.result(data=replace(self.data, areas={})))

    def test_zero_denominator(self):
        areas = dict(self.data.areas)
        areas["legal_site_area_m2"] = replace(areas["legal_site_area_m2"], value="0")
        self.assertBlocked(self.result(data=replace(self.data, areas=areas)))

    def test_area_units_and_definition(self):
        for field, value in (("unit", "ha"), ("legal_definition", "unconfirmed")):
            with self.subTest(field=field):
                areas = dict(self.data.areas)
                areas[self.rule.numerator] = replace(areas[self.rule.numerator], **{field: value})
                self.assertBlocked(self.result(data=replace(self.data, areas=areas)))

    def test_total_gfa_not_far_numerator(self):
        rule, data = baseline("SC-04")
        self.assertBlocked(self.result(replace(rule, numerator="total_gfa_m2"), data))

    def test_mixed_zoning(self):
        result = self.result(data=replace(self.data, zoning=("zone-A", "zone-B")))
        self.assertEqual(result.outcome, "needs_expert")
        self.assertBlocked(result)

    def test_missing_jurisdiction(self):
        self.assertBlocked(self.result(data=replace(self.data, jurisdiction_code=None)))

    def test_parcel_scope(self):
        for parcels in ((), ("other",), ("synthetic:parcel", "synthetic:parcel")):
            self.assertBlocked(self.result(data=replace(self.data, parcel_ids=parcels)))

    def test_plan_version_changed(self):
        self.assertBlocked(self.result(data=replace(self.data, plan_version="plan-2")), "stale")

    def test_incomplete_plan_chain(self):
        self.assertBlocked(self.result(data=replace(self.data, plan_chain_status="unknown")))

    def test_plan_changed(self):
        self.assertBlocked(self.result(data=replace(self.data, plan_chain_status="changed")), "stale")

    def test_special_and_approved_exceptions_not_auto_applied(self):
        for status in ("unknown", "unresolved", "approved"):
            result = self.result(data=replace(self.data, exceptions_status=status))
            self.assertEqual(result.outcome, "needs_expert")
            self.assertBlocked(result)

    def test_conditional_never_passes(self):
        result = self.result(data=replace(self.data, exceptions_status="conditional"))
        self.assertEqual(result.outcome, "conditional")
        self.assertBlocked(result)

    def test_source_conflict(self):
        self.assertEqual(self.result(data=replace(self.data, source_conflict=True)).outcome, "needs_expert")

    def test_review_scope_missing_or_duplicate(self):
        self.assertBlocked(self.result(replace(self.rule, review_evidence=())))
        self.assertBlocked(self.result(replace(self.rule, review_evidence=self.rule.review_evidence * 2)))

    def test_missing_trace(self):
        self.assertBlocked(self.result(data=replace(self.data, evidence=())))

    def test_source_digest_and_locator_required(self):
        for field, value in (("sha256", "bad"), ("locator", ""), ("source_uri", "http://example.invalid")):
            evidence = (replace(self.data.evidence[0], **{field: value}),) + self.data.evidence[1:]
            self.assertBlocked(self.result(data=replace(self.data, evidence=evidence)))

    def test_assumed_or_unknown_is_not_observed(self):
        for state in ("assumed", "unknown", "observed_typo"):
            evidence = (replace(self.data.evidence[0], state=state),) + self.data.evidence[1:]
            self.assertBlocked(self.result(data=replace(self.data, evidence=evidence)))

    def test_duplicate_evidence(self):
        self.assertBlocked(self.result(data=replace(self.data, evidence=self.data.evidence * 2)))

    def test_evidence_from_other_site_or_plan(self):
        for field in ("site_id", "plan_version"):
            evidence = (replace(self.data.evidence[0], **{field: "other"}),) + self.data.evidence[1:]
            self.assertBlocked(self.result(data=replace(self.data, evidence=evidence)))

    def test_evidence_dates(self):
        for field, value in (("reference_date", "2026-11-06"), ("retrieved_at", "2026-11-05T00:00:00"), ("reference_date", "bad")):
            evidence = (replace(self.data.evidence[0], **{field: value}),) + self.data.evidence[1:]
            self.assertBlocked(self.result(data=replace(self.data, evidence=evidence)))

    def test_before_effective_date(self):
        self.assertBlocked(self.result(data=replace(self.data, review_as_of="2026-10-31")))

    def test_end_date_exclusive(self):
        self.assertBlocked(self.result(replace(self.rule, effective_to="2026-11-05")), "stale")

    def test_law_or_review_horizon_expired(self):
        self.assertBlocked(self.result(data=replace(self.data, review_as_of="2026-11-06")), "stale")

    def test_invalid_dates_and_intervals(self):
        for value in ("bad", "2026-02-30", "20261105"):
            self.assertBlocked(self.result(data=replace(self.data, review_as_of=value)))
        self.assertBlocked(self.result(replace(self.rule, effective_to="2020-01-01")))

    def test_missing_or_invalid_threshold(self):
        for value in (None, "0", "-1", "Infinity", "1e3", True):
            self.assertBlocked(self.result(replace(self.rule, threshold_percent=value)))

    def test_no_unreviewed_road_use_height_or_finance_decision(self):
        for rule_id in ("SC-01", "SC-02", "SC-05", "SC-06", "SC-07", "SC-08", "SC-09"):
            self.assertBlocked(self.result(replace(self.rule, rule_id=rule_id)))

    def test_snapshot_invalidation_and_unchanged_reuse(self):
        previous = self.result()
        self.assertIs(invalidate(previous, self.rule, self.data), previous)
        for rule, data in ((replace(self.rule, rule_version="v2"), self.data),
                           (self.rule, replace(self.data, site_version="site-2")),
                           (self.rule, replace(self.data, review_as_of="2026-11-06")),
                           (replace(self.rule, threshold_percent="29"), self.data)):
            self.assertBlocked(invalidate(previous, rule, data), "stale")

    def test_content_change_with_unchanged_version_invalidates(self):
        previous = self.result()
        areas = dict(self.data.areas)
        areas[self.rule.numerator] = replace(areas[self.rule.numerator], value="301")
        self.assertBlocked(invalidate(previous, self.rule, replace(self.data, areas=areas)), "stale")
        evidence = (replace(self.data.evidence[0], sha256="b" * 64),) + self.data.evidence[1:]
        self.assertBlocked(invalidate(previous, self.rule, replace(self.data, evidence=evidence)), "stale")

    def test_payload_round_trip_and_trace(self):
        rule, data = from_payload({"rule": asdict(self.rule), "input": asdict(self.data)})
        result = self.result(rule, data)
        self.assertEqual(result.outcome, "precheck_pass")
        self.assertEqual(len(result.source_trace), 8)
        self.assertEqual(result.unit, "%")
        self.assertTrue(result.disclaimer)
        self.assertEqual(len(result.snapshot_digest), 64)


if __name__ == "__main__":
    unittest.main()
