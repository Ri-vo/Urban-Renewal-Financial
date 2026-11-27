"""R15 원문 → 산출물(오프라인, 결정적). 원문은 저장소 밖 캐시(r10c_raw → r10b2_raw → r10b1_raw, r15_raw)에서만 읽는다.

  py -3.14 -I -X utf8 experiments/r15/r15_pipeline.py
"""
import csv
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r15_apply as A  # noqa: E402
import r15_cases as C  # noqa: E402
import r15_checks as K  # noqa: E402
import r15_extract as E  # noqa: E402
import r15_specs as S  # noqa: E402
import r15_specs_supp as SS  # noqa: E402
import r15_text as T  # noqa: E402

FACILITY_META = {
    'ESC-BR2': ('㈜카일룸도산', 'bridge_loan'), 'ESC-SITE': ('㈜카일룸도산·두산미래산업㈜·국민문화재단', 'collateral'),
    'ESC-PLAN': ('㈜카일룸도산', 'business_plan'), 'ESC-PF-PLAN': ('㈜카일룸도산', 'pf_plan'),
    'BD-PF': ('㈜빌더스개발원', 'pf_loan'), 'BD-SITE': ('㈜빌더스개발원', 'sales'),
    'DO-PF': ('㈜디오로디엔씨', 'pf_loan'), 'DO-SITE': ('㈜디오로디엔씨', 'construction'),
    'UJ-PF2': ('울산우정동지역주택조합', 'pf_loan'), 'UJ-SITE': ('울산우정동지역주택조합', 'sales'),
    'YJ7-3-MID': ('양지7지구 3단지 지역주택조합', 'interim_payment_securitization_loan'),
    'YJ7-1-PF': ('양지7지구 1단지 지역주택조합', 'pf_loan'),
    'DO-BUYER-MID': ('합정7 오피스텔 수분양자(대출신청자)', 'buyer_interim_payment_loan'),
    'DI-LAND': ('에이자기관리부동산투자회사', 'land_secured_loan'), 'FSC-2024-05': ('금융감독원(금융위 보도자료 별첨2)', 'supervisory_criteria'),
}
FIELD_MAP = {'commitment_amount': 'commitment_amount', 'outstanding_amount': 'outstanding_amount', 'loan_amount': 'commitment_amount',
             'interest_rate': 'interest_rate', 'maturity_date': 'maturity_date'}
SALES_FIELDS = ['site_name', 'units_total', 'sales_rate_as_of', 'sales_rate_filing', 'construction_progress']


def _jsonable(x):
    if isinstance(x, Decimal):
        return str(x)
    return x


def run_dev(split='dev', specs=None):
    specs = specs or S.SPECS
    rows = A.load_expected(split)
    comp = A.compare(rows, specs)
    obs = {}
    observations = []
    for r, c in zip(rows, comp):
        val = A.apply_spec(specs[r['exp_id']])
        obs[r['exp_id']] = val
        src, ln = specs[r['exp_id']][:2]
        _, digest, zpath, pages = T.load(src)
        borrower, loan_type = FACILITY_META[r['facility_id']]
        rec = {'obs_id': 'O' + r['exp_id'], 'exp_id': r['exp_id'], 'split': split, 'site_id': r['site_id'],
               'borrower_id': borrower, 'facility_id': r['facility_id'], 'loan_type': loan_type, 'tranche_id': None,
               'field': r['field'], 'value': _jsonable(val), 'unit': r['unit'], 'as_of_date': r['as_of_date'] or None,
               'event_date': None, 'commitment_amount': None, 'outstanding_amount': None, 'interest_rate': None, 'maturity_date': None,
               'source_document_id': src[:14] if not src.endswith('.pdf') else src, 'source_location': f'{src}#L{ln}' + (f' (p{pages[ln - 1]})' if pages else ''),
               'source_version': f'sha256:{digest}', 'evidence_status': 'observed' if val is not None else 'unknown',
               'verification_status': 'matches_expected' if c['value_match'] and c['location_match'] else 'mismatch'}
        if r['field'] in FIELD_MAP:
            rec[FIELD_MAP[r['field']]] = _jsonable(val)
        if 'Tranche A' in (r['note'] or '') or r['exp_id'] in ('D032', 'D034'):
            rec['tranche_id'] = 'A'
        if r['exp_id'] in ('D033', 'D035'):
            rec['tranche_id'] = 'B'
        observations.append(rec)
    return comp, obs, observations


