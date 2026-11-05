# 누리장터 일괄 수집

실행: `python scripts/collect_nuri.py`

기본 대상은 `R25BK01062234` 공고, `000` 차수다. 기존 `DATA_GO_KR_SERVICE_KEY`를 환경변수 또는 Windows 사용자 환경에서 읽으며 키를 출력·요청기록에 저장하지 않는다.

## 기능

- 공고: PrvtBidNtceService/getPrvtBidPblancListInfoServc, inqryDiv=4
- 개찰: PrvtScsbidInfoService/getPrvtOpengResultListInfo, inqryDiv=4
- 최종낙찰: PrvtScsbidInfoService/getPrvtScsbidListSttus, inqryDiv=4
- 계약: PrvtCntrctInfoService/getPrvtCntrctInfoListPPSSrch, inqryDiv=3, ntceNo로 공고번호 지정
- 개찰 상세: 개찰응답에서 실제 반환된 차수·재입찰번호로 getPrvtOpengResultListInfoOpengCompt 조회
- 첨부: 해당 차수 공고가 반환한 ntceSpecDocUrl1~10을 사용. 공식 조달 도메인의 HTTPS 파일만 내려받으며 파일명 대신 내부 번호와 서명으로 결정한 확장자를 사용한다.

공식 명세는 `raw/api_docs`의 공공데이터포털 참고문서 3개다. 각 기능의 조회구분 숫자가 다름을 반영했다. 공고·개찰·낙찰의 bidNtceNo와 계약의 ntceNo를 혼용하지 않는다.

## 결과

실행마다 `raw/procurement/<공고번호>/<UTC실행시각>`에 응답 XML과 첨부 원본을 저장한다. `data/procurement/<공고번호>/<UTC실행시각>`에는 notice/opening/award/contract/opening_detail JSON과 summary.json을 저장한다. 이전 실행을 덮어쓰지 않는다.

API 성공코드, 페이지별 총건수 일치, 수집건수와 총건수 일치, 공고번호 일치를 확인한다. 오류와 정상 0건을 구분한다. summary.success는 주요 4종 조회 성공 여부이며, 첨부·개찰상세 성공 여부는 별도 필드다.

빈 응답은 계약·낙찰자의 부존재를 증명하지 않는다. 투찰금액·낙찰률을 대출잔액·PF 금리로 사용하지 않는다. 첨부 원문이나 권한이 필요한 비공개 문서가 API에 포함된다고 가정하지 않는다.

## 현재 검증

오프라인 테스트 5개 통과. 실제 API 연결은 실행 환경의 네트워크 URLError로 미확인이다. 사용자의 일반 CMD에서 실행 후 서버 응답과 반환 필드를 확인해야 한다.
