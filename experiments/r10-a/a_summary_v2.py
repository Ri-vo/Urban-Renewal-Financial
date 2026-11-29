"""두 번째 판 결과 묶음(validation_v2.json). 첫 판 산출물(validation_results.json·observations.json 등)은 다시 만들지 않는다.

- 요청 집계: r10a_raw/requests_log.jsonl 가운데 v2 시작(2026-11-26T12:02:42Z) 뒤 줄만. 메인 세션 후속 확인 8건(11:54:45Z~11:55:27Z)은 뺀다.
- 정확도: holdout v2 첫 실행(공식), 첫 판 holdout 첫 실행(비교), v2 파서로 본 dev(첫 판 dev·첫 판 holdout, 참고값).
- 레코드: v2 파서로 첫 판 집계 공시(a_pipeline.RECORD_DOCS) + holdout v2 공시를 다시 읽어 센다(회사마다 최신 정기보고서 1건).

  py -3.14 -I -X utf8 a_summary_v2.py
"""
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_devrun_v2  # noqa: E402
import a_eval_v2  # noqa: E402
import a_meta  # noqa: E402
import a_parse_v2 as P  # noqa: E402
import a_source  # noqa: E402
from a_fetch import A_RAW  # noqa: E402

V2_START = '2026-11-26T12:02:42+00:00'
MAIN_SESSION = ('2026-11-26T11:54:45+00:00', '2026-11-26T11:55:27+00:00')
PF_DETAIL_FIELDS = {'loan_balance', 'loan_balance_prior', 'loan_balance_begin', 'loan_period', 'pf_kind', 'lender_type', 'abs_maturity'}
V1_RECORD_DOCS = {  # a_pipeline.RECORD_DOCS 와 같다(첫 판 import 는 a_parse v1 을 끌어오므로 목록만 옮긴다)
    'v1_dev': ['20261113001461.xml', '20261117000120.xml', '20261113000557.xml', '20261116001348.xml',
               '20260319001104.xml', '20261116001858.xml', '20261113001569.xml',
               '20260331000251_00760.xml', '20260401000309_00760.xml', '20260406003199_00760.xml',
               '20260407000982_00760.xml', '20260408001333_00760.xml', '20260408003071_00760.xml',
               '20260409002263_00760.xml'],
    'v1_holdout': ['20261116001025.xml', '20261113001106.xml', '20261113001082.xml', '20261112000211.xml',
                   '20260316001043.xml', '20260414002503_00760.xml', '20260401001650_00760.xml'],
}


