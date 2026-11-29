# 디자인–프런트–백엔드 기능 연결표

기준/검증 범위는 [보고서](README.md), 111개 디자인 세부 ID는 [색인](design-checklist.csv). FE 경로는 `frontend/src/`, BE 경로는 저장소 루트 기준이다. API의 `:sid`, `:pid`는 각각 세션/관리 사업 ID다. PASS는 표에 명시한 제한된 동작의 결과다. BLOCKED는 연결 자체의 부재와 동일하지 않다.

| ID·디자인/계약 | 실제 진입·FE | BE route·서비스 | 데이터·저장·반환 | 분류 | 수락·잔여 작업 |
| --- | --- | --- | --- | --- | --- |
| F01 C/L · Landing | `#/` · features/landing/Landing.tsx | 순수 FE | 정적 소개·개념 그림 | Frontend-only | BLOCKED: 진입 PASS, 전체 시각·reduced motion·FAQ 접근성 미수락 |
| F02 C/W · 업무 시작 | `#/home` · features/deal-pipeline/PipelineWorkspace.tsx | 관리 목록만 `/api/management/projects` | 제안 sessionStorage + 별도 서버 관리 목록 | Integrated | PASS: 진입·임시/서버 경계 관찰. 보관·복원 전체 상태 추가 수락 |
| F03 R · 제안 검토 | `#/home/proposal/:id` · features/deal-pipeline | `api.ts`, 세션 생성/commands | 제안 ID·현재 세션 분리 | Integrated | BLOCKED: pipeline 단위/HTTP PASS, 이번 전체 제안 생성·등록 UI 미실행 |
| F04 A · Recorded 후보 | `#/atlas` · features/site-selection/CandidateSelection.tsx | `/api/review/source`, `/api/review/sessions` · sources.py/selection.py | 과거 Recorded 식별·출처 + 명시 가정 Plan/Finance | Integrated | PASS: 고척4 선택→확인→Screening. Live/실사업 수치 아님 |
| F05 A · 전국 카탈로그 | Atlas 확장 · NationwideCatalog.tsx | `/api/atlas/catalog` · source_geo_postgres.py/atlas_catalog | file/Postgres 조건부 조회·공식 ID/coverage | Integrated | BLOCKED: 정적/오프라인 계약, 실제 공급 미실행. Recorded 세션 자동 연결 없음은 지원 경계 |
| F06 A · 주소/필지/건물 | Atlas · ParcelMap.tsx/atlas-map.tsx | `/api/atlas/address-search`, `parcel-details`, `parcels`, `buildings` · server.py | 설정된 인벤토리·면적/출처·판본 | Integrated | BLOCKED: 계약 회귀 PASS, 브라우저 공급 미설정 안내 PASS. 실자료 지도 성공 미확인 |
| F07 A · 참고 지도/법적 경계 | Atlas · atlas-layers.tsx | `/api/atlas/planning`, `reference-wfs`, `reference-wms`, `redevelopment-boundaries` | 참고 범위·권리·판본, 법적 판정과 별개 | Integrated | BLOCKED: 누락됐던 layers 2 tests PASS. 실제 provider/모든 fallback 미실행 |
| F08 S · 7축 Screening | `#/screening` · features/screening/ScreeningSummary.tsx | X1 세션 view.claim_boundary · services/x1_consumer/claims.py | 후보/식별/공간/인가/법적/금융/시나리오 개별 상태 | Integrated | PASS: 7축·법적 미판정, 오류/0 전체 실제 화면은 미수락 |
| F09 S/D · 근거 reader | Screening/Brief · features/evidence/EvidenceReader.tsx | 세션의 허용된 document_access/evidence | 원문·변경 계보가 없거나 권리 미확인이면 차단 | Integrated | BLOCKED: 관련 회귀 PASS. 모든 진입의 reader·권리·복귀 재수락 필요 |
| F10 S07/S08 · 문서 요청/업로드 | 승인 #219에서 제거 | 현재 요청/업로드 서비스 계약 없음 | 추가 저장 없음 | Intentional | NOT INCLUDED: 제거된 자리를 다시 구현하지 않음 |
| F11 Q · 물량 편집 | `#/spatial` · features/spatial-studio/SpatialStudio.tsx | `/api/x1/sessions/:sid/commands` · sessions.py/pipeline.py | Plan 버전·건축면적→재계산, C1·DEV1 | Integrated | PASS: 2500→2600 적용→Finance 공유→A/B. 세대수/단위면적 readonly, 3D 미지원 유지 |
| F12 F · 금융 가정/원장 | `#/finance` · features/finance | commands→services/x1_consumer→DEV1 | 입력 hash·회계 범위·단위·월별 원장 | Integrated | PASS: 손익562/차입300/현금192의 합성 oracle, 실제 PF 타당성 아님 |
| F13 F · A/B 비교 | Finance · features/scenario-comparison/ScenarioComparison.tsx | X1 comparison · services/x1_consumer/comparison.py | 동일 Site·기간·범위·단위, B−A | Integrated | PASS: 물량 변경 포함 개발안 비교, 변경 필드와 미지원 IRR/DSCR 표시 |
| F14 D · 판단·메모 | `#/decision` · features/decision-brief/DecisionBrief.tsx | 현재 세션 계산 소비, 일반 판단 저장은 FE | 동일 탭 임시 판단/sessionStorage | Integrated | PASS: 현재 조건 보류·메모, 법적/금융 승인 아님. 전체 복원/이전 판단 비교 미수락 |
| F15 MB1/M · 관리 등록·목록 | Decision→명시 등록, `#/manage/:pid` | `/api/management/projects` · management/http.py/service.py | 불변 기준계획v1·별도 관리 ID | Integrated | BLOCKED: backend/FE 계약 PASS, 이번 제안 등록 UI 미실행. #213 DB를 중복 개발하지 않음 |
| F16 M · 관리 일정/PF | 관리 일정 탭 · ProjectManagement.tsx/ManagementEditors.tsx | `/milestones`, `/milestones/:id`, `/pf-schedule`, `/baselines` | 관리 저장소, 판본 충돌·변경 이력 | Integrated | PASS: 일정 취소·수정·기준 보존·복귀 초점. PF/기준일 개정 UI 별도 |
| F17 M · 업무 위험 | 관리 위험 탭 · RiskCreateForm.tsx/ManagementEditors.tsx | `/risks`, `/risks/:id`, `/history` | 위험 cause/owner/due/조치/종료근거·일정 연결 | Integrated | PASS: 수정/오류 보존/원인 일정/초점. 직접 등록은 #211 재사용, 이번 등록 양성 UI 미실행 |
| F18 M · 실적/전망 | 관리 자금 탭 · management-comparison.ts/finance-api.ts | `/actuals`, `/forecast`, `/financial-comparison`, `/calculations` | 월·계정·원 단위 null/0, baseline/forecast 별개 | Integrated | PASS: 실제 0·조회·사업격리·stale·재계산. 총사업비/실적 합산 미지원 유지 |
| F19 M · 등록 당시 판단 | 관리 '등록 당시 근거 보기' · ProjectManagement.tsx | `/registration-decision` · service.py | 저장된 판단 스냅샷 readonly, captured/unsupported 구분 | Integrated | BLOCKED: 계약/연결 존재. fixture 미지원 분기만 관찰, captured 재열람 양성 추가 필요. 과거 검토 workspace 다시 열기는 비활성 유지 |
| F20 P32 · 시장 근거/가격 채택 | 후보/Finance · features/market/MarketDialog.tsx | `/api/p32/market-evidence`, `/market-price/preview`, `/market-price/apply` | 시장 evidence·확인 token·Site/판본 binding·선택 가격 | Integrated | BLOCKED: 관련 회귀 PASS, 승인 가격의 실제 UI 채택/복귀 추가 수락 |
| F21 P33 · 역산 | Finance 추가 검토 · features/risk/ReverseUnderwriting.tsx | `/reverse/baseline`, `run/result/cancel/apply` · p33.py | 동일 baseline·operation·후보 hash, 독립 대안 | Integrated | FAIL: 257개 최대 그리드 동시 계산 6초 예산 초과. 기능 이월/성능 해결 필요 |
| F22 P34 · 판매/수납 시차 | A/B 확장 · features/scenario-comparison/SalesTiming.tsx | `/sales-timing` · services/x1_consumer | 가정 수납 프로필·기존 기준 결속 | Integrated | BLOCKED: 회귀와 정적 연결, 이번 판매 시차 UI 양성 미실행 |
| F23 P35 · 기업 심사 기준 | Finance/Decision · features/corporate-policy | `/policy/evaluate` · server.py | 사용자 프로필·조건·단위/범위, 법적/대주 승인 아님 | Integrated | BLOCKED: 정책 단위/HTTP 회귀, 실제 전 경로 미수락 |
| F24 #215 · 복합 스트레스 | Finance 조건 확인→Decision · features/fixed-stress | `/fixed-stress` · services/x1_consumer/fixed_stress.py | 직접 공사비+10%·수납+3개월, 원본 불변·출력 binding | Integrated | PASS: 일부 지연 미지원/기간 밖 차단/Decision 전달. 양성은 단위·HTTP 근거, 이번 실제 UI 미실행 |
| F25 투자검토 Excel | Finance/Decision · features/investment-export | `/investment-export/generate`, `download`, `cancel` · investment_export.py | 실제 XLSX bytes·hash·시트·동일 판본 | Integrated | PASS: 실제 다운로드/문자열 메모/취소/stale. 실사업 문서 수락 아님 |
| F26 금융 민감도 | Finance 추가 검토 · features/risk/RiskWorkspace.tsx | `/risk/baseline`, `run/result` · risk.py | operation/baseline·시나리오별 계산 | Integrated | BLOCKED: HTTP 회귀 PASS, 이번 전체 UI 미실행. 업무 위험과 다른 서비스 |
| F27 비율 진단 API | `api.ts` diagnoseRatio, 제품 consumer 미확인 | `/api/b2/evaluate` · screening_adapter/service.py | 제한된 evidence 진단, Rule 활성화 안 함 | Backend-only | NOT INCLUDED: 실제 사용자 기능 통합으로 계산하지 않음. 내부/연구 소비와 제거 가능성 별도 조사 |
| F28 SP2/디자인 preview | labs/spatial-reference, previews, 별도 `sp2.html` | `/api/atlas/sp2-synthetic-reference` 환경 격리 | 합성 도형/디자인 재현 | Intentional | NOT INCLUDED: 제품 진입점 미도달 후보를 임의 삭제하거나 실사업 지도 PASS로 삼지 않음 |

이 표는 검토 단위를 묶은 사전 감사다. 미실행 상태·미사용 export·전체 BE 서비스·CSS 의미 중복까지 완전 증명한 표가 아니며 원본 I1의 세부 계약을 대체하지 않는다. 공백은 최종 동결 SHA에서 수락하거나 승인된 이월로 명시해야 한다.
