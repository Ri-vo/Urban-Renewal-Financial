"""SP2 fictional-only loopback API, no real geometry/data exposure."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from threading import Thread
import unittest
from unittest.mock import patch

from services.review_ui.server import Handler

PATH = "/api/atlas/sp2-synthetic-reference"


class Sp2HttpContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def get(self, path):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request("GET", path)
            reply = connection.getresponse()
            self.assertEqual(reply.getheader("Cache-Control"), "no-store")
            return reply.status, json.loads(reply.read())
        finally:
            connection.close()

    def test_disabled_by_default(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(self.get(PATH + "?scenario=valid"), (404, {"error": "not_found"}))
            self.assertEqual(self.get("/sp2.html"), (404, {"error": "not_found"}))

    @patch.dict("os.environ", {"SP2_ENABLE_SYNTHETIC_REFERENCE": "1"}, clear=True)
    def test_valid_fictional_geojson_never_legal(self):
        for name in ("valid", "concave", "hole", "multipolygon"):
            with self.subTest(name=name):
                status, value = self.get(PATH + "?scenario=" + name)
                self.assertEqual(status, 200)
                polygon, point = value["features"]
                self.assertEqual([polygon["properties"]["kind"], point["properties"]["kind"]],
                                 ["project_reference_polygon", "derived_representative_point"])
                self.assertEqual(value["source"]["source_namespace"], "sp2_synthetic_fixture")
                self.assertEqual(value["source"]["source_record_id"], "mock:sp2:alpha")
                self.assertFalse(value["source"]["usage_rights"]["real_data_delivery"])
                self.assertFalse(value["source"]["legal_claim_eligible"])
                self.assertIsNone(value["source"]["legal_effective_at"])
                self.assertNotIn("OA-22712", json.dumps(value))
                self.assertNotIn("11000UQ", json.dumps(value))

    @patch.dict("os.environ", {"SP2_ENABLE_SYNTHETIC_REFERENCE": "1"}, clear=True)
    def test_negative_scenarios_reject_without_coordinates(self):
        expected = {
            "rights_revoked": "rights_not_granted",
            "rights_unknown": "rights_not_granted",
            "stale": "stale_snapshot",
            "mixed_site": "site_mismatch",
            "invalid_crs": "unverified_crs",
            "invalid_polygon": "invalid_polygon",
        }
        for scenario, reason in expected.items():
            with self.subTest(scenario=scenario):
                self.assertEqual(self.get(PATH + "?scenario=" + scenario),
                                 (422, {"error": reason}))

    @patch.dict("os.environ", {"SP2_ENABLE_SYNTHETIC_REFERENCE": "1"}, clear=True)
    def test_arbitrary_query_and_user_geometry_not_accepted(self):
        for query in ("", "?scenario=valid&site_id=seoul", "?scenario=valid&scenario=stale",
                      "?scenario=", "?geometry=%7B%7D"):
            with self.subTest(query=query):
                self.assertEqual(self.get(PATH + query),
                                 (400, {"error": "invalid_synthetic_query"}))
        self.assertEqual(self.get(PATH + "?scenario=other"),
                         (400, {"error": "unknown_synthetic_scenario"}))


if __name__ == "__main__":
    unittest.main()
