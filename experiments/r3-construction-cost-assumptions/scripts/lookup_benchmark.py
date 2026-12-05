"""Reference hierarchical classification & fallback resolver for Finance construction cost assumptions.

Research-only R3 validation helper. Does NOT activate production rules or assert legal/financial approval.
"""
from __future__ import annotations

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

SUPPORTED_RESIDENTIAL_TYPES = {
    "redevelopment",
    "reconstruction",
    "urban_env_residential",
    "small_scale",
}


def map_region(province: str | None) -> str:
    if not province:
        return "unknown"
    p = province.strip()
    if p in ("서울특별시", "서울", "seoul"):
        return "seoul"
    return "non_seoul"


def resolve_assumption(
    *,
    province: str | None,
    project_type: str | None,
    above_floors: int | None = None,
    below_floors: int | None = None,
    contract_regime: str = "new_2024_2026",
    rules_path: Path | None = None,
) -> dict:
    """Resolve a descriptive construction cost assumption (KRW/m2 of total_gfa_m2, VAT excluded, 2026-10)."""
    rules = json.loads((rules_path or (DATA_DIR / "fallback_rules_v1.json")).read_text(encoding="utf-8"))
    trace: list[str] = []

    if project_type not in SUPPORTED_RESIDENTIAL_TYPES:
        return {
            "status": "unsupported_scope",
            "reason": f"unsupported_or_non_residential_project_type:{project_type}",
            "benchmark": None,
            "fallback_trace": [f"rejected_scope:{project_type}"],
            "evidence_status": "unknown",
        }

    region = map_region(province)
    complexity_flags = []
    if above_floors is not None and above_floors >= 35:
        complexity_flags.append("high_rise_ge_35f_consider_p75_stress")
    if below_floors is not None and below_floors >= 5:
        complexity_flags.append("deep_basement_ge_5f_consider_p75_stress")

    if contract_regime == "amended_legacy_2024_2026":
        leg = rules["opt_in_amended_legacy_tiers"]
        if region in leg:
            trace.append(f"matched_opt_in_legacy_tier2:{region}")
            selected = leg[region]
        else:
            trace.append(f"fallback_opt_in_legacy_tier3:nationwide(region={region})")
            selected = leg["nationwide"]
        return {
            "status": "resolved_assumed_benchmark",
            "selected_tier": selected["tier"],
            "selected_key": selected["key"],
            "contract_regime": contract_regime,
            "benchmark": selected,
            "complexity_flags": complexity_flags,
            "fallback_trace": trace,
            "evidence_status": "assumed",
        }

    if contract_regime != "new_2024_2026":
        return {
            "status": "unsupported_regime",
            "reason": f"unsupported_contract_regime:{contract_regime}",
            "benchmark": None,
            "fallback_trace": [f"rejected_regime:{contract_regime}"],
            "evidence_status": "unknown",
        }

    tiers = rules["primary_new_contract_tiers"]
    # Tier 1: region x project_type (only if n >= min_sample_threshold)
    t1_key = f"{region}__{project_type}"
    if region != "unknown" and t1_key in tiers["tier1_region_x_type"]:
        selected = tiers["tier1_region_x_type"][t1_key]
        trace.append(f"matched_tier1:{t1_key}(n={selected['n']})")
    else:
        trace.append(f"tier1_skipped_or_insufficient:{t1_key}")
        # Tier 2: region
        if region in tiers["tier2_region"]:
            selected = tiers["tier2_region"][region]
            trace.append(f"matched_tier2:{region}(n={selected['n']})")
        else:
            trace.append(f"tier2_skipped:{region}")
            # Tier 3: nationwide
            selected = tiers["tier3_nationwide"]
            trace.append(f"matched_tier3:nationwide(n={selected['n']})")

    return {
        "status": "resolved_assumed_benchmark",
        "selected_tier": selected["tier"],
        "selected_key": selected["key"],
        "contract_regime": contract_regime,
        "benchmark": selected,
        "complexity_flags": complexity_flags,
        "fallback_trace": trace,
        "evidence_status": "assumed",
    }


if __name__ == "__main__":
    for case in [
        {"province": "서울특별시", "project_type": "redevelopment", "above_floors": 35, "below_floors": 4},
        {"province": "서울특별시", "project_type": "reconstruction"},
        {"province": "서울특별시", "project_type": "urban_env_residential"},
        {"province": "부산광역시", "project_type": "redevelopment"},
        {"province": None, "project_type": "reconstruction"},
        {"province": "서울특별시", "project_type": "non_residential_urban_env"},
    ]:
        res = resolve_assumption(**case)
        b = res.get("benchmark") or {}
        print(case, "->", res["status"], res.get("selected_key"), "P50=", b.get("p50_krw_m2"), "trace=", res["fallback_trace"])