def request_stats():
    rows = [json.loads(x) for x in (A_RAW / 'requests_log.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    main = [r for r in rows if MAIN_SESSION[0] <= r['at'] <= MAIN_SESSION[1]]
    mine = [r for r in rows if r['at'] >= V2_START]
    ts = [datetime.fromisoformat(r['at']) for r in mine]
    gaps = [(b - a).total_seconds() for a, b in zip(ts, ts[1:])]
    return {'v2_requests': len(mine), 'list_json': sum(1 for r in mine if 'list.json' in r['url']),
            'document_xml': sum(1 for r in mine if 'document.xml' in r['url']),
            'http_200': sum(1 for r in mine if r.get('http') == 200), 'failures': sum(1 for r in mine if r.get('http') != 200),
            'retries': sum(1 for r in mine if r.get('attempt', 1) > 1),
            'dart_status': dict(Counter(r.get('dart_status') for r in mine if not r.get('zip'))),
            'min_gap_seconds_logged': min(gaps) if gaps else None,
            'gap_note': '로그 시각은 초 단위라 5.2초 간격이 5.0 으로 보일 수 있다. 간격은 a_fetch 공유 대기(5.2초)가 강제했다.',
            'gap_violations_under_5s': sum(1 for g in gaps if g < 5.0),
            'first_at': mine[0]['at'] if mine else None, 'last_at': mine[-1]['at'] if mine else None,
            'excluded_main_session_requests': len(main),
            'excluded_note': '2026-11-26T11:54:45Z~11:55:27Z 8건(list 3, document 5)은 메인 세션이 후속 확인용으로 a_fetch.py 로 부른 것이라 v2 집계에서 뺐다.',
            'v1_requests_for_reference': 15}


def records_for(docs, split):
    obs = []
    raw = {}
    for src in docs:
        meta = a_meta.doc_meta(src[:14])
        parsed, _, _ = a_source.load(src)
        out = P.parse_document(parsed, as_of=meta['as_of'], families=P.families_for(meta['report_nm']))
        cur = [r for r in out['records'] if r.get('period', 'current') == 'current']
        raw[src] = {'filer': meta['corp_name'], 'records_current': len(cur), 'auto_current': sum(1 for r in cur if r['auto_use'])}
        groups = defaultdict(list)
        for rec in cur:
            if rec['family'] == 'A_guarantor_pf':
                gid = (meta['corp_name'], P.norm_name(rec['values'].get('borrower')),
                       re.sub(r'[^0-9]', '', rec['values'].get('loan_period') or ''))
                kind = 'pf_detail' if PF_DETAIL_FIELDS & set(rec['fields']) else 'guarantee_other'
            else:
                gid, kind = (src, rec['line']), 'borrower_loans'
            groups[gid].append((rec['auto_use'], kind))
        for gid, items in groups.items():
            auto = any(a for a, _ in items)
            obs.append({'split': split, 'filer': meta['corp_name'], 'kind': items[0][1], 'auto_use': auto})
    return obs, raw


def unscored_auto(first2):
    """holdout v2 공시에서 정답 키가 없는 당기 auto_use 레코드(정답 대조 없음 = 검증 안 됨). 표 종류별로 나눈다.
    정답은 연결 주석만 적었으므로 별도 주석·본문 표의 같은 사업장 반복(duplicate_key)과 새 키(new_key)가 여기 든다."""
    import csv
    exp_keys = defaultdict(set)
    with open(HERE / 'expected_holdout_v2.csv', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            exp_keys[r['source_file']].add(r['match_on'])
    out = Counter()
    for src in sorted({r['source_file'] for r in first2['results']}):
        meta = a_meta.doc_meta(src[:14])
        parsed, _, _ = a_source.load(src)
        res = P.parse_document(parsed, as_of=meta['as_of'], families=P.families_for(meta['report_nm']))
        for rec in res['records']:
            if not rec['auto_use'] or rec['family'] != 'A_guarantor_pf' or rec.get('period') != 'current':
                continue
            if P.match_on(rec['fields'].get('borrower'), rec['fields'].get('loan_period')) in exp_keys[src]:
                continue
            out['pf_detail' if PF_DETAIL_FIELDS & set(rec['fields']) else 'guarantee_other'] += 1
    spur = first2['spurious']
    return {'new_key_total(첫 실행 spurious)': sum(v['auto_records_with_new_key'] for v in spur.values()),
            'duplicate_key_total(첫 실행 spurious)': sum(v['auto_records_duplicate_key'] for v in spur.values()),
            'new_key_by_table_kind': dict(out),
            'label': '정답 대조 없음(검증 안 됨). fail-open 2 는 정답 키가 있는 행에서만 잰 값이다.'}


def main():
    reg = json.loads((HERE / 'holdout_registry_v2.json').read_text(encoding='utf-8'))
    first2 = json.loads((HERE / 'holdout_v2_first_run.json').read_text(encoding='utf-8'))
    first1 = json.loads((HERE / 'holdout_first_run.json').read_text(encoding='utf-8'))
    dev1, dev1_doc, _ = a_devrun_v2.run_part('dev1')
    h1, h1_doc, _ = a_devrun_v2.run_part('h1')
    v2_docs = sorted({r['source_file'] for r in first2['results']})
    obs, raw = [], {}
    for split, docs in (('v1_dev', V1_RECORD_DOCS['v1_dev']), ('v1_holdout', V1_RECORD_DOCS['v1_holdout']),
                        ('holdout_v2', v2_docs)):
        o, r = records_for(docs, split)
        obs.extend(o)
        raw.update(r)

    def rec_stats(sel):
        pf = [o for o in sel if o['kind'] in ('pf_detail', 'borrower_loans')]
        return {'records_dedup_pf': len(pf), 'records_dedup_pf_auto_use': sum(1 for o in pf if o['auto_use']),
                'A_pf_auto_use': sum(1 for o in pf if o['kind'] == 'pf_detail' and o['auto_use']),
                'B_auto_use': sum(1 for o in pf if o['kind'] == 'borrower_loans' and o['auto_use']),
                'other_guarantee_tables_auto_use': sum(1 for o in sel if o['kind'] == 'guarantee_other' and o['auto_use']),
                'companies_with_auto_pf': sorted({o['filer'] for o in pf if o['auto_use']})}

    by_family = defaultdict(list)
    for r in first2['results']:
        by_family[r['family']].append(r)
    out = {
        'schema': 'r10-a-validation-2', 'generated_by': 'a_summary_v2.py', 'parser_version': P.PARSER_VERSION,
        'freeze_log_v2_last': json.loads((HERE / 'freeze_log_v2.json').read_text(encoding='utf-8'))['steps'][-1]['at'],
        'api_access_evidence_v2': request_stats(),
        'acquisition_v2': {'registered_filings': len(reg['filings']), 'n0_no_periodic_report': [f['filer'] for f in reg['filings'] if not f['rcept_no']],
                           'documents_attempted': sum(1 for f in reg['filings'] if f['rcept_no']),
                           'documents_retrieved': sum(1 for f in reg['filings'] if f['rcept_no']),
                           'note': '분모 = 등록한 접수번호(1회 요청). 쌍용건설은 정기보고서가 없어 요청하지 않았다(n=0, 대체 안 함).'},
        'accuracy': {
            'definition': '필드 정확도 = ok / 독립 정답 필드. blocked·wrong·row_not_found·parse_error 는 분자 밖. 합성 표 시험은 분모 밖',
            'holdout_v2_first_run_official': {'summary': first2['summary'], 'by_doc': first2['per_doc'],
                                              'by_family': {k: a_eval_v2.summarize(v) for k, v in by_family.items()},
                                              'run_at': first2['run_at'], 'unseen': True,
                                              'unscored_auto_use_records': unscored_auto(first2),
                                              'concentration': '롯데건설 1 공시가 2,050 필드 중 1,005(49%)다. 0.6234 의 절반은 그 공시 한 건이다.'},
            'holdout_v1_first_run_for_comparison': {'summary': first1['summary'], 'parser': 'r10-a-parse-1', 'unseen': True,
                                                    'not_same_basis': '같은 기준의 비교가 아니다: 채점기가 바뀌었고(숫자 없는 글자 비교·정답 줄 우선), 정답 범위 규칙(연결 주석만)과 공시가 다르다. 첫 판 wrong_auto 30 가운데 8 은 채점기 결함이었다.'},
            'v2_on_v1_holdout_reference_not_unseen': {'summary': a_eval_v2.summarize(h1), 'by_doc': h1_doc,
                                                      'note': '첫 판 holdout 은 v2 규칙을 만든 dev 다. 미사용 측정이 아니다.'},
            'v2_on_v1_dev_reference': {'summary': a_eval_v2.summarize(dev1),
                                       'note': "wrong_auto 25 는 앞 작업 정답의 '-'=0 규칙 차이(dash_zero_convention)"},
        },
        'records': {
            'definition': '중복 제거 = 공시 안 (보증 회사, 채무자, 대출기간 숫자) 1회(A), 줄 1회(B). PF = 대출 칸이 있는 보증 표 + 차주 차입금 표. 당기만. auto_use=false 는 관측값이 아니다',
            'all_docs': rec_stats(obs), 'holdout_v2_docs': rec_stats([o for o in obs if o['split'] == 'holdout_v2']),
            'per_doc': raw,
        },
        'targets_vs_actual': {
            'companies': {'target': 10, 'actual_with_auto_pf_records': len(rec_stats(obs)['companies_with_auto_pf'])},
            'disclosures': {'target': 100, 'actual_documents_read': 33 + sum(1 for f in reg['filings'] if f['rcept_no']),
                            'note': '첫 판 33 + 두 번째 판 12. 목표 미달. 같은 회사의 다른 분기를 늘리지 않았다(같은 사업지 반복 표본 금지).'},
            'records': {'target': 200, 'records_dedup_pf_auto_use': rec_stats(obs)['records_dedup_pf_auto_use']},
            'note': '탐색 목표이지 통과 조건이 아니다.'},
    }
    (HERE / 'validation_v2.json').write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({k: out[k] for k in ('api_access_evidence_v2', 'targets_vs_actual')}, ensure_ascii=False, indent=1))
    print(json.dumps(out['records']['all_docs'], ensure_ascii=False), json.dumps(out['records']['holdout_v2_docs'], ensure_ascii=False))


if __name__ == '__main__':
    main()
