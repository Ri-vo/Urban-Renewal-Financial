"""R10-A 실측 수집기 (실험 전용, CI 실행 금지).

R10-B1 `dart_fetch`(5초 간격·연결 오류 60초 1회 재시도·키 비노출·요청 로그)를 import 해 쓰고 저장 위치만 r10a_raw 로 바꾼다.
- 같은 키를 쓰는 다른 작업과도 간격을 지키도록, 요청 전에 모든 원문 폴더(r10a·r10c34·r10c·r10b2·r10b1·r15)의
  `.last_request` 중 가장 최근 시각에서 5.2초가 지날 때까지 기다린다.
- 이미 다른 폴더에 있는 공시는 다시 받지 않는다(같은 접수번호 재요청 금지).
- 연결 오류 2회(재시도 포함)·HTTP 오류가 나면 DartStopped 로 멈추고, 그 원천 요청을 더 하지 않는다.

  py -3.14 -I -X utf8 a_fetch.py list <corp_code> <bgn> <end> [pblntf_ty]
  py -3.14 -I -X utf8 a_fetch.py doc <rcept_no> ...
"""
import os
import sys
import time
from pathlib import Path

BASE_DIR = Path(os.environ.get('CROSSREVIEW_DIR', r'C:\Users\home\AppData\Local\CrossReview'))
A_RAW = BASE_DIR / 'r10a_raw'
READONLY_RAWS = [BASE_DIR / n for n in ('r10c34_raw', 'r10c_raw', 'r10b2_raw', 'r10b1_raw', 'r15_raw')]
ALL_RAWS = [A_RAW, *READONLY_RAWS]

os.environ['R10B1_RAW'] = str(A_RAW)  # dart_fetch.RAW 를 import 전에 r10a_raw 로 돌린다
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-b1'))
import dart_fetch  # noqa: E402

dart_fetch.RAW = A_RAW
_orig_get = dart_fetch._get


def newest_stamp():
    stamps = [raw / '.last_request' for raw in ALL_RAWS]
    return max([s.stat().st_mtime for s in stamps if s.exists()] or [0.0])


def _get_shared_gap(endpoint, params, timeout=60):
    wait = dart_fetch.MIN_GAP - (time.time() - newest_stamp())
    if wait > 0:
        time.sleep(wait)
    return _orig_get(endpoint, params, timeout)


dart_fetch._get = _get_shared_gap


def locate_doc(rcept_no):
    """모든 원문 폴더에서 doc_<접수번호>.zip 을 찾는다. 없으면 None."""
    for raw in ALL_RAWS:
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
                print(row['rcept_no'], row['rcept_dt'], row['corp_name'], row['report_nm'].strip())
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
