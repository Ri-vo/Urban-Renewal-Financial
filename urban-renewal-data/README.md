# Urban Renewal Data

고척제4구역 공개자료 기반 개발·검산용 데이터 폴더입니다.

현재 버전: 0.3.0. 추가 수집 결과와 API 준비사항은 [2차 수집 기록](notes/collection_round2.md), 재확인한 금융 모집조건은 `data/financing_notice.json`에서 확인합니다. S04는 이전 조회 실패 후 공식 조합홈 링크로 본문 재확인에 성공했습니다. 확정 약정은 여전히 미확보입니다.

## 위치와 내용

- `data/gocheok4_dataset.json`: 출처·표본·납부규칙·미확보 입력을 포함한 데이터 원본
- `data/sale_prices.csv`: 가격표 33행, 576세대
- `data/housing_types.csv`: 주택형 7개 면적·청약/인가 명칭 매핑
- `data/sources.csv`: 공식 출처와 실제 확보 수준
- `data/missing_inputs.csv`: 필요한 추가 자료
- `derived/sale_summary.csv`: 가격표에서 계산한 주택형별 합계
- `derived/conditional_receipts.json`: 전량 최초가격·정시납부 가정의 수금 분해
- `validation/report.json`: 행수·세대수·금액·면적 일치 검증 결과
- `scripts/validate_and_export.py`: CSV/집계 생성 및 검증. Python 표준 라이브러리만 필요
- `raw/README.md`: 원문 파일 보관 상태

## 실행

이 폴더에서 `python scripts/validate_and_export.py`를 실행합니다. CSV는 UTF-8 BOM으로 저장해 Excel에서 한글을 읽기 쉽게 했습니다. 금액은 원 단위 정수이며 CSV 결측은 빈칸, JSON 결측은 null입니다.

## 데이터 의미

기준은 **2025-05-08 최초 모집공고**입니다. 현재 분양률·실제 매출·현재 잔액이 아닙니다. 공급총액 584,993,500,000원은 576세대의 최초가격 합계이며 전체 조합 사업수입이 아닙니다.

최초에는 원문 웹 열람 후 수작업 전사했습니다. 이후 원문 PDF·공시 HTML3개·구보 게시글을 로컬에 보관하고 해시를 검증했습니다. PDF 가격33행 및 납부금액 열, 공시3개 기준일 숫자를 자동추출해 기존 입력과 대조했습니다. 결과는 `validation/source_document_verification.json`입니다. 주택형 면적표의 자동 대조와 독립 이중 검수는 아직 미실행입니다.

S02 면적은 기준일이 불명확하고 S03 변경인가는 최초 공고 이후입니다. 두 자료의 계획값을 한 버전으로 합치거나 원가 산정에 자동 적용하지 않습니다. PF 입찰 수치는 공식 페이지에서 재확인했고 data/financing_notice.json에 별도로 저장했습니다. 확정약정·현재 잔액으로 사용하지 않습니다.

계약금은 계약시 세대당1,000만원과 1개월내 나머지로 나뉩니다. 중도금 예정일의 은행영업일 보정과 실제 계약일은 미확보입니다. 조건부 수금표에는 실제 확정 날짜를 만들지 않습니다.

## 다음 작업

월별 현금·차입 계산의 초기 구현은 `scripts/cashflow_model.py`입니다. [계산 계약](notes/cashflow_contract.md)과 [통합기획 인계 목록](notes/planning_handoff.md)을 확인하세요. 실제 입력 템플릿은 결측으로 계산이 차단되며, 합성 사례는 별도 파일로 저장됩니다. 입력 누락·현금부족·차입상환·월 순서 등 테스트6개가 통과했습니다. 전체 실사업 PF 모델 완료를 뜻하지 않습니다.

주변시장 실거래 API 수집은 2025년 4월(구로구280건)과 2026년 10월(178건) 완료했습니다. 원문은 `raw/market`, 전체 거래는 `data/market`, 고척동 표본과 면적별 집계는 `derived/market`에 보관합니다. `notes/market_review_202504.md`와 `notes/market_review_202610.md`를 확인하세요. 분석은 `python scripts/analyze_market.py --month 202504`처럼 재실행할 수 있습니다. API 키는 이 폴더에 저장하지 않습니다.

1. 최신 인가 면적·물량과 필지 식별자를 대조합니다.
2. 비용·전체수입·지급계획·확정 PF 약정·기초잔액을 확보합니다.
3. 미확보 입력은 null을 유지하고 가정 시나리오와 구분합니다.

작성 당시에는 로컬 작업본으로 설명되었으나, 현재 이 폴더는 GitHub `main`에서 추적됩니다. 위의 수집·검증 수치와 실행 기록은 각 문서에 적힌 관측 시점의 증거이며, 현행 승인·운영 상태를 뜻하지 않습니다. 현재 업무 상태 및 제품 정책은 Notion의 소유 문서를 확인하세요.

Notion 조사 기록: https://app.notion.com/p/942fdcc06fc7821eb1bd01589e18ca1d

