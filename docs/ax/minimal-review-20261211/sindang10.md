# 신당10 통합 수주 사전검토서 (Minimal)

- 응답 상태 `partial` · 범위 `minimal_report`
- Snapshot `e7ca6d1509a5dd7b322618d5ba9b8cc42eb42924d33aef3033124b36c1cc20b7` · 스키마 `ax-review-minimal-1` · archived `false`
- [실제 report 및 snapshot 응답 JSON (gzip)](sindang10-response.json.gz)

표의 `null`은 응답의 null이고, —는 해당 필드가 응답 행에 없음을 뜻한다. 표의 추가 필드와 메타데이터는 펼침 영역에 원래 JSON 값으로 표시한다.

<details>
<summary>Snapshot 입력 및 원천 결속</summary>

```json
{
  "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
  "event_version": 1,
  "revision": 2,
  "source_snapshot": "3245f50daf60a80b2c3e9ee9fc3351a917484cc6e8c635c6b3a079dc3c187eef",
  "source_version": "OA-22856@2026-06-30",
  "site_id": "seoul:OA-22856:2065",
  "catalog_id": "molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6:1185",
  "reference_date": "2026-05-28",
  "input_hash": "f0edc6cafbffa2cf60538e44ec584e202fd087c456fbcc5f4dd4dbe17845fe50"
}
```

</details>

<details>
<summary>Snapshot 섹션 상태와 미산정 사유</summary>

```json
{
  "profile": {
    "status": "partial"
  },
  "evidence": {
    "status": "partial"
  },
  "comparisons": {},
  "development": {},
  "legal": {
    "status": "partial",
    "reason": "ax426_retrieval_not_connected",
    "applicability": "needs_expert"
  },
  "macro": {
    "status": "unavailable",
    "reason": "macro_producer_not_connected"
  },
  "pf": {
    "status": "unavailable",
    "reason": "no_rate_in_returned_page",
    "scope": "reference_candidates_only"
  },
  "economics": {
    "status": "unavailable",
    "scope": "current_session",
    "missing_inputs": [
      "construction.weights",
      "finance.opening_balance_date",
      "finance.schedule",
      "general_sale",
      "general_sale.weights",
      "opening_cash",
      "scenario.opening_cash_krw",
      "scenario.periods"
    ],
    "unavailable_metrics": {
      "revenue": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale"
        ]
      },
      "scoped_margin_before_finance": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale"
        ]
      },
      "construction_cost_coverage_ratio": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale"
        ]
      },
      "finance_cost": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "scenario.periods",
          "finance.schedule"
        ]
      },
      "scoped_margin_after_finance": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale",
          "scenario.periods",
          "finance.schedule"
        ]
      },
      "project_cash_flow": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale",
          "scenario.periods",
          "general_sale.weights",
          "construction.weights"
        ]
      },
      "periods": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "scenario.periods",
          "general_sale",
          "general_sale.weights",
          "construction.weights",
          "finance.opening_balance_date",
          "opening_cash",
          "scenario.opening_cash_krw",
          "finance.schedule"
        ]
      },
      "remaining_funds": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      },
      "additional_funding_required": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      },
      "construction_and_financing_cost_coverage_ratio": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      },
      "cost_before_finance": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      }
    }
  },
  "candidate_economics": {
    "status": "unavailable",
    "scope": "unadopted_preliminary_candidate",
    "missing_inputs": [
      "construction.weights",
      "finance.opening_balance_date",
      "finance.schedule",
      "general_sale",
      "general_sale.weights",
      "opening_cash",
      "scenario.opening_cash_krw",
      "scenario.periods"
    ],
    "unavailable_metrics": {
      "revenue": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale"
        ]
      },
      "scoped_margin_before_finance": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale"
        ]
      },
      "construction_cost_coverage_ratio": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale"
        ]
      },
      "finance_cost": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "scenario.periods",
          "finance.schedule"
        ]
      },
      "scoped_margin_after_finance": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale",
          "scenario.periods",
          "finance.schedule"
        ]
      },
      "project_cash_flow": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "general_sale",
          "scenario.periods",
          "general_sale.weights",
          "construction.weights"
        ]
      },
      "periods": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "scenario.periods",
          "general_sale",
          "general_sale.weights",
          "construction.weights",
          "finance.opening_balance_date",
          "opening_cash",
          "scenario.opening_cash_krw",
          "finance.schedule"
        ]
      },
      "remaining_funds": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      },
      "additional_funding_required": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      },
      "construction_and_financing_cost_coverage_ratio": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      },
      "cost_before_finance": {
        "reason": "finance_cost_scope_unresolved",
        "missing_inputs": [
          "semantic_scope"
        ]
      }
    }
  },
  "risk": {
    "status": "partial"
  }
}
```

</details>

## 사업 규모 및 현황

응답 섹션 `profile` · 원천 섹션 `profile`, `evidence`

### 사업 규모 및 현황

표 `project_profile` · 응답 11행

| field | value | scope | evidence_status | status |
| --- | --- | --- | --- | --- |
| `"total_units"` | `1426` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"allocations"` | `{"rental": 261, "general_sale": null, "member_including_reserved": null}` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"areas"` | `{"commercial_far_m2": null, "below_grade_gfa_m2": null, "legal_site_area_m2": null, "building_footprint_m2": null, "above_grade_excluded_m2": null, "other_residential_far_m2": null}` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"reference_date"` | `"2026-05-28"` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"시도"` | `"서울특별시"` | `"project_review_basic_information"` | — | `"available"` |
| `"시군구"` | `"중구"` | `"project_review_basic_information"` | — | `"available"` |
| `"구역명칭"` | `"신당제10"` | `"project_review_basic_information"` | — | `"available"` |
| `"사업유형"` | `"1)재개발(주택정비)"` | `"project_review_basic_information"` | — | `"available"` |
| `"사업시행자"` | `"1)조합"` | `"project_review_basic_information"` | — | `"available"` |
| `"현 사업추진단계"` | `"4)조합설립인가"` | `"project_review_basic_information"` | — | `"available"` |
| `"공급 예정 세대수"` | `"1423"` | `"project_review_basic_information"` | — | `"available"` |

## 분양시장

응답 섹션 `market` · 원천 섹션 `comparisons`

### 지역 실거래 표본 (조회 페이지)

표 `market_transactions` · 응답 30행

