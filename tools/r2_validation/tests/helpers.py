from domain.screening.r2_engine import Area, Evidence, RuleDefinition, ScreeningInput


def baseline(rule_id="SC-03"):
    """Invented controls. No official or real-site evidence is implied."""
    numerator = "building_footprint_m2" if rule_id == "SC-03" else "far_counted_gfa_m2"
    roles = ("national_law", "ordinance", "plan_chain", "area_definition", "exceptions", "transitional_provisions")
    evidence = tuple(Evidence(eid, "https://example.invalid/fixture/" + eid, "synthetic control", "a" * 64,
                              "2026-11-05", "2026-11-05T00:00:00+00:00", "observed", "synthetic:control", "plan-1")
                     for eid in roles + ("area", "footprint", "far"))
    rule = RuleDefinition(rule_id, "fixture-1", "11530", "housing_redevelopment", "synthetic:control",
                          ("synthetic:parcel",), ("synthetic:single-zone",), "plan-1", "fixture-notice-1",
                          "2026-11-01", None, "2026-11-05", "30" if rule_id == "SC-03" else "270",
                          numerator, "legal_site_area_m2", "fixture-area-v1", roles,
                          tuple((x, x) for x in roles), "fixture-author", "2026-11-05", "synthetic")
    data = ScreeningInput("synthetic:control", ("synthetic:parcel",), "11530", "housing_redevelopment",
                          ("synthetic:single-zone",), "plan-1", "site-1", "2026-11-05",
                          {"legal_site_area_m2": Area("1000", "m2", "area", "fixture-area-v1"),
                           numerator: Area("299.9" if rule_id == "SC-03" else "2699", "m2", "footprint" if rule_id == "SC-03" else "far", "fixture-area-v1")},
                          evidence, "complete", "none_confirmed")
    return rule, data
