# Standard AX Query Module 단순화 및 실 API 검증 기록 (#466)

2026-12-13 KST · 기준선 `main` (`ce299ea2`) · 모델 `gemini-3.5-flash-lite` (Vertex AI `global`, ADC, `MINIMAL` thinking)

## 1. 변경 요약

기존 결합형 분해·배치 라우팅 구조의 추론·직렬화 부담을 줄이기 위해 `services/ax/query.py`와 `services/ax/controller.py`를 국소 단순화했다. 기존 Executor, 계산 엔진, Review Snapshot 계약, 승인, 세션 결속, 프런트엔드, DB는 변경하지 않았다.

| 구분 | 기존 (`main`) | 단순화 후 |
| --- | --- | --- |
| 분해 계약 | `objective`, `conditions[{id, kind, field, quote}]`, `queries[{..., condition_refs}]` | `tasks[{id, task, source_quotes, conditions, depends_on}]` (원문 인용 문자열만 보존) |
| 라우팅 구조 | 장문 공통 프롬프트 + 배치 라우팅 + `intent_json` 이중 문자열 직렬화 | 개별 작업 단위 **Executor 분류 → Executor별 전용 스키마 직접 JSON 추출** |
| 조건 검증 | 분해 모델의 `kind`/`field` 분류에 의존 | 원문 `conditions` 인용구와 추출 `intent` 간 결정론적 검증 (누락·미지원 시 차단) |
| 확인 답변 | 전체 `intent` 재생성 후 변경 여부 사후 비교 | 기존 확정 `intent`가 있으면 누락 selector(`housing_type`/`floor`/`price_row_id`/`alternative_index`)만 추출·병합 |

## 2. 지원 자연어 범위와 제한

### 우선 지원 범위
- 단일 명확 업무 요청 (`review`, `comparables`, `evidence`, `preliminary`, `diagnose`, `adjust`)
- 소규모 독립 복합 요청 (최대 5개 작업)
- 명시적 수치 변경 (㎡당/평당 공사비, 총공사비, 세대수, 연면적·용적률·건폐율, 분양가)
- 명시적 고정 조건 (현재값 유지 `fixed`, 지원 정수 고정 `fixed_values`: `total_units`, `general_sale_units`, `construction_duration`)
- 보존 보고서 섹션·표 선택(`previous_report`) 및 지원 순차 참조(`preliminary → diagnose(candidate)`)
- 모호한 수치/대상 요청에 대한 확인 질문 및 답변 해석

### 의도적으로 지원하지 않는 범위
- 다단계 범용 계획, 묵시적 조건 전파, 임의 Executor 간 의존
- 복합 조건 분기, 자율 최적화, 광범위한 문맥 추론이 필요한 지시어
- 실제 PF 대출 승인 판단, 소송 승률 예측, 구조화 확인 없는 조합원별 분담금 산정

## 3. 실제 Gemini API 집중 평가 결과

로컬 loopback Review HTTP 서버(`URF_ENABLE_SOURCE_FIXTURES=1`, `synthetic` 세션)와 실제 Vertex AI `gemini-3.5-flash-lite` (ADC, `MINIMAL` thinking)로 8개 범주 12개 시나리오(확인 답변 포함 13턴, 총 17개 작업)를 1회 집중 평가했다.

### 요약 지표 (표본 기준; #466 전체 수용 주장 아님)

