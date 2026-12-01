"""Planning boundaries and parcel-bound topology for Atlas review."""
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
from math import ceil, isfinite
from time import monotonic
from urllib.parse import parse_qs

from shapely import to_wkb
from shapely.geometry import box, mapping, shape
from shapely.errors import GEOSException
import requests

from .atlas_parcels import collection, parse_bounds, InventoryUnavailable
from .atlas_designations import atlas_credentials, count

LAYERS = {
    'LT_C_UQ111': '도시지역',
    'LT_C_UQ121': '경관지구',
    'LT_C_UQ123': '고도지구',
    'LT_C_UPISUQ161': '지구단위계획',
}
SOURCE = '국토교통부 · VWorld 2D Data'
CATALOG = 'https://www.data.go.kr/data/15058773/openapi.do'
PLAN_CATALOG = 'https://www.data.go.kr/data/15047833/fileData.do'
NOTICE_SNAPSHOT_DATE = '2026-06-15'
TOJI_EUM_NOTICE = 'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq='
NOTICE = {
    ('LT_C_UQ111', '서울특별시', '구로구', '2020', '0454'): {
        'label': '서울특별시 고시 제2020-454호',
        'url': 'https://event.seoul.go.kr/seoulsibo/fileDownload.do?fileName=2020-%EC%A0%9C3623%ED%98%B8-pdf.pdf',
    },
    ('LT_C_UQ121', '경기도', '광명시', '2020', '0129'): {
        'label': '광명시 고시 제2020-129호',
        'url': 'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=408767',
    },
    ('LT_C_UQ123', '서울특별시', '종로구', '2024', '0317'): {
        'label': '서울특별시 고시 제2024-317호',
        'url': 'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=590707',
    },
}
PARCEL_NOTICES = {
    '1153010600100630006': [{
        'label': '고척동 63-6 일대 체육시설 · 구로구 고시 제2015-157호',
        'url': 'https://www.guro.go.kr/www/selectBbsNttGosiView.do?bbsNo=663&key=1791&nttNo=17230',
    }],
}
# Reviewed against the Toji Eum snapshot and the Ministry's TN_NTFC crosswalk.
# The key uses UPIS management codes. The digest pins the observed polygon edition.
PLAN_NOTICES = {
    ('41210', '41210UQ161PS201502020008', '41210NTC202505160159', '철산동단독필지'): (
        '7d425f09b5903ec4f52571e5480747b10e4809cbaa481154de59f71167ef2ff5',
        (
            {'label': '광명시 고시 제2025-108호 · 2025-05-16', 'url': TOJI_EUM_NOTICE + '611925'},
            {
                'label': '광명시 고시 제2026-236호 · 2026-09-22',
                'url': 'https://www.gm.go.kr/pt/user/nftcBbs/BD_selectNftcBbsDetail.do'
                       '?q_nftcBbsCode=1001&q_nftcBbsMgtno=68126',
                'note': '후속 변경',
                'missing_from_snapshot': True,
            },
        ),
    ),
    ('11000', '11000UQ161PS202308030004', '11000NTC202308030001', '경복궁서측지구단위계획구역'): (
        None,
        (
            {'label': '서울특별시 고시 제2010-133호 · 2010-04-15', 'url': TOJI_EUM_NOTICE + '288724'},
            {'label': '서울특별시 고시 제2010-216호 · 2010-06-10', 'url': TOJI_EUM_NOTICE + '3672',
             'note': '제2010-133호 정정'},
        ),
    ),
}
PAGE_SIZE = 100
PAGE_LIMIT = 5
ENDPOINT = 'https://api.vworld.kr/req/data'
SERVICE_WINDOW = box(124, 32, 132, 40)


def parse_request(query, *, map_view=False):
    params = parse_qs(query, keep_blank_values=True)
    if (not {'bbox', 'layer'} <= set(params) <= ({'bbox', 'layer', 'zoom'} if map_view else {'bbox', 'layer'})
            or any(len(values) != 1 for values in params.values())):
        raise ValueError('invalid_planning_query')
    layer = params['layer'][0]
    if layer not in LAYERS:
        raise ValueError('invalid_planning_layer')
    bounds = parse_bounds(params['bbox'][0])
    if map_view:
        try:
            zoom = float(params['zoom'][0]) if 'zoom' in params else None
        except ValueError:
            raise ValueError('invalid_planning_zoom') from None
        if zoom is not None and (not isfinite(zoom) or not 7 <= zoom <= 24):
            raise ValueError('invalid_planning_zoom')
        return layer, bounds, zoom
    return layer, bounds


def parse_page(body, page):
    data = body['response']
    state = data['status']
    if state not in ('OK', 'NOT_FOUND'):
        code = data.get('error', {}).get('code', '')
        raise ValueError('planning_auth_failed' if code in ('INVALID_KEY', 'INVALID_DOMAIN', 'AUTHORIZATION_FAILED') else 'planning_provider_error')
    total, current = (count(data['record'][key]) for key in ('total', 'current'))
    page_count = count(data['page']['total'])
    if state == 'NOT_FOUND' and page == 1 and total == current == 0 and page_count <= 1:
        return [], 0, 0
    if page_count > PAGE_LIMIT or total > PAGE_SIZE * PAGE_LIMIT:
        raise ValueError('planning_feature_limit')
    if state != 'OK' or not total or not 1 <= page_count <= PAGE_LIMIT:
        raise ValueError('planning_incomplete')
    features = data['result']['featureCollection']['features']
    if (not isinstance(features, list) or count(data['page']['current']) != page
            or page_count != ceil(total / PAGE_SIZE)
            or current != len(features) or current != min(PAGE_SIZE, total - (page - 1) * PAGE_SIZE)):
        raise ValueError('planning_incomplete')
    return features, total, page_count


