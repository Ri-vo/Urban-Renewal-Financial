"""Acquire the public REB complex edition, optionally probing the credentialed API."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/p32-v-b'))
sys.path.insert(0, str(ROOT))
from acquire import BASE, fetch
from urllib.parse import urlencode
from services.market_intelligence.applyhome import APPLYHOME_KEY
from services.market_intelligence.market import reb_address_lot
from tools.r3_validation.config.env import load_credentials

API = 'https://api.odcloud.kr/api/AptIdInfoSvc/v1/getAptInfo'
FIELDS = {
    'getAptInfo': {
        'COMPLEX_PK': '단지고유번호', 'PNU': '필지고유번호', 'ADRES': '주소',
        'COMPLEX_NM1': '단지명_공시가격', 'COMPLEX_NM2': '단지명_건축물대장',
        'COMPLEX_NM3': '단지명_도로명주소', 'COMPLEX_GB_CD': '단지종류',
        'DONG_CNT': '동수', 'UNIT_CNT': '세대수', 'USEAPR_DT': '사용승인일',
        'ROAD_ADRES': '도로명주소',
    },
    'getDongInfo': {
        'COMPLEX_PK': '단지고유번호', 'DONG_NM1': '동명_공시가격',
        'DONG_NM2': '동명_건축물대장', 'DONG_NM3': '동명_도로명주소',
        'GRND_FLR_CNT': '지상층수',
    },
    'getHistInfo': {
        'COMPLEX_PK': '단지고유번호', 'NM_CHAN_YEAR': '변경년도',
        'COMPLEX_EX_NM': '변경전단지명', 'COMPLEX_PR_NM': '변경후단지명',
    },
}
DATASETS = {'getAptInfo': '15106861', 'getDongInfo': '15106866', 'getHistInfo': '15106867'}


def comparable(value, field):
    text = '' if value is None else str(value).strip()
    if field == 'USEAPR_DT':
        return text.replace('-', '')
    if field in ('DONG_CNT', 'UNIT_CNT', 'GRND_FLR_CNT') and re.fullmatch(r'[0-9]+', text):
        return str(int(text))
    return text


def probe(key, endpoint, csv_path, *, filters=None):
    url = API.rsplit('/', 1)[0] + '/' + endpoint
    fields = FIELDS[endpoint]
    report, sampled = [], []
    size = 12
    for page in (1, 2):
        timestamp = datetime.now(timezone.utc).isoformat()
        params = {'serviceKey': key, 'page': page, 'perPage': size, 'returnType': 'JSON', **(filters or {})}
        try:
            response = requests.get(url, params=params, timeout=15, allow_redirects=False)
            payload = response.json()
        except (requests.RequestException, ValueError):
            report.append({'page': page, 'state': 'unavailable', 'observed_utc': timestamp})
            break
        if not isinstance(payload, dict):
            report.append({'page': page, 'state': 'invalid_schema', 'http_status': response.status_code})
            break
        rows = payload.get('data')
        matched = payload.get('matchCount')
        total = payload.get('totalCount')
        valid = (response.ok and isinstance(rows, list) and payload.get('page') == page
                 and payload.get('perPage') == size and payload.get('currentCount') == len(rows)
                 and type(matched) is int and type(total) is int and 0 <= matched <= total
                 and len(rows) == min(size, max(0, matched - (page - 1) * size))
                 and all(isinstance(row, dict) and set(fields) <= row.keys() for row in rows)
                 and (not report or matched == report[0]['matched_rows'] and total == report[0]['total_rows']))
        report.append({'page': page, 'http_status': response.status_code,
                       'state': 'observed' if valid else 'invalid_schema' if response.ok else 'http_error',
                       'provider_code': payload.get('code') if type(payload.get('code')) is int else None,
                       'matched_rows': matched if valid else None, 'total_rows': total if valid else None,
                       'current_rows': len(rows) if valid else None, 'observed_utc': timestamp,
                       'response_sha256': hashlib.sha256(response.content).hexdigest(),
                       'fields': sorted(set.intersection(*(set(row) for row in rows))) if valid and rows else []})
        if not valid:
            break
        sampled.extend(tuple(comparable(row[field], field) for field in fields) for row in rows)
        if matched <= page * size:
            break
    parity = None
    if sampled and csv_path:
        with csv_path.open(encoding='cp949', newline='') as stream:
            reader = csv.DictReader(stream)
            if not set(fields.values()) <= set(reader.fieldnames or ()):
                raise ValueError('unexpected REB CSV schema')
            expected = Counter(tuple(comparable(row[column], field)
                                     for field, column in fields.items()) for row in reader)
        actual = Counter(sampled)
        parity = {'rows_checked': len(sampled), 'exact_csv_rows': sum((actual & expected).values()),
                  'csv_row_count': sum(expected.values()),
                  'csv_sha256': hashlib.sha256(csv_path.read_bytes()).hexdigest()}
        if endpoint == 'getAptInfo':
            pnu_idx, addr_idx = list(fields).index('PNU'), list(fields).index('ADRES')
            projected = Counter()
            for row, count in expected.items():
                resolved = reb_address_lot(row[pnu_idx], row[addr_idx])
                projected[row[:pnu_idx] + (resolved,) + row[pnu_idx + 1:]] += count
            parity['exact_csv_rows_after_address_sublot_recovery'] = sum((actual & projected).values())
    return {'url': url, 'filters': filters or {}, 'pages': report, 'csv_parity': parity}


def download_csv(dataset, output):
    catalog = f'{BASE}/data/{dataset}/fileData.do'
    page, _, _, _ = fetch(catalog)
    detail, serial = re.search(rf"fn_fileDataDown\('{dataset}',\s*'([^']+)',\s*'[^']*',\s*'(\d+)'",
                               page.decode('utf8')).groups()
    form = urlencode({'publicDataPk': dataset, 'publicDataDetailPk': detail,
                      'fileDetailSn': serial, 'publicDataTyCode': 'PR0051'}).encode()
    resolution, _, _, _ = fetch(BASE + '/tcs/dss/selectFileDataDownload.do', form)
    resolved = json.loads(resolution)
    if resolved.get('status') is not True:
        raise ValueError('REB file binding unavailable')
    name = resolved['dataSetFileDetailInfo']['dataNm']
    if not name.endswith('20260831'):
        raise ValueError('a new REB file edition requires review')
    params = urlencode({k: resolved[k] for k in ('atchFileId', 'fileDetailSn')})
    raw, status, _, _ = fetch(BASE + '/cmm/cmm/fileDownload.do?' + params)
    if not raw.decode('cp949').startswith('단지고유번호,'):
        raise ValueError('unexpected REB file schema')
    with output.open('xb') as stream:
        stream.write(raw)
    return {'catalog': catalog, 'edition': name, 'http_status': status, 'bytes': len(raw),
            'retrieved_utc': datetime.now(timezone.utc).isoformat(),
            'sha256': hashlib.sha256(raw).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--env-file', type=Path, help='optional explicit live API probe')
    parser.add_argument('--reuse-csv', action='store_true', help='compare the already captured base CSV')
    parser.add_argument('--related-csv', action='store_true', help='include building and name history CSVs')
    args = parser.parse_args()
    sources = {}
    paths = {'getAptInfo': args.output}
    if args.related_csv:
        paths.update({endpoint: args.output.with_name(dataset + '.csv')
                      for endpoint, dataset in DATASETS.items() if endpoint != 'getAptInfo'})
    for endpoint, path in paths.items():
        dataset = DATASETS[endpoint]
        if args.reuse_csv and path.is_file():
            sources[endpoint] = {'catalog': f'{BASE}/data/{dataset}/fileData.do',
                                 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                 'observation': 'retained_csv'}
        else:
            sources[endpoint] = download_csv(dataset, path)
    report = {'csv': sources, 'api': {}}
    if args.env_file:
        configured = load_credentials(args.env_file, additional_service_keys=(APPLYHOME_KEY,))
        if configured[APPLYHOME_KEY]:
            for endpoint, path in paths.items():
                filters = {'cond[ADRES::LIKE]': '부산광역시 동구'} if endpoint == 'getAptInfo' else None
                report['api'][endpoint] = probe(os.environ[APPLYHOME_KEY], endpoint, path, filters=filters)
        else:
            report['api_state'] = 'credential_unavailable'
    args.output.with_suffix('.manifest.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
