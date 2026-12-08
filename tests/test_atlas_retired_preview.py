"""Regression checks for retired Atlas HTTP preview URLs."""
import base64
from email.message import Message
import json
from unittest.mock import Mock

import pytest
import requests

from services.review_ui.alpha_access import AccessError, AlphaAccess
from tests.atlas_parcel_fixture import exchange


@pytest.mark.parametrize("target", [
    "/api/atlas/reference-wfs",
    "/api/atlas/reference-wms?bbox=14100000,4490000,14200000,4580000",
])
def test_retired_preview_is_unroutable_even_with_old_settings(target, monkeypatch):
    monkeypatch.setenv("ATLAS_ENABLE_REFERENCE_WMS", "1")
    monkeypatch.setenv("v_world_api", "test-key")
    provider = Mock(side_effect=requests.ConnectionError("unexpected provider call"))
    monkeypatch.setattr(requests, "get", provider)
    reply = exchange(target, 18767)
    assert reply["status"] == 404
    assert json.loads(base64.b64decode(reply["body"])) == {"error": "not_found"}
    provider.assert_not_called()


@pytest.mark.parametrize("target", ["/api/atlas/reference-wfs", "/api/atlas/reference-wms"])
def test_retired_preview_is_hidden_before_workspace_checks(target):
    token = "a" * 64
    access = AlphaAccess("https://peak.example", token, "b" * 64)
    headers = Message()
    headers["Host"] = "peak.example"
    headers["X-Peak-Proxy-Token"] = token
    with pytest.raises(AccessError) as caught:
        access.authorize(headers, "GET", target, "127.0.0.1", 18767)
    assert (caught.value.status, caught.value.code) == (404, "not_found")
