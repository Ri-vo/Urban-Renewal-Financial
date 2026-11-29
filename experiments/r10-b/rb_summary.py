"""R10-B 종합: R10-B1(정상 전환)·R10-B2(지연·연장·재구조화) 산출물만 읽어 15개 슬롯 비교표를 만든다.

원문을 다시 읽거나 네트워크를 쓰지 않는다(결정적). 새 관측값을 만들지 않고, 하위 결과를 슬롯 단위로 합친다.
  py -3.14 -I -X utf8 rb_summary.py
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
B1 = HERE.parent / 'r10-b1'
B2 = HERE.parent / 'r10-b2'

# R10-B 후보표 15개 슬롯 → 판정을 소유한 하위 사례(하나씩). 근거: R10-B·R10-B1·R10-B2 Notion 배정
SLOTS = [
    ('B01', '이천 부발', 'B1', 'B1-01'), ('B02', '마포 합정', 'B1', 'B1-02'), ('B03', '천안 백석5', 'B1', 'B1-03'),
    ('B04', '아산 동산 A3', 'B1', 'B1-04'), ('B05', '대구 동인동2가', 'B2', 'B2-05'), ('B06', '남양주 양지5 2블록', 'B2', 'B2-06'),
    ('B07', '대구 평리4', 'B1', 'B1-05'), ('B08', '상지카일룸 에스칼라', 'B2', 'B2-08'), ('B09', '회현동 삼부빌딩', 'B2', 'B2-09'),
    ('B10', '이태원역 인근 오피스', 'B2', 'B2-10'), ('B11', '서대문구 주상복합 부실사업장', 'B2', 'B2-11'), ('B12', '둔촌주공', 'B2', 'B2-12'),
    ('B13', '강원 주상복합 정상화 사례', 'B2', 'B2-13'), ('B14', '대구 아파트 정상화 사례', 'B2', 'B2-14'),
    ('B15', '경기 아파트 정상화 사례', 'B2', 'B2-15'),
]
OUT_OF_SLOT = [('B1', 'B1-06b', 'R10-B1 배정 "양지7" 3단지(B06 양지5 2블록과 다른 사업지)'),
               ('B1', 'B1-06a', 'R10-B1 양지7 1단지(B1-06b와 같은 후보의 하위 단위)'),
               ('B2', 'B2-TY', 'R10-B2 범위 "태영건설 사업장"(15개 슬롯 밖)')]


def read_csv(path):
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def load():
    b1 = {r['case_id']: r for r in read_csv(B1 / 'case_matrix.csv')}
    b2 = {r['case_id']: r for r in read_csv(B2 / 'case_matrix.csv')}
    v1 = json.loads((B1 / 'validation_results.json').read_text(encoding='utf-8'))
    v2 = json.loads((B2 / 'validation_results.json').read_text(encoding='utf-8'))
    return b1, b2, v1, v2


def primary_class(origin, row):
    """슬롯당 하나의 분류. 판정 기준은 각 하위 작업의 고정본(B1 README, B2 b2_criteria.json)."""
    v = row['verdict']
    if v == 'unavailable':
        return 'unavailable'
    if origin == 'B1':
        return {'supported': 'normal_conversion', 'conditional': 'normal_conversion_conditional',
                'not_supported': 'not_converted_in_window'}[v]
    flags = row['caveat_flags'].split(';') if row['caveat_flags'] else []
    if v == 'supported':
        return 'restructuring_non_bridge' if 'not_bridge_loan' in flags else 'delay_extension_explicit'
    if 'guarantor_level_event' in flags:
        return 'restructuring_guarantor_level'
    return 'delay_extension_derived'


def slot_table(b1, b2):
    rows = []
    for slot, name, origin, case_id in SLOTS:
        r = (b1 if origin == 'B1' else b2)[case_id]
        rows.append({'slot': slot, 'slot_name': name, 'owner_task': f'R10-{origin}', 'case_id': case_id,
                     'verdict': r['verdict'], 'evidence_level': r['evidence_level'], 'primary_class': primary_class(origin, r),
                     'caveat_flags': r['caveat_flags'], 'key_receipts': r['key_receipts'], 'reason': r['reason']})
    return rows


def out_of_slot(b1, b2):
    rows = []
    for origin, case_id, why in OUT_OF_SLOT:
        r = (b1 if origin == 'B1' else b2)[case_id]
        rows.append({'slot': '슬롯 외', 'slot_name': why, 'owner_task': f'R10-{origin}', 'case_id': case_id,
                     'verdict': r['verdict'], 'evidence_level': r['evidence_level'], 'primary_class': primary_class(origin, r),
                     'caveat_flags': r['caveat_flags'], 'key_receipts': r['key_receipts'], 'reason': r['reason']})
    return rows


def counts(slots, extra, v1):
    by = {}
    for r in slots:
        by[r['primary_class']] = by.get(r['primary_class'], 0) + 1
    yj7_3 = next(r for r in extra if r['case_id'] == 'B1-06b')
    normal_slots = by.get('normal_conversion', 0)
    return {
        'denominator': '15개 R10-B 후보 슬롯, 슬롯당 상태 1개(같은 사업지 반복 공시는 사건으로만 셈)',
        'by_primary_class': dict(sorted(by.items())),
        'normal_conversion_in_15_slots': normal_slots,
        'normal_conversion_incl_out_of_slot_fixed_criteria': normal_slots + (yj7_3['verdict'] == 'supported'),
        'normal_conversion_incl_out_of_slot_conservative': normal_slots + (yj7_3['verdict'] == 'supported' and not yj7_3['caveat_flags']),
        'b1_reported': {'fixed': v1['real_case_denominator']['supported_real_conversions'],
                        'conservative': v1['real_case_denominator']['supported_conservative_excluding_caveats']},
        'delay_extension_failure_in_15_slots': {
            'explicit_bridge': by.get('delay_extension_explicit', 0),
            'explicit_non_bridge_restructuring': by.get('restructuring_non_bridge', 0),
            'derived_extension': by.get('delay_extension_derived', 0),
            'not_converted_in_window_derived': by.get('not_converted_in_window', 0),
            'conversion_failed_explicit': 0,
        },
        'unavailable_in_15_slots': by.get('unavailable', 0),
        'real_events_reproduced_sites': sorted(r['case_id'] for r in slots + extra
                                               if r['verdict'] == 'supported'),
        'target_real_reproductions_3_met': len([r for r in slots if r['verdict'] == 'supported']) >= 3,
        'synthetic_cases': 0,
    }


def mb1_rows(v1, b2):
    """MB1 명시 조건(PF 예상일 > 브릿지 만기 → 위험 검토)에 실제 사례를 대 본다."""
    out = []
    for c in v1['ledger_checks']:
        m = c.get('conversion_vs_bridge_maturity')
        if m:
            days = m['days_conversion_minus_maturity']
            out.append({'case_id': c['case_id'], 'bridge_maturity': m['bridge_maturity'], 'pf_date': c['conversion_date'],
                        'pf_date_kind': '실현 전환일(각주, 기표일 아님) — 사후 예시', 'mb1_condition': 'review_risk' if days > 0 else 'no_flag',
                        'outcome': '정상 전환',
                        'note': f'전환일 − 브릿지 만기 = {days}일. MB1 입력(본PF 최초 인출 예상일)이 아니라 사후 실현일로 대 본 예시'
                                + (' (만기 2024-07-12 금요일 → 전환일 07-15 월요일, 주말 차이)' if c['case_id'] == 'B1-02' else '')})
    for cid in ('B2-05', 'B2-06', 'B2-08'):
        r = b2[cid]
        out.append({'case_id': cid, 'bridge_maturity': r['bridge_maturity_latest'] or None, 'pf_date': r['pf_expected_date'] or None,
                    'pf_date_kind': '본PF 목표일(계획값)' if r['pf_expected_date'] else '원문 없음',
                    'mb1_condition': r['mb1_flag'], 'outcome': '본PF 미실행(2026-11-26 기준)', 'note': ''})
    return out


COMMON_RULES = [
    {'rule': '보증표·보증기간은 대출 원장·대출 만기가 아니다', 'normal': 'HL D&I 보증한도는 채권최고액 반영(B1)',
     'delay_failure': '태영 MOU는 보증 종료일만 2026-05-31→2027-05-30으로 바꿈, 둔촌은 보증 종료일만 있음(B2)'},
    {'rule': '정정공시는 정정표 뒤 본문(마지막 블록)이 현행', 'normal': '-', 'delay_failure': '에이리츠 정정표의 정정전 칸에 이전 상환액이 있어 첫 일치를 쓰면 오답(B2 시험)'},
    {'rule': '전환은 각주·본문의 명시 문장으로만, 스냅숏 변화는 조건부·파생', 'normal': '부발·합정 각주 전환문(B1), 양지7 1단지 스냅숏은 조건부',
     'delay_failure': '양지5 만기 칸 이동 3회는 파생 연장(event_date=null)'},
    {'rule': '브릿지→브릿지 리파이낸싱은 전환이 아니다', 'normal': '-', 'delay_failure': '에스칼라 2025-11-19 리파이낸싱(전액 변제·신규 69,000백만원)'},
    {'rule': '원금 보존 검산은 공시 사슬이 연속일 때만', 'normal': 'n=0(거래일 금액 없음, not_measured)',
     'delay_failure': '동인동 자금차입 공시 사슬 5구간 모두 일치, 에스칼라 1구간 일치. 이자·수수료는 not_measured'},
    {'rule': '날짜 상충은 양쪽을 기록하고 고르지 않는다', 'normal': '부발 보증시작일 2024-05-15 vs 전환일 2024-04-15',
     'delay_failure': '동인동 실행일 05-26 vs 05-28, 5차 연장 05-15 vs 05-17; 에스칼라 2025 사업보고서가 리파이낸싱 뒤에도 옛 기간 표기'},
]
COUNTEREXAMPLES = [
    '합정: 각주 전환액 76,800,000천원 ≠ 전환 직전 브릿지 잔액 84,400,000천원(B1)',
    '합정(사후 예시): 실현 전환일이 브릿지 만기보다 3일 늦음(금요일 만기 → 월요일 전환). MB1 입력은 예상 인출일이라 조건 충족 사례로 보지 않으며, 날짜 비교만으로 실패를 예측하면 안 된다는 예시로만 둔다',
    '에스칼라: 대출한도 소진인데 잔액 67,939 → 68,255 → 68,501 → 68,681백만원 증가(원인 미기재)',
    '양지5: 같은 보고서 안 두 표의 대출기간 시작일이 23.04.19와 23.07.19로 다름',
    '서희 holdout: 띄어쓰기(경기도 남양주시)로 고정 규칙이 같은 값의 뒤 행을 집음(값 일치, 위치 불일치 3건)',
]


def support_scope(v1, v2):
    return {
        'b1_field_accuracy': {'n': v1['denominator_expected_fields'], 'value_matches': v1['value_matches'],
                              'kind': '같은 원문으로 정답·규칙 작성(재현), 미열람 공시 전이 not_measured'},
        'b2_dev': v2['dev'] | {'kind': '탐색 열람·규칙 작성에 쓴 공시(재현)'},
        'b2_holdout': v2['holdout'] | {'kind': '규칙 해시 고정 뒤 처음 받은 같은 사업지 공시 6건, 첫 실행(사업지 전이 E5 아님)'},
        'site_level_transfer_E5': 'not_measured',
        'supported_family': ['상장 리츠 자금차입 공시(연장·상환 문장)', '시공사 PF 보증 세부표(잔액·만기·한도)',
                             '타인에 대한 채무보증·채무인수 결정(연장·리파이낸싱·대위변제)', '투자설명서 브릿지 약정 표'],
        'not_supported': ['비상장 PFV·펀드 사업(회현·이태원 등: 사업지 식별 실패)', '이자·수수료 실제 지급액', '대환 자금 배분',
                          '전환 실패의 원문 사실 확인(n=0)'],
    }


def write_csv(path, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def union_csv(name, key_extra='origin_task'):
    rows = []
    for task, folder in (('R10-B1', B1), ('R10-B2', B2)):
        for r in read_csv(folder / name):
            rows.append({key_extra: task, **r})
    cols = []
    for r in rows:
        cols += [k for k in r if k not in cols]
    return [{c: r.get(c, '') for c in cols} for r in rows]


def timeline(v1, v2):
    ev = []
    for c in v1['ledger_checks']:
        if c.get('conversion_date'):
            ev.append({'origin_task': 'R10-B1', 'case_id': c['case_id'], 'type': 'conversion_executed', 'event_date': c['conversion_date'],
                       'amount': c.get('stated_converted_amount'), 'unit': c.get('unit'), 'evidence_status': 'observed'})
    for e in v2['event_ledger']:
        ev.append({'origin_task': 'R10-B2', 'case_id': e['case_id'], 'type': e['type'],
                   'event_date': e.get('event_date') or e.get('planned_date') or e.get('as_of_date'),
                   'amount': e.get('repaid_krw') or e.get('amount_krw') or e.get('amount_after_krw') or e.get('value'),
                   'unit': 'KRW' if (e.get('repaid_krw') or e.get('amount_krw') or e.get('amount_after_krw')) else '',
                   'evidence_status': e['evidence_status']})
    return sorted(ev, key=lambda x: (x['case_id'], str(x['event_date'])))


def main():
    b1, b2, v1, v2 = load()
    slots, extra = slot_table(b1, b2), out_of_slot(b1, b2)
    write_csv(HERE / 'case_matrix.csv', slots + extra)
    write_csv(HERE / 'expected_values.csv', union_csv('expected_values.csv'))
    write_csv(HERE / 'source_manifest.csv', union_csv('source_manifest.csv'))
    write_csv(HERE / 'coverage_gap.csv', union_csv('coverage_gap.csv') + [
        {'origin_task': 'R10-B', 'case_id': 'ALL', 'item': 'conversion_failed', 'status': 'not_measured',
         'reason': '15개 슬롯 어디에서도 원문이 본PF 무산·기한이익상실·경공매를 사실로 명시한 사례를 확보하지 못함(실제 n=0)',
         'next_source': 'R12 H11(별도 신규 PF 전환 실패 사례), 저축은행·증권사 PF 정상화 공시'},
        {'origin_task': 'R10-B', 'case_id': 'ALL', 'item': 'site_level_transfer_E5', 'status': 'not_measured',
         'reason': 'B2 holdout은 같은 사업지의 미열람 공시라 사업지 전이가 아님', 'next_source': 'R12 holdout 담당(규칙 작성자와 분리)'}])
    obs = {'schema': 'r10-b-observations-1', 'note': '하위 작업 관측값을 그대로 합침(새 값 없음)',
           'R10-B1': json.loads((B1 / 'observations.json').read_text(encoding='utf-8'))['observations'],
           'R10-B2': json.loads((B2 / 'observations.json').read_text(encoding='utf-8'))['observations']}
    (HERE / 'observations.json').write_text(json.dumps(obs, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    result = {
        'schema': 'r10-b-summary-1',
        'counts': counts(slots, extra, v1),
        'mb1_link': mb1_rows(v1, b2),
        'common_rules': COMMON_RULES,
        'counterexamples': COUNTEREXAMPLES,
        'support_scope': support_scope(v1, v2),
        'ledger_summary': {'R10-B1': {c['case_id']: c.get('refinancing_conservation', {}).get('status') for c in v1['ledger_checks']},
                           'R10-B2': v2['ledger_checks']['summary']},
        'timeline': timeline(v1, v2),
    }
    (HERE / 'validation_results.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(result['counts'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