def run_holdout():
    rows = [r for r in A.load_expected('holdout')]
    by_doc = {}
    for r in rows:
        by_doc.setdefault(r['source_file'], []).append(r)
    scored, observations = [], []
    summary = {}
    for doc, exp in by_doc.items():
        lines, digest, _, _ = T.load(doc)
        table = E.parse_sales_rate_table(lines)
        parsed = table['rows'] if table else []
        m = re.search(r'단위\s*:\s*([^,)]+)', table['unit_text'] or '') if table else None
        unit = m.group(1).strip() if m else None
        ok = {}
        for r in exp:
            f = r['field']
            if f == 'row_count':
                got = len(parsed)
            elif f == 'unit_text':
                got = unit
            else:
                k = int(r['facility_id'].split('#row')[1])
                got = parsed[k - 1][f] if k <= len(parsed) else None
                got_line = parsed[k - 1]['line'] if k <= len(parsed) else None
            exp_v = A.norm(r['value'], r['unit'])
            got_v = A.norm(got, r['unit'])
            match = exp_v == got_v
            loc = True if f in ('row_count', 'unit_text') else (str(got_line) == r['line'])
            scored.append({'exp_id': r['exp_id'], 'doc': doc[:14], 'field': f, 'expected': r['value'],
                           'observed': None if got is None else str(got), 'value_match': match, 'location_match': loc})
            ok.setdefault(f, [0, 0])
            ok[f][0] += int(match)
            ok[f][1] += 1
            observations.append({'obs_id': 'O' + r['exp_id'], 'exp_id': r['exp_id'], 'split': 'holdout', 'site_id': 'HL_TABLE',
                                 'borrower_id': None, 'facility_id': r['facility_id'], 'loan_type': 'sales_table', 'tranche_id': None,
                                 'field': f, 'value': _jsonable(got), 'unit': r['unit'], 'as_of_date': r['as_of_date'] or None,
                                 'event_date': None, 'commitment_amount': None, 'outstanding_amount': None, 'interest_rate': None,
                                 'maturity_date': None, 'source_document_id': doc[:14], 'source_location': f'{doc}#L{r["line"]}',
                                 'source_version': f'sha256:{digest}', 'evidence_status': 'observed' if got is not None else 'unknown',
                                 'verification_status': 'matches_expected' if match else 'mismatch'})
        summary[doc[:14]] = {'header': table['header'] if table else None, 'unit_text': table['unit_text'] if table else None,
                             'by_field': {f: f'{a}/{b}' for f, (a, b) in ok.items()},
                             'total': f'{sum(a for a, _ in ok.values())}/{sum(b for _, b in ok.values())}'}
    return scored, summary, observations


def definition_scan():
    out = {}
    for doc in S.SCAN_DOCS:
        hits = E.definition_scan(T.load(doc)[0])
        out[doc] = {k: v for k, v in hits.items() if v}
    relevant = [{'doc': d, 'term': t, 'line': ln, 'classification': c} for (d, t, ln), c in S.PF_RELEVANT_HITS.items()]
    return out, relevant


def request_stats():
    log = T.R15_RAW / 'requests_log.jsonl'
    if not log.exists():
        return None
    entries = [json.loads(x) for x in log.read_text(encoding='utf-8').splitlines() if x.strip()]
    from datetime import datetime
    ts = [datetime.fromisoformat(e['ts_utc']) for e in entries]
    gaps = [(b - a).total_seconds() for a, b in zip(ts, ts[1:])]
    return {'external_requests': len(entries), 'dart_requests': sum('opendart' in e['url'] for e in entries),
            'failed': sum('error' in e for e in entries), 'retries': sum(e.get('attempt', 1) > 1 for e in entries),
            'min_gap_seconds': round(min(gaps), 1) if gaps else None, 'gap_rule_violations': sum(g < 5.0 for g in gaps),
            'hosts': sorted({e['url'].split('/')[2] for e in entries})}


