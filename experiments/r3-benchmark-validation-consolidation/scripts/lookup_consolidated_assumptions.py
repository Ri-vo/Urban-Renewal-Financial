"""Deterministic consolidated lookup for Finance construction cost and duration assumptions.

Research-only R3 specification implementation. Does NOT modify production services or assert legal/financial approval.
Precedence:
  1. Verified project-specific direct contract evidence (always wins)
  2. Supported benchmark assumption (evidence.status = 'assumed', requires user confirmation)
  3. Reference-only benchmark (evidence.status = 'assumed', explicit warning required)
  4. Insufficient data / unsupported scope (fail-closed, value = None, status = 'unknown')
"""
from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DEFAULT_RULES_PATH = DATA_DIR / "consolidated_lookup_rules_v1.json"

SUPPORTED_RESIDENTIAL_TYPES = {
    "redevelopment",
    "reconstruction",
    "small_scale",
    "urban_env_residential",
}


def load_rules(rules_path: Path | None = None) -> dict:
    return json.loads((rules_path or DEFAULT_RULES_PATH).read_text(encoding="utf-8"))


def normalize_province(province: str | None) -> str:
    if not province:
        return "unknown"
    p = province.strip()
    if p in ("서울특별시", "서울", "seoul"):
        return "seoul"
    if p in ("경기도", "경기", "gyeonggi"):
        return "gyeonggi"
    return "other_province"


def map_cost_region(province: str | None) -> str:
    norm = normalize_province(province)
    if norm == "unknown":
        return "unknown"
    return "seoul" if norm == "seoul" else "non_seoul"


def _h_bucket4(h: int) -> str:
    return "small_30_99" if h < 100 else "mid_small_100_299" if h < 300 else "mid_large_300_999" if h < 1000 else "mega_1000_plus"


def _h_bucket5(h: int) -> str:
    return "30-99" if h < 100 else "100-299" if h < 300 else "300-499" if h < 500 else "500-999" if h < 1000 else "1000+"


def _g_bucket4(g: float) -> str:
    return "<15k_m2" if g < 15000 else "15k-50k_m2" if g < 50000 else "50k-150k_m2" if g < 150000 else "150k+_m2"


def _g_bucket5(g: float) -> str:
    return "<15k_m2" if g < 15000 else "15k-50k_m2" if g < 50000 else "50k-100k_m2" if g < 100000 else "100k-200k_m2" if g < 200000 else "200k+_m2"


def _a_bucket(a: int) -> str:
    return "5-15F" if a <= 15 else "16-25F" if a <= 25 else "26-35F" if a <= 35 else "36F+"


