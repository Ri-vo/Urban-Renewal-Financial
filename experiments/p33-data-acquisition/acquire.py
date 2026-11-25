"""Explicit live acquisition. Store raw responses only in a private output directory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

import requests
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'experiments/r3-public-data-validation'))
from config.env import load_credentials

PORTAL = 'https://apis.data.go.kr/1613000/'
APP = 'https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1/'
DART = 'https://opendart.fss.or.kr/api/'
CLEAN = 'https://cleanup.seoul.go.kr'
CAFES = {'gocheok4': '530900000056X73', 'sindang10': '140900000749O48'}


def jobs():
    launch = json.loads((ROOT / 'experiments/r5-input-validation/reports/official_pdf_check.json').read_text(encoding='utf8'))
    result = [
        ('oa_catalog', 'https://data.seoul.go.kr/dataList/OA-22856/S/1/datasetView.do', {}, None),
        ('cleanup_public', CLEAN + '/cleanup/bbs/lscrOpenDataList.do', {}, None),
        ('guro', 'https://www.guro.go.kr/www/contents.do', {'key': '2591'}, None),
        ('junggu', 'https://www.junggu.seoul.kr/content.do', {'cmsid': '14166'}, None),
        ('original_pdf', launch['source_url'], {}, None),
        ('gocheok_web', 'https://www.prugio.com/hb/2025/gocheok/', {}, None),
        ('dart_corp', DART + 'corpCode.xml', {}, ('crtfc_key', 'DART_API_KEY')),
        ('dart_document', DART + 'document.xml', {'rcept_no': '20251223800423'}, ('crtfc_key', 'DART_API_KEY')),
        ('vworld', 'https://api.vworld.kr/req/wfs', {'service': 'WFS', 'request': 'GetCapabilities', 'version': '1.1.0', 'domain': 'http://localhost'}, ('key', 'VWORLD_API_KEY')),
    ]
    for seq in (1, 2, 3):
        result.append((f'oa_{seq}', 'https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do',
                       dict(useCache='false', infId='OA-22856', infSeq=2, seq=seq), None))
    for name, cafe in CAFES.items():
        result.extend([
            (name + '_cleanup', CLEAN + '/assc/scrin-bbs/execute.do', {'cafeId': cafe}, None),
            (name + '_summary', CLEAN + '/cafe/mastr-cleanup-bsnsSumry/execute.do',
             {'cafeId': cafe, 'div': 'sumry', 'stepSeCode': 102}, None),
        ])
    for site, district in [('gocheok4', '11530'), ('sindang10', '11140')]:
        result.append((site + '_rtms', PORTAL + 'RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade',
                       dict(LAWD_CD=district, DEAL_YMD='202610', numOfRows=1000, pageNo=1), ('serviceKey', 'DATA_GO_KR_SERVICE_KEY')))
    result.append(('buildinghub', PORTAL + 'HsPmsHubService/getHpBasisOulnInfo',
                   dict(sigunguCd='11530', bjdongCd='10600', bun='0148', ji='0001', platGbCd=0, numOfRows=100, pageNo=1),
                   ('serviceKey', 'DATA_GO_KR_SERVICE_KEY')))
    for name, op, filters in [
        ('initial', 'getAPTLttotPblancDetail', {'cond[HOUSE_MANAGE_NO::EQ]': '2025000164'}),
        ('initial_types', 'getAPTLttotPblancMdl', {'cond[HOUSE_MANAGE_NO::EQ]': '2025000164'}),
        ('remaining', 'getRemndrLttotPblancDetail', {'cond[PBLANC_NO::EQ]': '2025910101'}),
        ('remaining_types', 'getRemndrLttotPblancMdl', {'cond[PBLANC_NO::EQ]': '2025910101'}),
        ('sindang_name', 'getAPTLttotPblancDetail', {'cond[HOUSE_NM::LIKE]': '신당'}),
    ]:
        result.append(('apply_' + name, APP + op, {'page': 1, 'perPage': 100, **filters}, ('serviceKey', 'DATA_GO_KR_SERVICE_KEY')))
    return result


def inspect(body, row):
    if body.startswith(b'%PDF'):
        return 'pdf'
    if body.startswith(b'PK'):
        return 'zip'
    if '<html' in body[:2048].decode('ascii', 'ignore').lower():
        return 'html'
    try:
        data = json.loads(body)
    except (ValueError, UnicodeError):
        try:
            doc = ET.fromstring(body)
        except ET.ParseError:
            return 'unrecognized_response'
        for tag in ('resultCode', 'returnReasonCode', 'status', 'totalCount', 'pageNo', 'numOfRows'):
            value = doc.findtext('.//' + tag)
            if value and re.fullmatch(r'[0-9]{1,12}', value):
                row[tag] = int(value) if tag in ('totalCount', 'pageNo', 'numOfRows') else value
        row['count'] = len(doc.findall('.//item')) if 'totalCount' in row else None
        return 'xml'
    if isinstance(data, dict):
        if isinstance(data.get('results'), dict):
            common = data['results'].get('common', {})
            if re.fullmatch(r'-?\d{1,12}', str(common.get('totalCount', ''))):
                row['totalCount'] = int(common['totalCount'])
            if isinstance(data['results'].get('juso'), list):
                row['count'] = len(data['results']['juso'])
            if re.fullmatch(r'[A-Z0-9]{1,12}', str(common.get('errorCode', ''))):
                row['resultCode'] = common['errorCode']
        for k in ('currentCount', 'matchCount', 'totalCount', 'page', 'perPage', 'status', 'total_page', 'total_count'):
            if type(data.get(k)) is int or (isinstance(data.get(k), str) and re.fullmatch(r'\d{1,12}', data[k])):
                row[k] = data[k]
        records = data.get('data', data.get('list'))
        if isinstance(records, list):
            row['count'] = len(records)
    return 'json'


def run(job, output, secrets):
    name, endpoint, params, auth = job
    row = dict(id=name, endpoint=endpoint, params=params, acquired_utc=datetime.now(timezone.utc).isoformat())
    query = dict(params)
    if auth:
        token = os.getenv(auth[1])
        row['credential'] = auth[1]
        if not token:
            return dict(row, outcome='credential_missing_unexecuted')
        query[auth[0]] = token
    try:
        # Disable redirects for keyed requests to keep credentials on the intended origin.
        post = name == 'sindang_bid_attachments'
        r = requests.request('POST' if post else 'GET', endpoint,
                             data=query if post else None, params=None if post else query,
                             timeout=(8, 35), allow_redirects=not auth)
    except requests.exceptions.RequestException as exc:
        return dict(row, outcome='network_failure', error_type=type(exc).__name__)
    body = r.content
    row.update(http=r.status_code, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    row['format'] = inspect(body, row)
    code = row.get('status') or row.get('returnReasonCode') or row.get('resultCode')
    if r.status_code in (401, 403) or code in ('010', '011', '012', '20', '30', '31', '32'):
        row['outcome'] = 'authentication_or_access_refused'
    elif r.status_code >= 400:
        row['outcome'] = 'http_error'
    elif r.is_redirect:
        row['outcome'] = 'redirect_not_followed'
    elif code == '013' or (row.get('count') == 0 and row.get('matchCount', row.get('totalCount')) == 0 and code in (None, '00', '0', '000')):
        row['outcome'] = 'zero_for_query'
    elif code not in (None, '00', '0', '000'):
        row['outcome'] = 'provider_error'
    else:
        row['outcome'] = 'response_received'
    if not any(secret.encode() in body for secret in secrets):
        (output / (name + '.bin')).write_bytes(body)
    else:
        row['retention'] = 'credential_detected_body_omitted'
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--env-file', type=Path, required=True)
    p.add_argument('--raw', type=Path, required=True)
    p.add_argument('--log', type=Path, required=True)
    a = p.parse_args()
    a.raw.mkdir(parents=True, exist_ok=False)
    load_credentials(a.env_file)
    local = dotenv_values(a.env_file, interpolate=False)
    if local.get('DART_API_KEY'):
        os.environ.setdefault('DART_API_KEY', local['DART_API_KEY'])
    secrets = {v for v in [*local.values(), *(os.getenv(k) for k in
               ('VWORLD_API_KEY', 'DATA_GO_KR_SERVICE_KEY', 'DART_API_KEY'))] if v and len(v) >= 8}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(lambda job: run(job, a.raw, secrets), jobs()))
    a.log.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
