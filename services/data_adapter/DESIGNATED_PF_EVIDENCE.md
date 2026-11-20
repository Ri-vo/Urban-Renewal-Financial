# 공식 4단계 · PF 자료 수집 증거

## 2026-11-20 · 실행 기록 (KST)

| 항목 | 결과 |
| --- | --- |
| 지정 공고 | 올림픽파크 포레온, 주택관리번호·공고번호 각각 `2022000846` |
| 요청 명세 | GET `https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancDetail`, `page=1`, `perPage=2`, `cond[HOUSE_MANAGE_NO::EQ]`와 `cond[PBLANC_NO::EQ]`에 각각 지정 번호 |
| 환경 확인 | 18:27 KST 이후. 현재 프로세스에서 `DATA_GO_SERVICE_KEY`와 대체 이름 `data_go_api` 모두 미설정. `socket.getaddrinfo('api.odcloud.kr', 443)`는 Windows 오류 11001로 종료 |
| 지정 API 호출 | 미실행. 요청 시각·HTTP 상태·응답 건수·응답 식별자 확인값 없음. 11001은 DNS 사전 점검 결과 |
| 저장 상태 | PF JSON 0건, manifest `unavailable`, 사유 `source_not_acquired`, 조회 시각 null. 법률 보관본 1건 |
| 판정 | 조건부. 인증된 지정 원천 요청의 증거가 필요 |

[공공데이터포털 분양정보 조회 서비스](https://www.data.go.kr/data/15098547/openapi.do) 명세의 APT 상세 조회와 두 필터를 대조했다. 공개 모집공고에서 주택관리번호를 확인했다. 기존 #151·#153·#154·#155·#156의 본문, 변경 파일 및 댓글을 확인했다. #151의 문서에는 과거 공개 응답 사례에 대한 언급이 있지만 요청 시각·HTTP 결과와 연결된 재검증 가능 증거는 발견되지 않았다. #153~#156의 정상 0건, PF 1건, 결측·세대 교체는 모의 기록이다. 분양 공고의 필드는 사업 PF 대출의 금리·한도·상환 조건과 구분한다.

## 회귀 검증

검증 기준 커밋 `a360936b276c2b2ad9b484e5d2338874baa09948` (#156). Windows Python 3.12.10, GitHub 파일 API에서 관련 소스와 원본 XML 바이트를 확보한 부분 체크아웃에서 실행했다.

- `python -X utf8 -m unittest discover -s tests -p 'test_designated*.py' -v`로 원천 테스트 6개 통과, 실패 0개, 승인된 클라우드 검증 1개 건너뜀. 초기 실행의 기본 CP949 읽기 오류와 텍스트 복사본 XML 해시 불일치는 UTF-8 모드와 GitHub 원본 바이트를 사용해 해소했다.
- 임시 세대 3개에서 기존 `read_generation`, `designated_csv.derived`, `verify_files`로 JSON·CSV·manifest 바이트와 SHA-256, 행 수를 검증했다. 공고 미확보 0건, 모의 정상 0건 및 모의 1건을 구분했다. 모의 1건은 두 식별자와 NULL 직렬화를 확인했다. 세 가지 모두 PF 파일 변조를 거부했다.
- 기존 `DataService.designated_record_from_snapshot`로 보관 조례 `2000719/2149501/004400` 1건과 원문 XML 일치를 확인했다. PF 미확보는 `DesignatedSourceUnavailable`이었다. 서버 HTTP, POSIX 게시·복구, 전체 저장소 회귀, 원격 CI는 이번 실행 범위에서 미실행이다. 선행 #155·#156에는 HTTP `200`(조회 성공), `404 record_not_found`(정상 소스 무일치), `503 source_unavailable`, `503 invalid_snapshot` 검증 기록이 있다.

## 승인된 환경에서 증거 확보

공공데이터포털에서 해당 서비스 활용 승인이 된 키를 `DATA_GO_SERVICE_KEY`에 비밀 환경변수로 주입한다. `api.odcloud.kr:443`에 접근할 수 있는 일회성 실행 환경이면 읽기 전용 원천 확인을 수행할 수 있다. 저장소 루트에서 기존 `designated.fetch_response('pf', designated_snapshot.TARGET['pf'][0])`와 `designated_snapshot.pf_response(response.json(), observed)`를 사용한다.

요청 직전 시각(타임존 포함), 키 없는 엔드포인트와 두 필터, HTTP 상태 및 결과 분류를 기록한다. HTTP 200인 경우 `matchCount`, `data` 길이, 각 식별자의 일치 여부 및 원본 응답 바이트의 SHA-256을 기록한다. 200에 `matchCount=0` 및 빈 배열이 모두 확인되어야 정상 0건이다. 응답 오류는 HTTP 또는 전송·형식·식별자 오류를 구분하고 자격 증명이 제거된 메시지만 기록한다. 서비스 키가 포함된 URL, 예외 전문이나 미검토 응답 본문은 공유 기록에 넣지 않는다. 지정 응답이 확인되면 POSIX 검증 환경에서 기존 JSON 게시·검증, CSV export·verify 및 B1 조회를 수행한다.
