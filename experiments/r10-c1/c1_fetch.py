"""R10-C1·C2 OpenDART 실측 수집기 (실험 전용, CI 실행 금지).

R10-B1의 dart_fetch.py(5초 간격·60초 1회 재시도·키 비노출·요청 로그)를 그대로 쓰고, 저장 위치만 R10-C 원문 폴더로 바꾼다.
- 이미 R10-B1·B2 원문 폴더(읽기 전용)에 있는 공시는 다시 받지 않는다.
- 다른 세션(C3·C4 등)과 같은 키를 쓸 수 있으므로, 요청 전에 r10b1_raw·r10b2_raw·r10c_raw 의
  .last_request 중 가장 최근 시각에서 5.2초가 지날 때까지 기다린다(프로세스·세션 사이 간격).

  py -3.14 -I -X utf8 c1_fetch.py list <corp_code> <bgn> <end> [pblntf_ty]
  py -3.14 -I -X utf8 c1_fetch.py doc <rcept_no> ...
"""
import os
import sys
import time
from pathlib import Path

BASE_DIR = Path(r'C:\Users\home\AppData\Local\CrossReview')
C_RAW = Path(os.environ.get('R10C_RAW', str(BASE_DIR / 'r10c_raw')))
READONLY_RAWS = [Path(os.environ.get('R10B2_RAW_READONLY', str(BASE_DIR / 'r10b2_raw'))),
                 Path(os.environ.get('R10B1_RAW_READONLY', str(BASE_DIR / 'r10b1_raw')))]
os.environ['R10B1_RAW'] = str(C_RAW)  # dart_fetch.RAW 를 C 폴더로 돌린다(import 전에 설정)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-b1'))
import dart_fetch  # noqa: E402

dart_fetch.RAW = C_RAW
_orig_get = dart_fetch._get


def _newest_stamp():
    stamps = [raw / '.last_request' for raw in [C_RAW, *READONLY_RAWS]]
    return max([s.stat().st_mtime for s in stamps if s.exists()] or [0.0])


def _get_shared_gap(endpoint, params, timeout=60):
    wait = dart_fetch.MIN_GAP - (time.time() - _newest_stamp())
    if wait > 0:
        time.sleep(wait)
    return _orig_get(endpoint, params, timeout)


dart_fetch._get = _get_shared_gap


def locate_doc(rcept_no):
    """C → B2 → B1 순서로 원문 zip 경로를 찾는다. 없으면 None."""
    for raw in [C_RAW, *READONLY_RAWS]:
        path = raw / f'doc_{rcept_no}.zip'
        if path.exists():
            return path
    return None


def doc(rcept_no):
    found = locate_doc(rcept_no)
    if found:
        return found, 'cache:' + found.parent.name
    return dart_fetch.document(rcept_no), 'fetched'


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
    except dart_fetch.DartStopped as exc:
        print('STOPPED', exc)
        sys.exit(2)
