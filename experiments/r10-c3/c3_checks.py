"""C3 독립 검산과 사건 목록. 입력은 spec 추출값(v: exp_id → 값)과 원문 줄뿐이다. 정답표를 읽지 않는다.

status: match(같은 양의 문서 간·표 간 일치, 또는 원문이 적은 비율로 맞음) / derived_match(비율을 역산해 맞음, 원문에 비율 없음)
        / mismatch / conflict(원문끼리 맞지 않고 원인 미기재) / not_measured.
"""


def _chk(cid, case, what, computed, observed, inputs, status=None, tol=0, note=''):
    diff = None if computed is None or observed is None else observed - computed
    if status is None:
        status = 'match' if diff is not None and abs(diff) <= tol else 'mismatch'
    return {'check_id': cid, 'case_id': case, 'what': what, 'computed': computed, 'observed': observed, 'diff': diff,
            'tolerance': tol, 'inputs': inputs, 'status': status, 'note': note}


def ratio_ok(num, den, r_num, r_den):
    return num * r_den == den * r_num


def checks(v, jy5_bc_kcw=None, dw_jy5_prior=None):
    c = []
    # ---- C03 양지7 3단지 (서희건설) ----
    c.append(_chk('K01', 'C3-C03', '수시공시 보증금액 = 차입금액 × 130%', v['E002'] * 13 // 10, v['E003'], 'E002,E003',
                  status='derived_match' if ratio_ok(v['E003'], v['E002'], 13, 10) else 'mismatch', note='130%는 역산 비율(원문에 비율 없음).'))
    for cid, g, b, d in [('K02', 'E008', 'E009', '2024-12-31'), ('K03', 'E013', 'E014', '2025-06-30'), ('K04', 'E015', 'E016', '2025-12-31')]:
        c.append(_chk(cid, 'C3-C03', f'{d} 보증금액 = 차입금 기말 × 130%', v[b] * 13 // 10, v[g], f'{b},{g}',
                      status='derived_match' if ratio_ok(v[g], v[b], 13, 10) else 'mismatch', note='세 기준일 모두 같은 비율이면 일관(역산).'))
    c.append(_chk('K05', 'C3-C03', '지급보증 표(천원) = PF 보증 표(백만원) × 1,000 (2024-12-31 같은 보증)', v['E008'] * 1000, v['E012'], 'E008,E012'))
    c.append(_chk('K06', 'C3-C03', '수시공시 보증금액(원) = 2024-12-31 PF 표 보증금액(백만원) × 10^6', v['E008'] * 10 ** 6, v['E003'], 'E003,E008'))
    c.append(_chk('K07', 'C3-C03', '2026-06-30 보증 잔액 = 2025-12-31 보증금액 + 증감 = 0', 0, v['E015'] + v['E018'], 'E015,E018',
                  note='보증금액 0은 스냅숏 결과(소멸 사건은 derived, event_date=null).'))
    ok = all(v[g] <= v['E007'] for g in ('E008', 'E013', 'E015'))
    c.append(_chk('K08', 'C3-C03', '보증금액 ≤ 보증한도(세 기준일)', 1, int(ok), 'E007,E008,E013,E015',
                  status='inequality_ok' if ok else 'mismatch', note='부등식 점검(같은 양의 일치가 아님). 일치 건수에 넣지 않는다.'))
    # ---- C04 이천 부발 (HL D&I) ----
    c.append(_chk('K10', 'C3-C04', 'HL D&I 2025-12-31 실행금액 = 차주 감사보고서 프로젝트대출 당기말', v['E034'], v['E038'], 'E034,E038'))
    c.append(_chk('K11', 'C3-C04', 'HL D&I 2024-12-31 보증금액(=실행) = 차주 감사보고서 프로젝트대출 전기말', v['E031'], v['E039'], 'E031,E039',
                  status='mismatch' if v['E031'] != v['E039'] else 'match', note='차이는 원문에 설명 없음(원인 추정 안 함).'))
    c.append(_chk('K12', 'C3-C04', '2025-12-31 보증금액 = 실행금액(부담률 1.0)', v['E034'], v['E033'], 'E033,E034'))
    ratios = [(v['E028'], v['E027']), (v['E030'], v['E029']), (v['E032'], v['E031']), (v['E035'], v['E033'])]
    c.append(_chk('K13', 'C3-C04', '책임준공약정금액 ÷ 보증금액 비율이 기준일마다 같은가', None, None,
                  'E027~E035', status='conflict',
                  note='비율 ' + ', '.join(f'{a / b:.4f}' for a, b in ratios) + ' (2024-06·2024-09·2024-12·2025-12). 원문에 산식 없음.'))
    ok = all(v[g] <= v['E026'] for g in ('E027', 'E029', 'E031', 'E033'))
    c.append(_chk('K14', 'C3-C04', '보증금액 ≤ 보증한도 150,000,000(네 기준일)', 1, int(ok), 'E026,E027,E029,E031,E033',
                  status='inequality_ok' if ok else 'mismatch', note='부등식 점검. 일치 건수에 넣지 않는다.'))
    # ---- C06 마포 합정 (HL D&I, C2 슬롯의 보증 차원) ----
    c.append(_chk('K15', 'C3-C06', '책임준공약정금액 = 보증한도 × 130%', v['E044'] * 13 // 10, v['E046'], 'E044,E046',
                  status='derived_match' if ratio_ok(v['E046'], v['E044'], 13, 10) else 'mismatch', note='130%는 역산 비율.'))
    c.append(_chk('K16', 'C3-C06', '보증금액(약정내역 표) = 실행금액(PF 표)', v['E045'], v['E043'], 'E043,E045'))
    # ---- C15 태영건설 (송정역·회사 단위) ----
    c.append(_chk('K17', 'C3-C15', '송정역 보증한도 = 보증금액 × 120%', v['E056'] * 12 // 10, v['E055'], 'E055,E056',
                  status='derived_match' if ratio_ok(v['E055'], v['E056'], 12, 10) else 'mismatch', note='120%는 역산 비율.'))
    c.append(_chk('K18', 'C3-C15', '2024 정정공시 보증금액(원) = 2026-09-30 PF 표 보증금액(백만원) × 10^6', v['E056'] * 10 ** 6, v['E052'], 'E052,E056'))
    c.append(_chk('K19', 'C3-C15', '2024 정정공시 차입금액(원) = 2026-09-30 대출잔액(백만원) × 10^6', v['E057'] * 10 ** 6, v['E051'], 'E051,E057'))
    c.append(_chk('K20', 'C3-C15', '출자전환액 = PF충당부채 차입금전환액 × 50/100 (2026 1~9월)', v['E060'] / 2, v['E061'], 'E060,E061,E065', tol=1,
                  note='금액은 원문(observed). 비현금거래 "PF충당부채의 차입금전환"이 자구계획의 "보증채무 현실화"라는 결속은 원문에 없고 50/100 수치 일치로 본 파생 해석이다. 0.5천원 단수.'))
    c.append(_chk('K21', 'C3-C15', '전기 출자전환액 = (PF충당부채 + 기타충당부채 차입금전환액) × 50/100 (2025 1~9월)',
                  (v['E062'] + v['E063']) / 2, v['E064'], 'E062,E063,E064', tol=1,
                  status='derived_match' if abs(v['E064'] - (v['E062'] + v['E063']) / 2) <= 1 else 'mismatch',
                  note='기타충당부채를 포함해야 맞는다(해석). PF충당부채만이면 7,146,810.5.'))
    # ---- C10 자양파이브PFV (대우건설) ----
    if jy5_bc_kcw is not None and dw_jy5_prior is not None:
        c.append(_chk('K22', 'C3-C10', '대우건설 2025-12-31 자양파이브 보증한도·보증금액(백만원) = PFV 감사보고서 Tranch B+C 잔액(천원) ÷ 1,000',
                      jy5_bc_kcw // 1000, dw_jy5_prior['guaranteed'], 'C1 parse_borrowing_tables(L214~L227) B·C 합, holdout 20261113001461 L2297',
                      note='보증 대상 = 중순위 B + 유동화 C(같은 값). 대우건설 표는 holdout 공시(채점 뒤 검산에만 사용).'))
        c.append(_chk('K23', 'C3-C10', '대우건설 구상금 근질권 채권최고액 = 보증금액 × 130%', dw_jy5_prior['guaranteed'] * 1000 * 13 // 10, v['E049'],
                      'holdout L2297, E049', status='derived_match' if v['E049'] * 10 == dw_jy5_prior['guaranteed'] * 1000 * 13 else 'mismatch',
                      note='C1 K24((B+C)×130%)와 같은 양. R10-C 종합에서 1회로 센다.'))
    return c


