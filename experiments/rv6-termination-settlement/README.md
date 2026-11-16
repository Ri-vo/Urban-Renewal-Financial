# RV6 · P25 종료 정산 검증

**Research closed / actual termination settlement evidence-blocked** · 2026-11-16

시작 기준은 `origin/main`의 `77e08eabba9e11acb65cf4513daa2fc293eae26b`다. 11월 17일 Alpha 게이트 범위 밖이다. 변경 범위는 이 연구의 검증 산출물·테스트와 R8 종료 기록이다. **검토한 저장소 근거에서 정산이 독립 검증된 실제 종료 사례는 0건**이다. 고척4는 공개 입력 증거의 대조 사례다. RV4/RV5/P25 명칭과 종료 정산 자료를 시작 커밋의 추적 파일과 커밋 제목에서 검색했으며 재사용 가능한 독립 RV4/RV5 산출물은 확인되지 않았다.

## Gocheok 4 증거 매트릭스

공통 기준은 비교일의 사업/SPC 명의 계정이다. 조합·사업시행자·차주가 동일 계정인지 원장과 계약으로 연결해야 한다. 승인일, 지급 예정일, 실제 은행 결제일은 별도로 기록한다. 공개 자료 접근 상태는 저장소에 보관된 확인 기록에 따른다.

| 입력 | 출처 · 날짜/판본 | 범위와 접근 상태 | 계산 판정 · 다음 취득 경로 |
| --- | --- | --- | --- |
| 기초 현금 | [공개 목록 메타데이터][targets], 2026-10-01 목록 기준, 2026-11-05 확인 | 월별 입출금과 자금운용계획의 목록만 확보. 계좌 잔액, 제한 현금 및 가용 현금 내역 미확보. | **evidence-blocked**. 시행자/조합 회계와 신탁·수탁은행에서 기준일 잔액증명, 계정별 은행·신탁 거래내역, 제한 현금 조건을 받아 대사한다. |
| 실제 PF 실행 잔액·지급일 | [S04][s04] 2025-09-16 모집, [S16][s16] 2025-09 입찰 지침 | S04 공식 HTML 확인 기록과 S16 전사본을 보유. R5에서 S16 HWP 원본은 재검증하지 않았다. 사업비 PF 2,200억 원 모집과 약 1,702억 원 과거 기표 서술의 범위다. 이주비, 수분양자 중도금 대출은 별도다. | **supported**는 과거 모집 사실과 기표 서술에 한정. 현재 인출원장·잔액·결제일·중도상환 수수료는 **evidence-blocked**. 대주·대리은행에서 체결 약정, 시설별 거래·이자 명세, 브리지 상환 영수증과 PF 실행 결제 증빙을 같은 기준일로 확보한다. |
| 공정·기성·미지급 | [S16][s16] 2025-09, [월별공사진행사항 목록][targets] 2026-10-01 기준, [S10][s10] 2025-08-14 | S16 공사비 서술 3,175.69억 원(VAT 별도) 및 공사 진행 서술에는 착공 시점 불일치가 있다. 월별 공정은 목록만 확보. S10은 인가 계획이다. | **evidence-blocked**. 시공사와 감리/발주자에게 동일 기준일 공정표, 검측·기성 승인, 도급·변경계약, 선급·상계·지급·유보금 원장 및 세금계산서를 요청한다. 물리 공정률로 지급의무를 추정하지 않는다. |
| 종료 의무·환불·보증 | [S16][s16] 2025-09, [S15][s15] 2025-09(예시 금리 기준 09-18, 2026-11-05 확인) | S16 조기상환식은 입찰 요구이며 체결 요율 미확보. S15는 수분양자 중도금 안내의 보관 검증 기록이며 실제 환불·보증 이행 자료 미확보. | **evidence-blocked**. 시행자·시공사와 대주·보증기관에서 해지 합의서/판정, 승인 손해·해지비 명세, 매수인별 환불 의무/지급일, 보증 청구·이행·구상 문서를 확보한다. |
| 처분 대금·수취일 | [R5 S01 PDF 검증][s01] 2025-05-08 최초 분양 공고, [S11][s11] 2024-08-26 관리처분계획 | S01 보관 검증은 일반분양 576세대·공급조건·예정 납부에 한정. S11은 예정 수입/지출과 배분 계획. 정산 처분 계약·수취 원장 미확보. | 최초 분양 공고와 명목 공급 대가는 **supported**, R5 분양 수입 시나리오는 **partial**. 처분 대금·결제일은 **evidence-blocked**. 시행자·수탁자에게 매각 자산/계약, 클로징 명세(비용·세금·유보 포함)와 예치금/수취 계좌 입금 증빙을 요청한다. |
| 투자자 회수권 | [S11][s11] 2024-08-26, [S16][s16] 2025-09 | 조합원 배분 계획과 금융 모집 범위만 확보. 투자자 권리와 종료 시점의 선·후순위 담보/채권·배분 근거 미확보. | **evidence-blocked**. SPC/시행자·법무·대주에게 투자계약, 신탁·담보 및 채권자간 약정, 확정 채권 목록·배분표·실지급 증빙을 요청한다. |

