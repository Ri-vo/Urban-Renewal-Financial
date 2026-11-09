"""Fixed fictional SP2 shapes for isolated same-origin MapLibre technical replay.

No user-provided geometry, source reads, real project IDs, API keys, or outside calls.
"""
from copy import deepcopy

from .project_reference import synthetic_reference_bundle, ReferenceBlocked

SITE = "mock:sp2:alpha"
SNAPSHOT = "sp2-synthetic-v1"
POLYGON = {"type": "Polygon", "coordinates": [[
    [126.80, 37.40], [126.86, 37.40], [126.86, 37.46],
    [126.80, 37.46], [126.80, 37.40],
]]}
CONCAVE = {"type": "Polygon", "coordinates": [[
    [126.80, 37.40], [126.86, 37.40], [126.86, 37.41],
    [126.81, 37.41], [126.81, 37.46], [126.80, 37.46], [126.80, 37.40],
]]}
MULTIPOLYGON = {"type": "MultiPolygon", "coordinates": [
    POLYGON["coordinates"], [[
        [126.88, 37.44], [126.90, 37.44], [126.90, 37.46],
        [126.88, 37.46], [126.88, 37.44],
    ]],
]}
HOLE = {"type": "Polygon", "coordinates": [
    POLYGON["coordinates"][0], [
        [126.82, 37.42], [126.82, 37.44], [126.84, 37.44],
        [126.84, 37.42], [126.82, 37.42],
    ],
]}
INVALID = {"type": "Polygon", "coordinates": [[
    [126.8, 37.4], [126.86, 37.46], [126.8, 37.46],
    [126.86, 37.4], [126.8, 37.4],
]]}
SCENARIOS = frozenset({
    "valid", "concave", "multipolygon", "hole", "rights_revoked",
    "rights_unknown", "stale", "mixed_site", "invalid_crs", "invalid_polygon",
})


def scenario_reference(scenario):
    if scenario not in SCENARIOS:
        raise ReferenceBlocked("unknown_synthetic_scenario")
    geometry = deepcopy({
        "concave": CONCAVE, "multipolygon": MULTIPOLYGON,
        "hole": HOLE, "invalid_polygon": INVALID,
    }.get(scenario, POLYGON))
    if scenario == "invalid_crs":
        geometry["crs"] = "EPSG:5174"
    return synthetic_reference_bundle(
        site_id=SITE,
        selected_site_id="mock:sp2:other" if scenario == "mixed_site" else SITE,
        snapshot=SNAPSHOT,
        selected_snapshot="outdated" if scenario == "stale" else SNAPSHOT,
        rights_state=(
            "revoked" if scenario == "rights_revoked" else
            "unknown" if scenario == "rights_unknown" else "synthetic_granted"
        ),
        geometry=geometry,
    )
