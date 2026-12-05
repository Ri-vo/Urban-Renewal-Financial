# MB1 API 구현 명세

기준은 main `32181364c9703b5e79aa5586bde68369db930f67` 및 `management-p0-1`이다. 아래 명세는 신규 구현 대상이며 기존 HTTP 응답은 [API_CONTRACT.md](API_CONTRACT.md)와 [openapi.json](openapi.json)을 따른다. 범위는 주입된 메모리 Repository와 기존 X1/DEV1이다.

## 조회 경로와 기존 요청 호환성

| 경로 | 계약 |
| --- | --- |
| GET `/{id}/financial-comparison` | 현재 baseline/forecast 판본, 계정별 월별 비교, 금융 지표와 산정 상태 |
| GET 및 POST `/{id}/pf-schedule` | 브릿지 만기, 본PF 첫 예상 인출일, 만기 위험 진단 및 이력 참조 |
| GET `/{id}/registration-decision` | 등록 당시 판단 스냅샷 또는 미지원 상태 |

공통 접두사는 `/api/management/projects`다. 새 조회 경로를 사용해 기존 프로젝트 목록과 상세 응답을 바꾸지 않고, 구형 등록·실적·전망·위험 요청을 계속 수락한다. 기본 오류 본문은 기존 `{"error":"code"}`이고 저장소 미설정 503, 미등록 사업 404, 미지원 메서드 405와 Allow를 유지한다.

## 기준계획·실적·최신 전망

비교 응답은 `project_id`, `baseline_version`, `forecast_version`, `rows`, `finance`를 갖는다. 각 행은 `month`, `account`, `unit: "KRW"`, `baseline`, `actual`, `forecast`, `delta`를 갖는다. 기준계획과 전망은 기존 snapshot 안의 선택적 `monthly_ledger`를 사용한다. 각 월·계정에 정수 원화 값과 비교 범위 및 원천을 명시한다. 기존 `POST /actuals`는 `values` 스키마를 보존하며 선택적 `comparison_basis`를 월별 계정 코드로 받는다.

`monthly_ledger`는 `[{month, account, value, comparison_basis}]` 배열이며
`value`는 JSON 안전 정수다. 월은 `YYYY-MM`이고 계정은 비어 있지 않은
대소문자 구분 코드다. 실적의 선택 입력은 `comparison_basis: { [account]: basis }`이며
함께 보낸 `values`의 계정만 사용할 수 있다. 비교 근거의 문자열은 비어 있을 수
없고 `unit` 값은 `KRW`다. 조회는 기존 actual의 증거 참조도 전달한다.

세 값의 공통 비교 근거는 `scope_id`, `unit`, `source_version`, `snapshot_id`다. 원천은 사업 등록 원천과 일치해야 한다. 사업 ID와 baseline/forecast 판본은 서버 레코드에서 읽고 월·계정 키가 동일한 행끼리만 연결한다. 실적은 저장 시점의 `baseline_version`을 기록하고 이후 전망 개정에도 동일 기준판본과 원천이면 비교할 수 있다. 구형 레코드는 값이 있으면 보존하며 명시적 비교 근거가 없으면 차이를 산출하지 않는다. 월·계정의 합집합을 정렬해 반환하며 중복 또는 잘못된 월·계정·단위는 명시적 원장 입력에서 거부한다.

값은 `{status, value, reason}` 형식이며 원천이 제공되는 경우 `comparison_basis`를 함께 반환한다. `confirmed`의 0은 숫자 0과 `reason:null`로 반환한다. `missing`, `not_calculated`, `unsupported`, `stale`에는 `value:null`과 사유 코드가 필수다. 예시는 `actual_not_entered`, `comparison_basis_missing`, `comparison_basis_mismatch`, `baseline_version_mismatch`, `actuals_not_in_finance_model`이다. `delta`는 `actual_minus_baseline`과 `forecast_minus_baseline`을 각각 계산한다. 실적을 DEV1 입력에 자동 합산하지 않는다.

## 금융 지표

`finance`는 `baseline`, `current`, `project_profit_delta`, `actuals_integration`, `unsupported`를 갖는다. 각 계산의 `binding`에는 `project_id`, `baseline_version`, `forecast_version`, DEV1 모델, 입력 해시, 계산 ID가 포함된다. 현재 계산은 두 판본과 저장된 전망 입력에 일치하는 최신 저장 결과다. 기준 계산은 현재 기준판본에 해당하고 해당 기준 snapshot의 `finance_input`과 동일한 저장 X1 결과만 사용한다. 등록 스냅샷의 X1 결과 역시 현재 기준판본과 입력이 일치할 때 기준으로 사용할 수 있다. 근거가 없으면 미산정이며 조회는 계산을 새로 실행하지 않는다. 과거 관리 계산은 기존 계산 ID와 `?historical=1`을 통해 조회한다.