| row | date | name | district | exclusive_m2 | price_krw | distance_m | krw_per_exclusive_m2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `1` | `"2026-10-30"` | `"남산타운"` | `"11140"` | `"59.94"` | `1575000000` | `null` | `26276276` |
| `2` | `"2026-10-30"` | `"남산타운"` | `"11140"` | `"84.88"` | `1595000000` | `null` | `18791235` |
| `3` | `"2026-10-29"` | `"래미안하이베르"` | `"11140"` | `"84.98"` | `1780000000` | `null` | `20946105` |
| `4` | `"2026-10-28"` | `"약수하이츠"` | `"11140"` | `"65.37"` | `1670000000` | `null` | `25546887` |
| `5` | `"2026-10-28"` | `"약수하이츠"` | `"11140"` | `"84.88"` | `1860000000` | `null` | `21913289` |
| `6` | `"2026-10-28"` | `"래미안하이베르"` | `"11140"` | `"84.98"` | `1770000000` | `null` | `20828430` |
| `7` | `"2026-10-27"` | `"바비엥3"` | `"11140"` | `"70.46"` | `648000000` | `null` | `9196707` |
| `8` | `"2026-10-26"` | `"롯데캐슬"` | `"11140"` | `"59.94"` | `1180000000` | `null` | `19686353` |
| `9` | `"2026-10-25"` | `"브라운스톤서울"` | `"11140"` | `"84.878"` | `1450000000` | `null` | `17083343` |
| `10` | `"2026-10-22"` | `"남산타운"` | `"11140"` | `"59.94"` | `1595000000` | `null` | `26609943` |
| `11` | `"2026-10-21"` | `"남산타운"` | `"11140"` | `"84.88"` | `1680000000` | `null` | `19792648` |
| `12` | `"2026-10-20"` | `"삼성"` | `"11140"` | `"84.96"` | `1635000000` | `null` | `19244350` |
| `13` | `"2026-10-17"` | `"삼성"` | `"11140"` | `"59.97"` | `1490000000` | `null` | `24845756` |
| `14` | `"2026-10-10"` | `"삼성사이버빌리지"` | `"11140"` | `"84.95"` | `1935000000` | `null` | `22778105` |
| `15` | `"2026-10-09"` | `"롯데캐슬"` | `"11140"` | `"84.97"` | `1345000000` | `null` | `15829116` |
| `16` | `"2026-10-09"` | `"한진해모로"` | `"11140"` | `"84.96"` | `1350000000` | `null` | `15889831` |
| `17` | `"2026-10-08"` | `"순화동더샵"` | `"11140"` | `"84.9"` | `1350000000` | `null` | `15901060` |
| `18` | `"2026-10-07"` | `"롯데캐슬"` | `"11140"` | `"59.94"` | `1150000000` | `null` | `19185853` |
| `19` | `"2026-10-03"` | `"삼성"` | `"11140"` | `"84.96"` | `1630000000` | `null` | `19185499` |
| `20` | `"2026-10-01"` | `"약수하이츠"` | `"11140"` | `"84.88"` | `1800000000` | `null` | `21206409` |
| `21` | `"2026-09-29"` | `"남산타운"` | `"11140"` | `"84.88"` | `1740000000` | `null` | `20499529` |
| `22` | `"2026-09-29"` | `"남산타운"` | `"11140"` | `"59.94"` | `1560000000` | `null` | `26026026` |
| `23` | `"2026-09-23"` | `"덕수궁롯데캐슬"` | `"11140"` | `"82.3212"` | `1870000000` | `null` | `22715898` |
| `24` | `"2026-09-23"` | `"남산타운"` | `"11140"` | `"59.94"` | `1585000000` | `null` | `26443110` |
| `25` | `"2026-09-22"` | `"현대"` | `"11140"` | `"66.6"` | `1255000000` | `null` | `18843844` |
| `26` | `"2026-09-21"` | `"약수(372-2796)"` | `"11140"` | `"65.02"` | `327770000` | `null` | `5041064` |
| `27` | `"2026-09-21"` | `"약수(372-2796)"` | `"11140"` | `"65.02"` | `328040000` | `null` | `5045217` |
| `28` | `"2026-09-16"` | `"한진해모로"` | `"11140"` | `"84.96"` | `1420000000` | `null` | `16713748` |
| `29` | `"2026-09-16"` | `"롯데캐슬"` | `"11140"` | `"59.94"` | `1105000000` | `null` | `18435102` |
| `30` | `"2026-09-15"` | `"삼성사이버빌리지"` | `"11140"` | `"84.93"` | `1740000000` | `null` | `20487460` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "id": "11140:202610:1:16",
    "transaction_complex_id": "11140-28",
    "build_year": 2002,
    "pnu": "1114016200108440000",
    "parcel_edition": null,
    "reb_id": "11140100000123",
    "location_basis": "administrative_region"
  },
  {
    "row": 2,
    "id": "11140:202610:1:17",
    "transaction_complex_id": "11140-28",
    "build_year": 2002,
    "pnu": "1114016200108440000",
    "parcel_edition": null,
    "reb_id": "11140100000123",
    "location_basis": "administrative_region"
  },
  {
    "row": 3,
    "id": "11140:202610:1:4",
    "transaction_complex_id": "11140-1141",
    "build_year": 2011,
    "pnu": "1114016200108510000",
    "parcel_edition": null,
    "reb_id": "11140120147235",
    "location_basis": "administrative_region"
  },
  {
    "row": 4,
    "id": "11140:202610:1:6",
    "transaction_complex_id": "11140-37",
    "build_year": 1999,
    "pnu": "1114016200108420000",
    "parcel_edition": null,
    "reb_id": "11140100000132",
    "location_basis": "administrative_region"
  },
  {
    "row": 5,
    "id": "11140:202610:1:7",
    "transaction_complex_id": "11140-37",
    "build_year": 1999,
    "pnu": "1114016200108420000",
    "parcel_edition": null,
    "reb_id": "11140100000132",
    "location_basis": "administrative_region"
  },
  {
    "row": 6,
    "id": "11140:202610:1:19",
    "transaction_complex_id": "11140-1141",
    "build_year": 2011,
    "pnu": "1114016200108510000",
    "parcel_edition": null,
    "reb_id": "11140120147235",
    "location_basis": "administrative_region"
  },
  {
    "row": 7,
    "id": "11140:202610:1:12",
    "transaction_complex_id": "11140-1010",
    "build_year": 2006,
    "pnu": "1114016800102150000",
    "parcel_edition": null,
    "reb_id": "11140120059611",
    "location_basis": "administrative_region"
  },
  {
    "row": 8,
    "id": "11140:202610:1:24",
    "transaction_complex_id": "11140-1039",
    "build_year": 2008,
    "pnu": "1114016500125450000",
    "parcel_edition": null,
    "reb_id": "11140120092128",
    "location_basis": "administrative_region"
  },
  {
    "row": 9,
    "id": "11140:202610:1:11",
    "transaction_complex_id": "11140-1000",
    "build_year": 2006,
    "pnu": "1114017100103550000",
    "parcel_edition": null,
    "reb_id": "11140120034402",
    "location_basis": "administrative_region"
  },
  {
    "row": 10,
    "id": "11140:202610:1:13",
    "transaction_complex_id": "11140-28",
    "build_year": 2002,
    "pnu": "1114016200108440000",
    "parcel_edition": null,
    "reb_id": "11140100000123",
    "location_basis": "administrative_region"
  },
  {
    "row": 11,
    "id": "11140:202610:1:8",
    "transaction_complex_id": "11140-28",
    "build_year": 2002,
    "pnu": "1114016200108440000",
    "parcel_edition": null,
    "reb_id": "11140100000123",
    "location_basis": "administrative_region"
  },
  {
    "row": 12,
    "id": "11140:202610:1:28",
    "transaction_complex_id": "11140-32",
    "build_year": 1999,
    "pnu": "1114016200108430000",
    "parcel_edition": null,
    "reb_id": "11140100000127",
    "location_basis": "administrative_region"
  },
  {
    "row": 13,
    "id": "11140:202610:1:30",
    "transaction_complex_id": "11140-32",
    "build_year": 1999,
    "pnu": "1114016200108430000",
    "parcel_edition": null,
    "reb_id": "11140100000127",
    "location_basis": "administrative_region"
  },
  {
    "row": 14,
    "id": "11140:202610:1:38",
    "transaction_complex_id": "11140-51",
    "build_year": 2001,
    "pnu": "1114017100102000000",
    "parcel_edition": null,
    "reb_id": "11140100000146",
    "location_basis": "administrative_region"
  },
  {
    "row": 15,
    "id": "11140:202610:1:40",
    "transaction_complex_id": "11140-1039",
    "build_year": 2008,
    "pnu": "1114016500125450000",
    "parcel_edition": null,
    "reb_id": "11140120092128",
    "location_basis": "administrative_region"
  },
  {
    "row": 16,
    "id": "11140:202610:1:41",
    "transaction_complex_id": "11140-1012",
    "build_year": 2001,
    "pnu": "1114016200108450000",
    "parcel_edition": null,
    "reb_id": "11140120064716",
    "location_basis": "administrative_region"
  },
  {
    "row": 17,
    "id": "11140:202610:1:36",
    "transaction_complex_id": "11140-1016",
    "build_year": 2007,
    "pnu": "1114016800101510000",
    "parcel_edition": null,
    "reb_id": "11140120066676",
    "location_basis": "administrative_region"
  },
  {
    "row": 18,
    "id": "11140:202610:1:42",
    "transaction_complex_id": "11140-1039",
    "build_year": 2008,
    "pnu": "1114016500125450000",
    "parcel_edition": null,
    "reb_id": "11140120092128",
    "location_basis": "administrative_region"
  },
  {
    "row": 19,
    "id": "11140:202610:1:34",
    "transaction_complex_id": "11140-32",
    "build_year": 1999,
    "pnu": "1114016200108430000",
    "parcel_edition": null,
    "reb_id": "11140100000127",
    "location_basis": "administrative_region"
  },
  {
    "row": 20,
    "id": "11140:202610:1:39",
    "transaction_complex_id": "11140-37",
    "build_year": 1999,
    "pnu": "1114016200108420000",
    "parcel_edition": null,
    "reb_id": "11140100000132",
    "location_basis": "administrative_region"
  },
  {
    "row": 21,
    "id": "11140:202609:1:15",
    "transaction_complex_id": "11140-28",
    "build_year": 2002,
    "pnu": "1114016200108440000",
    "parcel_edition": null,
    "reb_id": "11140100000123",
    "location_basis": "administrative_region"
  },
  {
    "row": 22,
    "id": "11140:202609:1:16",
    "transaction_complex_id": "11140-28",
    "build_year": 2002,
    "pnu": "1114016200108440000",
    "parcel_edition": null,
    "reb_id": "11140100000123",
    "location_basis": "administrative_region"
  },
  {
    "row": 23,
    "id": "11140:202609:1:19",
    "transaction_complex_id": "11140-1277",
    "build_year": 2016,
    "pnu": "1114016800102170000",
    "parcel_edition": null,
    "reb_id": "11140120345549",
    "location_basis": "administrative_region"
  },
  {
    "row": 24,
    "id": "11140:202609:1:20",
    "transaction_complex_id": "11140-28",
    "build_year": 2002,
    "pnu": "1114016200108440000",
    "parcel_edition": null,
    "reb_id": "11140100000123",
    "location_basis": "administrative_region"
  },
  {
    "row": 25,
    "id": "11140:202609:1:12",
    "transaction_complex_id": "11140-40",
    "build_year": 1993,
    "pnu": "1114016200108400000",
    "parcel_edition": null,
    "reb_id": "11140100000135",
    "location_basis": "administrative_region"
  },
  {
    "row": 26,
    "id": "11140:202609:1:2",
    "transaction_complex_id": "11140-35",
    "build_year": 1969,
    "pnu": "1114016200103722796",
    "parcel_edition": null,
    "reb_id": "11140100000130",
    "location_basis": "administrative_region"
  },
  {
    "row": 27,
    "id": "11140:202609:1:4",
    "transaction_complex_id": "11140-35",
    "build_year": 1969,
    "pnu": "1114016200103722796",
    "parcel_edition": null,
    "reb_id": "11140100000130",
    "location_basis": "administrative_region"
  },
  {
    "row": 28,
    "id": "11140:202609:1:24",
    "transaction_complex_id": "11140-1012",
    "build_year": 2001,
    "pnu": "1114016200108450000",
    "parcel_edition": null,
    "reb_id": "11140120064716",
    "location_basis": "administrative_region"
  },
  {
    "row": 29,
    "id": "11140:202609:1:25",
    "transaction_complex_id": "11140-1039",
    "build_year": 2008,
    "pnu": "1114016500125450000",
    "parcel_edition": null,
    "reb_id": "11140120092128",
    "location_basis": "administrative_region"
  },
  {
    "row": 30,
    "id": "11140:202609:1:11",
    "transaction_complex_id": "11140-51",
    "build_year": 2001,
    "pnu": "1114017100102000000",
    "parcel_edition": null,
    "reb_id": "11140100000146",
    "location_basis": "administrative_region"
  }
]
```

</details>

<details>
<summary>표 메타데이터 및 출처</summary>

```json
{
  "sample": {
    "transaction_count": 462,
    "complex_count": 45,
    "largest_complex_transaction_count": 107,
    "transaction_weighted_krw_per_exclusive_m2": {
      "q1": 15125878,
      "median": 19321395,
      "q3": 23611836
    },
    "complex_weighted_krw_per_exclusive_m2": {
      "q1": 9617851,
      "median": 12965429,
      "q3": 21088596
    },
    "krw_per_target_unit": null
  },
  "state": "observed",
  "period": [
    "2025-11-01",
    "2026-10-31"
  ],
  "sources": {
    "supply": {
      "dataset": "supply",
      "scope": "pinned_market_capture",
      "edition_id": "urf:applyhome-supply-bundle:9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449",
      "source_snapshot_id": "urf:applyhome-supply-bundle:9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449",
      "sha256": "9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449",
      "reference_date": null,
      "acquired_at": null,
      "boundary_edition": null
    },
    "complexes": {
      "dataset": "complexes",
      "scope": "pinned_market_capture",
      "edition_id": "reb:15106861:87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d",
      "source_snapshot_id": "reb:15106861:87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d",
      "sha256": "87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d",
      "reference_date": "2026-08-31",
      "acquired_at": null,
      "boundary_edition": null
    },
    "occupancy": {
      "dataset": "occupancy",
      "scope": "pinned_market_capture",
      "edition_id": "reb:15111714:occupancy:b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060",
      "source_snapshot_id": "reb:15111714:occupancy:b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060",
      "sha256": "b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060",
      "reference_date": "2026-06-30",
      "acquired_at": "2026-11-25T09:33:51.066026+00:00",
      "boundary_edition": null
    },
    "competition": {
      "dataset": "competition",
      "scope": "pinned_market_capture",
      "edition_id": "applyhome:15098905:competition-capture:5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036",
      "source_snapshot_id": "applyhome:15098905:competition-capture:5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036",
      "sha256": "5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036",
      "reference_date": null,
      "acquired_at": null,
      "boundary_edition": null
    },
    "transactions": {
      "dataset": "transactions",
      "scope": "pinned_market_capture",
      "edition_id": "molit:15126468:detail-capture:80db650f0ff42e61a4cfbc3379c8be8ece61d61a68624906d197663b5cb92f69",
      "source_snapshot_id": "molit:15126468:detail-capture:80db650f0ff42e61a4cfbc3379c8be8ece61d61a68624906d197663b5cb92f69",
      "sha256": "80db650f0ff42e61a4cfbc3379c8be8ece61d61a68624906d197663b5cb92f69",
      "reference_date": null,
      "acquired_at": "2026-12-04T17:41:18.935069+00:00",
      "boundary_edition": null
    },
    "housing_models": {
      "dataset": "housing_models",
      "scope": "pinned_market_capture",
      "edition_id": "applyhome:15101047:f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642",
      "source_snapshot_id": "applyhome:15101047:f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642",
      "sha256": "f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642",
      "reference_date": null,
      "acquired_at": "2026-11-25T09:33:50.009896+00:00",
      "boundary_edition": null
    }
  },
  "filters": {
    "scope": "district",
    "months": 12,
    "radius_m": null,
    "area_min": "59",
    "area_max": "85",
    "age_min": null,
    "age_max": null,
    "property_type": "apartment",
    "include": [],
    "exclude": [],
    "deal": "brokered"
  }
}
```

</details>

### 검토된 최초 공급 사례

표 `market_supply` · 응답 0행

`rows: []`

## 유사사업 및 도급조건

응답 섹션 `contracts` · 원천 섹션 `comparisons`, `evidence`

### 미확인 도급공시 참고 후보

표 `contract_disclosures` · 응답 3행

| row | project_name | issuer | publication_date | receipt_no | relationship | status |
| --- | --- | --- | --- | --- | --- | --- |
| `1` | `"신당제10"` | `"GS건설"` | `"2025-12-23"` | `"20251223800423"` | `"unverified"` | `"disclosure_available"` |
| `2` | `"신당제10"` | `"HDC현대산업개발"` | `"2025-12-23"` | `"20251223800465"` | `"unverified"` | `"disclosure_available"` |
| `3` | `"신당제10"` | `null` | `"2025-12-23"` | `null` | `"unverified"` | `"derived"` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "edition": "redevelopment:review:f897bc32a8ef599a6b987b6cb704f97b21d0098f298fc2c3d59b1c99d1431463",
    "record_id": "20251223800423",
    "source_id": "redevelopment:review",
    "observation": {
      "vat_basis": "excluded",
      "contract_date": "2025-12-23",
      "source_sha256": "49024937088dd5d841d94650f76c6b3698fa98e295e0e53dd4c34e2b4e87cb42",
      "classification": "initial",
      "document_status": "disclosure_available",
      "total_amount_krw": null,
      "official_project_id": "140900000749O48",
      "participation_ratio": "0.51",
      "review_observations": [
        {
          "kind": "initial_contract",
          "unit": "원",
          "field": "construction_contract",
          "label": "GS건설 지분 계약액",
          "scope": "Contractor share 51%, VAT excluded",
          "value": "314572080000",
          "edition": "20251223800423",
          "locator": "/html/head/meta/body/div/div/table/tbody/tr[3]",
          "vat_basis": "excluded",
          "limitation": "See targeted reconciliation",
          "source_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
          "document_id": "20251223800423",
          "observed_at": "2026-11-25T12:28:50.196795+00:00",
          "verification": "reviewed",
          "original_unit": "KRW",
          "source_sha256": "49024937088dd5d841d94650f76c6b3698fa98e295e0e53dd4c34e2b4e87cb42",
          "classification": "contractor_attributable",
          "original_value": "314572080000",
          "reference_date": "2025-12-23",
          "limitation_detail": "최초 공시 범위 · 정정 및 후속 변경 미확인",
          "participation_pct": 51
        }
      ],
      "disclosed_amount_krw": "314572080000",
      "public_disclosure_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
      "signed_contract_status": "missing_evidence",
      "attributable_amount_krw": "314572080000"
    },
    "source_sha256": "f897bc32a8ef599a6b987b6cb704f97b21d0098f298fc2c3d59b1c99d1431463"
  },
  {
    "row": 2,
    "edition": "redevelopment:review:f897bc32a8ef599a6b987b6cb704f97b21d0098f298fc2c3d59b1c99d1431463",
    "record_id": "20251223800465",
    "source_id": "redevelopment:review",
    "observation": {
      "vat_basis": "excluded",
      "contract_date": "2025-12-23",
      "source_sha256": "401541090c34a43bce47632f63317df42b63aa94b44f85f601b8aebb8b80a353",
      "classification": "initial",
      "document_status": "disclosure_available",
      "total_amount_krw": null,
      "official_project_id": "140900000749O48",
      "participation_ratio": "0.49",
      "review_observations": [
        {
          "kind": "initial_contract",
          "unit": "원",
          "field": "construction_contract",
          "label": "HDC현대산업개발 지분 계약액",
          "scope": "Contractor share 49%, VAT excluded",
          "value": "302235920000",
          "edition": "20251223800465",
          "locator": "/html/head/meta/body/div/div/table/tbody/tr[3]",
          "vat_basis": "excluded",
          "limitation": "See targeted reconciliation",
          "source_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800465",
          "document_id": "20251223800465",
          "observed_at": "2026-11-25T12:28:50.197794+00:00",
          "verification": "reviewed",
          "original_unit": "KRW",
          "source_sha256": "401541090c34a43bce47632f63317df42b63aa94b44f85f601b8aebb8b80a353",
          "classification": "contractor_attributable",
          "original_value": "302235920000",
          "reference_date": "2025-12-23",
          "limitation_detail": "최초 공시 범위 · 정정 및 후속 변경 미확인",
          "participation_pct": 49
        }
      ],
      "disclosed_amount_krw": "302235920000",
      "public_disclosure_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800465",
      "signed_contract_status": "missing_evidence",
      "attributable_amount_krw": "302235920000",
      "duplicate_corroboration": {
        "unit": "KRW",
        "locator": "/html/head/meta/body/div/div/table/tbody/tr[3]",
        "site_id": "sindang10",
        "dev1_path": "scenario.construction_rate_krw_m2",
        "transform": "External reference or assumption anchor",
        "source_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800488",
        "document_id": "20251223800488",
        "acquired_utc": "2026-11-25T12:28:50.213795+00:00",
        "source_value": "302235920000",
        "source_sha256": "2b44f0066a0ba6c1c72404ef1a4c6691de3ed49148a9505afe816ab6db550193",
        "classification": "observed",
        "coverage_scope": "Parent duplicate confirmation",
        "original_label": "계약금액",
        "normalized_value": "302235920000",
        "publication_date": "2025-12-23",
        "missing_or_conflict": "See targeted reconciliation",
        "independent_validation": "Reference 2025-12-23, version 20251223800488"
      }
    },
    "source_sha256": "f897bc32a8ef599a6b987b6cb704f97b21d0098f298fc2c3d59b1c99d1431463"
  },
  {
    "row": 3,
    "edition": "redevelopment:review:f897bc32a8ef599a6b987b6cb704f97b21d0098f298fc2c3d59b1c99d1431463",
    "record_id": "initial-consortium",
    "source_id": "redevelopment:review",
    "observation": {
      "official_project_id": "140900000749O48",
      "review_observations": [
        {
          "kind": "derived",
          "unit": "원",
          "field": "construction_contract",
          "label": "최초 공시 컨소시엄 총액",
          "scope": "동일 조합 및 공사 개요의 GS·HDC 업체 지분 합계",
          "value": 616808000000,
          "edition": "20251223800423 + 20251223800465",
          "vat_basis": "excluded",
          "limitation": "서명본 및 후속 변경 미확인",
          "source_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
          "document_id": "20251223800423 + 20251223800465",
          "source_refs": [
            {
              "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
              "sha256": "49024937088dd5d841d94650f76c6b3698fa98e295e0e53dd4c34e2b4e87cb42",
              "document_id": "20251223800423"
            },
            {
              "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800465",
              "sha256": "401541090c34a43bce47632f63317df42b63aa94b44f85f601b8aebb8b80a353",
              "document_id": "20251223800465"
            }
          ],
          "verification": "derived",
          "source_sha256": null,
          "classification": "initial_consortium_total",
          "reference_date": "2025-12-23"
        }
      ]
    },
    "source_sha256": "f897bc32a8ef599a6b987b6cb704f97b21d0098f298fc2c3d59b1c99d1431463"
  }
]
```

