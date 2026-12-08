"""Resolve Atlas addresses to active cadastral polygons, keeping PNUs as text."""
import json
import os
import re
from urllib.parse import parse_qs, urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from domain.gwangju_jeonnam import EFFECTIVE_DATE, alternate_address, alternate_pnu
from domain.korean_identifiers import legacy_address_normalize, legacy_lot_address, build_pnu

from .atlas_parcels import InventoryUnavailable, collection

PNU = re.compile(r'[0-9]{10}[12][0-9]{8}')
LOT = re.compile(r'(.+[동읍면리]) (산\s*)?([0-9]{1,4})(?:\s*-\s*([0-9]{1,4}))?(?:번지)?')
ROAD = re.compile(r'(?:.+ )?(\S+(?:대로|로|길)) ?[0-9]+(?:-[0-9]+)?')
LIMIT = 20


def normalize(value):
    return legacy_address_normalize(value)


def lot_address(value):
    return legacy_lot_address(value)


def parse_search(query):
    params = parse_qs(query, keep_blank_values=True)
    if set(params) - {'q', 'page'} or 'q' not in params or any(len(values) != 1 for values in params.values()):
        raise ValueError('invalid_address_query')
    value = normalize(params['q'][0])
    if not 2 <= len(value) <= 120 or any(ord(char) < 32 for char in value):
        raise ValueError('invalid_address_query')
    raw_page = params.get('page', ['1'])[0]
    if not re.fullmatch(r'[1-9][0-9]{0,8}', raw_page):
        raise ValueError('invalid_address_query')
    return value, int(raw_page)


def primary_pnu(row):
    code, mountain, main, sub = (str(row.get(key, '')) for key in ('admCd', 'mtYn', 'lnbrMnnm', 'lnbrSlno'))
    if (not re.fullmatch(r'[0-9]{10}', code) or mountain not in {'0', '1'}
            or not re.fullmatch(r'[0-9]{1,4}', main) or not int(main)
            or not re.fullmatch(r'[0-9]{1,4}', sub)):
        return None
    return build_pnu(code, '2' if mountain == '1' else '1', int(main), int(sub))


def official_address_search(keyword, page=1):
    key = os.environ.get('road_add_search_api') or os.environ.get('ATLAS_JUSO_SEARCH_KEY')
    if not key:
        raise RuntimeError('address_service_unconfigured')
    payload = urlencode(dict(confmKey=key, keyword=keyword, currentPage=page, countPerPage=LIMIT,
                             resultType='json', addInfoYn='Y', hstryYn='N', firstSort='road'))
    request = Request('https://business.juso.go.kr/addrlink/addrLinkApi.do?' + payload)
    with urlopen(request, timeout=4) as response:
        body = response.read(524289)
    if len(body) > 524288:
        raise ValueError('address_response_too_large')
    return json.loads(body)


def resolve_parcel(inventory, pnu):
    status, result = parcel_response(inventory, pnus=[pnu])
    alternate = alternate_pnu(pnu) if result['state'] == 'unmatched' else None
    if not alternate:
        return status, result
    status, result = parcel_response(inventory, pnus=[alternate])
    if result['state'] == 'matched':
        result['administrative_lookup'] = {
            'requested_pnu': pnu, 'matched_pnu': alternate, 'effective_date': EFFECTIVE_DATE,
            'basis': 'legal_dong_code_change',
        }
    return status, result


def parcel_response(inventory, **lookup):
    try:
        matches = inventory.find_parcels(**lookup, limit=LIMIT + 1)
    except InventoryUnavailable as error:
        return 503, collection(state='inventory_unavailable', error='inventory_unconfigured'
                               if str(error) == 'atlas_database_unconfigured' else 'inventory_unavailable')
    except Exception:
        return 503, collection(state='inventory_unavailable')
    return 200, collection(matches[:LIMIT], state=(
        'partial' if len(matches) > LIMIT else 'matched' if matches else 'unmatched'
    ))


def search_response(inventory, keyword, provider=official_address_search, *, page=1):
    lot = lot_address(keyword)
    road = ROAD.fullmatch(keyword.split(' (', 1)[0]) if lot is None else None
    if page != 1 and road is None:
        raise ValueError('invalid_address_query')
    if lot is not None:
        status, result = parcel_response(inventory, lot=lot)
        alternate = alternate_address(lot) if result['state'] == 'unmatched' else None
        return parcel_response(inventory, lot=alternate) if alternate else (status, result)
    keyword = keyword.split(' (', 1)[0]
    if road is None:
        return 200, collection(state='unmatched')

    try:
        body = provider(keyword, page)['results']
        common = body['common']
        code = str(common['errorCode'])
        if code == 'E0015':
            return 200, collection(state='address_search_limit')
        if code != '0':
            return 200, collection(state='address_service_unavailable', reason='provider_error')
        rows = body['juso']
        if rows is None:
            rows = []
        if not isinstance(rows, list) or len(rows) > LIMIT:
            raise ValueError('invalid_address_response')
        if (not re.fullmatch(r'[0-9]{1,9}', str(common['totalCount']))
                or str(common['currentPage']) != str(page) or str(common['countPerPage']) != str(LIMIT)):
            raise ValueError('invalid_address_pagination')
        total = int(common['totalCount'])
        offset = (page - 1) * LIMIT
        if len(rows) != min(LIMIT, max(0, total - offset)):
            raise ValueError('invalid_address_page_size')
        pagination = dict(page=page, page_size=LIMIT, total_count=total, has_next=offset + len(rows) < total)
        candidates = []
        for row in rows:
            road_address = row.get('roadAddr') or row.get('roadAddrPart1')
            lot_address_text = row.get('jibunAddr')
            if not isinstance(road_address, str) or not isinstance(lot_address_text, str):
                raise ValueError('invalid_address_candidate')
            returned = ROAD.fullmatch(normalize(row.get('roadAddrPart1') or road_address.split(' (', 1)[0]))
            returned_name = row.get('rn') or (returned.group(1) if returned else None)
            candidates.append(dict(
                road_address=road_address, lot_address=lot_address_text, pnu=primary_pnu(row),
                different_road=bool(returned_name and returned_name != road.group(1)),
            ))
    except HTTPError as error:
        if error.code == 429:
            return 200, collection(state='address_retryable', reason='rate_limited')
        if error.code in {401, 403}:
            return 200, collection(state='address_service_unavailable', reason='access_denied')
        transient = error.code == 408 or 500 <= error.code < 600
        return 200, collection(state='address_retryable' if transient else 'address_service_unavailable',
                               reason='provider_http_failure')
    except OSError:
        return 200, collection(state='address_retryable', reason='transport_failure')
    except RuntimeError:
        return 200, collection(state='address_service_unavailable', reason='missing_credentials')
    except (ValueError, TypeError, KeyError, AttributeError):
        return 200, collection(state='address_service_unavailable', reason='invalid_payload')

    state = 'candidates' if candidates else 'address_page_exhausted' if page > 1 else 'unmatched'
    return 200, collection(state=state, candidates=candidates, pagination=pagination)
