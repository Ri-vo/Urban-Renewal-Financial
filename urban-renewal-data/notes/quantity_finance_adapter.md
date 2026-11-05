# C1 문서 기준 QuantityOutputs → DEV1 연결 초안

## 구현·검증 범위

`scripts/quantity_finance_adapter.py`는 C1 노션 문서의 정의와 합성 A/B 기대값을 바탕으로 재구성한 임시 입력 계약을 소비한다. 실제 C1 저장소의 CONTRACT.md나 Python 객체를 열람하지 못했으므로 원본 C1 구현에 직접 연결된 어댑터가 아니다. X1 승인 공유 계약이나 제품 API가 아니다.

C1 근거: https://app.notion.com/p/08bfdcc06fc783a1ac5401ab0aa27052

## 입력 계약 후보

| 필드 | 입력 규칙 |
|---|---|
| contract_version | `dev1_quantity_adapter_proposal_0.1` |
| site_id / plan_id / plan_version | 현재 기대하는 Site·Plan·버전과 타입까지 일치해야 계산. 불일치는 stale |
| source_version / model_version | 입력 스냅샷 및 모형 버전 필수. 상품·공사비의 source_version은 헤더와 동일 |
| currency / area_unit | KRW / m2. 평 또는 다른 통화를 암묵 변환하지 않음 |
| products[].product_type_id | 중복 없는 상품형 ID |
| sale_price_basis | `KRW_per_unit` 또는 `KRW_per_m2` |
| sale_quantity | 호수 기준일 때 비음수 정수 evidence 값 |
| sale_area_m2 / sale_area_definition | 면적 기준일 때 비음수 Decimal 문자열 evidence와 명시적 면적 정의 |
| sale_unit_price_krw | 가격 기준에 맞는 원화 정수 evidence. 호수 가격에 면적을 중복 곱하지 않음 |
| construction.pricing_method | explicit_total 또는 explicit_area_times_rate |
| construction_basis_area_m2 / construction_basis_definition | 면적×단가일 때 계약상 기준면적을 명시. GFA·공급면적을 자동 선택하지 않음 |
| construction.vat_included | VAT 포함 여부를 bool로 명시 |
| financial_scenario.scenario_id / scenario_version | 시나리오 식별 및 버전 필수 |
| timing | 연속 월별 수납/공사비 지급 비율, 그 외 현금흐름 evidence를 명시 |

각 evidence는 `{value, status, source_ref 또는 note}` 형식이다. 관측·파생값은 출처가, 가정값은 설명이 필요하다. 결측값은 null로 남기며 합계를 0원으로 대신 만들지 않는다. 금융·세금·기타수입 등을 자동 추정하지 않는다.

잠재 수입·공사비 총액과 실제 현금수납을 구분한다. `calculate_run`에 명시된 수납/지급 비율을 넣어야 월별 스케줄이 만들어진다. 수납/지급 비율은 각각 합계 1이어야 하며 누적 반올림으로 원 단위 총액을 보존한다.

월별 차입·상환·이자·수수료·기타수입·자본 유입/배분은 모두 명시 입력이다. 빈 수수료를 0원으로 채우지 않는다. 원장 엔진은 자동 조달하지 않으므로 합성 A/B 예제의 음수 현금은 미충당 부족액으로 남는다.

## 재현과 결과

프로젝트 폴더에서:

```cmd
python scripts/validate_quantity_finance.py
python -m unittest discover -s tests
```

`derived/quantity_finance/A.json`, `B.json`에 입력 스냅샷과 계산결과, `validation.json`에 비교 결과를 저장했다. 원화 정수로 대조한다.

| C1 문서 합성 기준 | A | B |
|---|---:|---:|
| 가상 잠재 수입 | 700억원 | 760억원 |
| 가상 직접공사비 | 580억원 | 618억원 |
| 첫 달 잔액 | -220억원 | -233억원 |
| 둘째 달 잔액 | 120억원 | 142억원 |

위 값은 고척4구역 가격·비용·계약이나 사업이익이 아니다. 합성 수납 비율 10%/90%, 지급 비율 50%/50%, 시작 현금·부채 0원 및 기타 흐름 0원 가정이다. C1 문서 기대값을 재구성하여 DEV1 원장에 연결한 결과다.

새 어댑터 테스트 8개 포함 전체 24개 통과. 단위/근거/중복/버전 검사, unknown 전파, 시나리오 버전 불일치 차단, 지하 비용 변화와 매출 분리, 금액 배분 및 변경 후 입력 hash 분리를 확인했다. 실제 UI·API·DB의 Undo/동시성·stale 응답 차단을 구현했다는 뜻은 아니다.

## 다음 통합 Gate

1. C1 저장소 계약과 실제 객체·오류 반환 형식을 열람하고 이 제안 구조의 차이를 대조한다.
2. 같은 원본 C1 QuantityOutputs 객체를 소비하는 연결 테스트를 실행한다. 문서 재구성 Fixture와 구분한다.
3. X1 공유 계약 채택과 DEV2 화면·저장 연동, V1 독립 수치 대조는 각각 별도 검증한다.

이번 코드는 기존 로컬 실험 폴더에만 작성했다. Git 저장소 checkout을 확보하지 못해 Branch·PR·CI·병합은 하지 않았다. 연구·구현 초안만으로 승인 제품 사양을 갱신하지 않았다.