</details>

<details>
<summary>표 메타데이터 및 출처</summary>

```json
{
  "state": "available",
  "scope": "unverified_reference_only"
}
```

</details>

### 도급·공사기간 비교 근거

표 `contract_benchmark` · 응답 3행

| row | purpose | label | value | unit | status | scope | sample_n |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `1` | `"construction_cost"` | `"공사비 총액"` | `616808000000` | `"KRW"` | `"direct_contract_evidence"` | `"reference_not_adopted"` | `null` |
| `2` | `"construction_cost"` | `"대표 공사비 단가"` | `null` | `"KRW/m2"` | `"unavailable"` | `"reference_not_adopted"` | `null` |
| `3` | `"construction_duration"` | `"대표 공사기간"` | `37.55` | `"month"` | `"supported_benchmark"` | `"reference_not_adopted"` | `102` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "field": "total_construction_cost_krw",
    "source_ref": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
    "edition": "20251223800423 + 20251223800465",
    "reference_date": "2025-12-23",
    "area_basis": "disclosed_whole_contract",
    "vat_basis": "excluded",
    "duration_semantics": null,
    "requires_user_confirmation": true,
    "limitations": [
      "과거 도급계약 공시 총액이며 후속 변경계약 및 실제 준공 정산 공사비는 별도 확인이 필요합니다."
    ]
  },
  {
    "row": 2,
    "field": "unit_rate_p50_krw_m2",
    "source_ref": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
    "edition": "20251223800423 + 20251223800465",
    "reference_date": "2025-12-23",
    "area_basis": "disclosed_whole_contract",
    "vat_basis": "excluded",
    "duration_semantics": null,
    "requires_user_confirmation": true,
    "limitations": [
      "과거 도급계약 공시 총액이며 후속 변경계약 및 실제 준공 정산 공사비는 별도 확인이 필요합니다."
    ]
  },
  {
    "row": 3,
    "field": "base_months_p50",
    "source_ref": "urf-r3-consolidated-lookup-rules-v1:duration:rule_3a_households_only:1000+",
    "edition": "urf-r3-consolidated-lookup-rules-v1",
    "reference_date": "2026-10-31",
    "area_basis": null,
    "vat_basis": null,
    "duration_semantics": "observed_physical_construction_period_start_to_use_approval_months",
    "requires_user_confirmation": true,
    "limitations": [
      "건축물대장 착공일~사용승인일 기준 물리적 공사기간(개월)이며, 이주·철거(관리처분→착공 중앙값 21.0개월) 및 준공 후 정산·이전고시 기간은 포함하지 않습니다.",
      "주 기준 코호트는 서울시 완료 아파트 2015–2026(n=1,044)이며, 최근 장기화 추세 확인을 위해 2020–2026(n=593) 민감도를 병행 제공합니다."
    ]
  }
]
```

</details>

## 개발계획 및 Legal

응답 섹션 `development` · 원천 섹션 `development`, `legal`

### 현재·미채택 후보 개발조건

표 `development_conditions` · 응답 20행

| row | scope | field | label | value | unit | evidence_status | status | reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `1` | `"current_session"` | `"total_units"` | `"총세대수"` | `"1426"` | `"units"` | `"observed"` | `"available"` | `null` |
| `2` | `"current_session"` | `"general_sale_units"` | `"일반분양 세대수"` | `null` | `"units"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `3` | `"current_session"` | `"member_units"` | `"조합원·보류지 세대수"` | `null` | `"units"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `4` | `"current_session"` | `"rental_units"` | `"임대 세대수"` | `"261"` | `"units"` | `"observed"` | `"available"` | `null` |
| `5` | `"current_session"` | `"legal_site_area_m2"` | `"법정 대지면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `6` | `"current_session"` | `"total_gfa_m2"` | `"총연면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `7` | `"current_session"` | `"far_counted_gfa_m2"` | `"용적률 산입 연면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `8` | `"current_session"` | `"mathematical_far_percent"` | `"산술 용적률"` | `null` | `"percent"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `9` | `"current_session"` | `"bcr_percent"` | `"건폐율"` | `null` | `"percent"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `10` | `"current_session"` | `"construction_basis_area_m2"` | `"공사비 산정 면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `11` | `"unadopted_preliminary_candidate"` | `"total_units"` | `"총세대수"` | `"1426"` | `"units"` | `"observed"` | `"available"` | `null` |
| `12` | `"unadopted_preliminary_candidate"` | `"general_sale_units"` | `"일반분양 세대수"` | `null` | `"units"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `13` | `"unadopted_preliminary_candidate"` | `"member_units"` | `"조합원·보류지 세대수"` | `null` | `"units"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `14` | `"unadopted_preliminary_candidate"` | `"rental_units"` | `"임대 세대수"` | `"261"` | `"units"` | `"observed"` | `"available"` | `null` |
| `15` | `"unadopted_preliminary_candidate"` | `"legal_site_area_m2"` | `"법정 대지면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `16` | `"unadopted_preliminary_candidate"` | `"total_gfa_m2"` | `"총연면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `17` | `"unadopted_preliminary_candidate"` | `"far_counted_gfa_m2"` | `"용적률 산입 연면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `18` | `"unadopted_preliminary_candidate"` | `"mathematical_far_percent"` | `"산술 용적률"` | `null` | `"percent"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `19` | `"unadopted_preliminary_candidate"` | `"bcr_percent"` | `"건폐율"` | `null` | `"percent"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `20` | `"unadopted_preliminary_candidate"` | `"construction_basis_area_m2"` | `"공사비 산정 면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 2,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 3,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 4,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 5,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 6,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 7,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 8,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 9,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 10,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 11,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 12,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 13,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 14,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 15,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 16,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 17,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 18,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 19,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  },
  {
    "row": 20,
    "evidence_ids": [
      "Junggu-2026-21",
      "DART-20251223800423",
      "DART-20251223800465"
    ],
    "source_version": "p33-data-sindang10-partial-v2",
    "reference_date": "2026-05-28",
    "plan_id": "p33-data-sindang10-partial-v2",
    "input_snapshot_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e"
  }
]
```

