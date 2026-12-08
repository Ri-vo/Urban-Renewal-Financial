# #271 전역 미사용 코드 정적 감사 (2026-12-08)

기준: `claude/387-contract-unification`에 최신 `origin/main`(#269·#270 종료분, #382 병합분 포함)을 병합한 상태. #247은 이 브랜치의 PR #417이 부분 처리 중이며 아직 병합 전이다. 선행 작업이 끝난 뒤 한 번 더 확인해야 한다.

## 방법과 범위

- 도구: `vulture --min-confidence 60`을 `services/`·`domain/`에 실행(시험 파일 제외). 결과 69줄 중 `unused import` 0건, `unused function/class` 약 22건, 나머지는 `prec`(Decimal 컨텍스트 속성)·`handle_starttag`(HTMLParser 재정의)·`close_connection`(http.server 속성)처럼 도구가 오탐하는 항목이다.
- 후보마다 저장소 전체(`git ls-files '*.py'`)에서 정의 파일 밖 참조를 시험 / 도구·연구(`experiments/`·`tools/`·`urban-renewal-data/`) / 제품으로 나눠 세었다(`\b이름\b` 정규식, 동적 import·`getattr`·등록형 라우팅은 별도로 확인하지 않았다).
- 의존성: `requirements*.txt`의 패키지가 실제로 import되는지 확인했다. 모두 사용 중이다(`python-dotenv`는 `experiments/p33-data-acquisition`, `pyshp`는 `services/source_geo/normalize_sgis.py`, `XlsxWriter`·`keyring`·`cryptography`는 각 1곳).
- 이 감사는 프런트엔드(TypeScript)와 환경변수 전수는 다루지 않았다.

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
- 남은 일: #247 병합 후 같은 명령으로 재실행, `lookup_designations`·`management.Store`·`normalize_record`는 각 담당자 확인 후 삭제 여부 결정.

재현: `python -m vulture services domain --min-confidence 60 --exclude "*/tests/*,*/test_*.py"` 후 위 정규식으로 참조 분류.
