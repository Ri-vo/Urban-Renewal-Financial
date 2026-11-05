# R3 Alpha closure · 2026-11-05 revised scope

**Disposition: ACCEPT — R3 완료, Alpha 내부 참고용 조건부 사용.** 이 판정은 Notion의 Current Scope & Acceptance(2026-11-05)만 평가한다. API 성공만으로 종료하지 않았다. 저장된 실제 응답 63개 해시/분류, OA 원본 2개 재파싱, 건축/거래 정규화와 기존 표본 공간 교차를 오프라인 재검증하고 운영 제한·계약·회귀 테스트를 보완했다. 이번 closure의 공공데이터 API 호출은 **0회**다.

## 현행 DoD 판정

| ID | 현행 종료 기준 | 판정 | 증거 |
| --- | --- | --- | --- |
| D1 | 4축 실제 수집·정상/0건/실패 파싱·재현 경로 | PASS | 아래 응답 유형표, 원문 manifest/샘플, offline_verification.json |
| D2 | 표본·분모·시점·null/취소/중복/페이지/key/CRS/단위 및 미산정 이유 | PASS | 아래 품질표, 기존 quality_metrics, 미산정 사유 JSON |
| D3 | 개발 접근/승인 구분, 운영 미확인 owner·확인시점·출시 Gate | PASS | source_matrix.csv의 6개 원천, production_publish_enabled=false |
| D4 | DataEvidence/사전/샘플/오류/A~D를 B1/X1/DEV2에 전달 | PASS | [handoff](../../data/processed/r3_alpha_handoff.json), [인계 명세](integration_handoff.md), 현행 B1 field schema 검증 |
| D5 | 재현 테스트·원천별 사용판정·G1 이관 | PASS | test_results.txt, test_alpha_closure.py, followups.csv; G1 완료는 선행조건 아님 |

## 실측 근거와 응답 유형

모든 관찰은 2026-11-05 수집 당시의 결과다. HTTP/서비스 코드, query, 시각, response/saved SHA256은 각 manifest에 남아 있다. 과거 실패는 재현 가능한 저장본으로 검사하며, 현재 같은 실패를 강제로 유발하지 않는다.

| 원천 | 실제 정상 | 실제 0건·오류 / 관찰되지 않은 유형의 이유 |
| --- | --- | --- |
| 서울 OA-22856 | HTTP200 XLSX 2개, 472/496행(2026-03-31/06-30) | 고정 공개 파일에서 0행/손상 파일은 관찰 안 됨. 의도적 서버 오류를 만들지 않음. 합성 손상·헤더/파서 테스트는 실측과 별도 |
| VWorld WFS/2D/용도 | localhost domain으로 개별 필지 3, 도시지역 13; capabilities 정상 | 정확 PNU 6개 정상0건, 토지이용계획 NOT_FOUND 0건; domain 없는 INCORRECT_KEY, 잘못된 bonbun pnu query의 InvalidParameterValue는 실제 오류 |
| 건축HUB 15134735 | HTTP200/XML00, 첫10건/total2978 | 관할-only HTTP200/JSON00+body{}는 invalid_schema; HTTP503/code05 서비스 timeout 등 과거 실패 보존. 정상0건은 관찰 안 됨(빈 body를 0건으로 오인하지 않음) |
| 실거래 15126469 | 정확 RTMSDataSvcAptTrade, HTTP200/result000 4/4페이지 | 과거 HTTP403/code30 보존. 현재 선택 구·월은 302건으로 정상0건 미관찰. 합성 empty/page/오류 테스트 별도 |

건축/거래에서 normal-empty 실측이 없다는 이유로 별도 지역·기간 탐색을 시작하지 않는다. 현행 DoD는 관찰되지 않은 유형의 사유 기록을 허용한다. transport timeout은 합성 테스트만 있으며 실제 서비스 timeout05와 구별한다. WMS는 capabilities 접근 증거이며 WFS geometry 성공으로 대체 주장하지 않는다.

## 표본 품질과 사용 단위

| 지표 | 분자/분모·값 | 해석/제약 |
| --- | --- | --- |
| OA 행수·주요 필드 | 472/496행; 최초 completeness CSV 참조 | 서울 분기 통계. CODE는 PNU 아님. 3월 도로주소419/472(결측53); source_code/district/site_name472/472. 6월 개별 필드도 기존 CSV 보존 |
| OA 시점 | reference 2026-03-31/06-30, 수집 2026-11-05 | snapshot 관측. 최신 현재 사업현황으로 자동 승격 금지. 해당 시점 lag는 기존 quality_metrics.csv에 날짜 기반 산출 |
| 필지 query 정상 응답 | 9/9(geometry 포함3, 정상0건6) | data-bearing3/9와 schema-valid9/9를 구분; 전국 가용률 아님 |
| cross-source PNU lookup | 3/9(33.33%); 건물 record 기준3/10 | 건축물 제공 구성값에서 유도한9개 키. 독립 PNU Match/고척4 공식202 모집단 Coverage가 아님 |
| geometry valid | 필지3/3, 도시지역13/13 | Shapely topology 검사. 원천 EPSG4326(x=경도,y=위도,degree); always_xy 변환 후 EPSG5179(m), 면적m² |
| 표본 공간 교차 | 3/3 필지에 zone 교차, 복수 중첩 유지 | 기존 3개 join 면적을 1e-6m² 이내 재현. 법정 용도 확정이나 전체구역 정확도 아님 |
| 건축 표본 | 10/2978(0.3358%) 첫 페이지, PK10/10 고유, 유도PNU9개 | 고척동11530/10600 참고 표본. 전체 페이지 수집·고척4 소속 확인을 주장하지 않음 |
| 건축 결측·0 | 도로주소3/10 존재(7/10 null), 건물명2/10; 대지면적 수치10/10 중0값7/10 | 0을 null로 바꾸거나 개발가능면적0으로 해석하지 않음. 복수 건축물 면적 무조건 합산 금지 |
| 실거래 페이지 | 100/100/100/2, 4/4 HTTP200/000, total302 일정,302/302 | LAWD_CD11530, DEAL_YMD202606, numOfRows100, pageNo1..4. page 누락 없음; 거래 고유ID가 없어 원문 동일행 중복만 검사 |
| 실거래 품질 | 유효296/302, 취소6/302, invalid0/302, 동일행 초과중복0/302 | cdealType=O 제외. 계약2026-06-01~30. 296건 중위731,500,000원(만원×10000); 구·계약월 집계B |

