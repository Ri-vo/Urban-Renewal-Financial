# VWorld 등록 서비스 URL 대조 · http://localhost

**등록 서비스 URL의 domain 파라미터가 VWorld 접근 차이를 만들었다. 실제 필지3건·도시지역13건을 확보하고 표본 공간 Join을 수행했다.** 전체 R3 완료·병합은 보류한다.

사용자가 제공한 설정 화면은 서비스URL `http://localhost`, 웹사이트 유형, WMS/WFS·2D데이터 API 선택을 보여준다. 이 등록 범위에 맞춰 API endpoint는 `https://api.vworld.kr/req/...`로 유지하고 요청의 domain을 `http://localhost`로 보냈다. localhost를 외부 API 서버 주소로 바꾸거나 임의 Origin/Referer를 붙이지 않았다. 별도 브라우저/페이지 실행은 필요하지 않았으며 서버 요청의 공식 domain 파라미터만 비교했다.

## 동일 조건 대조와 실제 응답

같은 실행·같은 키·같은 WFS GetCapabilities 요청에서 domain만 추가했다.

| 요청 | 결과 |
| --- | --- |
| domain 없음 대조 | HTTP200 / INCORRECT_KEY |
| domain=http://localhost | HTTP200 / 정상 WFS capabilities |
| WMS capabilities + localhost | HTTP200 / 정상 WMS capabilities |
| 세 레이어 DescribeFeatureType | 3/3 정상 schema |
| 필지 PNU별 WFS GetFeature | 9/9 정상 응답; 3건은 feature1개씩, 나머지6건은 정상0건 |
| 도시지역 LT_C_UQ111 / 실제 필지 BBOX | 정상13건 / total13건 |
| 토지이용계획 LT_C_LHBLPN / 같은 BBOX | 정상 NOT_FOUND, total0/current0 |

총19요청: 무도메인 대조1·등록도메인 capabilities2·초기 필터 없는 데이터 진단2·schema3·필지조회9·BBOX데이터2. 초기 필터 없는 데이터2건은 인증 오류가 아니라 INVALID_RANGE(geomFilter/attrFilter 필요)였다. 실제 GetFeature에서 반환된 필지 경계로 BBOX를 만든 뒤 공간 조회했다. 토지이용계획도 해당 BBOX의 정상0건이며 전체 서울·고척동의 데이터 부재를 의미하지 않는다. 운영 승인·상업 재배포·법적 정확성은 접근 성공과 별도다.

이전 INCORRECT_KEY를 키 자체가 틀렸다는 확정 진단으로 사용하면 안 된다. 이번 대조는 등록된 domain 명시가 이 환경에서 필요함을 지지한다. `run.py`는 이제 `--vworld-domain`을 지원하고 사용자 등록값 `http://localhost`를 기본으로 보낸다. 공공데이터포털 요청에는 이 파라미터를 보내지 않는다. 실거래 API는 이번 VWorld 도메인 검증 범위에 포함하지 않았고 이전 오류 판정은 그대로다.

## 표본과 조인

대상 PNU9개는 직전 고척동 건축물 첫 페이지10건의 원문 구성값에서 유도한 전수 후보를 고정해 사용했다. 잘 맞는 후보만 분모에 남기지 않았다. 고척제4구역 전체 필지 목록이나 무작위 표본이 아니다. WFS capabilities에 연속지적도 lp_pa_cbnd_bubun·도시지역 lt_c_uq111·토지이용계획도 lt_c_lhblpn이 실려 있고, DescribeFeatureType에서 pnu/geometry/zone 속성명을 확인한 뒤 조회했다.

| Metric | 분자/분모 | 범위·해석 |
| --- | --- | --- |
| 필지 조회 정상 응답 | 9/9 | 정상0건6개도 요청 성공으로 포함 |
| 소스 간 PNU lookup 일치 | 3/9=33.33% | 건축물 유도 키→지적도 실제 동일PNU 반환. 독립 정답 Match/전체 Site Coverage 아님 |
| 건축물 레코드→필지 연결 | 3/10=30% | source building PK 기준; 같은 PNU 여러 건물 허용 |
| 필지 geometry validity | 3/3 | Shapely 유효성; 측량 정확도 아님 |
| 도시지역 geometry validity | 13/13 | 원본 invalid 자동수정 없음 |
| 필지의 도시지역 교차 존재 | 3/3 | 같은 표본 범위, 단일 법규값으로 압축하지 않음 |
| 독립 PNU Match / Site Spatial Coverage | null/null | 공식 사업구역 전체 PNU·경계 미확보 |
| 면적 상대오차 / Freshness | 미산정 | 같은 법적 의미의 독립 면적·자료 기준일 없음 |

