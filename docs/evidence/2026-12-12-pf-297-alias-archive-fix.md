# #297 시설 alias 및 대용량 원본 처리 수정 검증

2026-12-12. 기준 main `cd6d476d95109a1d90c8ac8b2ee9a98519c1c88d`, 격리 브랜치 `fix/297-facility-archive-20261212`.

## 변경

일반 원본의 같은 멤버/줄을 여러 레코드·열·차주·트랜치가 공유하면 기존 줄 alias를 적용하지 않는다. `reviewed_facility=null`, `facility_link_status=unresolved`, 사유 `ambiguous_legacy_row_alias`를 보존하며 구조화 식별자 fallback으로도 합치지 않는다. 원문·후보값·셀 좌표는 유지한다. 줄 근거에서 올바른 시설을 추정하거나 새 시설 ID를 만들지 않는다. 단일 레코드의 검토 alias는 유일한 원본 ZIP 해시가 일치해야 하며, 해시 누락/복수 판본은 `legacy_alias_source_version_unverified`로 미확정 유지한다. 명시적 보존 연구 ID의 기존 경로는 변경하지 않는다.

PF 압축 응답/입력의 기존 8,000,000 bytes 제한은 유지한다. PF 문서만 멤버당 16,000,000 bytes, 압축 해제 합계 32,000,000 bytes, 전체 ZIP 엔트리 100개, 멤버별 압축 해제 비율 100배로 제한한다. 메타데이터를 미리 확인하고 실제 읽은 바이트도 재검사하며 한 멤버씩 처리한다. 중복 이름·암호화·손상·미지원 압축과 예산 초과를 거절하고 ZIP 경로를 디스크에 추출하지 않는다. 공통 OpenDART MAX_BYTES는 변경하지 않는다.

어댑터는 `r10-a-parse-3+production.3`. 새 관측 ID로 구판과 분리하고 production.1/.2 검증 호환을 유지한다. 동결 연구 파서의 수치·검산·차단 규칙, Finance의 신규 PF 채택 차단과 계산 범위는 변경하지 않는다. 새 JSONB 필드 전달에 스키마 변경은 필요하지 않다.

## 표적 회귀

일반 표적 테스트 **83 passed, 2 skipped (8.54s)**. 별도 실제 PostgreSQL 수락 테스트 2건은 아래 임시 DB에서 모두 실행하여 **대상 총 85건 통과**했다. 최초 전치 fixture는 인식에 필요한 네 번째 라벨을 보완한 뒤 통과했고, 제품 파서 인식 규칙은 바꾸지 않았다.

새 합성 회귀는 다른/같은 차주의 복수 열 alias 거절, 정상 단일 시설 보존, 근거 해시 누락·복수 판본, fallback 거절, 문서/다운로드/합계/엔트리/압축비 한도, 중복·손상 ZIP 및 직접 어댑터 한도를 포함한다. 큰 fixture를 상시 CI에 넣지 않고 축소된 명시 예산으로 경계를 검증한다.

```text
python -B -m pytest -q -p no:cacheprovider tests/test_pf_facility_archive.py tests/test_pf_observation_preservation.py tests/test_pf_evidence.py tests/test_pf_job.py tests/test_pf_validation.py tests/test_pf_adoption.py experiments/r10-a/tests/test_parser_v3_synthetic.py experiments/r10-a/tests/test_v3_rate_precision.py experiments/r10-a/tests/test_v3_combined_borrower.py
```

## 동일 실제 원본·비운영 PostgreSQL 회귀

원본 ZIP 5개는 모두 이전 검증의 같은 파일이며 기존 manifest SHA256과 일치한다. 키·원문 ZIP/XML은 커밋하지 않는다.

| 접수번호 | 동일 ZIP SHA256 | 파서 출력 | 고유 저장·조회 관측 |
|---|---|---:|---:|
| 20240516001454 | dc65f1f40a84003df2a497f46693379db4915c15cd4b26f3597360322c3ffc27 | 761 | 761 |
| 20240814003883 | 7afabda0ef56fe5bac6b2b79312d1490035f4e144c732643ba822de6f19e98d3 | 749 | 749 |
| 20261113001082 | 7cc8b7eb4e07e920863910c467412e64a8436d404ddc735f5fce5d9001ef65cc | 2,422 | 2,422 |
| 20261113001569 | 208d31934549ce317b2ff1bb4f2c893deea16fb0e86b58269b4664cd9ec864f3 | 393 | 393 |
| 20261116001348 | fac1a1853352412f28b833098198c4f035b3ea79b08f9dd01118f4d9fd42a7c7 | 2,198 | 2,139 |