원본/버전 고정은 [R5 source lock][lock], 전사·변환의 범위는 [R5 crosswalk][crosswalk], 접근 후보는 [문서 목록][targets]과 [미확보 입력 목록][missing]을 따른다. 위 취득 경로는 현황에 따른 인계다. 이번 검증에서 원본을 재취득하거나 외부에 자료를 요청하지 않았다. 실제 종료 사례 검증에는 같은 사업/SPC와 기준일에 연결된 종료 사실, 계약·채권 순위, 실제 입출금, 처분·최종 배분을 포함한 검증 패킷이 필요하다.

## 출력 범위와 D17/FS8 인계

| 출력 | 허용 범위 |
| --- | --- |
| **supported** | 출처·판본을 붙인 공개 공고, 당시 명목 금액/일정, 계획 및 과거 금융 모집 맥락. |
| **partial** | 범위와 미확보 입력을 명시한 R5 최초 분양 기반 시나리오 및 확인된 개별 항목. 종합 정산 또는 시나리오 간 차액으로 집계할 근거는 미확보다. |
| **assumption-only** | Continue, Stop Now, Hold & Sell의 합성 계정 경로, 일자별 부족 발생과 규모, 시설별 인출·상환, 공사 종료 의무 구성, 보유 비용·잔여 이자·처분 시점. 모든 금액은 합성임을 표시한다. |
| **evidence-blocked** | 실제 3안의 종료 현금·부족액·총손익, 확정 대주/보증 순노출, 투자자 회수·손실 및 비교/순위. 불완전·오래된 결과는 `null` 및 사유로 표시한다. ΔNPV는 이번 범위에서 산출하지 않았다. |

- **D17**은 실제 증거와 가정을 구분해 보여주고, 안별 커버리지와 차단 사유를 표시할 수 있다. 금융 단계(미실행, 브리지 실행, PF 실행/대환)와 시공 단계(착공 전, 진행, 준공)는 독립 필드다. 처분가격·수취일 수정 시 새 스냅샷을 만들고 기존 결과 이력을 보존한다. 불균등 커버리지에 0을 채우거나 순위를 표시하지 않는다.
- **FS8**은 구현 전에 공통 사업/SPC 계정·기준일·종료일, 일자별 순서, 시설별 잔액과 원금 이동, 기성·상계·선급·해지 의무의 출처 및 고유 ID, 보증 이행·채권 순위와 스냅샷/근거 버전을 계약에 명시해야 한다. 비교 결과에는 공통 평가범위와 완전성 검증이 필요하다. 실제 산출 활성화에는 위 증거 취득 및 계정 대사가 선행돼야 한다.
- DEV1의 월말 단일 시설 계산은 R5 재현에 사용됐다. RV6의 날짜별 다중 시설·종료 정산·배분 테스트는 아래 테스트 전용 구현에 해당한다. [DEV1 경계][dev1]

## 검증 재현

```powershell
python -m unittest discover -s experiments/r5-input-validation/tests -v
python experiments/rv6-termination-settlement/tests/test_oracle.py --write-report
python -m unittest discover -s experiments/rv6-termination-settlement/tests -v
python -m compileall -q experiments/rv6-termination-settlement/tests
python -m unittest discover -s urban-renewal-data/tests -q
```

- R5 오프라인 6건 통과. 저장된 입력 잠금과 기존 C1/DEV1의 부분 모델을 재현했다.
- RV6 T01–T14 14/14 통과, 저장 보고서 재생 일치. [합성 검증 기록](reports/synthetic_oracle.json)에 케이스별 입력, 수기 기대값·산출 근거, 테스트 코드 실행값, 차이, 판정을 보관한다. 차이는 정수의 경우 `actual - expected`, 그 외 일치는 `equal`이다. 원 단위 정수 계산이며 당일 순서는 입력 순서가 보존된다. 스냅샷은 테스트 메모리와 고정 증거 안에서 검증했다.
- 테스트 코드 컴파일 및 기존 금융 회귀 49건 통과.
- 실제 종료 사례 독립 검증은 0건이다. DEV1의 P25 통합, 실사·계정 접근, 외부 원본 재취득, 영속 저장·UI E2E는 실행하지 않았다.

[targets]: ../../urban-renewal-data/data/financial_document_targets.json
[s04]: ../../urban-renewal-data/data/financing_notice.json
[s16]: ../../urban-renewal-data/data/refinancing_guidelines_202509.json
[s10]: ../../urban-renewal-data/data/approved_plan_20250814.json
[s15]: ../../urban-renewal-data/data/buyer_interim_loan_202509.json
[s01]: ../r5-input-validation/reports/official_pdf_check.json
[s11]: ../../urban-renewal-data/data/management_plan_20240826.json
[lock]: ../r5-input-validation/source_lock.json
[crosswalk]: ../r5-input-validation/reports/crosswalk.json
[missing]: ../../urban-renewal-data/data/missing_inputs.csv
[dev1]: ../../domain/finance/dev1_model.py
