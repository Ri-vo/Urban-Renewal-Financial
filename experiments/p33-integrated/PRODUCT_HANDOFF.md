# P33 투자조건 역산 제품 인계

Risk / 민감도 안에 투자조건 역산이 있다. Finance의 공사비 기준에서 면적×단가와 가정 계약 총액을 지정한다. Finance의 기존 계산으로 기준 Run을 만든 후 같은 Review 컨텍스트에서 Risk로 이동한다. P35 목표 전달 화면은 현행 소스에 없어 Risk에서 목표값을 직접 입력한다. 선택 기능이며 시작·보고·릴리스 필수 조건에 포함되지 않는다.

| 화면 | 동작과 설계 인계 |
|---|---|
| 기준 | Site·Plan·Scenario·Run, 회계 범위, 원천 버전, 기준 지표와 분양·공사·금리 근거를 펼쳐 본다. 계산 전이나 새 입력이 적용되지 않았으면 Run이 필요하다는 안내를 표시한다. |
| 목표 | 지원 지표, 연산자, 값과 추가 조건을 지정한다. 이익률 입력은 분자/분모다. 월말 자금·상환 상태는 예/아니요다. 미지원 기준 지표는 비활성화된다. |
| 변수 | 가격 행, 해당 공사비 기준 또는 연 이율을 선택한다. 가격은 선택한 행의 세대에만 적용된다. 평가 범위에 소수점이 필요한 면적 단가는 현재 정수 격자로만 탐색한다. |
| 결과 | 상태, 현재 값, 목표, 검증 후보와 차이를 표시한다. 연속이어도 평가 지점 사이를 보증하지 않는다. 분리된 구간과 개별 평가 지점을 표시한다. |
| 영향 | 월별 종료 현금, 미충당 부족액, 대출 인출·상환·잔액을 기준과 후보로 확인한다. |
| 적용 | 대안 검토 후 명시 확인을 받는다. 별도 Run을 기존 A/B에 연결하며 출처는 기준 참고 근거로만 보존한다. |

컴포넌트는 frontend/src/features/risk/ReverseUnderwriting.tsx, frontend/src/features/finance/ConstructionPricing.tsx이며 상태·단위는 reverse-contract.ts에서 정의한다. 화면 캡처 및 재현은 tests/p33_browser.py와 validation.json을 참고한다. 가정 Run의 수익·이율·계약 범위는 실제 회계 또는 자금조달 승인에 대한 계약이 아니다.

## 서버 계약

Review 서버에서 /api/x1/sessions/{id}/reverse/baseline (GET), /reverse/{run,result,cancel,apply} (POST)를 지원한다. 기타 origin 제약은 Review 세션과 같다. GET은 동일한 현재 SessionStore Run과 source/event binding을 검증한다. API 상태는 running, solved, all_feasible, infeasible, incomplete, unsupported_metric, failed, cancelled다. Stale 및 미계산 기준은 409다.

```json
{
  "baseline": "<GET에서 받은 전체 기준 객체>",
  "operation_id": "review-01",
  "variable": "sale_price_krw",
  "price_row": 0,
  "lower": "957699999",
  "upper": "957700001",
  "step": "1",
  "targets": [
    {"metric":"closing_cash","op":">=","value":"84753303655"},
    {"metric":"profit_margin","op":">=","value":{"numerator":"1","denominator":"10"}},
    {"metric":"maturity_unpaid","op":"<=","value":false}
  ]
}
```

요청의 baseline 자리는 문자열 대신 baseline GET의 baseline 객체를 사용한다. 후보와 모든 원 단위 지표는 십진 정수 문자열, 이익률은 정확한 분자·분모 문자열로 직렬화한다. 서버가 지원 모델을 계산한다. 재조회에는 baseline, operation_id를 같은 값으로 보내며, 적용은 이에 candidate_hash 및 confirmed=true를 보낸다. 입력 지문이 다른 operation_id 재사용은 409다. 후보는 선택 직후 다시 계산하며, 적용 생성 직전 X1에서 월별 현금·부채와 목표 지표를 재대조한다. 기준과 대안의 A/B 계산은 기존 /api/x1/compare를 사용한다. DEV1 전체 계산 envelope와 비교 검색 조건은 서버 응답과 세션 작업에 저장한다. 기존 X1 교환 객체가 JavaScript 안전 정수 범위 안에서 표현할 수 없는 적용 결과는 409로 거부한다.

257점, 120개월, 동시 2건, 세션당 진행 중 1건, 세션당 최대 32개 작업을 지원한다. 후보 사이에서 경과시간 6초 및 취소를 검사한다. 예산 초과는 HTTP 503이며 전체 경계 판단을 게시하지 않는다. 데이터는 현재 프로세스 세션에만 보관된다. 같은 기준 Run으로 돌아오면 해당 탭이 보관한 작업 ID로 조회한다. 페이지 새로고침 뒤 전체 Review를 재구성하면 저장된 입력에서 새 계산을 요구한다. Pipeline edit/Undo 또는 출처 판본·Run이 바뀌면 이전 기준의 적용이 실패한다. 별도 스냅샷 저장 서비스나 신규 DB 요구사항은 없다.

## 검증과 남은 범위

- Python 52개, 하위 검사 28개 통과. 검증은 최신 경계·행 선택, 지표 정확 직렬화, 명시 및 면적 기반, #113 공고 근거 유지, 신규 가정 적용 edit/Undo로 stale 처리, 불가능·전체 충족과 분리 격자 단위 테스트, 취소·중복·교차 컨텍스트 차단을 포함한다.
- Node 110개, typecheck, Vite build 통과. Vite에 기존 Zod 주석과 의존 번들 크기 경고가 있다.
- 1440 CSS px Chrome 실제 로컬 HTTP 재생 두 건에서 R-T1/R-T2/R-T5/R-T6, IA-T3 및 같은 Run 복원·새로고침을 검증했다. R-T3는 합성 지표와 유한 격자 검사, R-T4 및 IA-T2는 HTTP edit/Undo로 검증했다. 시장 채택 전용 UI와 P35 자동 전달은 연결 검증하지 않았다. IA-T6은 역산 기준 조회의 503을 주입한 브라우저에서 기존 민감도 컨트롤을 확인했고 Finance/Risk/A/B 회귀를 실행했다. 운영 환경 배포와 계정·다중 프로세스 부하 E2E는 미수행이다.
- 고척4·신당10에 257점씩 동시에 실행한 로컬 프로세스 측정은 wall 2936ms, 작업별 약 2907/2875ms다. SLA 또는 배포 응답시간 보증은 아니다.
- 회사 프로젝트 기준 #188을 직접 base로 둔 통합 제품 PR이며, #188의 #186 근거 의존성을 유지한다. 세 branch에 코드를 중복 반영하지 않는다. 승인된 병합 후 retarget 및 최신 main에서 통합 재검증이 필요하다.

재현: `python -m pytest -q tests/test_p33_product.py experiments/p33-integrated/test_integrated.py urban-renewal-data/tests/test_dev1_model.py tests/test_rs1_risk.py tests/test_x1_r5_hybrid.py tests/test_bf1_rebinding.py`. `npm --prefix frontend run typecheck`, `npm --prefix frontend run build`, `npm --prefix frontend test`. Playwright와 Chrome이 있는 환경에서 빌드 뒤 `python -m tests.p33_browser <output>`.