| 필드 | 산술 정의 |
| --- | --- |
| `project_profit` | DEV1 `economics.project_profit`, 선언된 사업비 범위가 완전할 때만 제공 |
| `project_profit_delta` | 최신 전망 손익 − 기준 손익. 동일 사업·원천·Site/Plan/Scenario·모델·원화·모델 기간과 손익 정의가 일치할 때만 제공 |
| `first_shortfall_month` | `cash_deficit > 0`인 최초 월. 전체 기간에 부족이 없으면 `not_applicable`, null과 `no_shortfall` |
| `first_shortfall_amount` | 첫 부족월의 `cash_deficit`. 전체 기간 계산 완료 및 부족 없음이면 0 |
| `peak_borrowing_balance` | 월말 `closing_debt`의 최댓값(`maximum_month_end_closing_debt`). 화면 명칭 '월말 최대 차입잔액' |
| `peak_debt_before_repayment` | 각 월 `opening_debt + debt_draw`의 최댓값(`maximum_opening_debt_plus_draw_before_repayment`), X1·DEV1 같은 이름 지표와 동일 정의. 화면 명칭 '상환 전 최대 차입잔액'. 같은 달 인출·상환이 있으면 월말 최대보다 클 수 있으며 두 지표를 합치거나 서로 비교하지 않는다. 미계산(`not_calculated`) 투영이라도 저장된 X1 `scoped_metrics.peak_debt_before_repayment`가 정수면 이 셀만 `confirmed`로 그 값을 쓴다(#295). 다른 셀과 투영 `status`·`reason`은 그대로 미계산이다 |
| `periods` | DEV1 월별 수납·지급, 인출·상환·이자, 월말 현금·차입 및 부족액 |

DEV1의 blocked 입력은 기존 사유와 미산정으로 응답한다. 과거 계산의 수치를 현재 값으로 채우지 않는다. PF 한도 초과 부족액, 브릿지·본PF 분리 잔액, 계약 확정 총사업비는 각각 null과 미지원 사유를 갖는다. 실제 대환 자금 배분, 다중 트랜치, 보증 현실화, 실제 대주 승인 역시 미지원이다. 이천 부발의 보증표 제외는 상환 확정 근거가 아니며 양지7의 분류 상충은 연구에서 유지한다.

## PF 일정과 위험 조치

POST는 `expected_version`, `event`, `date`, `reason`을 받는다. `event`는 `bridge_maturity` 또는 `first_pf_expected_draw`이며 날짜는 ISO 일자 또는 명시적 null이다. 한 요청은 지정 이벤트 하나만 변경한다. 익일 이후는 `review_required`, 동일일과 이전은 `condition_not_met`, 누락은 `undetermined`와 누락 사유다. 이 진단은 마일스톤 의존 그래프의 영향과 별도로 반환한다.

실제 날짜 변경은 전망 판본을 올리고 일정 변경 이력 ID를 남긴다. 동일 판본에서 이미 같은 날짜면 버전과 이력을 유지한다. 구버전으로 재시도하면 409와 재조회 경로를 제공한다. 지연 시 해당 프로젝트에 하나의 연계 위험만 생성하며 기존 위험의 담당자·기한·조치·해결 근거를 보존한다. 기록상 조치 상태와 현재 날짜 조건은 독립이며 일정 정상화만으로 위험을 자동 종결하지 않는다. 응답에는 `forecast_version`, `change_id`, `risk_id`, 두 이벤트 날짜, 판정 및 사유를 포함한다. 일정과 위험 연결은 동일 트랜잭션에서 처리하고 조치는 기존 위험 API로 수정한다.

일정 변경은 기존 계산을 stale로 전환한다. 새 일정의 자금 효과를 계산하려면
검증된 금융 입력을 기존 전망 API에 저장한 뒤 현재 판본으로
`POST /{id}/calculations`를 호출한다. 날짜만으로 월별 인출액이나 차입 조건을
추정하지 않는다. 금융 입력이 없으면 비교 API는 `finance_input_missing`으로 응답한다.

## 등록 당시 판단

기존 명시 등록 POST에 선택적 `decision_reference`를 추가한다. `decision`, `note`, `session_id`, `event_version`, `input_hash`를 받고 서버가 해당 Review/X1 세션 판본에서 당시 계산을 해석한다. `input_hash`는 Review/X1 결과의 바인딩 해시이며 기존 관리 계산 해시와 알고리즘이 같다고 가정하지 않는다. 조회한 Site/Plan/Scenario/원천 스냅샷과 입력 해시는 등록 본문의 식별자 및 기준계획 입력과 일치해야 한다. 동일 세션 판본을 다른 등록 사업에서 재사용하거나 사업·판본·해시가 불일치하면 409다. 세션 미존재는 404다. 재시도 시 기존 등록 본문을 먼저 비교해 동일하면 기존 200 응답을 유지한다. 서버 해석 결과가 없는 구형 등록은 계속 성공하며 판단 조회는 `{status:"unsupported",snapshot:null,reason:"registration_decision_not_captured"}`를 반환한다.

신규 등록은 `project_id`, `baseline_version:1`, 등록 시각, 결정 및 메모, Site/Plan/Scenario 식별자, 원천 스냅샷, 입력 해시, 당시 결과 및 계산 판본을 등록과 함께 복사해 보존한다. 읽기 응답은 `status:"captured"`, `snapshot`, `reason:null`이다. 현재 세션, 최신 Run, 이후 계산, sessionStorage는 과거 판단 조회의 원천으로 사용하지 않는다. MF1은 이 GET에서 captured를 확인한 후 링크를 활성화할 수 있다.

MF1 링크 대상은 `GET /api/management/projects/{id}/registration-decision`이다.
판단 스냅샷은 등록과 함께 저장되고 서버 세션이 사라진 뒤에도 관리 저장소의
수명 동안 조회할 수 있다. 금융 비교의 기준 계산이 등록 스냅샷에 근거하면
`binding.kind`는 `registration_decision`이며 해당 ID는 이 판단 조회로 연결한다.

## 검증 대응

### MF1·MF2 소비 예제

아래는 합성 데이터에서 확인할 응답 필드의 발췌다.

| 소비 화면 | 호출 및 응답 예제 |
| --- | --- |
| MF1 등록 및 재진입 | 등록 응답 `{"id":"<project_id>","baseline_version":1}`의 ID로 `#/manage/{id}`에 진입한다. |
| MF1 당시 판단 | `GET /{id}/registration-decision`의 `{"status":"captured","reason":null}`일 때 `snapshot.decision`, `snapshot.note`, `snapshot.result`를 표시한다. 기존 건의 `unsupported`는 비활성 사유로 사용한다. |
| MF2 자금 | `GET /{id}/financial-comparison`에서 `rows[].actual`이 `{"status":"confirmed","value":0,"reason":null}`이면 0원이다. `finance.current.status`가 `stale`이면 현재 지표의 값은 null이고 재계산이 필요하다. |
| MF2 일정·위험 | `GET /{id}/pf-schedule`의 `status:"review_required"` 및 `risk_id`로 기존 위험 상세를 읽는다. 담당자는 `owner`, 기한은 `due_date`, 조치는 `mitigation_action`과 `action_status`를 사용한다. |

MF2 위험 직접 등록은 기존 `POST /{id}/risks`를 그대로 사용한다. 일정에서
생성된 위험은 반환된 ID의 기존 수정 경로로 연결한다. 409에서는 최신 판본을
재조회하고, 404에서는 현재 사업의 참조를 확인한다. 503
`management_storage_unconfigured`는 저장소 미설정 상태다. 미지원 금액은
`null`과 사유로 표시한다.

| 공식 기준 | 검증 |
| --- | --- |
| 비교·금융 산술 | 소형 원장의 수기 결과로 원화 차이·손익·부족월/액·최대 월말 차입·월별 경로 대조 |
| 0·누락·미지원·판본 | 0 보존, 누락/이전 기준/원천 불일치 차단, 입력 미산정, stale 값 분리 |
| PF 날짜 및 조치 | 지연/동일/이전/누락, 다른 일정 보존, 중복 방지, 담당·기한·조치, 일정 이력과 재계산 연계 |
| 등록과 안전성 | 표시용 진입에서 무등록, 등록 재시도, 409, 사업 간 격리, 실패 원자성, 원 판단 불변 |
| 소비자 및 인계 | 실제 메모리 HTTP, OpenAPI 응답 검증, Management/Review/X1/Finance 회귀, MF1/MF2 예제 및 I1 실행 증거 |
