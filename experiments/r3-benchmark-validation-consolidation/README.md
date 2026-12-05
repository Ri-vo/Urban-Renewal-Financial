# R3 Construction Cost (R1) & Duration (R2) Benchmark Validation & Consolidation

연구 전용(research-only) R3 통합 검증 및 최종 벤치마크 명세 패키지입니다.  
기술통계 및 결정론적 검증만 사용하며(ML·회귀모형·추가 외부 수집 없음), 프로덕션 데이터·서비스 코드·Git 이력을 수정하지 않습니다.

## 디렉터리 구성

| 경로 | 설명 |
|---|---|
| `REPORT.md` | R3 통합 검증 보고서 (공사비 LOO·레짐 검증, 공사기간 LOO·무누수 시계열·비서울 전이성·결측 검증, 활성 카탈로그 커버리지 및 Finance 호환성) |
| `FINANCE_SPEC.md` | Finance 구현용 간결 명세서 (4단계 근거 우선순위, 최종 규칙, 출처·불확실성·적용 제한, 미구현 연동 요건) |
| `data/validation_results.json` | Part 1·2·3 전체 정량 검증 수치 및 원천 SHA-256 매니페스트 |
| `data/consolidated_benchmarks_v1.json` | 최종 통합 기계 판독형 벤치마크 표 (공사비 2-tier + 공사기간 Rule 0~5) |
| `data/consolidated_cost_benchmarks_v1.csv` | 통합 공사비 벤치마크 CSV (`2026-10`, `total_gfa_m2`, `VAT excluded`) |
| `data/consolidated_duration_benchmarks_v1.csv` | 통합 공사기간 벤치마크 CSV (`2015–2026` 주 기준 + `2020–2026` 민감도) |
| `data/consolidated_lookup_rules_v1.json` | 결정론적 조회 규칙 (직접계약 우선, Fail-Closed 범위 게이트, 지원/참고/부족 등급) |
| `scripts/run_r3_validation.py` | R1·R2·활성 카탈로그에서 모든 검증 수치와 통합 벤치마크·규칙을 결정론적으로 재생성 (Python stdlib 전용) |
| `scripts/lookup_consolidated_assumptions.py` | 결정론적 통합 조회 모듈 (공사비 + 공사기간 + 결합 상태 판정) |
| `tests/test_r3_consolidation.py` | 오프라인 단위 테스트 (`unittest`) |

## 오프라인 재현 및 검증 실행 (네트워크 불필요)

```powershell
python experiments/r3-benchmark-validation-consolidation/scripts/run_r3_validation.py
python -m unittest discover -s experiments/r3-benchmark-validation-consolidation/tests -v
```
