"""Deterministic descriptive benchmark generator for Korean urban renewal construction costs.

Descriptive statistics ONLY (quantiles, median, IQR). No machine learning or regression models.
Pure Python standard library for offline R3 validation reproducibility.
"""
from __future__ import annotations

import csv
import json
import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
PYEONG_M2 = Decimal(400) / Decimal(121)  # Exact statutory Korean pyeong = 400/121 m2
REF_MONTH = "2026-10"
MIN_N_PRIMARY = 5
MIN_N_FULL_PERCENTILES = 10


def round_won(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def to_man_pyeong(krw_m2: int | float) -> float:
    return float((Decimal(str(krw_m2)) * PYEONG_M2 / Decimal(10000)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def quantile_linear(sorted_vals: list[int | float], q: float) -> float:
    """Linear interpolation quantile (R type 7 / standard descriptive percentile)."""
    n = len(sorted_vals)
    if n == 0:
        raise ValueError("empty_sample")
    if n == 1:
        return float(sorted_vals[0])
    pos = (n - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_vals[lo])
    return float(sorted_vals[lo]) + (float(sorted_vals[hi]) - float(sorted_vals[lo])) * (pos - lo)


def summarize(rows: list[dict], field: str = "adj_2026_10_krw_m2") -> dict:
    vals = sorted(int(r[field]) for r in rows if r.get(field) is not None)
    n = len(vals)
    if n == 0:
        return {
            "n": 0,
            "sufficiency": "empty",
            "min_krw_m2": None, "p10_krw_m2": None, "p25_krw_m2": None,
            "p50_krw_m2": None, "p75_krw_m2": None, "p90_krw_m2": None,
            "max_krw_m2": None, "iqr_krw_m2": None,
            "p25_man_pyeong": None, "p50_man_pyeong": None, "p75_man_pyeong": None,
        }
    p10 = round_won(Decimal(str(quantile_linear(vals, 0.10))))
    p25 = round_won(Decimal(str(quantile_linear(vals, 0.25))))
    p50 = round_won(Decimal(str(quantile_linear(vals, 0.50))))
    p75 = round_won(Decimal(str(quantile_linear(vals, 0.75))))
    p90 = round_won(Decimal(str(quantile_linear(vals, 0.90))))
    sufficiency = (
        "full_band" if n >= MIN_N_FULL_PERCENTILES
        else "median_iqr_only" if n >= MIN_N_PRIMARY
        else "insufficient_do_not_use_standalone"
    )
    return {
        "n": n,
        "sufficiency": sufficiency,
        "min_krw_m2": vals[0],
        "p10_krw_m2": p10,
        "p25_krw_m2": p25,
        "p50_krw_m2": p50,
        "p75_krw_m2": p75,
        "p90_krw_m2": p90,
        "max_krw_m2": vals[-1],
        "iqr_krw_m2": p75 - p25,
        "p25_man_pyeong": to_man_pyeong(p25),
        "p50_man_pyeong": to_man_pyeong(p50),
        "p75_man_pyeong": to_man_pyeong(p75),
    }


def build() -> tuple[dict, dict]:
    samples_doc = json.loads((DATA_DIR / "normalized_construction_cost_samples.json").read_text(encoding="utf-8"))
    kict_doc = json.loads((DATA_DIR / "kict_cci_2020_100.json").read_text(encoding="utf-8"))
    ref_cci = Decimal(str(kict_doc["monthly"][REF_MONTH]["residential_cci"]))
    samples = samples_doc["samples"]

    # Independently verify KICT residential CCI adjustment on every row
    for s in samples:
        ym = s["cci_month"]
        if ym and ym in kict_doc["monthly"]:
            expected_cci = Decimal(str(kict_doc["monthly"][ym]["residential_cci"]))
            if Decimal(str(s["cci_residential"])) != expected_cci:
                raise ValueError(f"kict_cci_mismatch:{s['sample_id']}")
            if s["nominal_krw_m2"] is not None:
                expected_adj = round_won(Decimal(s["nominal_krw_m2"]) * ref_cci / expected_cci)
                if abs(expected_adj - int(s["adj_2026_10_krw_m2"])) > 1:
                    raise ValueError(f"adj_recompute_mismatch:{s['sample_id']}")

    usable = [s for s in samples if s["qc_status"] == "usable_residential_vat_excluded"]
    new_2426 = [s for s in usable if s["contract_regime"] == "new_2024_2026"]
    amended_2426 = [s for s in usable if s["contract_regime"] == "amended_legacy_2024_2026"]
    hist_le23 = [s for s in usable if s["contract_regime"] == "historical_le_2023"]
    all_2426 = [s for s in usable if s["contract_regime"] in ("new_2024_2026", "amended_legacy_2024_2026")]

    tables: list[dict] = []

    def add_row(table_id: str, segment: str, rows: list[dict], *, field: str = "adj_2026_10_krw_m2", note: str = "") -> dict:
        rec = {
            "table_id": table_id,
            "segment": segment,
            "metric_field": field,
            **summarize(rows, field=field),
            "note": note,
        }
        tables.append(rec)
        return rec

    # Table 1: Regime & KICT Index Adjustment Evaluation (Nominal vs 2026-10 Adjusted)
    for seg_name, sub in [
        ("new_2024_2026", new_2426),
        ("amended_legacy_2024_2026", amended_2426),
        ("historical_le_2023", hist_le23),
        ("all_2024_2026_pooled", all_2426),
        ("all_years_pooled", usable),
    ]:
        add_row("T1_regime_nominal", seg_name, sub, field="nominal_krw_m2", note="Nominal contract date basis, VAT excluded")
        add_row("T1_regime_kict_adj", seg_name, sub, field="adj_2026_10_krw_m2", note="KICT Residential CCI adjusted to 2026-10 (136.31), VAT excluded")

    # Table 2: Primary New-Contract Benchmarks (2024-2026, VAT Excluded, KICT 2026-10) by Region
    t2_seoul = add_row("T2_region_new_2024_2026", "seoul", [s for s in new_2426 if s["region"] == "seoul"])
    t2_non_seoul = add_row("T2_region_new_2024_2026", "non_seoul", [s for s in new_2426 if s["region"] != "seoul"])
    t2_nationwide = add_row("T2_region_new_2024_2026", "nationwide", new_2426)
    add_row("T2_region_sub_diagnostic", "gyeonggi_incheon", [s for s in new_2426 if s["region"] == "gyeonggi_incheon"], note="Diagnostic sub-region")
    add_row("T2_region_sub_diagnostic", "metro_non_capital", [s for s in new_2426 if s["region"] == "metro_non_capital"], note="Diagnostic sub-region")
    add_row("T2_region_sub_diagnostic", "provincial_other", [s for s in new_2426 if s["region"] == "provincial_other"], note="Diagnostic sub-region")

    # Table 3: Primary New-Contract Benchmarks by Project Type & Region x Type
    for pt in ("redevelopment", "reconstruction", "urban_env_residential", "small_scale"):
        add_row("T3_type_new_2024_2026", pt, [s for s in new_2426 if s["project_type"] == pt])
    add_row("T3_type_new_2024_2026", "standard_redev_recon", [s for s in new_2426 if s["project_type"] in ("redevelopment", "reconstruction")])

    seoul_redev = add_row("T3_region_type_new_2024_2026", "seoul__redevelopment", [s for s in new_2426 if s["region"] == "seoul" and s["project_type"] == "redevelopment"])
    seoul_recon = add_row("T3_region_type_new_2024_2026", "seoul__reconstruction", [s for s in new_2426 if s["region"] == "seoul" and s["project_type"] == "reconstruction"])
    seoul_urban = add_row("T3_region_type_new_2024_2026", "seoul__urban_env_residential", [s for s in new_2426 if s["region"] == "seoul" and s["project_type"] == "urban_env_residential"])
    seoul_small = add_row("T3_region_type_new_2024_2026", "seoul__small_scale", [s for s in new_2426 if s["region"] == "seoul" and s["project_type"] == "small_scale"])
    add_row("T3_region_type_new_2024_2026", "non_seoul__redevelopment", [s for s in new_2426 if s["region"] != "seoul" and s["project_type"] == "redevelopment"])
    add_row("T3_region_type_new_2024_2026", "non_seoul__reconstruction", [s for s in new_2426 if s["region"] != "seoul" and s["project_type"] == "reconstruction"])
    add_row("T3_region_type_new_2024_2026", "non_seoul__small_scale", [s for s in new_2426 if s["region"] != "seoul" and s["project_type"] == "small_scale"])

    # Table 4: Construction Scale (total_gfa_m2) & Structural Complexity (New 2024-2026, VAT Excluded)
    for band in ("small_lt_50k", "medium_50k_200k", "large_ge_200k"):
        add_row("T4_scale_new_2024_2026", band, [s for s in new_2426 if s["gfa_scale_band"] == band])
    add_row("T4_complexity_new_2024_2026", "high_rise_ge_35f", [s for s in new_2426 if (s.get("above_floors") or 0) >= 35])
    add_row("T4_complexity_new_2024_2026", "mid_rise_lt_35f", [s for s in new_2426 if s.get("above_floors") and s["above_floors"] < 35])
    add_row("T4_complexity_new_2024_2026", "deep_basement_ge_5f", [s for s in new_2426 if (s.get("below_floors") or 0) >= 5])
    add_row("T4_complexity_new_2024_2026", "standard_basement_le_4f", [s for s in new_2426 if s.get("below_floors") and s["below_floors"] <= 4])

    # Table 5: Amended Legacy Benchmarks (Opt-in reference for pre-2024 signed contracts)
    leg_seoul = add_row("T5_amended_legacy_2024_2026", "seoul", [s for s in amended_2426 if s["region"] == "seoul"])
    leg_non_seoul = add_row("T5_amended_legacy_2024_2026", "non_seoul", [s for s in amended_2426 if s["region"] != "seoul"])
    leg_nation = add_row("T5_amended_legacy_2024_2026", "nationwide", amended_2426)

    # Table 6: Sensitivity Checks (Share Verification Tier & VAT Basis)
    tier_a_tiers = {"explicit_sole_100", "verified_consortium_sum", "explicit_jv_ratio_or_total", "reviewed_official_amendment_rate"}
    add_row("T6_sensitivity_share_tier_new", "tier_a_explicit_share_or_sum", [s for s in new_2426 if s["share_verification_tier"] in tier_a_tiers])
    add_row("T6_sensitivity_share_tier_new", "tier_b_standard_sole_no_jv_clause", [s for s in new_2426 if s["share_verification_tier"] == "standard_sole_no_jv_clause"])
    add_row("T6_sensitivity_vat_all_years", "vat_excluded_usable", usable)
    add_row("T6_sensitivity_vat_all_years", "vat_included_sensitivity", [s for s in samples if s["qc_status"] == "sensitivity_vat_included"])
    add_row("T6_sensitivity_vat_all_years", "vat_unknown_sensitivity", [s for s in samples if s["qc_status"] == "sensitivity_vat_unknown"])

    benchmark_doc = {
        "schema_version": "r3-construction-cost-benchmarks-v1",
        "reference_month": REF_MONTH,
        "reference_index_series": "KICT Construction Cost Index (2020=100) - Residential Building (주거용건물)",
        "reference_index_value": float(ref_cci),
        "canonical_area_basis": "total_gfa_m2",
        "canonical_vat_basis": "excluded",
        "statutory_pyeong_m2": "400/121",
        "min_n_primary": MIN_N_PRIMARY,
        "min_n_full_percentiles": MIN_N_FULL_PERCENTILES,
        "methodology": "descriptive_statistics_only_no_ml_no_regression",
        "tables": tables,
    }

    # Build machine-readable hierarchical fallback rules (only admit segments with n >= MIN_N_PRIMARY!)
    def rule_entry(tier: int, key: str, rec: dict, regime: str = "new_2024_2026") -> dict:
        return {
            "tier": tier,
            "key": key,
            "contract_regime": regime,
            "n": rec["n"],
            "sufficiency": rec["sufficiency"],
            "p25_krw_m2": rec["p25_krw_m2"],
            "p50_krw_m2": rec["p50_krw_m2"],
            "p75_krw_m2": rec["p75_krw_m2"],
            "p25_man_pyeong": rec["p25_man_pyeong"],
            "p50_man_pyeong": rec["p50_man_pyeong"],
            "p75_man_pyeong": rec["p75_man_pyeong"],
            "vat_basis": "excluded",
            "area_basis": "total_gfa_m2",
            "reference_month": REF_MONTH,
            "evidence_status": "assumed",
        }

    tier1_candidates = [
        ("seoul__redevelopment", seoul_redev),
        ("seoul__reconstruction", seoul_recon),
        ("seoul__urban_env_residential", seoul_urban),
        ("seoul__small_scale", seoul_small),
    ]
    tier1_rules = {k: rule_entry(1, k, r) for k, r in tier1_candidates if r["n"] >= MIN_N_PRIMARY}
    tier2_rules = {
        "seoul": rule_entry(2, "seoul", t2_seoul),
        "non_seoul": rule_entry(2, "non_seoul", t2_non_seoul),
    }
    tier3_rule = rule_entry(3, "nationwide", t2_nationwide)

    legacy_rules = {
        "seoul": rule_entry(2, "seoul", leg_seoul, regime="amended_legacy_2024_2026"),
        "non_seoul": rule_entry(2, "non_seoul", leg_non_seoul, regime="amended_legacy_2024_2026"),
        "nationwide": rule_entry(3, "nationwide", leg_nation, regime="amended_legacy_2024_2026"),
    }

    fallback_doc = {
        "schema_version": "r3-construction-cost-fallback-rules-v1",
        "status": "research_proposal_not_production_activated",
        "reference_month": REF_MONTH,
        "reference_index_value": float(ref_cci),
        "canonical_area_basis": "total_gfa_m2",
        "canonical_vat_basis": "excluded",
        "min_sample_threshold": MIN_N_PRIMARY,
        "unsupported_project_types": ["non_residential_urban_env", "remodeling", "other", "unknown"],
        "no_multiplicative_adjustment_factors": True,
        "complexity_guidance": {
            "note": "Do NOT apply unsupported multiplicative adjustment factors. When above_floors >= 35 or below_floors >= 5, report the P75 upper-quartile benchmark alongside P50 for analyst stress-testing.",
            "high_rise_ge_35f_p50_krw_m2": next(r["p50_krw_m2"] for r in tables if r["table_id"] == "T4_complexity_new_2024_2026" and r["segment"] == "high_rise_ge_35f"),
            "deep_basement_ge_5f_p50_krw_m2": next(r["p50_krw_m2"] for r in tables if r["table_id"] == "T4_complexity_new_2024_2026" and r["segment"] == "deep_basement_ge_5f"),
        },
        "primary_new_contract_tiers": {
            "tier1_region_x_type": tier1_rules,
            "tier2_region": tier2_rules,
            "tier3_nationwide": tier3_rule,
        },
        "opt_in_amended_legacy_tiers": legacy_rules,
    }

    (DATA_DIR / "benchmark_tables_2026_10.json").write_text(json.dumps(benchmark_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (DATA_DIR / "fallback_rules_v1.json").write_text(json.dumps(fallback_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    csv_fields = [
        "table_id", "segment", "metric_field", "n", "sufficiency",
        "min_krw_m2", "p10_krw_m2", "p25_krw_m2", "p50_krw_m2", "p75_krw_m2", "p90_krw_m2", "max_krw_m2", "iqr_krw_m2",
        "p25_man_pyeong", "p50_man_pyeong", "p75_man_pyeong", "note",
    ]
    with (DATA_DIR / "benchmark_tables_2026_10.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=csv_fields)
        w.writeheader()
        w.writerows(tables)

    return benchmark_doc, fallback_doc


if __name__ == "__main__":
    bdoc, fdoc = build()
    print(f"Built {len(bdoc['tables'])} benchmark rows and {len(fdoc['primary_new_contract_tiers']['tier1_region_x_type'])} Tier-1 rules.")
    for row in bdoc["tables"]:
        if row["table_id"] in ("T2_region_new_2024_2026", "T3_region_type_new_2024_2026", "T5_amended_legacy_2024_2026"):
            print(f"  [{row['table_id']}] {row['segment']:30s} n={row['n']:2d} ({row['sufficiency']:32s}) P25={row['p25_krw_m2']} P50={row['p50_krw_m2']} ({row['p50_man_pyeong']}만/평) P75={row['p75_krw_m2']}")
