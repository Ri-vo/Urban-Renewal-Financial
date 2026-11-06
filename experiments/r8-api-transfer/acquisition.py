"""Opt-in bounded transport; per-service keys, fixed HTTPS endpoints, private captures."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote

import requests

from services.data_adapter._r3.acquisition.http import redact
from services.data_adapter._r3.processing.normalize import pnu
from pipeline import outcome

ENDPOINTS = {
    'wfs': 'https://api.vworld.kr/req/wfs',
    'land': 'https://api.vworld.kr/ned/data/getLandUseAttr',
    'city': 'https://api.vworld.kr/ned/wfs/getCtySpceWFS',
    'data': 'https://api.vworld.kr/req/data',
}
SERVICE_KEYS = {'wfs': 'v_world_api', 'data': 'v_world_api',
                'land': 'v_world_api_ground', 'city': 'v_world_api_legal'}


def read_env(path):
    """No mutation of environment/config; never alias all VWorld services to one key."""
    values = {}
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '=' not in line:
            raise ValueError('invalid environment assignment')
        key, value = line.split('=', 1)
        key, value = key.strip(), value.strip()
        if value[:1] in ('"', "'"):
            if value[-1:] != value[:1]:
                raise ValueError('unclosed credential quote')
            value = value[1:-1]
        if key in values:
            raise ValueError('duplicate environment variable: ' + key)
        values[key] = value
    return values


def sanitize(value, secrets):
    if isinstance(value, dict):
        return {k: sanitize(v, secrets) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(v, secrets) for v in value]
    return redact(value, secrets) if isinstance(value, str) else value


def request(service, params, kind, output, credentials, *, enable_live=False, key_name=None):
    if not enable_live:
        raise ValueError('live acquisition requires explicit --live')
    output = Path(output)
    if output.exists():
        raise FileExistsError('preserve previous observation')
    if service not in ENDPOINTS:
        raise ValueError('unsupported service')
    variable = key_name or SERVICE_KEYS[service]
    if variable not in SERVICE_KEYS.values():
        raise ValueError('unmapped credential')
    key = credentials.get(variable)
    if not key:
        return {'source': service, 'outcome': 'missing_credentials', 'env_variable': variable}
    if any(k.lower() in ('key', 'servicekey', 'apikey') for k in params):
        raise ValueError('credential must come from explicit mapping')
    secrets = tuple(v for v in credentials.values() if v)
    supplied = {**params, 'domain': 'http://localhost', 'key': key}
    entry = {'source': service, 'endpoint': ENDPOINTS[service],
             'params': {**params, 'domain': 'http://localhost', 'key': '[REDACTED]'},
             'env_variable': variable, 'kind': kind,
             'requested_at': datetime.now(timezone.utc).isoformat(), 'retry': 0}
    try:
        # No redirects with credentials; no exception URL/body goes to stdout.
        response = requests.get(ENDPOINTS[service], params=supplied, timeout=(10, 30),
                                allow_redirects=False)
        raw = response.content
        text = raw.decode('utf-8-sig', errors='strict')
        saved = redact(text, secrets).encode('utf8')
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(saved)
        entry.update(http_status=response.status_code, content_type=response.headers.get('Content-Type'),
                     response_sha256=hashlib.sha256(raw).hexdigest(), response_bytes=len(raw),
                     saved_sha256=hashlib.sha256(saved).hexdigest(), saved_path=output.name,
                     **outcome(response.status_code, saved, kind))
    except requests.RequestException as exc:
        entry.update(outcome='transport_error', failure_category='timeout' if isinstance(exc, requests.Timeout)
                     else 'transport_error', error_type=type(exc).__name__)
    except UnicodeError:
        entry.update(outcome='invalid_encoding', failure_category='invalid_encoding')
    entry['retrieved_at'] = datetime.now(timezone.utc).isoformat()
    return sanitize(entry, secrets)


def parcel_params(value):
    if not pnu(value):
        raise ValueError('invalid PNU')
    return {'service': 'WFS', 'request': 'GetFeature', 'version': '1.1.0',
            'typeName': 'lp_pa_cbnd_bubun', 'outputFormat': 'application/json',
            'srsName': 'EPSG:4326', 'maxFeatures': '10',
            'filter': '<Filter><PropertyIsEqualTo><PropertyName>pnu</PropertyName><Literal>' +
                      value + '</Literal></PropertyIsEqualTo></Filter>'}


def land_params(value):
    if not pnu(value):
        raise ValueError('invalid PNU')
    return {'pnu': value, 'format': 'json', 'numOfRows': '100', 'pageNo': '1'}


def city_params(bounds):
    xmin, ymin, xmax, ymax = bounds
    if not (120 < xmin <= xmax < 140 and 30 < ymin <= ymax < 45):
        raise ValueError('invalid Korea XY bounds')
    # NED documentation specifies latitude-first EPSG:4326 BBOX, even with XY GeoJSON output.
    return {'typename': 'dt_d027,dt_d028,dt_d029',
            'bbox': ','.join(map(str, (ymin, xmin, ymax, xmax))) + ',EPSG:4326',
            'maxFeatures': '100', 'resultType': 'results',
            'srsName': 'EPSG:4326', 'output': 'application/json'}
