import unittest
from unittest.mock import patch
from services.review_ui.atlas_designations import parse_land_use, designation_result, lookup_designations
from services.review_ui.reference_wms import vworld_credentials

PNU = "1153010600101480001"

class AtlasDesignationTests(unittest.TestCase):
    def test_exact_identity_complete_and_failure(self):
        row = {"pnu": PNU, "prposAreaDstrcCode": "UQA100", "prposAreaDstrcCodeNm": "test"}
        rows = parse_land_use({"landUses": {"totalCount": "1", "field": [row]}}, PNU)
        self.assertEqual(designation_result("complete", rows)["groups"]["zone"]["state"], "available")
        self.assertEqual(designation_result("complete", parse_land_use({"landUses": {"totalCount": "0"}}, PNU))["groups"]["zone"]["state"], "empty")
        for payload in ({"response": {"status": "ERROR"}}, {"landUses": {"totalCount": "2", "field": [row]}}, {"landUses": {"totalCount": "1", "field": [{**row, "pnu": "1"}]}}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                parse_land_use(payload, PNU)

    @patch.dict("os.environ", {"VWORLD_API_KEY": "old", "v_world_api": "new", "VWORLD_DOMAIN": "https://example.test"}, clear=True)
    def test_only_intended_key_and_domain(self):
        self.assertEqual(vworld_credentials(), ("new", "https://example.test"))
        with patch("services.review_ui.atlas_designations.requests.get", side_effect=ValueError) as get:
            self.assertEqual(lookup_designations(PNU)["groups"]["zone"]["state"], "failed")
            self.assertEqual(get.call_args.kwargs["params"]["key"], "new")
            self.assertEqual(get.call_args.kwargs["params"]["domain"], "https://example.test")

    @patch.dict("os.environ", {"VWORLD_API_KEY": "old"}, clear=True)
    def test_legacy_only_fails_closed(self):
        self.assertEqual(vworld_credentials(), (None, "http://localhost"))
        self.assertEqual(lookup_designations(PNU)["groups"]["zone"]["state"], "unavailable")

    def test_team_loader_uses_only_shared_key(self):
        import tempfile
        from pathlib import Path
        from tools import team_review
        with tempfile.TemporaryDirectory() as directory, patch.object(team_review, "ROOT", Path(directory)):
            config = Path(directory) / ".env"
            config.write_text("VWORLD_API_KEY=old\nv_world_api=new\n", encoding="utf8")
            self.assertEqual(team_review.load_vworld(None)["v_world_api"], "new")
            config.write_text("VWORLD_API_KEY=old\n", encoding="utf8")
            with self.assertRaises(ValueError):
                team_review.load_vworld(None)
