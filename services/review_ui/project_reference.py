"""SP2 synthetic-only redevelopment reference contract; never a real-data endpoint.

Approved SP1 policy forbids serving source geometry without separately verified
rights to transform, derive and deliver it. This module accepts only mock Site IDs
and deliberately has no network, disk, API, or real-data activation path.
"""
from math import isfinite

from shapely.geometry import mapping, shape


class ReferenceBlocked(ValueError):
    """A stable, non-sensitive reason for rejecting reference data."""


def _coordinate_count(value):
    if isinstance(value, list) and len(value) == 2 and all(type(v) in (int, float) for v in value):
        lon, lat = value
        if not (isfinite(lon) and isfinite(lat) and 124 <= lon <= 132 and 32 <= lat <= 44):
            raise ReferenceBlocked("invalid_wgs84_coordinates")
        return 1
    if not isinstance(value, list) or not value:
        raise ReferenceBlocked("invalid_wgs84_coordinates")
    return sum(_coordinate_count(item) for item in value)


def synthetic_reference_bundle(*, site_id, selected_site_id, geometry, snapshot,
                               selected_snapshot, rights_state="synthetic_granted"):
    """Validate an offline Korea mock Polygon and derive a selectable interior Point.

    Output is deliberately synthetic, non-legal and never wired to an HTTP route.
    The caller must not pass real/source-restricted geometry as a mock fixture.
    """
    if not isinstance(site_id, str) or not site_id.startswith("mock:sp2:"):
        raise ReferenceBlocked("real_project_source_not_approved")
    if site_id != selected_site_id:
        raise ReferenceBlocked("site_mismatch")
    if not isinstance(snapshot, str) or not snapshot or snapshot != selected_snapshot:
        raise ReferenceBlocked("stale_snapshot")
    if rights_state != "synthetic_granted":
        raise ReferenceBlocked("rights_not_granted")
    if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        raise ReferenceBlocked("invalid_geometry_type")
    if any(key in geometry for key in ("crs", "bbox")):
        raise ReferenceBlocked("unverified_crs")
    if _coordinate_count(geometry.get("coordinates")) > 5000:
        raise ReferenceBlocked("geometry_too_large")
    try:
        polygon = shape(geometry)
        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            raise ReferenceBlocked("invalid_polygon")
        point = polygon.representative_point()  # GEOS point-on-surface, not centroid
        if not polygon.covers(point):
            raise ReferenceBlocked("point_outside_polygon")
    except ReferenceBlocked:
        raise
    except (ValueError, TypeError, IndexError, OverflowError):
        raise ReferenceBlocked("invalid_polygon") from None
    common = {"site_id": site_id, "reference_only": True, "legal_effective_at": None}
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "id": site_id + ":reference",
             "properties": {**common, "kind": "project_reference_polygon"},
             "geometry": mapping(polygon)},
            {"type": "Feature", "id": site_id + ":derived-point",
             "properties": {**common, "kind": "derived_representative_point",
                            "derivation_method": "point_on_surface",
                            "derived_from": site_id + ":reference"},
             "geometry": mapping(point)},
        ],
        "source": {
            "source_namespace": "sp2_synthetic_fixture", "source_record_id": site_id,
            "source_url": None, "data_edition": "synthetic-v1", "retrieved_at": None,
            "legal_effective_at": None, "source_crs": "EPSG:4326",
            "render_crs": "EPSG:4326", "transform_method": "none",
            "positional_uncertainty": "fabricated_geometry_not_a_real_location",
            "usage_rights": {"status": "synthetic_granted", "purpose": "offline_fixture_only",
                             "real_data_delivery": False, "public_redistribution": False},
            "display_status": "mock_only", "snapshot": snapshot,
            "legal_claim_eligible": False,
        },
    }
