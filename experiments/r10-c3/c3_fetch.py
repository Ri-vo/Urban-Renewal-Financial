"""R10-C3·C4 실측 수집기 (실험 전용, CI 실행 금지).

R10-B1 dart_fetch.py(5초 간격·60초 1회 재시도·키 비노출·요청 로그)를 그대로 쓰고 저장 위치만 r10c34_raw 로 바꾼다.
- 이미 r10c_raw·r10b2_raw·r10b1_raw(읽기 전용)에 있는 공시는 다시 받지 않는다.
- 같은 키·같은 원천을 쓰는 다른 세션과도 간격을 지키도록, 요청 전에 네 폴더의 .last_request 중
  가장 최근 시각에서 5.2초가 지날 때까지 기다린다(프로세스·세션 사이 간격).
- kind 명령: 공개 KIND 페이지 1건을 같은 간격 규칙·같은 로그로 받는다(403·오류면 즉시 중단, 우회하지 않음).

  py -3.14 -I -X utf8 c3_fetch.py list <corp_code> <bgn> <end> [pblntf_ty]
  py -3.14 -I -X utf8 c3_fetch.py doc <rcept_no> ...
  py -3.14 -I -X utf8 c3_fetch.py kind <url> <save_name>
"""
import hashlib
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(r'C:\Users\home\AppData\Local\CrossReview')
C34_RAW = Path(os.environ.get('R10C34_RAW', str(BASE_DIR / 'r10c34_raw')))
READONLY_RAWS = [Path(os.environ.get('R10C_RAW_READONLY', str(BASE_DIR / 'r10c_raw'))),
                 Path(os.environ.get('R10B2_RAW_READONLY', str(BASE_DIR / 'r10b2_raw'))),
                 Path(os.environ.get('R10B1_RAW_READONLY', str(BASE_DIR / 'r10b1_raw')))]
os.environ['R10B1_RAW'] = str(C34_RAW)  # dart_fetch.RAW 를 C34 폴더로 돌린다(import 전에 설정)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-b1'))
import dart_fetch  # noqa: E402

dart_fetch.RAW = C34_RAW
_orig_get = dart_fetch._get


def _newest_stamp():
    stamps = [raw / '.last_request' for raw in [C34_RAW, *READONLY_RAWS]]
    return max([s.stat().st_mtime for s in stamps if s.exists()] or [0.0])


def _wait_shared_gap():
    wait = dart_fetch.MIN_GAP - (time.time() - _newest_stamp())
    if wait > 0:
        time.sleep(wait)


def _get_shared_gap(endpoint, params, timeout=60):
    _wait_shared_gap()
    return _orig_get(endpoint, params, timeout)


dart_fetch._get = _get_shared_gap


def locate_doc(rcept_no):
    """C34 → C → B2 → B1 순서로 원문 zip 경로를 찾는다. 없으면 None."""
    for raw in [C34_RAW, *READONLY_RAWS]:
        path = raw / f'doc_{rcept_no}.zip'
        if path.exists():
            return path
    return None


def doc(rcept_no):
    found = locate_doc(rcept_no)
    if found:
        return found, 'cache:' + found.parent.name
    return dart_fetch.document(rcept_no), 'fetched'


def kind(url, save_name):
    path = C34_RAW / save_name
    if path.exists():
        return path, 'cache'
    _wait_shared_gap()
    (C34_RAW / '.last_request').write_text('', encoding='utf-8')
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (research; low-rate)'})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body, status = resp.read(), resp.status
    except urllib.error.HTTPError as exc:
        dart_fetch._log({'at': stamp, 'url': url, 'attempt': 1, 'http': exc.code, 'error': 'http_error', 'source': 'kind'})
        raise dart_fetch.DartStopped(f'http_{exc.code}') from None
    except (urllib.error.URLError, OSError) as exc:
        dart_fetch._log({'at': stamp, 'url': url, 'attempt': 1, 'http': None, 'error': type(exc).__name__, 'source': 'kind'})
        raise dart_fetch.DartStopped('connection_failed') from None
    dart_fetch._log({'at': stamp, 'url': url, 'attempt': 1, 'http': status, 'bytes': len(body),
                     'sha256': hashlib.sha256(body).hexdigest(), 'zip': False, 'source': 'kind'})
    path.write_bytes(body)
    return path, 'fetched'


if __name__ == '__main__':
    cmd = sys.argv[1]
    try:
        if cmd == 'list':
            res = dart_fetch.list_disclosures(*sys.argv[2:])
            print('total', res['total'])
            for row in res['list']:
                print(row['rcept_no'], row['rcept_dt'], row['corp_name'], row['report_nm'])
        elif cmd == 'doc':
            for r in sys.argv[2:]:
                try:
                    print(r, *doc(r))
                except dart_fetch.DartStopped as exc:
                    print(r, 'FAILED', exc)
                    if 'connection' in str(exc) or str(exc).startswith('http_'):
                        raise
        elif cmd == 'kind':
            print(*kind(sys.argv[2], sys.argv[3]))
    except dart_fetch.DartStopped as exc:
        print('STOPPED', exc)
        sys.exit(2)
