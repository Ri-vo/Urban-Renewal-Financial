"""SP2 standalone synthetic-only geometry, permission and identity regressions."""
from copy import deepcopy
import unittest

from shapely.geometry import shape

from services.review_ui.project_reference import ReferenceBlocked, synthetic_reference_bundle

SITE = "mock:sp2:alpha"
SQUARE = {"type": "Polygon", "coordinates": [[[126.80, 37.40], [126.85, 37.40],
            [126.85, 37.45], [126.80, 37.45], [126.80, 37.40]]]}


def build(geometry=None, **overrides):
    params = {"site_id": SITE, "selected_site_id": SITE, "geometry": deepcopy(geometry or SQUARE),
              "snapshot": "s1", "selected_snapshot": "s1"}
    params.update(overrides)
    return synthetic_reference_bundle(**params)


class SyntheticReferenceTests(unittest.TestCase):
    def test_reference_and_derived_point_are_independent_nonlegal_objects(self):
        result = build()
        self.assertEqual([f["properties"]["kind"] for f in result["features"]],
                         ["project_reference_polygon", "derived_representative_point"])
        self.assertTrue(shape(result["features"][0]["geometry"]).covers(
            shape(result["features"][1]["geometry"])))
        self.assertIsNone(result["source"]["legal_effective_at"])
        self.assertFalse(result["source"]["legal_claim_eligible"])
        self.assertFalse(result["source"]["usage_rights"]["real_data_delivery"])

    def test_concave_centroid_can_fail_but_derived_point_is_inside(self):
        concave = {"type": "Polygon", "coordinates": [[[126.8, 37.4], [126.85, 37.4],
                   [126.85, 37.41], [126.81, 37.41], [126.81, 37.45],
                   [126.8, 37.45], [126.8, 37.4]]]}
        p = shape(concave)
        self.assertFalse(p.covers(p.centroid))
        self.assertTrue(p.covers(shape(build(concave)["features"][1]["geometry"])))

    def test_multipolygon_and_hole(self):
        multi = {"type": "MultiPolygon", "coordinates": [SQUARE["coordinates"],
                 [[[127.0, 37.5], [127.02, 37.5], [127.02, 37.52], [127, 37.52], [127, 37.5]]]]}
        self.assertTrue(shape(multi).covers(shape(build(multi)["features"][1]["geometry"])))
        donut = deepcopy(SQUARE)
        donut["coordinates"].append([[126.81, 37.41], [126.81, 37.44],
                                     [126.84, 37.44], [126.84, 37.41], [126.81, 37.41]])
        self.assertTrue(shape(donut).covers(shape(build(donut)["features"][1]["geometry"])))

    def test_all_unknown_expired_revoked_rights_fail_closed(self):
        for state in ("unknown", "expired", "revoked", None):
            with self.subTest(state=state), self.assertRaisesRegex(ReferenceBlocked, "rights_not_granted"):
                build(rights_state=state)

    def test_no_real_site_or_mixed_site_or_stale_snapshot(self):
        for overrides, reason in [({"site_id": "seoul:OA-22856:1081",
                                   "selected_site_id": "seoul:OA-22856:1081"}, "real_project_source_not_approved"),
                                  ({"selected_site_id": "mock:sp2:other"}, "site_mismatch"),
                                  ({"selected_snapshot": "old"}, "stale_snapshot")]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ReferenceBlocked, reason):
                build(**overrides)

    def test_invalid_geometry_and_crs_fail_closed(self):
        invalid = [
            ({"type": "Point", "coordinates": [126.8, 37.4]}, "invalid_geometry_type"),
            ({"type": "Polygon", "coordinates": []}, "invalid_wgs84_coordinates"),
            ({"type": "Polygon", "coordinates": [[[37.4, 126.8], [37.5, 126.8],
               [37.5, 126.9], [37.4, 126.9], [37.4, 126.8]]]}, "invalid_wgs84_coordinates"),
            ({"type": "Polygon", "coordinates": [[[126.8, 37.4], [126.9, 37.5],
               [126.8, 37.5], [126.9, 37.4], [126.8, 37.4]]]}, "invalid_polygon"),
            ({**SQUARE, "crs": "EPSG:5174"}, "unverified_crs"),
        ]
        for geometry, reason in invalid:
            with self.subTest(reason=reason), self.assertRaisesRegex(ReferenceBlocked, reason):
                build(geometry)

    def test_mock_result_is_json_serializable(self):
        import json
        value = build()
        self.assertTrue(json.loads(json.dumps(value))["source"]["display_status"] == "mock_only")


if __name__ == "__main__":
    unittest.main()
