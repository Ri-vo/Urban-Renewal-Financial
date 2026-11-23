"""Transient VWorld NED reference boundaries; never an official site boundary."""
import hashlib
import json
from math import isfinite

import requests
from shapely.geometry import box, shape
from shapely.errors import ShapelyError
from .atlas_parcels import collection, parse_viewport
from .reference_wms import vworld_credentials

URL = 'https://api.vworld.kr/ned/wfs/getCtySpceWFS'
LAYERS = 'dt_d027,dt_d028,dt_d029'
MAX_FEATURES = 100
MAX_BYTES = 5_000_000
LIMITATIONS = [
    'Reference only; not a legal boundary or a verified project identity.',
    'Coverage, source edition, display and redistribution terms are not independently verified.',
]


def _response(state, features=(), extra=()):
    return collection(features, state=state, coverage='unknown', source='VWorld NED' if state in ('ok', 'partial') else None,
                      reference_date=None, limitations=LIMITATIONS + list(extra))


def _feature(feature, viewport):
    if not isinstance(feature, dict) or feature.get('type') != 'Feature':
        raise ValueError('invalid_feature')
    geometry, properties = feature.get('geometry'), feature.get('properties')
    if not isinstance(geometry, dict) or geometry.get('type') not in ('Polygon', 'MultiPolygon') or not isinstance(properties, dict):
        raise ValueError('invalid_feature')
    # Validate coordinates, axis order, topology, and relation to the requested viewport.
    geom = shape(geometry)
    if geom.is_empty or not geom.is_valid or not all(map(isfinite, geom.bounds)):
        raise ValueError('invalid_geometry')
    west, south, east, north = geom.bounds
    if not (124 <= west <= east <= 132 and 32 <= south <= north <= 40 and geom.intersects(viewport)):
        raise ValueError('invalid_geometry')
    layer = str(feature.get('id', '')).split('.', 1)[0]
    if layer not in LAYERS.split(','):
        raise ValueError('invalid_layer')
    source_id, manage_no = properties.get('src_objectid'), properties.get('manage_no')
    if source_id is None or not isinstance(manage_no, str) or not manage_no:
        raise ValueError('missing_source_id')
    boundary_id = 'vworld-ned:' + hashlib.sha256(f'{layer}:{source_id}:{manage_no}'.encode()).hexdigest()
    # Never infer a candidate link from a name, location, or parcel.
    return {'type': 'Feature', 'geometry': geometry,
            'properties': {'boundary_id': boundary_id, 'linked_site_id': None}}


def query(query_string):
    bounds, zoom = parse_viewport(query_string)
    west, south, east, north = bounds
    if zoom < 12 or east - west > 0.1 or north - south > 0.1:
        return _response('zoom_in_required', extra=['Zoom in to request a bounded viewport.'])
    key, domain = vworld_credentials()
    if not key:
        return _response('unavailable', extra=['VWorld credential unavailable.'])
    params = {'typename': LAYERS, 'bbox': f'{south},{west},{north},{east},EPSG:4326',
              'maxFeatures': str(MAX_FEATURES), 'resultType': 'results', 'srsName': 'EPSG:4326',
              'output': 'application/json', 'domain': domain, 'key': key}
    try:
        with requests.get(URL, params=params, timeout=(5, 15), allow_redirects=False, stream=True) as response:
            if response.status_code != 200:
                return _response('query_failed', extra=['VWorld returned a non-200 response.'])
            body = bytearray()
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                if len(body) > MAX_BYTES:
                    return _response('query_failed', extra=['VWorld response exceeded the size limit.'])
        payload = json.loads(body)
        if not isinstance(payload, dict) or payload.get('type') != 'FeatureCollection' or not isinstance(payload.get('features'), list):
            return _response('query_failed', extra=['VWorld returned an invalid feature response.'])
        crs = payload.get('crs') or {}
        if crs.get('type') != 'name' or (crs.get('properties') or {}).get('name') not in ('EPSG:4326', 'urn:ogc:def:crs:EPSG::4326'):
            return _response('query_failed', extra=['VWorld CRS was not verified.'])
        raw = payload['features']
        if len(raw) > MAX_FEATURES:
            return _response('query_failed', extra=['VWorld response exceeded the feature limit.'])
        features, invalid = [], 0
        for item in raw:
            try:
                features.append(_feature(item, box(*bounds)))
            except (ValueError, TypeError, KeyError, IndexError, OverflowError, ShapelyError):
                invalid += 1
        matched = payload.get('numberMatched')
        truncated = len(raw) >= MAX_FEATURES or (type(matched) is int and matched > len(raw))
        extra = []
        if invalid: extra.append(f'{invalid} invalid or unlocated geometries omitted.')
        if truncated: extra.append('Results may be truncated at 100 features; zoom in.')
        return _response('partial' if invalid or truncated else 'ok', features, extra)
    except (requests.RequestException, ValueError, TypeError, KeyError, RecursionError):
        return _response('query_failed', extra=['VWorld request or response failed.'])