### 미산정은 null이며 0이나 FAIL로 바꾸지 않음

- **독립 PNU Match / 전체구역 공간 Coverage:** 공식 대상집합·같은 시점 정답이 없고9개는202개 표본이 아님. G1 책임. R3는 lookup3/9만 전달.
- **Area Relative Error:** 같은 법적 의미·기준일의 독립 면적 미확보. 건축대장 면적·계획면적·WFS 계산면적 혼합 금지. G1 후속 검산.
- **API Freshness/Update Lag:** WFS/HUB/거래 응답에 신뢰할 source-as-of 없음. crtnDay·계약월·요청일을 update date로 대체 금지. 서비스 계정 소유자/B1이 공식 메타데이터 확보 전 unknown 표시. OA snapshot 기준일은 알려져 별도 계산 가능.
- **시장 모집단 Coverage:**302/302는 API query 보고량 대비 수집률. 독립 실제 거래 모집단이 없으므로 population_coverage=null.

## 적용판정·운영 경계

A는 **반환된 유효 개별 필지/도시지역의 출처 표시 참고 overlay에 한정**한다. B는 OA 날짜 있는 후보 목록, 고척동 건축 참고, 구·계약월 실거래 집계다. C는 공식 입력·검증 전 전체 사업구역/필지목록 미표시, D는 자동 법규·면적 확정 및 빈 원천 기반 판단 비활성이다. 실거래를 토지가격·신규분양가·PF 매출로 치환하지 않는다.

Source Matrix는 공개 카탈로그 조건, 개발 기술 접근, 실제 계정 formal 승인, 운영 쿼터/캐시/재배포를 구별한다. 기술 성공은 운영 승인 증명이 아니다. 운영 미확인은 모든 원천별 **service_account_owner+B1_data_governance / before_production_launch_or_public_redistribution** Gate로 인계했다. 내부 기록 표본 참고 외 자동 공개·운영 공급을 승인하지 않는다.

## 연구 종료와 후속 개발 분리

**R3 현행 blocker 없음.** 과거 HOLD는 개편 전 전체 사업지 정합성 요구에 관한 역사적 판정이다. G1의 공식 경계·PNU·기준일·선별 이력 대조, B1의 새 market fixture 채택, X1/DEV2 UI 통합, 계정 운영조건 확인은 책임/시점/안전 fallback을 [followups.csv](followups.csv)에 인계했으며 R3 연구 종료의 미충족으로 계산하지 않는다. B1의 기존 vendor snapshot·공유 schema·다른 Task 상태는 변경하지 않았다.

PR 병합은 별도로 변경 범위·비밀정보·회귀·GitHub CI·충돌을 검사한다. CI는 원천의 법적 정확성이나 운영 허가를 검증하지 않는다. 현행 범위 종료 후 추가 GIS 조사를 시작하지 않는다.

## 재현

저장소 root에서 의존성 설치 후 `python experiments/r3-public-data-validation/validation/close_alpha.py`로 커밋된 63본문·정규화·join·B1 field schema를 오프라인 재검증한다. API 키 불필요. OA 대용량 원본은 Git 제외이므로 `--oa-raw-root <기존 data/raw 경로>` 선택 인자를 주면 manifest hash 확인 후472/496행을 추가 재생한다. 인자 없으면 raw_replayed_now=false이며 과거 실제 다운로드 증거와 구별한다. 최초 원본 hash와 다른 최신 파일로 과거 관찰을 덮어쓰지 않는다.

회귀: `python -m pytest experiments/r3-public-data-validation/tests -q -p no:cacheprovider`. 원본 없는 clone에서는 최초 raw replay 1개 skip, 그 외 커밋된 실제 본문/합성 오류 테스트는 실행된다. 이 closure는 로컬 기존 OA 원본을 추가 재생했다. [검사 로그](test_results.txt) 참조.

## 증거 색인

- [오프라인 검산](offline_verification.json), [DoD JSON](acceptance.json), [Source Matrix](source_matrix.csv), [사전](../data_dictionary.csv)
- [최초 OA manifest](../raw_manifest.json), [필드별 품질](../quality_metrics.csv)
- [HUB 실제/오류](../quoted-20261105/raw_manifest.json), [HUB 품질](../quoted-20261105/building_quality_metrics.csv)
- [localhost 실제 WFS](../localhost-20261105/raw_manifest.json), [공간 품질](../localhost-20261105/quality_metrics.csv)
- [실거래4페이지 manifest](../review-20261105/market_manifest.json), [시장집계](../review-20261105/market_aggregate.json)
- [PNU confirmed/hypothesis](../review-20261105/pnu_diagnosis.json), [공식자료 보존 URL/hash](../review-20261105/source_documents.json). 새 GIS 검토 없음.
