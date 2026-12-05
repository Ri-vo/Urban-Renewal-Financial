"""Offline unit tests for R3 consolidated construction cost & duration validation and lookup rules."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
sys.path.insert(0, str(SCRIPTS_DIR))

from lookup_consolidated_assumptions import (  # noqa: E402
    resolve_combined_assumptions,
    resolve_cost_assumption,
    resolve_duration_assumption,
)


class TestR3Consolidation(unittest.TestCase):
    def test_validation_results_integrity(self):
        val = json.loads((DATA_DIR / "validation_results.json").read_text(encoding="utf-8"))
        # Cost LOO: M1_region outperforms M2_region_x_type on both MdAPE and P90 APE
        c_loo = val["part1_construction_cost_validation"]["loo_validation_kict_2026_10_adjusted"]
        m0 = c_loo["M0_nationwide"]
        m1 = c_loo["M1_region_seoul_vs_non_seoul"]
        m2 = c_loo["M2_region_x_type_loo_min4_matches_full_n5"]
        self.assertEqual(m1["n"], 24)
        self.assertLess(m1["p90_ape_pct"], m0["p90_ape_pct"])
        self.assertLess(m1["median_ape_pct"], m2["median_ape_pct"])
        self.assertLess(m1["p90_ape_pct"], m2["p90_ape_pct"])

        # Regime contamination creates large downward bias
        reg = val["part1_construction_cost_validation"]["regime_boundary_and_kict_limitations"]
        self.assertLess(reg["historical_le_2023_kict_adj_predicting_new"]["median_signed_error_pct"], -10.0)
        self.assertLess(reg["amended_legacy_kict_adj_predicting_new"]["median_signed_error_pct"], -20.0)

        # Duration high-rise 36F+ override dramatically reduces error on 36F+ projects
        d_loo = val["part2_construction_duration_validation"]["site_grouped_loo_2015_2026"]
        hr_r1 = d_loo["rule_1_only"]["highrise_36f_subset"]
        hr_full = d_loo["full"]["highrise_36f_subset"]
        self.assertEqual(hr_full["n"], 35)
        self.assertLess(hr_full["median_ae_months"], hr_r1["median_ae_months"] - 3.0)
        self.assertLess(hr_full["p90_ae_months"], hr_r1["p90_ae_months"] - 5.0)

        # Chronological 2020-2023 beats 2015-2023 on 2024-2026 held-out without leakage
        ch = val["part2_construction_duration_validation"]["chronological_validation_no_future_leakage"]
        self.assertLess(
            ch["train_2020_2023__test_2024_2026"]["all_projects"]["median_ae_months"],
            ch["train_2015_2023__test_2024_2026"]["all_projects"]["median_ae_months"],
        )

    def test_direct_contract_precedence(self):
        res = resolve_combined_assumptions(
            province="서울특별시",
            project_type="redevelopment",
            households=983,
            direct_cost_contract={
                "verified": True,
                "total_amount_krw": 374800000000,
                "vat_basis": "excluded",
                "reference_date": "2024-06-28",
                "document_id": "20240628800123",
            },
            direct_duration_contract={
                "verified": True,
                "duration_months": 39,
                "reference_date": "2024-06-28",
                "document_id": "20240628800123",
            },
        )
        self.assertEqual(res["combined_classification"], "direct_contract_evidence")
        self.assertEqual(res["cost"]["evidence_status"], "observed")
        self.assertEqual(res["cost"]["total_construction_cost_krw"], 374800000000)
        self.assertEqual(res["duration"]["base_months_rounded"], 39)

    def test_cost_simplified_2tier_and_fail_closed(self):
        # Seoul reconstruction & redevelopment resolve to same Tier 1 seoul (no over-segmentation)
        r_rec = resolve_cost_assumption(province="서울특별시", project_type="reconstruction", total_gfa_m2=100000)
        r_red = resolve_cost_assumption(province="서울특별시", project_type="redevelopment", total_gfa_m2=100000)
        self.assertEqual(r_rec["classification"], "supported_benchmark")
        self.assertEqual(r_rec["selected_key"], "seoul")
        self.assertEqual(r_rec["unit_rate_p50_krw_m2"], r_red["unit_rate_p50_krw_m2"])
        self.assertEqual(r_rec["total_construction_cost_krw"], 100000 * r_rec["unit_rate_p50_krw_m2"])

        # Missing total_gfa_m2 leaves total_construction_cost_krw as None
        r_no_gfa = resolve_cost_assumption(province="서울특별시", project_type="redevelopment")
        self.assertIsNone(r_no_gfa["total_construction_cost_krw"])
        self.assertIn("total_gfa_m2_required_for_direct_construction_cost_krw", r_no_gfa["warnings"])

        # Non-Seoul is explicitly reference_only (n=7)
        r_busan = resolve_cost_assumption(province="부산광역시", project_type="redevelopment")
        self.assertEqual(r_busan["classification"], "reference_only")
        self.assertEqual(r_busan["selected_key"], "non_seoul")

        # Non-residential or ambiguous scope fails closed
        r_nonres = resolve_cost_assumption(province="서울특별시", project_type="non_residential_urban_env")
        self.assertEqual(r_nonres["classification"], "insufficient_data")
        self.assertEqual(r_nonres["evidence_status"], "unknown")
        self.assertIsNone(r_nonres["unit_rate_p50_krw_m2"])

    def test_duration_highrise_missing_inputs_and_geography(self):
        # High-rise 36F+ override
        hr = resolve_duration_assumption(province="서울특별시", households=800, above_floors=45, below_floors=4)
        self.assertEqual(hr["rule_id"], "rule_0_highrise_override")
        self.assertEqual(hr["classification"], "supported_benchmark")
        self.assertEqual(hr["base_months_rounded"], 44)

        # Missing underground falls back to Rule 3a; Gyeonggi gets transfer caveat
        gg = resolve_duration_assumption(province="경기도", households=1200)
        self.assertEqual(gg["rule_id"], "rule_3a_households_only")
        self.assertEqual(gg["classification"], "supported_benchmark")
        self.assertIn("gyeonggi_transfer_caveat_redevelopment_bias_minus_5m", gg["warnings"])

        # Outside Seoul/Gyeonggi is reference_only
        bs = resolve_duration_assumption(province="부산광역시", households=1200)
        self.assertEqual(bs["classification"], "reference_only")
        self.assertIn("outside_seoul_gyeonggi_unvalidated_region", bs["warnings"])

        # All physical specs missing -> Rule 5 reference_only
        empty = resolve_duration_assumption(province="서울특별시")
        self.assertEqual(empty["rule_id"], "rule_5_coarse_redevelopment_prior")
        self.assertEqual(empty["classification"], "reference_only")


if __name__ == "__main__":
    unittest.main()
