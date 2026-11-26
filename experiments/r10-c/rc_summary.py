"""R10-C 종합: C1~C4 산출물 → Family별 통합·Coverage Gap (오프라인, 결정적, 원문 캐시 불필요).

  py -3.14 -I -X utf8 experiments/r10-c/rc_summary.py

- 하위 산출물(r10-c1~c4)은 읽기만 한다. 고치지 않는다.
- Family 판정 셀(EVIDENCE)은 하위 판정·관측값·검산을 가리키는 포인터와 함께 적고, 포인터가 실제로 있는지 대조한다.
- 집계는 슬롯 15개 분모와 facility(대출) 분모를 따로 낸다. 같은 대출을 여러 하위 작업이 보면 1건.
"""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
TASKS = ['r10-c1', 'r10-c2', 'r10-c3', 'r10-c4']
STATUSES = ('supported', 'conditional', 'not_supported', 'unavailable')
FAMILIES = ['F01_multi_tranche', 'F02_prepaid_interest_reserve', 'F03_floating_rate', 'F04_early_redemption_eod',
            'F05_sales_proceeds_link', 'F06_completion_guarantee', 'F07_debt_assumption_guarantee', 'F08_abcp_abstb',
            'F09_shareholder_loan_equity', 'F10_workout_debt_equity_swap']
FAMILY_KO = {'F01_multi_tranche': '복수 트랜치', 'F02_prepaid_interest_reserve': '선취이자/유보', 'F03_floating_rate': '변동금리',
             'F04_early_redemption_eod': '조기상환/기한이익상실', 'F05_sales_proceeds_link': '분양수입 연계', 'F06_completion_guarantee': '책임준공',
             'F07_debt_assumption_guarantee': '채무인수/보증', 'F08_abcp_abstb': 'ABCP/ABSTB', 'F09_shareholder_loan_equity': '주주대여금/자본투입',
             'F10_workout_debt_equity_swap': '워크아웃/출자전환'}

SLOTS = {
    'C01': ('상지카일룸 에스칼라', 'A', ['C1-C01', 'C2-C01']), 'C02': ('남양주 양지7 1단지', 'B', ['C4-C02']),
    'C03': ('남양주 양지7 3단지', 'B', ['C3-C03']), 'C04': ('이천 부발', 'B', ['C2-C04', 'C3-C04', 'C4-C04']),
    'C05': ('울산 우정동', 'A', ['C2-C05', 'C4-C05']), 'C06': ('마포 합정', 'A', ['C2-C06', 'C3-C06']),
    'C07': ('대구 동인동2가', 'A', ['C2-C07']), 'C08': ('구미 정비사업 공시 사례', 'A', ['C3-C08']),
    'C09': ('부산 정비사업 공시 사례', 'A', ['C3-C09']), 'C10': ('자양파이브PFV', 'A', ['C1-C10', 'C3-C10']),
    'C11': ('송산산업단지개발', 'A', ['C1-C11']), 'C12': ('양주역세권개발PFV', 'A', ['C1-C12']),
    'C13': ('둔촌주공', 'C', ['C4-C13']), 'C14': ('서울 주거용 오피스텔 부실 사례', 'C', ['C1-C14', 'C4-C14']),
    'C15': ('태영건설 워크아웃 사업장군', 'A', ['C3-C15', 'C4-C15']),
}
OFF_SLOT = [('C1-C10adj', '자양5구역PFV(C10 인접, 다른 차주)'), ('C2-YJ5', '남양주 양지5지구 2블럭(C2 페이지 배정, R10-C 15슬롯 밖)'),
            ('C3-C06', '마포 합정 보증 차원(C06 슬롯 사업지; C3에서는 슬롯 밖으로 기록, 종합에서는 C06 근거로 씀)')]
ALIAS = {'UJ-PF': 'UJ-PF2'}
COMPANY_LEVEL = {'TY-CO'}