원문 GeoJSON은 EPSG4326을 요청했고 반환 좌표가 경도/위도 범위임을 확인했다. `always_xy=True`로 EPSG5179 metre로 명시 변환해 교차/중복·미피복 비율을 계산했다. 이 변환으로 계산한 polygon 면적을 공식 대장 대지면적과 같은 법적 면적으로 간주하지 않는다.

첫 필지는 도시지역 교차 중복 면적 합계가 필지 면적의 약36.776%다. 복수 polygon·지정 내용의 중첩 원인은 이번 자료만으로 판정하지 않았다. 세 번째 필지의 미피복 비율은 약0.0002655%이며, 독립 면적 정확도 허용기준이나 법적 규칙 합격으로 사용하지 않는다. 13개 도시지역 feature는 전체 규제 레이어를 포괄하지 않는다.

미연결6개 PNU는 실제 feature0건 원문을 보존했다. 과거 건축물 기록·분할/합병·시점 변화 등이 원인일 수 있으나 이번에 독립 확인하지 않았으므로 reason_unknown이다. 주소 유사도·근접 좌표로 강제 연결하지 않았다.

## 코드·증거·검증

`raw_manifest.json`에 19요청의 시각·마스킹된 파라미터·HTTP/서비스 코드·응답SHA/저장본SHA를 보존했다. `data/samples/localhost-*`는 실제 응답이며 capabilities의 credential echo도 제거했다. 원본 raw 전체는 Git 제외한다. `data/processed/localhost_parcel_zone_sample.json`은 필지3건·도시지역13개 속성과 원문 geometry 참조·교차 결과·건축물 조인 감사다. 큰 geometry의 중복 저장은 피하고 실제 응답으로 참조한다. `quality_metrics.csv`와 `pnu_lookup_audit.json`에 분모/실패를 기록했다.

실측에서 두 분류기 결함을 수정했다. WMS capabilities 안의 Exception/Format은 오류가 아니라 지원 형식이므로 root를 먼저 확인한다. EUC-KR JSON은 provider charset으로 해독한 UTF8 표현을 분류한다. DescribeFeatureType schema, GeoJSON FeatureCollection, VWorld nested FeatureCollection, NOT_FOUND+total0/current0도 별도로 판정한다. parser 수정 전 분류는 original_classification으로 보존하고 같은 저장 응답을 재파싱했으며 실패 로그를 삭제하지 않았다.

테스트 **55개 통과·1개 skip**(최초 raw는 Git 제외). 실제 대조 파라미터가 domain 외 동일한지, 보존 본문SHA와 분류 결과, 실제 필지/zone/교차 수, capabilities의 Exception 형식·schema·정상0건·EUC-KR 및 메인 실행기의 VWorld 요청에만 domain 전송을 검증했다. 테스트 통과는 법적 정확성·전국 커버리지 검증이 아니다.

## 적용 판정

VWorld 인증 접근 차단은 이번 등록 domain 지정으로 해소됐다. 반환된 표본3개에 대해서는 필지 geometry와 도시지역 교차를 참고용으로 사용할 기술 근거가 생겼다. 그러나 전체9개 후보 중6개 미연결, 도시지역 중첩, 독립 사업구역 경계/법적 면적/기준일·운영 조건 미확인 때문에 A(필지 단위 직접 활용)를 전체 기능 수준으로 승인하지 않는다. Atlas는 출처·시점·표본·미연결 상태를 표시하는 조건부 참고 레이어로만 검토하고 Screening 자동 법규/면적 확정은 비활성 권고를 유지한다. NOT_FOUND를 규제 없음/개발 가능으로 바꾸지 않는다.

재현은 README의 localhost 명령과 `validation/probe_localhost*.py`, `validation/export_localhost.py` 참조. 실제 응답의 변동 가능성을 고려해 새로운 출력 위치를 사용한다. main 병합·R3 Done은 독립 공식 고척4 경계·전체 PNU/면적 검산과 남은 시장 접근 검증까지 보류한다.
