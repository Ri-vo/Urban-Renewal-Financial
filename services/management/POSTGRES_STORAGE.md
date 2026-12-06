# 사업관리 PostgreSQL 저장소 v1

Notion [영속 저장소 및 통합 수락 후속](https://app.notion.com/p/07208021f040828a9e2a0161e0f8a38a)의 첫 적용 범위다.

- Business DB에 사업등록, 기준·전망 판본, 변경 이벤트를 별도 테이블로 저장한다. 나머지 서비스 상태와 기존 근거 결속은 호환을 위해 사업별 JSON으로 보존한다. Source & Geo 및 Vector DB에는 적용하지 않는다.
- 등록 요청의 기존 동등성 규칙으로 멱등성과 409를 보존한다. FK를 사용하지 않는다. 과거 기준계획과 변경 이벤트에 대한 수정은 어댑터에서 거부한다.
- 기존 서비스가 전체 상태를 참조하므로 테이블 잠금으로 저장소 트랜잭션을 순차화한다. 변경된 사업만 기록하지만 읽기는 전체 상태를 읽는다. 대규모 적재나 장시간 외부 호출을 포함한 쓰기에는 별도 설계가 필요하다.
- 런타임에서는 마이그레이션을 실행하거나 저장소를 자동으로 연결하지 않는다. 운영 적용 시 마이그레이션용과 앱용 역할을 분리하고, 앱 역할에는 과거 기록의 UPDATE/DELETE를 부여하지 않는다.

## 격리 검증

빈 일회용 PostgreSQL 17 데이터베이스에 대한 연결만 PEAK_TEST_POSTGRES_DSN으로 제공한다. 비밀번호를 저장소나 로그에 기록하지 않는다. 아래 테스트가 0001–0003 마이그레이션을 트랜잭션으로 적용한다. 운영 데이터베이스에서는 실행하지 않는다.

    python -m pip install -r services/management/requirements-postgres.txt
    python -m unittest services.management.test_postgres_repository

테스트 DB에만 적용한 경우 일회용 환경을 폐기하면 된다. 실제 데이터가 생긴 운영 저장소의 롤백은 이전 앱 구성으로 전환하고 DB를 보존하는 절차와 사전 백업 복원을 별도로 검증한 뒤 승인한다.

## 앱 연결 준비와 권한 분리

- 격리 환경에서 0001, 0002 및 0003을 순서대로 각각 트랜잭션으로 적용한다. 0002는 역할 생성 권한과 대상 객체의 권한을 부여할 수 있는 관리 계정으로 PostgreSQL 클러스터마다 한 번만 실행한다. 이미 같은 이름의 역할이 있으면 중단하므로 소유권과 멤버십을 확인한 뒤 진행한다.
- 승인된 앱 로그인 계정에만 peak_management_app 멤버십과 대상 DB CONNECT 권한을 부여한다. 앱 로그인은 스키마나 테이블의 소유자가 아니어야 한다. 판본과 이력에 UPDATE/DELETE 권한이 없다.
- 앱 시작 환경에 비밀 경로로 URF_MANAGEMENT_POSTGRES_DSN을 주입하고, python -m services.management.postgres_server --port 8767로 실행한다. 이 프로세스는 루프백에만 바인딩한다. DSN이 비어 있으면 기존 503 동작을 유지한다.
- 잠금 대기 2초 및 SQL 문 실행 15초를 넘기면 PostgreSQL이 요청을 중단하고 트랜잭션을 롤백한다. HTTP 계약은 기존 management_operation_failed 503을 반환한다.
- 운영 전환 전에는 업무 데이터로 복원 및 앱 중지·재시작 절차를 검증한다. 롤백은 PostgreSQL 앱 프로세스를 중지하고 기존 앱 시작 설정으로 되돌린 뒤 Business DB를 보존한다.

## 0003 익명 워크스페이스 소유권

0001–0002 이후 0003_workspace_ownership.sql을 관리 계정으로 트랜잭션 적용한다. 기존 행은 빈 workspace_id에 남으며 공개 쿠키로 접근할 수 없다. 모든 프로젝트·기준·전망·이력 읽기는 선택된 서버 검증 workspace_id로 제한된다. 동일 proposal_id는 서로 다른 워크스페이스에서 독립 등록할 수 있다. 기존 테이블 잠금에 필요한 UPDATE grant는 유지하고 소유권 변경은 불변성 트리거로 차단한다. 서버가 트랜잭션에 set_config로 바인딩한 소유권을 기준으로 기존 저장소 필터와 DB RLS를 중첩 적용한다. 별도 사용자 DB 계정은 만들지 않는다. 앱 역할에는 BYPASSRLS 또는 객체 소유권이 없어야 한다. scope를 설정하지 않는 앱은 RLS로 모든 업무 행을 볼 수 없다. 이전 버전 앱은 RLS로 업무 행에 접근하지 못하지만 다른 공개 API 경계가 호환되지 않으므로 롤백 시 외부 ingress를 먼저 닫고 호환되는 소유권 버전으로만 복구한다.


## 0004 일정·위험·실적 분리 테이블 (#234)

기존 #234의 복사·동시 기록·조회 전환을 0003 워크스페이스 소유권 이후에 적용한다. 기존 JSON·판본·재무·판단·이력은 보존한다. 기본 설정은 기존 저장 경로이며 운영 DB 적용은 별도 승인 사항이다.

- 마이그레이션 소유자가 0001 → 0002 → 0003_workspace_ownership.sql → 0004_schedule_risk_actual.sql 순서로 트랜잭션 적용한다. 다섯 테이블에도 부모 project의 RLS 소유권을 적용하고 앱에는 SELECT/INSERT/DELETE만 부여한다. 서비스 계정이 owner/superuser/BYPASSRLS이면 시작 검사가 거부한다.
- 승인된 격리 연결 `PEAK_MANAGEMENT_BACKFILL_DSN`과 대상 `PEAK_MANAGEMENT_BACKFILL_WORKSPACE`(64자 서버 검증 scope, 생략 시 기존 로컬 빈 scope만)로 `python -m services.management.backfill_business_tables`를 실행한다. 모든 workspace를 자동 순회하지 않는다. 재실행은 멱등이고 기존 행 불일치 시 전체 복사가 롤백된다.
- 모든 쓰기 프로세스를 정지한 뒤 복사·대조한다. 전환 중 같은 DB에 이전 writer와 mirror writer를 혼합하지 않는다. `URF_MANAGEMENT_MIRROR_BUSINESS_TABLES=1`은 기존 JSON과 분리 테이블을 동일 트랜잭션으로 기록한다. 활성화 전 기존 행의 일치를 검사하며 불일치 시 중단한다.
- `URF_MANAGEMENT_READ_BUSINESS_TABLES=1`은 mirror도 활성화한다. 기존 사업별 읽기 snapshot과 workspace 필터를 유지하고, 선택한 사업의 일정·위험·실적만 분리 테이블에서 읽는다. 검증에 필요한 해당 사업 이력은 조회하지만 응답에서 요청하지 않은 이력을 노출하지 않는다. 다른 workspace/사업의 테이블 전체를 대조하지 않는다.
- 롤백은 모든 writer를 정지하고 기존 JSON과 이력의 동등성을 확인한 뒤 두 flag를 끄고 기존 호환 앱으로 재시작한다. JSON과 분리 테이블은 삭제하지 않는다. 다시 켜기 전 비동기 구간의 원본을 복사·대조한다. 이전의 workspace 비호환 앱으로 복귀하지 않는다.
- 일정·위험·실적은 새 테이블에서, 재무·판단·근거 결속 및 과거 월별 수정은 기존 payload/불변 이력에서 복원한다. 별도 재무·판단 테이블 구현으로 확대하지 않는다.

검증 SQL `migrations/verify_0004.sql`과 `PEAK_TEST_BACKFILL_DSN`을 사용하는 테스트는 빈 일회용 DB에서만 실행한다. 운영 DB에는 자동 마이그레이션/복사/전환을 하지 않는다.