# (slot, family) → (판정, facility, 포인터[(task, kind, id)], 표시, 메모). 적지 않은 셀은 unavailable.
EVIDENCE = {
    ('C01', 'F01_multi_tranche'): ('supported', ['ESC-BR2'], [('r10-c1', 'case', 'C1-C01'), ('r10-c1', 'check', 'K01')], [], 'Tranche A-1·A-2·A-3·B 약정·잔액·금리'),
    ('C01', 'F02_prepaid_interest_reserve'): ('supported', ['ESC-BR2'], [('r10-c2', 'case', 'C2-C01'), ('r10-c2', 'check', 'Q01'), ('r10-c2', 'check', 'Q02')], [], '선지급 6,500·이자유보 1,638백만원'),
    ('C01', 'F03_floating_rate'): ('not_supported', ['ESC-BR2'], [('r10-c2', 'obs', 'F002')], [], '원문이 고정금리라고 적음(반대 사실)'),
    ('C01', 'F07_debt_assumption_guarantee'): ('conditional', ['ESC-BR2'], [('r10-c1', 'case', 'C1-C01')], [], '상지건설 연대보증 이행 순서(A 뒤 B)만, 노출액 검산 없음'),
    ('C01', 'F09_shareholder_loan_equity'): ('supported', ['ESC-BR2'], [('r10-c1', 'case', 'C1-C01'), ('r10-c1', 'obs', 'E008'), ('r10-c1', 'check', 'K02')], [], 'Tranche B 대주 = 최대주주·종속회사(계열 대여), B 약정 합 검산 일치'),
    ('C02', 'F04_early_redemption_eod'): ('conditional', ['YJ7-1-BR'], [('r10-c4', 'obs', 'F009')], [], '조기상환 조항 문구만, 발생 없음'),
    ('C02', 'F05_sales_proceeds_link'): ('conditional', ['YJ7-1-PF'], [('r10-c4', 'obs', 'F011'), ('r10-c4', 'obs', 'F020')], [], '중도금유동화 라벨(분양 중도금 연계), 상환 재원 문장 없음'),
    ('C02', 'F06_completion_guarantee'): ('conditional', ['YJ7-1-PF'], [('r10-c4', 'obs', 'F018')], ['정답표 밖 칸'], 'PF 표 같은 행에 책임준공약정금액·"책임준공, 채무인수"(F018 행 L3230)'),
    ('C02', 'F07_debt_assumption_guarantee'): ('conditional', ['YJ7-1-BR', 'YJ7-1-PF'], [('r10-c4', 'check', 'L03'), ('r10-c4', 'check', 'L01')], [], '보증 노출액 표 간 일치, 비율 역산'),
    ('C02', 'F08_abcp_abstb'): ('supported', ['YJ7-1-BR'], [('r10-c4', 'case', 'C4-C02'), ('r10-c4', 'check', 'L05')], [], 'ABSTB 브릿지, 차환은 derived'),
    ('C03', 'F05_sales_proceeds_link'): ('conditional', ['YJ7-3-MID'], [('r10-c3', 'obs', 'E006')], [], '"중도금 유동화 대출" 라벨'),
    ('C03', 'F06_completion_guarantee'): ('conditional', ['YJ7-3-MID'], [('r10-c3', 'obs', 'E011')], [], '책임준공약정금액 65,000, 조건 문구 없음'),
    ('C03', 'F07_debt_assumption_guarantee'): ('conditional', ['YJ7-3-MID', 'YJ7-3-BR'], [('r10-c3', 'case', 'C3-C03'), ('r10-c3', 'check', 'K05')], [], ''),
    ('C04', 'F04_early_redemption_eod'): ('conditional', ['BD-PF'], [('r10-c3', 'obs', 'E036')], [], '조기상환 조항(발동 사유) 문구만'),
    ('C04', 'F06_completion_guarantee'): ('supported', ['BD-PF'], [('r10-c3', 'case', 'C3-C04'), ('r10-c3', 'obs', 'E037'), ('r10-c3', 'check', 'K10')], [], '조건부 채무인수 소멸 조건(48개월 내 사용승인+상환), 2026 3분기 변경계약'),
    ('C04', 'F07_debt_assumption_guarantee'): ('supported', ['BD-BR', 'BD-PF'], [('r10-c3', 'case', 'C3-C04'), ('r10-c3', 'check', 'K10')], [], ''),
    ('C04', 'F08_abcp_abstb'): ('supported', ['BD-BR'], [('r10-c4', 'case', 'C4-C04'), ('r10-c4', 'check', 'L07'), ('r10-c4', 'check', 'L08')], [], '이천아미제일차 ABSTB → 2024-04-15 본PF 전환(실행 observed)'),
    ('C04', 'F09_shareholder_loan_equity'): ('conditional', ['BD-SHL'], [('r10-c2', 'obs', 'B010')], [], '특수관계자 차입 4.6%(관계·금액만)'),
    ('C05', 'F04_early_redemption_eod'): ('conditional', ['UJ-PF2'], [('r10-c4', 'case', 'C4-C05')], ['정답표 밖 칸'], '조기상환 조항 문구만(PF 표 L2525)'),
    ('C05', 'F06_completion_guarantee'): ('conditional', ['UJ-PF2'], [('r10-c4', 'case', 'C4-C05')], ['정답표 밖 칸'], '책임준공 미이행시 조건부 채무인수 문구(HL D&I 2026.09 L2474)'),
    ('C05', 'F07_debt_assumption_guarantee'): ('conditional', ['UJ-PF1', 'UJ-PF2'], [('r10-c4', 'check', 'L09'), ('r10-c4', 'check', 'L10'), ('r10-c4', 'check', 'L12')], [], '원문 120% 비율 일치, 옛·새 약정 동일성 상충'),
    ('C05', 'F08_abcp_abstb'): ('not_supported', ['UJ-PF2'], [('r10-c4', 'obs', 'F028'), ('r10-c4', 'obs', 'F039')], [], '대출 유형 PF Loan(반대 사실)'),
    ('C06', 'F01_multi_tranche'): ('supported', ['DO-PF'], [('r10-c2', 'case', 'C2-C06'), ('r10-c2', 'obs', 'H009')], ['holdout 공시 근거'], 'Tranche A 180,000,000·B 20,000,000천원(C2 holdout 원문)'),
    ('C06', 'F04_early_redemption_eod'): ('conditional', ['DO-PF'], [('r10-c3', 'case', 'C3-C06')], ['정답표 밖 칸'], 'HL D&I PF 표 조기상환 조항 문구(L2502)'),
    ('C06', 'F06_completion_guarantee'): ('supported', ['DO-PF'], [('r10-c3', 'case', 'C3-C06'), ('r10-c3', 'obs', 'E047'), ('r10-c3', 'check', 'K16')], [], ''),
    ('C06', 'F07_debt_assumption_guarantee'): ('supported', ['DO-PF'], [('r10-c3', 'case', 'C3-C06'), ('r10-c3', 'check', 'K16')], [], ''),
    ('C06', 'F08_abcp_abstb'): ('conditional', ['DO-PF'], [('r10-c3', 'obs', 'E045')], ['정답표 밖 칸'], 'HL D&I 표 대출 유형 "유동화 증권"(L2502), 대주 SPC(C2). 발행 정보 없음'),
    ('C07', 'F03_floating_rate'): ('conditional', ['DI-DGB'], [('r10-c2', 'obs', 'G009'), ('r10-c2', 'obs', 'G005')], [], '대구은행 금리 4.93→5.28→5.69·5.84%, 고정·변동 표기 없음'),
    ('C10', 'F01_multi_tranche'): ('supported', ['JY5-PF'], [('r10-c1', 'case', 'C1-C10'), ('r10-c1', 'check', 'K20')], [], ''),
    ('C10', 'F07_debt_assumption_guarantee'): ('conditional', ['JY5-PF'], [('r10-c3', 'case', 'C3-C10'), ('r10-c3', 'check', 'K22')], ['holdout 공시 근거'], ''),
    ('C10', 'F08_abcp_abstb'): ('conditional', ['JY5-PF'], [('r10-c1', 'obs', 'E061')], ['holdout 공시 근거'], 'Tranch C 유동화 ABL(자양파이브제사차), 대우건설 표 유형 Loan/ABCP/ABSTB(holdout)'),
    ('C10', 'F09_shareholder_loan_equity'): ('conditional', ['JY5-PF'], [('r10-c1', 'case', 'C1-C10')], [], '주주 연대보증·대우건설 종류주식(equity), 금액 검산 없음'),
    ('C11', 'F07_debt_assumption_guarantee'): ('conditional', ['SS-LOAN'], [('r10-c1', 'obs', 'E089')], ['holdout 공시 근거'], '대우건설 표(holdout): 채무인수 4,886백만원·대출 17,700백만원'),
    ('C11', 'F08_abcp_abstb'): ('conditional', ['SS-LOAN'], [('r10-c1', 'obs', 'E089')], ['holdout 공시 근거'], '대우건설 표(holdout) 유형 ABCP/ABSTB, 만기일 2026-12-11'),
    ('C12', 'F07_debt_assumption_guarantee'): ('conditional', ['YJ-PF'], [('r10-c1', 'case', 'C1-C12')], ['holdout 공시 근거'], '대우건설 표(holdout): 채무인수 75,000백만원'),
    ('C12', 'F09_shareholder_loan_equity'): ('conditional', ['YJ-PF'], [('r10-c1', 'case', 'C1-C12')], [], '1종·2종 우선주(equity)'),
    ('C13', 'F04_early_redemption_eod'): ('conditional', ['DC-PF0'], [('r10-c4', 'case', 'C4-C13')], [], '대주단 만기연장 불가·상환 통보(만기 사건, 기한이익상실 문구 아님)'),
    ('C13', 'F07_debt_assumption_guarantee'): ('conditional', ['DC-PF0', 'DC-REF1', 'DC-REF2'], [('r10-c4', 'obs', 'F059'), ('r10-c4', 'obs', 'F060')], [], '연대보증·대위변제 결정 뒤 취소(이행 아님)'),
    ('C13', 'F08_abcp_abstb'): ('conditional', ['DC-REF1', 'DC-REF2'], [('r10-c4', 'case', 'C4-C13')], [], 'SPC 채권자, 증권 종류 미기재'),
    ('C15', 'F04_early_redemption_eod'): ('conditional', ['TY-SB'], [('r10-c4', 'obs', 'F065')], [], '성북맨션 브릿지 만기 경과·연장 약정 없음·보증 존속'),
    ('C15', 'F06_completion_guarantee'): ('conditional', ['TY-SJ'], [('r10-c3', 'obs', 'E059')], [], '책임준공약정금액 175,000백만원'),
    ('C15', 'F07_debt_assumption_guarantee'): ('conditional', ['TY-SJ'], [('r10-c3', 'case', 'C3-C15'), ('r10-c3', 'check', 'K18')], [], ''),
    ('C15', 'F08_abcp_abstb'): ('not_supported', ['TY-SJ'], [('r10-c4', 'obs', 'F064')], [], '송정역 대출 유형 Loan'),
    ('C15', 'F10_workout_debt_equity_swap'): ('supported', ['TY-CO'], [('r10-c4', 'case', 'C4-C15'), ('r10-c4', 'check', 'L17'), ('r10-c3', 'check', 'K20')], ['회사 단위'], '상환유예·이자 3%·출자전환·신종자본증권, 출자전환 = 현실화 × 50/100'),
}
UNAVAILABLE_NOTES = {
    ('C02', 'F02_prepaid_interest_reserve'): '서희건설 PF 보증 표 머리글에 금리·수수료 칸이 없다(관측된 부재)',
    ('C02', 'F03_floating_rate'): '서희건설 PF 보증 표에 금리 칸 없음',
    ('C03', 'F02_prepaid_interest_reserve'): '서희건설 PF 보증 표에 금리·수수료 칸 없음',
    ('C03', 'F03_floating_rate'): '서희건설 PF 보증 표에 금리 칸 없음',
    ('C03', 'F08_abcp_abstb'): '"중도금 유동화 대출" 라벨뿐, 대주가 캐피탈사(Loan)이고 증권 발행 원문 없음',
    ('C01', 'F05_sales_proceeds_link'): '차주 지급 순서·분양수입 충당 순서 원문 없음(C1)',
}