def manifest_rows():
    docs = sorted({S.SPECS[k][0] for k in S.SPECS} | {SS.SUPP_SPECS[k][0] for k in SS.SUPP_SPECS} | set(S.SCAN_DOCS) | {'20240216001387.xml', '20240611000559.xml', '20241114002216.xml'})
    rows = []
    for src in docs:
        _, digest, path, _ = T.load(src)
        if src.endswith('.pdf'):
            continue
        head = T.load(src)[0][0]
        rc = src[:14]
        rows.append({'kind': 'document', 'rcept_no': rc, 'member': src, 'title_line': head[:60],
                     'public_url': f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rc}',
                     'api_url_sanitized': f'https://opendart.fss.or.kr/api/document.xml?rcept_no={rc}',
                     'retrieved_at_utc': '', 'http_status': '', 'bytes': path.stat().st_size, 'sha256': digest,
                     'access_status': f'cache_{path.parent.name}', 'raw_folder': path.parent.name,
                     'used_by': 'r15_holdout' if rc in ('20240216001387', '20240611000559') else
                     ('r15_supplementary' if src in {x[0] for x in SS.SUPP_SPECS.values()} else 'r15_dev')})
    log = T.R15_RAW / 'requests_log.jsonl'
    if log.exists():
        for e in (json.loads(x) for x in log.read_text(encoding='utf-8').splitlines() if x.strip()):
            rows.append({'kind': 'policy', 'rcept_no': '', 'member': e['save_as'], 'title_line': '금융위원회 보도자료 2024-05-13 부동산 PF 연착륙 정책방향' + (' 별첨2 부동산PF 사업성 평가기준 개선방안(금융감독원, 2024.5.)' if e['save_as'].endswith('.pdf') else ' 게시 페이지'),
                         'public_url': e['url'], 'api_url_sanitized': '', 'retrieved_at_utc': e['ts_utc'], 'http_status': e.get('http'),
                         'bytes': e.get('bytes'), 'sha256': e.get('sha256'), 'access_status': 'fetched' if e.get('http') == 200 else 'failed',
                         'raw_folder': 'r15_raw', 'used_by': 'r15_dev'})
    return rows


COVERAGE = [
    ('ESC', 'contract_definition:LTV/LTC/DSCR', 'not_found', '투자설명서는 "금융기관별 LTV·LTC 심사 결과에 따라" "대주단 조건은 미확정"이라고만 적음(L3705, L3880)', '변경안 본PF 대출약정서(비공개), 2027 본PF 기표 후 상지건설 정정·수시공시', ''),
    ('ESC', 'collateral_value_lender_basis', 'unknown', '감정평가 160,030백만원은 시가참고 목적, 담보인정액·강제처분가액 아님(L3680)', '대주단 담보평가(비공개)', ''),
    ('ESC', 'total_project_cost_current_plan', 'unknown', '기존안 총지출만 있음, 변경안 사업성 평가 2027.02~03 예정(L3860)', '변경안 사업성 평가 이후 공시', ''),
    ('ESC', 'contract_article_7_2_3', 'unknown', 'EOD (2)호가 언급하는 "제7조 제2항 (3) 추가 자기자본"의 조건(비율 약정일 가능성 포함)이 공시되지 않음(L2543)', '대출약정서(비공개)', ''),
    ('ESC', 'maturity_cash_available', 'unknown', '상환 재원은 본PF 전환·담보 처분(L2826)', '카일룸도산 2026 감사보고서(2027 공시 예정)', '접수번호 미정(아직 공시 전)'),
    ('BUBAL', 'outstanding_amount@2026-09-30', 'conflict', '같은 보고서에서 L2524 실행금액 0과 L6301 대출잔액 "-"가 상충. 같은 분기 변경계약으로 보증 의무 면제(L6271), 책임준공 표(5)는 합계뿐(K14)', '대주 유동화 SPC(키스아미리제일차 등) 분기 공시, 빌더스개발원 2026 감사보고서', '키스아미리제일차·아이엠아미리 공시목록 조회 필요(접수번호 미확인, DART 미호출)'),
    ('BUBAL', 'collateral_value', 'not_found', '감정평가 원문 없음. 1순위 우선수익권 = 실행금액 × 130%(K01)', '신탁사(한국투자부동산신탁) 자료·대출약정서', ''),
    ('BUBAL', 'total_project_cost', 'not_found', '총사업비 원문 없음', '사업계획승인 자료·대출약정서', ''),
    ('BUBAL', 'net_collections', 'derived_only', '현금흐름표 기반 분양대금 유입 대리값만 있음(K17). 신탁계좌 수납·중도금대출 경로 미반영', '신탁사 분양대금 수납 보고(비공개)', ''),
    ('BUBAL', 'sales_rate_amount_basis', 'unknown', '분양률은 세대기준만 공시(2025-01 이후 표 없음)', 'HL D&I 다음 증권신고서', 'HL D&I 2025-02 이후 증권신고서 접수번호 미확인(DART 미호출)'),
    ('HAPJ', 'collateral_value', 'not_found', '감정평가 원문 없음', '대출약정서·신탁사 자료', ''),
    ('HAPJ', 'sales_rate_and_total_sales', 'not_found', '분양률·총분양가·입주자모집공고일 원문 없음. 2026-07-30 수분양자 중도금대출 보증(S005)으로 분양계약자 존재만 확인. 책임분양 발동 시점(공고+1년)을 정할 수 없음', '디오로디엔씨 2026 감사보고서, HL D&I 증권신고서 분양률 표', ''),
    ('HAPJ', 'repayment_9.5bn_source', 'unknown', '2025-12-31 → 2026-09-30 원금 9,500,000천원 감소의 일자·재원 없음(K13)', '트루합정제일차 등 유동화 SPC 공시', 'SPC 공시목록 조회 필요(접수번호 미확인, DART 미호출)'),
    ('UJ', 'all_metric_inputs', 'not_found', '조합 차주(DART 재무제표 없음), 시공사 보증표에 약정액·담보가치·사업비·분양가 없음', '조합 총회 자료·신탁사 자료(공개 여부 확인 필요)', ''),
    ('UJ', 'facility_identity', 'conflict', '2025-08 채무보증결정(20250825800403)은 자금 용도에 기존대출금 상환을 적는다(예정, S004). 2023-05 본PF(자금보충 120,000,000 한도, 20241114002216 L1631)가 실제로 상환·소멸됐는지는 원문에 없음', 'HL D&I 2026 반기보고서(20260813001577, 미수집)', '20260813001577'),
    ('YJ7', 'all_metric_inputs', 'not_found', '서희건설 보증표·채무보증결정 공시에 담보가치·사업비·분양 없음', '조합 자료(공개 여부 확인 필요)', ''),
    ('YJ7', 'loan_type', 'conflict', '3단지(20241127900731 L19)와 1단지(20260521900678 L19) 모두 수시공시는 중도금 유동화 대출, 서희 보증표는 본PF로 분류', '대출약정서', ''),
    ('DONGIN', 'collateral_value', 'not_found', 'L634·L635 감정평가는 투자부동산(근린생활시설) 공정가치, 사업부지 아님', '에이리츠 감정평가 공시(있다면)', ''),
    ('DONGIN', 'senior_beneficiary_basis', 'unknown', '우선수익한도 343억원이 어느 약정액의 몇 %인지 원문 없음(K10)', '부동산담보신탁계약서', ''),
    ('FSC', 'final_sector_criteria', 'not_obtained', '받은 것은 2024-05 금감원 개선방안(예시 포함). 업권별 모범규준 확정본(2024-06)은 받지 않음', '각 업권 협회 모범규준 원문', ''),
    ('ALL', 'lender_contract_definitions', 'not_found', 'LTV·LTC·DSCR·Exit 분양률·만기부족액의 대주 약정 정의가 후보 6곳 원문 어디에도 없음(definition_scan)', '대출약정서(비공개)', ''),
]


