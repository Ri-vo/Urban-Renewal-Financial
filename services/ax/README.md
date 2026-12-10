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
