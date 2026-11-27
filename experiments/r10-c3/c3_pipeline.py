"""R10-C3 원문 → 산출물(오프라인, 결정적). 원문 캐시(r10c34_raw·r10c_raw·r10b2_raw·r10b1_raw)가 있어야 돈다.

  py -3.14 -I -X utf8 experiments/r10-c3/c3_pipeline.py

쓰는 파일: observations.json, validation_results.json, case_matrix.csv, coverage_gap.csv, source_manifest.csv
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-c1'))
import c3_eval as E  # noqa: E402
import c3_checks  # noqa: E402
import c34_common as K  # noqa: E402
from c3_extract import cells, norm, parse_pf_tables  # noqa: E402
from c3_specs import BORROWER_HINT, GENERIC_FIELD, SPECS  # noqa: E402

HOLDOUT_SRC = '20261113001461.xml'
LENDER_WORDS = re.compile(r'^(캐피탈|은행|증권회사|보험|저축은행|상호금융|대주단|기타)')

CASES = {
    'C3-C03': {'slot': 'R10-C C03', 'site_id': '남양주 양지7지구 3단지 지역주택조합(남양주오남3단지)', 'borrower_id': '양지7지구 3단지 지역주택조합',
               'guarantor': '서희건설', 'creditor': '케이비캐피탈(중도금유동화), 디비금융투자(브릿지)', 'loan_type': 'mid_payment_securitization_loan',
               'facility_ids': 'YJ7-3-MID;YJ7-3-BR'},
    'C3-C04': {'slot': 'R10-C C04', 'site_id': '경기 이천시 부발읍 아미리 737-6 일원(이천 부발 주상복합)', 'borrower_id': '㈜빌더스개발원',
               'guarantor': 'HL D&I', 'creditor': '한국투자캐피탈(주) 외 9개사 대주단(본PF), 이천아미제일차㈜(브릿지 ABSTB)', 'loan_type': 'project_pf',
               'facility_ids': 'BD-BR;BD-PF'},
    'C3-C08': {'slot': 'R10-C C08', 'site_id': None, 'borrower_id': None, 'guarantor': None, 'creditor': None, 'loan_type': None, 'facility_ids': ''},
    'C3-C09': {'slot': 'R10-C C09', 'site_id': None, 'borrower_id': None, 'guarantor': None, 'creditor': None, 'loan_type': None, 'facility_ids': ''},
    'C3-C10': {'slot': 'R10-C C10', 'site_id': '서울 광진구 자양동 680-25 등(자양5구역, 자양파이브PFV)', 'borrower_id': '자양파이브피에프브이㈜',
               'guarantor': '대우건설(자금보충·조건부 채무인수)', 'creditor': '중순위 송도지오제육차 등·유동화대주 자양파이브제사차 등', 'loan_type': 'project_pf',
               'facility_ids': 'JY5-PF'},
    'C3-C15': {'slot': 'R10-C C15', 'site_id': '서울 송정역 지역주택조합사업(태영건설 워크아웃 사업장군 중 1곳) + 태영건설 회사 단위', 'borrower_id': '송정역지역주택조합',
               'guarantor': '태영건설', 'creditor': '광주은행·전북은행·부산은행·경남은행', 'loan_type': 'project_pf', 'facility_ids': 'TY-SJ;TY-CO'},
    'C3-C06': {'slot': '슬롯 밖(C06 마포 합정은 C2 배정; C3는 보증 차원만)', 'site_id': '서울 마포구 합정동(마포합정7구역 복합건물)', 'borrower_id': '㈜디오로디엔씨',
               'guarantor': 'HL D&I(HL홀딩스 연대)', 'creditor': '유동화 증권 대주(엘로알파제일차 외, C2 관측)', 'loan_type': 'project_pf', 'facility_ids': 'DO-PF'},
}


def holdout_column(lines, borrower, which):
    """대우건설 holdout 가로형 표에서 차주 열 값을 읽는다(which=0 당기, 1 전기). 검산 입력용 보조 읽기(일반 규칙 아님)."""
    starts = [i for i, ln in enumerate(lines) if ln.startswith('채무자명 | ')][:2]
    i = starts[which]
    names = cells(lines[i])
    col = next(k for k, c in enumerate(names) if c == borrower)
    rows = {}
    for j in range(i - 8, i + 10):
        c = cells(lines[j])
        rows[c[0]] = (c[col] if col < len(c) else None, j + 1)
    pick = {'enhancement': '신용보강 종류', 'limit': '보증한도(전체)', 'guaranteed': '보증금액(연결분)', 'balance': '대출잔액',
            'loan_period': '대출기간', 'maturity': '만기일', 'loan_type': '유형', 'note': '기타사항'}
    out = {k: rows[v][0] for k, v in pick.items()}
    for k in ('limit', 'guaranteed', 'balance'):
        out[k] = int(out[k].replace(',', '')) if out[k] not in (None, '', '-') else None
    out['lines'] = {k: rows[v][1] for k, v in pick.items()}
    return out


def verdicts(checks, spec_ok):
    """고정 기준(c3_criteria.json)의 차원별 판정."""
    by_case = {}
    for c in checks:
        by_case.setdefault(c['case_id'], []).append(c['status'])
    def n(case, st):
        return sum(1 for s in by_case.get(case, []) if s == st)
    rows = []
    def add(case, parties, exposure, terms, events, verdict, level, counts, reason, keys):
        meta = CASES[case]
        rows.append({'case_id': case, 'slot': meta['slot'], 'site_name': meta['site_id'], 'borrower': meta['borrower_id'],
                     'guarantor': meta['guarantor'], 'creditor': meta['creditor'], 'facility_ids': meta['facility_ids'],
                     'parties': parties, 'exposure': exposure, 'terms': terms, 'events': events, 'verdict': verdict,
                     'evidence_level': level, 'counts_as_case': counts, 'checks_match': n(case, 'match'),
                     'checks_derived_match': n(case, 'derived_match'), 'checks_mismatch': n(case, 'mismatch'),
                     'checks_conflict': n(case, 'conflict'), 'key_receipts': keys, 'reason': reason})
    add('C3-C03', 'observed', 'observed', 'not_found', 'extinction_observed(브릿지)·extinction_derived(중도금유동화)', 'conditional', 'E4', True,
        '당사자·한도·보증금액·실차입이 수시공시와 정기보고서 4개 기준일에 있고, 표 간 일치(K05·K06·K07)가 맞는다. 보증금액은 차입금 × 130%로 일관되나 비율은 역산(derived). '
        '발동·소멸 조건 문구가 원문에 없어 고정 기준상 조건부. 중도금유동화 보증은 2026 상반기 증감 표에서 0(derived), 브릿지 보증 소멸은 원문 문장(observed).',
        '20241127900731;20250321001971;20250814003824;20260324000013;20260814002224')
    add('C3-C04', 'observed', 'observed', 'observed', 'extinction_observed×2(브릿지 해제·2026 3분기 변경계약 면제)', 'supported', 'E4', True,
        '보증인·차주·대주단, 한도 150,000,000천원과 보증금액 시계열, 발동 사유(조기상환 조항)·소멸 조건(48개월 내 사용승인+전액 상환)이 원문에 있다. '
        'HL D&I 실행금액과 차주 감사보고서 잔액이 2025-12-31에 일치(K10). 2024-12-31은 130,000천원 차이(K11 불일치), 책임준공약정금액 비율은 기준일마다 달라 상충(K13).',
        '20240516001454;20240814003883;20241114002216;KIND:20250317004677;20260317000824;20261116001858;20260408003071')
    add('C3-C08', 'unavailable', 'unavailable', 'unavailable', 'not_measured', 'unavailable', 'E0', True,
        '후보표·R10-A·R11-B 페이지에 사업지·차주·접수번호가 없다. R11-B 출발점 KIND 20240216002085(HL D&I 증권신고서)에 구미 정비사업 보증 문구 없음. '
        '캐시의 GS건설 수주표에 구미원평2동주택재개발(원평2동 주택재개발정비사업조합)이 있으나 보증 행이 없어 슬롯으로 승격하지 않음.', 'KIND:20240216002085')
    add('C3-C09', 'unavailable', 'unavailable', 'unavailable', 'not_measured', 'unavailable', 'E0', True,
        '식별자가 없다. 슬롯 밖 관측: GS건설 2026.09 PF 표의 ㈜파크시티(부산시민공원재정비촉진1구역, 브릿지 연대보증·ABCP)와 '
        '태영건설 표의 메디컬카운티지역주택조합(부산, 정비사업 구분)이 있으나 슬롯 후보와 같은지 알 수 없어 승격하지 않음.', 'KIND:20240216002085')
    add('C3-C10', 'observed', 'observed(holdout 공시)', 'not_found', 'enhancement_change_derived', 'conditional', 'E3', True,
        'PFV 감사보고서가 대우건설을 자금보충제공자 겸 조건부 채무인수인으로 적고 구상금 근질권 200,850,000천원을 적는다(노출액 아님). '
        '보증금액은 대우건설 2026.09 분기보고서(holdout)에만 있고 전기말 154,500백만원 = Tranch B+C(K22 일치). 발동·소멸 조건 문구 없음 → 조건부.',
        '20260409002263;20261113001461(holdout)')
    add('C3-C15', 'observed', 'observed', 'term_change_observed(MOU 유예)', 'realized_company_level_derived; site_level not_measured', 'conditional', 'E4', True,
        '송정역 보증(태영→광주은행 등 4곳) 175,000백만원이 2024 정정공시와 2026.09 표에서 같다(K18·K19). 워크아웃 MOU로 보증 종료일 연장(observed). '
        '회사 단위 비현금거래 PF충당부채 차입금전환 202,138,225천원과 출자전환 101,069,112천원(금액 observed)이 자구계획의 50/100과 수치로 맞는다(K20). '
        '다만 이것이 보증채무 현실화라는 문장은 없어(자구계획은 "수행 예정") 발동 결속은 derived. 사업장별 발동 금액 없음 → 사업장 단위 발동 n=0. 송정역 발동·소멸 조건 문구 없음 → 조건부.',
        '20240530800642;20261116001348;20250217001661')
    add('C3-C06', 'observed', 'observed', 'observed', 'not_observed', 'supported', 'E3', False,
        '슬롯 밖(C06은 C2 배정). HL D&I 2026.09가 조건부 채무인수·자금보충 한도 200,000,000천원, 보증·실행 190,500,000천원, '
        '소멸 조건(53개월 내 사용승인+전액 상환)을 적는다. 보증=실행 일치(K16). 책임준공 260,000,000 = 한도 × 130%(역산).', '20261116001858')
    return rows


def criteria_consistency(cases):
    """고정 기준 문자 그대로: supported ⇔ parties·exposure·terms 가 observed 로 시작하고 일치 검산 ≥ 1. unavailable 은 따로."""
    out = []
    for r in cases:
        meets = (r['parties'].startswith('observed') and r['exposure'].startswith('observed') and r['terms'].startswith('observed')
                 and int(r['checks_match']) >= 1)
        expected = 'unavailable' if r['parties'] == 'unavailable' else ('supported' if meets else 'conditional')
        out.append({'case_id': r['case_id'], 'verdict': r['verdict'], 'literal_criteria': expected, 'consistent': expected == r['verdict']})
    return out


def coverage_gap():
    rows = [
        ('C3-C03', 'terms:trigger_extinction_text', 'unknown', '서희건설 PF 표의 조기상환 조항 칸이 비어 있고, 발동·소멸 조건 문장이 없다', '대출약정서(비공개), 조합 감사보고서'),
        ('C3-C03', 'event:mid_loan_extinction', 'derived', '중도금유동화 대출 10,000 → 0은 증감 표뿐, 상환일·해제 문장 없음', '서희건설 2026 사업보고서 주석'),
        ('C3-C04', 'conflict:hl_vs_borrower_2024', 'mismatch', 'K11: HL D&I 2024-12-31 148,640,000 vs 빌더스개발원 감사보고서 전기말 148,510,000(차 130,000천원)', '빌더스개발원 2024 감사보고서'),
        ('C3-C04', 'conflict:completion_amount_ratio', 'conflict', 'K13: 책임준공약정금액 ÷ 보증금액이 1.30·1.20·1.20·1.32로 바뀜. 산식 원문 없음', 'HL D&I 주석 문의'),
        ('C3-C04', 'event:2026q3_amendment_date', 'unknown', '변경계약 체결일이 원문에 없다(당분기 중). 2026-06-30 판본(반기보고서)은 받지 않음', 'HL D&I 반기보고서 2026.06(20260813001577)'),
        ('C3-C08', 'identification', 'unavailable', '구미 정비사업 후보의 사업지·차주·접수번호 미기재. DART 요청 0건', '후보를 등록한 담당자 확인'),
        ('C3-C09', 'identification', 'unavailable', '부산 정비사업 후보 식별자 없음. 슬롯 밖 관측(GS 파크시티, 태영 메디컬카운티)만 있음', '후보를 등록한 담당자 확인'),
        ('C3-C10', 'exposure:source_is_holdout', 'limitation', '보증금액은 holdout 공시(대우건설)에서만 관측. 대우건설 2025 사업보고서는 받지 않음', '대우건설 사업보고서 2025.12'),
        ('C3-C10', 'terms:trigger_extinction_text', 'unknown', 'PFV 감사보고서·대우건설 표 모두 발동·소멸 조건 문장 없음(조기상환 조항 "-")', '대우건설 채무보증·채무인수 수시공시'),
        ('C3-C15', 'event:site_level_realization', 'not_measured', '보증채무 현실화는 회사 단위 합계만 있다. 사업장별 금액·날짜 없음 → 사업장 단위 발동 n=0', '태영건설 사업보고서 주석, 채권단 공시'),
        ('C3-C15', 'event:guarantee_realization_ratio_prior', 'derived', 'K21: 전기 출자전환은 기타충당부채를 포함해야 50/100이 맞는다(해석)', '태영건설 2025 사업보고서'),
        ('ALL', 'legal_effect', 'needs_expert', '보증·채무인수·자금보충의 법적 효력·우선순위·구상권 판단은 하지 않았다', '법률 전문가'),
        ('ALL', 'generic_parser_transfer', 'failed', 'holdout(대우건설)의 표준 표가 가로형이고 제목에 "세부 내역"이 없어 0/186. 같은 공시의 세로형 표 3개는 칸이 한 칸 밀려 36행이 잘못 대응(채무자 칸에 대주 종류)', '규칙 수정 후 새 미사용 회사로 재시험'),
    ]
    return [{'case_id': a, 'item': b, 'status': c, 'reason': d, 'next_source': e} for a, b, c, d, e in rows]


def main():
    expected = E.read_expected(HERE / 'expected_values.csv')
    dev = [r for r in expected if not r['row_key']]
    hold = [r for r in expected if r['row_key']]
    spec_res = E.run_specs(dev, SPECS)
    v = {r['exp_id']: r['got'] for r in spec_res if r.get('status') == 'ok'}
    generic_dev = E.run_generic_dev(dev, GENERIC_FIELD, BORROWER_HINT)

    # holdout(결정적 재실행; 첫 실행 기록과 같아야 한다)
    h_lines, h_sha, _ = E.lines_of(HOLDOUT_SRC)
    parsed = parse_pf_tables(h_lines)
    hold_res = E.score_holdout(hold, parsed['records'])
    first = json.loads((HERE / 'holdout_first_run.json').read_text(encoding='utf-8'))
    assert first['summary'] == E.summarize(hold_res), 'holdout 재실행이 첫 실행과 다르다'
    cur = [r for r in parsed['records'] if r['period'] == 'current']
    misaligned = [r for r in cur if LENDER_WORDS.match(r['fields'].get('borrower', '')) or re.fullmatch(r'[\d,]+', r['fields'].get('borrower', ''))]

    dw_jy5 = {'current': holdout_column(h_lines, '자양파이브피에프브이(주)', 0), 'prior': holdout_column(h_lines, '자양파이브피에프브이(주)', 1)}
    import c1_checks  # noqa: E402  (R10-C1 고정본)
    from c1_extract import parse_borrowing_tables  # noqa: E402
    jy_lines, _, _ = E.lines_of('20260409002263_00760.xml')
    sums = c1_checks.tranche_sums(parse_borrowing_tables(jy_lines))
    jy5_bc = sums['Tranch B'][0] + sums['Tranch C'][0]

    chk = c3_checks.checks(v, jy5_bc, dw_jy5['prior'])
    ev = c3_checks.events(v, dw_jy5)
    cases = verdicts(chk, v)

    # 관측값
    obs = []
    case_meta = {k: dict(m) for k, m in CASES.items()}
    for r in spec_res:
        exp = next(x for x in dev if x['exp_id'] == r['exp_id'])
        obs.append(K.observation(case_meta[exp['case_id']], exp, r.get('got'), r.get('line')))
    for r in hold:
        res = next(x for x in hold_res if x['exp_id'] == r['exp_id'])
        o = K.observation({'site_id': None, 'borrower_id': r['row_key'].split('|')[0], 'loan_type': None}, r,
                          (int(r['value']) if r['value_type'] == 'int' and r['value'] else (r['value'] or None)), r['line'],
                          verification='manual_holdout_transcription; generic_rule=' + res['status'])
        o['facility_id'] = 'DW-' + r['row_key']
        obs.append(o)
    K.write_json(HERE / 'observations.json', {
        'schema': 'r10-c3-observations-1',
        'note': 'dev는 spec 추출값(정답과 값·위치 일치 확인), holdout은 손으로 옮긴 값(일반 규칙 결과는 verification_status). '
                'evidence_status는 R10-C 공통 enum(observed/derived/assumed/unknown)만 쓴다. 보증한도·보증금액은 field로만 두고 outstanding_amount에 넣지 않는다.',
        'observations': obs})

    srcs = sorted({s for s, _ in SPECS.values()} | {HOLDOUT_SRC, '20260409002263_00760.xml', 'kind_20240216002085_10002.htm'})
    usage = {HOLDOUT_SRC: 'holdout(C3 일반 규칙 평가·K22·K23·EV08 검산)', 'kind_20240216002085_10002.htm': '식별 탐색(R11-B 출발점, 구미·부산 문구 없음)',
             '20260409002263_00760.xml': 'dev(C1 캐시, 대우건설 역할·근질권)'}
    man = K.manifest(srcs, usage, extra=K.list_rows('holdout 접수번호 등록용 공시목록(내용 미열람). C3·C4 공용'))
    K.write_csv(HERE / 'source_manifest.csv', man)
    K.write_csv(HERE / 'case_matrix.csv', cases)
    K.write_csv(HERE / 'coverage_gap.csv', coverage_gap())

    criteria_check = criteria_consistency(cases)
    status_count = {}
    for c in chk:
        status_count[c['status']] = status_count.get(c['status'], 0) + 1
    gd_parsed = [g for g in generic_dev if g['status'] != 'not_parsed']
    result = {
        'schema': 'r10-c3-validation-1',
        'dev_spec': {**E.summarize(spec_res), 'line_match': sum(1 for r in spec_res if r.get('line_match')),
                     'note': '같은 작업자가 같은 원문으로 정답과 spec을 만든 재현. 정확도 주장이 아니다.', 'diffs': [r for r in spec_res if r['status'] != 'ok']},
        'generic_dev': {'n_expected_fields_in_pf_tables': len(generic_dev), 'parsed': len(gd_parsed),
                        'parsed_correct': sum(1 for g in gd_parsed if g['status'] == 'ok'),
                        'not_parsed': sum(1 for g in generic_dev if g['status'] == 'not_parsed'),
                        'note': 'not_parsed는 설계상 표준 표 밖(수시공시·약정내역 표·두 줄 머리글 표)이라 미파싱으로 떨어진 것.', 'rows': generic_dev},
        'holdout_first_run': {'source_file': HOLDOUT_SRC, 'source_sha256': h_sha, **E.summarize(hold_res),
                              'rows_registered': len(hold) // 6, 'rows_found': len({r['exp_id'] for r in hold_res if r['status'] != 'row_not_found'}) // 6,
                              'records_current': len(cur), 'misaligned_records': len(misaligned),
                              'misaligned_header_lines': sorted({r['header_line'] for r in misaligned if 'header_line' in r}),
                              'unparsed': parsed['unparsed'], 'r12_filtered': parsed['r12_filtered'],
                              'miss_reasons': [
                                  '표준 표가 가로형(첫 칸이 필드 이름)인데 제목이 "부동산 PF(대출) 보증에 대한 공시"뿐이라 가로형 규칙("세부 내역에 대한 공시" 제목)이 걸리지 않았다(186/186 row_not_found).',
                                  '같은 공시 II장의 세로형 표 3개(L7777·L7831·L7969)는 데이터 행이 머리글보다 한 칸 많아(채무자·특수관계 분리) 오른쪽 맞춤으로 한 칸씩 밀렸다. 칸 수 초과를 막는 규칙이 없어 미파싱으로 떨어지지 않았다(fail-open 반례).'],
                              'rule_changed_after_holdout': False, 'first_run_at': first['run_at']},
        'checks': chk, 'check_status_count': status_count, 'events': ev, 'criteria_consistency': criteria_check,
        'event_counts': {'observed': sum(1 for e in ev if e['evidence_status'] == 'observed'), 'derived': sum(1 for e in ev if e['evidence_status'] == 'derived'),
                         'actual_guarantee_performance_site_level': 0, 'actual_guarantee_performance_company_level_observed': 0,
                         'actual_guarantee_performance_company_level_derived': 1,
                         'site_level_performance_accuracy': 'not_measured'},
        'holdout_derived_inputs': {'daewoo_jy5': dw_jy5, 'jy5_tranche_b_plus_c_kcw': jy5_bc},
        'cases': {r['case_id']: r['verdict'] for r in cases},
        'slot_verdict_count': {s: sum(1 for r in cases if r['counts_as_case'] and r['verdict'] == s) for s in ('supported', 'conditional', 'not_supported', 'unavailable')},
        'request_stats': K.request_stats(),
        'exposure_rule': '보증한도·보증금액·책임준공약정금액은 노출액(exposure)으로만 보고하고 차입금(outstanding_amount)에 더하지 않는다.',
    }
    K.write_json(HERE / 'validation_results.json', result)
    print(json.dumps({k: result[k] for k in ('cases', 'slot_verdict_count', 'check_status_count')}, ensure_ascii=False))
    print('dev', result['dev_spec']['ok'], '/', result['dev_spec']['n'], 'generic_dev', result['generic_dev']['parsed_correct'], '/', result['generic_dev']['parsed'],
          'holdout', result['holdout_first_run']['ok'], '/', result['holdout_first_run']['n'], 'misaligned', len(misaligned))


if __name__ == '__main__':
    main()
