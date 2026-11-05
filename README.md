# Urban-Renewal-Financial

## 실행

Python 3.12 이상에서 저장소 루트의 `python run_project.py`를 실행한다. 기본 검증·시나리오는 표준 라이브러리만 사용하며 API 키나 인터넷 연결이 필요 없다.

- C1 원본 수량 계산 → DEV1 월별 현금·부채 계산 연결 검증.
- 고척4구역 일반분양 자료 대조와 가정 기반 민감도 5개 재현.
- 테스트·컴파일·공급가격 및 시공사 공시 수치 검산.

실행 결과는 `urban-renewal-data/derived/integration/results.json`, `derived/scenarios/comparison.json`, `validation/pipeline.json`에 생성한다. 실제 프로젝트 현금흐름 입력은 미완성 상태로 유지한다.

## 코드와 자료

| 경로 | 내용 |
|---|---|
| `experiments/c1-quantity-validation` | 원본 C1 수량 모델·계약·Fixture |
| `urban-renewal-data/scripts/c1_finance_bridge.py` | 실제 C1 객체를 소비하는 DEV1 후보 연결부 |
| `urban-renewal-data/scripts/cashflow_model.py` | 명시 월별 현금·부채 원장 |
| `urban-renewal-data/scripts` | 누리장터·실거래 API 수집, 문서 처리·검산 및 시나리오 실행 |
| `urban-renewal-data/data` | 공개자료에서 정리한 표·금액·출처·미확인 항목 |
| `urban-renewal-data/scenarios` | 가정과 미완성 실제 입력 템플릿 |
| `urban-renewal-data/notes/c1_integration.md` | 후보 연결 계약·검증 범위·남은 Gate |
| `urban-renewal-data/data/required_inputs.json` | 실제 사업 계산에 필요한 자료 우선순위 |

API 수집은 별도 실행한다. 기존 사용자 환경의 `DATA_GO_KR_SERVICE_KEY`를 사용하며 키·환경파일·원본 응답은 저장소에 올리지 않는다.

```powershell
python urban-renewal-data/scripts/collect_nuri.py
python urban-renewal-data/scripts/collect_rtms.py --district 11530 --month 202610
```

원천 PDF 대조는 선택 사항으로 `urban-renewal-data/requirements-source.txt`의 pypdf와 로컬 원천파일이 필요하다. 기본 CI는 실 API를 호출하지 않는다.

## 현재 범위

C1 연결·검증 가능한 후보 구현이다. X1 공유 계약 채택, UI/API/DB, V1 독립 검증 및 실제 PF 전체 모델은 남아 있다. 고척의 수납·원가·초기 잔액·확정 금융조건을 임의 0원으로 채우지 않는다. 분양 수입과 공사비만 반영한 시나리오 결과를 사업 이익·IRR로 표시하지 않는다.

일부 과거 notes에는 당시의 로컬 전용 상태·접근 불가 기록이 남아 있다. 현재 연결 상태와 재현 방법은 위 README와 `notes/c1_integration.md`를 따른다.
