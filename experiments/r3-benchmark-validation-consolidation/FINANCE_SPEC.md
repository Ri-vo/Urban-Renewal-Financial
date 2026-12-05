# Finance 공사비·공사기간 벤치마크 구현 명세서 (R3 Consolidated Spec v1)

- 상태: **연구 확정 명세 (미연동 / 비승인)**. 프로덕션 적용 전 별도 서비스 연동 및 제품·법무·재무 승인 게이트가 필요하다.
- 기계 판독형 기준 파일:
  - 벤치마크 표: `data/consolidated_benchmarks_v1.json`, `data/consolidated_cost_benchmarks_v1.csv`, `data/consolidated_duration_benchmarks_v1.csv`
  - 결정론적 조회 규칙: `data/consolidated_lookup_rules_v1.json`
  - 참조 구현: `scripts/lookup_consolidated_assumptions.py`

---

## 1. 근거 우선순위 및 4단계 상태 분류

모든 공사비·공사기간 입력은 아래 4단계 우선순위를 엄격히 따르며, 하위 단계가 상위 단계를 덮어쓸 수 없다.

| 우선순위 | 분류 코드 (`classification`) | `evidence.status` | Finance 처리 원칙 |
|---:|---|---|---|
| 1 | `direct_contract_evidence` | `observed` (총액 가정 채택 시 `assumed`) | 검증된 사업지별 OpenDART 전체 도급계약 공시(`p33_construction_total` / 약정 공기)가 존재하면 **항상 최우선 적용** |
| 2 | `supported_benchmark` | `assumed` (사용자 확인 필수) | 표본·검증 요건을 충족한 통계 벤치마크. 출처·기준일·`n`·`P25–P75` 범위와 함께 사용자 확인 후 채택 |
| 3 | `reference_only` | `assumed` (경고 + 사용자 확인 필수) | 표본 부족(`non_seoul` `n=7`), 미검증 지역(수도권 외 공기), 또는 저특이도 폴백(`Rule 4/5`, `nationwide`). **참고치 경고 배지 필수 표시** |
| 4 | `insufficient_data` | `unknown` (`value = null`) | 비주거·모호 범위(`도시정비형` 세대수 미확인, `주거환경개선`) 또는 `total_gfa_m2` 미입력 총액. **Fail-Closed 차단 (`0` 대체 금지)** |

---

## 2. 공사비 단가 조회 명세 (`construction_rate_krw_m2`)

- **기준시점 및 지수**: `2026-10` (KICT 건설공사비지수 주거용건물 `136.31`, `2020=100`, 잠정)
- **필수 결합 조건**: `area_basis = "total_gfa_m2"` (지하 포함 건축연면적), `vat_basis = "excluded"` (부가세 별도)
- **허용 사업유형 (Fail-Closed Scope Gate)**: `redevelopment`, `reconstruction`, `small_scale`, 및 주거 세대수(`≥30세대`)가 확인된 `urban_env_residential`만 허용. 그 외는 `insufficient_data` 반환.
- **결정론적 2단계 조회 (LOO 검증 기반 단순화 — `region × project_type` 미사용)**:

| 계층 | 키 | `classification` | `n` | P25 (`KRW/m²`) | **P50 (`KRW/m²`)** | P75 (`KRW/m²`) | P50 (`만원/평`) | 제한 및 경고 |
|---|---|---|---:|---:|---:|---:|---:|---|
| Tier 1 | `seoul` | `supported_benchmark` | 17 | 2,372,237 | **2,667,401** | 2,843,477 | **881.8** | LOO MdAPE 9.29%, P90 15.71% (P10 `2,226,419`, P90 `2,970,350`) |
| Tier 1 | `non_seoul` | `reference_only` | 7 | 2,006,951 | **2,046,495** | 2,378,928 | **676.5** | 경기·인천 편중(5/7), 부산·지방 도 0건 (`n<10`으로 P10/P90 미제공) |
| Tier 2 | `nationwide` | `reference_only` | 24 | 2,343,520 | **2,488,710** | 2,800,243 | **822.7** | 지역 미상 시 최종 폴백 (서울 비중 70.8%) |
| Opt-in | `amended_legacy (seoul / non_seoul)` | `reference_only` | 8 / 5 | 1,923,465 / 1,806,844 | **1,990,265 / 1,845,489** | 2,175,903 / 1,896,554 | 657.9 / 610.1 | **2024년 이전 기존 계약 변경 시에만 명시적 Opt-in** (신규 혼합 금지) |

- **고난도 복합 플래그 (근거 없는 승수 금지)**:
  - `above_floors >= 35` → `high_rise_ge_35f_consider_p75_stress`
  - `below_floors >= 5` → `deep_basement_ge_5f_consider_p75_stress`
  - 임의 할증 승수 대신 `P75` 스트레스 시나리오 적용을 권고한다.
