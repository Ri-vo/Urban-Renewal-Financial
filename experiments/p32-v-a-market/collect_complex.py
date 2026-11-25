"""Acquire the public REB complex edition, optionally probing the credentialed API."""
import argparse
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
from tools.r3_validation.config.env import load_credentials

CATALOG = f'{BASE}/data/15106861/fileData.do'
API = 'https://api.odcloud.kr/api/AptIdInfoSvc/v1/getAptInfo'
KEY = 'REB_APT_COMPLEX_DETAIL_API_KEY'


def probe(key):
    report = []
    for page in (1, 2):
        try:
            response = requests.get(API, params={'serviceKey': key, 'page': page, 'perPage': 3,
                                                 'cond[ADRES::LIKE]': '부산광역시 동구'},
                                    timeout=15, allow_redirects=False)
            payload = response.json()
            report.append({'page': page, 'http_status': response.status_code,
                           'provider_code': payload.get('code') if type(payload.get('code')) is int else None,
                           'matched_rows': payload.get('matchCount') if response.ok else None,
                           'current_rows': payload.get('currentCount') if response.ok else None})
            if not response.ok:
                break
        except (requests.RequestException, ValueError):
            report.append({'page': page, 'state': 'unavailable'})
            break
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--env-file', type=Path, help='optional explicit live API probe')
    args = parser.parse_args()
    page, _, _, _ = fetch(CATALOG)
    detail, serial = re.search(r"fn_fileDataDown\('15106861',\s*'([^']+)',\s*'[^']*',\s*'(\d+)'",
                               page.decode('utf8')).groups()
    form = urlencode({'publicDataPk': '15106861', 'publicDataDetailPk': detail,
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
    if not raw.decode('cp949').startswith('단지고유번호,필지고유번호,주소,'):
        raise ValueError('unexpected REB file schema')
    with args.output.open('xb') as stream:
        stream.write(raw)
    manifest = {'catalog': CATALOG, 'edition': name, 'http_status': status, 'bytes': len(raw),
                'retrieved_utc': datetime.now(timezone.utc).isoformat(),
                'sha256': hashlib.sha256(raw).hexdigest()}
    if args.env_file:
        configured = load_credentials(args.env_file, additional_service_keys=(KEY,))
        manifest['api'] = {'url': API, 'pages': probe(os.environ[KEY]) if configured[KEY] else []}
    args.output.with_suffix('.manifest.json').write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf8')
    print(manifest)


if __name__ == '__main__':
    main()
