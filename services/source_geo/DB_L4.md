# DB-L4 시장 관측 적재

## 신규 국토부 아파트 거래 판본

신규 거래의 원천은 국토교통부 실거래 상세 API `15126468`의 보관된 XML 응답이다. 기존 `--market-capture`는 아래 DB-L4 연구 캡처의 건수와 범위를 재현한다. 신규 거래는 `--transaction-manifest`와 `--transaction-scope`로 받으며 신규 기간이나 건수를 연구 상수에 맞출 필요가 없다.

검토자가 공급자·단위·예정 수집 범위를 확인하고 보관된 manifest의 SHA-256을 별도로 대조한 뒤 아래 형식으로 범위 파일을 제공한다. 각 지역에 필요한 계약월을 모두 열거한다.

```json
{
  "source": "15126468",
  "units": {"dealAmount": "KRW_10000", "excluUseAr": "m2"},
  "manifest_sha256": "<검토한 manifest.json의 SHA-256>",
  "district_months": {"11110": ["202611"]}
}
```

```text
python -m services.source_geo.market_ingest --transaction-manifest <manifest.json> --transaction-scope <scope.json> --checkpoint <new-checkpoint.json> --report <new-report.json> --preflight
```

사전 검사는 DB 연결 없이 원본 해시, 페이지 순서·전체 건수, 실제 거래의 계약월·지역·수치 스키마를 검증한다. 성공 응답이 확인된 0건은 해당 월의 수집 증거로 보존한다. 누락되거나 실패한 페이지 및 잘못된 단위·중복 페이지는 사전 검사에서 거절한다. 공급자 행의 독립 거래 식별자는 알 수 없으므로 동일한 공개 필드가 반복되어도 원천 페이지와 순번을 유지한다.

승인된 Source & Geo 쓰기 계정으로 같은 명령에서 `--preflight`를 빼면 원천 관측과 페이지 증거가 새 해시 판본에 기록된다. 기존 시장 묶음 등록·검증 및 활성화는 별도 절차다. 다른 공급·단지·경쟁률·입주 판본과 함께 검토한 `market` 묶음을 기존 `planning_editions validate`로 검증한 뒤 승인된 경우에만 `activate`한다. 사업지별 검토 스냅샷은 [DB-L5-C](DB_L5.md)의 독립 등록·선택 경로를 사용한다. 원천 적재는 가격 승인이나 금융 적용을 수행하지 않는다.

기준: PR #216 head `8f62a1022b326636cc61243eb964a8609b1ec42e`, Source & Geo DB `source_geo`. DB-L2/L3의 판본·기본키·공간 데이터를 재사용한다. 앱 읽기 경로, Business DB, Vector DB 및 프런트엔드는 변경하지 않는다. 원천 파일과 인증정보는 Git에 포함하지 않는다.

## 스키마와 출처 계약

`migrations/0003_market_ingestion.sql`은 거래에 `district_code`, `build_year`, `correction_state`와 지역·계약일 인덱스를 추가하고 `market.regional_unsold`를 만든다. `evidence.schema_migrations`에 버전을 기록하며 기존 테이블과 공간 데이터를 보존한다. Source & Geo DB 이름을 확인한 뒤 한 번만 적용한다. 현재 실제 DB에는 롤백 사전검사 후 적용됐다.

- 상세거래 15126468은 manifest SHA별 스냅샷, `(snapshot_id, district:month:page, source-row ordinal)`을 키로 삼는다. 451개 응답의 해시·요청 지역/월·취득 시각은 `evidence.source_records`에 별도 기록한다. 75,703행을 모두 보존하며 공개 필드가 같은 행도 중복 삭제하지 않는다. 원문 필드와 P32 정규화의 계약일·전용면적·가격을 보존하고, 해제 표시는 캡처 시점 관측이다. 독립 신고 식별자·정정 이력이 없어 `correction_state=unknown`을 유지한다.
- REB 단지 15106861의 고유번호·원본 PNU는 문자열로 유지한다. 주소의 부번 보정값은 후보 속성일 뿐 공식 결합이 아니다. 청약홈 공고는 `(snapshot, 주택관리번호, 공고번호)`, 모델은 여기에 모델번호를 추가하며 앞자리 0을 보존한다.
- 청약 경쟁률은 일반·특별 원천 행과 캡처·페이지·행 순번을 보존한다. 총 69개 관측은 일반 44, 특별 11, 같은 일반 원천의 거주구분 필터 재조회 14다. 마지막 14개는 독립 공급량이 아니므로 전체 69개를 하나의 공급 집계로 더하면 안 된다. 특별공급의 원천 주택형과 모델번호는 증거 없이 자동 결합하지 않는다.
- 입주예정 703행의 기준일은 2026-06-30이며 2개의 미정 월은 NULL이다. `planned_month`와 지역 미분양의 `reference_month`는 월을 표현하기 위한 월 첫날로 저장되며 실제 일자가 아니다. 미분양 원천 스냅샷의 `reference_date`는 NULL, 원천 기준월은 메타데이터 `2026-09`다. 기존 보관된 7개 지역 선택값이며 전국 커버리지가 아니다. 명시적 0을 NULL과 구별한다.
- OpenDART XML 원본 16개는 접근 가능한 보관 경로에서 확인하지 못했다. 기존 2026-11-23 파서 검증 보고서에서 접수번호·발행사·XML 해시·당시 파서 요약 16개를 `derived_report_only`로 기록했다. 이는 부분적인 연구 요약이며 원문 XML이나 최신 공시·계약 금액에 대한 독립 증명이 아니다. 사업지 관계·계약서·수주 전체 범위를 추론하지 않는다.

