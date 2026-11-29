"""R10-B2 재현 파이프라인 (로컬 원문 필요, 네트워크 요청 없음, CI에서 실행하지 않음).

  py -3.14 -I -X utf8 b2_pipeline.py      # 원문 → observations.json, validation_results.json, source_manifest.csv, case_matrix.csv, coverage_gap.csv

원문은 저장소 밖 R10-B2 원문 폴더(없으면 R10-B1 원문 폴더, 읽기 전용)에서 찾는다.
"""
import csv
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))

from doc_text import to_lines  # noqa: E402  (R10-B1)
from b2_extract import extract  # noqa: E402
from b2_specs import SPECS as DEV_SPECS  # noqa: E402
from b2_holdout_specs import HOLDOUT_SPECS  # noqa: E402
import b2_ledger  # noqa: E402
import b2_cases  # noqa: E402
from b2_fetch import B1_RAW, B2_RAW, locate_doc  # noqa: E402

SPECS = DEV_SPECS + HOLDOUT_SPECS
RECEIPT = re.compile(r'(\d{14})')
EVENT_FIELDS = {'borrowing_start_date', 'board_resolution_date', 'repayment_date', 'agreement_date', 'drawdown_date'}
UNITS = {'B2-05': None, 'B2-06': 'KRW_million', 'B2-08': None, 'B2-12': 'KRW', 'B2-TY': 'KRW'}
HOLDOUT_FIRST_RUN = {
    'run_at': '2026-11-26T13:44 (KST)', 'rules_frozen_step': 4,
    'holdout': {'denominator_expected_fields': 18, 'value_matches': 18, 'locator_matches': 15},
    'locator_misses': ['H007', 'H008', 'H009'],
    'locator_miss_reason': "서희 2024 반기 첫 주석형 행이 '경기도 남양주시'(띄어쓰기)라 고정 규칙(YJ5, '경기도남양주시')이 같은 값의 뒤 행 L5017을 집음. 값은 같음. 규칙은 고치지 않았다.",
    'pipeline_fix_after_first_run': "대조 키에 source_file 추가(같은 기준일 값이 다른 공시 전기 칸에 있어 dev E084가 holdout 관측값에 덮였던 집계 버그). 추출 규칙 변경 아님, holdout 수치 변화 없음.",
}
KIND_URLS = {'kind_20250513000280.htm': 'https://kind.krx.co.kr/external/2025/05/14/000354/20250513000280/91536.htm'}


