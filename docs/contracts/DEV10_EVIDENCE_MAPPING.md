# DEV10-01 근거 Reader 데이터 매핑

기준 main: `b04c0a2f8eea67f25bcf078d3aec2bd1afd673b5`.
요구사항: [DEV10](https://app.notion.com/p/949974d21a6d83e88049017df0bebbe4),
[P16](https://app.notion.com/p/5ac974d21a6d8310b09901deac5d506b),
[P27](https://app.notion.com/p/415974d21a6d8124b2f6cf73a40ae895).

## 범위

이 변경은 기존 Session/DataEvidence를 Reader에서 소비하기 위한 비UI 변환과 회귀만 추가한다.
신규 서버/API/schema, 디자인 채택, Reader 화면/라우팅, 법률 적용 검증은 포함하지 않는다.
기존 React 컴포넌트·공용 CI·팀원 코드는 수정하지 않는다. 선행 변경은 기준 main에 포함돼 있어 cherry-pick하지 않았다.

## 필드 대조

| P16 필드군 | 현행 코드/API | 지원·누락 | 소비자 처리 / 후속 소유 |
| --- | --- | --- | --- |
| Identity | mapping.site_id/site_version, request.plan/scenario | 로컬 식별자 지원, 공식 crosswalk 미검증 | 선택 Site ID/버전이 유일하게 일치하는 행만 사용. 공식 동일성 생성 금지 |
| Source | records[].fields[].evidence.source_id/source_url/source_record_id | B1 nullable 필드, TS looseObject로 보존; 개별 확장 필드 형식은 추가 확인 필요 | 문자열·HTTP(S) URL만 투영. URL은 원문 확보·권한 검증 아님 |
| Version | source.source_version/snapshot_id, evidence.source_version/reference_date/retrieved_at | 자료 버전·날짜 지원, 법적 효력/인가판본 계보 미지원 | envelope 버전을 개별 문서 판본으로 대체하지 않음. 법적 판본 null; L1–L4/생산자 후속 |
| Scope | evidence.spatial_scope, claim.axes.*.scope | 텍스트 설명 지원, 관할·전체 PNU·법정 대지·예외 적용 결속 미검증 | 설명 그대로 보존; 인접을 중첩/법적 적용으로 승격 금지 |
| Applicability | claim.legal_rule_active=false / legal_threshold=null, legal_applicability reason/action | Rule OFF·needs_expert 지원 | 문서 관측값과 독립. 실제 적용 가능한 정량 상한 없음 |
| Calculation | field.value/evidence.status/unit, calculation_state | 관측값·명시 0/null 및 계산 상태 지원 | 0/null 구별; Run·금액·Delta 복사 안 함. 계산은 법적 승인 아님 |
| Reason | source.state, Claim state/reason | 원천 실패 지원, 문서별 404/denied/conflict/retired 응답 미지원 | source auth_error를 개별 문서 denied로 변환하지 않음. 문서 접근 not_verified; 후속 공급 계약 필요 |
| Action/Return | axis.next_action, Session/event/Site/snapshot/Plan/Scenario | 다음 실사 문구 지원; Reader route/scroll/focus 미구현 | context identity 변경 시 stale 반환. 브라우저 Back·메모/필터/스크롤·포커스 수락은 DEV10 후속 |
| Rights | claim.usage_rights, source/evidence limitations | envelope 사용권 문구 지원, 문서별 허가 미검증 | documentPermission=unknown. 원문 복제·첨부 허가 추정 금지 |

근거: `frontend/src/contracts.ts`, `services/data_adapter/schema.json`,
`services/x1_consumer/claims.py`, `frontend/src/state.ts`, `frontend/src/features/site-selection/CandidateSelection.tsx`.
Claim catalog의 source 배열은 여러 행의 근거를 집계하므로 특정 Site 문서 근거로 그대로 사용하지 않는다.
상충 판본의 병합·날짜순 자동 적용·법적 PASS는 지원하지 않는다.

## 실행과 검증 경계

`frontend`에서:

```powershell
npm run typecheck
node --import tsx --test tests/evidence-reader.test.ts
npm test
npm run build
```

합성 Session으로 3개 진입 맥락, 관측 0/법적 null, cross-Site 필드 누출 방지,
중복 identity 차단, snapshot/event/Plan/Scenario 변경, URL 미확보·위험 스킴 차단을 검사한다.
새 테스트는 명시 명령으로 실행한다. 기존 npm test/CI 목록에 자동 등록됐다고 주장하지 않는다.

D6 승인 TSX와 최종 시각 인계 전에는 Reader 최종 UI를 정하지 않는다.
P27 A1–A10 전체 브라우저 수락, F1–F5, 원문 404/권한 검사, 접근성·1440px 캡처,
과거 Brief 스냅샷 열람 및 원래 맥락 복귀는 후속 작업이며 본 변경의 PASS가 아니다.
DEV10 전체 Done=false. 법적 Rule OFF 및 실제 PF 미판정 유지.