## 실행과 검증

기존 `services/source_geo/requirements.txt`의 Python 의존성을 사용한다. 마이그레이션은 `psql -X -v ON_ERROR_STOP=1 -f services/source_geo/migrations/0003_market_ingestion.sql`로 한 번 적용한다. `SOURCE_GEO_POSTGRES_DSN`은 승인된 비밀 경로에서 환경에만 주입한다. 아래 경로는 보관된 로컬 자료로 지정한다. 실 API 호출은 하지 않는다.

```text
python -m services.source_geo.market_ingest --market-capture <p32-market-dir> --supply-capture <p32-v-b-final-dir> --competition <competition-capture.json> --dart-summary <d11-parser-validation.md> --checkpoint <private-checkpoint.json> --report <local-report.json> --disk-probe-argv-json <probe-argv-json> --preflight
python -m services.source_geo.market_ingest --market-capture <p32-market-dir> --supply-capture <p32-v-b-final-dir> --competition <competition-capture.json> --dart-summary <d11-parser-validation.md> --checkpoint <private-checkpoint.json> --report <local-report.json> --disk-probe-argv-json <probe-argv-json> --batch-size 30000
python -m services.source_geo.market_ingest --market-capture <p32-market-dir> --supply-capture <p32-v-b-final-dir> --competition <competition-capture.json> --dart-summary <d11-parser-validation.md> --checkpoint <separate-replay-checkpoint.json> --report <local-replay.json> --disk-probe-argv-json <probe-argv-json> --batch-size 30000 --replay
python -m services.source_geo.market_verify --market-capture <p32-market-dir> --supply-capture <p32-v-b-final-dir> --competition <competition-capture.json> --dart-summary <d11-parser-validation.md> --report <local-verify.json>
python -m unittest services.source_geo.test_market_ingest -v
```

`--disk-probe-argv-json`은 기존 IAP 방식으로 DB VM의 가용 바이트 정수만 반환하는 명령과 인자를 담은 JSON 배열이다. 스크립트는 배치 전 디스크를 확인하고 4GB 미만이거나 조회 실패면 중지한다. 체크포인트는 각 배치 커밋 후 기록한다. 동일 입력 재개 시 DB 건수와 체크포인트가 다르면 무시하지 않고 오류를 보고한다. 개별 자료가 누락되면 나머지를 진행하고, 손상·해시 오류는 해당 자료의 실패로 남긴다. 전체 재실행 검증은 별도 체크포인트를 사용한다.

## 2026-11-28 실측 결과

| 자료 | 원천·수용 | 기존 | 신규 | 재실행 신규 |
|---|---:|---:|---:|---:|
| 거래 관측 | 75,703 | 0 | 75,703 | 0 |
| 거래 페이지 증거 | 451 | 0 | 451 | 0 |
| REB 단지 | 307,834 | 0 | 307,834 | 0 |
| 공급 공고 | 2,594 | 1 | 2,593 | 0 |
| 주택형 | 13,210 | 0 | 13,210 | 0 |
| 경쟁률 관측 | 69 | 0 | 69 | 0 |
| 입주예정 | 703 | 0 | 703 | 0 |
| 지역 미분양 선택 | 7 | 0 | 7 | 0 |
| OpenDART 보고서 요약 | 16 | 0 | 16 | 0 |

위 시장 원천행에서 적재 제외 0건. 거래 75,703건 중 4,895건에 해제 표시가 있었고, 75,703건의 정정 연결은 미확정이다. 서울 구로구 2026-10의 해제되지 않은 정규화 거래는 P32 함수와 DB에서 모두 240건·112개 임시 단지 ID였으며 거래 가중 원/전용㎡ Q1·중앙값·Q3은 각각 8,434,796 / 10,689,632 / 14,451,465로 일치했다. 고척·초량 일반 경쟁률 원본 44행의 접수 합 3,724도 일치했다. 이는 동일 캡처 내 변환·집계 대조이며 독립된 계약원문 검증이나 가격 승인 근거가 아니다.

거래·단지·공고·모델·경쟁률·입주·미분양 시장 테이블의 테이블+인덱스 합계는 **394,706,944B**. DB 전체는 8,466,060,979B, 작업 직전 8,071,018,163B였고 VM 가용은 적재 후 14,799,593,472B였다. 최초 적재·전체 재실행·검증을 포함한 실행은 321.34초. 거래·단지·공고·모델 등 모든 행과 페이지 근거를 재실행해 신규 0건 및 기존 행 내용 일치를 확인했다. `python -m unittest services.source_geo.test_market_ingest -v` 7건 통과. 실 API·원격 Actions는 실행하지 않았다.

## DB-L5 인계

DB-L5는 이 버전의 스키마와 관측 상태를 읽는 저장소 어댑터 및 기존 P32 소비자 계약을 별도 검증해야 한다. 스냅샷의 취득시각·원천 판본, 정정 미상, 취소 관측, 중복 공개 거래, 주택형·공급·재공급 구분, 입주 미정월과 미분양 지역 단위를 유지한다. REB–거래–사업지 연결은 검토된 증거 없이는 후보 또는 미확정이고, 공급 최고가·기존 거래·PF 입력은 구별한다. 공식 사업 범위·가격 승인·법률 및 금융 활성화는 이 적재로 입증되지 않는다. OpenDART 원본 XML 16건과 문서·사업 연결은 별도 원천이 확보될 때까지 미완이다.