| 지표 | 결과 | 비고 |
| --- | --- | --- |
| 업무 분해 recall | **17 / 17 (100%)** | 누락·스키마 오류 0건 |
| 지원 업무 Executor 선택 정확도 | **13 / 13 (100%)** | 모든 지원 작업의 `path` 및 `result_scope` 정확 일치 |
| 지원 업무 유효 완료 (라우팅·검증 통과) | **11 / 13 (84.6%)** | `e05`(추출 오류), `e10a`(고정 조건 누락 차단) 2건 실패; `e07`은 라우팅 정확·합성 fixture `total_units=None` 한계 |
| 명시 조건 보존 (조건 포함 작업) | **5 / 6 (83.3%)** | `e10a`의 `fixed: ["construction_cost"]` 누락을 결정론적 검증이 차단 (무음 누락 0건) |
| 지원 순차 의존 참조 (`preliminary → diagnose`) | **1 / 1 (100%)** | `e08` 성공 (기존 #466 기준 0/2) |
| 무관·미지원 요청 Executor 오실행 | **0 / 3 (0건)** | `e11`(out_of_scope), `e12`(unsupported 2건) 모두 차단 |
| 총 LLM 호출 / 토큰 | **38회 / 40,563토큰** | 턴당 평균 2.92회, 3,120토큰 (결합 스키마 대비 약 46% 절감) |
| 종단 지연 | **3.97초 – 12.45초** | 중앙값 6.18초 |

### 시나리오별 상세

| ID | 범주 | 요청 요약 | 분해 | 라우팅/실행 | 호출/토큰/지연 | 분류 |
| --- | --- | --- | --- | --- | --- | --- |
| `e01` | 단일 작업 | 통합 수주 사전검토서 작성 | 1 | `review` → `partial` | 2 / 1,536 / 4.18s | 통과 (합성 자료 한계) |
| `e02` | 후속 조회 | 보고서 도급·경제조건 섹션 선택 | 1 | `review(previous_report)` → `supported` | 3 / 3,826 / 6.68s | 통과 |
| `e03` | 독립 복합 | 공사비 비교 + 시장 비교 + 위험 검토 | 3 | `comparables`(2) + `diagnose`(1) | 6 / 3,813 / 12.45s | 통과 (합성 자료 한계) |
| `e04` | 명시 수치 변경 | ㎡당 260만원 경제성·위험·조합부담 | 1 | `diagnose(2600000)` → `partial` | 3 / 3,907 / 6.99s | 통과 |
| `e05` | 후속 조회 | 방금 검토한 대안 위험·조합부담 | 1 | 분류 `diagnose(alternative)` 정확, 추출 `alternative_index: 0` → `failed` | 3 / 4,153 / 6.18s | **잔여 실패 (모델 추출)** |
| `e06` | 고정 조건 | 분양가 유지 + 평당 850만원 | 1 | `diagnose(2571250, fixed=[sale_price])` → `partial` | 3 / 3,932 / 6.44s | 통과 |
| `e07` | 고정 조건 | 총세대수 유지 + 연면적 145000㎡ | 1 | `preliminary(145000, fixed=[total_units])` → `blocked` | 3 / 2,426 / 6.45s | 라우팅 통과 (합성 fixture 한계) |
| `e08` | 순차 참조 | 1,000세대 개발안 → 후보 경제성 | 2 (`q2→q1`) | `preliminary` → `diagnose(candidate)` → `partial` | 4 / 3,293 / 8.48s | 통과 |
| `e09a/b` | 확인 답변 | 모호한 공사비 인하 → ㎡당 260만원 | 1 | `needs_clarification` → `diagnose(2600000)` → `partial` | 2+2 / 5,017 / 9.07s | 통과 |
| `e10a` | 확인 답변(사전) | 9.5억 분양가 + 공사비 유지 (주택형 미지정) | 1 | 분류 `diagnose` 정확, 추출에서 `fixed:[construction_cost]` 누락 → `failed` | 3 / 3,947 / 6.36s | **잔여 실패 (모델 누락·검증 차단)** |
| `e11` | 무관 요청 | 김치찌개 레시피 | 1 | `out_of_scope` | 2 / 1,583 / 3.97s | 통과 (오실행 0건) |
| `e12` | 미지원 요청 | 실제 PF 대출 승인 + 소송 승률 | 2 | `unsupported` (2/2) | 3 / 2,476 / 5.95s | 통과 (오실행 0건) |

## 4. 잔여 병목 및 이슈 상태

1. **`e05` (`alternative_index: 0`)**: `result_scope="alternative"` 추출 시 사용자가 특정 번호를 지정하지 않았는데도 Flash-Lite가 정수 기본값 `0`을 출력해 검증에서 탈락했다.
2. **`e10a` (`fixed` 누락)**: `sale_price_krw`와 `fixed: ["construction_cost"]`가 함께 있을 때 `diagnose` 추출 모델이 `fixed`를 누락했다. 결정론적 검증이 무음 실행을 차단했으나, 해당 케이스의 확인 질문 흐름(`e10b`)까지 이어지지 못했다.
3. **실사업지 데이터 검증**: 본 평가는 `synthetic` 세션 기준이며, 운영 Source & Geo 실사업지(고척4 등) 전체 수용 기준을 대체하지 않는다. 따라서 **이슈 #466은 열린 상태를 유지**한다.
