# P33-DATA 소스 인벤토리 · 2026-11-25 KST

아래는 최초 조사 시점의 상태다. 지정 원문 수집과 ApplyHome 인증 회복 결과는 [P0 수집 결과](TARGETED_P0_RESULTS.md)와 acquisition_p0*.json에 있다.

현행 main `61431791672ce84fc13115e93c06ccb6d3d9da4b`에서 실행했다. API별 상태·endpoint·원문 해시·페이지 메타데이터는 `acquisition_log.json`, 공식 공개 파일의 추가 요청 기록은 `site_crosswalk.json`에 있다.

| 서비스 | 사용 경로 | 실행 결과와 한계 |
|---|---|---|
| 서울 열린데이터 OA-22856 | R3 공개 XLSX 및 파서 | 다운로드 두 판본 472행/496행, 각 사이트의 단일 행 확인. seq 3 응답은 HTML. 별도 Seoul Open API 키는 로컬 구성에서 확인되지 않았고 키 기반 요청은 미실행. |
| REB ApplyHome | 포털 키 및 P32 공식 파일 다운로드 | 주택·타입, 무순위, 신당 명칭 API 요청 5개 HTTP 401. 공식 CSV 두 파일 HTTP 200. 파일 기준일은 2025-11-28이므로 현재 미공고를 증명할 수 없다. |
| OpenDART | DART 키, 공식 기업 목록, 공시 목록·원문, D11 파서 | 인증된 ZIP·목록 응답. GS·대우·현대엔지니어링 1,914개 인덱스 행. 신당10 지정 접수 1건 파싱. 기업별 기간과 모든 요청 페이지는 로그 참조. |
| MOLIT RTMS | R3/P32 공식 endpoint와 포털 키 | 2026-10 구로 242건, 중구 47건. 요청당 1,000건, 페이지 1에서 공급자 총건수 일치. 구 단위 레코드를 프로젝트 실거래나 원분양가로 대체하지 않았다. |
| BuildingHUB | R8 주택 인허가 상위 레코드 요청 경로 | 고척 대표 필지 파라미터 1/1. 대표 필지·승인 부모는 전 사업구역 법적 경계나 비용 분모를 확정하지 않는다. 신당10 인허가 계보는 미확인. |
| VWorld | R3 WFS GetCapabilities, 구성 키 | HTTP 200 XML. 응답에 키가 포함돼 원문 보관 생략. XML 상태만으로 조인이나 공간 커버리지를 주장할 수 없다. |
| Seoul Cleanup | 두 조합 홈페이지, 항목별 공개자료 열람 | 양쪽 HTTP 200. 주요 문서 항목의 첫 페이지에서 열람 제한 안내를 각각 92개·68개 확인했다. 링크 없는 항목의 부존재는 미확정이다. 공개 신당 입찰 목록은 열렸으나 첨부 목록 POST는 연결 실패. |
| 구로·중구 | 구청 정비사업 안내 및 서울시 고시를 인용한 중구 공고 | 구로 HTML HTTP 200. 중구 호스트 직접 요청은 TLS/연결 오류. 웹 열람으로 공식 페이지와 고시 식별자를 대조했다. |
| 도로명주소 | 구성 검색 키로 대표 지번 조회 | 고척4 0건, 신당10 후보 2건 중 지번 및 도로명이 모두 일치하는 1건. 해당 대표 필지의 BuildingHUB 주택 인허가 요청은 정상 0건. |
| 추가 로컬 키 | 법령, KRX | 구성 존재 확인. 이 실행의 금융 상세 입력에 직접 대응하는 질의는 미실행. |

평문 로컬 환경 파일을 기존 R3 loader로 읽었으며 OpenDART 키는 프로세스에서만 사용했다. 평문이 이미 구성돼 암호문을 다시 복호화하지 않았다. 필요 시 기존 `tools.team_review --settings-file .env.enc` 설정 절차를 사용한다. 키 값, 키 포함 URL 및 제한 원문은 제출물에서 제외된다.

검토한 선행 PR은 #18 R5, #24 R9, #82 BF1, #110 RV3, #119 R5 의미/RS1, #132 입력 잠금, #134 R5 PDF·스키마, #169 D11, #182 V-B, #183 V-A다. P32-V-A 구 단위 RTMS 수집·선별 계약과 P32-V-B 공개 파일 binding 및 정정 PDF 수집기를 검토했다.

- [서울 OA-22856](https://data.seoul.go.kr/dataList/OA-22856/S/1/datasetView.do)
- [고척4 정비사업 정보몽땅](https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do?cafeId=530900000056X73)
- [신당10 정비사업 정보몽땅](https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do?cafeId=140900000749O48)
- [중구청 신당10 정비구역 공고](https://www.junggu.seoul.kr/content.do?cid=1226109238&cmsid=14232&mode=view)
- [ApplyHome 공식 서비스](https://www.data.go.kr/data/15098547/openapi.do)
- [신당10 GS건설 공시](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423)
