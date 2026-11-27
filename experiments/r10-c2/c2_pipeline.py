"""R10-C2 원문 → 산출물 (오프라인, 결정적). 원문 캐시(r10c_raw·r10b2_raw·r10b1_raw)가 있어야 돈다.

  py -3.14 -I -X utf8 experiments/r10-c2/c2_pipeline.py
"""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-c1'))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))
import c1_extract as X  # noqa: E402  (C1 고정본)
import c1_text  # noqa: E402
import c1_manifest  # noqa: E402
import c2_extract as Y  # noqa: E402
import c2_checks  # noqa: E402
import c2_cases  # noqa: E402
from c2_specs import SPECS  # noqa: E402
from c2_specs_supp import SUPP_SPECS  # noqa: E402

DEV_FILES = {'20260331000251_00760.xml': '2025', '20260408003071_00760.xml': '2025', '20260323000749.xml': '2025',
             '20250814002480.xml': '2025H1', '20260814000770.xml': '2026H1', '20261120000463.xml': '2026Q3'}
HOLDOUT_FILE = '20260408001333_00760.xml'
EXTRA_DOCS = {'20260324000013': ('서희건설', '사업보고서 (2025.12)')}
CONSULTED = ['20250825800403.xml', '20241114002216.xml', '20260324000013.xml', '20260507800246.xml']
C2_START_UTC = '2026-11-26T05:30:00+00:00'  # C1 마지막 요청(05:23:57) 뒤
HOLDOUT_FIRST_RUN = {
    'run_at': '2026-11-26T14:45 (KST)', 'rules_frozen_step': 3, 'expected_frozen_step': 4,
    'result': {'n': 24, 'value_matches': 11, 'amounts': '6/10', 'rates': '3/4', 'lender_names': '0/5',
               'capitalized': '0/1', 'fees': '1/1', 'interest_line_absent': '1/1', 'tranche_label_rows': '0/1', 'trust_ranks': '0/1'},
    'miss_reasons': {'short_term_table': "머리글이 '구 분 | 내 역 | 연이자율'이라 표로 인식 못 함(단기차입 2행 누락)",
                     'lender': "'금융기관 | 내 역 | 연이자율' 순서라 대주 대신 내역 칸('PF차입금(Tranche A)')을 집음(C1 holdout과 같은 한계)",
                     'tranche': "트랜치 표기가 'PF차입금(Tranche A)'처럼 괄호 안이라 라벨 칸 규칙(^Tranch)에 안 걸림",
                     'capitalized': "'당기 및 전기 중 각각 N천원과 M천원을 자본화' 문장형을 못 읽음",
                     'trust': "'관리형토지신탁 우선수익권(1순위)' 표기를 '제N순위 우선수익권' 규칙이 못 읽음"},
    'after_first_run': '검산 코드만 고침(추출 규칙 아님): Q06~Q08·Q10 계획 이자를 천원 단위로 합산 뒤 반올림(트랜치별 반올림으로 1백만원 차이), Q40 holdout 손 읽음 값을 필드명으로 찾도록 수정(첫 실행은 H021=지급수수료를 잘못 집음).',
    'note': '규칙 고정(3단계) → holdout 수집 → 정답 손 작성·동결(4단계) → 보충 정답(5단계, 검산용) → 일반 규칙 1회 실행.',
}
TABLE_FIELDS = ('outstanding_amount', 'interest_rate', 'interest_rate_range', 'borrowing_row_lender')
DOC_FIELDS = ('interest_expense', 'capitalized_borrowing_cost', 'capitalization_rate', 'fees_paid_total', 'interest_expense_line')


def norm(name):
    return ''.join(ch for ch in (name or '') if ch.isalnum())


def same(value, expected, unit):
    if value is None:
        return False
    if unit in ('text', 'date'):
        return str(value) == expected
    try:
        return abs(float(value) - float(expected)) < 1e-9
    except ValueError:
        return False