def main():
    comp, obs, dev_obs = run_dev()
    supp_comp, supp, supp_obs = run_dev('supplementary', SS.SUPP_SPECS)
    obs.update(supp)
    ho_scored, ho_summary, ho_obs = run_holdout()
    scan, relevant = definition_scan()
    checks, ratios = K.run(obs)
    cases = C.build()

    derived_obs = [{'obs_id': f'R{i + 1:03d}', 'split': 'derived', 'site_id': r['scope_note'].split(':')[0], 'field': r['metric'],
                    'value': r['value'], 'evidence_status': 'derived' if r['value'] is not None else 'unknown',
                    'reason': r['reason'], 'scope_note': r['scope_note'], 'numerator': r['numerator'], 'denominator': r['denominator'],
                    'numerator_as_of': r['numerator_as_of'], 'denominator_as_of': r['denominator_as_of']} for i, r in enumerate(ratios)]
    (HERE / 'observations.json').write_text(json.dumps({'note': '공통 필드 형식. dev 67(손 정답 대조) + 보충 11(holdout 뒤 추가, 정확도 집계 제외) + holdout 249(일반 파서 출력) + 후보 정의 비율 11(derived). 합성 값 없음',
                                                        'observations': dev_obs + supp_obs + ho_obs + derived_obs}, ensure_ascii=False, indent=1, default=_jsonable), encoding='utf-8')

    dev_ok = sum(c['value_match'] for c in comp)
    dev_loc = sum(c['location_match'] for c in comp)
    ho_ok = sum(s['value_match'] for s in ho_scored)
    verdict_counts = {}
    for r in cases:
        verdict_counts[r['site_verdict_ko']] = verdict_counts.get(r['site_verdict_ko'], 0) + 1
    metric_counts = {m: {} for m in C.METRICS}
    for r in cases:
        for m in C.METRICS:
            v = r[f'{m.lower()}_verdict']
            metric_counts[m][v] = metric_counts[m].get(v, 0) + 1
    result = {
        'denominators': {'real_sites': 6, 'synthetic': 0, 'dev_values': len(comp), 'holdout_values': len(ho_scored),
                         'note': '양지7 1·3단지는 한 사업지. 같은 사업지 반복 공시는 사업지 분모에 한 번만 센다'},
        'dev_spec': {'value_match': f'{dev_ok}/{len(comp)}', 'location_match': f'{dev_loc}/{len(comp)}',
                     'note': '정답과 같은 원문으로 만든 재현. 정확도 주장이 아니다', 'mismatches': [c for c in comp if not (c['value_match'] and c['location_match'])]},
        'supplementary': {'value_match': f"{sum(c['value_match'] for c in supp_comp)}/{len(supp_comp)}",
                          'note': 'holdout 실행 뒤 R10-C3·C4 인계를 계기로 캐시 수시공시 3건에서 추가. 검산 입력용, 정확도 집계 제외'},
        'holdout_first_run': {'what': '일반 분양률 표 파서(사업명 미사용)의 미사용 판본 전이. 같은 발행사 양식이라 E5 사업지 전이가 아니다',
                              'total': f'{ho_ok}/{len(ho_scored)}', 'by_document': ho_summary,
                              'misses': [s for s in ho_scored if not s['value_match']]},
        'actual_lender_definition_accuracy': {'n_true_definitions': 0, 'error_rate': 'not_measured',
                                              'note': '후보 6곳 원문에서 대주 약정상 LTV·LTC·DSCR·Exit 분양률·만기부족액 정의를 하나도 찾지 못해 정답 n=0'},
        'definition_scan': {'terms': E.DEFINITION_TERMS, 'hits_by_doc': scan, 'pf_relevant_hits_hand_classified': relevant,
                            'contract_definitions_found': {m: 0 for m in C.METRICS}},
        'checks': checks, 'candidate_ratios': ratios,
        'verdicts': {'site_counts': verdict_counts, 'metric_counts': metric_counts,
                     'sites': {r['site_id']: r['site_verdict_ko'] for r in cases}},
        'fsc_vs_contract': {
            'fsc_source': 'fsc_82272_att6_pf_eval_criteria.pdf (금융위 보도자료 2024-05-13 별첨2, 금융감독원 작성 2024.5.)',
            'fsc_is': '금융회사가 분기마다 사업장을 양호·보통·유의·부실우려로 분류하는 감독 기준. 유의·부실우려는 평가기준 2개 이상 해당 시 부여, 수치는 "예" 표기',
            'fsc_indicators': {'bridge': '토지매입·인허가·본PF 미전환 기간·수익구조·만기연장 횟수·연체', 'main_pf': '공정·분양(18개월 60%/50% 예시)·준공 후 미매각·수익구조·시공사 구조조정', 'common': '만기연장 3회/4회·연체이자 납부 없는 연장·경공매 유찰·연체'},
            'fsc_not_defined': ['LTV', 'LTC', 'DSCR', 'Exit 분양률', '만기부족액'],
            'fsc_land_loan_scope': '토지담보대출 평가대상 조건으로 유효담보가액 130% 초과가 나온다(L113~L114). 대주 LTV 정의가 아니다',
            'contract_side_found': '합정 책임분양(공고+1년, 분양률 50%) 1건, 담보·보증 설정 배수(120%·130%·150%), EOD 목록(에스칼라 14개). 대주 상환능력 지표 정의는 0건',
            'no_grade_assigned': True},
        'request_stats': request_stats(),
        'dart_calls_this_task': 0,
        'dart_lock_note': '다른 에이전트(urban_r10c34)가 OpenDART를 쓰는 중이라 이번 작업은 DART를 부르지 않았다. 필요한 다음 원천은 coverage_gap.csv',
    }
    (HERE / 'validation_results.json').write_text(json.dumps(result, ensure_ascii=False, indent=1, default=_jsonable), encoding='utf-8')

    def write_csv(name, rows, fields=None):
        fields = fields or list(rows[0].keys())
        with open(HERE / name, 'w', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator='\n')
            w.writeheader()
            w.writerows(rows)

    write_csv('case_matrix.csv', cases)
    write_csv('coverage_gap.csv', [dict(zip(['site_id', 'item', 'status', 'reason', 'next_source', 'dart_rcept_needed'], r)) for r in COVERAGE])
    write_csv('source_manifest.csv', manifest_rows())
    print('dev', f'{dev_ok}/{len(comp)}', 'holdout', f'{ho_ok}/{len(ho_scored)}', 'sites', verdict_counts)


if __name__ == '__main__':
    main()
