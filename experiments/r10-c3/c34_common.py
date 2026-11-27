"""C3·C4 공용: 원문 manifest·관측값·요청 통계·CSV 쓰기. 원문 캐시가 있을 때만 쓰는 함수(manifest·request_stats)와
캐시 없이 도는 함수(write_csv·observation)를 나눈다."""
import csv
import glob
import hashlib
import json
from datetime import datetime
from pathlib import Path

from c3_fetch import C34_RAW, READONLY_RAWS, locate_doc

ALL_RAWS = [C34_RAW, *READONLY_RAWS]
DART_VIEW = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={}'
DART_API = 'https://opendart.fss.or.kr/api/document.xml?rcept_no={}'

COMMON_FIELDS = ['site_id', 'borrower_id', 'facility_id', 'loan_type', 'tranche_id', 'as_of_date', 'event_date',
                 'commitment_amount', 'outstanding_amount', 'interest_rate', 'maturity_date', 'source_document_id',
                 'source_location', 'source_version', 'evidence_status', 'verification_status']


def write_csv(path, rows, fields=None):
    fields = fields or list(rows[0].keys())
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        for r in rows:
            w.writerow({k: ('' if r.get(k) is None else r.get(k)) for k in fields})


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def _list_index():
    """모든 원문 폴더의 공시목록 JSON → 접수번호별 (회사, 보고서명, 접수일)."""
    idx = {}
    for raw in ALL_RAWS:
        for f in glob.glob(str(raw / 'list_*.json')):
            data = json.loads(Path(f).read_text(encoding='utf-8'))
            for row in data.get('list', []):
                idx.setdefault(row['rcept_no'], (row.get('corp_name'), row.get('report_nm', '').strip(), row.get('rcept_dt')))
    return idx


def _log_index():
    """요청 로그 → URL 일부(접수번호·KIND 경로)별 첫 성공 기록과 폴더."""
    idx = {}
    for raw in ALL_RAWS:
        log = raw / 'requests_log.jsonl'
        if not log.exists():
            continue
        for line in log.read_text(encoding='utf-8').splitlines():
            e = json.loads(line)
            key = e['url'].split('rcept_no=')[-1] if 'rcept_no=' in e['url'] else e['url']
            idx.setdefault(key, (e, raw.name))
    return idx


def manifest(source_files, usage, extra=()):
    """source_files: zip 안 파일명 또는 kind_ 파일명 목록. usage: {source_file: 'dev'|'holdout'|...}."""
    lists, logs = _list_index(), _log_index()
    rows, seen = [], set()
    for sf in source_files:
        rcept = sf[5:19] if sf.startswith('kind_') else sf[:14]
        key = (rcept, sf.startswith('kind_'))
        if key in seen:
            continue
        seen.add(key)
        corp, report, dt = lists.get(rcept, (None, None, None))
        if sf.startswith('kind_'):
            path = next((r / sf for r in ALL_RAWS if (r / sf).exists()), None)
            entry, folder = next(((e, f) for k, (e, f) in logs.items() if rcept in k and 'kind' in k), (None, None))
            api = entry['url'] if entry else None
        else:
            path = locate_doc(rcept)
            entry, folder = logs.get(rcept, (None, None))
            api = DART_API.format(rcept)
        rows.append({
            'source_id': f'S{len(rows) + 1:03d}', 'kind': 'kind_html' if sf.startswith('kind_') else 'document',
            'rcept_no': rcept, 'corp_name': corp, 'report_nm': report, 'rcept_dt': dt,
            'public_url': DART_VIEW.format(rcept) if not sf.startswith('kind_') else api,
            'api_url_sanitized': api, 'retrieved_at_utc': entry['at'] if entry else None,
            'http_status': entry.get('http') if entry else None, 'bytes': path.stat().st_size if path else None,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest() if path else None,
            'access_status': 'retrieved' if path else 'missing',
            'cache': ('fetched_this_task:' if folder == C34_RAW.name else 'cache:') + (path.parent.name if path else ''),
            'used_in': usage.get(sf, 'dev'), 'note': ''})
    rows.extend(extra)
    return rows


