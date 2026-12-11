# Minimal AX 제한적 후속 검증 — 2026-12-11 KST

- 검증 기준 [f9e68393](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/f9e68393eb1793f8fc298b86f40abde4a4118ed6).
- 기존 Windows ADC 및 `gemini-3.5-flash-lite`로 요청당 한 번 모델을 호출했다. 의도 해석 JSON을 독립적으로 지정한 기대값과 비교했다.
- 운영 Source & Geo의 읽기 전용 계정과 로컬 Review 서버를 연결했다. 고척4와 신당10에서 현재 X1 Run을 준비하고 구조화 `review`만 실행했다. 두 기준 세션의 HTTP 응답은 review 전후 일치했다.

## 자연어 입력 보존

- `adjust` 기대값은 `59A`, 층 `"2"`, 하한 `"500000000"`, 상한 `"1500000000"`, 간격 `"100000000"`이다. 금액 단위는 세대당 KRW다.
- `preliminary` 기대값은 `purposes=["development_scale"]`, `total_units=1000`, `assumed_total_gfa_m2="170000"`이다.

| 요청 | 기준 버전 | 수정 후 |
| --- | --- | --- |
| 59A 타입 2층의 세대당 분양가를 5억원부터 15억원까지 1억원 간격으로 탐색해 직접공사비 충당률 100%를 충족하는 최소값을 구해줘. | 일치 | 일치 |
| 직접공사비를 전부 충당하는 최저 분양가가 궁금해. 59A, 층은 2, 범위는 세대당 50000만원~150000만원, 증분은 10000만원이야. | 일치 | 일치 |
| 다른 조건은 그대로 두고 59A의 2층 가격만 바꿔. 세대당 하한 500000000원, 상한 1500000000원, 스텝 100000000원에서 직접공사비 충당률 1 이상인 최저가를 찾아. | 일치 | 일치 |
| For 59A, floor 2 only, find the minimum unit sale price that covers direct construction cost. Use KRW 500 million through KRW 1.5 billion in steps of KRW 100 million per dwelling. | 일치 | 일치 |
| 전체 세대수 1000세대, 총연면적 170000㎡를 가정하고 개발 규모만 초기 검토해줘. | `{"path":"preliminary","conditions":{"total_units":1000},"purposes":["development_scale"]}` | 일치 |
| 개발 규모 후보만 볼게. 전체 1,000가구와 총연면적 170,000제곱미터를 가정값으로 적용해. | `{"path":"preliminary","conditions":{"total_units":1000},"purposes":["development_scale"]}` | 일치 |
| 공사비나 기간은 제외하고 개발 규모만 초기 검토해줘. 조건은 총연면적 17만㎡와 전체 천 세대야. | `{"path":"preliminary","purposes":["development_scale"],"upper":"170000000000"}` | 일치 |
| Review the development scale only, assuming total_units=1000 and assumed_total_gfa_m2=170000. | `{"path":"preliminary","conditions":{"total_units":1000},"purposes":["development_scale"]}` | 일치 |

기준 버전은 가격 표현 4/4, 개발조건 표현 0/4 일치했다. Gemini에서 세대수와 총연면적을 함께 명시하면 총연면적이 누락되거나 가격 상한으로 바뀌었다. 모델 출력에 개발조건 객체와 두 재현 필드를 필수·nullable로 표현하고 미지정 null을 제거한다. 명시된 목적의 범위와 만원 단위 환산을 프롬프트에 명확히 했다. 수정 후 같은 8개 요청에서 구조화 intent 전체가 기대값과 일치했다. 이 표본은 표현 전체에 대한 보장을 제공하지 않는다.

## 실제 보고서와 전달 검증

| 사업지 | Markdown | 그대로 보존한 HTTP 응답 | 결과 |
| --- | --- | --- | --- |
| 고척4 | [보고서](gocheok4.md) | [report와 snapshot JSON (gzip)](gocheok4-response.json.gz) | `partial`, 8개 섹션, 13개 표, 합계 123행, 차트 1개 |
| 신당10 | [보고서](sindang10.md) | [report와 snapshot JSON (gzip)](sindang10-response.json.gz) | `partial`, 8개 섹션, 13개 표, 합계 123행, 차트 1개 |

- Markdown은 실제 API 응답의 표와 차트를 결정론적으로 변환했다. 표에서 접힌 필드는 행 번호별 원본 JSON에 기록했다. 전체 응답은 비손실 JSON gzip으로 저장했다. 두 파일의 압축 해제 결과를 캡처 객체와 대조했고 snapshot의 원래 `snapshot_hash`도 재계산해 일치했다.
- 두 사업지의 공시 조회 결과는 `available`이었으나 기준 버전의 도급공시 표는 상위 증거 상태 `partial`을 전달했다. 도급공시 표의 기존 `state` 필드에 공시 자체의 상태를 연결했다. 수정 후 실제 두 보고서에서 공시 표는 `available`을 표시하고 3개씩의 공시 후보와 관계 표지를 그대로 전달했다.
- 두 사업지에서 snapshot과 report 간 사업 현황, 시장 실거래 30행씩 및 출처·표본 요약, 도급공시, 현재·후보 경제지표, 위험 분석, PF, 후속 확인 및 제한 목록이 일치했다. 차트의 실거래 점도 반환된 거래행의 전용면적·가격·관측 ID와 일치했다. 이 대조 범위에서 추가 전달 불일치를 발견하지 않았다.
- 고척4 현재 경제지표 9행 중 4행에 산출값이 있다. 후보 경제성은 `not_requested`이며 미산정 항목은 null과 기존 사유를 유지한다. 신당10은 미채택 개발 후보를 유지하고 현재·후보 경제지표 각각 9행의 미산정 상태를 보존한다.
- 생산 자료 부족, 빈 공급·PF 표본, Standard 기능, UI, 엔진 내부 계산은 후속 검증 범위에서 제외했다.

| 압축 해제 JSON SHA-256 | 해시 |
| --- | --- |
| 고척4 | `78b4e790083def4e7767913203f5f7f2a244df4e8787afe5b66bfd5b6daaadeb` |
| 신당10 | `df74c94e51b119b87b01d46f2f0213f4688749fff186641bc7197bef33e4062d` |
