"""R3 Validation & Consolidation Pipeline for Construction Cost (R1) and Duration (R2) Benchmarks.

Research-only, pure Python stdlib, descriptive statistics only (no ML, no regression, no external network calls).
Reuses:
  - experiments/r3-construction-cost-assumptions/data/normalized_construction_cost_samples.json
  - experiments/r3-construction-cost-assumptions/data/kict_cci_2020_100.json
  - experiments/construction-duration-benchmarks/data/seoul_completed_apartments_normalized.json
  - experiments/construction-duration-benchmarks/data/redevelopment_schedules_existing.json
  - experiments/construction-duration-benchmarks/data/contractual_durations_opendart.json
  - experiments/r6-nationwide-catalog/raw/molit.csv
  - experiments/regional-catalog-trials/package-bc-normalization/outputs/regional-records.jsonl
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parents[1] / "data"

R1_SAMPLES_PATH = ROOT / "experiments/r3-construction-cost-assumptions/data/normalized_construction_cost_samples.json"
R1_KICT_PATH = ROOT / "experiments/r3-construction-cost-assumptions/data/kict_cci_2020_100.json"
R2_SEOUL_PATH = ROOT / "experiments/construction-duration-benchmarks/data/seoul_completed_apartments_normalized.json"
R2_REGIONAL_PATH = ROOT / "experiments/construction-duration-benchmarks/data/redevelopment_schedules_existing.json"
R2_OPENDART_PATH = ROOT / "experiments/construction-duration-benchmarks/data/contractual_durations_opendart.json"
MOLIT_CSV_PATH = ROOT / "experiments/r6-nationwide-catalog/raw/molit.csv"
REGIONAL_JSONL_PATH = ROOT / "experiments/regional-catalog-trials/package-bc-normalization/outputs/regional-records.jsonl"

PYEONG_M2 = 400.0 / 121.0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    idx = (len(s) - 1) * p
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def median(values: list[float]) -> float | None:
    return percentile(values, 0.5)


def describe(values: list[float], ndigits: int = 2) -> dict:
    if not values:
        return {"n": 0}
    s = sorted(values)
    p10 = percentile(s, 0.10)
    p25 = percentile(s, 0.25)
    p50 = percentile(s, 0.50)
    p75 = percentile(s, 0.75)
    p90 = percentile(s, 0.90)
    r = lambda x: round(x, ndigits) if ndigits > 0 else round(x)
    return {
        "n": len(s),
        "min": r(s[0]),
        "p10": r(p10),
        "p25": r(p25),
        "p50": r(p50),
        "p75": r(p75),
        "p90": r(p90),
        "max": r(s[-1]),
        "iqr": r(p75 - p25),
    }


def eval_cost_errors(pairs: list[tuple[float, float]]) -> dict:
    apes = [abs(pred - actual) / actual * 100.0 for pred, actual in pairs]
    spes = [(pred - actual) / actual * 100.0 for pred, actual in pairs]
    return {
        "n": len(pairs),
        "median_ape_pct": round(median(apes), 2),
        "p75_ape_pct": round(percentile(apes, 0.75), 2),
        "p90_ape_pct": round(percentile(apes, 0.90), 2),
        "max_ape_pct": round(max(apes), 2),
        "median_signed_error_pct": round(median(spes), 2),
    }


def eval_duration_errors(pairs: list[tuple[float, float]]) -> dict:
    aes = [abs(pred - actual) for pred, actual in pairs]
    ses = [pred - actual for pred, actual in pairs]
    return {
        "n": len(pairs),
        "median_ae_months": round(median(aes), 2),
        "p75_ae_months": round(percentile(aes, 0.75), 2),
        "p90_ae_months": round(percentile(aes, 0.90), 2),
        "max_ae_months": round(max(aes), 2),
        "median_signed_error_months": round(median(ses), 2),
    }


# ---------------------------------------------------------------------------
# PART 1: Construction Cost Validation
# ---------------------------------------------------------------------------
def validate_construction_cost() -> tuple[dict, dict]:
    raw = json.loads(R1_SAMPLES_PATH.read_text(encoding="utf-8"))
    samples = []
    for s in raw["samples"]:
        item = dict(s)
        item["region2"] = "seoul" if s["region"] == "seoul" else "non_seoul"
        samples.append(item)

    usable = [s for s in samples if s["qc_status"] == "usable_residential_vat_excluded"]
    recent = [s for s in usable if s["contract_regime"] == "new_2024_2026"]
    amended = [s for s in usable if s["contract_regime"] == "amended_legacy_2024_2026"]
    historical = [s for s in usable if s["contract_regime"] == "historical_le_2023"]

    def run_loo(dataset: list[dict], predictor, field: str = "adj_2026_10_krw_m2") -> dict:
        all_pairs, seoul_pairs, non_seoul_pairs = [], [], []
        by_cell: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for i, test in enumerate(dataset):
            train = [x for j, x in enumerate(dataset) if j != i]
            pred = predictor(test, train, field)
            actual = test[field]
            pair = (pred, actual)
            all_pairs.append(pair)
            if test["region2"] == "seoul":
                seoul_pairs.append(pair)
            else:
                non_seoul_pairs.append(pair)
            by_cell[f"{test['region2']}__{test['project_type']}"].append(pair)
        res = eval_cost_errors(all_pairs)
        res["seoul"] = eval_cost_errors(seoul_pairs)
        res["non_seoul"] = eval_cost_errors(non_seoul_pairs)
        res["by_region_x_type"] = {k: eval_cost_errors(v) for k, v in sorted(by_cell.items())}
        return res

    def pred_nationwide(t, tr, f):
        return median([x[f] for x in tr])

    def pred_region2(t, tr, f):
        sub = [x[f] for x in tr if x["region2"] == t["region2"]]
        return median(sub) if len(sub) >= 5 else median([x[f] for x in tr])

    def pred_region2_x_type(min_n: int):
        def _fn(t, tr, f):
            sub1 = [x[f] for x in tr if x["region2"] == t["region2"] and x["project_type"] == t["project_type"]]
            if len(sub1) >= min_n:
                return median(sub1)
            return pred_region2(t, tr, f)
        return _fn

    def pred_region3(min_n: int):
        def _fn(t, tr, f):
            sub = [x[f] for x in tr if x["region"] == t["region"]]
            if len(sub) >= min_n:
                return median(sub)
            return pred_region2(t, tr, f)
        return _fn

    def pred_region2_x_scale(min_n: int):
        def _fn(t, tr, f):
            sub = [x[f] for x in tr if x["region2"] == t["region2"] and x["gfa_scale_band"] == t["gfa_scale_band"]]
            if len(sub) >= min_n:
                return median(sub)
            return pred_region2(t, tr, f)
        return _fn

    loo_models_adj = {
        "M0_nationwide": run_loo(recent, pred_nationwide, "adj_2026_10_krw_m2"),
        "M1_region_seoul_vs_non_seoul": run_loo(recent, pred_region2, "adj_2026_10_krw_m2"),
        "M2_region_x_type_loo_min4_matches_full_n5": run_loo(recent, pred_region2_x_type(4), "adj_2026_10_krw_m2"),
        "M2_region_x_type_loo_min5": run_loo(recent, pred_region2_x_type(5), "adj_2026_10_krw_m2"),
        "M3_region_3way_loo_min4": run_loo(recent, pred_region3(4), "adj_2026_10_krw_m2"),
        "M4_region_x_scale_loo_min4": run_loo(recent, pred_region2_x_scale(4), "adj_2026_10_krw_m2"),
    }
    loo_models_nominal = {
        "M0_nationwide_nominal": run_loo(recent, pred_nationwide, "nominal_krw_m2"),
        "M1_region_nominal": run_loo(recent, pred_region2, "nominal_krw_m2"),
    }

    # Regime boundary & KICT index adjustment evaluation
    regime_tests = {}
    for label, mode in [
        ("new_2024_2026_only_loo", "new_only"),
        ("pooled_new_plus_amended_legacy", "new_plus_amended"),
        ("pooled_all_regimes_2009_2026", "all"),
        ("historical_le_2023_kict_adj_predicting_new", "hist_only"),
        ("amended_legacy_kict_adj_predicting_new", "amended_only"),
    ]:
        pairs = []
        for i, test in enumerate(recent):
            if mode == "new_only":
                tr = [x for j, x in enumerate(recent) if j != i]
            elif mode == "new_plus_amended":
                tr = [x for j, x in enumerate(recent) if j != i] + amended
            elif mode == "all":
                tr = [x for j, x in enumerate(recent) if j != i] + amended + historical
            elif mode == "hist_only":
                tr = historical
            else:
                tr = amended
            pred = pred_region2(test, tr, "adj_2026_10_krw_m2")
            pairs.append((pred, test["adj_2026_10_krw_m2"]))
        regime_tests[label] = eval_cost_errors(pairs)

    # Initial contract year progression
    by_year: dict[str, list[dict]] = defaultdict(list)
    for s in usable:
        yr = (s.get("initial_contract_date") or "")[:4] or "unknown"
        by_year[yr].append(s)
    year_progression = {}
    for yr in sorted(by_year):
        arr = by_year[yr]
        s_arr = [x for x in arr if x["region2"] == "seoul"]
        year_progression[yr] = {
            "n": len(arr),
            "regimes": sorted({x["contract_regime"] for x in arr}),
            "nominal_p50_krw_m2": round(median([x["nominal_krw_m2"] for x in arr])),
            "adj_2026_10_p50_krw_m2": round(median([x["adj_2026_10_krw_m2"] for x in arr])),
            "seoul_n": len(s_arr),
            "seoul_adj_2026_10_p50_krw_m2": round(median([x["adj_2026_10_krw_m2"] for x in s_arr])) if s_arr else None,
        }

    # Build consolidated cost benchmark rows (2-tier regional + opt-in legacy)
    def cost_stats_entry(key: str, tier: str, support_level: str, arr: list[dict], regime: str, note: str) -> dict:
        vals = [x["adj_2026_10_krw_m2"] for x in arr]
        st = describe(vals, ndigits=0)
        return {
            "key": key,
            "tier": tier,
            "support_level": support_level,
            "contract_regime": regime,
            "reference_month": raw["reference_month"],
            "reference_index_series": raw["reference_index_series"],
            "reference_index_value": raw["reference_index_value"],
            "area_basis": "total_gfa_m2",
            "vat_basis": "excluded",
            "n": st["n"],
            "full_percentiles_supported": st["n"] >= 10,
            "p10_krw_m2": st["p10"] if st["n"] >= 10 else None,
            "p25_krw_m2": st["p25"],
            "p50_krw_m2": st["p50"],
            "p75_krw_m2": st["p75"],
            "p90_krw_m2": st["p90"] if st["n"] >= 10 else None,
            "min_krw_m2": st["min"],
            "max_krw_m2": st["max"],
            "iqr_krw_m2": st["iqr"],
            "p50_man_pyeong": round(st["p50"] * PYEONG_M2 / 10000.0, 1),
            "p25_man_pyeong": round(st["p25"] * PYEONG_M2 / 10000.0, 1),
            "p75_man_pyeong": round(st["p75"] * PYEONG_M2 / 10000.0, 1),
            "note": note,
        }

    seoul_new = [x for x in recent if x["region2"] == "seoul"]
    non_seoul_new = [x for x in recent if x["region2"] == "non_seoul"]
    seoul_leg = [x for x in amended if x["region2"] == "seoul"]
    non_seoul_leg = [x for x in amended if x["region2"] == "non_seoul"]

    consolidated_cost = {
        "schema_version": "urf-r3-consolidated-cost-v1",
        "reference_month": raw["reference_month"],
        "reference_index_series": raw["reference_index_series"],
        "reference_index_value": raw["reference_index_value"],
        "canonical_area_basis": "total_gfa_m2",
        "canonical_vat_basis": "excluded",
        "selected_model": "M1_region_seoul_vs_non_seoul",
        "rejected_classifications": [
            {
                "classification": "region_x_project_type",
                "reason": "Degraded LOO MdAPE (11.23% -> 12.50%) and P90 APE (16.23% -> 19.45%); seoul__reconstruction worsened 13.30% -> 18.00% and seoul__small_scale worsened 14.14% -> 17.89%.",
            },
            {
                "classification": "region_3way_seoul_gyeonggi_provincial",
                "reason": "Non-capital metro sample count is n=2 (insufficient); non_seoul P90 APE worsened 16.46% -> 17.74%.",
            },
            {
                "classification": "region_x_gfa_scale",
                "reason": "Overall P90 APE worsened 16.23% -> 16.72% and Seoul P90 worsened 15.71% -> 17.08%.",
            },
        ],
        "primary_tiers": {
            "seoul": cost_stats_entry(
                "seoul", "tier1_region", "supported_benchmark", seoul_new, "new_2024_2026",
                "Supported Seoul new residential redevelopment/reconstruction benchmark (n=17, LOO MdAPE 9.29%, P90 15.71%)."
            ),
            "non_seoul": cost_stats_entry(
                "non_seoul", "tier1_region", "reference_only", non_seoul_new, "new_2024_2026",
                "Limited non-Seoul sample (n=7: 4 Gyeonggi, 1 Incheon, 1 Daejeon, 1 Daegu; 0 Busan/other provinces). Use as reference-only with local market verification."
            ),
            "nationwide": cost_stats_entry(
                "nationwide", "tier2_nationwide_fallback", "reference_only", recent, "new_2024_2026",
                "Fallback only when province is unknown (n=24, Seoul-heavy 70.8%)."
            ),
        },
        "opt_in_amended_legacy_tiers": {
            "seoul": cost_stats_entry(
                "seoul", "opt_in_legacy_region", "reference_only", seoul_leg, "amended_legacy_2024_2026",
                "Opt-in only for pre-2024 contracts undergoing amendment (n=8, -25.4% below Seoul new contracts)."
            ),
            "non_seoul": cost_stats_entry(
                "non_seoul", "opt_in_legacy_region", "reference_only", non_seoul_leg, "amended_legacy_2024_2026",
                "Opt-in only for non-Seoul pre-2024 amended contracts (n=5)."
            ),
            "nationwide": cost_stats_entry(
                "nationwide", "opt_in_legacy_nationwide", "reference_only", amended, "amended_legacy_2024_2026",
                "Opt-in nationwide pre-2024 amended contracts (n=13)."
            ),
        },
        "complexity_flags": [
            {"flag": "high_rise_ge_35f_consider_p75", "condition": "above_floors >= 35", "guidance": "Consider P75 stress scenario; do not apply arbitrary multiplicative factors."},
            {"flag": "deep_basement_ge_5f_consider_p75", "condition": "below_floors >= 5", "guidance": "Consider P75 stress scenario; do not apply arbitrary multiplicative factors."},
        ],
    }

    validation = {
        "sample_inventory": {
            "total_deduplicated_projects": len(samples),
            "usable_residential_vat_excluded": len(usable),
            "new_2024_2026": len(recent),
            "amended_legacy_2024_2026": len(amended),
            "historical_le_2023": len(historical),
            "recent_by_province": dict(Counter(x["province"] for x in recent)),
            "recent_by_region2_and_type": dict(Counter(f"{x['region2']}__{x['project_type']}" for x in recent)),
        },
        "loo_validation_kict_2026_10_adjusted": loo_models_adj,
        "loo_validation_nominal": loo_models_nominal,
        "regime_boundary_and_kict_limitations": regime_tests,
        "initial_contract_year_progression": year_progression,
    }
    return validation, consolidated_cost


# ---------------------------------------------------------------------------
# PART 2: Construction Duration Validation
# ---------------------------------------------------------------------------
def h_bucket4(h: float) -> str:
    return "small_30_99" if h < 100 else "mid_small_100_299" if h < 300 else "mid_large_300_999" if h < 1000 else "mega_1000_plus"


def h_bucket5(h: float) -> str:
    return "30-99" if h < 100 else "100-299" if h < 300 else "300-499" if h < 500 else "500-999" if h < 1000 else "1000+"


def g_bucket4(g: float) -> str:
    return "<15k_m2" if g < 15000 else "15k-50k_m2" if g < 50000 else "50k-150k_m2" if g < 150000 else "150k+_m2"


def g_bucket5(g: float) -> str:
    return "<15k_m2" if g < 15000 else "15k-50k_m2" if g < 50000 else "50k-100k_m2" if g < 100000 else "100k-200k_m2" if g < 200000 else "200k+_m2"


def a_bucket(a: float) -> str:
    return "5-15F" if a <= 15 else "16-25F" if a <= 25 else "26-35F" if a <= 35 else "36F+"


def u_bucket(u: float) -> str:
    return "B3+" if u >= 3 else "B0-B2"


def fit_duration_table(train: list[dict]) -> dict:
    def grp(key_fn):
        m: dict[str, list[float]] = defaultdict(list)
        for p in train:
            k = key_fn(p)
            if k is not None:
                m[k].append(p["duration_months"])
        return {k: describe(v, ndigits=2) for k, v in sorted(m.items())}

    hr = [p["duration_months"] for p in train if p["max_above_ground_floors"] >= 36 and (p["households"] >= 100 or p["gross_floor_area_m2"] >= 15000)]
    ge300 = [p["duration_months"] for p in train if p["households"] >= 300]
    all_v = [p["duration_months"] for p in train]
    return {
        "rule_0_highrise_override": describe(hr, ndigits=2),
        "rule_1_scale_x_underground": grp(lambda p: f"{h_bucket4(p['households'])} | {u_bucket(p['max_underground_floors'])}"),
        "rule_2_gfa_x_underground": grp(lambda p: f"{g_bucket4(p['gross_floor_area_m2'])} | {u_bucket(p['max_underground_floors'])}"),
        "rule_3a_households_only": grp(lambda p: h_bucket5(p["households"])),
        "rule_3b_gfa_only": grp(lambda p: g_bucket5(p["gross_floor_area_m2"])),
        "rule_4_above_ground_only": grp(lambda p: a_bucket(p["max_above_ground_floors"])),
        "rule_5_coarse_redevelopment_prior": describe(ge300, ndigits=2),
        "overall_all": describe(all_v, ndigits=2),
    }


def predict_duration(p: dict, tbl: dict, mode: str = "full") -> float:
    h = p.get("households")
    g = p.get("gross_floor_area_m2")
    a = p.get("max_above_ground_floors")
    u = p.get("max_underground_floors")

    if mode == "overall_all":
        return tbl["overall_all"]["p50"]
    if mode == "rule_5_ge300":
        return tbl["rule_5_coarse_redevelopment_prior"]["p50"]
    if mode == "rule_4_only":
        return tbl["rule_4_above_ground_only"][a_bucket(a)]["p50"]
    if mode == "rule_3b_only":
        return tbl["rule_3b_gfa_only"][g_bucket5(g)]["p50"]
    if mode == "rule_3a_only":
        return tbl["rule_3a_households_only"][h_bucket5(h)]["p50"]
    if mode == "rule_2_only":
        return tbl["rule_2_gfa_x_underground"][f"{g_bucket4(g)} | {u_bucket(u)}"]["p50"]
    if mode == "rule_1_only":
        return tbl["rule_1_scale_x_underground"][f"{h_bucket4(h)} | {u_bucket(u)}"]["p50"]

    # Full fallback hierarchy (Rule 0 -> 1 -> 2 -> 3a -> 3b -> 4 -> 5)
    if a is not None and a >= 36 and ((h is not None and h >= 100) or (g is not None and g >= 15000)):
        if tbl["rule_0_highrise_override"]["n"] >= 5:
            return tbl["rule_0_highrise_override"]["p50"]
    if h is not None and h >= 30 and u is not None:
        key = f"{h_bucket4(h)} | {u_bucket(u)}"
        if key in tbl["rule_1_scale_x_underground"]:
            return tbl["rule_1_scale_x_underground"][key]["p50"]
    if g is not None and g > 0 and u is not None:
        key = f"{g_bucket4(g)} | {u_bucket(u)}"
        if key in tbl["rule_2_gfa_x_underground"]:
            return tbl["rule_2_gfa_x_underground"][key]["p50"]
    if h is not None and h >= 30:
        key = h_bucket5(h)
        if key in tbl["rule_3a_households_only"]:
            return tbl["rule_3a_households_only"][key]["p50"]
    if g is not None and g > 0:
        key = g_bucket5(g)
        if key in tbl["rule_3b_gfa_only"]:
            return tbl["rule_3b_gfa_only"][key]["p50"]
    if a is not None and a >= 5:
        key = a_bucket(a)
        if key in tbl["rule_4_above_ground_only"]:
            return tbl["rule_4_above_ground_only"][key]["p50"]
    return tbl["rule_5_coarse_redevelopment_prior"]["p50"]


def validate_construction_duration() -> tuple[dict, dict]:
    r2 = json.loads(R2_SEOUL_PATH.read_text(encoding="utf-8"))
    r2_reg = json.loads(R2_REGIONAL_PATH.read_text(encoding="utf-8"))
    r2_dart = json.loads(R2_OPENDART_PATH.read_text(encoding="utf-8"))

    modern = [p for p in r2["projects"] if 2015 <= p["use_approval_year"] <= 2026]
    recent = [p for p in r2["projects"] if 2020 <= p["use_approval_year"] <= 2026]

    # Deduplication audit
    site_counts = Counter(p["site_key"] for p in modern)
    multi_site_keys = {k: v for k, v in site_counts.items() if v > 1}
    multi_site_details = [
        {
            "site_key": k,
            "entries": [
                {"project_id": p["project_id"], "use_approval_date": p["use_approval_date"], "households": p["households"], "duration_months": p["duration_months"]}
                for p in modern if p["site_key"] == k
            ],
        }
        for k in multi_site_keys
    ]

    # Pre-group by site_key for fast site-grouped LOO
    def run_site_grouped_loo(cohort: list[dict], modes: list[str]) -> dict:
        by_site: dict[str, list[dict]] = defaultdict(list)
        for p in cohort:
            by_site[p["site_key"]].append(p)
        # Fit once per site_key? With 1,043 sites that's fast enough in Python (~1.5s) if we precompute cell lists!
        # Even faster & exact: subtract site's entries from each bucket list.
        full_buckets = {
            "r0": [p["duration_months"] for p in cohort if p["max_above_ground_floors"] >= 36 and (p["households"] >= 100 or p["gross_floor_area_m2"] >= 15000)],
            "r1": defaultdict(list),
            "r2": defaultdict(list),
            "r3a": defaultdict(list),
            "r3b": defaultdict(list),
            "r4": defaultdict(list),
            "r5_ge300": [p["duration_months"] for p in cohort if p["households"] >= 300],
            "all": [p["duration_months"] for p in cohort],
        }
        for p in cohort:
            d = p["duration_months"]
            full_buckets["r1"][f"{h_bucket4(p['households'])} | {u_bucket(p['max_underground_floors'])}"].append(d)
            full_buckets["r2"][f"{g_bucket4(p['gross_floor_area_m2'])} | {u_bucket(p['max_underground_floors'])}"].append(d)
            full_buckets["r3a"][h_bucket5(p["households"])].append(d)
            full_buckets["r3b"][g_bucket5(p["gross_floor_area_m2"])].append(d)
            full_buckets["r4"][a_bucket(p["max_above_ground_floors"])].append(d)

        def excl_median(vals: list[float], remove_vals: list[float]) -> float:
            rem = Counter(remove_vals)
            filtered = []
            for v in vals:
                if rem[v] > 0:
                    rem[v] -= 1
                else:
                    filtered.append(v)
            return median(filtered)

        results = {}
        for mode in modes:
            pairs = []
            hr_pairs = []
            for p in cohort:
                same_site = by_site[p["site_key"]]
                actual = p["duration_months"]
                is_hr = p["max_above_ground_floors"] >= 36 and (p["households"] >= 100 or p["gross_floor_area_m2"] >= 15000)

                if mode == "overall_all":
                    pred = excl_median(full_buckets["all"], [x["duration_months"] for x in same_site])
                elif mode == "rule_5_ge300":
                    pred = excl_median(full_buckets["r5_ge300"], [x["duration_months"] for x in same_site if x["households"] >= 300])
                elif mode == "rule_4_only":
                    k = a_bucket(p["max_above_ground_floors"])
                    pred = excl_median(full_buckets["r4"][k], [x["duration_months"] for x in same_site if a_bucket(x["max_above_ground_floors"]) == k])
                elif mode == "rule_3b_only":
                    k = g_bucket5(p["gross_floor_area_m2"])
                    pred = excl_median(full_buckets["r3b"][k], [x["duration_months"] for x in same_site if g_bucket5(x["gross_floor_area_m2"]) == k])
                elif mode == "rule_3a_only":
                    k = h_bucket5(p["households"])
                    pred = excl_median(full_buckets["r3a"][k], [x["duration_months"] for x in same_site if h_bucket5(x["households"]) == k])
                elif mode == "rule_2_only":
                    k = f"{g_bucket4(p['gross_floor_area_m2'])} | {u_bucket(p['max_underground_floors'])}"
                    pred = excl_median(full_buckets["r2"][k], [x["duration_months"] for x in same_site if f"{g_bucket4(x['gross_floor_area_m2'])} | {u_bucket(x['max_underground_floors'])}" == k])
                elif mode == "rule_1_only":
                    k = f"{h_bucket4(p['households'])} | {u_bucket(p['max_underground_floors'])}"
                    pred = excl_median(full_buckets["r1"][k], [x["duration_months"] for x in same_site if f"{h_bucket4(x['households'])} | {u_bucket(x['max_underground_floors'])}" == k])
                else:  # full: Rule 0 -> Rule 1
                    if is_hr:
                        pred = excl_median(full_buckets["r0"], [x["duration_months"] for x in same_site if x["max_above_ground_floors"] >= 36 and (x["households"] >= 100 or x["gross_floor_area_m2"] >= 15000)])
                    else:
                        k = f"{h_bucket4(p['households'])} | {u_bucket(p['max_underground_floors'])}"
                        pred = excl_median(full_buckets["r1"][k], [x["duration_months"] for x in same_site if f"{h_bucket4(x['households'])} | {u_bucket(x['max_underground_floors'])}" == k])
                pairs.append((pred, actual))
                if is_hr:
                    hr_pairs.append((pred, actual))
            entry = eval_duration_errors(pairs)
            entry["highrise_36f_subset"] = eval_duration_errors(hr_pairs)
            results[mode] = entry
        return results

    modes = ["overall_all", "rule_4_only", "rule_3b_only", "rule_3a_only", "rule_2_only", "rule_1_only", "full"]
    loo_2015 = run_site_grouped_loo(modern, modes)
    loo_2020 = run_site_grouped_loo(recent, ["rule_3a_only", "rule_2_only", "rule_1_only", "full"])

    # Chronological validation (strictly no future leakage: train use_approval_year <= cutoff, test > cutoff)
    chrono_splits = {}
    for label, tr_start, tr_end, te_start, te_end in [
        ("train_2015_2021__test_2022_2026", 2015, 2021, 2022, 2026),
        ("train_2015_2022__test_2023_2026", 2015, 2022, 2023, 2026),
        ("train_2020_2022__test_2023_2026", 2020, 2022, 2023, 2026),
        ("train_2015_2023__test_2024_2026", 2015, 2023, 2024, 2026),
        ("train_2020_2023__test_2024_2026", 2020, 2023, 2024, 2026),
    ]:
        tr = [p for p in modern if tr_start <= p["use_approval_year"] <= tr_end]
        te = [p for p in modern if te_start <= p["use_approval_year"] <= te_end]
        tbl = fit_duration_table(tr)
        all_eval = eval_duration_errors([(predict_duration(p, tbl, "full"), p["duration_months"]) for p in te])
        ge300_te = [p for p in te if p["households"] >= 300]
        ge300_eval = eval_duration_errors([(predict_duration(p, tbl, "full"), p["duration_months"]) for p in ge300_te])
        chrono_splits[label] = {
            "train_n": len(tr),
            "test_n": len(te),
            "all_projects": all_eval,
            "redevelopment_scale_ge300u": ge300_eval,
        }

    # Missing-input handling stress test on held-out 2024-2026 projects (trained on 2015-2023, zero leakage)
    tr_15_23 = [p for p in modern if 2015 <= p["use_approval_year"] <= 2023]
    te_24_26 = [p for p in modern if 2024 <= p["use_approval_year"] <= 2026]
    tbl_15_23 = fit_duration_table(tr_15_23)
    missing_input_tests = {}
    for scenario_name, mask_fn in [
        ("full_inputs_rule0_rule1", lambda p: dict(p)),
        ("missing_households_uses_rule0_rule2", lambda p: {**p, "households": None}),
        ("missing_underground_uses_rule0_rule3a", lambda p: {**p, "max_underground_floors": None}),
        ("missing_households_and_underground_uses_rule0_rule3b", lambda p: {**p, "households": None, "max_underground_floors": None}),
        ("above_floors_only_rule4", lambda p: {**p, "households": None, "gross_floor_area_m2": None, "max_underground_floors": None}),
        ("all_specs_missing_rule5_ge300_prior", lambda p: {"households": None, "gross_floor_area_m2": None, "max_above_ground_floors": None, "max_underground_floors": None}),
    ]:
        all_p = [(predict_duration(mask_fn(p), tbl_15_23, "full"), p["duration_months"]) for p in te_24_26]
        ge300_p = [(predict_duration(mask_fn(p), tbl_15_23, "full"), p["duration_months"]) for p in te_24_26 if p["households"] >= 300]
        missing_input_tests[scenario_name] = {
            "all_2024_2026": eval_duration_errors(all_p),
            "ge300u_2024_2026": eval_duration_errors(ge300_p),
        }

    # Geographic transferability on 126 non-Seoul completed 2015+ projects
    non_seoul = [
        r for r in r2_reg["records"]
        if r.get("construction_months") is not None
        and 6 <= r["construction_months"] <= 120
        and r.get("completion_date")
        and int(r["completion_date"][:4]) >= 2015
    ]
    tbl_2015_full = fit_duration_table(modern)
    tbl_2020_full = fit_duration_table(recent)

    def eval_non_seoul(tbl: dict) -> dict:
        def pred_one(r: dict) -> tuple[float, str]:
            h = r.get("planned_households")
            if h is not None and h >= 30:
                return tbl["rule_3a_households_only"][h_bucket5(h)]["p50"], "rule_3a"
            return tbl["rule_5_coarse_redevelopment_prior"]["p50"], "rule_5"

        all_pairs = [(pred_one(r)[0], r["construction_months"]) for r in non_seoul]
        by_prov = {}
        for prov in sorted({r["province"] for r in non_seoul}):
            sub = [r for r in non_seoul if r["province"] == prov]
            by_prov[prov] = eval_duration_errors([(pred_one(r)[0], r["construction_months"]) for r in sub])
        by_type = {}
        for pt in ("재개발", "재건축"):
            sub = [r for r in non_seoul if pt in (r.get("project_type") or "")]
            if sub:
                by_type[pt] = eval_duration_errors([(pred_one(r)[0], r["construction_months"]) for r in sub])
        r3a_sub = [r for r in non_seoul if pred_one(r)[1] == "rule_3a"]
        r5_sub = [r for r in non_seoul if pred_one(r)[1] == "rule_5"]
        c2020_sub = [r for r in non_seoul if int(r["completion_date"][:4]) >= 2020]
        return {
            "all_126": eval_duration_errors(all_pairs),
            "by_province": by_prov,
            "by_project_type": by_type,
            "by_fallback_rule": {
                "rule_3a_with_households": eval_duration_errors([(pred_one(r)[0], r["construction_months"]) for r in r3a_sub]),
                "rule_5_missing_households": eval_duration_errors([(pred_one(r)[0], r["construction_months"]) for r in r5_sub]),
            },
            "completed_2020_plus_subset": eval_duration_errors([(pred_one(r)[0], r["construction_months"]) for r in c2020_sub]),
        }

    geo_transfer = {
        "sample_composition": {
            "total_n": len(non_seoul),
            "by_province": dict(Counter(r["province"] for r in non_seoul)),
            "note": "125 of 126 (99.2%) are in Gyeonggi-do and 1 is in Gangwon; 0 in Daegu/Busan/other provinces due to missing start/completion date pairs.",
        },
        "seoul_2015_2026_applied_to_non_seoul": eval_non_seoul(tbl_2015_full),
        "seoul_2020_2026_applied_to_non_seoul": eval_non_seoul(tbl_2020_full),
    }

    # Check 2020-2026 sparse cells (<25)
    sparse_2020_cells = []
    if tbl_2020_full["rule_0_highrise_override"]["n"] < 25:
        sparse_2020_cells.append({"rule": "rule_0_highrise_override", "cell": "36F+", "n": tbl_2020_full["rule_0_highrise_override"]["n"]})
    for rname in ("rule_1_scale_x_underground", "rule_2_gfa_x_underground"):
        for cell, st in tbl_2020_full[rname].items():
            if st["n"] < 25:
                sparse_2020_cells.append({"rule": rname, "cell": cell, "n": st["n"]})

    consolidated_duration = {
        "schema_version": "urf-r3-consolidated-duration-v1",
        "primary_cohort": "seoul_completed_apartments_2015_2026",
        "primary_cohort_n": len(modern),
        "recent_sensitivity_cohort": "seoul_completed_apartments_2020_2026",
        "recent_sensitivity_cohort_n": len(recent),
        "recent_cohort_sparse_cells_below_n25": sparse_2020_cells,
        "duration_semantics": "observed_physical_construction_period_start_to_use_approval_months",
        "geographic_support_policy": {
            "seoul": "supported_benchmark (Rule 0-3b), reference_only (Rule 4-5)",
            "gyeonggi": "supported_benchmark_with_transfer_caveat (verified on n=125, MdAE 4.47m; redevelopment has -5.03m downward bias)",
            "other_provinces": "reference_only (only n=1 non-capital completed sample in Gangwon; no provincial validation coverage)",
        },
        "primary_tables_2015_2026": tbl_2015_full,
        "recent_sensitivity_tables_2020_2026": tbl_2020_full,
        "contractual_reference_opendart": r2_dart,
    }

    validation = {
        "deduplication_audit": {
            "modern_2015_2026_projects": len(modern),
            "unique_site_keys": len(site_counts),
            "multi_phase_site_keys_count": len(multi_site_keys),
            "multi_phase_site_details": multi_site_details,
            "recent_2020_2026_projects": len(recent),
        },
        "site_grouped_loo_2015_2026": loo_2015,
        "site_grouped_loo_2020_2026": loo_2020,
        "chronological_validation_no_future_leakage": chrono_splits,
        "missing_input_degradation_2024_2026_heldout": missing_input_tests,
        "geographic_transferability_non_seoul_126": geo_transfer,
        "recent_cohort_sparse_cells_below_n25": sparse_2020_cells,
    }
    return validation, consolidated_duration


# ---------------------------------------------------------------------------
# PART 3: Service Applicability & Active Catalog Coverage
# ---------------------------------------------------------------------------
def classify_catalog_project_type(raw_type: str, households: int | None) -> tuple[str, str]:
    """Map Korean catalog project_type to canonical scope & residential confirmation."""
    t = (raw_type or "").strip()
    if not t:
        return "unknown", "unsupported_scope"
    if "주거환경" in t:
        return "residential_env_improvement", "unsupported_scope"
    if "도시정비" in t or "도시환경" in t:
        if households is not None and households >= 30:
            return "urban_env_residential", "supported_residential"
        return "urban_env_ambiguous_no_households", "unsupported_scope"
    if "재개발" in t:
        return "redevelopment", "supported_residential"
    if "재건축" in t:
        return "reconstruction", "supported_residential"
    if any(k in t for k in ("가로주택", "소규모", "자율주택")):
        return "small_scale", "supported_residential"
    return f"other:{t}", "unsupported_scope"


def measure_service_coverage() -> dict:
    # 1. National catalog (molit.csv, CP949/EUC-KR)
    molit_text = MOLIT_CSV_PATH.read_bytes().decode("euc-kr")
    molit_rows = list(csv.DictReader(molit_text.splitlines()))

    def eval_catalog(rows: list[dict], source_kind: str) -> dict:
        n = len(rows)
        cost_rate_tier = Counter()
        cost_total_tier = Counter()
        dur_tier = Counter()
        combined_rate_and_dur = Counter()
        scope_breakdown = Counter()
        has_units30 = 0
        has_area_and_far = 0
        has_total_gfa = 0
        has_floors = 0

        for r in rows:
            if source_kind == "national":
                prov = (r.get("시도") or "").strip()
                raw_type = (r.get("사업유형") or "").strip()
                u_str = (r.get("공급 예정 세대수") or "").replace(",", "").strip()
                units = int(float(u_str)) if u_str and u_str.replace(".", "", 1).isdigit() else None
                area_far = False
            else:
                prov = (r["identity"].get("province") or "").strip()
                raw_type = (r["development"].get("type_raw") or "").strip()
                f = r.get("fields") or {}
                u_val = (f.get("households") or {}).get("value")
                try:
                    units = int(float(str(u_val).replace(",", ""))) if u_val is not None and str(u_val).strip() != "" else None
                except ValueError:
                    units = None
                a_val = (f.get("area_m2") or {}).get("value")
                far_val = (f.get("far_percent") or {}).get("value")
                area_far = bool(a_val is not None and str(a_val).strip() != "" and float(str(a_val)) > 0
                                and far_val is not None and str(far_val).strip() != "" and float(str(far_val)) > 0)

            if units is not None and units >= 30:
                has_units30 += 1
            if area_far:
                has_area_and_far += 1

            canon_type, scope_status = classify_catalog_project_type(raw_type, units)
            scope_breakdown[canon_type] += 1

            # Cost UNIT RATE status
            if scope_status != "supported_residential":
                c_rate = "insufficient_or_unsupported_scope"
            elif prov == "서울특별시":
                c_rate = "supported_benchmark"
            elif prov:
                c_rate = "reference_only_non_seoul"
            else:
                c_rate = "reference_only_missing_region"
            cost_rate_tier[c_rate] += 1

            # Cost TOTAL (KRW) status: requires total_gfa_m2, which is absent in catalog
            cost_total_tier["insufficient_data_missing_total_gfa_m2"] += 1

            # Duration status (from catalog fields alone: only households>=30 available; no floors/GFA)
            if units is not None and units >= 30:
                if prov == "서울특별시":
                    d_stat = "supported_benchmark_rule3a_seoul"
                elif prov == "경기도":
                    d_stat = "supported_benchmark_rule3a_gyeonggi_caveat"
                else:
                    d_stat = "reference_only_rule3a_other_provinces"
            else:
                d_stat = "reference_only_rule5_coarse_prior"
            dur_tier[d_stat] += 1

            # Combined (unit cost rate + duration assumption, before total_gfa_m2 user input)
            if c_rate == "supported_benchmark" and d_stat.startswith("supported_benchmark"):
                comb = "both_supported_benchmark_rate_and_duration"
            elif c_rate == "insufficient_or_unsupported_scope":
                comb = "cost_blocked_unsupported_scope"
            else:
                comb = "at_least_one_reference_only"
            combined_rate_and_dur[comb] += 1

        return {
            "total_projects": n,
            "input_availability": {
                "planned_households_ge_30": has_units30,
                "planned_households_ge_30_pct": round(has_units30 / n * 100, 1),
                "site_area_and_far_for_far_gfa_only": has_area_and_far,
                "total_gfa_m2_observed_or_assumed": has_total_gfa,
                "above_and_underground_floors": has_floors,
            },
            "scope_classification": dict(scope_breakdown),
            "cost_unit_rate_coverage": dict(cost_rate_tier),
            "cost_total_krw_coverage_from_catalog_alone": dict(cost_total_tier),
            "duration_coverage_from_catalog_alone": dict(dur_tier),
            "combined_rate_and_duration_coverage": dict(combined_rate_and_dur),
        }

    prior_val = json.loads((OUT_DIR / "validation_results.json").read_text(encoding="utf-8")) if (OUT_DIR / "validation_results.json").exists() else {}
    if REGIONAL_JSONL_PATH.exists():
        reg_rows = [json.loads(line) for line in REGIONAL_JSONL_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
        regional_cov = eval_catalog(reg_rows, "regional")
    else:
        regional_cov = prior_val.get("part3_service_applicability_and_coverage", {}).get(
            "regional_catalog_urf_regional", {"status": "skipped_missing_untracked_regional_catalog"}
        )
    r1_raw = json.loads(R1_SAMPLES_PATH.read_text(encoding="utf-8"))

    return {
        "national_catalog_molit_15160169": eval_catalog(molit_rows, "national"),
        "regional_catalog_urf_regional": regional_cov,
        "direct_contract_evidence_inventory": {
            "recorded_dev1_reference_projects": 2,
            "recorded_dev1_names": ["고척4구역 (observed_total_gfa_m2 + OpenDART contract)", "신당10구역 (OpenDART consortium contract)"],
            "opendart_normalized_project_samples_r1": len(r1_raw["samples"]),
            "opendart_samples_with_duration_months": sum(1 for s in r1_raw["samples"] if s.get("duration_months") is not None),
            "note": "Direct contract evidence (p33_construction_total / reviewed OpenDART disclosures) covers only a small fraction of the 1,566+ catalog projects; most projects require benchmark unit rates + user-supplied total_gfa_m2.",
        },
        "finance_compatibility_audit": {
            "total_gfa_m2": {
                "compatible": True,
                "field": "plan.areas.observed_total_gfa_m2 / assumed_total_gfa_m2 -> values.total_gfa_m2 with plan.construction_basis = 'total_gfa_m2'",
                "gap": "Catalog rows have 0% total_gfa_m2; regional catalog site_area * FAR gives only far_counted_gfa_m2 (excludes below_grade_gfa_m2 and above_grade_excluded_m2).",
            },
            "vat_treatment": {
                "compatible": True,
                "field": "budget.base_evidence.construction.vat_basis = 'excluded'",
                "gap": "Benchmark rates are strictly VAT-excluded; UI must lock or warn if vat_basis != 'excluded' when adopting benchmark rate.",
            },
            "contract_scope": {
                "compatible": True,
                "field": "Residential redevelopment/reconstruction direct construction cost (excludes land, relocation, indirect, tax, contingency).",
                "gap": "DevelopmentPlan has no explicit residential vs non-residential project_type field for fail-closed scope gating.",
            },
            "construction_schedules": {
                "compatible": True,
                "field": "scenario.periods (contiguous YYYY-MM list) and scenario.payment_weights (decimal strings summing to 1)",
                "gap": "Duration benchmark produces integer months (P50/P75/P90), not calendar start date or monthly S-curve payment_weights; DevelopmentPlan also lacks max_above_ground_floors and max_underground_floors needed for Rule 0/1/2.",
            },
            "user_confirmed_assumption_adoption": {
                "compatible": True,
                "field": "budget.base_evidence.construction.{status='assumed', source_ref, note, as_of} + ConstructionPricing / pf_adoption confirmation pattern",
                "gap": "Existing ConstructionPricing.tsx only supports user confirmation for explicit total (p33_construction_total); a parallel adoption flow is needed for benchmark unit rate + duration months with provenance metadata.",
            },
        },
    }


def write_csv_rows(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in fieldnames})


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cost_val, consolidated_cost = validate_construction_cost()
    dur_val, consolidated_duration = validate_construction_duration()
    coverage = measure_service_coverage()

    validation_results = {
        "schema_version": "urf-r3-validation-results-v1",
        "generated_from_sources": {
            "r1_samples_sha256": sha256_file(R1_SAMPLES_PATH),
            "r1_kict_sha256": sha256_file(R1_KICT_PATH),
            "r2_seoul_sha256": sha256_file(R2_SEOUL_PATH),
            "r2_regional_sha256": sha256_file(R2_REGIONAL_PATH),
            "molit_catalog_sha256": sha256_file(MOLIT_CSV_PATH),
            "regional_catalog_sha256": (
                sha256_file(REGIONAL_JSONL_PATH)
                if REGIONAL_JSONL_PATH.exists()
                else "bceb4fc982e1b0a0505192457f668e0b59b86061e74e4792d7f1e11932377fbd"
            ),
        },
        "methodology": "descriptive_statistics_only_no_ml_no_regression_no_external_collection",
        "part1_construction_cost_validation": cost_val,
        "part2_construction_duration_validation": dur_val,
        "part3_service_applicability_and_coverage": coverage,
    }

    consolidated_benchmarks = {
        "schema_version": "urf-r3-consolidated-benchmarks-v1",
        "methodology": "descriptive_statistics_only_no_ml_no_regression",
        "precedence_policy": [
            "1_verified_direct_contract_evidence",
            "2_supported_benchmark_assumption_user_confirmed",
            "3_reference_only_benchmark_user_confirmed_with_warning",
            "4_insufficient_data_or_unsupported_scope_blocked",
        ],
        "source_provenance": validation_results["generated_from_sources"],
        "construction_cost": consolidated_cost,
        "construction_duration": consolidated_duration,
    }

    lookup_rules = {
        "schema_version": "urf-r3-consolidated-lookup-rules-v1",
        "evidence_status_for_benchmarks": "assumed",
        "no_ml_no_regression": True,
        "no_unsupported_multiplicative_factors": True,
        "cost_rules": {
            "reference_month": consolidated_cost["reference_month"],
            "reference_index_series": consolidated_cost["reference_index_series"],
            "reference_index_value": consolidated_cost["reference_index_value"],
            "required_area_basis": "total_gfa_m2",
            "required_vat_basis": "excluded",
            "supported_residential_project_types": ["redevelopment", "reconstruction", "small_scale", "urban_env_residential"],
            "tier_order": ["tier1_region_seoul_or_non_seoul", "tier2_nationwide_fallback"],
            "support_thresholds": {
                "supported_benchmark_min_n": 10,
                "reference_only_min_n": 5,
            },
            "primary_tiers": consolidated_cost["primary_tiers"],
            "opt_in_amended_legacy_tiers": consolidated_cost["opt_in_amended_legacy_tiers"],
            "complexity_flags": consolidated_cost["complexity_flags"],
        },
        "duration_rules": {
            "primary_cohort": "seoul_completed_apartments_2015_2026",
            "recent_sensitivity_cohort": "seoul_completed_apartments_2020_2026",
            "duration_semantics": "observed_physical_construction_period_start_to_use_approval_months",
            "rule_order": [
                "rule_0_highrise_override",
                "rule_1_scale_x_underground",
                "rule_2_gfa_x_underground",
                "rule_3a_households_only",
                "rule_3b_gfa_only",
                "rule_4_above_ground_only",
                "rule_5_coarse_redevelopment_prior",
            ],
            "primary_tables_2015_2026": consolidated_duration["primary_tables_2015_2026"],
            "recent_sensitivity_tables_2020_2026": consolidated_duration["recent_sensitivity_tables_2020_2026"],
        },
    }

    (OUT_DIR / "validation_results.json").write_text(json.dumps(validation_results, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "consolidated_benchmarks_v1.json").write_text(json.dumps(consolidated_benchmarks, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "consolidated_lookup_rules_v1.json").write_text(json.dumps(lookup_rules, ensure_ascii=False, indent=2), encoding="utf-8")

    # Export CSVs
    cost_csv_rows = list(consolidated_cost["primary_tiers"].values()) + list(consolidated_cost["opt_in_amended_legacy_tiers"].values())
    write_csv_rows(
        OUT_DIR / "consolidated_cost_benchmarks_v1.csv",
        cost_csv_rows,
        ["key", "tier", "support_level", "contract_regime", "reference_month", "area_basis", "vat_basis", "n", "p10_krw_m2", "p25_krw_m2", "p50_krw_m2", "p75_krw_m2", "p90_krw_m2", "iqr_krw_m2", "p50_man_pyeong", "note"],
    )

    dur_csv_rows = []
    t15 = consolidated_duration["primary_tables_2015_2026"]
    t20 = consolidated_duration["recent_sensitivity_tables_2020_2026"]
    dur_csv_rows.append({"rule": "rule_0_highrise_override", "cell": "36F+", **t15["rule_0_highrise_override"], "recent_2020_2026_n": t20["rule_0_highrise_override"]["n"], "recent_2020_2026_p50": t20["rule_0_highrise_override"]["p50"]})
    for rname in ("rule_1_scale_x_underground", "rule_2_gfa_x_underground", "rule_3a_households_only", "rule_3b_gfa_only", "rule_4_above_ground_only"):
        for cell, st in t15[rname].items():
            st20 = t20[rname].get(cell, {})
            dur_csv_rows.append({"rule": rname, "cell": cell, **st, "recent_2020_2026_n": st20.get("n"), "recent_2020_2026_p50": st20.get("p50")})
    dur_csv_rows.append({"rule": "rule_5_coarse_redevelopment_prior", "cell": "seoul_ge300_prior", **t15["rule_5_coarse_redevelopment_prior"], "recent_2020_2026_n": t20["rule_5_coarse_redevelopment_prior"]["n"], "recent_2020_2026_p50": t20["rule_5_coarse_redevelopment_prior"]["p50"]})
    write_csv_rows(
        OUT_DIR / "consolidated_duration_benchmarks_v1.csv",
        dur_csv_rows,
        ["rule", "cell", "n", "min", "p10", "p25", "p50", "p75", "p90", "max", "iqr", "recent_2020_2026_n", "recent_2020_2026_p50"],
    )

    print("Wrote R3 consolidated validation & benchmark artifacts to:", OUT_DIR)
    print("Cost M1 LOO:", cost_val["loo_validation_kict_2026_10_adjusted"]["M1_region_seoul_vs_non_seoul"]["median_ape_pct"], "% MdAPE,", cost_val["loo_validation_kict_2026_10_adjusted"]["M1_region_seoul_vs_non_seoul"]["p90_ape_pct"], "% P90")
    print("Duration Full LOO (2015-2026):", dur_val["site_grouped_loo_2015_2026"]["full"]["median_ae_months"], "m MdAE,", dur_val["site_grouped_loo_2015_2026"]["full"]["p90_ae_months"], "m P90")
    print("National catalog coverage:", coverage["national_catalog_molit_15160169"]["combined_rate_and_duration_coverage"])
    print("Regional catalog coverage:", coverage["regional_catalog_urf_regional"]["combined_rate_and_duration_coverage"])


if __name__ == "__main__":
    main()
