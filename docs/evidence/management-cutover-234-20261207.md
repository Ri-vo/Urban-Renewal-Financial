# 사업관리 #234 최신 main 통합 및 격리 PostgreSQL 수락

기준 main: a2fecafde3177d5b45cdd5ccd10305e69486220c. 기존 PR head 840a99a6e9e70d6863a5f2ab081c49d5be0682a1의 이력을 유지하고 최신 main을 merge했다. 새 중복 PR이나 저장소 재구현은 하지 않는다.

## 실제 변경

- 기존 분리 테이블·일회성 복사·동시 기록·조회 전환을 재사용한다. constructor 충돌은 workspace와 두 전환 flag를 함께 보존하고 for_workspace에도 flag를 전달해 해결했다.
- 최신 0003_workspace_ownership 이후 적용할 0004로 migration 번호를 정리했다. 다섯 자식 테이블에도 부모 project의 RLS와 제한된 앱 SELECT/INSERT/DELETE 권한을 적용한다. 전환 flag를 켜면 기존 시작 검사가 자식 테이블의 RLS·policy·비소유 앱 계정까지 확인한다.
- 복사·대조는 지정 workspace 및 선택 project ID에 한정한다. 새 read 경로에서도 일관된 읽기 snapshot·사업별 제한을 유지한다. 복사본 불일치는 자동 fallback 대신 실패한다. mirror 쓰기와 기존 JSON·판본·이력 갱신은 같은 트랜잭션이다.
- 재무 계산·판단·근거는 이미 구현된 payload/이력 저장을 보존한다. 별도 테이블을 새로 만들지 않는다. 기본 두 flag는 OFF이며 자동 운영 전환은 없다.
- 기존 PostgreSQL CI job에 별도의 두 번째 일회용 DB 서비스를 추가하고 backfill 회귀를 연결했다. 역할 생성이 서로 간섭하지 않도록 다른 PostgreSQL 인스턴스를 사용한다.

## 실제 검증 결과

Windows / Python 3.13.1 / Docker 29.8.2. 공식 postgres:17 이미지 digest sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9. 새 컨테이너 두 개의 포트는 127.0.0.1에만 게시하고 검증 후 생성한 컨테이너를 모두 제거했다. 운영 DB에는 접속하지 않았다.

- `PEAK_TEST_POSTGRES_DSN`과 `PEAK_TEST_BACKFILL_DSN`을 서로 다른 빈 일회용 PostgreSQL로 제공한 `python -m pytest services/management -q`: **51 passed**, skip 없음.
- `python -m pytest tests/test_management_reads.py tests/test_review_management_mode.py tests/test_alpha_access.py -q`: **9 passed**.
- `verify_0004.sql` 제약 검사 실행, CI YAML parse 및 최종 diff 공백 검사 통과.

실제 DB 수락 범위:

1. 0001-0004 적용, 동일 복사 재실행, 원본 JSON/HTTP 응답 동등성, 수정한 월별 보고에서 빠진 계정 부활 방지, 확인된 0과 missing NULL 보존.
2. A/B workspace별 같은 proposal 독립 등록, app 권한에서 다른 workspace의 조회/DELETE/INSERT 차단, scope 미설정 시 0행. child RLS를 끄면 보안 시작 검사 거부.
3. 같은 workspace의 다른 사업에 projection이 있어도 선택 사업 조회가 성공하고, 다른 workspace의 불일치는 선택 사업을 차단하지 않음.
4. 두 독립 프로세스의 동일 판본 수정은 성공 1건/409 1건. parent JSON 저장 후 자식 INSERT에 CHECK 오류를 주입해 JSON·이력·분리 테이블 전체 rollback 확인.
5. 새 repository/DB 연결로 사업·일정·위험·실적 재조회. 명시적 synthetic 금융 기준의 scoped_margin_after_finance 412 → 수수료 변경 후 382 독립 기대값 유지. 계산 재조회, 이후 baseline 변경·원래 X1 세션 삭제에도 등록 당시 판단/출처/입력 hash 보존, 등록 멱등 재시도 확인.

## 적용·완료 경계

이 결과는 실제 PostgreSQL을 쓴 격리 수락이며 운영 DB 활성화·업무 데이터 전환·서비스 배포를 의미하지 않는다. 운영 적용과 역할/DDL 변경은 별도 승인 게이트를 유지한다. 원격 CI·PR 병합 여부는 GitHub의 실제 결과로 기록하며 로컬 PASS를 원격 CI PASS로 대체하지 않는다. 최초 Notion의 운영 수락 조건을 이 기록만으로 임의 삭제하지 않는다.