</details>

<details>
<summary>표 메타데이터 및 출처</summary>

```json
{
  "candidate_status": "available",
  "candidate_reason": null,
  "candidate_binding": {
    "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
    "event_version": 1,
    "revision": 2
  }
}
```

</details>

## Macro 및 PF

응답 섹션 `financing` · 원천 섹션 `macro`, `pf`

### PF 참고 금리 관측

표 `pf_rates` · 응답 0행

`rows: []`

## 지원 경제조건

응답 섹션 `economics` · 원천 섹션 `economics`, `candidate_economics`

### 현재 검토조건의 지원 경제지표

표 `current_economics` · 응답 9행

| metric | label | unit | value | status | reason | missing_inputs |
| --- | --- | --- | --- | --- | --- | --- |
| `"revenue"` | `"일반분양 수입"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale"]` |
| `"cost_before_finance"` | `"금융비 전 지원 공사비"` | `"KRW"` | `null` | `"unavailable"` | `"finance_cost_scope_unresolved"` | `["semantic_scope"]` |
| `"finance_cost"` | `"금융비용"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["scenario.periods", "finance.schedule"]` |
| `"scoped_margin_before_finance"` | `"금융비 전 부분 차액"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale"]` |
| `"scoped_margin_after_finance"` | `"금융비 후 부분 차액"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale", "scenario.periods", "finance.schedule"]` |
| `"construction_cost_coverage_ratio"` | `"직접공사비 충당률"` | `"ratio"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale"]` |
| `"construction_and_financing_cost_coverage_ratio"` | `"공사비·금융비 충당률"` | `"ratio"` | `null` | `"unavailable"` | `"finance_cost_scope_unresolved"` | `["semantic_scope"]` |
| `"pre_financing_max_cash_shortfall"` | `"금융비 전 최대 부족액"` | `"KRW"` | `null` | `"unavailable"` | `"metric_unavailable"` | `[]` |
| `"maximum_cash_deficit"` | `"최대 자금부족액"` | `"KRW"` | `null` | `"unavailable"` | `"metric_unavailable"` | `[]` |

