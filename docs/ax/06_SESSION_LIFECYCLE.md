# AX 기술 지식 기반 — 06 세션 생명주기와 실행 안전 경계

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

- 검토 기준: main `76e706c9614c9d5b68228ed43f7fda69ba50ee48` (2026-12-08 KST).
- 상태: 주요 서버·세션 함수의 정적 검토. 실제 API 실행/운영 검증 또는 #407 신규 구현 아님.
- 함께 읽기: [기능 지도](01_FUNCTION_MAP.md), [API 실행 계약](02_API_CONTRACTS.md), [Review API 계약](../../services/review_ui/API_CONTRACT.md).

## 1. 세션의 소유권

`AlphaAccess.authorize` → `Review Handler.parse_request` → `Handler.store()` → workspace별 `SessionStore`.

| 경계 | 현재 구현 |
| --- | --- |
| 인증 | 서명된 workspace cookie와 ingress proxy token, host/origin 검증. scope header 자체는 권한 증명이 아니다. |
| stale tab 방지 | 쓰기와 지정된 세션/management/market/disclosure 조회에 X-Peak-Workspace-Scope 일치 필요. 불일치 workspace_changed 409. |
| store 격리 | Handler.store()가 인증된 workspace의 store를 선택한다. 다른 소유자의 세션 ID는 해당 store에 없으므로 조회 실패. |
| 수명 | SessionStore는 단일 프로세스 메모리 기반. idle store 제거 및 요청 lease가 존재. 지속적인 DB 저장 또는 재시작 후 복원을 보장하지 않는다. |
| 용량 | alpha MAX_RESIDENT_STORES=64, MAX_SESSIONS_PER_WORKSPACE=16, MAX_ACTIVE_REQUESTS=8. 일반 store 기본 max_sessions=128, max_commands=512, max_jobs=64. 실제 서버 부하·운영 설정 실측은 별개. |