def events(v, dw_jy5=None):
    """발동·소멸·변경 사건. observed=원문이 사실로 적음, derived=스냅숏 비교."""
    ev = [
        {'event_id': 'EV01', 'case_id': 'C3-C03', 'facility_id': 'YJ7-3-BR', 'type': 'extinction_repaid', 'evidence_status': 'observed',
         'event_date': None, 'period': '2024 회계연도', 'source': '20250321001971.xml#L8665 (E019), #L8611 (E020)',
         'text': '디비금융투자 브릿지 20,000백만원 당기 중 상환 → 보증 24,000백만원 감소'},
        {'event_id': 'EV02', 'case_id': 'C3-C03', 'facility_id': 'YJ7-3-MID', 'type': 'extinction_snapshot', 'evidence_status': 'derived',
         'event_date': None, 'period': '2026-01-01~2026-06-30', 'source': '20260814002224.xml#L8188 (E017·E018)',
         'text': '케이비캐피탈 중도금유동화 대출 10,000 → 0, 보증 13,000 → 0(증감 표). 상환·해제 문장 없음'},
        {'event_id': 'EV03', 'case_id': 'C3-C04', 'facility_id': 'BD-BR', 'type': 'extinction_released', 'evidence_status': 'observed',
         'event_date': None, 'period': '2024-04-01~2024-06-30', 'source': '20240814003883.xml#L1871 (E025)',
         'text': '자금보충 의무: 대출원리금이 전부 상환되어 해제(당반기말 현재). 전환일 2024-04-15는 C4·B1 관측'},
        {'event_id': 'EV04', 'case_id': 'C3-C04', 'facility_id': 'BD-PF', 'type': 'partial_release_amendment', 'evidence_status': 'observed',
         'event_date': None, 'period': '2026-07-01~2026-09-30', 'source': '20261116001858.xml#L2474 (E042), #L2421 (E040·E041)',
         'text': '변경계약으로 책임준공 미이행시 조건부 채무인수를 뺀 모든 의무 면제. 보증금액·한도 0'},
        {'event_id': 'EV05', 'case_id': 'C3-C15', 'facility_id': 'TY-CO', 'type': 'guarantee_realized_company_level_candidate', 'evidence_status': 'derived',
         'event_date': None, 'period': '2026-01-01~2026-09-30', 'source': '20261116001348.xml#L3927·L3926 (E060·E061), #L4002 (E065)',
         'text': 'PF충당부채의 차입금전환 202,138,225천원과 출자전환 101,069,112천원(비현금거래, 금액 observed). 이것이 보증채무 현실화라는 문장은 없고(자구계획 문단은 "수행 예정") 50/100 수치 일치로 본 결속이라 derived. 사업장별 금액 없음'},
        {'event_id': 'EV06', 'case_id': 'C3-C15', 'facility_id': 'TY-SJ', 'type': 'term_change_standstill', 'evidence_status': 'observed',
         'event_date': '2024-05-30', 'period': None, 'source': '20240530800642.xml#L10·L24 (E053·E054)',
         'text': '기업개선계획 MOU로 보증 종료일 2026-05-31 → 2027-05-30(금융채권 행사 3년 유예)'},
        {'event_id': 'EV07', 'case_id': 'C3-C13(교차)', 'facility_id': 'DC-PF0', 'type': 'subrogation_decided_then_cancelled', 'evidence_status': 'observed',
         'event_date': '2022-08-22', 'period': None, 'source': '20220811800671.xml#L6, 20220822800531.xml#L7 (C4 F059·F060)',
         'text': '둔촌 조합 PF 1,645억원 대위변제 결정(2022-08-11) 뒤 취소(2022-08-22). 이행으로 세지 않음'},
    ]
    if dw_jy5:
        ev.append({'event_id': 'EV08', 'case_id': 'C3-C10', 'facility_id': 'JY5-PF', 'type': 'enhancement_change_snapshot', 'evidence_status': 'derived',
                   'event_date': None, 'period': '2026-01-01~2026-09-30', 'source': 'holdout 20261113001461.xml#L2268~L2278(당기)·L2294~L2304(전기)',
                   'text': f"대우건설 표: 신용보강 {dw_jy5['prior']['enhancement']} → {dw_jy5['current']['enhancement']}, "
                           f"보증금액 {dw_jy5['prior']['guaranteed']} → {dw_jy5['current']['guaranteed']}백만원, 대출잔액 {dw_jy5['prior']['balance']} → "
                           f"{dw_jy5['current']['balance']}백만원, 대출기간 {dw_jy5['prior']['loan_period']} → {dw_jy5['current']['loan_period']}. 변경 사유 문장 없음"})
    return ev
