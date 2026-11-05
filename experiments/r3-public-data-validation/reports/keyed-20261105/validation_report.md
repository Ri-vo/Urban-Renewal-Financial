# R3 · .env 인증키 재시도 — 2026-11-05 KST

**결론: 키 로딩/인코딩을 수정해 재시도했으나 실제 API 데이터는 확보하지 못했다. R3 진행 중 / main 병합 보류 유지.** 기존 무인증 실험은 보존하고 본 관찰을 별도로 기록한다.

## 실행 범위와 수정

사용자가 `.env`에 제공한 `data_go_api`는 공공데이터포털, `v_world_api`는 VWorld 키로 매핑했다. 키 원문·키 해시·.env는 기록/커밋하지 않았다. 현재 공유 폴더는 R2 브랜치이므로 별도 R3 worktree에서만 수정했다.

최초 재시도에서 공공데이터포털 키가 percent-encoded 상태로 requests의 params에 전달되어 중복 인코딩되었다. 형식 검사를 통해 발견하고 `unquote` 1회 후 requests가 1회 인코딩하도록 수정했다. '+'를 공백으로 바꾸는 unquote_plus는 사용하지 않는다. 최초 실패 6건도 제거하지 않았다. 이 최초 실패를 공급자 데이터 품질로 판단하지 않는다. 수정 뒤에도 실거래 API는 동일 오류를 반환했다.

`run.py --env-file`은 명시한 .env를 읽고 위 alias와 표준 환경변수명을 지원한다. 서로 다른 alias/표준 값이 같은 파일에 동시에 있으면 중단한다. python-dotenv 1.1.1 추가. 외부로 요청할 때만 해당 키를 붙인다. HTTP 기록의 authentication은 실제 key 파라미터 전송 여부로 계산하도록 수정했다. 키/인코딩된 키를 오류 message와 저장 본문에서도 제거한다.

## 실제 응답

관찰 시각: 2026-11-05 12:54~12:59 KST (UTC 시각은 raw_manifest). 카탈로그 12건·XLSX 재확인 4건·API 14건, 총 30요청이다. 반복 진단 횟수이며 독립 지역/필지 표본 30건이 아니다.

| 소스 | 최초 전달 | 인코딩 수정 후 / 후속 | 데이터 판정 |
| --- | --- | --- | --- |
| VWorld WFS / WMS | 각각 HTTP200 / INCORRECT_KEY | 각각 동일 | key 전송은 확인했으나 서버가 거부. feature/capabilities 미확보 |
| VWorld Zone / Land-use | 각각 HTTP200 / INCORRECT_KEY | 각각 동일 | 인증 단계 실패. 후보 layer/공간 쿼리 정합성을 증명하지 못함 |
| 아파트 매매 / 구로구 202606 | HTTP403 / 30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR | HTTP403 / 30 동일 | 중복 인코딩 수정만으로 해결 안 됨. 실제 활용신청/키 활성 여부 확인 필요 |
| 건축HUB / 관할 인증 진단 | HTTP403 / 30 | HTTP503 / 05 SERVICETIMEOUT_ERROR | 인코딩 수정 후 서비스 연결실패. 정상 레코드 아님 |
| 건축HUB / 동일 조건 1회 재시도 | 해당 없음 | HTTP200 / JSON header 00 NORMAL SERVICE, body={} | totalCount/items 부재. 정상 0건으로 취급하지 않음. invalid_schema |
| 건축HUB / 필수 법정동 보완 | 해당 없음 | HTTP200 / 응답 0 bytes | 유효 조회 스키마가 없어 invalid_schema. 승인/데이터 존재 여부 판정 불가 |

인코딩 수정 후 API 8건 중 정상 데이터 0/8. 최초 전달 6건을 포함하면 0/14이며 모두 요청·서비스·스키마 오류다. 건축HUB JSON00은 인증이 승인되었다는 독립 증거로 승격하지 않는다. 두 건축HUB 후속 호출은 같은 요청의 무제한 재시도가 아니라, 05에 대한 1회 bounded retry와 필수 법정동코드 보완을 각각 기록한 것이다.

## 필수 파라미터·코드 근거

공식 [건축HUB 카탈로그](https://www.data.go.kr/data/15134735/openapi.do)의 실제 내려받은 Swagger를 확인했다. 표제부 요청은 sigunguCd와 bjdongCd가 필수이고 bun/ji는 선택이다. 원래 관할-only 진단의 빈 body를 정상 0건으로 해석하지 않았다.

서울시 공식 호스팅 [행정구역 코드 포함 자료](https://sema.seoul.go.kr/semaaa/data/upload/attach/10000/16987/20210917155644713.pdf)에서 고척동 1153010600을 확인해 sigunguCd=11530/bjdongCd=10600/numOfRows=10/pageNo=1/_type=xml 요청을 추가했다. 이 자료는 과거 코드표이고 현재 코드 레지스트리나 사업구역 전체 필지 확인은 아니다. 구역대표 주소로 PNU를 생성하지 않았다. 이전 테스트의 1153010700은 명시적 합성 fixture이며 실제 고척동 코드로 쓰지 않았다(이 코드는 개봉동).

## 품질·인계·제약

재다운로드한 OA 파일은 두 관찰 모두 3월 472행/6월 496행이다. 무인증 시점의 원본/지표/Source Matrix는 그대로 보존했다. 이번 keyed Source Matrix는 같은 폴더의 `source_matrix.csv`, 시도별 metric은 `quality_metrics.csv`, 전체 로그는 `raw_manifest.json`, 소규모 실제 오류·빈 응답은 `data/samples/keyed-*`를 참조한다. 원본 HTTP body와 저장본의 SHA를 구분하며 parser 수정 전 분류도 original_classification으로 보존했다.

정상 feature·건축물·거래 레코드가 없으므로 Spatial Coverage/PNU Match/Geometry/면적 오차/Market Coverage는 계속 null이다. 건축HUB의 totalCount 없는 body나 0 bytes를 valid 0건 거래/건축물로 세지 않는다. Atlas 목록 B, 수동 필지 C(자료 확보 후), 자동 필지/법규/건축물/시장 D 권고를 유지한다.

38개 테스트 통과·1개 skip(최초 raw는 Git 미배포). 테스트는 alias 로딩·단일 URL 인코딩·실제 전송 여부·키 echo 제거·JSON 정상/빈/불완전 응답 구별·실제 keyed 본문과 로그 해시를 추가 검증했다. 최초 pytest 실행은 샌드박스 임시 디렉터리 권한으로 실패했고, 작업 폴더 내 별도 basetemp로 해결했다. 데이터 성공을 만들기 위해 키·IP·등록 도메인을 변경하거나 인증을 우회하지 않았다.

## 다음 확인 사항

- VWorld: 해당 키의 활성/만료 상태, 등록 서비스·도메인과 WMS/WFS·데이터 API 이용 범위. INCORRECT_KEY만으로 정확한 계정 설정 원인을 단정하지 않는다.
- 공공데이터포털: 해당 키로 아파트 매매(15126469)와 건축HUB(15134735) 활용신청이 승인되었는지 확인. 신규 발급/서비스 반영 지연 여부는 이번 응답만으로 확인하지 못했다.
- 건축HUB: 승인 범위 확인 뒤에도 동일한 유효 요청이 빈 body면 제공기관 서비스 상태 확인 필요.
- 독립 공식 고척제4구역 경계·전체 PNU·동일 의미 면적 원문은 계속 필요하다. 그 전 main 병합/Done 승격은 하지 않는다.
