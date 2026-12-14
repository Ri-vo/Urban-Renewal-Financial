# #485 선행 입력 잠금 회귀

기준: main `c70ef38a` (2026-12-14). #485·#405 본문·댓글 및 관련 Git 이력 확인. 사용자 검증 전 이슈를 종료하지 않는다.

## 원인과 변경

- 공통 App의 SpatialStudio locked가 housingPricesDirty / scheduleDirty / pricingDirty / draft.dirty를 busy·needsRefresh와 합쳐 입력창 전체를 잠갔다. 사업지별 조건은 없다.
- `ec271739`의 Spatial 개편에도 이 결합이 존재한다. `ab238a1b`는 ProjectFinanceInputs의 공사비 입력만 busy와 blocked로 분리했고 `0d9e4665`는 개발안 이동 링크를 풀었다. Spatial 잠금은 그대로 남았다. `4541afb8`의 ConstructionPricing 통합 경로에도 다른 편집기의 dirty가 disabled로 전달됐다. 기존 수정의 공통 경로 미포함이 재발 원인이다. #405 요구사항 자체가 구현 완료를 뜻하지 않는다.

| 경로 | 조사·수정 |
| --- | --- |
| Spatial·물량 편집 | 입력 잠금은 busy / needsRefresh만 사용. 후행 draft는 financeDraftDirty로 적용·Undo만 보류. 빠졌던 주택가격·금융비용 draft도 보호. |
| 사업수지 | ConstructionPricing·HousingPrices 입력 잠금과 applyBlocked 분리. 공사비의 물량 편집 이동 링크도 dirty 중 사용 가능. |
| 금융비용·자금수지 | FinanceScheduleEditor의 busy와 applyBlocked 분리. 적용 버튼·submit handler 모두 충돌 방지. |
| 시나리오 분석 | 비교·스트레스·Risk·역산은 유효 Run을 요구하는 실행/소비 게이트. 시나리오 draft가 선행 입력창을 잠그는 별도 역방향 조건은 확인되지 않아 변경하지 않음. |

다른 편집기에 draft가 있으면 입력은 가능하되 적용·계산은 보류한다. event_version 기반 key를 바꾸는 요청을 허용하면 후행 draft가 remount로 소실될 수 있어 적용 게이트를 유지했다. 자동 적용·삭제·덮어쓰기·새 상태관리 체계는 추가하지 않았다. 여러 draft를 만든 경우 해당 편집을 되돌려 충돌을 해소한 뒤 적용한다.

선행 draft가 dirty가 되면 기존 displayedReview가 결과를 숨긴다. 적용 후에는 기존 API edit와 event_version·plan·snapshot 결속 및 재산정·재검증을 사용한다. 요청 중 busy/lock, needsRefresh, 권한·판본 검증 유지. 계산 엔진·DB·디자인 변경 없음.

## 자동 검증

- frontend에서 `node --import tsx --test tests/atlas-spatial-finance-regression.test.tsx tests/refresh-current-result.test.ts tests/api.test.ts tests/finance-schedule.test.ts`: 30/30 통과.
- 추가 #485 테스트 3개: shell 잠금 연결, 후행 draft 중 물량 입력·적용 보류, 사업수지/금융비용/자금수지 입력 및 요청 전후 draft 보존.
- 기존 결과 무효화·새 Run 결속·API 요청·일정 계약 포함.
- `npm run build`, `git diff --check`: 통과.
- `npm run typecheck`: 실패. 같은 의존성에서 기준 main과 수정본을 비교했으며 행 번호를 제외한 진단이 동일하다. 기존 main.tsx TS2774 1건, spatial-redesign.test.tsx plan.areas unknown TS18046 8건. 새 타입 오류 없음. 기존 오류는 범위 밖이라 수정하지 않음.

## 수동 검증 (사용자 담당·미실시)

접속: http://127.0.0.1:18785/#/finance · 물량: http://127.0.0.1:18785/#/spatial
최신 빌드, file 소스, 합성 fixture 허용·임시 memory 관리 저장소. 운영 DB 연결 없음. 파일 지도 인덱스가 없으면 지도 데이터가 제한될 수 있다. HTTP 루트 응답 확인은 화면 검증을 대체하지 않는다.

1. 후암1 또는 동등한 사업지/직접 가정 검토에서 공사비 미적용 입력을 만든다.
2. 물량으로 이동해 대지면적·총연면적 편집 가능, 적용·계산 충돌 보류를 확인한다.
3. 사업수지 복귀 시 draft 보존을 확인한다. 물량 draft만 되돌려 후행 값을 적용하거나, 후행 편집을 명시적으로 정리한 뒤 물량을 적용한다.
4. 선행 편집 중 이전 결과의 비교·내보내기가 제한되고 적용 후 재계산·재검증이 필요한지 확인한다.
5. 주택가격·금융비용·자금수지 draft 및 다른 사업지에서도 반복한다. 실제 요청 중 잠금·권한·판본 충돌 보호와 시나리오 stale 소비 방지를 확인한다.

사용자 화면·사업지별 검증 전 인수 완료·이슈 종료로 처리하지 않는다.


## 운영 제보 후속: 사업수지 검토 이동 시 물량 draft 소실

사용자는 수정안 적용이 비활성화된 상태에서 사업수지 검토 버튼만 누른 뒤 물량 입력이 모두 사라졌다고 보고했다. 최신 main `15b42579`에서 SpatialStudio.handleNavigateFinance가 dirty일 때 확인 후 setDraft(base)를 호출하는 별도 삭제 경로를 확인했다. 첫 수정의 회귀는 이 실제 이동 버튼을 누르지 않아 이 경로를 놓쳤다.

동일 검토 내 사업수지 이동에서는 draft를 초기화하지 않고 기존에 마운트된 물량 편집기를 유지한다. 명시적 되돌리기·사업지 교체 보호, 적용·계산·busy·판본 게이트는 그대로 유지한다. 수정안 적용 비활성화 조건(후행 미적용 입력 또는 유효성 미충족)을 임의 완화하지 않는다.

회귀 테스트에서 실제 사업수지 검토 버튼을 클릭한다. 기존 삭제 확인창을 승인하는 동작을 합성했을 때 수정 전 dirty 보존 검증이 실패하고 수정 후에는 입력값·dirty가 유지된다. 관련 30개 회귀는 통과했다. 실제 브라우저·사업지 검증과 이슈 종료는 사용자 확인 전 보류한다.
