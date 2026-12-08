"""Offline contract for the WFS provider used by the team review CLI."""
from copy import deepcopy
import json
import unittest
from unittest.mock import MagicMock, patch

import requests
from urllib3.exceptions import ReadTimeoutError

from services.review_ui.reference_wfs import WfsUnavailable, get_district_reference

FIXTURE_RING = [[126.82, 37.48], [126.89, 37.48], [126.89, 37.51],
                [126.82, 37.51], [126.82, 37.48]]


def upstream_fixture():
    return {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4326"}},
        "features": [{
            "type": "Feature", "id": "provider-internal",
            "properties": {"sig_cd": "11530", "extra": "provider-private"},
            "geometry": {"type": "MultiPolygon", "coordinates": [[deepcopy(FIXTURE_RING)]]},
        }],
    }


def upstream_response(body, status=200):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status_code = status
    response.iter_content.return_value = iter([body])
    return response


class ReferenceWfsTests(unittest.TestCase):
    @patch("services.review_ui.reference_wfs.requests.get")
    def test_missing_key_does_not_contact_provider(self, provider):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(self.get(), (503, {"error": "credential_missing"}))
        provider.assert_not_called()

    def get(self):
        try:
            return 200, get_district_reference()
        except WfsUnavailable as error:
            return error.status, {"error": str(error)}

    @patch.dict("os.environ", {"v_world_api": "private-key"}, clear=True)
    @patch("services.review_ui.reference_wfs.requests.get")
    def test_valid_response_allowlists_public_geometry_and_provenance(self, provider):
        provider.return_value = upstream_response(json.dumps(upstream_fixture()).encode())
        status, payload = self.get()
        self.assertEqual(status, 200)
        self.assertEqual(payload["features"], [{
            "type": "Feature", "id": "11530", "properties": {"sig_cd": "11530"},
            "geometry": {"type": "MultiPolygon", "coordinates": [[FIXTURE_RING]]},
        }])
        source = payload["source"]
        self.assertEqual((source["provider"], source["layer"], source["crs"]), ("VWorld", "lt_c_adsigg_info", "EPSG:4326"))
        self.assertEqual((source["source_edition"], source["reference_only"]), (None, True))
        self.assertTrue(source["retrieved_at"].endswith("+00:00"))
        self.assertNotIn("private", json.dumps(payload))
        (url,), kwargs = provider.call_args
        self.assertEqual(url, "https://api.vworld.kr/req/wfs")
        self.assertEqual(kwargs["params"]["key"], "private-key")
        self.assertEqual(kwargs["params"]["domain"], "http://localhost")
        self.assertEqual(kwargs["params"]["srsname"], "EPSG:4326")
        self.assertEqual(kwargs["params"]["typename"], "lt_c_adsigg_info")
        self.assertIn("<ogc:Literal>11530</ogc:Literal>", kwargs["params"]["filter"])
        self.assertFalse(kwargs["allow_redirects"])

    @patch.dict("os.environ", {"v_world_api": "private"}, clear=True)
    @patch("services.review_ui.reference_wfs.requests.get")
    def test_rejects_empty_malformed_wrong_identity_crs_and_geometry(self, provider):
        empty, wrong_crs, duplicate, wrong_id = [upstream_fixture() for _ in range(4)]
        empty["features"] = []
        wrong_crs["crs"]["properties"]["name"] = "EPSG:3857"
        duplicate["features"] *= 2
        wrong_id["features"][0]["properties"]["sig_cd"] = "11680"
        invalid = []
        for coordinates in ([], [[[point[::-1] for point in FIXTURE_RING]]],
                            [[FIXTURE_RING[:-1]]], [[
                                FIXTURE_RING[0], FIXTURE_RING[2], FIXTURE_RING[1],
                                FIXTURE_RING[3], FIXTURE_RING[0],
                            ]]):
            payload = upstream_fixture()
            payload["features"][0]["geometry"]["coordinates"] = coordinates
            invalid.append((payload, "wfs_invalid_geometry"))
        cases = [(empty, "wfs_empty"), (wrong_crs, "wfs_invalid_crs"),
                 (duplicate, "wfs_invalid_response"), (wrong_id, "wfs_invalid_district"), *invalid]
        for payload, error in cases:
            with self.subTest(error=error):
                provider.return_value = upstream_response(json.dumps(payload).encode())
                self.assertEqual(self.get(), (502, {"error": error}))
        for body in (b"<ServiceException>private</ServiceException>", b"!" * 1_000_001):
            provider.return_value = upstream_response(body)
            self.assertEqual(self.get(), (502, {"error": "wfs_invalid_response"}))

    @patch.dict("os.environ", {"v_world_api": "private"}, clear=True)
    @patch("services.review_ui.reference_wfs.requests.get")
    def test_timeout_transport_and_http_errors_are_sanitized_then_recover(self, provider):
        interrupted = upstream_response(b"")
        interrupted.iter_content.side_effect = requests.ConnectionError(ReadTimeoutError(None, "private", "private"))
        provider.side_effect = [requests.Timeout("private"), interrupted, requests.ConnectionError("private"),
                                upstream_response(b"private", 503),
                                upstream_response(json.dumps(upstream_fixture()).encode())]
        self.assertEqual(self.get(), (504, {"error": "wfs_timeout"}))
        self.assertEqual(self.get(), (504, {"error": "wfs_timeout"}))
        self.assertEqual(self.get(), (502, {"error": "wfs_provider_error"}))
        self.assertEqual(self.get(), (502, {"error": "wfs_provider_error"}))
        self.assertEqual(self.get()[0], 200)
        self.assertEqual(provider.call_count, 5)
