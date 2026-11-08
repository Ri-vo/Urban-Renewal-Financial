"""Fixed, transient Guro-gu administrative reference from VWorld WFS."""
from datetime import datetime, timezone
import json

import requests
from shapely.geometry import shape
from urllib3.exceptions import ReadTimeoutError

from .reference_wms import vworld_credentials

WFS_URL = "https://api.vworld.kr/req/wfs"
LAYER = "lt_c_adsigg_info"
DISTRICT_CODE = "11530"
MAX_RESPONSE_BYTES = 1_000_000
WGS84_NAMES = {"EPSG:4326", "urn:ogc:def:crs:EPSG::4326"}
DISTRICT_FILTER = (
    '<ogc:Filter xmlns:ogc="http://www.opengis.net/ogc">'
    '<ogc:PropertyIsEqualTo><ogc:PropertyName>sig_cd</ogc:PropertyName>'
    f'<ogc:Literal>{DISTRICT_CODE}</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>'
)


class WfsUnavailable(Exception):
    def __init__(self, code, status=502):
        super().__init__(code)
        self.status = status


def _valid_ring(ring):
    # A generous Guro-gu vicinity check catches reversed axes, projected metres,
    # and misplaced features without making the observed BM2 extent authoritative.
    return (
        isinstance(ring, list) and len(ring) >= 4 and ring[0] == ring[-1]
        and all(
            isinstance(point, list) and len(point) == 2
            and all(type(value) in (int, float) for value in point)
            and 126.75 <= point[0] <= 127.0 and 37.4 <= point[1] <= 37.6
            for point in ring
        )
    )


def _reference_feature(payload):
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        raise WfsUnavailable("wfs_invalid_response")
    crs = payload.get("crs")
    properties = crs.get("properties") if isinstance(crs, dict) and crs.get("type") == "name" else None
    name = properties.get("name") if isinstance(properties, dict) else None
    if not isinstance(name, str) or name not in WGS84_NAMES:
        raise WfsUnavailable("wfs_invalid_crs")
    features = payload.get("features")
    if features == []:
        raise WfsUnavailable("wfs_empty")
    if not isinstance(features, list) or len(features) != 1 or not isinstance(features[0], dict):
        raise WfsUnavailable("wfs_invalid_response")
    feature = features[0]
    properties = feature.get("properties")
    if (feature.get("type") != "Feature" or not isinstance(properties, dict)
            or properties.get("sig_cd") != DISTRICT_CODE):
        raise WfsUnavailable("wfs_invalid_district")
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("type") != "MultiPolygon":
        raise WfsUnavailable("wfs_invalid_geometry")
    coordinates = geometry.get("coordinates")
    if (not isinstance(coordinates, list) or not coordinates
            or not all(isinstance(polygon, list) and polygon and all(map(_valid_ring, polygon))
                       for polygon in coordinates)):
        raise WfsUnavailable("wfs_invalid_geometry")
    public_geometry = {"type": "MultiPolygon", "coordinates": coordinates}
    if not shape(public_geometry).is_valid:
        raise WfsUnavailable("wfs_invalid_geometry")
    return {"type": "Feature", "id": DISTRICT_CODE, "properties": {"sig_cd": DISTRICT_CODE},
            "geometry": public_geometry}


def get_district_reference():
    key, domain = vworld_credentials()
    if not key:
        raise WfsUnavailable("credential_missing", 503)
    params = {
        "service": "WFS", "version": "1.1.0", "request": "GetFeature",
        "typename": LAYER, "output": "application/json", "srsname": "EPSG:4326",
        "filter": DISTRICT_FILTER, "maxfeatures": "2", "key": key, "domain": domain,
    }
    try:
        with requests.get(WFS_URL, params=params, timeout=(5, 15), allow_redirects=False,
                          stream=True) as response:
            if response.status_code != 200:
                raise WfsUnavailable("wfs_provider_error")
            body = bytearray()
            for chunk in response.iter_content(chunk_size=65_536):
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise WfsUnavailable("wfs_invalid_response")
    except requests.Timeout:
        raise WfsUnavailable("wfs_timeout", 504) from None
    except requests.RequestException as error:
        # requests wraps a read timeout during iter_content in ConnectionError.
        if (isinstance(error, requests.ConnectionError) and error.args
                and isinstance(error.args[0], ReadTimeoutError)):
            raise WfsUnavailable("wfs_timeout", 504) from None
        raise WfsUnavailable("wfs_provider_error") from None
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        raise WfsUnavailable("wfs_invalid_response") from None
    return {
        "type": "FeatureCollection", "features": [_reference_feature(payload)],
        "source": {
            "provider": "VWorld", "layer": LAYER, "crs": "EPSG:4326",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "source_edition": None, "reference_only": True,
        },
    }
