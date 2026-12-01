"""Opt-in, transient VWorld cartographic reference imagery for the Atlas map."""

import os
from math import asinh, pi, radians, tan
from threading import BoundedSemaphore
from urllib.parse import quote

import requests

from .reference_wms import InvalidTile, MERCATOR_LIMIT, PNG_SIGNATURE, VWORLD_WMS, WmsUnavailable

BASE = 'https://api.vworld.kr/req/wmts/1.0.0'
MAX_IMAGE_BYTES = 1_000_000
SLOTS = BoundedSemaphore(6)
COVERAGE = (124, 32, 132, 40)


def credentials():
    key = os.environ.get('v_world_api') or os.environ.get('VWORLD_API_KEY')
    return key, os.environ.get('VWORLD_DOMAIN', 'http://localhost')


def enabled():
    return os.environ.get('ATLAS_ENABLE_VWORLD_REFERENCE_TILES') == '1' and bool(credentials()[0])


def tile_bbox(z, x, y):
    width = 2 ** z
    west, south, east, north = COVERAGE
    def row(latitude):
        return (1 - asinh(tan(radians(latitude))) / pi) / 2 * width
    if not (int((west + 180) / 360 * width) <= x <= int((east + 180) / 360 * width)
            and int(row(north)) <= y <= int(row(south))):
        raise InvalidTile('outside_reference_tile_coverage')
    step = 2 * MERCATOR_LIMIT / width
    return (-MERCATOR_LIMIT + x * step, MERCATOR_LIMIT - (y + 1) * step,
            -MERCATOR_LIMIT + (x + 1) * step, MERCATOR_LIMIT - y * step)


def fetch_tile(layer, z, x, y):
    if layer not in ('base', 'zoning') or not (7 if layer == 'base' else 12) <= z <= 18:
        raise InvalidTile('invalid_reference_tile')
    bbox = tile_bbox(z, x, y)
    key, domain = credentials()
    if not key or not SLOTS.acquire(blocking=False):
        raise WmsUnavailable('reference_tile_unavailable')
    try:
        if layer == 'base':
            # Only accept a key as a single URL path component.
            url = f'{BASE}/{quote(key, safe="")}/Base/{z}/{y}/{x}.png'
            params = None
        else:
            url = VWORLD_WMS
            params = dict(service='WMS', version='1.3.0', request='GetMap', layers='lt_c_uq111',
                          styles='lt_c_uq111', crs='EPSG:900913', bbox=','.join(map(str, bbox)),
                          width=256, height=256, format='image/png', transparent='TRUE',
                          exceptions='text/xml', key=key, domain=domain)
        with requests.get(url, params=params, headers={'Referer': domain}, timeout=(3, 5),
                          allow_redirects=False, stream=True) as response:
            if (response.status_code != 200
                    or not response.headers.get('Content-Type', '').lower().startswith('image/png')):
                raise WmsUnavailable('reference_tile_invalid')
            image = bytearray()
            for chunk in response.iter_content(65_536):
                image.extend(chunk)
                if len(image) > MAX_IMAGE_BYTES:
                    raise WmsUnavailable('reference_tile_invalid')
            if not image.startswith(PNG_SIGNATURE):
                raise WmsUnavailable('reference_tile_invalid')
            return bytes(image)
    except requests.RequestException:
        raise WmsUnavailable('reference_tile_unavailable') from None
    finally:
        SLOTS.release()
