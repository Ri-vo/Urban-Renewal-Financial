"""R10-C4 원문 → 산출물(오프라인, 결정적). 원문 캐시가 있어야 돈다. C3 추출기·평가기를 그대로 쓴다.

  py -3.14 -I -X utf8 experiments/r10-c4/c4_pipeline.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
C3 = HERE.parent / 'r10-c3'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(C3))
import c3_eval as E  # noqa: E402
import c34_common as K  # noqa: E402
import c4_checks  # noqa: E402
from c3_extract import parse_pf_tables  # noqa: E402
from c3_specs import SPECS as C3_SPECS  # noqa: E402
from c4_specs import BORROWER_HINT, GENERIC_FIELD, SPECS  # noqa: E402

HOLDOUT_SRC = '20261117000120.xml'

CASES = {
    'C4-C02': {'slot': 'R10-C C02', 'site_id': '남양주 양지7지구 1단지 지역주택조합(남양주오남1단지)', 'borrower_id': '양지7지구 1단지 지역주택조합',
               'issuer': 'ABSTB(대리금융기관 디비금융투자, SPC명 미기재) → 케이에이치엘제이십오차㈜', 'loan_type': 'bridge_abstb→mid_payment_securitization',
               'facility_ids': 'YJ7-1-BR;YJ7-1-PF'},
    'C4-C05': {'slot': 'R10-C C05', 'site_id': '울산 중구 우정동 지역주택조합 공동주택(울산 우정에피트)', 'borrower_id': '울산우정동지역주택조합',
               'issuer': '해당 없음(우리은행 신탁업자 명의 키움하모니일반사모투자신탁제1호 대출)', 'loan_type': 'project_pf_loan', 'facility_ids': 'UJ-PF1;UJ-PF2'},
    'C4-C04': {'slot': 'R10-C C04', 'site_id': '경기 이천시 부발읍 아미리 737-6 일원(이천 부발 주상복합)', 'borrower_id': '㈜빌더스개발원',
               'issuer': '이천아미제일차㈜(ABSTB)', 'loan_type': 'bridge_abstb→project_pf', 'facility_ids': 'BD-BR;BD-PF'},
    'C4-C13': {'slot': 'R10-C C13', 'site_id': '서울 강동구 둔촌주공아파트 주택재건축정비사업', 'borrower_id': '둔촌주공아파트 주택재건축정비사업조합',
               'issuer': '스토크제오차(주)·오메가트러스트(주)(SPC 채권자; 증권 종류 미기재)', 'loan_type': 'union_project_pf', 'facility_ids': 'DC-PF0;DC-REF1;DC-REF2'},
    'C4-C15': {'slot': 'R10-C C15', 'site_id': '태영건설 워크아웃(회사 단위) + 서울 송정역 지역주택조합사업', 'borrower_id': '태영건설 / 송정역지역주택조합',
               'issuer': '해당 없음(송정역은 은행 Loan). 회사 단위 신종자본증권 3,349억원', 'loan_type': 'restructuring', 'facility_ids': 'TY-CO;TY-SJ;TY-SB'},
    'C4-C14': {'slot': 'R10-C C14', 'site_id': None, 'borrower_id': None, 'issuer': None, 'loan_type': None, 'facility_ids': ''},
}


def verdicts(chk):
    by = {}
    for c in chk:
        by.setdefault(c['case_id'], []).append(c['status'])
    n = lambda case, st: sum(1 for s in by.get(case, []) if s == st)  # noqa: E731
    rows = []

    def add(case, link, issue, refi, early, dedup, restr, verdict, level, reason, keys):
        m = CASES[case]
        rows.append({'case_id': case, 'slot': m['slot'], 'site_name': m['site_id'], 'borrower': m['borrower_id'], 'issuer_or_spc': m['issuer'],
                     'facility_ids': m['facility_ids'], 'securitization_link': link, 'issuance_maturity': issue, 'refinancing': refi,
                     'early_redemption': early, 'double_count': dedup, 'restructuring': restr, 'verdict': verdict, 'evidence_level': level,
                     'counts_as_case': True, 'checks_match': n(case, 'match'), 'checks_derived_match': n(case, 'derived_match'),
                     'checks_derived': n(case, 'derived'), 'checks_mismatch': n(case, 'mismatch'), 'checks_conflict': n(case, 'conflict'),
                     'key_receipts': keys, 'reason': reason})
    add('C4-C02', 'observed(같은 행: 대출 유형 ABSTB·증권회사·대리금융기관 디비금융투자)', 'abs_maturity observed, 발행일·SPC명 null',
        'derived(브릿지 전액 감소 + SPC 신규 대출, 차환 문장 없음)', 'terms observed(총액인수확약서 미징구시 조기상환), event 없음',
        'facility 1건(지급보증 표·PF 표·채무자-채권자 표 반복)', 'not_observed', 'supported', 'E4',
        '보증인 PF 표의 같은 행이 ABSTB·증권회사·조기상환 조항(대리금융기관 디비금융투자의 유동화증권 총액인수확약서)을 적는다(결속 observed). 같은 대출의 표 간 보증금액 일치(L03), '
        '브릿지 전액 감소(L05). 유동화증권 만기는 2회 늦춰졌고(derived), 2026 상반기에 브릿지가 사라지고 SPC 채권자 대출 90,000이 생겼으나 차환 문장은 없다(derived). '
        '새 대출은 표에 "Loan"으로, 채무자-채권자 표에 "중도금유동화·SPC 채권자"로 적힌다(라벨 차이, 원인 추정 안 함).',
        '20250321001971;20250814003824;20260324000013;20260814002224;20261113001569')
    add('C4-C05', 'not_supported(대출 유형 PF Loan·기타 PF Loan, 채권자 신탁업자 명의 사모펀드)', 'null', 'planned observed("기존대출금 상환"), 실행 derived',
        'terms observed(원리금 미지급·부도·인허가 취소 등), event 없음', 'facility 1건(수시공시·정기보고서 반복)', 'not_observed', 'conditional', 'E3',
        '유동화증권 구조는 원문이 반대 사실(일반 PF Loan)을 보인다. 차환은 결의 시점 용도로만 있고, 옛 약정(2023-05-26)과 새 약정(2025-08-29)의 동일성이 표마다 다르다(L12 상충). '
        '보증 120%는 원문 비율로 두 기준일 모두 맞는다(L09·L10).', '20250825800403;KIND:20250317004677;20260317000824;20261116001858')
    add('C4-C04', 'derived(SPC 표에 차주명 없음; 금액·신용보강 유형·약속어음 수취처로 결속)', 'observed(이천아미제일차 ABSTB, 2023-09-15 발행, 40,000백만원)',
        'executed observed(2024-04-15 본PF 전환 문장)', 'null(조기상환 칸 "-")', 'facility 1건(증권 40,000백만원 = 대출 40,000,000천원)', 'not_observed', 'supported', 'E4',
        '유동화 신용보강 표가 ABSTB 발행일·발행금액·미상환잔액을, PF 보증 표가 같은 금액의 브릿지(유형 "유동화 증권")를, 반기보고서 각주가 2024-04-15 본PF 전환을 적는다. '
        '증권 잔액 = 대출잔액(L07), 만기일 = 전환일(L08). 증권-대출을 더하면 이중합산 80,000,000천원이 된다(1건으로 셈).',
        '20240516001454;20240814003883')
    add('C4-C13', 'derived(채권자가 SPC 이름; 공시 PF 유형은 "기타 PF Loan")', 'null(발행 정보 없음)', 'planned observed ×2(리파이낸싱 보증 결정), 실행 문장 없음',
        'null', 'facility 3건(원 PF·1차·2차)', 'restructuring observed(대위변제 결정 후 취소)', 'conditional', 'E3',
        '대주단의 만기연장 거절로 대위변제를 결정했다가 취소하고, 1,645억원(~2022-10-28)·1,708억원(~2023-01-19) 리파이낸싱 보증을 연달아 결정했다. '
        '2차 결정이 1차 종료 1일 전이다(derived). 독립 일치 검산이 없어 조건부. 대위변제 결정은 이행이 아니다.',
        '20220811800671;20220822800531;20220822800529;20221027800811')
    add('C4-C15', 'not_supported(송정역: 은행 Loan)', '송정역 유동화증권 만기일 2029-04-17 observed(대출 유형 Loan)', 'restructuring(유예·연장) observed',
        'terms: 성북맨션 브릿지 "만기 경과·연장 약정 없음·보증 존속" observed', 'n/a', 'observed(상환유예 2027-05-30·이자 3% 상한·출자전환·신종자본증권)', 'conditional', 'E4',
        '워크아웃 재구조화가 원문 문장·금액으로 있다: 무담보 금융채권 만기 2027-05-30 일률 연장·이자 3% 조정, 출자전환(2024-06-28), 신종자본증권 334,900,000천원. '
        '상환유예 만기 = 관리기간 종료일(L17 일치). 그러나 고정 기준의 지원 조건(유동화 결속 또는 차환 관계 observed)은 충족하지 않는다: 송정역 대출은 유동화가 아니고, '
        '재구조화는 기준상 별도 차원(restructuring)이다 → 조건부. 재구조화 차원 자체는 observed로 남기고 R10-C 워크아웃/출자전환 Family에서 쓴다.',
        '20261116001348;20250217001661;20240530800642')
    add('C4-C14', 'unavailable', 'unavailable', 'unavailable', 'unavailable', 'unavailable', 'unavailable', 'unavailable', 'E0',
        '후보표에 사업지·차주·식별자가 없다(C1도 미확보). DART 요청 0건.', '')
    return rows


def criteria_consistency(cases):
    """고정 기준 문자 그대로: supported ⇔ (유동화 결속 observed 또는 차환 executed observed) 그리고 일치 검산 ≥ 1.
    결의 시점 용도(planned)와 재구조화는 '차환 관계 observed'로 치지 않는다(기준 dimensions.refinancing 정의)."""
    out = []
    for r in cases:
        link_obs = r['securitization_link'].startswith('observed')
        refi_obs = r['refinancing'].startswith('executed observed')
        meets = (link_obs or refi_obs) and int(r['checks_match']) >= 1
        expected = 'unavailable' if r['securitization_link'] == 'unavailable' else ('supported' if meets else 'conditional')
        out.append({'case_id': r['case_id'], 'verdict': r['verdict'], 'literal_criteria': expected, 'consistent': expected == r['verdict']})
    return out


def coverage_gap():
    rows = [
        ('C4-C02', 'security:spc_name_issue_date', 'unknown', '브릿지 ABSTB의 SPC명·발행일·회차가 서희건설 공시에 없다', 'SEIBro 단기사채 발행정보(미시도, 아래 SEIBro 항목)'),
        ('C4-C02', 'refinancing:binding', 'derived', '브릿지 만기 2026-05-04와 새 대출 시작 2026-05-22 사이 18일. 차환 문장 없음', '서희건설 수시공시(2026-05 채무보증결정)'),
        ('C4-C02', 'label_difference', 'recorded', '새 대출이 PF 표에는 "Loan", 채무자-채권자 표에는 "중도금유동화·케이에이치엘제이십오차㈜"', '-'),
        ('C4-C05', 'conflict:facility_identity', 'conflict', 'L12: 2025-12-31 행 시작일 2023-05-26 + 금액 84,000,000, 2026-09-30 행 시작일 2025-08-29', 'HL D&I 2026 반기보고서'),
        ('C4-C04', 'security:spc_borrower_binding', 'derived', '유동화 신용보강 표에 차주명이 없다. 금액·약속어음 수취처(이천아미제일차 주식회사 등)로 결속', 'SEIBro, 증권 발행 공시'),
        ('C4-C13', 'refinancing:after_2023_01_19', 'not_investigated', '2023-01-19 이후 차환·장기 대출 전환 공시는 받지 않았다', '대우건설 2023 수시공시 목록'),
        ('C4-C13', 'security:type', 'unknown', 'SPC 채권자(스토크제오차·오메가트러스트)의 증권 종류(ABSTB·ABCP) 미기재', 'SEIBro'),
        ('C4-C15', 'site_level_restructuring', 'unknown', '사업장별 출자전환·유예 금액 없음(회사 단위)', '태영건설 사업보고서·채권단 자료'),
        ('C4-C14', 'identification', 'unavailable', '서울 주거용 오피스텔 부실 사례 식별자 없음', '보도 → 차주명 → DART'),
        ('ALL', 'seibro', 'not_attempted', 'SEIBro는 WebSquare 동적 화면이고 공개 정적 원문 URL이 없다. 공공데이터포털 예탁원 API는 별도 키 신청(계정 생성)이 필요해 이번에 시도하지 않음', 'SEIBro 단기사채·ABS 발행정보(사람 손: API 키 신청)'),
        ('ALL', 'credit_rating_reports', 'not_attempted', '신평사(kisrating 등) 유동화 평가 보고서는 열지 않음', '한국신용평가·NICE·한기평 유동화 평가서'),
        ('ALL', 'generic_parser_transfer', 'partial', 'holdout(코오롱글로벌) 가로형 표 2개 중 "세부 내역" 제목 표만 읽음(15/15). "정비사업 외 PF보증" 제목 표(5행)는 못 찾음. 세로형 두 줄 머리글 표 2개는 미파싱(fail-closed)', '규칙 수정 후 새 미사용 회사로 재시험'),
    ]
    return [{'case_id': a, 'item': b, 'status': c, 'reason': d, 'next_source': e} for a, b, c, d, e in rows]


def main():
    expected = E.read_expected(HERE / 'expected_values.csv')
    dev = [r for r in expected if not r['row_key']]
    hold = [r for r in expected if r['row_key']]
    spec_res = E.run_specs(dev, SPECS)
    v = {r['exp_id']: r['got'] for r in spec_res if r.get('status') == 'ok'}
    c3_rows = [r for r in E.read_expected(C3 / 'expected_values.csv') if r['exp_id'] == 'E066']
    c3v = {r['exp_id']: r['got'] for r in E.run_specs(c3_rows, C3_SPECS) if r.get('status') == 'ok'}
    generic_dev = E.run_generic_dev(dev, GENERIC_FIELD, BORROWER_HINT)

    h_lines, h_sha, _ = E.lines_of(HOLDOUT_SRC)
    parsed = parse_pf_tables(h_lines)
    hold_res = E.score_holdout(hold, parsed['records'])
    first = json.loads((HERE / 'holdout_first_run.json').read_text(encoding='utf-8'))
    assert first['summary'] == E.summarize(hold_res), 'holdout 재실행이 첫 실행과 다르다'
    found = [r for r in hold_res if r['status'] != 'row_not_found']

    chk = c4_checks.checks(v, c3v)
    refi = c4_checks.refinancing_events(v)
    dd = c4_checks.dedupe(v)
    cases = verdicts(chk)

    obs = []
    for r in spec_res:
        exp = next(x for x in dev if x['exp_id'] == r['exp_id'])
        obs.append(K.observation(CASES[exp['case_id']], exp, r.get('got'), r.get('line')))
    for r in hold:
        res = next(x for x in hold_res if x['exp_id'] == r['exp_id'])
        o = K.observation({'site_id': None, 'borrower_id': r['row_key'].split('|')[0], 'loan_type': None}, r,
                          (int(r['value']) if r['value_type'] == 'int' and r['value'] else (r['value'] or None)), r['line'],
                          verification='manual_holdout_transcription; generic_rule=' + res['status'])
        o['facility_id'] = 'KL-' + r['row_key']
        obs.append(o)
    K.write_json(HERE / 'observations.json', {
        'schema': 'r10-c4-observations-1',
        'note': 'dev는 spec 추출값, holdout은 손으로 옮긴 값(일반 규칙 결과는 verification_status). 증권 발행액과 기초 대출은 같은 facility로 묶었다(dedupe). '
                'evidence_status는 R10-C 공통 enum만 쓴다.',
        'observations': obs})

    srcs = sorted({s for s, _ in SPECS.values()} | {HOLDOUT_SRC})
    man = K.manifest(srcs, {HOLDOUT_SRC: 'holdout(C4 일반 규칙 평가)'}, extra=K.list_rows('holdout 접수번호 등록용 공시목록(C3 manifest와 같은 요청)'))
    K.write_csv(HERE / 'source_manifest.csv', man)
    K.write_csv(HERE / 'case_matrix.csv', cases)
    K.write_csv(HERE / 'coverage_gap.csv', coverage_gap())
    consistency = criteria_consistency(cases)
    sc = {}
    for c in chk:
        sc[c['status']] = sc.get(c['status'], 0) + 1
    gd_parsed = [g for g in generic_dev if g['status'] != 'not_parsed']
    result = {
        'schema': 'r10-c4-validation-1',
        'dev_spec': {**E.summarize(spec_res), 'line_match': sum(1 for r in spec_res if r.get('line_match')),
                     'note': '같은 작업자가 같은 원문으로 정답과 spec을 만든 재현. 정확도 주장이 아니다.', 'diffs': [r for r in spec_res if r['status'] != 'ok']},
        'generic_dev': {'n_expected_fields_in_pf_tables': len(generic_dev), 'parsed': len(gd_parsed),
                        'parsed_correct': sum(1 for g in gd_parsed if g['status'] == 'ok'),
                        'not_parsed': sum(1 for g in generic_dev if g['status'] == 'not_parsed'), 'rows': generic_dev},
        'holdout_first_run': {'source_file': HOLDOUT_SRC, 'source_sha256': h_sha, **E.summarize(hold_res),
                              'rows_registered': len(hold) // 5, 'rows_found': len({r['exp_id'] for r in found}) // 5,
                              'field_accuracy_on_found_rows': E.summarize(found),
                              'by_field': {f: E.summarize([r for r in hold_res if r['field'] == f]) for f in sorted({r['field'] for r in hold_res})},
                              'unparsed': parsed['unparsed'], 'r12_filtered': parsed['r12_filtered'],
                              'miss_reasons': ['정비사업 표(제목 "...세부 내역에 대한 공시")는 읽었다(3행 15/15).',
                                               '기타사업 표의 제목이 "우발부채에 대한 공시, 정비사업 외 PF보증"이라 가로형 규칙이 걸리지 않았다(5행 25필드 row_not_found).',
                                               'II장 세로형 표 2개는 두 줄 머리글이라 미파싱(fail-closed).'],
                              'rule_changed_after_holdout': False, 'first_run_at': first['run_at']},
        'checks': chk, 'check_status_count': sc, 'refinancing_events': refi, 'criteria_consistency': consistency,
        'refinancing_counts': {'executed_observed': sum(1 for e in refi if e['kind'].startswith('executed')),
                               'planned_observed': sum(1 for e in refi if 'planned_observed' in e['kind']),
                               'derived': sum(1 for e in refi if e['kind'] in ('derived', 'extension_derived')),
                               'restructuring_observed': sum(1 for e in refi if e['kind'] == 'restructuring_observed')},
        'dedupe': dd,
        'cases': {r['case_id']: r['verdict'] for r in cases},
        'slot_verdict_count': {s: sum(1 for r in cases if r['verdict'] == s) for s in ('supported', 'conditional', 'not_supported', 'unavailable')},
        'request_stats': K.request_stats(),
    }
    K.write_json(HERE / 'validation_results.json', result)
    print(json.dumps({k: result[k] for k in ('cases', 'slot_verdict_count', 'check_status_count', 'refinancing_counts')}, ensure_ascii=False))
    print('dev', result['dev_spec']['ok'], '/', result['dev_spec']['n'], 'generic_dev', result['generic_dev']['parsed_correct'], '/',
          result['generic_dev']['parsed'], 'holdout', result['holdout_first_run']['ok'], '/', result['holdout_first_run']['n'])


if __name__ == '__main__':
    main()
