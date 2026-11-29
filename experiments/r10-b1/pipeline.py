"""R10-B1 재현 파이프라인 (로컬 원문 필요, CI에서 실행하지 않음).

  py -3.14 -I -X utf8 pipeline.py            # RAW 폴더 원문 → observations.json, validation_results.json, source_manifest.csv

원문은 저장소 밖 RAW 폴더(dart_fetch.RAW)에 있어야 한다. 네트워크 요청은 하지 않는다.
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

from doc_text import to_lines  # noqa: E402
from extract import extract  # noqa: E402
from specs import SPECS  # noqa: E402
import ledger  # noqa: E402

RAW = Path(__import__('os').environ.get('R10B1_RAW', r'C:\Users\home\AppData\Local\CrossReview\r10b1_raw'))
KIND_URLS = {
    'kind_20250317004677.htm': 'https://kind.krx.co.kr/external/2025/03/17/001110/20250317004677/11011.htm',
    'kind_20260515004630.htm': 'https://kind.krx.co.kr/external/2026/05/15/002091/20260515004630/11013.htm',
}
CORP = {'00161116': 'HL D&I', '00120030': 'GS건설', '00219848': '서희건설'}
from cases import CASES as _CASES  # noqa: E402
BORROWER = {c['case_id']: c['borrower'] for c in _CASES}
CASE_CORP = {'B1-01': '00161116', 'B1-02': '00161116', 'B1-05': '00161116',
             'B1-03': '00120030', 'B1-04': '00120030', 'B1-06a': '00219848', 'B1-06b': '00219848'}
RECEIPT = re.compile(r'(\d{14})')
EVENT_FIELDS = {'conversion_date', 'contract_date', 'board_resolution_date', 'guarantee_start_date',
                'planned_drawdown_date', 'abs_issue_date'}


def decode(raw):
    for enc in ('utf-8', 'euc-kr', 'cp949'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError('undecodable')


def load_lines(source_file):
    """source_file 이름으로 원문을 찾아 줄 목록과 원문 SHA256을 돌려준다."""
    if source_file.startswith('kind_'):
        raw = (RAW / source_file).read_bytes()
        return to_lines(decode(raw)), hashlib.sha256(raw).hexdigest(), source_file
    receipt = RECEIPT.search(source_file).group(1)
    zpath = RAW / f'doc_{receipt}.zip'
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read(source_file)
    return to_lines(decode(raw)), hashlib.sha256(zpath.read_bytes()).hexdigest(), f'doc_{receipt}.zip'


def unit_for(case_id, field, source_file):
    if field.endswith(('_date', '_status', '_period')):
        return 'date' if field.endswith('_date') else 'text'
    if field in ('contract_amount', 'borrowing_amount_planned'):
        return 'KRW'
    if field == 'abs_issue_amount':
        return 'KRW_million'
    return 'KRW_thousand' if CASE_CORP[case_id] == '00161116' else 'KRW_million'


def normalize(field, value):
    if isinstance(value, str) and field.endswith('_date') and re.fullmatch(r'\d{4}\.\d{2}\.\d{2}', value):
        return value.replace('.', '-')
    return value


def run_extraction():
    cache, observations, errors = {}, [], []
    for case_id, facility, field, as_of, source_file, spec in SPECS:
        if source_file not in cache:
            cache[source_file] = load_lines(source_file)
        lines, sha, container = cache[source_file]
        receipt = RECEIPT.search(source_file).group(1)
        doc_id = ('KIND:' if source_file.startswith('kind_') else '') + receipt
        try:
            value, locator = extract(lines, spec)
            status = 'observed'
        except (LookupError, ValueError, AttributeError, IndexError) as exc:
            value, locator, status = None, None, 'unknown'
            errors.append({'case_id': case_id, 'field': field, 'as_of_date': as_of, 'error': type(exc).__name__ + ':' + str(exc)})
        observations.append({
            'case_id': case_id, 'site_id': case_id, 'borrower_id': BORROWER[case_id], 'facility_id': facility,
            'loan_type': ('bridge' if 'BRIDGE' in facility else 'main_pf' if facility.endswith('-PF')
                          else 'abs_spc' if '-ABS-' in facility else None),
            'tranche_id': None, 'field': field, 'as_of_date': as_of, 'value': normalize(field, value),
            'event_date': normalize(field, value) if field in EVENT_FIELDS else None,
            'unit': unit_for(case_id, field, source_file), 'source_document_id': doc_id,
            'source_file': source_file, 'source_location': locator, 'source_version': f'sha256:{sha}',
            'source_container': container, 'filer_corp_code': CASE_CORP[case_id],
            'filer': CORP[CASE_CORP[case_id]], 'evidence_status': status, 'verification_status': None,
        })
    return observations, errors


def read_expected():
    with open(HERE / 'expected_values.csv', encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def same(expected, observed):
    if observed is None:
        return False
    return str(expected).strip() == str(observed).strip()


def validate(observations, expected):
    index = {(o['case_id'], o['facility_id'], o['field'], o['as_of_date']): o for o in observations}
    rows, matched, loc_ok = [], 0, 0
    for e in expected:
        o = index.get((e['case_id'], e['facility_id'], e['field'], e['as_of_date']))
        value_ok = bool(o) and same(e['value'], o['value'])
        locator_ok = bool(o) and o['source_location'] == e['locator'] and o['source_file'] == e['source_file']
        matched += value_ok
        loc_ok += locator_ok
        if o:
            o['verification_status'] = 'matches_independent_expected' if value_ok else 'mismatch'
        rows.append({'value_id': e['value_id'], 'case_id': e['case_id'], 'field': e['field'],
                     'as_of_date': e['as_of_date'], 'expected': e['value'],
                     'observed': None if not o else o['value'], 'value_match': value_ok,
                     'locator_expected': e['locator'], 'locator_observed': None if not o else o['source_location'],
                     'locator_match': locator_ok})
    unmatched_obs = [k for k in index if k not in {(e['case_id'], e['facility_id'], e['field'], e['as_of_date']) for e in expected}]
    n = len(expected)
    return {
        'denominator_expected_fields': n,
        'value_matches': matched,
        'field_accuracy': (matched / n) if n else 'not_measured',
        'locator_matches': loc_ok,
        'observations_without_expected': [list(k) for k in unmatched_obs],
        'rows': rows,
    }


def manifest():
    log = [json.loads(line) for line in open(RAW / 'requests_log.jsonl', encoding='utf-8')]
    meta = {}
    for lst in RAW.glob('list_*.json'):
        data = json.loads(lst.read_text(encoding='utf-8'))
        for r in data['list']:
            meta[r['rcept_no']] = r
    used = {RECEIPT.search(s[4]).group(1) for s in SPECS if not s[4].startswith('kind_')}
    used_kind = {RECEIPT.search(s[4]).group(1) for s in SPECS if s[4].startswith('kind_')}
    notion_starts = {'20250317004677', '20250513000280', '20260515004630'}
    out = []
    for i, entry in enumerate(log, 1):
        url = entry['url']
        m = re.search(r'rcept_no=(\d{14})', url)
        receipt = m.group(1) if m else None
        r = meta.get(receipt, {})
        kind = 'document' if 'document.xml' in url else 'list' if 'list.json' in url else 'corp_code'
        status = ('retrieved' if entry.get('zip') or entry.get('dart_status') == '000'
                  else 'no_data_013' if entry.get('dart_status') == '013' else 'failed')
        out.append({
            'source_id': f'R{i:03d}', 'kind': kind, 'rcept_no': receipt or '', 'corp_name': r.get('corp_name', ''),
            'report_nm': r.get('report_nm', '').strip(), 'rcept_dt': r.get('rcept_dt', ''),
            'public_url': f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt}' if receipt else '',
            'api_url_sanitized': url, 'retrieved_at_utc': entry['at'], 'http_status': entry.get('http'),
            'dart_status': entry.get('dart_status', ''), 'bytes': entry.get('bytes', ''),
            'sha256': entry.get('sha256', ''), 'access_status': status,
            'used_in_expected_or_specs': bool(receipt and receipt in used),
            'note': ('Notion 원천 출발점 접수번호 시험' if receipt in notion_starts else '')
                    + ('; 베스트제십차유동화전문 분기보고서, B1 후보 문자열 없음' if receipt == '20250513000280' else ''),
        })
    for name, url in KIND_URLS.items():
        raw = (RAW / name).read_bytes()
        receipt = RECEIPT.search(name).group(1)
        out.append({
            'source_id': f'K{len(out) + 1:03d}', 'kind': 'kind_html', 'rcept_no': receipt,
            'corp_name': 'HL D&I' if receipt == '20250317004677' else '확인 필요(대우건설 추정, B1 후보 미포함)',
            'report_nm': '사업보고서 (2024.12)' if receipt == '20250317004677' else '분기보고서 (2026.03)',
            'rcept_dt': receipt[:8], 'public_url': url, 'api_url_sanitized': '',
            'retrieved_at_utc': '2026-11-26', 'http_status': 200, 'dart_status': '', 'bytes': len(raw),
            'sha256': hashlib.sha256(raw).hexdigest(), 'access_status': 'retrieved',
            'used_in_expected_or_specs': receipt in used_kind,
            'note': 'Notion 원천 출발점 URL(KIND 판본). DART API에서는 013' + ('' if receipt == '20250317004677' else '; B1 후보 문자열 없음'),
        })
    return out


def write_case_tables(out_dir):
    """cases.CASES에서 case_matrix.csv·coverage_gap.csv를 만든다(원문 불필요, 결정적)."""
    from cases import CASES
    cols = ['case_id', 'notion_slot', 'site_name', 'filer', 'corp_code', 'borrower', 'verdict', 'evidence_level',
            'counts_as_candidate', 'caveat_flags',
            'conversion_date', 'conversion_date_kind', 'land_date', 'permit_date', 'construction_start',
            'key_receipts', 'reason']
    with open(out_dir / 'case_matrix.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator='\n')
        w.writeheader()
        for c in CASES:
            row = {k: ('' if c.get(k) is None else c.get(k)) for k in cols}
            row['caveat_flags'] = ';'.join(c.get('caveat_flags', []))
            w.writerow(row)
    with open(out_dir / 'coverage_gap.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(['case_id', 'item', 'status', 'reason', 'next_source'])
        for c in CASES:
            for item, status, reason, nxt in c['gaps']:
                w.writerow([c['case_id'], item, status, reason, nxt])


def main():
    observations, errors = run_extraction()
    expected = read_expected()
    result = validate(observations, expected)
    checks = ledger.checks(observations)
    result.update({
        'extraction_errors': errors,
        'ledger_checks': checks,
        'real_case_denominator': ledger.denominators(),
        'expected_values_sha256': hashlib.sha256((HERE / 'expected_values.csv').read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
    })
    (HERE / 'observations.json').write_text(json.dumps(
        {'schema': 'r10-b1-observations-1', 'note': '모든 값은 공식 공시 원문에서 추출한 observed 값. 미확보는 null/unknown.',
         'observations': observations}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (HERE / 'validation_results.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    rows = manifest()
    with open(HERE / 'source_manifest.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    write_case_tables(HERE)
    print('expected', result['denominator_expected_fields'], 'matches', result['value_matches'],
          'locator', result['locator_matches'], 'errors', len(errors))


if __name__ == '__main__':
    main()