일반 original_batch→ingest 경로에서 모두 통과했다. 수정 전 8MB 한도로 거절되던 9,411,909 / 13,948,362 bytes XML도 한도 내에서 처리됐다. 총 출력 6,523개 중 동일한 parse_issue 59개는 기존 불변 저장 규칙대로 중복 제거되어 **6,464개 고유 관측**이 저장됐다. 재무 필드가 유실된 것이 아니다. 초기 검증의 출력 건수=저장 건수 가정을 이 실제 중복에 맞춰 수정했고, 최종 회귀에서 개별 고유 payload와 API 건수를 확인했다.

임시 PostgreSQL 16.16의 127.0.0.1:55497만 사용했다. 기존 두 DB 테스트가 만든 보존 연구/합성 fixture와 production.2 재처리 관측까지 **7,356개 기존 관측**의 ID·snapshot·payload 해시가 그대로 유지됐다. 새 배치 재실행은 existing만 반환하여 관측이 늘지 않았다.

전체 페이지 조회에서는 반복 스캔을 줄이기 위해 임시 DB에만 `pf.site_links(observation_id)` lookup 인덱스를 추가했다. 조회 결과·검증 규칙을 바꾸지 않는 시험용 접근 경로이며, 운영 마이그레이션이나 권한을 변경하지 않았다. 이 결과로 기본 운영 조회 성능을 검증했다고 주장하지 않는다.

기존 DB 수락 테스트: database_pipeline **1 passed (48.34s)**, existing_database_search_and_candidate_queries **1 passed (5.17s)**. 저장/재실행·불변 충돌 거절·PF HTTP 조회·읽기 역할 검증과 별도 production.3 후보 저장→읽기 API 전달을 포함한다. 같은 클러스터에서 실제 원본 5개도 새 읽기 연결로 전체 페이지를 조회했다. 원본 5개 후속 검증은 SQL/API 함수이며 별도 HTTP 운송 테스트라고 과장하지 않는다.

태영 XML `20261116001348.xml#L3468:C2~C6`의 5개 서로 다른 차주·만기는 값과 실제 열 근거를 유지하면서 시설 ID가 모두 null로 남는다. 기존 TY-SJ로 한꺼번에 묶이지 않으며 새 관측의 거짓 상충도 없다. 근거가 충분하지 않아 정확한 시설 ID까지 새로 확정한 것은 아니다. GS 단일 시설 `reviewed:YJ7-1-PF`의 90,000,000,000 KRW 관측은 기존 연결을 유지했다. 대상 셀의 새 채택은 ineligible/candidate=null로 거절됐고 읽기 역할은 INSERT/UPDATE/DELETE 권한이 없다.

## 보존·한계

검증 후 임시 서버 종료·클러스터 제거를 확인했다. 운영 DB 연결·쓰기·마이그레이션·재적재·권한 변경은 수행하지 않는다. #404와 기존 작업은 보존한다. 이번 작업은 격리 브랜치의 수정과 비운영 회귀이며 배포·운영 재적재 완료를 뜻하지 않는다. 근거 문서/로그 외 원문·키를 커밋하지 않는다.

로컬 감사 근거: `fixed-original-preparation.json`, `fixed-original-db-result.json`, `fixed-original-db-final.log`, `local-db-commands.log`. 원본 입력과 보조 실행 스크립트는 로컬 감사 폴더에만 보관한다.

최종 정리 시 main은 `382379cc6098e5352b4e7b91fb8bce841be59c61`로 전진했다. 차이는 frontend/src/features/market/GeographicMarket.tsx의 화면 변경뿐이며 PF 생산자·소비자·회귀 파일은 동일하다. 해당 main을 보존해 반영하고 PF 검증 범위를 불필요하게 확대하지 않았다.

