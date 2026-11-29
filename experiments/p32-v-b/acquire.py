"""Explicit live acquisition; output must be new, outside the tracked experiment.

No API key, credentials, or responses containing keys are persisted.
"""
import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SOURCES = {
    'notices': ('15101046', 'uddi:14a46595-03dd-47d3-a418-d64e52820598'),
    'types': ('15101047', 'uddi:69236f4f-13ff-4ecb-a429-ed5398f2b459'),
    'occupancy': ('15111714', 'uddi:0b257760-ac19-4841-adb4-b38b4d153397'),
}
BASE = 'https://www.data.go.kr'


def fetch(url, data=None):
    start = time.monotonic()
    with urlopen(Request(url, data=data, headers={'User-Agent': 'P32-validation/1.0'}), timeout=60) as response:
        body = response.read()
        return body, response.status, round(time.monotonic() - start, 3), response.headers.get_content_type()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = []
    for name, (pk, detail) in SOURCES.items():
        entry = {'source': name, 'catalog': f'{BASE}/data/{pk}/fileData.do',
                 'retrieved_utc': datetime.now(timezone.utc).isoformat(), 'requests': []}
        try:
            body, status, elapsed, kind = fetch(entry['catalog'])
            entry['requests'].append({'step': 'catalog', 'status': status, 'seconds': elapsed, 'bytes': len(body)})
            # Refuse to guess a new file number if the portal's advertised binding changes.
            pattern = r"fn_fileDataDown\('" + pk + r"',\s*'" + re.escape(detail) + r"',\s*'[^']*',\s*'(\d+)'"
            match = re.search(pattern, body.decode('utf-8'))
            if not match:
                raise ValueError('catalog file binding not found')
            form = urlencode({'publicDataPk': pk, 'publicDataDetailPk': detail,
                              'fileDetailSn': match.group(1), 'publicDataTyCode': 'PR0051'}).encode()
            body, status, elapsed, kind = fetch(BASE + '/tcs/dss/selectFileDataDownload.do', form)
            entry['requests'].append({'step': 'resolve', 'status': status, 'seconds': elapsed, 'bytes': len(body)})
            resolved = json.loads(body)
            if not resolved.get('status'):
                raise ValueError('portal refused file resolution')
            info = resolved['dataSetFileDetailInfo']
            entry['advertised_name'] = info.get('dataNm')
            entry['advertised_rows'] = info.get('atchFileCo')
            params = urlencode({'atchFileId': resolved['atchFileId'], 'fileDetailSn': resolved['fileDetailSn']})
            body, status, elapsed, kind = fetch(BASE + '/cmm/cmm/fileDownload.do?' + params)
            entry['requests'].append({'step': 'download', 'status': status, 'seconds': elapsed, 'bytes': len(body), 'content_type': kind})
            if kind in ('text/html', 'application/json') or not body:
                raise ValueError('download returned an error page, not a data file')
            path = args.output / (name + '.csv')
            path.write_bytes(body)
            entry.update({'file': path.name, 'sha256': hashlib.sha256(body).hexdigest(), 'status': 'downloaded'})
        except Exception as exc:
            entry.update({'status': 'failed', 'error': f'{type(exc).__name__}: {exc}'})
        manifest.append(entry)
    # Pinned edition; a new month must be explicitly selected after inspecting metadata.
    filename = '미분양주택현황(2026년9월말)_통계누리.xlsx'
    params = urlencode({'oFileName': filename, 'rFileName': filename, 'midpath': '/stat_file/'})
    entry = {'source': 'unsold', 'edition': '2026-09', 'retrieved_utc': datetime.now(timezone.utc).isoformat(),
             'metadata': 'https://stat.molit.go.kr/portal/cate/statMetaView.do?hAppr=1&hFormId=2086&hPoint=00&hRsId=32&hSelectId=2086'}
    try:
        body, status, elapsed, kind = fetch('https://stat.molit.go.kr/portal/common/downLoadFile.do?' + params)
        entry['requests'] = [{'step': 'download', 'status': status, 'seconds': elapsed, 'bytes': len(body), 'content_type': kind}]
        if not body.startswith(b'PK\x03\x04'):
            raise ValueError('response is not an XLSX')
        (args.output / 'unsold.xlsx').write_bytes(body)
        entry.update({'file': 'unsold.xlsx', 'sha256': hashlib.sha256(body).hexdigest(), 'status': 'downloaded'})
    except Exception as exc:
        entry.update({'status': 'failed', 'error': f'{type(exc).__name__}: {exc}'})
    manifest.append(entry)
    revision_url = ('https://prugio.com/hb/2025/gocheok/assets/pdf/'
        '250711_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8_'
        '%EB%AC%B4%EC%88%9C%EC%9C%84%28%EC%82%AC%ED%9B%84%29_%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0%28%EC%A0%95%EC%A0%95%29.pdf')
    entry = {'source': 'gocheok_revision', 'url': revision_url, 'retrieved_utc': datetime.now(timezone.utc).isoformat()}
    try:
        body, status, elapsed, kind = fetch(revision_url)
        entry['requests'] = [{'step': 'download', 'status': status, 'seconds': elapsed, 'bytes': len(body), 'content_type': kind}]
        if not body.startswith(b'%PDF'):
            raise ValueError('response is not a PDF')
        (args.output / 'gocheok_revision.pdf').write_bytes(body)
        entry.update({'file': 'gocheok_revision.pdf', 'sha256': hashlib.sha256(body).hexdigest(), 'status': 'downloaded'})
    except Exception as exc:
        entry.update({'status': 'failed', 'error': f'{type(exc).__name__}: {exc}'})
    manifest.append(entry)
    (args.output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
