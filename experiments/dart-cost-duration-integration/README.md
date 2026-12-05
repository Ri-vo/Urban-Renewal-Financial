# DART/KIND 전국 도급공시 공사비·공사기간 통합 산출물

- 기준 브랜치: `origin/main` (`55b20621`)
- 수집 범위: 상장 건설사 23개사(`2023-01-01` ~ `2026-12-05`) `단일판매ㆍ공급계약` 전체 목록 **2,346건** 전수 스캔 → 정비사업 관련 **405건**(20개 시공사, 15개 시·도) 파싱 완료.
- 최신 유효 버전 선별: 정정·공동도급 및 해지(4개 그룹) 반영 후 **최신 유효 공시 321건**(이력 보존용 구버전·해지 84건 별도 유지, `is_latest_valid=false`), **고유 공시 사업지 310건**.

## 고유 카탈로그 사업지 기준 서비스 커버리지 (`coverage_report.json`)

| 기준 카탈로그 | 고유 매칭 사업지 | 공사비 참조 가능(공시액+VAT) | 공사비 채택 가능(전체액+VAT) | 공사기간 채택 가능 | 참조+기간 교집합 | 채택+기간 교집합 |
|---|---:|---:|---:|---:|---:|---:|
| **`molit.csv` (1,566건, 17개 시·도)** | **112 (7.15%)** | 95 (84.8%) | 3 (2.7%) | 109 (97.3%) | 92 (82.1%) | 3 (2.7%) |
| **`urf:regional-catalog` (1,689건, 6개 시·도)** | **90 (5.33%)** | 77 (85.6%) | 4 (4.4%) | 87 (96.7%) | 74 (82.2%) | 4 (4.4%) |

## 조회·채택 정책

- `evidence.contract_disclosures`에는 정정 전 이력(`is_latest_valid=false`)을 포함한 전체 관측치를 보존한다.
- `RETAINED_CONTRACTS`(`services/review_ui/disclosure_comparison.py`), `load_and_identify`(`services/source_geo/batch_identification.py`), Finance UI(`ConstructionPricing.tsx`, `FinanceScheduleEditor.tsx`)는 **최신 유효 버전(`is_latest_valid=true`, `classification <> 'termination'`)만 조회·채택 대상**으로 노출한다.
