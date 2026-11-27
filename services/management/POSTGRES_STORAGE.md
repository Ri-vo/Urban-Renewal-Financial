# 사업관리 PostgreSQL 저장소 v1

Notion [영속 저장소 및 통합 수락 후속](https://app.notion.com/p/07208021f040828a9e2a0161e0f8a38a)의 첫 적용 범위다.

- Business DB에 사업등록, 기준·전망 판본, 변경 이벤트를 별도 테이블로 저장한다. 나머지 서비스 상태와 기존 근거 결속은 호환을 위해 사업별 JSON으로 보존한다. Source & Geo 및 Vector DB에는 적용하지 않는다.
- 등록 요청의 기존 동등성 규칙으로 멱등성과 409를 보존한다. FK를 사용하지 않는다. 과거 기준계획과 변경 이벤트에 대한 수정은 어댑터에서 거부한다.
- 기존 서비스가 전체 상태를 참조하므로 테이블 잠금으로 저장소 트랜잭션을 순차화한다. 변경된 사업만 기록하지만 읽기는 전체 상태를 읽는다. 대규모 적재나 장시간 외부 호출을 포함한 쓰기에는 별도 설계가 필요하다.
- 런타임에서는 마이그레이션을 실행하거나 저장소를 자동으로 연결하지 않는다. 운영 적용 시 마이그레이션용과 앱용 역할을 분리하고, 앱 역할에는 과거 기록의 UPDATE/DELETE를 부여하지 않는다.

## 격리 검증

빈 일회용 PostgreSQL 17 데이터베이스에 대한 연결만 PEAK_TEST_POSTGRES_DSN으로 제공한다. 비밀번호를 저장소나 로그에 기록하지 않는다. 아래 테스트가 0001 마이그레이션을 트랜잭션으로 적용한다. 운영 데이터베이스에서는 실행하지 않는다.

    python -m pip install -r services/management/requirements-postgres.txt
    python -m unittest services.management.test_postgres_repository

테스트 DB에만 적용한 경우 일회용 환경을 폐기하면 된다. 실제 데이터가 생긴 운영 저장소의 롤백은 이전 앱 구성으로 전환하고 DB를 보존하는 절차와 사전 백업 복원을 별도로 검증한 뒤 승인한다.

## 앱 연결 준비와 권한 분리

- 격리 환경에서 0001과 0002를 순서대로 각각 트랜잭션으로 적용한다. 0002는 역할 생성 권한과 대상 객체의 권한을 부여할 수 있는 관리 계정으로 PostgreSQL 클러스터마다 한 번만 실행한다. 이미 같은 이름의 역할이 있으면 중단하므로 소유권과 멤버십을 확인한 뒤 진행한다.
- 승인된 앱 로그인 계정에만 peak_management_app 멤버십과 대상 DB CONNECT 권한을 부여한다. 앱 로그인은 스키마나 테이블의 소유자가 아니어야 한다. 판본과 이력에 UPDATE/DELETE 권한이 없다.
- 앱 시작 환경에 비밀 경로로 URF_MANAGEMENT_POSTGRES_DSN을 주입하고, python -m services.management.postgres_server --port 8767로 실행한다. 이 프로세스는 루프백에만 바인딩한다. DSN이 비어 있으면 기존 503 동작을 유지한다.
- 잠금 대기 2초 및 SQL 문 실행 15초를 넘기면 PostgreSQL이 요청을 중단하고 트랜잭션을 롤백한다. HTTP 계약은 기존 management_operation_failed 503을 반환한다.
- 운영 전환 전에는 업무 데이터로 복원 및 앱 중지·재시작 절차를 검증한다. 롤백은 PostgreSQL 앱 프로세스를 중지하고 기존 앱 시작 설정으로 되돌린 뒤 Business DB를 보존한다.

## 0003 스키마 초안

0003은 일정, 일정 기준판본, 선후행, 위험, 월별 실적의 별도 테이블을 준비한다. 첫 저장소는 여전히 이 상태를 사업 JSON과 기존 이력에서 읽는다. 검증용 SQL은 배포 순서에 포함하지 않는다.

빈 일회용 PostgreSQL에 0001과 0003을 적용하고 psql -X -v ON_ERROR_STOP=1 -f services/management/migrations/verify_0003.sql 로 제약을 확인한다. 장기적으로는 같은 프로젝트 내 참조와 선후행 순환을 서비스에서 검증한다. 월별 실적은 가장 최근 revision의 행만 한 묶음으로 읽는다. 분리 테이블을 읽는 코드와 기존 JSON 전환·동등성 검증은 별도 변경이다.

### 기존 사업 데이터 복사 검증

PEAK_MANAGEMENT_BACKFILL_DSN에 승인된 격리 대상의 연결 정보를 제공한 뒤, python -m services.management.backfill_business_tables로 실행한다. 0001과 0003이 먼저 적용되어 있어야 한다. 저장소와 같은 트랜잭션 잠금을 사용해 기존 사업 JSON과 변경 이벤트를 읽고, 새 테이블의 모든 행을 기대값과 대조한다. 같은 스냅샷의 재실행은 안전하고, 원래 데이터와 다른 행이 있으면 이전 쓰기까지 롤백한다. 이 도구는 전환 중 일회성 복사 및 검증용이며, 지속 동기화에는 사용하지 않는다.

일정과 기준판본, 위험 및 월별 현재값을 복사한다. 과거 월별 수정 기록은 기존 변경 이벤트에 남긴다. 과거 월별 비교 기준은 원본에 없을 수 있으므로 새 테이블에 추정해서 생성하지 않는다. 앱은 아직 기존 JSON을 읽고 쓰므로 API 전환과 기존 저장소 폐기는 별도 구현과 검증이 필요하다.

PEAK_TEST_BACKFILL_DSN을 빈 별도 테스트 DB로 지정한 뒤 python -m unittest services.management.test_business_backfill 로 복사·재실행·불일치 롤백을 검증한다.
