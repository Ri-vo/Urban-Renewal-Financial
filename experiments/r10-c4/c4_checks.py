"""C4 독립 검산·차환 사건·중복 제거. 입력은 spec 추출값(v)뿐이다. 정답표를 읽지 않는다.

status 정의는 C3와 같다(match / derived_match / mismatch / conflict / derived / not_measured).
"""
from datetime import date


def _chk(cid, case, what, computed, observed, inputs, status=None, tol=0, note=''):
    diff = None if computed is None or observed is None or isinstance(computed, str) else observed - computed
    if status is None:
        status = 'match' if diff is not None and abs(diff) <= tol else ('match' if computed == observed else 'mismatch')
    return {'check_id': cid, 'case_id': case, 'what': what, 'computed': computed, 'observed': observed, 'diff': diff,
            'tolerance': tol, 'inputs': inputs, 'status': status, 'note': note}


def _d(text):
    """'26.05.22' 또는 '2026-05-22' → date."""
    t = text.strip().replace('-', '.')
    parts = t.split('.')
    y = int(parts[0]) if len(parts[0]) == 4 else 2000 + int(parts[0])
    return date(y, int(parts[1]), int(parts[2]))


def checks(v, c3v):
    c = []
    # ---- C02 양지7 1단지 ----
    c.append(_chk('L01', 'C4-C02', '브릿지(ABSTB) 보증한도 = 차입금 × 120%', v['F003'] * 12 // 10, v['F002'], 'F002,F003',
                  status='derived_match' if v['F002'] * 10 == v['F003'] * 12 else 'mismatch', note='120%는 역산 비율.'))
    c.append(_chk('L02', 'C4-C02', '새 대출(SPC 채권자) 보증 = 대출 × 120%', v['F012'] * 12 // 10, v['F013'], 'F012,F013',
                  status='derived_match' if v['F013'] * 10 == v['F012'] * 12 else 'mismatch', note='120%는 역산 비율.'))
    c.append(_chk('L03', 'C4-C02', '같은 대출의 표 간 보증금액 일치: 지급보증 표(천원) = PF 표(백만원)×1,000 = 채무자-채권자 표×1,000', v['F018'] * 1000, v['F020'],
                  'F013,F018,F020', status='match' if v['F020'] == v['F018'] * 1000 == v['F013'] * 1000 else 'mismatch',
                  note='세 표에 나오는 같은 대출을 facility 1건으로 센다(중복 제거).'))
    m = [v['F005'], v['F007'], v['F008']]
    c.append(_chk('L04', 'C4-C02', '브릿지 유동화증권 만기일이 기준일마다 늦춰짐(연장 횟수)', 2, sum(1 for a, b in zip(m, m[1:]) if b > a), 'F005,F007,F008',
                  status='derived', note='만기 ' + ' → '.join(m) + '. 연장 문구는 없다(스냅숏 비교, event_date=null).'))
    c.append(_chk('L05', 'C4-C02', '2026 상반기 브릿지 감소액 = 2025-12-31 잔액(전액 상환)', -v['F003'], v['F010'], 'F003,F010',
                  note='증감 표 수치. 상환일·자금 원천은 원문에 없다.'))
    gap = (_d(v['F015'].split('-')[0].strip()) - _d(v['F008'])).days
    c.append(_chk('L06', 'C4-C02', '브릿지 만기일과 새 대출 시작일 사이 일수', None, gap, 'F008,F015', status='derived',
                  note='차환 결속은 원문에 없다(derived). 2026-04-29 이사회 안건은 토지담보추가대출 연장(F014).'))
    # ---- C04 이천 부발 ----
    c.append(_chk('L07', 'C4-C04', 'ABSTB 미상환잔액(백만원)×1,000 = 브릿지 대출잔액(천원)', v['F044'] * 1000, v['F046'], 'F044,F046',
                  note='같은 돈(증권-기초대출). facility 1건. SPC-차주 결속은 금액·신용보강 유형·약속어음 수취처로 본 derived.'))
    c.append(_chk('L08', 'C4-C04', '브릿지 만기일 = 본PF 전환일(원문 문장)', '2024-04-15', '20' + v['F047'].replace('.', '-'), 'F047,F048',
                  status='match' if '20' + v['F047'].replace('.', '-') == '2024-04-15' and '2024년 4월 15일' in v['F048'] else 'mismatch'))
    # ---- C05 울산 우정동 ----
    c.append(_chk('L09', 'C4-C05', '수시공시 보증금액 = 차입금액 × 120%(원문 비율)', v['F022'] * 12 // 10, v['F023'], 'F022,F023,F027'))
    c.append(_chk('L10', 'C4-C05', '2026-09-30 보증금액 = 실행금액 × 120%(원문 비율)', v['F038'] * 12 // 10, v['F037'], 'F037,F038,F027'))
    c.append(_chk('L11', 'C4-C05', '2025-12-31 실행금액(천원)×1,000 = 수시공시 차입금액(원)', v['F035'] * 1000, v['F022'], 'F022,F035'))
    c.append(_chk('L12', 'C4-C05', '옛 약정(2023-05-26 시작, 한도 120,000,000)과 새 약정(2025-08-29 시작, 84,000,000)의 동일성', None, None,
                  'F029~F037', status='conflict',
                  note='2025-12-31 행은 시작일 2023-05-26(옛)에 금액 84,000,000(새)을 적고, 2026-09-30 행은 시작일 2025-08-29를 적는다. 차환인지 변경인지 원문에 없다.'))
    c.append(_chk('L13', 'C4-C05', '실행금액 감소(2025-12-31 → 2026-09-30)', None, v['F038'] - v['F035'], 'F035,F038', status='derived',
                  note='일부 상환으로 보이나 상환 문장 없음.'))
    # ---- C13 둔촌주공 ----
    c.append(_chk('L14', 'C4-C13', '1차 리파이낸싱 보증 종료일과 2차 리파이낸싱 결정일 간격(일)', None,
                  (_d('2022-10-27') - _d(v['F052'])).days, 'F052, 20221027800811 이사회결의일', status='derived',
                  note='2차 결정은 1차 종료 1일 전. 2차가 1차를 상환했다는 문장은 없다(derived).'))
    c.append(_chk('L15', 'C4-C13', '2차 차입금액 − 1차 차입금액(원)', None, v['F055'] - v['F051'], 'F051,F055', status='derived',
                  note='증액분 사용처 원문 없음.'))
    c.append(_chk('L16', 'C4-C13', '대위변제 결정 금액과 1차 리파이낸싱 금액 차이(원)', None, v['F051'] - v['F059'], 'F051,F059', status='derived',
                  note='대위변제 결정 1,644.93억원(원리금 기준 여부 미기재)과 리파이낸싱 1,645억원은 다른 양일 수 있어 일치 여부를 판정하지 않는다.'))
    # ---- C15 태영건설 ----
    c.append(_chk('L17', 'C4-C15', '무담보 금융채권 상환유예 만기 = 관리절차 관리기간 종료일', '2027-05-30', c3v.get('E066'), 'F066, C3 E066',
                  status='match' if c3v.get('E066') == '2027-05-30' and '2027년 5월 30일' in v['F066'] else 'mismatch'))
    return c


def refinancing_events(v):
    return [
        {'event_id': 'RF01', 'case_id': 'C4-C02', 'from': 'YJ7-1-BR(ABSTB 브릿지 25,000백만원)', 'to': 'YJ7-1-PF(케이에이치엘제이십오차㈜ 90,000백만원)',
         'kind': 'derived', 'event_date': None, 'evidence': 'F010 브릿지 전액 감소(2026 상반기), F011·F012 SPC 채권자 신규 90,000, F015 대출기간 26.05.22~. 차환 문장 없음'},
        {'event_id': 'RF02', 'case_id': 'C4-C02', 'from': 'YJ7-1-BR', 'to': 'YJ7-1-BR', 'kind': 'extension_derived', 'event_date': None,
         'evidence': 'F005 → F007 → F008 유동화증권 만기 2025-06-05 → 2025-12-05 → 2026-05-04(2회). 연장 문장 없음'},
        {'event_id': 'RF03', 'case_id': 'C4-C04', 'from': 'BD-BR(이천아미제일차 ABSTB 40,000백만원)', 'to': 'BD-PF(본PF)',
         'kind': 'executed_observed', 'event_date': '2024-04-15', 'evidence': 'F048 "전기말 대출잔액 40,000,000천원은 브릿지론 대출잔액으로 2024년 4월 15일 본PF로 전환"'},
        {'event_id': 'RF04', 'case_id': 'C4-C05', 'from': 'UJ-PF1(2023-05-26~, 한도 120,000,000천원)', 'to': 'UJ-PF2(2025-08-29~, 70,000백만원)',
         'kind': 'planned_observed; execution_derived', 'event_date': None,
         'evidence': 'F026 결의 시점 용도 "기존대출금 상환". 2026-09-30 행 시작일이 새 공시 날짜(F036). 옛 대출 상환 문장 없음. L12 상충'},
        {'event_id': 'RF05', 'case_id': 'C4-C13', 'from': '조합 사업비 PF 1,645억원', 'to': 'DC-REF1(스토크제오차, 1,645억원, ~2022-10-28)',
         'kind': 'planned_observed', 'event_date': None, 'evidence': 'F053 "기존 PF대출에 대한 리파이낸싱 건"(보증 결정). 대위변제 결정은 취소(F060)'},
        {'event_id': 'RF06', 'case_id': 'C4-C13', 'from': 'DC-REF1', 'to': 'DC-REF2(오메가트러스트, 1,708억원, ~2023-01-19)',
         'kind': 'planned_observed', 'event_date': None, 'evidence': 'F057 "기존 PF대출에 대한 리파이낸싱 건". 2023-01-19 이후 차환 공시는 조사하지 않음'},
        {'event_id': 'RF07', 'case_id': 'C4-C15', 'from': '태영건설 무담보 금융채권', 'to': '만기 2027-05-30 일률 연장·이자 3% 상한, 출자전환, 신종자본증권 3,349억원',
         'kind': 'restructuring_observed', 'event_date': '2024-06-28(출자전환 납입일), 2024-06-26(신종자본증권 발행)', 'evidence': 'F066·F067·F068'},
    ]


def dedupe(v):
    """facility 단위 중복 제거: 같은 대출이 여러 표·공시에 나온 횟수."""
    return [
        {'facility_id': 'YJ7-1-PF', 'rows': ['20261113001569 L3183(지급보증 표)', 'L3230(PF 표, 같은 공시 L6068 반복)', '20260814002224 L8187(채무자-채권자 표)'],
         'amount_basis': '보증 108,000백만원 / 대출 90,000백만원', 'counted_as': 1},
        {'facility_id': 'BD-BR', 'rows': ['20240516001454 L4198(유동화 신용보강 표, ABSTB 40,000백만원)', 'L1594(PF 보증 표, 대출 40,000,000천원)', 'L1564(채무보증 약정, 자금보충 40,000,000천원)'],
         'amount_basis': '증권 미상환잔액 = 대출잔액 = 보증금액(같은 돈)', 'counted_as': 1,
         'double_count_if_summed_kcw': v['F044'] * 1000 + v['F046']},
        {'facility_id': 'UJ-PF2', 'rows': ['20250825800403(수시공시)', '20260317000824 L3334·L3419', '20261116001858 L2429·L2525'],
         'amount_basis': '대출 70,000 → 56,000백만원, 보증 84,000 → 67,200백만원', 'counted_as': 1},
    ]