- **총액 산출 규칙**: `total_gfa_m2 > 0`이 주어질 때만 `ROUND_HALF_UP(total_gfa_m2 × unit_rate_p50_krw_m2)`을 산출하며, 미제공 시 `total_construction_cost_krw = null` 및 `total_gfa_m2_required_for_direct_construction_cost_krw` 경고를 유지한다.

---

## 3. 공사기간 조회 명세 (`construction_months`)

- **의미 구분 (혼용 금지)**: 건축물대장 `착공일 → 사용승인일` **물리적 공사기간(개월)**이며, 이주·철거(`관리처분→착공` 중앙값 21.0개월) 및 준공 후 정산·이전고시 기간은 포함하지 않는다.
- **주 기준 코호트**: 서울시 완료 아파트 `2015–2026` (`n = 1,044`, 전 셀 `n ≥ 25`)
- **최근 민감도 병행**: `2020–2026` (`n = 593`) P50/P75를 함께 반환하되, `n < 25`인 3개 셀(`36F+` `n=20`, `1000+|B0-B2` `n=18`, `150k+|B0-B2` `n=12`)에는 `recent_2020_2026_cell_sparse` 플래그를 부착한다.
- **결정론적 폴백 계층**:
  1. `Rule 0`: `above_floors >= 36` AND (`households >= 100` OR `total_gfa_m2 >= 15,000`) → `36F+` (`n=35`, **P50 `44.0m`**, P25–P75 `39.6–49.0m`, 최근 P50 `44.9m`)
  2. `Rule 1`: `households >= 30` AND `below_floors` 존재 → 세대수 4구간 × 지하(`B0-B2`/`B3+`) (8셀, `n=27~370`)
  3. `Rule 2`: `total_gfa_m2 > 0` AND `below_floors` 존재 → 연면적 4구간 × 지하(`B0-B2`/`B3+`) (8셀, `n=25~439`)
  4. `Rule 3a`: `households >= 30` 단독 → 세대수 5구간 (`n=102~431`)
  5. `Rule 3b`: `total_gfa_m2 > 0` 단독 → 연면적 5구간 (`n=58~539`)
  6. `Rule 4`: `above_floors >= 5` 단독 → 지상층수 4구간 (`reference_only`)
  7. `Rule 5`: 물리 제원 전무 → 서울 `≥300세대` 사전분포 (`n=345`, **P50 `35.5m`**, P75 `41.1m`, P90 `49.3m`, **`reference_only`**)
- **지역별 지지 등급**:
  - `서울특별시` (`Rule 0–3b`): `supported_benchmark`
  - `경기도` (`Rule 0–3b`): `supported_benchmark` + `gyeonggi_transfer_caveat_redevelopment_bias_minus_5m` 경고
  - `기타 시도` (`Rule 0–3b`) 및 전 지역 `Rule 4–5`: `reference_only`
- **Finance 시나리오 권장**: Base = `round(P50)`, Conservative = `P75` (또는 `2020–2026` 최근 P50/P75), PF 만기 Stress = `P90`.

---

## 4. Finance 연동 전 필수 선행 요건 (미구현 항목)

1. **`DevelopmentPlan` 스키마 확장**: `max_above_ground_floors`, `max_underground_floors`, `project_scope_type`(주거/비주거) 필드 추가 없이는 카탈로그 기반 조회가 `Rule 3a`/`Rule 5`에 머물고 `Rule 0/1/2` 및 비주거 자동 차단이 불가하다.
2. **사용자 확인 채택 경로 추가**: `ConstructionPricing.tsx`에 공시 총액 채택과 나란히 벤치마크 단가(`construction_rate_krw_m2`) 및 공기 채택 버튼을 추가하고, `budget.base_evidence.construction`에 `{status: "assumed", vat_basis: "excluded", as_of: "2026-10-31", source_ref, note(JSON: tier, n, p25/p50/p75, warnings)}`를 기록해야 한다.
3. **일정 변환 계층**: 정수 개월(`base_months_rounded`)을 사용자가 입력한 착공예정월(`YYYY-MM`)과 결합해 연속 `scenario.periods` 및 명시적 `payment_weights` 가정(예: 균등 또는 S-curve, `status="assumed"`)으로 변환하는 별도 UI/어댑터가 필요하다.
4. **출처·제한 보존**: 결과 화면과 Excel/PDF 내보내기(`investment_projection.py`, `investment_xlsx.py`)에서 벤치마크 가정은 확정 계약(`observed`)과 구분되는 `가정(assumed)` 및 `참고용(reference_only)` 경고를 유지해야 한다.
