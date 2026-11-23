# Peak v0.4 React · 결합 정책 (2026-11-23 승인)

## 확정된 사용자 선택

**O1=A, O2=A, O3=A, O4=A, O5=A, O6=B.** 이 문서는 PR #165의 디자인 인계 및 구현 체크리스트를 대체하지 않으며, 화면과 기존 API 구현이 충돌할 때의 우선순위를 명시한다.

| 코드 | 확정 정책 | 구현 판정 기준 |
| --- | --- | --- |
| O1=A | #165 원본의 레이아웃·정보 위계·배치를 가장 먼저 적용 | 11개 `source/*.dc.html`, `screens/*.png`, `HANDOFF.md`를 기준으로 1440px 화면 비교. 기존 React JSX를 디자인 기준으로 삼지 않음 |
| O2=A | #165에 없는 기존 기능·기술 정보는 주 화면과 분리 | 예전 원본 수정, 행정구 참고, 상태 시험, 전문 데이터·디버그, 원시 JSON, 세션 조회 등은 접힘형 고급/개발자 영역으로 보존. 실패·미산정 안내처럼 현재 행위에 필요한 정보는 숨기지 않음 |
| O3=A | API가 없는 기능은 시안의 위치에 남기되 동작을 차단 | 자료 요청·업로드, 미지원 물량 편집, 확정되지 않은 전망 계산은 비활성/미연결을 명시. 시연용 타이머·성공 메시지·임의 저장은 금지 |
| O4=A | Atlas의 기존 검증된 SourceSelection만 다음 단계로 연결 | 사용자 명시 확인 및 검증된 레코드 ID를 요구하고, 필지·PNU·지도 면적·법적 소속을 자동으로 Plan/Finance에 반영하지 않음. 주소·지도 교차·유사성만으로 사업 소속 확정 금지 |
| O5=A | 사업관리 일정·위험·경제성에는 실제 지원하는 API 데이터만 표시 | `baseline_date`/`forecast_date`/`actual_date`, 사업 위험, `actuals`의 확인 상태·금액을 사용. 누적 순현금흐름, PF/브릿지 분해, 법적 허용 규모, 사업별 전망이 없으면 **미산정**. 유효한 0과 null을 구분 |
| O6=B | Landing 헤더의 '업무 홈' 버튼 제거 | #165의 로고·'이용 흐름'·'근거 원칙'·'자주 묻는 질문'만 유지. Landing의 별도 제품 진입 CTA를 임의로 만들지 않음 |

## 이행 근거

- `frontend/src/features/landing/Landing.tsx`: O6=B에 따라 CTA 제거
- `frontend/src/features/peak-165/*.tsx`: #165 전용 표현 컴포넌트, 기술 도구는 접힘 영역
- `frontend/src/features/peak-165/peak165.css`: 비활성 화면 `[hidden]`이 새 display 선언으로 나타나지 않도록 강제, 한글 `keep-all` 적용
- `frontend/src/main.tsx`: O2에 따라 raw 가정/세션 조회를 '기술 자료·세션 확인 도구'로 묶고 빈 상태 메시지를 항상 렌더하지 않음
- `frontend/src/features/site-selection/CandidateSelection.tsx`: 선택 후보와 실제 필지 API 화면을 유지하되 SourceSelection으로만 연결; 필지 소속/면적 자동 이전 없음
- `frontend/src/features/management/ManagementController.tsx`, `Management165.tsx`: #170 GET/POST 응답에 한정; 미지원 계산 비활성

## 아직 미검증된 사항 — 병합 차단

1. `npm --prefix frontend ci`, `npm --prefix frontend run typecheck`, `npm --prefix frontend test`, `npm --prefix frontend run build`
2. `python -m tests.peak_design_browser` (1440 × 1100) 및 #165 11개 참조 PNG와 브라우저 결과 비교
3. 원본 #165과 다른 모든 화면 간격·레이어·상호작용을 실측해 보정
4. #160 Atlas/기존 제안 registry/#170 사업관리 응답·503·409 검증
5. 최종 PR head에 연결된 CI 결과 확인

**CI가 실행되지 않거나 브라우저 검증이 불가능하다면 PASS로 간주하지 않는다. 최종 통과 전에는 PR #173을 Draft로 유지하고 `main`에 병합하지 않는다.**
