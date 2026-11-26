"""후보 6곳 × 지표 5개 판정. 판정값은 원문 근거(관측 ID·줄)를 붙여 손으로 적고, 사업지 판정은 r15_criteria.json의 규칙으로 코드가 낸다."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
METRICS = ['LTV', 'LTC', 'DSCR', 'EXIT_SALES_RATE', 'MATURITY_SHORTFALL']
SITE_LABEL = {'supported': '지원', 'conditional': '조건부', 'unsupported': '미지원', 'not_obtained': '미확보'}

SITES = {
    'ESC': {'site_name': '상지카일룸 에스칼라(서울 강남구 논현동 98 일원)', 'borrower': '㈜카일룸도산', 'facility': 'ESC-BR2 브릿지론(Tranche A-1·A-2·A-3·B)',
            'docs': '20261029000433;20260331000251',
            'scope': {'commitment': '69,000백만원(D001, 기표 25.11.19)', 'outstanding': '67,939백만원(2025-12-31, D003)·68,501백만원(2026-06-30, D002)',
                      'collateral': '감정평가 160,030백만원(2026-06-24 제일감정평가법인, 시가참고·담보인정액 아님, D004~D006)',
                      'total_cost': '기존안 총지출 293,547백만원(D007), 변경안 미확정', 'sales': '분양 없음(기존안 총매출 예상 335,857~376,086백만원은 재산정 대상)',
                      'debt_service': '이자 선지급·유보(R10-C2), 원금 만기 일시. 상환 재원은 본PF 전환', 'maturity': '보증표 대출기간 25.11.19~27.11.19'},
            'contract_adjacent': 'EOD 14개(D013, 조기상환조항 전문 L2543: 지급불이행·인출후행조건·진술보장·준수사항·부도·인허가·담보 압류 등, 비율·분양 조건 없음. (2)호가 "제7조 제2항 (3)에 정한 추가 자기자본"을 언급하나 내용 미공시). '
                                 '채권최고액 "대출약정금의150%"(A)·"120%"(B) 원문 문구(L2600~L2605). 자금보충: LTV·DSCR 유지 보충 요구 가능, 대주단 조건 미확정(D012)',
            'metrics': {
                'LTV': ('conditional', '분자·분모 모두 observed(6일 차이), 담보신탁 대상이 감정평가 4필지 전부(L2649, 98-5도 담보신탁·물상보증 편입 L3737)라 범위 일치. 정의는 후보 정의뿐. 원문은 "금융기관별 LTV 심사 결과"라고만 적음(L3705). 기준 (b)의 담보 설정비율 문구(L2600)도 있음', 'D002;D004;D005;D006'),
                'LTC': ('unsupported', '원문이 변경안 사업비·PF 조건 미확정을 명시(L3898, L3705). 기존안 총지출과 변경안 PF 계획은 범위가 다름', 'D007;D008'),
                'DSCR': ('unsupported', '원문이 LTV·DSCR 유지 조건을 "대주단 조건은 미확정"으로 적음(L3880)', 'D012'),
                'EXIT_SALES_RATE': ('unsupported', '변경안 매출·분양가 미확정(L3898), 분양 미개시', 'D007'),
                'MATURITY_SHORTFALL': ('not_obtained', '만기 가용현금 원문 없음. "부족액" 적중은 담보 처분 뒤 회수 절차와 관광기금 조달 부족(L2640~L3701)', 'D013'),
            }},
    'BUBAL': {'site_name': '이천 부발(이천 부발역 에피트, 아미리 737-6)', 'borrower': '㈜빌더스개발원', 'facility': 'BD-PF 본PF(대주 10곳)',
              'docs': '20260408003071;20261116001858;20250114000499',
              'scope': {'commitment': '150,000,000천원(D014)', 'outstanding': '148,510,000(2024-12-31)·136,070,000(2025-12-31)·2026-09-30 미공시(null)',
                        'collateral': '감정평가 없음. 1순위 우선수익권 176,891,000천원(설정금액, 담보가치 아님)', 'total_cost': '총사업비 없음(HL 도급 201,787백만원은 공사비)',
                        'sales': '총분양가액 502,588백만원(D020), 분양률 38.8%(2024-09-30)·56.2%(2025-01-14) 세대기준', 'debt_service': '8.50% 일시상환(원리금 일정 없음)',
                        'maturity': '2028-06-15'},
              'contract_adjacent': 'HL D&I 자금보충 등 의무는 2026 3분기 변경계약으로 책임준공 조건부 채무인수만 남고 면제(L6271). '
                                   '조기상환조항(L2524·L6302): 이자·원금 지급불이행, 부도, 제출서류 허위 등(비율·분양 조건 없음). 우선수익권 130%는 산술 일치뿐(원문 비율 문구 없음)',
              'metrics': {
                  'LTV': ('not_obtained', '감정평가액 원문 없음', 'D019'),
                  'LTC': ('not_obtained', '총사업비 원문 없음', 'D014'),
                  'DSCR': ('not_obtained', '상환 가능 현금흐름·원리금 일정 없음. 분양대금 유입 대리값(K17)은 사업비 지출 전 값', 'D025'),
                  'EXIT_SALES_RATE': ('conditional', '1순위 원금 잔액과 총분양가액이 같은 기준일 observed, 후보 정의(하한)로만 파생', 'D015;D020'),
                  'MATURITY_SHORTFALL': ('not_obtained', '2026-09-30 잔액은 같은 보고서 안에서 L2524 "0"과 L6301 "-"가 상충(보증 면제 분기), 책임준공 표(5)는 합계만 있음 → null. 만기 가용현금 없음', 'D030;D018'),
              }},
    'HAPJ': {'site_name': '마포 합정7구역 복합건물', 'borrower': '㈜디오로디엔씨', 'facility': 'DO-PF 본PF(Tranche A·B, 유동화 SPC 대주)',
             'docs': '20260408001333;20261116001858;20260730800715',
             'scope': {'commitment': 'A 180,000,000 + B 20,000,000천원(D032·D033)', 'outstanding': '200,000,000(2025-12-31)·190,500,000(2026-09-30)',
                       'collateral': '감정평가 없음. 우선수익권 1·2순위 = 약정 130%', 'total_cost': '없음', 'sales': '분양률·총분양가액 없음. 2026-07-30 오피스텔 수분양자 중도금대출 보증 결정(채무 126,000,000천원, S005)으로 분양계약자 존재만 확인',
                       'debt_service': 'A 8.5%·B 9.0%(R10-C2), 원금 일정 없음', 'maturity': '2029-01-15'},
             'contract_adjacent': '책임분양 약정: 입주자모집공고일+1년 분양률 50% 미달 시 HL D&I가 미분양분 분양계약(D043). 우선수익권 설정금액 "대출약정금액의 130%" 원문 문구(D038). '
                                  '책임준공약정금액은 보증표 260,000,000(약정×130%)과 책임준공 표(5) 247,650,000(잔액×130%)이 다름(K21). 조기상환조항(L6295): 대출금·수수료·후순위 대여금 지급불이행, 부도, 진술 허위 등(비율·분양 조건 없음)',
             'metrics': {
                 'LTV': ('conditional', '감정평가액은 없으나 담보 설정비율 원문 문구 "대출약정금액의 130%"(D038)가 있어 기준 (b) 적용. LTV 정의·담보가치는 아님', 'D036;D038'),
                 'LTC': ('not_obtained', '총사업비 원문 없음', 'D032'),
                 'DSCR': ('not_obtained', '현금흐름·원리금 일정 없음', 'D039'),
                 'EXIT_SALES_RATE': ('conditional', '분양률 50% 조건이 있는 실제 약정 조항(시공사 책임분양 발동 조건)은 있으나 대주 Exit 분양률 정의가 아니고 입력(분양가·분양률) 없음', 'D043'),
                 'MATURITY_SHORTFALL': ('not_obtained', '만기 가용현금 없음', 'D042'),
             }},
    'UJ': {'site_name': '울산 우정동 지역주택조합 아파트', 'borrower': '울산우정동지역주택조합', 'facility': 'UJ-PF2 본PF(2025-08~2027-02, HL D&I 연대보증)',
           'docs': '20261116001858;20250114000499;20241114002216;20250825800403;20260730800715',
           'scope': {'commitment': '70,000,000천원(채무보증결정 채무(차입)금액, 2025-08-25, S001)', 'outstanding': '70,000,000(2025-12-31)·56,000,000(2026-09-30)',
                     'collateral': '없음', 'total_cost': '없음', 'sales': '분양률 63%(2024-03-31, holdout 문서)·85.0%(2024-09-30)·87.2%(2025-01-14) 세대기준, 총분양가 없음',
                     'debt_service': '없음', 'maturity': '2027-02-26'},
           'contract_adjacent': '보증한도 = 채무(차입)금액의 120% 한도(원문 문구 S003, K07), 보증금액 = 잔액 × 120%(K06). 자금 용도에 기존대출금 상환 포함(S004). 보증 한도 비율은 담보 설정비율이 아니라 기준 (b)의 LTV 근거로 세지 않음. 조기상환조항(L2525): 대출원리금 지급불이행, 차주·시공사 부도, 인허가 불가·무효 등(비율·분양 조건 없음). 2023-05 본PF(자금보충 120,000,000 한도)와의 관계는 원문에 없음',
           'metrics': {m: ('not_obtained', '조합 차주라 DART 재무제표가 없고 시공사 보증표에는 담보가치·사업비·분양가·원리금 일정이 없다', 'D047') for m in METRICS}},
    'YJ7': {'site_name': '남양주 양지7지구 1·3단지 지역주택조합(양지5와 다른 사업지)', 'borrower': '양지7지구 1단지·3단지 지역주택조합', 'facility': 'YJ7-1-PF 본PF / YJ7-3-MID 중도금 유동화',
            'docs': '20241127900731;20261113001569;20260521900678',
            'scope': {'commitment': '3단지 중도금 유동화 50,000,000천원(D054), 1단지 90,000,000천원(채무보증결정 2026-05-21, S009)', 'outstanding': '1단지 90,000,000천원(2026-09-30, D058)',
                      'collateral': '없음', 'total_cost': '없음', 'sales': '없음', 'debt_service': '없음', 'maturity': '3단지 보증 종료 2026-05-29, 1단지 대출기간 26.05.22~28.05.22'},
            'contract_adjacent': '보증 배수 3단지 130%·1단지 120%(K08·K09·K24, 산술 일치뿐·원문 비율 문구 없음). 1단지도 수시공시는 중도금 유동화 대출(S011), 보증표는 본PF로 상충. 서희 보증표 1단지 행(L6068)의 조기상환 조항 칸은 비어 있고 담보 기술 칸은 "책임준공, 채무인수"',
            'metrics': {m: ('not_obtained', '서희건설 보증표·채무보증 공시에 담보가치·사업비·분양·원리금 일정이 없다. 조합 재무제표 미공시', 'D054;D058') for m in METRICS}},
    'DONGIN': {'site_name': '대구 동인동2가 12번지 일원 시니어레지던스', 'borrower': '에이자기관리부동산투자회사', 'facility': 'DI-LAND 사업부지 담보대출(신협 10곳·플랜업동인)',
               'docs': '20260323000749',
               'scope': {'commitment': '미공시', 'outstanding': '29,000,000(2024-12-31)·28,560,000(2025-12-31) 신협+플랜업 합',
                         'collateral': '감정평가 없음. 우선수익한도 343억원(설정 한도)', 'total_cost': '없음', 'sales': '착공 전, 개발손익 미기표(L1470)',
                         'debt_service': '금리 6.50%·7.50%(R10-C2)', 'maturity': '2026-05-17(연장 이력은 R10-B2)'},
               'contract_adjacent': '우선수익한도 ÷ 잔액 = 120.1%·118.3%(정수 배수 아님, K10)',
               'metrics': {
                   'LTV': ('not_obtained', '사업부지 감정평가액 원문 없음', 'D061'),
                   'LTC': ('not_obtained', '총사업비 원문 없음', 'D059'),
                   'DSCR': ('not_obtained', '상환 가능 현금흐름 없음', 'D059'),
                   'EXIT_SALES_RATE': ('unsupported', '원문이 착공 전·개발손익 미기표를 명시(L1470), 분양수입 입력이 아직 없음', 'D059'),
                   'MATURITY_SHORTFALL': ('not_obtained', '만기 가용현금 없음', 'D062'),
               }},
}


def site_verdict(metric_values):
    order = ['supported', 'conditional', 'unsupported']
    for key in order:
        if key in metric_values:
            return key
    return 'not_obtained'


def build():
    criteria = json.loads((HERE / 'r15_criteria.json').read_text(encoding='utf-8'))
    allowed = set(criteria['metric_verdict'])
    rows = []
    for sid, s in SITES.items():
        mv = {m: s['metrics'][m][0] for m in METRICS}
        assert set(mv.values()) <= allowed
        verdict = site_verdict(set(mv.values()))
        rows.append({'site_id': sid, 'site_name': s['site_name'], 'borrower': s['borrower'], 'facility': s['facility'],
                     **{f'{m.lower()}_verdict': mv[m] for m in METRICS},
                     'site_verdict': verdict, 'site_verdict_ko': SITE_LABEL[verdict],
                     'contract_definition_found': 'none',
                     **{f'scope_{k}': val for k, val in s['scope'].items()},
                     'contract_adjacent_terms': s['contract_adjacent'],
                     'metric_reasons': ' / '.join(f'{m}: {s["metrics"][m][1]} [{s["metrics"][m][2]}]' for m in METRICS),
                     'docs': s['docs'], 'r12_holdout_overlap': 'no'})
    return rows
