"""Read-only, loopback-only VWorld WMS image adapter for an opt-in Atlas preview.

No WFS geometry, persistence, redistribution cache, or legal-site location is created.
The credential never enters browser requests. Only a fixed WMS layer and CRS are allowed.
"""
import math
import os
from urllib.parse import parse_qs

import requests

VWORLD_WMS = "https://api.vworld.kr/req/wms"
LAYER = "lt_c_adsigg"
MAX_TILE_METRES = 250_000
MERCATOR_LIMIT = 20_037_508.35
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class InvalidTile(ValueError):
    pass


class WmsUnavailable(Exception):
    pass


def preview_enabled():
    return os.environ.get("ATLAS_ENABLE_REFERENCE_WMS") == "1"


def vworld_credentials():
    return (os.environ.get("VWORLD_API_KEY") or os.environ.get("v_world_api"),
            os.environ.get("VWORLD_DOMAIN", "http://localhost"))


def parse_bbox(query):
    params = parse_qs(query, keep_blank_values=True)
    if set(params) != {"bbox"} or len(params["bbox"]) != 1:
        raise InvalidTile("bbox_required")
    parts = params["bbox"][0].split(",")
    if len(parts) != 4:
        raise InvalidTile("invalid_bbox")
    try:
        values = tuple(float(part) for part in parts)
    except ValueError:
        raise InvalidTile("invalid_bbox") from None
    x1, y1, x2, y2 = values
    if (not all(math.isfinite(value) and abs(value) <= MERCATOR_LIMIT for value in values)
            or x2 <= x1 or y2 <= y1 or x2 - x1 > MAX_TILE_METRES
            or y2 - y1 > MAX_TILE_METRES):
        raise InvalidTile("invalid_bbox")
    return values


def get_map_png(bbox):
    key, domain = vworld_credentials()
    if not key:
        raise WmsUnavailable("credential_missing")
    params = {
        "service": "WMS", "version": "1.3.0", "request": "GetMap",
        "layers": LAYER, "styles": LAYER, "crs": "EPSG:900913",
        "bbox": ",".join(format(value, ".6f") for value in bbox),
        "width": "256", "height": "256", "format": "image/png",
        "transparent": "TRUE", "exceptions": "text/xml",
        "key": key, "domain": domain,
    }
    try:
        response = requests.get(VWORLD_WMS, params=params, timeout=(5, 15),
                                allow_redirects=False)
    except requests.RequestException:
        raise WmsUnavailable("provider_unavailable") from None
    if (response.status_code != 200
            or not response.headers.get("Content-Type", "").lower().startswith("image/png")
            or not response.content.startswith(PNG_SIGNATURE)
            or len(response.content) > 4_000_000):
        raise WmsUnavailable("provider_invalid_image")
    return response.content
