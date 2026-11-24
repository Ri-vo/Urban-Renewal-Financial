# peak v0.4 디자인 우선 통합 — 검증 전용 초안

- 승인된 디자인 원본: PR #176, `9a178ff005a85d8352a90519bd940871e7c0ff49`
- 기능 기준: main `636a9d030cd74b1d515ef4e108c7b9adda0a97be` (#175 병합 포함)
- Notion: https://app.notion.com/p/f0abb4c385af8326adf1816a5abafdda
- 현재 단계: 소스 기준선 고정 및 디자인 교체 후보. 실제 렌더링·빌드·기능 검증 미실행. **병합/배포 금지.**

## 소스 분리

`frontend/`는 #176의 전체 Git tree (`fb91d897b76e2299703953493eeebd8b2677886d`)를 그대로 적용한다. JSX, CSS, 이미지, 폰트 의존성, lockfile, 디자인 시안 테스트를 재작성하지 않는다.
`frontend-functional-baseline/`는 기존 main의 전체 frontend tree (`e49a234cef662f9993e6cd397dbd606149ff3332`)를 임시 보존한다. 기존 테스트와 실행 스크립트도 모두 보존한다. 이는 통합 작업용이며 최종 병합 시 중복 폴더를 제거하고 기능 및 회귀 테스트를 활성 frontend에 복원한다.
서버는 main을 유지하며 정적 v0.4 자산과 woff2 MIME 지원만 #176과 동일하게 변경한다. 계산·API·Atlas·저장소 로직은 변경하지 않는다.

## 검증 관문

1. 원본 SHA를 별도 checkout하여 npm ci, typecheck, test, build를 실행한다. 해당 원본의 서버와 격리된 합성 fixture로 1440px 화면 및 상태 캡처를 확보한다.
2. 이 브랜치에서 npm --prefix frontend ci, run typecheck, test, run build를 실행한다(각각 npm --prefix frontend 사용). 격리된 서버 및 동일 fixture, 브라우저, DPR, 폰트, viewport, 애니메이션 시점으로 캡처한다. DOM, computed style, bounding box, pixel diff를 비교한다. 데이터 차이는 분리하여 보고한다. 기존 main의 전체 테스트는 보존 경로에서 유지되며 최종 후보의 test 스크립트에서 누락 금지.
3. 검증 통과 전에는 기능 재연결을 시작하지 않는다. #176의 합성 프로젝트, 임의 금융 수치, 타이머 저장/재계산은 시연 전용이다. 실사용/실데이터/운영 저장소와 연결하거나 성공 상태로 간주하지 않는다.
4. main 기능을 Adapter/Hook/Controller 방식으로 연결한다. 원본 DOM/CSS 유지. UI 없는 기능은 임의로 배치하지 않고 디자인팀 인계.
5. 최종 후보에 기존 모든 기능 테스트와 신규 시안 테스트를 합쳐 실행하고 실제 API 계약 및 브라우저 회귀와 pixel diff를 재검증한다. 중복 보존 폴더를 정리한다. 승인된 안전 경계(미확인, Rule OFF, stale, 결측) 유지.

## 기능 재연결 우선 인계

- WorkspaceShell/PipelineWorkspace: 실제 프로젝트 ID·조회 상태·제안 재진입, #/management/:id 계약 vs #176 #/manage 시안
- ManagementController, ManagementRegistration165: 등록, 일정 의존성, 위험·담당·기한, 재계산·변경 이력·근거; 합성 model.ts와 타이머 대체
- Atlas (#174, #175): 후보/주소/필지/면적·소속 관계·원천 교차·지도 하이라이트와 부분 실패; UI 미표현 기능은 디자인팀 검토
- Review/X1: 입력·판단·메모·저장·복원, 법적 근거, 물량 A/B, Finance와 월별 자금, disclosure·ratio 진단
- 실제 제품용 API 응답 및 안전 상태를 보존할 것. 위 목록은 초기 인계이며 완전한 기능 인벤토리 또는 검증 완료가 아니다.

이 초안은 소스 동등성을 위한 후보이지 제품 동등성 확인이 아니다.

## 2026-11-24 · 기능 재연결 1차 (사용자 승인)

정적 검증 결과를 중간 관문으로 인정하도록 사용자 승인. 실제 Chrome 1440px 비교는 최종 통합에서 필수이며 미실행.
- 관리 사업 실제 목록/ID 경로 연결, 상세 일정·위험·실적·이력 조회, 위험 담당·기한 쓰기 계약 연결. 합성 사업/가짜 타이머/금융 수치 제거. 디자인 CSS 원본 무수정, 결측 상태와 실제 일정 날짜 표식 적용. 기간은 추정하지 않음.
- 경제성 계산·등록 당시 판단·관리 사업 Atlas 이동·직접 위험 등록은 지원되지 않은 실제 연결을 모사하지 않으며 비활성. Decision 등록 UI, Atlas 지도 재연결 및 나머지 main 회귀는 후속 작업. 기존 보존 경로 및 이전 테스트 유지. 기존 v165 UI 테스트는 신규 JSX 기준으로 재작성 필요.
- 신규 관리 목록·라우팅·실적 표시/타임라인 테스트 추가. 코드 정적 검토만 수행, 실행 결과 없음. Draft/병합 보류.
