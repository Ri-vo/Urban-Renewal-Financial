# Minimal AX 통합 검증 — 2026-12-11 KST

[PR #434](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/434)의 시작 head는 `e292df8d4f13dae64c35dd72b3307209d0228a69`다. 로컬 Review HTTP 서버에 운영 Source & Geo PostgreSQL을 IAP로 연결했고 `source_geo`, `peak_source_geo_reader`, `transaction_read_only=on`을 SQL로 확인했다. 세션 생성과 계산은 로컬 세션 저장소에서 실행했다. 기존 Windows ADC와 Cloud 프로젝트의 글로벌 Gemini Platform에서 `gemini-3.5-flash-lite`를 호출했다.

## 업무별 결과

비교는 같은 세션과 operation ID에서 실행한 구조화 요청과 자연어 요청의 HTTP 상태 및 JSON 전체를 대상으로 했다. `evidence`는 구조화 요청만 실행했다.

| 경로 | 고척4 | 신당10 |
| --- | --- | --- |
| `adjust` | **완료** · 59A, 층 `2`, 하한 5억 원·상한 15억 원·간격 1억 원. HTTP 200 `all_feasible`, 두 응답 전체 일치. 평가 격자 최솟값 5억 원. 이어서 기존 `reverse/result`에서 HTTP 200 및 동일 상태를 받았고 `confirmed=false` 적용은 HTTP 409 `p33_application_not_available`. | **완료(차단 경계)** · 두 요청 모두 HTTP 409 `risk_baseline_not_calculable`. Gemini는 84㎡와 5억~15억 원, 간격 1억 원을 추출했다. |
| `evidence` | **완료** · HTTP 200 `partial`. ProjectReview 객체와 결속 snapshot이 직접 조회와 일치했다. | **완료** · HTTP 200 `partial`. ProjectReview 객체와 결속 snapshot이 직접 조회와 일치했다. |
| `comparables` | **완료** · 공사비 비교, HTTP 200 `supported`, 두 응답 전체 일치. | **완료** · 같은 목적 및 결과 상태, 두 응답 전체 일치. |
| `preliminary` | **완료** · 연면적 170,000㎡ 가정과 개발 규모 목적만 전달. HTTP 200 `supported`, 두 응답 전체 일치. 총 1,000세대 단독 변경은 HTTP 422 `ax_conflicting_development_conditions`. | **완료** · 총 1,000세대 가정과 개발 규모 목적만 전달. HTTP 200 `supported`, 두 응답 전체 일치. |
| `diagnose` | **완료** · HTTP 200 `partial`, 두 응답 전체 일치. | **완료** · HTTP 200 `partial`, 두 응답 전체 일치. |
| `review` | **완료** · HTTP 200 `partial`, 보고서와 snapshot 전체 일치. 현재 경제성 `partial`, 후보 경제성 `not_requested`. | **완료** · HTTP 200 `partial`, 보고서와 snapshot 전체 일치. 현재 및 후보 경제성 `unavailable`을 별도 섹션에 보존했다. |

### 직접 조회와 상태 보존

- `GET /api/review/project-source?site_id=…`로 고척4(`seoul:OA-22856:1081`), 신당10(`seoul:OA-22856:2065`)을 각각 조회했다. 세션의 사업지·원천판본과 `evidence`의 ProjectReview 관측·근거·미확인 필드를 원본 응답 전체와 비교했다. 두 사업지에서 `development_plan`, `construction_contract`를 요청했고 보존 공시 조회는 `available`이었다. 공시 후보의 관계는 기존 `unverified` 계약으로 전달한다.
- `POST /api/review/sessions`와 `POST /api/x1/sessions/{id}/commands`의 `calculate`로 현재 Run을 준비하고 `POST /api/ax/sessions/{id}/execute`로 각 업무를 실행했다. 예비검토의 `requested_conditions`는 각각 연면적 가정·세대수 가정을 보존했다. 통합 보고서의 `current_economics`와 `candidate_economics`는 분리된 표다. 표의 행 존재와 지표 산정 가용성을 구별한다. 두 사업지 모두 검증 전후 `GET /api/x1/sessions/{id}` 응답 전체가 동일했다.
- **완료(장애 대체 경로)** · 보존 고척4 세션에서 로컬 ADC 경로를 일시적으로 존재하지 않는 파일로 지정했다. 자연어 진단은 HTTP 502 `ax_gemini_failed`, 직후 구조화 진단은 HTTP 200이었으며 정상 인증 설정에서의 구조화 응답과 동일했다. 기존 API Key 분기는 모의 전송으로 확인했다.
- **실패 후 수정** · Gemini Platform은 요청 내용에 `role=user`가 없을 때 HTTP 400을 반환했다. 또 실제 모델은 지정 가격 격자의 간격과, 특정 가격행 요청 시 층을 생략했다. 두 필드를 모델 출력에서 필수·nullable로 지정하고 미지정 null은 기존 intent 형태에 맞게 제거한다. 숫자 층의 표기 예를 명시했다. 모델, 1회 생성, 최소 추론, 구조화 HTTP 계약은 유지했다.
- **회귀 확인** · `tests/test_ax_evidence.py`, `tests/test_p33_product.py`, `tests/test_p33_apply_lifecycle.py` 21개 통과.

## 미검증 및 범위 제외

- **미검증** · 신당10에서 계산 가능한 현재 Run을 확보하지 못해 P33 후보 금액과 충당률의 실측 대조는 남았다. 사업지·공시·P33 표본 확인 외 원천별 독립 재계산, 전 필드 생산값 대조, 운영 배포·인증·동시성 및 원격 CI는 이번 표본에서 다루지 않았다.
- **범위 제외** · 공급 회차 식별, 일반분양 물량 일반화 연구, 신규 수집, Standard 미구현 기능, UI·가독성, 엔진 내부 계산 재검증.
