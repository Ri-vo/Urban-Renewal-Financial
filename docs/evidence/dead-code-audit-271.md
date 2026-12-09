# #271 전역 미사용 코드 정적 감사 (2026-12-08)

기준: `claude/387-contract-unification`에 최신 `origin/main`(#269·#270 종료분, #382 병합분 포함)을 병합한 상태. #247은 이 브랜치의 PR #417이 부분 처리 중이며 아직 병합 전이다. 선행 작업이 끝난 뒤 한 번 더 확인해야 한다.

## 방법과 범위

- 도구: `vulture --min-confidence 60`을 `services/`·`domain/`에 실행(시험 파일 제외). 결과 69줄 중 `unused import` 0건, `unused function/class` 약 22건, 나머지는 `prec`(Decimal 컨텍스트 속성)·`handle_starttag`(HTMLParser 재정의)·`close_connection`(http.server 속성)처럼 도구가 오탐하는 항목이다.
- 후보마다 저장소 전체(`git ls-files '*.py'`)에서 정의 파일 밖 참조를 시험 / 도구·연구(`experiments/`·`tools/`·`urban-renewal-data/`) / 제품으로 나눠 세었다(`\b이름\b` 정규식, 동적 import·`getattr`·등록형 라우팅은 별도로 확인하지 않았다).
- 의존성: `requirements*.txt`의 패키지가 실제로 import되는지 확인했다. 모두 사용 중이다(`python-dotenv`는 `experiments/p33-data-acquisition`, `pyshp`는 `services/source_geo/normalize_sgis.py`, `XlsxWriter`·`keyring`·`cryptography`는 각 1곳).
- 환경변수(2026-12-09 추가): 저장소 추적 파일에서 `os.environ`·`os.getenv`·`process.env`로 읽는 변수 89개(제품·도구 경로 48개)와 배포·CI·문서가 언급하는 변수를 맞춰 보았다. 문서·설정에만 있고 코드가 읽지 않는 것으로 보인 19개는 직접 검색 결과 모두 사용 중이었다 — `ATLAS_PARCEL_*`는 `atlas_inventory_source.py`가 읽고, `PEAK_*`·`*_DSN_FILE`·`PEAK_REVISION`은 compose·`release.sh`가 치환하며, `*_FILE` 변형은 비밀 파일 읽기 공용 처리, `PEAK_MONO`·`P32_CHECKOUT`은 환경변수가 아니라 문서 속 용어다. **삭제 확정 0건.** 코드가 읽지만 문서에 없는 앱 변수는 `URF_ALPHA_PROXY_TOKEN`·`URF_ALPHA_WORKSPACE_SECRET`(문서는 `_FILE` 형만 설명)·`URF_REDEVELOPMENT_HTTP_INTEGRATION`(프런트 통합 시험 전용) 3개다. 정규식 기반이라 변수 이름을 상수로 조립해 읽는 경우는 놓칠 수 있다.
- 프런트엔드 의존성(2026-12-09 추가): `frontend/package.json`의 14개 중 소스·시험·스크립트에서 이름으로 참조되지 않은 4개(`typescript`, `@types/react`, `@types/react-dom`, `@types/react-test-renderer`)는 컴파일러·타입 정의라 암묵적으로 쓰인다(`tsc` 통과 확인). 삭제 확정 0건. 프런트 소스의 미사용 export 감사(`ts-prune` 류)는 하지 않았다.

## 분류

| 분류 | 심볼 | 근거 |
|---|---|---|
| 사용 중(제품·연구·도구가 호출) | `calculate_run`, `parse_workbook`, `left_join_buildings`, `spatial_join`, `aggregate_market`, `housing_evidence`, `row_diagnostics`, `get_district_reference`, `active_real_rule_count` | 시험 외에 `urban-renewal-data/scripts`, `experiments/`, `tools/team_review.py` 등이 참조 |
| 시험·문서가 계약으로 쓰는 공개 API (제품 호출 없음) | `project_type_key`, `PlanSession`, `for_official`, `candidate_sites`, `ingest_opendart_disclosures`, `comparison_current`, `ViewConsumer` | 시험 1~5곳이 참조하고 `BATCH_IDENTIFICATION.md`·`x1_consumer/README.md`가 설명한다. 정적 미참조만으로 삭제하지 않는다 |
| 불확실(삭제 근거 부족) | `lookup_designations`(시험만 참조), `management.Store`·`Repository` 프로토콜(`services/management`는 PostgresRepository로 이동, SQLite `Store`는 `test_store.py`만 참조) | 소유자 확인 필요. #269(Atlas 레거시 지도) 정리 뒤 남은 시험 전용 조각일 수 있으나 증거로 확정하지 못했다 |
| 미사용 확정 후보 | `services/data_adapter/regional/normalizer.py::normalize_record` | `__init__`의 재노출 외에 호출·시험이 없다. 다만 지역 정규화 라이브러리의 공개 심볼이라 이 PR에서는 삭제하지 않고 보고만 한다 |

## 결과

- 이번 감사로 삭제를 확정한 심볼은 **없다**. 이슈의 "단순 정적 미참조만으로 동적/외부 사용 가능 코드를 제거하지 않는다"와 "안전한 변경이 불가능하면 근거를 남기고 변경하지 않아도 된다"를 따랐다.
- 이 PR(#247 처리)에서 새로 도달 불가가 된 것은 `server.py`의 `search` import 하나뿐이며 제거했다.
- **#247 변경(원천 사례 잠금 포함)을 같은 브랜치에 반영한 뒤 재실행(2026-12-09):** 69줄로 이전 결과와 완전히 같았고(줄 번호를 뺀 정렬 비교에서 추가·사라짐 0) 새 미사용 심볼은 없다. 선행 #247은 PR #417이 병합되기 전이므로 병합 뒤 한 번 더 확인할 수 있으나, 이 PR의 변경 범위에서는 결과가 바뀌지 않았다.
- 남은 일: `lookup_designations`·`management.Store`·`normalize_record`는 각 담당자 확인 후 삭제 여부 결정(증거 부족으로 이 PR에서 삭제하지 않음).

재현: `python -m vulture services domain --min-confidence 60 --exclude "*/tests/*,*/test_*.py"` 후 위 정규식으로 참조 분류.
