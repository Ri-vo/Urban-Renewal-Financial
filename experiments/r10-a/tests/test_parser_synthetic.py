"""합성 표로 파서 규칙을 시험한다(원문 불필요, 결정적). 값은 모두 가짜다(실증 분모에 넣지 않음)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))

import a_grid  # noqa: E402
import a_parse  # noqa: E402
import doc_text  # noqa: E402


def _doc(body):
    return '<html><body>' + body + '</body></html>'


TRANSPOSED = _doc('''
<p>보증 관련 우발부채, 부동산 PF(대출) 보증 세부 내역에 대한 공시(제목 변형 무관)</p>
<table><tr><td>당분기말</td><td>(단위 : 백만원)</td></tr></table>
<table>
<tr><th>　</th><th colspan="3">정비사업</th></tr>
<tr><th>　</th><th>본PF1</th><th>본PF2</th><th>합계</th></tr>
<tr><te eng="Business area">사업지역</te><te>서울</te><te>부산</te><te></te></tr>
<tr><te eng="Classes of credit enhancements">신용보강 종류</te><te>연대보증</te><te>자금보충</te><te></te></tr>
<tr><te eng="Guarantee limit amount">보증한도</te><te>1,000</te><te>(200)</te><te>800</te></tr>
<tr><te eng="Provision of guarantees">보증금액</te><te>900</te><te>-</te><te>900</te></tr>
<tr><te eng="Debtor">채무자</te><te>가상조합 주식회사</te><te>(주)나상사</te><te></te></tr>
<tr><te eng="Borrowings">대출잔액</te><te>800</te><te>0</te><te>800</te></tr>
<tr><te eng="Loan period">대출기간</te><te>'25.01~'27.06</te><te>24.03~26.12</te><te></te></tr>
<tr><te eng="Securitized securities maturity date">만기일</te><te></te><te>2026.12</te><te></te></tr>
</table>''')


def test_lines_identical_to_b1_on_synthetic():
    for markup in (TRANSPOSED, ROW_TWO_HEADER, ROW_EXTRA_CELL, BORROWINGS):
        assert a_grid.parse(markup)['lines'] == doc_text.to_lines(markup)


def test_transposed_detected_without_title_and_total_column_excluded():
    out = a_parse.parse_document(a_grid.parse(TRANSPOSED), as_of='2026-09-30')
    recs = out['records']
    assert [r['values']['borrower'] for r in recs] == ['가상조합 주식회사', '(주)나상사']
    a, b = recs
    assert a['unit'] == '백만원' and a['period'] == 'current'
    assert a['values']['guarantee_limit'] == 1000 and b['values']['guarantee_limit'] == -200  # 괄호 음수
    assert b['values']['guaranteed_amount'] is None  # '-'는 0 아님
    assert b['values']['loan_balance'] == 0  # 0 은 0
    assert a['values']['abs_maturity'] is None and b['values']['abs_maturity'] == '2026.12'
    assert a['total_check'] == 'ok'  # 합계 열: 보증금액 900+null=900, 잔액 800+0=800
    assert a['auto_use'] and b['auto_use']
    assert a_parse.match_on(a['fields']['borrower'], a['fields']['loan_period']) == "row:가상조합|'25.01~'27.06"


def test_total_mismatch_blocks_table():
    bad = TRANSPOSED.replace('<te>800</te></tr>\n<tr><te eng="Loan period">', '<te>801</te></tr>\n<tr><te eng="Loan period">')
    out = a_parse.parse_document(a_grid.parse(bad), as_of='2026-09-30')
    assert all('total_mismatch' in r['block'] and not r['auto_use'] for r in out['records'])


ROW_TWO_HEADER = _doc('''
<table><tr><td>(단위 : 백만원)</td></tr></table>
<table>
<tr><th rowspan="2">사업지역</th><th rowspan="2">신용보강종류</th><th rowspan="2">보증한도(전체)</th><th rowspan="2">보증금액</th>
<th colspan="2">채무자</th><th colspan="2">대출잔액</th><th rowspan="2">대출기간</th></tr>
<tr><th>채무자명</th><th>특수관계자</th><th>2026.09.30</th><th>2025.12.31</th></tr>
<tr><td rowspan="2">서울시</td><td>연대보증</td><td>500</td><td>400</td><td>가나조합</td><td>X</td><td>300</td><td>250</td><td>25.01~27.01</td></tr>
<tr><td>자금보충</td><td>100</td><td>100</td><td>다라조합</td><td>X</td><td>90</td><td>-</td><td>26.01~28.01</td></tr>
<tr><td colspan="2">조기상환조항</td><td colspan="7">신용등급 하락 시 조기상환</td></tr>
<tr><td>합계</td><td></td><td>600</td><td>500</td><td></td><td></td><td>390</td><td>250</td><td></td></tr>
</table>''')


def test_two_row_header_uses_grid_positions_not_right_alignment():
    """대우 II장 형태: '채무자|채무자명·특수관계자', '대출잔액|날짜'. C3 에서는 한 칸 밀림(fail-open)이었다."""
    out = a_parse.parse_document(a_grid.parse(ROW_TWO_HEADER), as_of='2026-09-30')
    recs = out['records']
    assert [r['values']['borrower'] for r in recs] == ['가나조합', '다라조합']
    assert recs[0]['values']['loan_balance'] == 300 and recs[0]['values']['loan_balance_prior'] == 250
    assert recs[1]['values']['region'] == '서울시'  # ROWSPAN 으로 채움
    assert recs[1]['values']['loan_balance_prior'] is None
    assert all(r['auto_use'] for r in recs)
    assert any(u['reason'] == 'note_row' for u in out['unparsed'])  # 전폭 주석 행은 레코드가 아니다
    assert recs[0]['total_check'] == 'ok'


ROW_EXTRA_CELL = _doc('''
<table><tr><td>(단위 : 천원)</td></tr></table>
<table>
<tr><th>사업지역</th><th>보증한도</th><th>보증금액</th><th>채무자</th><th>대출잔액</th><th>대출기간</th></tr>
<tr><td>서울</td><td>1,000</td><td>900</td><td>가조합</td><td>800</td><td>25.01~27.01</td></tr>
<tr><td>부산</td><td>2,000</td><td>1,800</td><td>나조합</td><td>X</td><td>1,500</td><td>25.02~27.02</td></tr>
</table>''')


def test_cells_beyond_header_fail_closed():
    """handoff ②: 데이터 행 칸이 머리글보다 많으면 오른쪽 맞춤으로 밀어 넣지 않고 차단한다."""
    out = a_parse.parse_document(a_grid.parse(ROW_EXTRA_CELL), as_of='2026-09-30')
    a, b = out['records']
    assert a['auto_use'] and a['values']['loan_balance'] == 800
    assert not b['auto_use'] and 'cells_beyond_header' in b['block']


def test_unit_missing_blocks():
    markup = ROW_EXTRA_CELL.replace('(단위 : 천원)', '참고')
    out = a_parse.parse_document(a_grid.parse(markup), as_of='2026-09-30')
    assert all('unit_missing_or_unknown' in r['block'] for r in out['records'])


def test_r12_names_filtered_from_records():
    markup = ROW_EXTRA_CELL.replace('가조합', '용두동3구역조합')
    out = a_parse.parse_document(a_grid.parse(markup), as_of='2026-09-30')
    assert out['r12_filtered'] == 1
    assert all('용두' not in r['values']['borrower'] for r in out['records'])


BORROWINGS = _doc('''
<p>(단위 : 원)</p>
<table>
<tr><th>PF차입금</th><th>차입처</th><th>연이자율</th><th>당기말</th><th>전기말</th></tr>
<tr><td rowspan="2">Tranch A</td><td>가은행</td><td>8.0%</td><td>1,000</td><td>-</td></tr>
<tr><td>나캐피탈(주)</td><td>7.5~8.0%</td><td>500</td><td>400</td></tr>
<tr><td>PF차입금(Tranche B)</td><td>다저축은행</td><td>9.0%</td><td>(100)</td><td>0</td></tr>
<tr><td>합 계</td><td></td><td></td><td>1,400</td><td>400</td></tr>
</table>''')


def test_borrowings_lender_by_header_position_and_tranche_in_parentheses():
    """handoff ③(C1 대주 귀속 0/25)과 C2 트랜치 라벨 0/2 반례."""
    out = a_parse.parse_document(a_grid.parse(BORROWINGS), families=('B',))
    recs = out['records']
    assert [r['values']['lender'] for r in recs] == ['가은행', '나캐피탈(주)', '다저축은행']
    assert [r['values']['tranche'] for r in recs] == ['Tranche A', 'Tranche A', 'Tranche B']
    assert recs[0]['values']['outstanding_prior'] is None and recs[2]['values']['outstanding_current'] == -100
    assert recs[1]['values']['interest_rate'] == '7.5'
    assert all(r['auto_use'] for r in recs)


def test_gubun_lender_column_needs_org_names():
    markup = _doc('''<p>(단위 : 원)</p><table>
<tr><th>구 분</th><th>내 역</th><th>연이자율</th><th>당기말</th><th>전기말</th></tr>
<tr><td>일반차입금</td><td>운영자금</td><td>4.6%</td><td>300</td><td>-</td></tr></table>''')
    rec = a_parse.parse_document(a_grid.parse(markup), families=('B',))['records'][0]
    assert not rec['auto_use'] and 'lender_column_not_org_names' in rec['block']


def test_parse_int_and_units():
    assert a_parse.parse_int('(1,234)') == -1234
    assert a_parse.parse_int('-') is None and a_parse.parse_int('') is None
    assert a_parse.amount_krw(5, '백만원') == 5_000_000
    assert a_parse.amount_krw(5, '억 원') is None  # 공백 든 단위는 표준화 전 값이라 모름(파서는 공백을 지워서 넘긴다)
    assert a_parse.amount_krw(5, '억원') == 500_000_000


def test_unit_typo_not_detectable_from_one_table():
    """R15 handoff 3번(K20): 표기 '억 원'이 실제로는 십억원. 표 하나로는 알 수 없어 표기대로 환산한다(감지 불가 기록)."""
    markup = _doc('<p>(단위 : 억 원)</p><table><tr><th>사업지역</th><th>보증한도</th><th>보증금액</th><th>채무자</th>'
                  '<th>대출잔액</th></tr><tr><td>서울</td><td>15</td><td>15</td><td>가조합</td><td>10</td></tr></table>')
    rec = a_parse.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records'][0]
    assert rec['unit'] == '억원' and a_parse.amount_krw(rec['values']['loan_balance'], rec['unit']) == 1_000_000_000


def test_eng_label_disambiguates_maturity():
    """HL D&I 20260317000824: 같은 표의 '유동화증권 만기일'과 '만기일'{Maturity date}은 다른 칸이다."""
    keys = a_parse._maturity_keys(['abs_maturity', 'maturity_generic'])[0]
    assert keys == ['abs_maturity', 'loan_maturity']
    keys, generic = a_parse._maturity_keys(['maturity_generic'])
    assert keys == ['abs_maturity'] and generic


def test_families_for():
    assert a_parse.families_for('감사보고서 (2025.12)') == ('B',)
    assert a_parse.families_for('분기보고서 (2026.09)') == ('A',)
