"""C2 보충 spec(규칙 고정·holdout 실행 뒤 추가). 고정 규칙(c2_specs.py·c2_extract.py)은 바꾸지 않았다.

검산 설계 중 에이리츠 현금흐름표의 '이자지급(영업)'과 반기 주석의 '당반기에 발생한 차입원가'가 약정 이자 계산과 비교할
실제 지급액이라는 것을 알게 되어 추가했다. 정확도 집계(dev·holdout)에는 넣지 않고 검산 입력으로만 쓴다.
"""
AR25 = '20260323000749.xml'
AH26 = '20260814000770.xml'
AQ26 = '20261120000463.xml'
PAID = r'^이자지급\(영업\) \| \(([\d,]+)\) \| \(([\d,]+)\)'

SUPP_SPECS = {
    'S001': (AH26, {'row': PAID, 'group': 1, 'parse': 'int'}),
    'S002': (AH26, {'row': PAID, 'group': 2, 'parse': 'int'}),
    'S003': (AQ26, {'row': PAID, 'group': 1, 'parse': 'int'}),
    'S004': (AR25, {'row': PAID, 'group': 1, 'parse': 'int'}),
    'S005': (AH26, {'row': r'당반기에 발생한 차입원가 ([\d,]+)천원 전액을 기간비용', 'parse': 'int'}),
}