def resolve_cost_assumption(
    *,
    province: str | None,
    project_type: str | None,
    total_gfa_m2: float | int | str | None = None,
    above_floors: int | None = None,
    below_floors: int | None = None,
    contract_regime: str = "new_2024_2026",
    direct_contract: dict | None = None,
    rules: dict | None = None,
) -> dict:
    """Resolve construction cost assumption with direct-contract precedence and fail-closed scope gating."""
    if direct_contract and direct_contract.get("verified") is True and direct_contract.get("total_amount_krw") is not None:
        vat_basis = direct_contract.get("vat_basis")
        if vat_basis in ("included", "excluded"):
            return {
                "classification": "direct_contract_evidence",
                "evidence_status": "observed",
                "requires_user_confirmation": True,
                "pricing_mode": "explicit_document_total",
                "total_construction_cost_krw": int(direct_contract["total_amount_krw"]),
                "unit_rate_p50_krw_m2": None,
                "vat_basis": vat_basis,
                "area_basis": "disclosed_whole_contract",
                "source_ref": direct_contract.get("source_url") or direct_contract.get("document_id"),
                "as_of": direct_contract.get("reference_date"),
                "warnings": [],
                "fallback_trace": ["matched_verified_direct_contract_evidence"],
            }

    r = (rules or load_rules())["cost_rules"]

    if project_type not in SUPPORTED_RESIDENTIAL_TYPES:
        return {
            "classification": "insufficient_data",
            "evidence_status": "unknown",
            "reason": f"unsupported_or_ambiguous_scope:{project_type}",
            "pricing_mode": None,
            "unit_rate_p50_krw_m2": None,
            "total_construction_cost_krw": None,
            "vat_basis": r["required_vat_basis"],
            "area_basis": r["required_area_basis"],
            "warnings": ["Residential redevelopment/reconstruction benchmark cannot be applied to non-residential or ambiguous scope."],
            "fallback_trace": [f"blocked_scope:{project_type}"],
        }

    region = map_cost_region(province)
    warnings: list[str] = []
    trace: list[str] = []

    if above_floors is not None and above_floors >= 35:
        warnings.append("high_rise_ge_35f_consider_p75_stress")
    if below_floors is not None and below_floors >= 5:
        warnings.append("deep_basement_ge_5f_consider_p75_stress")

    if contract_regime == "amended_legacy_2024_2026":
        table = r["opt_in_amended_legacy_tiers"]
        key = region if region in table else "nationwide"
        selected = table[key]
        trace.append(f"matched_opt_in_legacy:{key}(n={selected['n']})")
        warnings.append("opt_in_amended_legacy_regime_not_for_new_contracts")
    elif contract_regime == "new_2024_2026":
        table = r["primary_tiers"]
        if region in ("seoul", "non_seoul"):
            selected = table[region]
            trace.append(f"matched_tier1_region:{region}(n={selected['n']})")
            if region == "non_seoul":
                warnings.append("limited_non_seoul_sample_n7_mostly_gyeonggi_incheon")
        else:
            selected = table["nationwide"]
            trace.append(f"fallback_tier2_nationwide:region_unknown(n={selected['n']})")
            warnings.append("missing_region_nationwide_fallback")
    else:
        return {
            "classification": "insufficient_data",
            "evidence_status": "unknown",
            "reason": f"unsupported_contract_regime:{contract_regime}",
            "pricing_mode": None,
            "unit_rate_p50_krw_m2": None,
            "total_construction_cost_krw": None,
            "vat_basis": r["required_vat_basis"],
            "area_basis": r["required_area_basis"],
            "warnings": [],
            "fallback_trace": [f"blocked_regime:{contract_regime}"],
        }

    total_krw = None
    total_status = "insufficient_data_missing_total_gfa_m2"
    if total_gfa_m2 is not None:
        gfa_dec = Decimal(str(total_gfa_m2))
        if gfa_dec > 0:
            total_krw = int((gfa_dec * Decimal(str(selected["p50_krw_m2"]))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            total_status = "computed_from_total_gfa_m2"
    else:
        warnings.append("total_gfa_m2_required_for_direct_construction_cost_krw")

    return {
        "classification": selected["support_level"],
        "evidence_status": "assumed",
        "requires_user_confirmation": True,
        "pricing_mode": "c1_total_gfa_times_benchmark_rate",
        "selected_tier": selected["tier"],
        "selected_key": selected["key"],
        "contract_regime": contract_regime,
        "reference_month": selected["reference_month"],
        "reference_index_series": selected["reference_index_series"],
        "reference_index_value": selected["reference_index_value"],
        "area_basis": selected["area_basis"],
        "vat_basis": selected["vat_basis"],
        "sample_n": selected["n"],
        "unit_rate_p10_krw_m2": selected["p10_krw_m2"],
        "unit_rate_p25_krw_m2": selected["p25_krw_m2"],
        "unit_rate_p50_krw_m2": selected["p50_krw_m2"],
        "unit_rate_p75_krw_m2": selected["p75_krw_m2"],
        "unit_rate_p90_krw_m2": selected["p90_krw_m2"],
        "total_construction_cost_krw": total_krw,
        "total_cost_status": total_status,
        "warnings": warnings,
        "fallback_trace": trace,
    }


def resolve_duration_assumption(
    *,
    province: str | None = None,
    households: int | None = None,
    total_gfa_m2: float | None = None,
    above_floors: int | None = None,
    below_floors: int | None = None,
    direct_contract: dict | None = None,
    rules: dict | None = None,
) -> dict:
    """Resolve physical construction duration (months) with direct-contract precedence and geographic support tags."""
    if direct_contract and direct_contract.get("verified") is True and direct_contract.get("duration_months") is not None:
        return {
            "classification": "direct_contract_evidence",
            "evidence_status": "observed",
            "requires_user_confirmation": True,
            "rule_id": "direct_contract",
            "cell_key": "contract_disclosed",
            "duration_semantics": "contractual_construction_period_months",
            "base_months_p50": float(direct_contract["duration_months"]),
            "base_months_rounded": round(float(direct_contract["duration_months"])),
            "source_ref": direct_contract.get("source_url") or direct_contract.get("document_id"),
            "as_of": direct_contract.get("reference_date"),
            "warnings": [],
            "fallback_trace": ["matched_verified_direct_contract_duration"],
        }

    d = (rules or load_rules())["duration_rules"]
    t15 = d["primary_tables_2015_2026"]
    t20 = d["recent_sensitivity_tables_2020_2026"]
    prov_norm = normalize_province(province)

    h = households if isinstance(households, int) and households > 0 else None
    g = float(total_gfa_m2) if total_gfa_m2 is not None and float(total_gfa_m2) > 0 else None
    a = above_floors if isinstance(above_floors, int) and above_floors > 0 else None
    u = below_floors if isinstance(below_floors, int) and below_floors >= 0 else None
    u_tier = ("B3+" if u >= 3 else "B0-B2") if u is not None else None

    if a is not None and a >= 36 and ((h is not None and h >= 100) or (g is not None and g >= 15000)):
        rule_id, cell_key = "rule_0_highrise_override", "36F+"
        st15, st20 = t15[rule_id], t20[rule_id]
        specificity = "high"
    elif h is not None and h >= 30 and u_tier is not None:
        rule_id, cell_key = "rule_1_scale_x_underground", f"{_h_bucket4(h)} | {u_tier}"
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = "high"
    elif g is not None and u_tier is not None:
        rule_id, cell_key = "rule_2_gfa_x_underground", f"{_g_bucket4(g)} | {u_tier}"
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = "high"
    elif h is not None and h >= 30:
        rule_id, cell_key = "rule_3a_households_only", _h_bucket5(h)
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = "medium"
    elif g is not None:
        rule_id, cell_key = "rule_3b_gfa_only", _g_bucket5(g)
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = "medium"
    elif a is not None and a >= 5:
        rule_id, cell_key = "rule_4_above_ground_only", _a_bucket(a)
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = "low_medium"
    else:
        rule_id, cell_key = "rule_5_coarse_redevelopment_prior", "seoul_2015_2026_ge300"
        st15, st20 = t15[rule_id], t20[rule_id]
        specificity = "low"

    warnings: list[str] = []
    if specificity in ("low_medium", "low"):
        classification = "reference_only"
        warnings.append(f"low_specificity_fallback:{rule_id}")
    elif prov_norm == "seoul":
        classification = "supported_benchmark"
    elif prov_norm == "gyeonggi":
        classification = "supported_benchmark"
        warnings.append("gyeonggi_transfer_caveat_redevelopment_bias_minus_5m")
    else:
        classification = "reference_only"
        warnings.append("outside_seoul_gyeonggi_unvalidated_region")

    if st20["n"] < 25:
        warnings.append(f"recent_2020_2026_cell_sparse_n{st20['n']}")

    return {
        "classification": classification,
        "evidence_status": "assumed",
        "requires_user_confirmation": True,
        "rule_id": rule_id,
        "cell_key": cell_key,
        "specificity": specificity,
        "primary_cohort": d["primary_cohort"],
        "recent_sensitivity_cohort": d["recent_sensitivity_cohort"],
        "duration_semantics": d["duration_semantics"],
        "sample_n": st15["n"],
        "p10_months": st15["p10"],
        "p25_months": st15["p25"],
        "base_months_p50": st15["p50"],
        "base_months_rounded": round(st15["p50"]),
        "p75_months": st15["p75"],
        "p90_months": st15["p90"],
        "recent_2020_2026_n": st20["n"],
        "recent_2020_2026_p50_months": st20["p50"],
        "recent_2020_2026_p75_months": st20["p75"],
        "warnings": warnings,
        "fallback_trace": [f"matched_{rule_id}:{cell_key}(n={st15['n']})"],
    }


def resolve_combined_assumptions(**kwargs) -> dict:
    """Resolve both construction cost and duration assumptions and compute combined readiness."""
    rules = kwargs.pop("rules", None) or load_rules()
    cost = resolve_cost_assumption(
        province=kwargs.get("province"),
        project_type=kwargs.get("project_type"),
        total_gfa_m2=kwargs.get("total_gfa_m2"),
        above_floors=kwargs.get("above_floors"),
        below_floors=kwargs.get("below_floors"),
        contract_regime=kwargs.get("contract_regime", "new_2024_2026"),
        direct_contract=kwargs.get("direct_cost_contract"),
        rules=rules,
    )
    duration = resolve_duration_assumption(
        province=kwargs.get("province"),
        households=kwargs.get("households"),
        total_gfa_m2=kwargs.get("total_gfa_m2"),
        above_floors=kwargs.get("above_floors"),
        below_floors=kwargs.get("below_floors"),
        direct_contract=kwargs.get("direct_duration_contract"),
        rules=rules,
    )
    rank = {
        "direct_contract_evidence": 3,
        "supported_benchmark": 2,
        "reference_only": 1,
        "insufficient_data": 0,
    }
    combined_rank = min(rank[cost["classification"]], rank[duration["classification"]])
    inv = {v: k for k, v in rank.items()}
    return {
        "combined_classification": inv[combined_rank],
        "cost": cost,
        "duration": duration,
    }