def load_expected():
    with open(HERE / 'expected_values.csv', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def run_specs(expected, cache):
    specs = {**SPECS, **SUPP_SPECS}
    out = []
    for row in (r for r in expected if r['split'] in ('dev', 'dev_supp')):
        src, spec = specs[row['exp_id']]
        lines = cache.setdefault(src, c1_text.load_lines(src))[0]
        try:
            value, lineno = X.extract_spec(lines, spec)
        except (ValueError, StopIteration, IndexError):
            value, lineno = None, None
        out.append({'exp_id': row['exp_id'], 'split': row['split'], 'value': value, 'line': lineno,
                    'value_match': same(value, row['expected_value'], row['unit']),
                    'locator_match': lineno is not None and f'L{lineno}' == row['locator']})
    return out


def doc_generic(lines):
    return {'tables': X.parse_borrowing_tables(lines), 'priority': X.priority_labels(lines), 'trust': X.trust_ranks(lines),
            'interest_expense': Y.interest_expense(lines), 'capitalized': Y.capitalized_cost(lines),
            'cap_rate': Y.capitalization_rate(lines), 'fees': Y.fees_paid(lines)}


def generic_value(g, row, current_period):
    f = row['field']
    if f in TABLE_FIELDS:
        tables = g['tables']
        if row['split'] == 'holdout':
            p = next((q for q in tables if f"L{q['line']}" == row['locator']), None)
        else:
            cands = sorted((q for q in tables if norm(q['lender']) == norm(row['lender'])),
                           key=lambda q: (f"L{q['line']}" != row['locator'], q['line']))
            p = cands[0] if cands else None
        if p is None or p.get('ambiguous'):
            return None
        if f == 'outstanding_amount':
            return p['current'] if row['as_of_date'] in ('2025-12-31', '2026-06-30', '2026-09-30') else p['prior']
        if f == 'interest_rate':
            return None if p['rate_text'] in (None, '-') else float(p['rate_text'].rstrip('%'))
        if f == 'interest_rate_range':
            return p['rate_text']
        return p['lender']
    if row['as_of_date'] != current_period:
        return None
    if f == 'interest_expense':
        return g['interest_expense']['value'] if g['interest_expense'] else None
    if f == 'interest_expense_line':
        return 'absent' if g['interest_expense'] is None else 'present'
    if f == 'capitalized_borrowing_cost':
        cap = g['capitalized']
        return None if cap is None else cap['value']
    if f == 'capitalization_rate':
        return g['cap_rate']['value'] if g['cap_rate'] else None
    if f == 'fees_paid_total':
        return g['fees']['value'] if g['fees'] else None
    return None


def run_generic(expected, cache):
    gens = {}
    for src in list(DEV_FILES) + [HOLDOUT_FILE]:
        gens[src] = doc_generic(cache.setdefault(src, c1_text.load_lines(src))[0])
    rows = []
    for row in expected:
        src = row['source_file']
        if src not in gens or row['split'] not in ('dev', 'holdout'):
            continue
        period = DEV_FILES.get(src, '2025')
        g = gens[src]
        if row['field'].startswith('generic_'):
            value = {'generic_tranche_label_rows': sum(1 for t in g['tables'] if t['tranche']),
                     'generic_trust_ranks': len(g['trust'])}[row['field']]
        elif row['field'] in TABLE_FIELDS:
            if not row['lender']:
                continue
            value = generic_value(g, row, period)
        elif row['field'] in DOC_FIELDS:
            if row['as_of_date'] != period:
                continue
            value = generic_value(g, row, period)
            if row['field'] == 'capitalized_borrowing_cost' and row['expected_value'] == '-':
                value = '-' if value == 0 else value
        else:
            continue
        rows.append({'exp_id': row['exp_id'], 'split': row['split'], 'field': row['field'], 'value': value,
                     'value_match': same(value, row['expected_value'], row['unit'] if row['expected_value'] != '-' else 'text')})
    return rows, gens


def score(rows, split):
    sel = [r for r in rows if r['split'] == split]
    return {'n': len(sel), 'match': sum(1 for r in sel if r['value_match'])}


def request_stats_c2():
    log = [r for r in c1_manifest._log() if r['at'] >= C2_START_UTC]
    return {'total': len(log), 'document_calls': sum('document.xml' in r['url'] for r in log),
            'list_calls': sum('list.json' in r['url'] for r in log),
            'failed': sum(1 for r in log if r.get('error') or r.get('http') != 200),
            'retries': sum(1 for r in log if r.get('attempt', 1) > 1), 'at': [r['at'] for r in log]}


def main():
    expected = load_expected()
    cache = {}
    spec_rows = run_specs(expected, cache)
    generic_rows, gens = run_generic(expected, cache)
    hand = {r['field']: int(r['expected_value']) for r in expected if r['split'] == 'holdout' and r['field'] in ('capitalized_borrowing_cost', 'fees_paid_total')}
    values = {r['exp_id']: r['value'] for r in spec_rows}
    parsed = {k: {'tables': v['tables']} for k, v in gens.items()}
    checks = c2_checks.run_all(values, parsed, hand)
    cases = c2_cases.case_rows(checks)
    obs = []
    meta = c2_cases.META
    exp_by = {r['exp_id']: r for r in expected}
    gen_by = {r['exp_id']: r for r in generic_rows}
    for r in spec_rows + [g for g in generic_rows if g['split'] == 'holdout']:
        e = exp_by[r['exp_id']]
        src = e['source_file']
        line = r.get('line')
        m = meta[e['case_id']]
        status = 'derived' if e['field'].startswith('generic_') or e['field'] == 'interest_expense_line' else 'observed'
        obs.append({'obs_id': r['exp_id'], 'case_id': e['case_id'], 'site_id': m['site_id'], 'borrower_id': m['borrower'],
                    'facility_id': e['facility_id'], 'loan_type': m['loan_type'], 'tranche_id': e['tranche_id'] or None,
                    'lender': e['lender'] or None, 'field': e['field'], 'as_of_date': e['as_of_date'] or None, 'event_date': None,
                    'value': r['value'], 'unit': e['unit'], 'interest_rate': r['value'] if e['field'] == 'interest_rate' else None,
                    'source_document_id': src[:14], 'source_file': src,
                    'source_location': f'{src}#L{line}' if line else f"{src}#{e['locator']}(expected)",
                    'source_version': cache[src][1], 'raw_folder': cache[src][2].parent.name, 'split': e['split'],
                    'extraction_method': 'spec' if e['split'] != 'holdout' else 'generic_rules',
                    'evidence_status': status,
                    'verification_status': 'matched_expected' if r['value_match'] else 'mismatch_or_missing'})
    result = {
        'schema': 'r10-c2-validation-1',
        'dev_spec': {'n': sum(r['split'] == 'dev' for r in spec_rows), 'match': sum(r['value_match'] for r in spec_rows if r['split'] == 'dev'),
                     'locator_match': sum(r['locator_match'] for r in spec_rows if r['split'] == 'dev'),
                     'supp_n': sum(r['split'] == 'dev_supp' for r in spec_rows),
                     'supp_match': sum(r['value_match'] for r in spec_rows if r['split'] == 'dev_supp'),
                     'note': '같은 원문으로 정답과 규칙을 만든 재현. 정확도 주장 아님. supp는 규칙 고정 뒤 추가한 검산 입력.'},
        'generic_rules': {'dev': score(generic_rows, 'dev'), 'holdout': score(generic_rows, 'holdout'),
                          'dev_misses': [r for r in generic_rows if r['split'] == 'dev' and not r['value_match']],
                          'holdout_by_field': {f: score([r for r in generic_rows if r['field'] == f], 'holdout')
                                               for f in sorted({r['field'] for r in generic_rows if r['split'] == 'holdout'})}},
        'holdout_first_run': HOLDOUT_FIRST_RUN,
        'checks': checks,
        'cases': cases,
        'real_agreement_evidence': c2_cases.evidence_count(cases),
        'request_stats_c2': request_stats_c2(),
        'request_stats_c1_c2': c1_manifest.request_stats(),
        'rows': {'spec': spec_rows, 'generic': generic_rows},
        'parsed_tables': parsed,
        'generic_doc_outputs': {k: {kk: vv for kk, vv in v.items() if kk not in ('tables',)} for k, v in gens.items()},
    }
    (HERE / 'observations.json').write_text(json.dumps(
        {'schema': 'r10-c2-observations-1', 'note': '공통 필드 형식. value는 원문 단위 그대로(unit 참조). 합성·가정 값 없음. 계산값은 validation_results.json checks에만 있다.',
         'observations': obs}, ensure_ascii=False, indent=1), encoding='utf-8')
    (HERE / 'validation_results.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    c2_cases.write_tables(HERE, cases)
    for src in CONSULTED:  # 미확보 판정 근거로 열람한 캐시 공시(값 추출 없음)
        cache.setdefault(src, c1_text.load_lines(src))
    manifest = c1_manifest.manifest_rows(cache, 'c2')
    for row in manifest:
        if row['rcept_no'] in EXTRA_DOCS and not row['corp_name']:
            row['corp_name'], row['report_nm'] = EXTRA_DOCS[row['rcept_no']]
    c1_manifest.write_manifest(HERE / 'source_manifest.csv', manifest)
    print('dev spec', {k: v for k, v in result['dev_spec'].items() if k != 'note'})
    print('generic dev', result['generic_rules']['dev'], 'holdout', result['generic_rules']['holdout'])
    print('holdout by field', result['generic_rules']['holdout_by_field'])
    print('dev misses', [(r['exp_id'], r['value']) for r in result['generic_rules']['dev_misses']])
    for c in checks:
        print(c['check_id'], c['status'], c['computed'], c['observed'], c['rel_diff'])
    print('req c2', {k: v for k, v in result['request_stats_c2'].items() if k != 'at'})


if __name__ == '__main__':
    main()
