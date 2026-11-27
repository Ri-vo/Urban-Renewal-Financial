"""R10-B2 OpenDART/KIND 실측 수집기 (실험 전용, CI 실행 금지).

R10-B1의 dart_fetch.py(5초 간격·60초 1회 재시도·키 비노출·요청 로그)를 그대로 쓰고, 저장 위치만 R10-B2 원문 폴더로 바꾼다.
이미 R10-B1 원문 폴더(r10b1_raw, 읽기 전용)에 있는 공시는 다시 받지 않는다.

  py -3.14 -I -X utf8 b2_fetch.py list <corp_code> <bgn> <end> [pblntf_ty]
  py -3.14 -I -X utf8 b2_fetch.py doc <rcept_no> ...
  py -3.14 -I -X utf8 b2_fetch.py kind <url> <name>      # KIND 판본(공개 URL) 1건, 같은 5초 간격 규칙
"""
import hashlib
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

B2_RAW = Path(os.environ.get('R10B2_RAW', r'C:\Users\home\AppData\Local\CrossReview\r10b2_raw'))
B1_RAW = Path(os.environ.get('R10B1_RAW_READONLY', r'C:\Users\home\AppData\Local\CrossReview\r10b1_raw'))
os.environ['R10B1_RAW'] = str(B2_RAW)  # dart_fetch.RAW 를 B2 폴더로 돌린다(import 전에 설정)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-b1'))
import dart_fetch  # noqa: E402

dart_fetch.RAW = B2_RAW  # 환경변수와 별도로 속성도 B2 폴더로 고정

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) research-script'


def locate_doc(rcept_no):
    """B2 → B1 순서로 원문 zip 경로를 찾는다. 없으면 None."""
    for raw in (B2_RAW, B1_RAW):
        path = raw / f'doc_{rcept_no}.zip'
        if path.exists():
            return path
    return None


def doc(rcept_no):
    found = locate_doc(rcept_no)
    if found:
        return found, 'cache:' + found.parent.name
    return dart_fetch.document(rcept_no), 'fetched'


def kind(url, name):
    path = B2_RAW / name
    if path.exists():
        return path
    stampfile = B2_RAW / '.last_request'
    prev = stampfile.stat().st_mtime if stampfile.exists() else 0.0
    wait = dart_fetch.MIN_GAP - (time.time() - prev)
    if wait > 0:
        time.sleep(wait)
    stampfile.write_text('', encoding='utf-8')
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body, status = resp.read(), resp.status
    except Exception as exc:  # 1회만 시도하고 기록 (KIND는 우회하지 않는다)
        dart_fetch._log({'at': stamp, 'url': url, 'attempt': 1, 'http': getattr(exc, 'code', None),
                         'error': type(exc).__name__, 'source': 'kind'})
        raise
    dart_fetch._log({'at': stamp, 'url': url, 'attempt': 1, 'http': status, 'bytes': len(body),
                     'sha256': hashlib.sha256(body).hexdigest(), 'zip': False, 'source': 'kind'})
    path.write_bytes(body)
    return path


if __name__ == '__main__':
    cmd = sys.argv[1]
    try:
        if cmd == 'list':
            res = dart_fetch.list_disclosures(*sys.argv[2:])
            print('total', res['total'])
        elif cmd == 'doc':
            for r in sys.argv[2:]:
                try:
                    print(r, *doc(r))
                except dart_fetch.DartStopped as exc:
                    print(r, 'FAILED', exc)
                    if 'connection' in str(exc) or str(exc).startswith('http_'):
                        raise
        elif cmd == 'kind':
            print(kind(sys.argv[2], sys.argv[3]))
    except dart_fetch.DartStopped as exc:
        print('STOPPED', exc)
        sys.exit(2)
