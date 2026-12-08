"""Validate a reviewed MOLIT apartment trade capture independently of P32 replay."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from services.market_intelligence.market import normalize_transaction

SOURCE = '15126468'
ENDPOINT = 'https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev'
UNITS = {'dealAmount': 'KRW_10000', 'excluUseAr': 'm2'}


def _decision_scope(path):
    scope = json.loads(Path(path).read_bytes())
    if (scope['source'] != SOURCE or scope['units'] != UNITS
            or not re.fullmatch(r'[0-9a-f]{64}', scope['manifest_sha256'])):
        raise ValueError('invalid transaction source, units or manifest hash')
    periods = scope['district_months']
    if not isinstance(periods, dict) or not periods:
        raise ValueError('transaction district-month scope required')
    expected = set()
    for district, months in periods.items():
        if not re.fullmatch(r'[0-9]{5}', district) or not isinstance(months, list) or not months:
            raise ValueError('invalid transaction district-month scope')
        for month in months:
            if (not isinstance(month, str) or not re.fullmatch(r'[1-9][0-9]{3}(0[1-9]|1[0-2])', month)
                    or (district, month) in expected):
                raise ValueError('invalid or duplicate transaction district-month')
            expected.add((district, month))
    return scope, expected


def _page_rows(folder, page, district, month, number, filenames):
    params, name = page['params'], page['saved_path']
    if (not re.fullmatch(r'[A-Za-z0-9_-]+\.xml', name) or name in filenames
            or page['source'] != SOURCE or page['endpoint'] != ENDPOINT or page['kind'] != 'rest'
            or (params['LAWD_CD'], params['DEAL_YMD'], params['pageNo']) != (district, month, str(number))):
        raise ValueError('transaction page identity mismatch')
    filenames.add(name)
    payload = folder / name
    if payload.is_symlink():
        raise ValueError('transaction page must be a retained file')
    raw = payload.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != page['saved_sha256'] or digest != page['response_sha256']:
        raise ValueError('transaction page hash mismatch')
    xml = raw.decode('utf8')
    if '<!DOCTYPE' in xml or '<!ENTITY' in xml:
        raise ValueError('unexpected transaction XML declaration')
    root = ElementTree.fromstring(xml)
    body = root.find('body')
    if (root.tag != 'response' or root.findtext('header/resultCode') != '000' or body is None
            or page['http_status'] != 200 or page['service_code'] != '000'
            or page['outcome'] not in ('success', 'empty')):
        raise ValueError('transaction provider response failed')
    total = page['total_count']
    size_text = params['numOfRows']
    if (type(total) is not int or total < 0 or not re.fullmatch(r'[1-9][0-9]{0,5}', size_text)
            or body.findtext('totalCount') != str(total) or body.findtext('pageNo') != str(number)
            or body.findtext('numOfRows') != size_text or datetime.fromisoformat(page['retrieved_at']).utcoffset() is None):
        raise ValueError('transaction page metadata mismatch')
    size = int(size_text)
    items = body.findall('items/item')
    if (type(page['record_count']) is not int or len(items) != page['record_count']
            or len(items) != min(size, max(0, total - (number - 1) * size))
            or (page['outcome'] == 'empty') != (total == 0)
            or (number > 1 and (number - 1) * size >= total)):
        raise ValueError('transaction page record count mismatch')
    rows = []
    for item in items:
        row = {field.tag: (field.text or '').strip() for field in item}
        normalized = normalize_transaction(row)
        if len(row) != len(item) or any(len(field) for field in item) or normalized is None:
            raise ValueError('invalid transaction schema or values')
        if normalized['district'] != district or normalized['date'].strftime('%Y%m') != month:
            raise ValueError('transaction row outside reviewed district-month')
        rows.append(row)
    return payload, rows, size, total


def reviewed_transactions(manifest_path, scope_path):
    """Build the existing transaction/page-evidence input from a reviewed capture."""
    scope, expected = _decision_scope(scope_path)
    path = Path(manifest_path)
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != scope['manifest_sha256']:
        raise ValueError('transaction manifest hash mismatch')
    manifest = json.loads(raw)
    acquired = manifest['completed_utc']
    if manifest['source'] != SOURCE or datetime.fromisoformat(acquired).utcoffset() is None:
        raise ValueError('invalid transaction capture origin')
    seen, filenames, pages = set(), set(), []
    for group in manifest['groups']:
        district, month = pair = (group['district'], group['month'])
        if pair not in expected or pair in seen or group['complete'] is not True or not group['pages']:
            raise ValueError('unexpected, duplicate or incomplete transaction district-month')
        seen.add(pair)
        layout = None
        count = 0
        for number, page in enumerate(group['pages'], 1):
            payload, rows, size, total = _page_rows(path.parent, page, district, month, number, filenames)
            if layout is not None and layout != (size, total):
                raise ValueError('transaction page size or total changed')
            layout = (size, total)
            count += len(rows)
            pages.append((district, month, number, page, payload, rows))
        if count != layout[1]:
            raise ValueError('transaction district-month pages missing')
    if seen != expected:
        raise ValueError('reviewed transaction district-months missing')
    return {'file': path, 'source': f'molit:{SOURCE}:detail-capture', 'sha256': digest,
            'acquired': acquired, 'pages': pages,
            'meta': {'groups': len(seen), 'pages': len(pages), 'rows': sum(len(page[5]) for page in pages),
                     'district_months': {district: sorted(months) for district, months in scope['district_months'].items()},
                     'units': UNITS, 'capture_contract': 'reviewed_transactions'}}
