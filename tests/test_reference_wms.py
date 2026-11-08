"""Offline contract tests for the opt-in Guro-gu WMS image preview."""
import json
import os
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen
import unittest
from unittest.mock import patch, Mock

from services.review_ui.reference_wms import InvalidTile, parse_bbox
from services.review_ui.server import Handler

BBOX = "14100000,4490000,14200000,4580000"
PNG = b"\x89PNG\r\n\x1a\n" + b"test-image"


class ReferenceWmsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def request(self, suffix):
        return urlopen(self.url + "/api/atlas/reference-wms" + suffix, timeout=3)

    def test_disabled_by_default_and_no_provider_request(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("services.review_ui.reference_wms.requests.get") as provider:
                with self.assertRaises(HTTPError) as error:
                    self.request("?bbox=" + BBOX)
                self.assertEqual(error.exception.code, 404)
                provider.assert_not_called()

    def test_invalid_bbox_and_unexpected_parameters_never_contact_provider(self):
        with patch.dict(os.environ, {"ATLAS_ENABLE_REFERENCE_WMS": "1", "VWORLD_API_KEY": "private"}, clear=True):
            with patch("services.review_ui.reference_wms.requests.get") as provider:
                for suffix in ("", "?bbox=nan,1,2,3", "?bbox=0,0,300000,300000",
                               "?bbox=3,2,1,4", "?bbox=" + BBOX + "&url=https://evil.invalid",
                               "?bbox=1,2,3,4&bbox=1,2,3,4"):
                    with self.subTest(suffix=suffix):
                        with self.assertRaises(HTTPError) as error:
                            self.request(suffix)
                        self.assertEqual(error.exception.code, 400)
                provider.assert_not_called()

    def test_missing_key_is_unavailable_without_secret_leak(self):
        with patch.dict(os.environ, {"ATLAS_ENABLE_REFERENCE_WMS": "1"}, clear=True):
            with self.assertRaises(HTTPError) as error:
                self.request("?bbox=" + BBOX)
            self.assertEqual(error.exception.code, 503)
            self.assertEqual(json.load(error.exception)["error"], "wms_unavailable")

    def test_png_is_forwarded_without_credential_to_browser(self):
        response = Mock(status_code=200, content=PNG, headers={"Content-Type": "image/png"})
        with patch.dict(os.environ, {"ATLAS_ENABLE_REFERENCE_WMS": "1", "VWORLD_API_KEY": "private"}, clear=True):
            with patch("services.review_ui.reference_wms.requests.get", return_value=response) as provider:
                with self.request("?bbox=" + BBOX) as result:
                    self.assertEqual(result.status, 200)
                    self.assertEqual(result.headers["Content-Type"], "image/png")
                    self.assertEqual(result.headers["Cache-Control"], "no-store")
                    self.assertEqual(result.headers["X-Content-Type-Options"], "nosniff")
                    self.assertEqual(result.read(), PNG)
                args, kwargs = provider.call_args
                self.assertEqual(args[0], "https://api.vworld.kr/req/wms")
                params = kwargs["params"]
                self.assertEqual(params["key"], "private")
                self.assertEqual(params["layers"], "lt_c_adsigg")
                self.assertEqual(params["crs"], "EPSG:900913")
                self.assertEqual(params["domain"], "http://localhost")
                self.assertFalse(kwargs["allow_redirects"])

    def test_non_png_response_is_fail_closed(self):
        response = Mock(status_code=200, content=b"<ServiceException>oops</ServiceException>",
                        headers={"Content-Type": "text/xml"})
        with patch.dict(os.environ, {"ATLAS_ENABLE_REFERENCE_WMS": "1", "VWORLD_API_KEY": "private"}, clear=True):
            with patch("services.review_ui.reference_wms.requests.get", return_value=response):
                with self.assertRaises(HTTPError) as error:
                    self.request("?bbox=" + BBOX)
                self.assertEqual(error.exception.code, 502)
                self.assertEqual(json.load(error.exception)["error"], "wms_failed")

    def test_expected_bbox_parses_in_mercator_axis_order(self):
        self.assertEqual(parse_bbox("bbox=" + BBOX), (14100000.0, 4490000.0, 14200000.0, 4580000.0))
        with self.assertRaises(InvalidTile):
            parse_bbox("bbox=1e309,0,3,4")


if __name__ == "__main__":
    unittest.main()
