# R3 정비사업 공사비 가정(Construction Cost Assumptions) 연구 패키지

개별 도급계약 공시가 없는 국내 재개발·재건축 사업지의 `Finance` 공사비 단가 가정(`construction_rate_krw_m2`, `total_gfa_m2` 기준, `VAT 별도`, 기준월 `2026-10`)을 실증 근거로 정립하기 위한 연구 전용(Research-Only) 데이터셋·스크립트·검증 패키지입니다.

- 상세 연구 보고서: [REPORT.md](REPORT.md)
- 생산 데이터 수정, 서비스 통합, 운영 규칙 활성화, Git 커밋·PR 생성은 포함하지 않습니다.
- 기술통계(`n`, `min`, `P10`, `P25`, `P50`, `P75`, `P90`, `max`, `IQR`)만 사용하며 머신러닝·회귀모형을 사용하지 않습니다.

## 파일 구성

| 경로 | 설명 |
|---|---|
| `REPORT.md` | 정규화 규칙, KICT 지수 보정 평가, 기준일 보정 벤치마크표, 계층적 폴백 규칙, 한계 및 적용 조건 보고서 |
| `data/normalized_construction_cost_samples.json` / `.csv` | 출처·SHA-256·연면적 원천·지분율·VAT·기준일 보정 단가가 포함된 76건 사업 단위 정규화 표본 |
| `data/kict_cci_2020_100.json` / `.csv` | 한국건설기술연구원(KICT) 공식 `건설공사비지수(2020=100)` 월별 시계열 (`2000-01` ~ `2026-10` 잠정, 322개월) |
| `data/benchmark_tables_2026_10.json` / `.csv` | 계약 체제·지역·사업유형·공사규모·복잡도·민감도별 `2026-10` 보정 기술통계 벤치마크표 (43행) |
| `data/fallback_rules_v1.json` | 최소 표본수(`n >= 5`) 및 fail-closed 범위 가드가 적용된 계층적 폴백 규칙 테이블 |
| `data/external_reference_benchmarks.json` | 국토교통부 `기본형건축비`, 주거환경연구원 연도별 통계, 서울시 공개 입찰공고(`미아2`), 조달청 `PCAE` 제외 근거 |
| `data/source_manifest.json` | 모든 입력 원천의 URL·판본·SHA-256 매니페스트 |
| `scripts/build_benchmarks.py` | Python 표준 라이브러리 전용 오프라인 벤치마크·폴백 규칙 재생성 스크립트 |
| `scripts/lookup_benchmark.py` | 계층적 분류·폴백 조회기 참고 구현 |
| `tests/test_benchmarks.py` | 오프라인 데이터 무결성·재현성·폴백 규칙 단위 테스트 (`unittest`) |

## 오프라인 재현 및 검증

```powershell
python experiments\r3-construction-cost-assumptions\scripts\build_benchmarks.py
python experiments\r3-construction-cost-assumptions\scripts\lookup_benchmark.py
python -m unittest discover -s experiments\r3-construction-cost-assumptions\tests -v
```