<details>
<summary>표 메타데이터 및 출처</summary>

```json
{
  "binding": {
    "contract_version": "dev1-financial-2.0",
    "model_version": "dev1-monthly-2.0",
    "quantity_model_version": "c1-proposal-1",
    "site_id": "seoul:OA-22856:2065",
    "plan_id": "p33-data-sindang10-partial-v2",
    "plan_version": 2,
    "source_version": "p33-data-sindang10-partial-v2",
    "scenario_id": "p33-data-sindang10-partial-v2",
    "scenario_version": 2,
    "quantity_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e",
    "scenario_hash": "ccc87585f45d0fbe443de01d04df2283ff66b7067e598ab36debeeedc3a40b4c",
    "input_hash": "f0edc6cafbffa2cf60538e44ec584e202fd087c456fbcc5f4dd4dbe17845fe50"
  }
}
```

</details>

### 미채택 개략 후보의 지원 경제지표

표 `candidate_economics` · 응답 9행

| metric | label | unit | value | status | reason | missing_inputs |
| --- | --- | --- | --- | --- | --- | --- |
| `"revenue"` | `"일반분양 수입"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale"]` |
| `"cost_before_finance"` | `"금융비 전 지원 공사비"` | `"KRW"` | `null` | `"unavailable"` | `"finance_cost_scope_unresolved"` | `["semantic_scope"]` |
| `"finance_cost"` | `"금융비용"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["scenario.periods", "finance.schedule"]` |
| `"scoped_margin_before_finance"` | `"금융비 전 부분 차액"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale"]` |
| `"scoped_margin_after_finance"` | `"금융비 후 부분 차액"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale", "scenario.periods", "finance.schedule"]` |
| `"construction_cost_coverage_ratio"` | `"직접공사비 충당률"` | `"ratio"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["general_sale"]` |
| `"construction_and_financing_cost_coverage_ratio"` | `"공사비·금융비 충당률"` | `"ratio"` | `null` | `"unavailable"` | `"finance_cost_scope_unresolved"` | `["semantic_scope"]` |
| `"pre_financing_max_cash_shortfall"` | `"금융비 전 최대 부족액"` | `"KRW"` | `null` | `"unavailable"` | `"metric_unavailable"` | `[]` |
| `"maximum_cash_deficit"` | `"최대 자금부족액"` | `"KRW"` | `null` | `"unavailable"` | `"metric_unavailable"` | `[]` |