def load(task, name):
    return json.loads((EXP / task / name).read_text(encoding='utf-8'))


def load_csv(task, name):
    with open(EXP / task / name, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def child_index():
    idx = {'case': {}, 'check': {}, 'obs': {}}
    for t in TASKS:
        for r in load_csv(t, 'case_matrix.csv'):
            idx['case'][(t, r['case_id'])] = r
        for c in load(t, 'validation_results.json').get('checks', []):
            idx['check'][(t, c['check_id'])] = c
        for o in load(t, 'observations.json')['observations']:
            idx['obs'][(t, o['obs_id'])] = o
    return idx


def matrix():
    cells = []
    for slot in SLOTS:
        for fam in FAMILIES:
            if (slot, fam) in EVIDENCE:
                st, facs, ptrs, flags, note = EVIDENCE[(slot, fam)]
            else:
                st, facs, ptrs, flags, note = 'unavailable', [], [], [], UNAVAILABLE_NOTES.get((slot, fam), '하위 작업 원문에서 해당 구조를 찾지 못함')
            cells.append({'slot': slot, 'family': fam, 'status': st, 'facilities': facs, 'pointers': ptrs, 'flags': flags, 'note': note})
    return cells


def verify_pointers(cells, idx):
    out = []
    for c in cells:
        for task, kind, key in c['pointers']:
            hit = idx[kind].get((task, key))
            out.append({'slot': c['slot'], 'family': c['family'], 'pointer': f'{task}:{kind}:{key}', 'found': hit is not None,
                        'child_status': (hit or {}).get('status') or (hit or {}).get('verdict') or (hit or {}).get('tranche_structure') or (hit or {}).get('evidence_status')})
    return out


def facility_sets():
    """슬롯 사례 case_matrix의 facility_ids 합집합(별칭·회사 단위 처리)과 하위 작업 간 공유 facility."""
    slot_cases = {cid for _, _, cids in SLOTS.values() for cid in cids}
    in_slots, seen_by = set(), {}
    for t in TASKS:
        for r in load_csv(t, 'case_matrix.csv'):
            facs = [ALIAS.get(f.strip(), f.strip()) for f in (r.get('facility_ids') or '').split(';') if f.strip()]
            for f in facs:
                if f in COMPANY_LEVEL:
                    continue
                seen_by.setdefault(f, set()).add(t)
                if r['case_id'] in slot_cases:
                    in_slots.add(f)
    shared = {f: sorted(ts) for f, ts in seen_by.items() if len(ts) > 1}
    return sorted(in_slots), shared


def aggregate(cells):
    agg = {}
    for fam in FAMILIES:
        fc = [c for c in cells if c['family'] == fam]
        agg[fam] = {s: sum(1 for c in fc if c['status'] == s) for s in STATUSES}
        sup = set()
        for c in fc:
            if c['status'] == 'supported':
                sup.update(f for f in c['facilities'] if f not in COMPANY_LEVEL)
        agg[fam]['facility_supported'] = len(sup)
        agg[fam]['facility_supported_ids'] = sorted(sup)
        agg[fam]['slots'] = {s: [c['slot'] for c in fc if c['status'] == s] for s in STATUSES}
    return agg


def compare_expected(agg, extra):
    rows = load_csv('r10-c', 'expected_values.csv')
    res = []
    for r in rows:
        if r['family'] == 'ALL':
            got = extra[r['metric']]
        elif r['denominator'] == 'facility':
            got = agg[r['family']]['facility_supported']
        else:
            got = agg[r['family']][r['metric']]
        res.append({'exp_id': r['exp_id'], 'family': r['family'], 'metric': r['metric'], 'expected': int(r['value']), 'got': got,
                    'status': 'ok' if int(r['value']) == got else 'diff'})
    return res


def evidence_status_mapping():
    """하위 관측값의 evidence_status를 R10-C 공통 enum으로 매핑한다(하위 파일은 고치지 않는다)."""
    out, counts = [], {}
    for t in TASKS:
        for o in load(t, 'observations.json')['observations']:
            st, val = o.get('evidence_status'), o.get('value')
            if st == 'observed_undated':
                mapped, flag = 'observed', 'undated(as_of_date=null, 기준일 있는 값과 섞지 않음)'
            elif st == 'observed' and val is None:
                mapped, flag = 'unknown', 'null_value(원문 빈칸 또는 holdout 미추출)'
            else:
                mapped, flag = st, None
            key = f'{t}:{st}{"+null" if val is None else ""}→{mapped}'
            counts[key] = counts.get(key, 0) + 1
            fac = o.get('facility_id')
            out.append({'task': t, 'obs_id': o['obs_id'], 'case_id': o.get('case_id'), 'facility_id': ALIAS.get(fac, fac),
                        'field': o.get('field'), 'value': val, 'unit': o.get('unit'), 'as_of_date': o.get('as_of_date'),
                        'source_location': o.get('source_location'), 'evidence_status': mapped, 'evidence_status_child': st,
                        'mapping_flag': flag, 'verification_status': o.get('verification_status')})
    return out, counts


def main():
    idx = child_index()
    cells = matrix()
    ptr = verify_pointers(cells, idx)
    agg = aggregate(cells)
    in_slots, shared = facility_sets()
    by_slot = {}
    for c in cells:
        by_slot.setdefault(c['slot'], []).append(c['status'])
    extra = {'slots_with_any_supported': sum(1 for s, v in by_slot.items() if 'supported' in v),
             'slots_all_unavailable': sum(1 for s, v in by_slot.items() if all(x == 'unavailable' for x in v)),
             'distinct_facilities_in_slots': len(in_slots), 'shared_across_tasks': len(shared),
             'escalante_conflicts': sum(1 for k in [('r10-c1', 'K15'), ('r10-c1', 'K16'), ('r10-c2', 'Q10')] if idx['check'][k]['status'] == 'conflict')}
    cmp = compare_expected(agg, extra)
    obs, mapping = evidence_status_mapping()

    # case_matrix: 슬롯 15행 × Family 열
    rows = []
    for slot, (name, grade, cids) in SLOTS.items():
        row = {'slot': slot, 'candidate': name, 'grade': grade, 'child_cases': ';'.join(cids)}
        for c in cells:
            if c['slot'] == slot:
                row[c['family']] = c['status'] + ('(' + ','.join(c['flags']) + ')' if c['flags'] else '')
        row['child_verdicts'] = '; '.join(f"{cid}={(idx['case'].get((t, cid)) or {}).get('verdict') or (idx['case'].get((t, cid)) or {}).get('tranche_structure')}"
                                          for cid in cids for t in TASKS if (t, cid) in idx['case'])
        rows.append(row)
    fields = ['slot', 'candidate', 'grade', 'child_cases'] + FAMILIES + ['child_verdicts']
    with open(HERE / 'case_matrix.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    # 원문 목록 합본
    man = []
    for t in TASKS:
        for r in load_csv(t, 'source_manifest.csv'):
            man.append({'task': t, 'kind': r.get('kind'), 'rcept_no': r.get('rcept_no'), 'corp_name': r.get('corp_name'), 'report_nm': r.get('report_nm'),
                        'public_url': r.get('public_url'), 'api_url_sanitized': r.get('api_url_sanitized'), 'retrieved_at_utc': r.get('retrieved_at_utc'),
                        'sha256': r.get('sha256'), 'cache': r.get('cache') or r.get('raw_folder') or r.get('access_status')})
    with open(HERE / 'source_manifest.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(man[0].keys()))
        w.writeheader()
        w.writerows(man)
    distinct_docs = sorted({m['rcept_no'] for m in man if m['rcept_no']})

    gaps = coverage_gap(cells)
    with open(HERE / 'coverage_gap.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(gaps[0].keys()))
        w.writeheader()
        w.writerows(gaps)

    (HERE / 'observations.json').write_text(json.dumps({
        'schema': 'r10-c-observations-1',
        'note': '하위 C1~C4 관측값 합본. evidence_status는 공통 enum으로 매핑(evidence_status_child에 원래 값). facility_id 별칭(UJ-PF→UJ-PF2) 적용. 같은 대출이 여러 하위 작업에 있으면 행은 그대로 두고 집계에서만 1건으로 센다.',
        'observations': obs}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    child = {t: load(t, 'validation_results.json') for t in TASKS}
    g1, g2 = child['r10-c1']['generic_parser'], child['r10-c2']['generic_rules']
    accuracy = {
        'r10-c1': {'dev_spec': f"{child['r10-c1']['dev_spec']['match']}/{child['r10-c1']['dev_spec']['n']}", 'generic_dev': f"{g1['dev']['match']}/{g1['dev']['n']}",
                   'holdout_first_run': f"{g1['holdout']['match']}/{g1['holdout']['n']}", 'holdout_filer': '양주역세권개발PFV(20260401000309)'},
        'r10-c2': {'dev_spec': f"{child['r10-c2']['dev_spec']['match']}/{child['r10-c2']['dev_spec']['n']}", 'generic_dev': f"{g2['dev']['match']}/{g2['dev']['n']}",
                   'holdout_first_run': f"{g2['holdout']['match']}/{g2['holdout']['n']}", 'holdout_filer': '디오로디엔씨(20260408001333)'},
        'r10-c3': {'dev_spec': f"{child['r10-c3']['dev_spec']['ok']}/{child['r10-c3']['dev_spec']['n']}",
                   'generic_dev': f"{child['r10-c3']['generic_dev']['parsed_correct']}/{child['r10-c3']['generic_dev']['parsed']}(표준 표 밖 {child['r10-c3']['generic_dev']['not_parsed']} 미파싱)",
                   'holdout_first_run': f"{child['r10-c3']['holdout_first_run']['ok']}/{child['r10-c3']['holdout_first_run']['n']}", 'holdout_filer': '대우건설(20261113001461)'},
        'r10-c4': {'dev_spec': f"{child['r10-c4']['dev_spec']['ok']}/{child['r10-c4']['dev_spec']['n']}",
                   'generic_dev': f"{child['r10-c4']['generic_dev']['parsed_correct']}/{child['r10-c4']['generic_dev']['parsed']}(표준 표 밖 {child['r10-c4']['generic_dev']['not_parsed']} 미파싱)",
                   'holdout_first_run': f"{child['r10-c4']['holdout_first_run']['ok']}/{child['r10-c4']['holdout_first_run']['n']}", 'holdout_filer': '코오롱글로벌(20261117000120)'},
        'pooled_holdout_first_run': None,
        'note': 'dev spec은 같은 원문으로 만든 재현이라 정확도 주장이 아니다. holdout은 각 작업이 미사용 회사 공시 1건에 고정 규칙을 1회 돌린 결과이고, 작업마다 규칙·필드가 달라 단순 합산은 참고용이다.',
    }
    hs = [(g1['holdout']['match'], g1['holdout']['n']), (g2['holdout']['match'], g2['holdout']['n']),
          (child['r10-c3']['holdout_first_run']['ok'], child['r10-c3']['holdout_first_run']['n']),
          (child['r10-c4']['holdout_first_run']['ok'], child['r10-c4']['holdout_first_run']['n'])]
    accuracy['pooled_holdout_first_run'] = f"{sum(a for a, _ in hs)}/{sum(b for _, b in hs)}"
    result = {
        'schema': 'r10-c-validation-1',
        'denominators': {'slot': '15개 배정 슬롯(C01~C15). 슬롯 밖 후보(양지5·자양5구역 등)는 넣지 않는다.',
                         'facility': '슬롯 사례의 대출(facility). 같은 대출을 여러 하위 작업이 보면 1건. 회사 단위(TY-CO)는 facility에서 뺀다.',
                         'synthetic': '합성·가정 계산(C1 RV5 waterfall 가정 회수액, C2 계획 이자)은 실증 분모에 넣지 않는다.'},
        'family_aggregate': agg, 'extra': extra, 'expected_comparison': cmp,
        'expected_ok': sum(1 for r in cmp if r['status'] == 'ok'), 'expected_n': len(cmp),
        'pointer_check': {'n': len(ptr), 'found': sum(1 for p in ptr if p['found']), 'missing': [p for p in ptr if not p['found']]},
        'facilities_in_slots': in_slots, 'facilities_shared_across_tasks': shared,
        'off_slot_candidates': [{'case_id': a, 'what': b} for a, b in OFF_SLOT],
        'yangji_scope': {'decision': 'R10-C 종합은 C02·C03(양지7 1·3단지)을 슬롯 안으로, C2 페이지의 "양지5"는 슬롯 밖 추가 후보로 센다(한 해석).',
                         'basis': 'R10-A 후보표에 A05 남양주 양지5지구·A06 양지7지구 1단지·A07 양지7지구 3단지가 따로 있고, R10-C 15슬롯은 C02 양지7 1단지·C03 양지7 3단지(양지5 없음), R10-B는 B06 양지5 2블록(서희건설 보고서)이다. 이름 오류가 아니라 서로 다른 사업지다.',
                         'yangji5_off_slot': 'C2-YJ5 미확보(금리 칸 없음), R10-B2 B06 조건부(만기 칸 이동 3회).'},
        'escalante_conflicts': [{k: idx['check'][(t, cid)][k] for k in ('check_id', 'case_id', 'what', 'status', 'note')} | {'task': t}
                                for t, cid in [('r10-c1', 'K15'), ('r10-c1', 'K16'), ('r10-c2', 'Q10')]],
        'evidence_status_mapping': mapping,
        'child_accuracy': accuracy,
        'source_documents': {'manifest_rows': len(man), 'distinct_rcept_no': len(distinct_docs)},
        'r12_overlap': {'h01_h10': 'C01~C15 사업지(논현·양지7·부발·우정동·합정·동인동·자양·송산·양주역세권·둔촌·송정역 등)는 H01~H10(평택 고덕 A-63BL·왕숙2 A-1BL·시흥 거모 A-6BL·안성 당왕 6-2BL·대전 삼성6·용두동3·정비창전면 제1·능곡2·인천 구월3·신길우성2차·우창)과 겹치지 않는다. C3·C4 일반 규칙의 R12 이름 필터로 걸러낸 행 0.',
                        'h12': 'H12(별도 신규 복수 트랜치 사례)는 이번에 트랜치 근거로 쓴 에스칼라(ESC-BR2)·자양파이브(JY5-PF)·자양5구역(JY5G-PF)·마포 합정(DO-PF)과 다른 곳이어야 한다.'},
    }
    (HERE / 'validation_results.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('expected', result['expected_ok'], '/', result['expected_n'], 'pointers', result['pointer_check']['found'], '/', result['pointer_check']['n'])
    for r in cmp:
        if r['status'] != 'ok':
            print('DIFF', r)
    for p in result['pointer_check']['missing']:
        print('MISSING', p)
    return result


def coverage_gap(cells):
    gaps = []
    for fam in FAMILIES:
        fc = [c for c in cells if c['family'] == fam]
        sup = [c['slot'] for c in fc if c['status'] == 'supported']
        gaps.append({'scope': 'family', 'key': fam, 'family_ko': FAMILY_KO[fam],
                     'status': 'supported_some' if sup else ('conditional_only' if any(c['status'] == 'conditional' for c in fc) else 'gap'),
                     'supported_slots': ';'.join(sup), 'conditional_slots': ';'.join(c['slot'] for c in fc if c['status'] == 'conditional'),
                     'reason': FAMILY_GAP[fam]})
    for slot in ('C08', 'C09', 'C14'):
        gaps.append({'scope': 'slot', 'key': slot, 'family_ko': '', 'status': 'unidentified', 'supported_slots': '', 'conditional_slots': '',
                     'reason': f'{SLOTS[slot][0]}: 후보표에 사업지·차주·접수번호가 없어 식별 불가(DART 요청 0)'})
    return gaps


FAMILY_GAP = {
    'F01_multi_tranche': '지원 3슬롯(4대출 중 1곳은 holdout 원문). 트랜치 라벨 일반 규칙 전이는 C2 holdout 0/2. 차주 지급 순서(waterfall)는 원문 없음',
    'F02_prepaid_interest_reserve': '에스칼라 1곳뿐. 다른 사업지는 이자유보·선취 원문 없음(시공사 보증표에 금리·수수료 칸 없음)',
    'F03_floating_rate': '변동금리 산식(기준금리+가산) 원문 0. 동인동 금리 변경 관측만. 일수 관행 원문 없음(act/365 가정)',
    'F04_early_redemption_eod': '조항 문구 6곳, 실제 조기상환·기한이익상실 발생 0 → 오차율 not_measured',
    'F05_sales_proceeds_link': '분양수입 충당 순서·상환 재원 문장 0. 중도금유동화 라벨만(조건부)',
    'F06_completion_guarantee': '지원 2(부발·합정, 모두 HL D&I 공시). 책임준공약정금액 산식 원문 없음(부발 비율 상충)',
    'F07_debt_assumption_guarantee': '실제 이행(대위변제·채무인수 실행) 사업장 단위 0, 회사 단위 1(태영). 둔촌 대위변제는 결정 뒤 취소',
    'F08_abcp_abstb': '증권 회차·발행일·상환 이력은 보증인 공시에 거의 없다. SEIBro 미시도(API 키 신청 필요)',
    'F09_shareholder_loan_equity': '에스칼라 Tranche B 계열 대여만 지원. 나머지는 관계·종류주식 기재뿐',
    'F10_workout_debt_equity_swap': '태영 회사 단위만. 사업장별 출자전환·유예 금액 없음',
}


if __name__ == '__main__':
    r = main()
    sys.exit(0 if r['expected_ok'] == r['expected_n'] and not r['pointer_check']['missing'] else 1)