def plan_notices(raw, geometry):
    key = (raw.get('signgu_se'), raw.get('present_sn'), raw.get('ntfc_sn'), raw.get('dgm_nm'))
    edition, notices = PLAN_NOTICES.get(key, (None, ()))
    confirmed = edition is not None and sha256(
        to_wkb(geometry.normalize(), byte_order=1)
    ).hexdigest() == edition
    return {
        'snapshot_date': NOTICE_SNAPSHOT_DATE,
        'boundary_status': 'confirmed' if confirmed else 'related' if notices else 'unverified',
        'related': list(notices[1:] if confirmed else notices),
    }, notices[0] if confirmed else None


def feature_properties(layer, raw, geometry):
    year, number = raw.get('dyear'), raw.get('dnum')
    properties = {
        'label': raw.get('dgm_nm') or raw.get('uname') or LAYERS[layer],
        'code': raw.get('atrb_se'),
        'notice_id': raw.get('ntfc_sn'),
        'notice_year': year,
        'notice_number': number,
        'notice': NOTICE.get((layer, raw.get('sido_name'), raw.get('sigg_name'), year, number)),
    }
    if layer == 'LT_C_UPISUQ161':
        properties['plan_notices'], properties['notice'] = plan_notices(raw, geometry)
    return properties


@lru_cache(maxsize=64)
def retrieve(layer, bounds, time_bucket):
    key, domain = atlas_credentials()
    if not key:
        import os
        key = os.environ.get('VWORLD_API_KEY')
    if not key:
        raise ValueError('planning_unconfigured')
    parameters = {
        'service': 'data', 'request': 'GetFeature', 'version': '2.0', 'data': layer,
        'crs': 'EPSG:4326', 'geomFilter': 'BOX(' + ','.join(map(str, bounds)) + ')',
        'format': 'json', 'attribute': 'true', 'geometry': 'true', 'size': PAGE_SIZE,
        'key': key, 'domain': domain,
    }
    features, ids, declared = [], set(), None
    omitted = 0
    extent = box(*bounds)
    for page in range(1, PAGE_LIMIT + 1):
        response = requests.get(ENDPOINT, params=dict(parameters, page=page), timeout=(3, 8), allow_redirects=False)
        if response.status_code != 200:
            raise ValueError('planning_http_failed')
        rows, total, pages = parse_page(response.json(), page)
        if declared is not None and total != declared:
            raise ValueError('planning_incomplete')
        declared = total
        for feature in rows:
            identifier = feature.get('id')
            if identifier is not None and identifier in ids:
                raise ValueError('planning_invalid_feature')
            if identifier is not None:
                ids.add(identifier)
            try:
                geometry = shape(feature['geometry'])
                usable = (geometry.geom_type in ('Polygon', 'MultiPolygon')
                          and not geometry.is_empty and geometry.is_valid)
            except (ValueError, TypeError, KeyError, AttributeError, IndexError, GEOSException):
                usable = False
            if not usable:
                omitted += 1
                continue
            if not geometry.intersects(extent):
                raise ValueError('planning_invalid_feature')
            features.append({'type': 'Feature', 'geometry': mapping(geometry),
                             'properties': feature_properties(layer, feature['properties'], geometry)})
        if page >= pages:
            return features, datetime.now(timezone.utc).isoformat(), omitted
    raise ValueError('planning_incomplete')


def response_for(layer, bounds, zoom=None, *, map_view=False):
    # Older map clients did not send scale. Keep narrow requests compatible and
    # generalize their broad requests using the width of the acquired window.
    if map_view and zoom is None:
        span = max(bounds[2] - bounds[0], bounds[3] - bounds[1])
        zoom = 7 if span > 1 else 11 if span > .25 else 13 if span > .09 else None
    metadata = dict(layer=layer, label=LAYERS[layer], source=SOURCE, extent=bounds, coverage='unknown',
                    source_url=PLAN_CATALOG if layer == 'LT_C_UPISUQ161' else CATALOG,
                    observed_at=None, reference_date=None)
    try:
        from .planning_postgres import query
        result = query([layer], geometry=mapping(box(*bounds)), map_view=map_view, zoom=zoom)[0]
        result['extent'] = bounds
        return result
    except InventoryUnavailable:
        return collection(state='unavailable', **metadata)


def intersection(parcel, boundary):
    if boundary.covers(parcel):
        return 'contained'
    if boundary.touches(parcel):
        return 'touching'
    if parcel.intersection(boundary).area > 0:
        return 'overlap'
    return None


def parcel_intersections(geometry, pnu=None, parcel_edition=None):
    from .planning_postgres import query
    responses = (query(LAYERS, pnu=pnu, parcel_edition=parcel_edition)
                 if pnu is not None and parcel_edition is not None else query(LAYERS, geometry=geometry))
    for response in responses:
        response['matches'] = [feature['properties'] for feature in response.pop('features')]
    return responses