소스: [alpha_access.py](../../services/review_ui/alpha_access.py), [server.py:67-138](../../services/review_ui/server.py#L67), [server.py:275](../../services/review_ui/server.py#L275), [sessions.py:15](../../services/x1_consumer/sessions.py#L15).

LLM 도구 registry는 위 인증 이후의 서버 권한 안에서 실행할 것을 권장한다. cookie, proxy token, 비밀키, 원시 workspace credential을 모델에 전달하지 않는다. 세션 ID는 권한 그 자체가 아니다.

## 2. 식별자 및 판본

| 식별자 | 위치 / 생성 | 의미 |
| --- | --- | --- |
| session_id | SessionStore._insert: uuid4().hex | store 내 Pipeline의 생명주기 |
| event_version | store._events, 최초 0 | 기록된 command마다 증가. 입력 변경만 의미하지 않음 |
| revision | view.revision, Session._check | 입력/검토 상태 변경 버전. 계산 명령마다 증가하는 값이 아님 |
| request_sequence | Session.sequence, begin에서 증가 | 계산 순서와 ticket 수락 검증 |
| operation_id | 호출자 명령 키 | 동일 payload 재시도 식별자. 인증 토큰 아님 |
| job_id | begin 시 store 생성 | 개별 계산 ticket 연결 |
| snapshot_id / source_version | view.source / view.snapshot_id | 선택 원천 및 판본 결속 |
| site_id / site_version | mapping과 source record | 사업지 정체성 및 출처 경계 |
| plan_id/version, scenario_id/version | request.plan / scenario | 개발안·재무 입력 결속 |
| run_id | risk.baseline_reference | session_id + event_version + run context 해시. 기존 서버 결과에서 생성 |

Risk/P33의 baseline은 실제 서버의 current view를 기준으로 만든다. run_id만 복사하거나 사용자/LLM이 임의로 baseline 수치를 구성하지 않는다. [risk.py:267](../../services/x1_consumer/risk.py#L267), [sessions.py:110-141](../../services/x1_consumer/sessions.py#L110).

## 3. 입력·계산 상태의 변화

```text
선택 원천 inspect → source/site/snapshot 확인 → SessionStore.create
    → view.request + revision, event_version=0
    → edit/adopt/undo/restore (기존 검증 및 입력 변경 경로)
    → 결과 무효화 / stale
    → begin 또는 calculate → ticket + owned snapshot
    → Pipeline.execute (Screening 및 Finance)
    → binding/sequence/revision/source/PF 근거/ticket 재검증
    → accept → current result 또는 abort → error
    → command 결과 반환 + event_version 증가
```

- Session.view는 request/result/quantity_result, calculation_state, calculation_status, finance_safety를 제공한다. Pipeline.view는 screening과 claim_boundary를 추가한다.
- Session._record_edit는 새 request의 binding을 확인하고 기존 입력을 history에 넣은 뒤 revision을 올리며 pending/current를 제거한다. undo 역시 이전 입력을 복원하되 버전을 다시 부여하고 계산을 무효화한다.
- Session.begin은 ready/missing_fields/partial 원천만 허용한다. 이전 current 결과를 지우고 ticket을 생성한다. 따라서 원본 세션에서 계산을 실행하는 행위는 읽기 전용 후보 검산이 아니다.
- Pipeline.begin은 PF 결속 확인 및 screening_input을 요구한다. execute는 screening snapshot binding과 Finance ticket을 사용한다. accept는 screening_service.accept와 Session.accept를 거쳐 결과를 수락한다.
- Pipeline.view는 기존 결과의 PF 근거가 변경되거나 사용할 수 없으면 반환 view의 result를 제거하고 stale 상태로 표현할 수 있다.
- 법적 상태 needs_expert 및 mapping_verified/finance_is_legal_approval/actual_project_verified의 기존 경계를 우회하지 않는다.

소스: [session.py:285-318](../../services/x1_consumer/session.py#L285), [session.py:614-675](../../services/x1_consumer/session.py#L614), [pipeline.py:123-199](../../services/x1_consumer/pipeline.py#L123).

## 4. 명령 실행·동시성·재시도

SessionStore.command는 body를 복사하고 digest fingerprint를 계산한다. (session_id, operation_id) 단위 _inflight에서 동일 요청을 기다리게 하고 다른 fingerprint는 409로 차단한다.

_command는 lock 안에서 operation별 정확한 field 집합과 revision을 검증한다. 기존 명령 키는 같은 fingerprint에 한해 저장된 응답을 돌려준다. 이 응답은 과거 시점의 envelope일 수 있으므로 최신 상태가 필요하면 별도 get으로 확인한다. 재시도마다 새 operation_id를 발행하면 중복 방지가 깨질 수 있다.

계산 시 Pipeline._execution_snapshot은 history를 제외한 입력/상태를 복사하고 screening_service는 공유한다. lock 밖에서 계산한 뒤, lock 안에서 동일 pipeline과 pending ticket을 확인해 결과 관련 필드만 반영한다. 현재 입력 및 Undo history를 detached snapshot으로 덮어쓰지 않는다. outdated_job은 409.

_record_command는 event_version을 증가시키고 Risk/Fixed Stress group을 비우며 결과를 fingerprint와 함께 기록한다. 계산 실패는 Pipeline.abort를 통해 계산 상태/오류로 표현될 수 있다. HTTP 200만으로 성공을 단정하지 않는다.

소스: [sessions.py:287-445](../../services/x1_consumer/sessions.py#L287), [pipeline.py:114](../../services/x1_consumer/pipeline.py#L114).

## 5. 기능별 부작용과 적용 경계

| 작업 | 기준안 입력 | 기타 상태 | 승인 |
| --- | --- | --- | --- |
| source/market/공시 조회 | 유지 | 원천 조회 | 읽기 권한 |
| benchmark recommend | 유지 | 추천 결과 | 적용 전 확인 |
| market/PF preview | 유지 | 후보/토큰 반환 | 적용 전 확인 |
| Risk / Fixed Stress | 유지 | 분석 group 등록 | 실행 조건 제한 |
| P33 run | 유지 | reverse operation 및 후보 저장 | apply 전 확인 |
| P33 apply | 유지 | **새 대안 세션** 생성 | confirmed + candidate_hash + baseline |
| market/PF/benchmark apply | 변경 | revision/event 증가 및 결과 무효화 | 기존 전용 검증 |
| 일반 edit/undo/restore | 변경 | 기존 상태 계약 | 사용자 의도 확인 |
| calculate | 유지 | current Run/event 변화 | preview와 구분 |

P33 apply는 baseline을 다시 확인하고 후보를 별도 Pipeline으로 구성해 _insert한다. 동일 operation의 재적용은 기존 대안 세션을 반환할 수 있으나 그 대안의 event_version이 변경되면 409. 기존 기준안을 수정하는 공통 AX apply로 P33을 그대로 호출해서는 안 된다.

소스: [p33.py:130-202](../../services/x1_consumer/p33.py#L130), [market adoption](../../services/market_intelligence/adoption.py), [PF adoption](../../services/review_ui/pf_adoption.py), [benchmark dispatch](../../services/review_ui/construction_benchmarks.py#L462).

## 6. #407 설계 시 적용할 가이드 (착수 전 제안)

1. 실행 시작 시 서버가 workspace와 현재 session을 결정하고 revision/event/source/plan/scenario 정보를 보유한다. 모델에는 업무에 필요한 최소 입력만 제공한다.
2. 등록된 도구만 실행한다. 조회와 복사된 후보 검산을 우선하며, 기존 SessionStore.command의 calculate/edit를 후보 미리보기로 사용하지 않는다.
3. 대안 검산은 P33.evaluate_candidate 및 Pipeline snapshot 패턴을 참고하되 해당 전용 입력 변환이나 내부 private method를 범용 공개 계약으로 승격하지 않는다. C1/Finance 계산과 Screening·PF guard의 적용 차이를 확인한다.
4. 후보에 변경 전후 입력, 출처, 가정, 기준 시점, 미산정 지표를 결속한다. 사용자가 승인하기 전 canonical 입력과 기존 current Run을 유지한다.
5. 승인 시 현재 세션 및 source/판본을 다시 확인하고 기존 서버 검증 경로를 호출한다. stale이면 재검토가 필요하다. market/PF/benchmark의 서로 다른 승인 방식, P33의 fork 의미를 통일한 것처럼 취급하지 않는다.
6. 복수 필드의 일괄 preview/apply 및 원자적 변경 계약은 현재 범용 AX 기능으로 검증되지 않았다. 부분 반영 방지, 기존 관측값 유지, Undo 범위와 실패 시 동작을 #407에서 명시적으로 결정한다.
7. 전체 실행에 도구 횟수/시간/재시도 제한을 두고 작업 실패·부분 성공·미확인·미지원·stale을 분리한다. 외부 LLM 호출 중 store lock을 유지하지 않는다. 새 범용 세션/DB를 선제 구축하지 않는다.

## 7. 검증 및 남은 조사

착수 시 [tests/test_review_ui.py](../../tests/test_review_ui.py), [tests/test_x1_snapshot_ownership.py](../../tests/test_x1_snapshot_ownership.py)와 실제 변경 경로의 기존 테스트를 우선 찾는다. 테스트 파일의 전체 케이스/실행 결과는 이번 단계에서 확인하지 않았다.

필수 표적 검증 제안: 다른 workspace/session 차단, 실행 중 revision/event 변경, 동일 operation 재시도/충돌, preview 전후 canonical 입력·Run 불변, 승인된 적용/Undo/재산정, 실패 또는 미산정 상태 유지. 운영 부하·DB 활성 판본 및 frontend restore 상세 동작은 미검증이며 실제 구현과 관련된 범위만 후속 확인한다.

## 8. Standard 실제 세션·승인 경계

§6은 착수 전 가이드. [workflow](../../services/ax/workflow.py), [economics](../../services/ax/economics.py), [review](../../services/ax/review.py) 참조.

execute는 workspace 세션을 읽고 업무 종료 전 event_version 확인. 조회/후보는 canonical 입력을 수정하지 않으며 P33/Risk 작업 등록과 순수 조회는 구분한다. preliminary_apply는 구조화 confirmed=true, event_version, candidate_hash, scope, preview_intent 요구. preview 재실행, 해시/범위 확인, build_project/Pipeline 재계산과 수량·해당 Finance 결과 대조 후 store.rebind로 fork. 일정/금리 대안은 기존 P33 result/apply의 명시 승인 후 fork 및 재계산. 원본 유지. #413은 읽기 전용 산출, 사용자 가정 자연어 자동 확인 금지.

review는 live read-only, session/revision/event/source/date/input hash 및 snapshot_hash. 다른 snapshot의 탐색 결과는 reference-only, 후보 미채택/승인 참조 미노출. 새 저장 없음; Management 전체 Standard 보존 및 세션 소실 후 조회 미검증. #429는 현재값을 과거 기록으로 대체하지 않는다. Standard 승인/재계산 실제 검증 미수행.