def decode(raw):
    for enc in ('utf-8', 'euc-kr', 'cp949'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError('undecodable')


def load_lines(source_file):
    receipt = RECEIPT.search(source_file).group(1)
    zpath = locate_doc(receipt)
    if zpath is None:
        raise FileNotFoundError(f'doc_{receipt}.zip')
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read(source_file)
    return to_lines(decode(raw)), hashlib.sha256(zpath.read_bytes()).hexdigest(), zpath


def unit_for(case_id, field, source_file, value):
    if field.endswith(('_date', '_date_stated', '_date_before')):
        return 'date'
    if field in ('extension_months_stated',):
        return 'months'
    if field == 'extension_count_stated':
        return 'count'
    if field in ('interest_rate',):
        return 'percent'
    if field in ('loan_period', 'delay_stated'):
        return 'text'
    if field in ('extension_refused', 'subrogation_cancelled'):
        return 'flag'
    if case_id == 'B2-05':
        return 'KRW_thousand' if field in ('lender_table_sum', 'repayment_flow_amount') else 'KRW'
    if case_id == 'B2-08':
        return 'KRW' if source_file.startswith(('20250911', '20251119')) else 'KRW_million'
    return UNITS[case_id]


def run_extraction(specs=SPECS):
    cache, observations, errors = {}, [], []
    for case_id, facility, field, as_of, source_file, spec, split in specs:
        if source_file not in cache:
            cache[source_file] = load_lines(source_file)
        lines, sha, zpath = cache[source_file]
        receipt = RECEIPT.search(source_file).group(1)
        try:
            value, locator = extract(lines, spec)
            status = 'observed' if value is not None else 'unknown'
        except (LookupError, ValueError, AttributeError, IndexError) as exc:
            value, locator, status = None, None, 'unknown'
            errors.append({'case_id': case_id, 'field': field, 'as_of_date': as_of, 'split': split,
                           'error': type(exc).__name__ + ':' + str(exc)})
        if field == 'lender_table_sum' and value is not None:
            status = 'derived'  # 여러 행의 합
        observations.append({
            'case_id': case_id, 'site_id': case_id, 'borrower_id': b2_cases.BORROWER[case_id], 'facility_id': facility,
            'loan_type': b2_cases.LOAN_TYPE.get(facility), 'tranche_id': None, 'field': field, 'as_of_date': as_of,
            'value': value, 'event_date': value if field in EVENT_FIELDS else None,
            'unit': unit_for(case_id, field, source_file, value), 'source_document_id': receipt,
            'source_file': source_file, 'source_location': locator, 'source_version': f'sha256:{sha}',
            'source_container': zpath.name, 'raw_folder': zpath.parent.name, 'split': split,
            'filer': b2_cases.FILER[case_id], 'evidence_status': status, 'verification_status': None,
        })
    return observations, errors


def read_expected():
    with open(HERE / 'expected_values.csv', encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def same(expected, observed):
    if expected == 'null':
        return observed is None
    return observed is not None and str(expected).strip() == str(observed).strip()


def _score(rows):
    n = len(rows)
    vm = sum(r['value_match'] for r in rows)
    lm = sum(r['locator_match'] for r in rows)
    return {'denominator_expected_fields': n, 'value_matches': vm, 'locator_matches': lm,
            'field_accuracy': (vm / n) if n else 'not_measured'}


def validate(observations, expected):
    # 같은 기준일 값이 서로 다른 공시에 있을 수 있어(예: 전기 칸) 원문 파일까지 키에 넣는다
    index = {(o['case_id'], o['facility_id'], o['field'], o['as_of_date'], o['source_file']): o for o in observations}
    rows = []
    for e in expected:
        o = index.get((e['case_id'], e['facility_id'], e['field'], e['as_of_date'], e['source_file']))
        value_ok = bool(o) and same(e['value'], o['value'])
        locator_ok = bool(o) and o['source_location'] == e['locator'] and o['source_file'] == e['source_file']
        if o:
            o['verification_status'] = 'matches_independent_expected' if value_ok else 'mismatch'
        rows.append({'value_id': e['value_id'], 'split': e['split'], 'case_id': e['case_id'], 'field': e['field'],
                     'as_of_date': e['as_of_date'], 'expected': e['value'],
                     'observed': None if not o else o['value'], 'value_match': value_ok,
                     'locator_expected': e['locator'], 'locator_observed': None if not o else o['source_location'],
                     'locator_match': locator_ok})
    keys = {(e['case_id'], e['facility_id'], e['field'], e['as_of_date'], e['source_file']) for e in expected}
    return {
        'dev': _score([r for r in rows if r['split'] == 'dev']),
        'holdout': _score([r for r in rows if r['split'] == 'holdout']),
        'observations_without_expected': [list(k) for k in index if k not in keys],
        'rows': rows,
    }


def manifest():
    """B2 요청 로그 + 사용한 B1 캐시 원문(재요청 없음)을 한 표로."""
    log = [json.loads(line) for line in open(B2_RAW / 'requests_log.jsonl', encoding='utf-8')]
    meta = {}
    for raw in (B2_RAW, B1_RAW):
        for lst in raw.glob('list_*.json'):
            for r in json.loads(lst.read_text(encoding='utf-8'))['list']:
                meta[r['rcept_no']] = r
    used = {RECEIPT.search(s[4]).group(1): s[6] for s in SPECS}
    out, seen = [], set()
    for i, entry in enumerate(log, 1):
        url = entry['url']
        m = re.search(r'rcept_no=(\d{14})', url) or (re.search(r'/(\d{14})/', url) if entry.get('source') == 'kind' else None)
        receipt = m.group(1) if m else ''
        seen.add(receipt)
        r = meta.get(receipt, {})
        kind = ('kind_html' if entry.get('source') == 'kind' else 'document' if 'document.xml' in url
                else 'list' if 'list.json' in url else 'other')
        status = ('retrieved' if entry.get('zip') or entry.get('dart_status') == '000' or (kind == 'kind_html' and entry.get('http') == 200)
                  else 'no_data_013' if entry.get('dart_status') == '013' else 'failed')
        out.append({
            'source_id': f'R{i:03d}', 'kind': kind, 'rcept_no': receipt, 'corp_name': r.get('corp_name', ''),
            'report_nm': r.get('report_nm', '').strip(), 'rcept_dt': r.get('rcept_dt', ''),
            'public_url': (url if kind == 'kind_html' else f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}' if receipt else ''),
            'api_url_sanitized': '' if kind == 'kind_html' else url, 'retrieved_at_utc': entry['at'],
            'http_status': entry.get('http'), 'dart_status': entry.get('dart_status', ''), 'bytes': entry.get('bytes', ''),
            'sha256': entry.get('sha256', ''), 'access_status': status, 'raw_folder': 'r10b2_raw',
            'used_split': used.get(receipt, ''),
            'note': ('Notion R10-B 출발점 KIND URL. DART 판본 20250514800354와 본문 동일(줄 단위 대조)' if receipt == '20250513000280' else ''),
        })
    for receipt, split in sorted(used.items()):
        if receipt in seen:
            continue
        zpath = locate_doc(receipt)
        r = meta.get(receipt, {})
        out.append({
            'source_id': f'C{len(out) + 1:03d}', 'kind': 'document_cache_b1', 'rcept_no': receipt,
            'corp_name': r.get('corp_name', ''), 'report_nm': r.get('report_nm', '').strip(), 'rcept_dt': r.get('rcept_dt', ''),
            'public_url': f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}', 'api_url_sanitized': '',
            'retrieved_at_utc': 'R10-B1 수집분(재요청 없음)', 'http_status': '', 'dart_status': '', 'bytes': zpath.stat().st_size,
            'sha256': hashlib.sha256(zpath.read_bytes()).hexdigest(), 'access_status': 'retrieved', 'raw_folder': zpath.parent.name,
            'used_split': split, 'note': 'R10-B1 원문 캐시 재사용',
        })
    return out


def request_stats():
    log = [json.loads(line) for line in open(B2_RAW / 'requests_log.jsonl', encoding='utf-8')]
    from datetime import datetime
    times = [datetime.fromisoformat(e['at']) for e in log]
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    return {
        'requests_total': len(log),
        'dart_requests': sum(1 for e in log if e.get('source') != 'kind'),
        'kind_requests': sum(1 for e in log if e.get('source') == 'kind'),
        'failed_http_or_connection': sum(1 for e in log if e.get('error')),
        'dart_status_not_000': sorted({e.get('dart_status') for e in log if e.get('dart_status') not in (None, '000')}),
        'retries': sum(1 for e in log if e.get('attempt', 1) > 1),
        'min_gap_seconds_logged': min(gaps) if gaps else None,
        'gaps_under_5s': sum(1 for g in gaps if g < 5),
        'note': '로그 시각은 초 단위라 실제 간격(코드상 5.2초 이상)보다 1초까지 짧게 보일 수 있다. gaps_under_5s는 로그 기준.',
    }


def write_case_tables(out_dir):
    cols = ['case_id', 'notion_slot', 'site_name', 'filer', 'corp_code', 'borrower', 'loan_type', 'verdict', 'evidence_level',
            'counts_as_case', 'caveat_flags', 'event_types_observed', 'event_types_derived', 'land_date', 'permit_date',
            'construction_start', 'bridge_maturity_latest', 'pf_expected_date', 'mb1_flag', 'key_receipts', 'event_sources', 'reason']
    with open(out_dir / 'case_matrix.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator='\n')
        w.writeheader()
        for c in b2_cases.CASES:
            row = {k: ('' if c.get(k) is None else c.get(k)) for k in cols}
            for k in ('caveat_flags', 'event_types_observed', 'event_types_derived'):
                row[k] = ';'.join(c.get(k, []))
            row['event_sources'] = '; '.join(f'{k}: {v}' for k, v in c.get('event_sources', {}).items())
            row['mb1_flag'] = b2_ledger.mb1_flag(c.get('bridge_maturity_latest'), c.get('pf_expected_date'))
            w.writerow(row)
    with open(out_dir / 'coverage_gap.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(['case_id', 'item', 'status', 'reason', 'next_source'])
        for c in b2_cases.CASES:
            for item, status, reason, nxt in c['gaps']:
                w.writerow([c['case_id'], item, status, reason, nxt])


def main():
    observations, errors = run_extraction()
    expected = read_expected()
    result = validate(observations, expected)
    result.update({
        'extraction_errors': errors,
        'ledger_checks': b2_ledger.checks(observations),
        'real_case_denominator': b2_ledger.denominators(),
        'event_ledger': b2_ledger.event_ledger(observations),
        'request_stats': request_stats(),
        'holdout_first_run': HOLDOUT_FIRST_RUN,
        'freeze': json.loads((HERE / 'freeze_log.json').read_text(encoding='utf-8')),
    })
    (HERE / 'observations.json').write_text(json.dumps(
        {'schema': 'r10-b2-observations-1',
         'note': '공식 공시 원문에서 규칙으로 뽑은 값. observed=원문 칸 그대로, derived=여러 칸의 합. 미확보는 null/unknown. 합성값 없음.',
         'observations': observations}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (HERE / 'validation_results.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    rows = manifest()
    with open(HERE / 'source_manifest.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    write_case_tables(HERE)
    print('dev', result['dev'], 'holdout', result['holdout'], 'errors', len(errors))
    for r in result['rows']:
        if not (r['value_match'] and r['locator_match']):
            print('MISS', r['value_id'], r['split'], r['field'], r['as_of_date'], r['expected'], r['observed'],
                  r['locator_expected'], r['locator_observed'])
    for e in errors:
        print('ERR', e)


if __name__ == '__main__':
    main()