<details>
<summary>표 메타데이터 및 출처</summary>

```json
{
  "notice_price_reference": null,
  "binding": {
    "contract_version": "dev1-financial-2.0",
    "model_version": "dev1-monthly-2.0",
    "quantity_model_version": "c1-proposal-1",
    "site_id": "seoul:OA-22856:2065",
    "plan_id": "p33-data-sindang10-partial-v2",
    "plan_version": 2,
    "source_version": "p33-data-sindang10-partial-v2",
    "scenario_id": "p33-data-sindang10-partial-v2",
    "scenario_version": 2,
    "quantity_hash": "f3c76e0412fc4412b7e728d39e682af48bddf032c1bcafd56a30bfd18f0b807e",
    "scenario_hash": "ccc87585f45d0fbe443de01d04df2283ff66b7067e598ab36debeeedc3a40b4c",
    "input_hash": "f0edc6cafbffa2cf60538e44ec584e202fd087c456fbcc5f4dd4dbe17845fe50"
  }
}
```

</details>

## 자금부담 및 Risk

응답 섹션 `risk` · 원천 섹션 `risk`

### 현재 조건 민감도 검토

표 `risk_sensitivity` · 응답 3행

| kind | scope | status | analysis_status | reason |
| --- | --- | --- | --- | --- |
| — | — | `"blocked"` | `"blocked"` | `"eligible_current_run_required"` |
| `"interest_rate"` | — | `"unsupported"` | `"unsupported"` | `"ax411_producer_not_connected"` |
| `"schedule"` | — | `"unsupported"` | `"unsupported"` | `"ax411_producer_not_connected"` |

### 현재 조건 역산 검토

표 `risk_reverse` · 응답 1행

| variable | scope | status | analysis_status | baseline_value | best | reason |
| --- | --- | --- | --- | --- | --- | --- |
| — | — | `"blocked"` | `"blocked"` | — | — | `"eligible_current_run_required"` |

## 종합 및 후속 확인

응답 섹션 `summary` · 원천 섹션 `next_checks`, `limitations`

### 추가 확인 및 재검토

표 `next_checks` · 응답 25행

