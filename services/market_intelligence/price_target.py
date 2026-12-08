"""채택 대상 가격 행 판정: 승인 경로(adoption)와 지도 경로(geographic_adoption)가 함께 쓴다.

두 경로는 채택 근거(승인 기록 / 시장 관측·표본)가 달라도 "Finance의 어느 가격 행을 바꿀 수 있는가"는
같은 업무 규칙이다. 규칙(#299, 최신 정책 결정 코멘트):

- 대상은 `row_id`로 지정된 유일한 가격 행이다.
- 그 행의 `type_id`에 해당하는 일반분양 상품이 유일하다.
- 같은 `type_id`의 모든 가격 행 세대수가 양의 정수이고 합이 상품 세대수와 같다.
  (행이 하나뿐이면 행 세대수 = 상품 세대수 라는 기존 단일 행 계약과 같다.)
- 다른 `type_id` 행은 합에 넣지 않고, 같은 유형의 다른 층 행은 바꾸지 않는다.

채택 방식별 고유 검증(승인 근거·표본·판본·확인 토큰, 지도 관측 등)은 각 경로에 남긴다.
"""


def price_row_target(request, row_id):
    """(가격 행, 상품) 또는 대상 불명확·중복·세대수 불일치면 None."""
    if not isinstance(row_id, str):
        return None
    rows = request['scenario']['price_rows'] or []
    matches = [row for row in rows if row.get('row_id') == row_id]
    if len(matches) != 1:
        return None
    row, = matches
    products = [p for p in request['plan']['products'] or [] if p['type_id'] == row['type_id']]
    floor_units = [r.get('units') for r in rows if r.get('type_id') == row['type_id']]
    if (len(products) != 1 or products[0].get('allocation') != 'general_sale'
            or any(type(units) is not int or units <= 0 for units in floor_units)
            or type(products[0].get('units')) is not int or sum(floor_units) != products[0]['units']):
        return None
    return row, products[0]
