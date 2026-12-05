"""Offline validation tests for R3 construction cost assumptions datasets and fallback rules."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
DATA = ROOT / "data"
sys.path.insert(0, str(SCRIPTS))

import build_benchmarks  # noqa: E402
import lookup_benchmark  # noqa: E402


class TestConstructionCostBenchmarks(unittest.TestCase):
    def test_kict_cci_official_anchors(self) -> None:
        kict = json.loads((DATA / "kict_cci_2020_100.json").read_text(encoding="utf-8"))
        self.assertEqual(kict["latest_month"], "2026-10")
        self.assertEqual(kict["count_months"], 322)
        self.assertEqual(kict["monthly"]["2025-12"]["residential_cci"], 130.76)
        self.assertEqual(kict["monthly"]["2026-09"]["residential_cci"], 136.61)
        self.assertEqual(kict["monthly"]["2026-10"]["residential_cci"], 136.31)
        self.assertEqual(kict["monthly"]["2026-10"]["total_cci"], 139.16)
        self.assertEqual(len(kict["source_sha256"]), 64)

    def test_sample_provenance_and_exclusions(self) -> None:
        doc = json.loads((DATA / "normalized_construction_cost_samples.json").read_text(encoding="utf-8"))
        samples = doc["samples"]
        self.assertEqual(len(samples), 76)
        receipts = [s["receipt_no"] for s in samples]
        self.assertEqual(len(receipts), len(set(receipts)), "Duplicate receipt_no found")
        # Non-residential urban_env must be excluded
        non_res = {s["receipt_no"] for s in samples if s["qc_status"] == "excluded_non_residential"}
        self.assertIn("20260625800795", non_res)  # 수표구역 업무시설
        self.assertIn("20251127800871", non_res)  # 세운 5-1,3 업무시설
        # Outdated Seoul Cleanup GFA anomalies must be excluded
        qc_excl = {s["receipt_no"] for s in samples if s["qc_status"] == "excluded_qc_anomaly"}
        self.assertIn("20231207800431", qc_excl)  # 한남2
        self.assertIn("20230428800806", qc_excl)  # 강북5
        self.assertIn("20250725800779", qc_excl)  # 연희2
        # Duplicate 대구 팔달동 co-filer removed
        self.assertNotIn("20250110800527", receipts)

    def test_deterministic_rebuild_matches_saved_outputs(self) -> None:
        saved_bench = json.loads((DATA / "benchmark_tables_2026_10.json").read_text(encoding="utf-8"))
        saved_rules = json.loads((DATA / "fallback_rules_v1.json").read_text(encoding="utf-8"))
        rebuilt_bench, rebuilt_rules = build_benchmarks.build()
        self.assertEqual(rebuilt_bench, saved_bench)
        self.assertEqual(rebuilt_rules, saved_rules)

    def test_fallback_resolution_hierarchy_and_fail_closed(self) -> None:
        # Tier 1 hit: Seoul reconstruction (n=5 >= MIN_N_PRIMARY)
        r1 = lookup_benchmark.resolve_assumption(province="서울특별시", project_type="reconstruction", above_floors=35)
        self.assertEqual(r1["status"], "resolved_assumed_benchmark")
        self.assertEqual(r1["selected_tier"], 1)
        self.assertEqual(r1["selected_key"], "seoul__reconstruction")
        self.assertIn("high_rise_ge_35f_consider_p75_stress", r1["complexity_flags"])
        self.assertEqual(r1["evidence_status"], "assumed")

        # Tier 2 fallback: Seoul redevelopment (n=3 < MIN_N_PRIMARY -> falls back to seoul n=17)
        r2 = lookup_benchmark.resolve_assumption(province="서울특별시", project_type="redevelopment")
        self.assertEqual(r2["selected_tier"], 2)
        self.assertEqual(r2["selected_key"], "seoul")

        # Tier 2 hit: Non-Seoul redevelopment (n < 5 in Tier 1 -> falls back to non_seoul)
        r3 = lookup_benchmark.resolve_assumption(province="부산광역시", project_type="redevelopment")
        self.assertEqual(r3["selected_tier"], 2)
        self.assertEqual(r3["selected_key"], "non_seoul")

        # Tier 3 fallback: Unknown province
        r4 = lookup_benchmark.resolve_assumption(province=None, project_type="reconstruction")
        self.assertEqual(r4["selected_tier"], 3)
        self.assertEqual(r4["selected_key"], "nationwide")

        # Fail-closed: non-residential urban_env must NOT receive a residential unit rate
        r5 = lookup_benchmark.resolve_assumption(province="서울특별시", project_type="non_residential_urban_env")
        self.assertEqual(r5["status"], "unsupported_scope")
        self.assertIsNone(r5["benchmark"])
        self.assertEqual(r5["evidence_status"], "unknown")


if __name__ == "__main__":
    unittest.main()