| row | producer | scope | field | priority | state | reason |
| --- | --- | --- | --- | --- | --- | --- |
| `1` | `"#412"` | `"current_session"` | `"current_calculation"` | `"P1"` | `"unconfirmed"` | — |
| `2` | `"#412"` | `"current_session"` | `"general_sale"` | `"P1"` | `"unconfirmed"` | — |
| `3` | `"#412"` | `"current_session"` | `"semantic_scope"` | `"P1"` | `"unconfirmed"` | — |
| `4` | `"#412"` | `"current_session"` | `"construction.weights"` | `"P2"` | `"unconfirmed"` | — |
| `5` | `"#412"` | `"current_session"` | `"finance.opening_balance_date"` | `"P2"` | `"unconfirmed"` | — |
| `6` | `"#412"` | `"current_session"` | `"finance.schedule"` | `"P2"` | `"unconfirmed"` | — |
| `7` | `"#412"` | `"current_session"` | `"general_sale.weights"` | `"P2"` | `"unconfirmed"` | — |
| `8` | `"#412"` | `"current_session"` | `"opening_cash"` | `"P2"` | `"unconfirmed"` | — |
| `9` | `"#412"` | `"current_session"` | `"scenario.opening_cash_krw"` | `"P2"` | `"unconfirmed"` | — |
| `10` | `"#412"` | `"current_session"` | `"scenario.periods"` | `"P2"` | `"unconfirmed"` | — |
| `11` | `"#412"` | `"current_session"` | `"construction_cost"` | `"P3"` | `"unconfirmed"` | — |
| `12` | `"#412"` | `"current_session"` | `"construction_semantics"` | `"P3"` | `"unconfirmed"` | — |
| `13` | `"#412"` | `"current_session"` | `"finance_cost"` | `"P3"` | `"unconfirmed"` | — |
| `14` | `"#408"` | `"current_session"` | `"supply_announcements"` | — | `"unconfirmed"` | `"evidence_missing"` |
| `15` | `"#408"` | `"current_session"` | `"housing_models"` | — | `"unconfirmed"` | `"evidence_missing"` |
| `16` | `"#410"` | `"unadopted_preliminary_candidate"` | `"reviewed_initial_supply_prototype_and_price_binding"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `17` | `"#410"` | `"unadopted_preliminary_candidate"` | `"construction.weights"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `18` | `"#410"` | `"unadopted_preliminary_candidate"` | `"finance.opening_balance_date"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `19` | `"#410"` | `"unadopted_preliminary_candidate"` | `"finance.schedule"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `20` | `"#410"` | `"unadopted_preliminary_candidate"` | `"general_sale"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `21` | `"#410"` | `"unadopted_preliminary_candidate"` | `"general_sale.weights"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `22` | `"#410"` | `"unadopted_preliminary_candidate"` | `"opening_cash"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `23` | `"#410"` | `"unadopted_preliminary_candidate"` | `"scenario.opening_cash_krw"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `24` | `"#410"` | `"unadopted_preliminary_candidate"` | `"scenario.periods"` | — | `"unconfirmed"` | `"candidate_input_missing"` |
| `25` | `"#410"` | `"unadopted_preliminary_candidate"` | `"eligible_direct_cost_or_rate_and_construction_area"` | — | `"unconfirmed"` | `"candidate_input_missing"` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "affected_metrics": [],
    "reasons": [
      "eligible_current_run_required"
    ]
  },
  {
    "row": 2,
    "affected_metrics": [
      "construction_cost_coverage_ratio",
      "periods",
      "project_cash_flow",
      "revenue",
      "scoped_margin_after_finance",
      "scoped_margin_before_finance"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 3,
    "affected_metrics": [
      "additional_funding_required",
      "construction_and_financing_cost_coverage_ratio",
      "cost_before_finance",
      "remaining_funds"
    ],
    "reasons": [
      "finance_cost_scope_unresolved"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 4,
    "affected_metrics": [
      "periods",
      "project_cash_flow"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 5,
    "affected_metrics": [
      "periods"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 6,
    "affected_metrics": [
      "finance_cost",
      "periods",
      "scoped_margin_after_finance"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 7,
    "affected_metrics": [
      "periods",
      "project_cash_flow"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 8,
    "affected_metrics": [
      "periods"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 9,
    "affected_metrics": [
      "periods"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 10,
    "affected_metrics": [
      "finance_cost",
      "periods",
      "project_cash_flow",
      "scoped_margin_after_finance"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 11,
    "row_id": null,
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Comparable benchmark reference; confirm contract scope and date."
    ],
    "evidence": {
      "field": "construction_cost",
      "applied": 616808000000,
      "unit": "KRW",
      "applied_evidence": {
        "value": 616808000000,
        "unit": "KRW",
        "status": "derived",
        "source_ref": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
        "as_of": "2025-12-23",
        "note": "{\"classification\": \"direct_contract_evidence\", \"source_classification\": \"initial_consortium_total\", \"pricing_mode\": \"initial_consortium_total\", \"evidence_status\": \"derived\", \"vat_basis\": \"excluded\", \"document_id\": \"20251223800423 + 20251223800465\", \"edition\": \"20251223800423 + 20251223800465\", \"source_ref\": \"https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423\", \"as_of\": \"2025-12-23\", \"confirmation\": \"auto_initial\"}"
      },
      "reference": 616808000000,
      "reference_evidence": {
        "classification": "direct_contract_evidence",
        "source_classification": "initial_consortium_total",
        "evidence_status": "derived",
        "requires_user_confirmation": true,
        "pricing_mode": "initial_consortium_total",
        "total_construction_cost_krw": 616808000000,
        "unit_rate_p50_krw_m2": null,
        "vat_basis": "excluded",
        "area_basis": "disclosed_whole_contract",
        "relationship": "verified",
        "document_id": "20251223800423 + 20251223800465",
        "source_ref": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
        "as_of": "2025-12-23",
        "warnings": [],
        "limitations": [
          "과거 도급계약 공시 총액이며 후속 변경계약 및 실제 준공 정산 공사비는 별도 확인이 필요합니다."
        ],
        "fallback_trace": [
          "matched_verified_direct_contract_evidence"
        ],
        "edition": "20251223800423 + 20251223800465",
        "field": "construction_contract",
        "kind": "derived"
      },
      "status": "comparison_basis_unconfirmed",
      "difference": null,
      "reason": "Comparable benchmark reference; confirm contract scope and date."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 12,
    "row_id": null,
    "affected_metrics": [
      "additional_funding_required",
      "construction_and_financing_cost_coverage_ratio",
      "cost_before_finance",
      "remaining_funds"
    ],
    "related_missing_inputs": [
      "semantic_scope"
    ],
    "reasons": [
      "Confirm area, VAT and separation of finance costs."
    ],
    "evidence": {
      "field": "construction_semantics",
      "status": "review_required",
      "applied_evidence": {
        "value": 616808000000,
        "unit": "KRW",
        "status": "derived",
        "source_ref": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
        "as_of": "2025-12-23",
        "note": "{\"classification\": \"direct_contract_evidence\", \"source_classification\": \"initial_consortium_total\", \"pricing_mode\": \"initial_consortium_total\", \"evidence_status\": \"derived\", \"vat_basis\": \"excluded\", \"document_id\": \"20251223800423 + 20251223800465\", \"edition\": \"20251223800423 + 20251223800465\", \"source_ref\": \"https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423\", \"as_of\": \"2025-12-23\", \"confirmation\": \"auto_initial\"}"
      },
      "semantic_scope": {
        "includes_finance": null,
        "evidence_ref": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423",
        "periods": [],
        "vat_basis": "excluded"
      },
      "reason": "Confirm area, VAT and separation of finance costs."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 13,
    "row_id": null,
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Interest effects require eligible balance, period and rate basis."
    ],
    "evidence": {
      "field": "finance_cost",
      "applied_evidence": {
        "limit": {
          "note": "No scope-compatible actual source acquired.",
          "unit": "KRW",
          "as_of": "2026-11-05",
          "value": null,
          "status": "unknown"
        },
        "purpose": "Unavailable",
        "maturity": null,
        "revolving": false,
        "terms_note": "Structural placeholders only; money is unknown.",
        "borrower_id": "unknown-research-placeholder",
        "facility_id": "unknown-research-placeholder",
        "interest_mode": "explicit_schedule",
        "available_from": null,
        "annual_rate_bps": {
          "note": "No scope-compatible actual source acquired.",
          "unit": "bps_per_year",
          "as_of": "2026-11-05",
          "value": null,
          "status": "unknown"
        }
      },
      "status": "review_required",
      "reason": "Interest effects require eligible balance, period and rate basis."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 14,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "catalog_id": "molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6:1185",
      "session_snapshot": "3245f50daf60a80b2c3e9ee9fc3351a917484cc6e8c635c6b3a079dc3c187eef",
      "retrieved_snapshot": "3245f50daf60a80b2c3e9ee9fc3351a917484cc6e8c635c6b3a079dc3c187eef"
    }
  },
  {
    "row": 15,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "catalog_id": "molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6:1185",
      "session_snapshot": "3245f50daf60a80b2c3e9ee9fc3351a917484cc6e8c635c6b3a079dc3c187eef",
      "retrieved_snapshot": "3245f50daf60a80b2c3e9ee9fc3351a917484cc6e8c635c6b3a079dc3c187eef"
    }
  },
  {
    "row": 16,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 17,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 18,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 19,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 20,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 21,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 22,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 23,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 24,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  },
  {
    "row": 25,
    "binding": {
      "session_id": "4e8f9dc2a7f04eb1a7f05b4552715708",
      "event_version": 1,
      "revision": 2
    }
  }
]
```

</details>

### 자료 및 기능의 한계

표 `review_limitations` · 응답 9행

| section | reason |
| --- | --- |
| `"macro"` | `"macro_producer_not_connected"` |
| `"economics"` | `"standard_bilateral_comparison_not_implemented"` |
| `"market"` | `"standard_old_new_price_comparison_not_implemented"` |
| `"contracts"` | `"standard_contract_history_comparison_not_implemented"` |
| `"legal"` | `"ax426_retrieval_not_connected"` |
| `"risk"` | `"ax411_rate_and_schedule_not_connected"` |
| `"snapshot"` | `"live_result_only_not_archived"` |
| `"economics"` | `"unavailable"` |
| `"pf"` | `"no_rate_in_returned_page"` |

## 차트 데이터

<details>
<summary>transaction_page</summary>

```json
{
  "id": "transaction_page",
  "kind": "scatter",
  "x_unit": "m2",
  "y_unit": "KRW",
  "points": [
    {
      "x": "59.94",
      "y": 1575000000,
      "observation_id": "11140:202610:1:16"
    },
    {
      "x": "84.88",
      "y": 1595000000,
      "observation_id": "11140:202610:1:17"
    },
    {
      "x": "84.98",
      "y": 1780000000,
      "observation_id": "11140:202610:1:4"
    },
    {
      "x": "65.37",
      "y": 1670000000,
      "observation_id": "11140:202610:1:6"
    },
    {
      "x": "84.88",
      "y": 1860000000,
      "observation_id": "11140:202610:1:7"
    },
    {
      "x": "84.98",
      "y": 1770000000,
      "observation_id": "11140:202610:1:19"
    },
    {
      "x": "70.46",
      "y": 648000000,
      "observation_id": "11140:202610:1:12"
    },
    {
      "x": "59.94",
      "y": 1180000000,
      "observation_id": "11140:202610:1:24"
    },
    {
      "x": "84.878",
      "y": 1450000000,
      "observation_id": "11140:202610:1:11"
    },
    {
      "x": "59.94",
      "y": 1595000000,
      "observation_id": "11140:202610:1:13"
    },
    {
      "x": "84.88",
      "y": 1680000000,
      "observation_id": "11140:202610:1:8"
    },
    {
      "x": "84.96",
      "y": 1635000000,
      "observation_id": "11140:202610:1:28"
    },
    {
      "x": "59.97",
      "y": 1490000000,
      "observation_id": "11140:202610:1:30"
    },
    {
      "x": "84.95",
      "y": 1935000000,
      "observation_id": "11140:202610:1:38"
    },
    {
      "x": "84.97",
      "y": 1345000000,
      "observation_id": "11140:202610:1:40"
    },
    {
      "x": "84.96",
      "y": 1350000000,
      "observation_id": "11140:202610:1:41"
    },
    {
      "x": "84.9",
      "y": 1350000000,
      "observation_id": "11140:202610:1:36"
    },
    {
      "x": "59.94",
      "y": 1150000000,
      "observation_id": "11140:202610:1:42"
    },
    {
      "x": "84.96",
      "y": 1630000000,
      "observation_id": "11140:202610:1:34"
    },
    {
      "x": "84.88",
      "y": 1800000000,
      "observation_id": "11140:202610:1:39"
    },
    {
      "x": "84.88",
      "y": 1740000000,
      "observation_id": "11140:202609:1:15"
    },
    {
      "x": "59.94",
      "y": 1560000000,
      "observation_id": "11140:202609:1:16"
    },
    {
      "x": "82.3212",
      "y": 1870000000,
      "observation_id": "11140:202609:1:19"
    },
    {
      "x": "59.94",
      "y": 1585000000,
      "observation_id": "11140:202609:1:20"
    },
    {
      "x": "66.6",
      "y": 1255000000,
      "observation_id": "11140:202609:1:12"
    },
    {
      "x": "65.02",
      "y": 327770000,
      "observation_id": "11140:202609:1:2"
    },
    {
      "x": "65.02",
      "y": 328040000,
      "observation_id": "11140:202609:1:4"
    },
    {
      "x": "84.96",
      "y": 1420000000,
      "observation_id": "11140:202609:1:24"
    },
    {
      "x": "59.94",
      "y": 1105000000,
      "observation_id": "11140:202609:1:25"
    },
    {
      "x": "84.93",
      "y": 1740000000,
      "observation_id": "11140:202609:1:11"
    }
  ],
  "scope": "returned_page_only",
  "sample_version": "626022fd092357775b36bb462f6dbf88f85ef07915d7d3414fe33f7d3049bc51",
  "sources": {
    "supply": {
      "dataset": "supply",
      "scope": "pinned_market_capture",
      "edition_id": "urf:applyhome-supply-bundle:9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449",
      "source_snapshot_id": "urf:applyhome-supply-bundle:9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449",
      "sha256": "9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449",
      "reference_date": null,
      "acquired_at": null,
      "boundary_edition": null
    },
    "complexes": {
      "dataset": "complexes",
      "scope": "pinned_market_capture",
      "edition_id": "reb:15106861:87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d",
      "source_snapshot_id": "reb:15106861:87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d",
      "sha256": "87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d",
      "reference_date": "2026-08-31",
      "acquired_at": null,
      "boundary_edition": null
    },
    "occupancy": {
      "dataset": "occupancy",
      "scope": "pinned_market_capture",
      "edition_id": "reb:15111714:occupancy:b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060",
      "source_snapshot_id": "reb:15111714:occupancy:b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060",
      "sha256": "b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060",
      "reference_date": "2026-06-30",
      "acquired_at": "2026-11-25T09:33:51.066026+00:00",
      "boundary_edition": null
    },
    "competition": {
      "dataset": "competition",
      "scope": "pinned_market_capture",
      "edition_id": "applyhome:15098905:competition-capture:5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036",
      "source_snapshot_id": "applyhome:15098905:competition-capture:5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036",
      "sha256": "5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036",
      "reference_date": null,
      "acquired_at": null,
      "boundary_edition": null
    },
    "transactions": {
      "dataset": "transactions",
      "scope": "pinned_market_capture",
      "edition_id": "molit:15126468:detail-capture:80db650f0ff42e61a4cfbc3379c8be8ece61d61a68624906d197663b5cb92f69",
      "source_snapshot_id": "molit:15126468:detail-capture:80db650f0ff42e61a4cfbc3379c8be8ece61d61a68624906d197663b5cb92f69",
      "sha256": "80db650f0ff42e61a4cfbc3379c8be8ece61d61a68624906d197663b5cb92f69",
      "reference_date": null,
      "acquired_at": "2026-12-04T17:41:18.935069+00:00",
      "boundary_edition": null
    },
    "housing_models": {
      "dataset": "housing_models",
      "scope": "pinned_market_capture",
      "edition_id": "applyhome:15101047:f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642",
      "source_snapshot_id": "applyhome:15101047:f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642",
      "sha256": "f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642",
      "reference_date": null,
      "acquired_at": "2026-11-25T09:33:50.009896+00:00",
      "boundary_edition": null
    }
  },
  "period": [
    "2025-11-01",
    "2026-10-31"
  ]
}
```

</details>
