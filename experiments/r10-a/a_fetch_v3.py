"""holdout v3 원문 수집(실험 전용, CI 실행 금지) + source_manifest_holdout_v3.csv 생성. 11-29.

- 등록부(holdout_registry_v3.json)의 접수번호만 받는다. 저장 위치는 r10a_h3_raw(a_h3_env 배선). 다른 폴더는 읽기만.
- 키는 환경변수(DART_API_KEY)에서 dart_fetch 가 읽는다. 키는 출력·로그·파일에 남기지 않는다(로그 URL 은 dart_fetch.sanitize).
- 간격: a_fetch._get_shared_gap(모든 원문 폴더 .last_request 최신 + 5.2초), 병렬 없음(한 프로세스에서 차례로).
- 연결 오류는 dart_fetch 가 60초 뒤 1회 재시도한다. HTTP 오류·zip 아님은 여기서 60초 뒤 1회만 다시 시도한다(403 은 다시 시도하지 않는다).
  그래도 실패하면 그 공시를 실패로 적고 멈춘다(남은 공시 요청 안 함).

  py -3.14 -I -X utf8 a_fetch_v3.py fetch      # 실측
  py -3.14 -I -X utf8 a_fetch_v3.py manifest   # 요청 로그 → source_manifest_holdout_v3.csv
"""
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a_h3_env import H3_RAW, dart_fetch  # noqa: E402
import a_fetch  # noqa: E402

REG = HERE / 'holdout_registry_v3.json'
MANIFEST = HERE / 'source_manifest_holdout_v3.csv'
RETRY_WAIT = 60  # 사용자 규칙(연결 오류 60초 뒤 1회)과 같은 값


def fetch():
    reg = json.loads(REG.read_text(encoding='utf-8'))
    for f in reg['filings']:
        rc = f['rcept_no']
        if not rc:
            print(f['holdout_id'], 'n=0')
            continue
        found = a_fetch.locate_doc(rc)
        if found:
            assert found.parent == H3_RAW, f'{rc} 가 다른 원문 폴더에 있다({found.parent.name}). 미사용이 아니다.'
            print(f['holdout_id'], rc, 'cached')
            continue
        for attempt in (1, 2):
            try:
                dart_fetch.document(rc)
                print(f['holdout_id'], rc, 'fetched')
                break
            except dart_fetch.DartStopped as exc:
                msg = str(exc)
                print(f['holdout_id'], rc, 'FAILED', msg, 'attempt', attempt)
                if attempt == 2 or msg == 'http_403' or msg.startswith('connection') or msg == 'no_api_key':
                    print('STOPPED at', rc)
                    sys.exit(2)
                time.sleep(RETRY_WAIT)


def manifest():
    reg = json.loads(REG.read_text(encoding='utf-8'))
    by_rc = {f['rcept_no']: f for f in reg['filings'] if f['rcept_no']}
    cols = ['kind', 'holdout_id', 'rcept_no', 'corp_code', 'corp_name', 'report_nm', 'api_url_sanitized', 'requested_at_utc',
            'attempt', 'http', 'dart_status', 'bytes', 'response_sha256', 'local_file', 'local_file_sha256']
    rows = []
    for line in (H3_RAW / 'requests_log.jsonl').read_text(encoding='utf-8').splitlines():
        e = json.loads(line)
        assert 'crtfc_key' not in e['url']
        q = dict(p.split('=', 1) for p in e['url'].split('?', 1)[1].split('&')) if '?' in e['url'] else {}
        kind = 'document' if 'document.xml' in e['url'] else 'list' if 'list.json' in e['url'] else 'other'
        rc = q.get('rcept_no', '')
        f = by_rc.get(rc, {})
        local = H3_RAW / f'doc_{rc}.zip' if rc else None
        rows.append({'kind': kind, 'holdout_id': f.get('holdout_id', ''), 'rcept_no': rc,
                     'corp_code': f.get('corp_code', q.get('corp_code', '')), 'corp_name': f.get('filer', ''),
                     'report_nm': f.get('report', ''), 'api_url_sanitized': e['url'], 'requested_at_utc': e['at'],
                     'attempt': e.get('attempt'), 'http': e.get('http'), 'dart_status': e.get('dart_status', ''),
                     'bytes': e.get('bytes', ''), 'response_sha256': e.get('sha256', ''),
                     'local_file': (H3_RAW.name + '/' + local.name) if local and local.exists() else '',
                     'local_file_sha256': hashlib.sha256(local.read_bytes()).hexdigest() if local and local.exists() else ''})
    with open(MANIFEST, 'w', encoding='utf-8', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=cols, lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)
    print('manifest rows', len(rows), {k: sum(1 for r in rows if r['kind'] == k) for k in ('list', 'document', 'other')},
          'http200', sum(1 for r in rows if r['http'] == 200))


if __name__ == '__main__':
    {'fetch': fetch, 'manifest': manifest}[sys.argv[1]]()
