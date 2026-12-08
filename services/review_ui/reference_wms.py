"""Shared VWorld WMS settings and tile validation types."""
import os

VWORLD_WMS = "https://api.vworld.kr/req/wms"
MERCATOR_LIMIT = 20_037_508.35
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class InvalidTile(ValueError):
    pass


class WmsUnavailable(Exception):
    pass


def vworld_credentials():
    return (os.environ.get("v_world_api"),
            os.environ.get("VWORLD_DOMAIN", "http://localhost"))
