"""R10-C1 원문 → 산출물 (오프라인, 결정적). 원문 캐시(r10c_raw·r10b2_raw·r10b1_raw)가 있어야 돈다.

  py -3.14 -I -X utf8 experiments/r10-c1/c1_pipeline.py

만드는 파일: observations.json, validation_results.json, case_matrix.csv, coverage_gap.csv, source_manifest.csv
정답표(expected_values.csv)는 대조에만 쓴다(추출 규칙은 c1_specs.py·c1_extract.py, 해시는 freeze_log.json).
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))
import c1_extract as X  # noqa: E402
import c1_text  # noqa: E402
import c1_checks  # noqa: E402
import c1_cases  # noqa: E402
import c1_manifest  # noqa: E402
from c1_specs import SPECS  # noqa: E402

GENERIC_DEV_FILES = ['20260409002263_00760.xml', '20260406003199_00760.xml',
                     '20260331000251_00760.xml', '20260407000982_00760.xml']
HOLDOUT_FILE = '20260401000309_00760.xml'
HOLDOUT_FIRST_RUN = {
    'run_at': '2026-11-26T14:28 (KST)', 'rules_frozen_step': 3, 'expected_frozen_step': 4,
    'result': {'n': 94, 'value_matches': 69, 'amounts': '50/50', 'rates': '16/16', 'lender_names': '0/25', 'counts': '3/3'},
    'lender_miss_reason': "holdout 표는 '차입처 | 내 역 | 이자율' 순서라 일반 파서가 대주 칸 대신 마지막 이름 칸('PF 대출(주1,2)')을 대주로 집었다. 금액·금리는 같은 행에서 맞았다. 규칙은 고치지 않았다.",
    'note': '규칙 고정(3단계) → holdout 수집 → 정답 손 작성·동결(4단계) → 일반 파서 1회 실행. 규칙은 이후 바꾸지 않았다.',
}
META = c1_cases.META


def norm(name):
    return ''.join(ch for ch in (name or '') if ch.isalnum())


def load_expected():
    with open(HERE / 'expected_values.csv', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def same(value, expected, unit):
    if value is None:
        return False
    if unit in ('text', 'date'):
        return str(value) == expected
    try:
        return abs(float(value) - float(expected)) < 1e-9
    except ValueError:
        return False


def run_specs(expected, cache):
    out = []
    for row in (r for r in expected if r['split'] == 'dev'):
        src, spec = SPECS[row['exp_id']]
        lines = cache.setdefault(src, c1_text.load_lines(src))[0]
        try:
            value, lineno = X.extract_spec(lines, spec)
            err = None
        except (ValueError, StopIteration, IndexError) as exc:
            value, lineno, err = None, None, str(exc)
        out.append({'exp_id': row['exp_id'], 'value': value, 'line': lineno, 'error': err,
                    'value_match': same(value, row['expected_value'], row['unit']),
                    'locator_match': lineno is not None and f'L{lineno}' == row['locator']})
    return out


def generic_lookup(parsed, row):
    """일반 파서 결과에서 정답 행에 맞는 값을 찾는다. 대주 이름이 같은 행(같은 줄 우선)."""
    line = int(row['locator'][1:])
    cands = [p for p in parsed if norm(p['lender']) == norm(row['lender'])]
    cands.sort(key=lambda p: (p['line'] != line, p['line']))
    return cands[0] if cands else None


def generic_value(p, row, year_end):
    if p is None:
        return None
    f = row['field']
    if f == 'outstanding_amount':
        return p['current'] if row['as_of_date'] == year_end else p['prior']
    if f == 'interest_rate':
        return float(p['rate_text']) if p.get('rate_text') not in (None, '-') else None
    if f == 'interest_rate_range':
        return p.get('rate_text')
    if f == 'borrowing_row_lender':
        return p['lender']
    return None


def run_generic(expected, cache):
    dev_rows, by_file = [], {}
    for src in GENERIC_DEV_FILES + [HOLDOUT_FILE]:
        lines = cache.setdefault(src, c1_text.load_lines(src))[0]
        by_file[src] = {'tables': X.parse_borrowing_tables(lines), 'priority': X.priority_labels(lines),
                        'trust': X.trust_ranks(lines)}
    for row in expected:
        if row['source_file'] not in by_file or row['field'] not in (
                'outstanding_amount', 'interest_rate', 'interest_rate_range', 'borrowing_row_lender'):
            continue
        if not row['lender'] or row['tranche_id'] in ('ALL',):
            continue
        parsed = by_file[row['source_file']]['tables']
        if row['split'] == 'holdout':
            # holdout: 같은 줄의 파서 행을 쓴다(대주 칸 식별도 따로 채점)
            p = next((q for q in parsed if f"L{q['line']}" == row['locator']), None)
        else:
            p = generic_lookup(parsed, row)
        value = generic_value(p, row, '2025-12-31')
        dev_rows.append({'exp_id': row['exp_id'], 'split': row['split'], 'field': row['field'],
                         'value': value, 'line': p['line'] if p else None,
                         'value_match': same(value, row['expected_value'], row['unit'])})
    for row in expected:  # 개수 정답(holdout)
        if row['field'].startswith('generic_') and row['source_file'] in by_file:
            got = by_file[row['source_file']]
            value = {'generic_tranche_label_rows': sum(1 for t in got['tables'] if t['tranche']),
                     'generic_priority_labels': len(got['priority']),
                     'generic_trust_ranks': len(got['trust'])}[row['field']]
            dev_rows.append({'exp_id': row['exp_id'], 'split': row['split'], 'field': row['field'],
                             'value': value, 'line': None, 'value_match': same(value, row['expected_value'], 'count')})
    return dev_rows, by_file


def score(rows, split, key='value_match'):
    sel = [r for r in rows if r['split'] == split] if split else rows
    return {'n': len(sel), 'match': sum(1 for r in sel if r[key])}


def observations(expected, spec_rows, generic_rows, cache):
    by_id = {r['exp_id']: r for r in spec_rows}
    gen = {r['exp_id']: r for r in generic_rows}
    out = []
    for row in expected:
        m = META[row['case_id']]
        src = row['source_file']
        if row['split'] == 'dev':
            got = by_id[row['exp_id']]
            value, line, method = got['value'], got['line'], 'spec'
        else:
            got = gen.get(row['exp_id'])
            value, line, method = (got['value'], got['line'], 'generic_parser') if got else (None, None, 'generic_parser')
        digest = cache[src][1] if src in cache else None
        status = 'observed'
        if row['field'] == 'outstanding_amount' and not row['as_of_date']:
            status = 'observed_undated'
        if row['field'].startswith('generic_'):
            status = 'derived'  # 문서 전체에서 센 개수
        out.append({
            'obs_id': row['exp_id'], 'case_id': row['case_id'], 'site_id': m['site_id'], 'borrower_id': m['borrower'],
            'facility_id': row['facility_id'], 'loan_type': m['loan_type'], 'tranche_id': row['tranche_id'] or None,
            'lender': row['lender'] or None, 'field': row['field'], 'as_of_date': row['as_of_date'] or None,
            'event_date': None, 'value': value, 'unit': row['unit'],
            'source_document_id': src[:14], 'source_file': src, 'source_location': f'{src}#L{line}' if line else f'{src}#document',
            'source_version': digest, 'raw_folder': cache[src][2].parent.name if src in cache else None,
            'split': row['split'], 'extraction_method': method, 'evidence_status': status,
            'verification_status': 'matched_expected' if (got and got['value_match']) else 'mismatch_or_missing',
        })
    return out


def main():
    expected = load_expected()
    cache = {}
    spec_rows = run_specs(expected, cache)
    generic_rows, parsed = run_generic(expected, cache)
    obs = observations(expected, spec_rows, generic_rows, cache)
    checks = c1_checks.run_all({o['obs_id']: o['value'] for o in obs}, parsed)
    cases = c1_cases.case_rows(checks)
    stats = c1_manifest.request_stats()
    manifest = c1_manifest.manifest_rows(cache, 'c1')
    holdout_lender_ids = sum(1 for r in generic_rows if r['split'] == 'holdout' and r['field'] == 'borrowing_row_lender')
    result = {
        'schema': 'r10-c1-validation-1',
        'dev_spec': {**score([{**r, 'split': 'dev'} for r in spec_rows], 'dev'),
                     'locator_match': sum(1 for r in spec_rows if r['locator_match']),
                     'note': '같은 원문으로 정답과 규칙을 만든 재현. 정확도 주장 아님.'},
        'generic_parser': {'dev': score(generic_rows, 'dev'), 'holdout': score(generic_rows, 'holdout'),
                           'holdout_by_field': {f: score([r for r in generic_rows if r['field'] == f], 'holdout')
                                                for f in sorted({r['field'] for r in generic_rows if r['split'] == 'holdout'})},
                           'holdout_lender_rows': holdout_lender_ids},
        'holdout_first_run': HOLDOUT_FIRST_RUN,
        'tranche_label_transfer': {'holdout_true_tranche_rows': 0, 'accuracy': 'not_measured',
                                   'reason': 'holdout 차주(양주역세권개발PFV) 원문에 트랜치·순위 표기가 없어 실제 정답 n=0'},
        'checks': checks,
        'synthetic_scenarios': c1_checks.synthetic_scenarios(),
        'cases': cases,
        'real_agreement_evidence': c1_cases.evidence_count(cases),
        'request_stats': stats,
        'rows': {'spec': spec_rows, 'generic': generic_rows},
        'parsed_tables': {k: v for k, v in parsed.items()},
    }
    (HERE / 'observations.json').write_text(json.dumps(
        {'schema': 'r10-c1-observations-1', 'note': '공통 필드 형식. value는 원문 단위 그대로(unit 참조). 합성·가정 값 없음.',
         'observations': obs}, ensure_ascii=False, indent=1), encoding='utf-8')
    (HERE / 'validation_results.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    c1_cases.write_tables(HERE, cases)
    c1_manifest.write_manifest(HERE / 'source_manifest.csv', manifest)
    print('dev spec', result['dev_spec'])
    print('generic', result['generic_parser']['dev'], 'holdout', result['generic_parser']['holdout'])
    print('holdout by field', result['generic_parser']['holdout_by_field'])
    print('checks', sum(1 for c in checks if c['status'] == 'match'), 'match /', len(checks),
          {s: sum(1 for c in checks if c['status'] == s) for s in sorted({c['status'] for c in checks})})
    print('requests', stats)


if __name__ == '__main__':
    main()
