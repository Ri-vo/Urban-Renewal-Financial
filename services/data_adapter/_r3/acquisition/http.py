"""Bounded HTTP capture with explicit service-level classification and secret removal."""
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote, unquote
import requests


def classify(status, content, kind):
    if status != 200:
        detail = classify(200, content, kind)
        return {**detail, 'outcome': 'http_error'}
    if kind == 'catalog':
        text = content.decode('utf8', errors='replace')
        if 'OA-22856' in text or ('schema.org' in text and 'Dataset' in text):
            return {'outcome': 'catalogue_only', 'service_code': None, 'record_count': None}
    if kind == 'xlsx':
        import io
        import openpyxl
        try:
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
            book.close()
            return {'outcome': 'success', 'service_code': None, 'record_count': None}
        except Exception:
            return {'outcome': 'invalid_schema', 'service_code': None, 'record_count': None}
    try:
        root = ET.fromstring(content)
        if kind == 'capabilities' and root.tag.split('}')[-1] in ('WFS_Capabilities', 'WMS_Capabilities', 'WMT_MS_Capabilities'):
            return {'outcome': 'capabilities', 'service_code': None, 'record_count': None}
        if kind == 'schema' and root.tag.split('}')[-1] == 'schema':
            return {'outcome':'schema','service_code':None,'record_count':None}
        entries = {e.tag.split('}')[-1]: (e.text or '').strip() for e in root.iter()}
        code = entries.get('resultCode') or entries.get('returnReasonCode') or entries.get('exceptionCode')
        code = code or next((e.attrib.get('code') or e.attrib.get('exceptionCode') for e in root.iter() if e.attrib.get('code') or e.attrib.get('exceptionCode')), None)
        if any(e.tag.split('}')[-1] in ('ServiceException', 'Exception', 'OpenAPI_ServiceResponse') for e in root.iter()) or (code is not None and code not in ('00', '000', '0')):
            return {'outcome': 'service_error', 'service_code': code,
                    'message': entries.get('returnAuthMsg') or entries.get('errMsg') or entries.get('ServiceException') or entries.get('ExceptionText'), 'record_count': None}
        if kind == 'rest' and code in ('00', '000', '0') and 'totalCount' in entries:
            n = int(entries['totalCount'])
            items = [{e.tag.split('}')[-1]: (e.text or '').strip() for e in item} for item in root.iter('item')]
            if n < 0 or len(items) > n or (n > 0 and not items):
                return {'outcome': 'invalid_schema', 'service_code': code, 'record_count': None}
            return {'outcome': 'empty' if n == 0 else 'success', 'service_code': code,
                    'record_count': len(items), 'total_count': n}
        if kind == 'capabilities' and root.tag.split('}')[-1] in ('WFS_Capabilities', 'WMS_Capabilities', 'WMT_MS_Capabilities'):
            return {'outcome': 'capabilities', 'service_code': None, 'record_count': None}
    except (ET.ParseError, ValueError):
        pass
    try:
        body = json.loads(content)
        if kind == 'features' and body.get('type') == 'FeatureCollection' and isinstance(body.get('features'),list):
            features=body['features']
            if all(isinstance(f,dict) and f.get('type')=='Feature' and isinstance(f.get('properties'),dict) for f in features):
                return {'outcome':'success' if features else 'empty','service_code':None,
                        'record_count':len(features),'total_count':body.get('totalFeatures')}
        response = body.get('response', body)
        if kind == 'features' and response.get('status') in ('OK','NOT_FOUND'):
            if response.get('status')=='NOT_FOUND' and str(response.get('record',{}).get('total'))=='0' and str(response.get('record',{}).get('current'))=='0':
                return {'outcome':'empty','service_code':'NOT_FOUND','record_count':0,'total_count':0}
            collection=response.get('result',{}).get('featureCollection',{})
            features=collection.get('features')
            if isinstance(features,list) and all(isinstance(f,dict) and f.get('type')=='Feature' and isinstance(f.get('properties'),dict) for f in features):
                total=response.get('record',{}).get('total')
                return {'outcome':'success' if features else 'empty','service_code':None,
                        'record_count':len(features),'total_count':int(total) if total is not None else None}
        if response.get('status') == 'ERROR' or 'error' in response:
            return {'outcome': 'service_error', 'service_code': response.get('error', {}).get('code'),
                    'message': response.get('error', {}).get('text'), 'record_count': None}
        header = response.get('header', {})
        code = str(header.get('resultCode', ''))
        if code:
            if code not in ('00','000','0'):
                return {'outcome':'service_error','service_code':code,'message':header.get('resultMsg'),'record_count':None}
            body = response.get('body', {})
            if 'totalCount' not in body:
                return {'outcome':'invalid_schema','service_code':code,'message':header.get('resultMsg'),'record_count':None}
            count = int(body['totalCount'])
            items = body.get('items') or {}
            items = items.get('item', []) if isinstance(items, dict) else items
            items = [items] if isinstance(items,dict) else items
            if count < 0 or not isinstance(items,list) or len(items)>count or (count>0 and not items):
                return {'outcome':'invalid_schema','service_code':code,'record_count':None}
            return {'outcome':'empty' if count==0 else 'success','service_code':code,'record_count':len(items),'total_count':count}
    except (ValueError, AttributeError, TypeError):
        pass
    return {'outcome': 'invalid_schema', 'service_code': None, 'record_count': None}


def redact(text, secrets=()):
    for secret in secrets:
        if secret:
            for value in {secret, quote(secret, safe=''), unquote(secret)}:
                text = text.replace(value, '[REDACTED]')
    return re.sub(r'(?i)((?:servicekey|apikey|api_key|key)[=\s:]+)[^&\s<>"\']+', r'\1[REDACTED]', text)


def capture(source, endpoint, params, kind, output, secrets=()):
    start = datetime.now(timezone.utc).isoformat()
    safe_params = {k: '[REDACTED]' if k.lower() in ('key', 'servicekey', 'apikey') else v for k, v in params.items()}
    record = {'source': source, 'endpoint': endpoint, 'params': safe_params, 'requested_at': start,
              'kind': kind, 'retry': 0, 'authentication': 'provided' if any(k.lower() in ('key','servicekey','apikey') and v for k,v in params.items()) else 'absent',
              'http_status': None, 'record_count': None}
    try:
        response = requests.get(endpoint, params=params, timeout=(10, 30))
        content = response.content
        record.update(http_status=response.status_code, content_type=response.headers.get('Content-Type'),
                      response_bytes=len(content), response_sha256=hashlib.sha256(content).hexdigest(),
                      **classify(response.status_code, content if kind == 'xlsx' else response.text.encode('utf8'), kind))
        # Valid XLSX cannot echo API credentials (only public file endpoint uses this kind).
        saved = content if kind == 'xlsx' and record['outcome'] == 'success' else redact(response.text, secrets).encode('utf8')
        output.write_bytes(saved)
        record.update(saved_path=output.name, saved_sha256=hashlib.sha256(saved).hexdigest(),
                      body_redacted=saved != content)
    except requests.RequestException as exc:
        record.update(outcome='transport_error', error=redact(str(exc), secrets),
                      error_type='Timeout' if isinstance(exc, requests.Timeout) else 'RequestException')
    record['retrieved_at'] = datetime.now(timezone.utc).isoformat()
    record = {k: redact(v, secrets) if isinstance(v, str) else v for k,v in record.items()}
    return record
