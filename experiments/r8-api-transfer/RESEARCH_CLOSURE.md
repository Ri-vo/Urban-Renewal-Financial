# R8 공간 연구 종료

**Research closed / official spatial verification BLOCKED** · 2026-11-16 · `CLOSE`

AGENTS.md를 확인하고 최신 `origin/main`의 `77e08eabba9e11acb65cf4513daa2fc293eae26b`에서 시작했다. [PR #28](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/28)의 병합 커밋 `55e6de31837d5bfa49e0727e763827466e030aca`는 시작 커밋의 조상이다. 이 연구는 11월 17일 Alpha 게이트 범위 밖이다.

| 확인 항목 | 관측값과 분모 |
| --- | --- |
| R8-C 전국 카탈로그 스냅샷 감사 | 1,566/1,566행을 계상했다. 카탈로그 밖 사업 유형의 포괄성과 전국 법정 경계·PNU 충족률은 미측정이다. |
| 후속 원본 다운로드 | 실패했던 **파일 5/5**를 공식 대체 GET으로 확보했다. 원 POST HTTP 500 **10회**와 원인 미확인은 유지한다. 파일 수는 사업지 수와 별개다. |
| 후속 사업지 식별 | 고정 표본 **4/5**의 출처별 사업 ID를 확인했다. 원대2는 미확인이다. |
| 구월3동 부분 대조 | 주택용지 **37/37필지**의 주소·유효 형상·참조 객체와의 양의 교차를 확인했다. 7,155.9㎡는 고시 전체 13,998.5㎡ 중 일부다. 전체 편입 목록 검증은 `blocked`, 완전성은 `null`이다. |
| 후속 공식 공간 검증 | 독립 검증 통과는 현행 공식 경계 **0/5**, 동일 판본의 전체 PNU 집합 **0/5**다. 다섯 곳 모두 증거 부족으로 차단됐다. 카탈로그의 나머지 1,561곳은 이 공식 검증에서 미시험이다. |

근거는 [R8-C 요약](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/summary.json), [커버리지](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/coverage_matrix.json), [실패 매트릭스](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/reports/failure_matrix.json), [후속 보고서](OFFICIAL_CASE_RESOLUTION.md), [케이스별 원장](reports/official_case_resolution.json)과 [부분 필지 대조](reports/official_partial_parcel_crosscheck.json)에 있다. 이 문서가 이전 후속 보고서의 우산 연구 진행 상태를 갱신한다.

## 관할 전이와 한계

서울 고척4를 대조군으로 삼아 대전 대흥2와 부산 남천2에 동일한 요청·응답 및 PNU/CRS/형상 검증을 적용했다. 표본 PNU 지적 형상, 계획 속성, 도시계획 참조 객체는 각각 두 홀드아웃 모두에서 취득했다. 대흥2는 참조 객체와 면적 교차 0%, 남천2는 100%였다. 전체 공식 경계와 필지 목록 검증은 두 곳 모두 미완료다. 실험 준비 시 NED 응답·요청 어댑터와 공통 GIS 검증기를 확장하고 기존 WFS·R6·B1 코드를 재사용했다. 홀드아웃마다 카탈로그 행 1건 선정, 공식 식별 출처 1건 검토, 표본 PNU 1건 입력이 필요했다. 실행 중 관할별 분기·신규 어댑터·수동 편집은 각각 0건이었다. 후속 조사는 공식 대체 다운로드와 공통 검증기를 재사용했다. [R8-A 전이 보고서](reports/transfer.json), [R8-A 실행 설명](README.md)

수동 소요 시간, 독립 측량점 기반 위치 정확도, 법적 효력일, 필지 분할·합병 계보, 전국 법정 공간 커버리지, 상업 표시 권리 및 UI E2E는 미측정 또는 미검증이다.

## 차단 케이스와 취득 경로

| 케이스 | 미확보 증거와 다음 취득 경로 |
| --- | --- |
| 구월3동 1481 | 인천 2025-309와 동일한 공식 계획 원본, 좌표·CRS, 도로·공원·부분 필지를 포함한 전체 조서. 인천시·남동구 고시 및 열람도서 경로에서 확보한다. |
| 원대2 447 | 1993-03-26 의회 제안 이후 최종 지정과 공식 사업 ID. 대구시·서구 기록에서 지정 원본을 확인한 뒤 판본에 연결된 경계와 편입 조서를 요청한다. 2023-215는 별도 사업이다. |
| 송도영남 1443 | 기존 객체는 2021-89에 연결된다. 연수구 열람도서에서 2021-109 또는 후속 유효 공간 판본의 원본 벡터와 전체 조서·필지 변동 이력을 확보한다. 2025-26은 관리처분 변경이다. |
| 괴정7 691 | 기존 객체는 2021-457이다. 부산시·사하구에서 2025-48에 결속된 원본 벡터 또는 인증 좌표 및 부분 편입 전체 조서를 확보하고 2025-333 첨부의 시점 영향을 확인한다. |
| 임광3차 1317 | 인쇄 고시 2025-385와 JPG 파일명 2025-395 불일치. 서울시·서초구에서 정정 여부와 도면 색인을 확인하고 동일 판본의 공식 경계·전체 조서를 확보한다. |

R8-A 대흥2는 2019-150 문서의 별도 미확보 건이다. 대전시·중구 또는 공식 대체 고시 아카이브에서 현행 판본 원본과 전체 조서를 확보해야 한다. 남천2도 부산시·수영구의 현행 고시와 동일 판본 경계·조서가 필요하다. 두 홀드아웃은 위 후속 5건의 분모와 별개다.

## 인계와 재현

- **B1/X1**은 공식 경계, 전체 PNU와 법정 면적을 `null`로 유지한다. 출처·판본·CRS 및 부분 표본 범위가 붙은 참조 증거를 별도로 전달할 수 있다.
- **Atlas**는 권리가 확인된 자료에 한해 날짜·출처가 표시된 참조 형상과 부분 교차를 제시할 수 있다. 공식 경계·전체 편입 필지 인증 표시는 보류한다.
- **L1–L4**가 법적 효력·적용성 판단을 소유한다. `needs_expert` 및 Rule OFF를 유지한다.
- 새 권위 있는 경계 판본, 전체 편입 조서 또는 구체적 검증기 결함이 확보된 경우에만 해당 검증을 재개한다.

`python -m unittest discover -s experiments/r8-api-transfer/tests -v`는 29건, `python -m unittest discover -s experiments/r8-c-coverage/tests -q`는 23건 통과했다. R8-C 최초 실행은 `.test-tmp` 미생성으로 오류 8건이 발생했고, 작업 디렉터리를 만든 뒤 통과했다. `python -m unittest discover -s experiments/g1-official-boundary/tests -q`는 9건, `python -m unittest discover -s experiments/r6-nationwide-catalog -p test_r6.py -q`는 11건 통과했다. 기존 검증기는 고정 결과·출처 계보·동일 판본·부분 목록 차단을 확인했다. 실시간 API, 원본 바이트 재취득, 현장 정확도와 UI는 재검증 범위 밖이다.