def list_rows(note):
    """이번 작업에서 받은 공시목록 요청(list.json) → manifest 행."""
    log = C34_RAW / 'requests_log.jsonl'
    entries = [json.loads(x) for x in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
    out = []
    for e in entries:
        if 'list.json' not in e['url']:
            continue
        out.append({'source_id': f'L{len(out) + 1:03d}', 'kind': 'list', 'rcept_no': None, 'corp_name': None, 'report_nm': None,
                    'rcept_dt': None, 'public_url': None, 'api_url_sanitized': e['url'], 'retrieved_at_utc': e['at'],
                    'http_status': e.get('http'), 'bytes': e.get('bytes'), 'sha256': e.get('sha256'),
                    'access_status': 'retrieved' if e.get('http') == 200 else 'failed', 'cache': 'fetched_this_task:' + C34_RAW.name,
                    'used_in': 'holdout_registration', 'note': note})
    return out


def request_stats():
    """이번 작업(r10c34_raw) 요청 로그: 횟수·실패·최소 간격. 다른 폴더의 마지막 요청과의 간격도 잰다."""
    log = C34_RAW / 'requests_log.jsonl'
    entries = [json.loads(x) for x in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
    times = [datetime.fromisoformat(e['at']) for e in entries]
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    other_last = {}
    for raw in READONLY_RAWS:
        lg = raw / 'requests_log.jsonl'
        if lg.exists():
            last = lg.read_text(encoding='utf-8').splitlines()[-1]
            other_last[raw.name] = json.loads(last)['at']
    first_gap = None
    if times and other_last:
        prev = max(datetime.fromisoformat(v) for v in other_last.values())
        first_gap = (times[0] - prev).total_seconds()
    return {
        'requests': len(entries),
        'by_source': {s: sum(1 for e in entries if (e.get('source') or 'opendart') == s) for s in {(e.get('source') or 'opendart') for e in entries}},
        'by_endpoint': {k: sum(1 for e in entries if k in e['url']) for k in ('list.json', 'document.xml', 'kind.krx.co.kr')},
        'failures': sum(1 for e in entries if e.get('error') or (e.get('http') not in (200,))),
        'retries': sum(1 for e in entries if e.get('attempt', 1) > 1),
        'min_gap_seconds': min(gaps) if gaps else None,
        'gap_rule_violations_5s': sum(1 for g in gaps if g < 5.0),
        'gap_from_other_folders_last_request_seconds': first_gap,
        'other_folders_last_request_utc': other_last,
        'note': '로그 시각은 초 단위(UTC). 수집기는 네 원문 폴더의 .last_request 중 최신 시각에서 5.2초를 기다린 뒤 요청한다.',
    }


def observation(case, exp, value, lineno, status='observed', verification='spec_reproduced', **kw):
    """정답 행 + 추출값 → 공통 필드 관측값."""
    field = exp['field']
    unit = exp.get('unit') or None
    rec = {k: None for k in COMMON_FIELDS}
    rec.update({
        'obs_id': exp['exp_id'], 'case_id': exp['case_id'], 'site_id': case.get('site_id'), 'borrower_id': case.get('borrower_id'),
        'facility_id': exp.get('facility_id') or None, 'loan_type': case.get('loan_type'), 'tranche_id': None,
        'field': field, 'value': value, 'unit': unit,
        'as_of_date': exp.get('as_of_date') or None, 'source_document_id': exp['source_file'][:14] if not exp['source_file'].startswith('kind_') else exp['source_file'][5:19],
        'source_location': f"{exp['source_file']}#L{lineno}", 'source_version': case.get('versions', {}).get(exp['source_file']),
        'evidence_status': status, 'verification_status': verification, 'note': exp.get('note') or None})
    if field in ('loan_balance', 'borrower_loan_balance', 'borrower_loan_balance_prior', 'outstanding_security'):
        rec['outstanding_amount'] = value
    if field in ('loan_amount', 'issue_amount'):
        rec['commitment_amount'] = value
    if field in ('guarantee_end', 'abs_maturity', 'maturity'):
        rec['maturity_date'] = value
    rec.update(kw)
    if value is None and rec['evidence_status'] == 'observed':
        # 원문 칸이 비었거나('-'·빈칸) 값을 못 읽은 경우: 공통 enum 의 unknown 으로 둔다
        rec['evidence_status'] = 'unknown'
        rec['note'] = ((rec.get('note') or '') + ' 원문 빈칸(null)').strip()
    return rec
