# Minimal AX (#407)

`POST /api/ax/sessions/{session_id}/execute`는 기존 Review API의 인증, 워크스페이스, Origin 및 세션 범위를 사용한다. `/ax`는 #414의 독립 화면 경로로 예약한다.

```json
{"operation_id":"ax-84-coverage","message":"84㎡의 직접공사비를 충당하는 최소 분양가를 찾아줘"}
```

Gemini를 거치지 않고 같은 경로를 실행하려면 `message` 대신 `intent`를 보낸다.

```json
{"operation_id":"ax-84-coverage","intent":{"path":"adjust","housing_type":"84㎡","lower":"500000000","upper":"1500000000","step":"100000000"}}
```

- `housing_type`은 가격행의 유형 코드 또는 전용면적이다. 유형에 여러 가격행이 있으면 정확한 `floor` 값으로 하나를 지정한다. 선택한 행의 분양가 외 조건은 현재 값으로 고정한다.
- 범위는 세대당 원화 정수 문자열 `lower`, `upper`, `step`을 함께 지정한다. 생략하면 기준가의 10%를 내림한 값(최소 1원)을 간격으로 사용하고, 기준가에서 5간격 아래(최소 0원)부터 10간격 위까지 탐색한다. 명시 범위는 P33의 유한 격자 제약을 따른다.
- 응답은 P33 상태, 기준 분양가와 충당률, 평가 격자의 최소 적격 분양가와 충당률, 목표 충족 여부, 탐색 범위, 확인 가능한 누락 사유를 담는다. `target_met: null`은 충족 여부 미확정을 뜻한다.
- `operation`을 기존 `POST /api/x1/sessions/{session_id}/reverse/result`에 보내면 P33 원본 결과를 조회할 수 있다. 사용자가 적용을 승인한 경우에만 `approval`에 `confirmed: true`를 더해 기존 `reverse/apply`에 보낸다. P33이 검증 후 새 대안 세션을 생성한다.
- 서버의 `GEMINI_API_KEY`와 선택적 `AX_GEMINI_MODEL`을 사용한다. 기본 모델은 `gemini-3.5-flash-lite`다. Gemini에는 해석 지시와 사용자 요청문만 전달한다. 요청문에는 자격증명이나 비공개 사업 정보를 넣지 않는다.
- 후속 업무는 `workflow.py`의 `WORKFLOWS`에 실제 구현 함수를 등록하고 해당 입력 검증과 Gemini 허용 경로를 함께 갱신한다.

## 증거 조회 (#408)

구조화 입력으로 현재 세션의 정확한 `catalog_id`와 필요한 필드를 전달한다. 자연어 해석은 기존 `adjust`에만 지원된다.

```json
{"operation_id":"evidence-1","intent":{"path":"evidence","catalog_id":"<현재 세션의 catalog_id>","required_fields":["development_plan","construction_contract","supply_announcements","housing_models"]}}
```

ProjectReview의 `EVIDENCE_FIELDS`와 `supply_announcements`, `housing_models`를 지원한다. 응답은 세션·원천 snapshot 결속, ProjectReview와 지역 근거, 공시 검색 결과, 공고 및 주택형 후보, 상충·비교 불가, 미충족 및 미지원 필드를 포함한다. 기존 공시 검색은 사업명으로 조회하며 결과는 모두 미확인 후보이다. 시장 검색은 현재 활성 또는 기존 고정 Market 판본에서 해당 지역의 최대 5페이지를 읽는다. `count`, `searched_rows`, `truncated` 및 판본을 확인해야 하며 자료 범위 자체도 부분적이다. 공급 후보는 이름과 주소의 기존 매칭 결과이며 주택형 조인은 공고 식별자 기준이다. 후보는 사업지 관계를 확정하거나 누락 필드를 충족시키지 않는다.

세션의 사업지와 요청 사업지가 다르거나 조회 중 세션이 바뀌면 요청을 거절한다. 원천 snapshot이 바뀐 경우 상충 목록에 표시한다. 조회는 세션을 변경하지 않으며 기존 채택 및 승인 계약을 대체하지 않는다. 외부 원천 검색과 신규 수집은 지원하지 않는다.

## 목적별 비교와 초기 검토 (부분 구현)

구조화 입력 `{"path":"comparables","purposes":["construction_cost","construction_duration","development_scale","market"]}` 또는 `{"path":"preliminary","purposes":["construction_cost","public_sale_revenue"]}`를 `intent`로 전달한다. `preliminary`는 `public_sale_revenue` 외에 비교 목적도 받는다. 각 경로는 조회 중 세션 변경을 확인하며, 세션을 수정하거나 후보 적용 기능을 제공하지 않는다.

공사비·기간은 기존 추천기의 근거 등급과 입력을 그대로 반환하고, 시장은 기존 P32 지역 조회와 판본·제한을 반환한다. 최초 공급/재공급 계보가 확인되지 않은 지역 공고는 공급 원형으로 사용하지 않는다. 시장 조회 실패는 공사비·기간 비교를 차단하지 않는다. 규모 표본의 세대수와 연면적 출처의 범위·판본 결속은 아직 확인되지 않아 규모 근거와 세대당 연면적 가정은 `insufficient_data`다.

초기 검토는 복사한 요청에 기존 공식 입력 및 Finance 초기화와 C1/X1 계산을 수행한다. 결과는 항상 부분 검토이며 사용자 승인이나 기존 입력 변경을 뜻하지 않는다. 공급 원형 기반 주택형 배분, 가격행 생성, 세대당 연면적 가정, 법률 검색 #426 연동 및 후보 적용은 아직 구현되지 않았다. 실제 데이터 및 계산 경로의 통합 검증도 별도로 필요하다.
