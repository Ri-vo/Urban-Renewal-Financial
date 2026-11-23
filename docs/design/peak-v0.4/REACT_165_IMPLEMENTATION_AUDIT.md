# Peak v0.4 React 이식 감사 — 기준 #165

기준: PR #165의 `docs/design/peak-v0.4/source/*.dc.html`, `IMPLEMENTATION.md`, `screens/*.png`.
본 변경은 `main`의 데이터 계약을 유지한 **화면 표현 계층 재작성**이며, 표시되는 예시 값은 실제 사업자료로 사용하지 않는다.

## Git 및 계층 경계

- 새 브랜치: `feature/peak-v04-react-from-165`, 기준 `main` `0e44be3b69a5b8891f4a6a0db39ae31dfb915843`
- PR #172의 기존 JSX 패치/CSS 500줄 이식 방법은 **채택하지 않음**.
- 신규 UI: `frontend/src/features/peak-165/{Workspace165,Atlas165,Screening165,Spatial165,Finance165,Decision165,Management165}.tsx`.
- 신규 스타일: `frontend/src/features/peak-165/peak165.css`. 165 원본의 1440px 레이아웃, 열 너비·여백·모서리·타이포·패널 위계를 근거로 작성.
- 컨트롤러: 기존 `PipelineWorkspace.tsx`, `CandidateSelection.tsx`, `ClaimBoundary.tsx`, `SpatialStudio.tsx`, `FinanceResults.tsx`, `DecisionBrief.tsx`의 상태/계산/API 입력을 UI props로 공급.
- 신규 `ManagementController.tsx`: #170 실제 응답 Zod 파싱 + 503·충돌 핸들링. `ManagementRegistration165.tsx`: 사용자 명시 승인으로만 POST 등록.
- 제안 메모: `proposal-note.ts`; 원본 출처 `provenance`와 판단/메모 `draft.note` 분리. 사례 ID별 격리.

## 화면별 이식

| #165 시안 | UI 작업 | 운영 연결 및 의도적 차이 |
|---|---|---|
| 01 Landing | 기존 #165 기반 React Hero·질문·관점·6단계·6원칙·FAQ 구조 유지, O6=B에 따라 헤더 업무 홈 CTA 제거 | 1440px 실제 렌더링 및 원본 시안 대조는 아직 미실행 |
| 02 Workspace | 헤더/4건수/2탭/세 시작 카드/관리 사업 한 줄 컴포넌트를 **신규 React**로 생성. 시안 SVG 원본 3개를 별도 저장 | KPI, 등록 사업 실제 응답. 503/빈 목록을 구분, 가상 사업명/개수 금지 |
| 02-1 Workspace-Review | 등록/검색/보관함 상단, 2열 목록/상세, 메모·보관·재개·근거·독립 가정 하단, 이력 접힘 | #152 registry/보관/세션 컨트롤러 유지. 메타데이터 편집/출처 비교는 보조 접힘으로 이전 |
| 03 Atlas | 340px 후보 열/상세 4행·진행/우측 지도 및 필지 표로 신규 React 이식 | 기존 #160 지도 로직·필지 API 직접 사용. 레이어·면적 계산 결과는 시안 샘플과 다를 수 있음 |
| 04 Screening | 7개 확인축·3열 상태/링크, 오른쪽 실사자료, 하단 원문 항목 열람 | `reviewState.claim`·근거 Reader·법적 미판정 유지. 업로드/요청 버튼은 백엔드 미연결로 비활성 |
| 05 D-Final | 왼쪽 300–360px B안 입력, 4개 금융가정, 오른쪽 A/B 물량, 하단 2열 비교/주의 | C1에 미지원인 세대수·단위면적 편집은 읽기 전용. 법적 판단 수치 임의 계산 금지 |
| 06 Finance | 상단 4칸 가정 + 보조 건축면적, 두 결과 카드, 조건비교, 월별 막대, 7열 원장 | X1 지원하는 월말 현금과 부족액을 표시. #165 누적 순사업 CF나 PF 약정 초과액을 만든 것처럼 표시하지 않음 |
| 07 Decision | 대상 3열/가정·결과 표/제약/다음행동 체크, 380px 판단지원, 등록 확인 폼 | `reviewState.currentResult`·판단 저장 복원, #170 명시 등록. 체크는 화면 임시 상태 |
| 08-1 MgA | 공통 사업관리 헤더/탭/320px 오른쪽 기록; 월별 일정 날짜 표식·기준/예상일 연결 표시, 7열 표, 상세 | #170은 날짜 3종만 제공하며 기간을 제공하지 않아 **간트 막대를 공정 지속기간으로 오인하지 않도록 제한** |
| 08-2 MgA-Risk | 사업 위험 목록/선택 상세/담당·기한/원인 일정 이동 | #170 리스크 수정 POST 및 `expected_version`, 409, 503 처리. 사용자 조직별 담당자 목록 미지원 |
| 08-3 MgA-Fund | 기준·실적·전망 5열 비교/사업비 카드 5개/7열 월별 자금 표/원문 실적 | API 지원하지 않는 월별 통합 CF, PF/브릿지 추정 금지. 확인 월별 실적은 접힘 표에만 숫자 표시 |

## 검증/병합 금지 조건

- [ ] `npm --prefix frontend ci`
- [ ] `npm --prefix frontend run typecheck`
- [ ] `npm --prefix frontend test`
- [ ] `npm --prefix frontend run build`
- [ ] `python -m tests.peak_design_browser` (1440x1100 Playwright)
- [ ] #165 11개 원본 이미지 vs 신규 React 브라우저 화면 1440px 실측 대조
- [ ] API 503/409 / 합성·Record/일반 사용자 세션 분리 회귀
- [ ] 기존 서버 기능/계산/금융/판본 통합 계약 회귀
- [ ] 최종 HEAD의 GitHub CI 통과

**현재 소스 커밋과 정적 코드 확인만 완료.** GitHub Actions가 표시되지 않으며 실제 타입 검사·빌드·브라우저 대조가 실행되었다는 근거가 없다. Draft PR을 유지하고 `main`은 변경하지 않는다.


## 2026-11-23 결합 정책 후속

승인된 O1=A, O2=A, O3=A, O4=A, O5=A, O6=B의 기준은 [`INTEGRATION_POLICY.md`](INTEGRATION_POLICY.md)다. 정책 구현 커밋은 실행 테스트·브라우저 검증 PASS와 구분한다.
