"""R10-B1 OpenDART 실측 수집기 (실험 전용, 생산 코드 아님).

- 키는 환경변수 DART_API_KEY / OPENDART_API_KEY / DART_KEY 에서만 읽고, 출력·로그·파일에 남기지 않는다.
- 요청 사이 최소 5초, 병렬 금지. 연결 오류는 60초 쉬고 1번만 재시도, 그래도 실패면 DartStopped.
- 원문(zip/xml/json)은 저장소 밖 RAW 폴더에 rcept_no 단위로 캐시한다. 캐시가 있으면 요청하지 않는다.
- 요청 로그(requests_log.jsonl, RAW 폴더)에는 엔드포인트·키 제거 파라미터·HTTP 상태·DART status·바이트·SHA256만 남긴다.

사용 예 (실측, CI에서 실행 금지):
  py -3.14 -I -X utf8 dart_fetch.py list <corp_code> <bgn YYYYMMDD> <end YYYYMMDD> [pblntf_ty]
  py -3.14 -I -X utf8 dart_fetch.py doc <rcept_no>
  py -3.14 -I -X utf8 dart_fetch.py corpcode
"""
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

BASE = 'https://opendart.fss.or.kr/api/'
RAW = Path(os.environ.get('R10B1_RAW', r'C:\Users\home\AppData\Local\CrossReview\r10b1_raw'))
MIN_GAP = 5.2
_last = [0.0]


class DartStopped(Exception):
    pass


def _key():
    for name in ('DART_API_KEY', 'OPENDART_API_KEY', 'DART_KEY'):
        if os.environ.get(name):
            return os.environ[name]
    raise DartStopped('no_api_key')


def sanitize(url):
    """URL에서 crtfc_key 파라미터를 제거한다."""
    parts = urllib.parse.urlsplit(url)
    query = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query) if k != 'crtfc_key']
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def _log(entry):
    RAW.mkdir(parents=True, exist_ok=True)
    with open(RAW / 'requests_log.jsonl', 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + '\n')


def _get(endpoint, params, timeout=60):
    url = BASE + endpoint + '?' + urllib.parse.urlencode({'crtfc_key': _key(), **params})
    public = sanitize(url)
    for attempt in (1, 2):
        stampfile = RAW / '.last_request'
        prev = max(_last[0], stampfile.stat().st_mtime if stampfile.exists() else 0.0)
        wait = MIN_GAP - (time.time() - prev)
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        RAW.mkdir(parents=True, exist_ok=True)
        stampfile.write_text('', encoding='utf-8')  # 프로세스 사이 간격도 지키기 위한 시각 기록
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                body = resp.read()
                status = resp.status
        except urllib.error.HTTPError as exc:  # 메시지에 URL이 섞일 수 있어 코드만 기록
            _log({'at': stamp, 'url': public, 'attempt': attempt, 'http': exc.code, 'error': 'http_error'})
            raise DartStopped(f'http_{exc.code}') from None
        except (urllib.error.URLError, OSError) as exc:
            _log({'at': stamp, 'url': public, 'attempt': attempt, 'http': None, 'error': type(exc).__name__})
            if attempt == 1:
                time.sleep(60)
                continue
            raise DartStopped('connection_failed_twice') from None
        entry = {'at': stamp, 'url': public, 'attempt': attempt, 'http': status, 'bytes': len(body),
                 'sha256': hashlib.sha256(body).hexdigest(), 'zip': body[:2] == b'PK'}
        if not entry['zip']:
            try:
                entry['dart_status'] = json.loads(body.decode('utf-8')).get('status')
            except ValueError:
                text = body.decode('utf-8', 'replace')
                entry['dart_status'] = text.split('<status>')[1].split('</status>')[0] if '<status>' in text else None
        _log(entry)
        return body, entry
    raise DartStopped('unreachable')


def list_disclosures(corp_code, bgn, end, pblntf_ty=None):
    """공시 목록 전 페이지를 받아 RAW/list_<corp>_<bgn>_<end>[_ty].json 으로 저장한다."""
    name = f'list_{corp_code}_{bgn}_{end}' + (f'_{pblntf_ty}' if pblntf_ty else '') + '.json'
    path = RAW / name
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    rows, page, total_pages = [], 1, 1
    while page <= total_pages:
        params = {'corp_code': corp_code, 'bgn_de': bgn, 'end_de': end, 'page_no': page, 'page_count': 100}
        if pblntf_ty:
            params['pblntf_ty'] = pblntf_ty
        body, _ = _get('list.json', params)
        data = json.loads(body.decode('utf-8'))
        if data.get('status') not in ('000', '013'):
            raise DartStopped('dart_status_' + str(data.get('status')))
        rows.extend(data.get('list', []))
        total_pages = int(data.get('total_page') or 1)
        page += 1
    out = {'corp_code': corp_code, 'bgn': bgn, 'end': end, 'pblntf_ty': pblntf_ty, 'total': len(rows), 'list': rows}
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    return out


def document(rcept_no):
    """공시서류 원본(zip)을 RAW/doc_<rcept_no>.zip 으로 저장하고 경로를 돌려준다."""
    path = RAW / f'doc_{rcept_no}.zip'
    if path.exists():
        return path
    body, entry = _get('document.xml', {'rcept_no': rcept_no})
    if not entry['zip']:
        (RAW / f'doc_{rcept_no}.status.txt').write_text(str(entry.get('dart_status')), encoding='utf-8')
        raise DartStopped('not_zip_status_' + str(entry.get('dart_status')))
    path.write_bytes(body)
    return path


def corpcode():
    path = RAW / 'corpCode.zip'
    if not path.exists():
        body, entry = _get('corpCode.xml', {})
        if not entry['zip']:
            raise DartStopped('corpcode_not_zip')
        path.write_bytes(body)
    return path


def doc_texts(zip_path):
    """zip 안 각 파일의 텍스트(utf-8, 실패 시 euc-kr)를 {이름: 텍스트}로 돌려준다."""
    out = {}
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            raw = zf.read(name)
            for enc in ('utf-8', 'euc-kr', 'cp949'):
                try:
                    out[name] = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
    return out


if __name__ == '__main__':
    cmd = sys.argv[1]
    try:
        if cmd == 'list':
            res = list_disclosures(*sys.argv[2:])
            print('total', res['total'])
        elif cmd == 'doc':
            for r in sys.argv[2:]:
                try:
                    print(r, document(r))
                except DartStopped as exc:
                    print(r, 'FAILED', exc)
                    if 'connection' in str(exc) or str(exc).startswith('http_'):
                        raise
        elif cmd == 'corpcode':
            print(corpcode())
    except DartStopped as exc:
        print('STOPPED', exc)
        sys.exit(2)
