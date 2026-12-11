# 고척4 통합 수주 사전검토서 (Minimal)

- 응답 상태 `partial` · 범위 `minimal_report`
- Snapshot `4e4608412a31d7de6aebcb654881dc58dda248b89860ec9a4c3c02cd2c3cee25` · 스키마 `ax-review-minimal-1` · archived `false`
- [실제 report 및 snapshot 응답 JSON (gzip)](gocheok4-response.json.gz)

표의 `null`은 응답의 null이고, —는 해당 필드가 응답 행에 없음을 뜻한다. 표의 추가 필드와 메타데이터는 펼침 영역에 원래 JSON 값으로 표시한다.

<details>
<summary>Snapshot 입력 및 원천 결속</summary>

```json
{
  "session_id": "284f4c90357d42578e73c8407465483f",
  "event_version": 1,
  "revision": 2,
  "source_snapshot": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18",
  "source_version": "r3-recording@0897c9b2bb1abd2836e262c708df1869ca38680d",
  "site_id": "seoul:OA-22856:1081",
  "catalog_id": "molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6:806",
  "reference_date": "2025-05-08",
  "input_hash": "212d25ceada2c9243f0cd768b62b2b828e09b19b068124bf64f2d939fa7c6692"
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
    "status": "partial",
    "scope": "current_session",
    "missing_inputs": [
      "construction.weights",
      "finance.opening_balance_date",
      "finance.schedule",
      "general_sale.weights",
      "opening_cash",
      "scenario.opening_cash_krw",
      "scenario.periods"
    ],
    "unavailable_metrics": {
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
          "scenario.periods",
          "finance.schedule"
        ]
      },
      "project_cash_flow": {
        "reason": "general_sale_payment_schedule_incomplete",
        "missing_inputs": [
          "scenario.periods",
          "general_sale.weights",
          "construction.weights"
        ]
      },
      "periods": {
        "reason": "missing_required_inputs",
        "missing_inputs": [
          "scenario.periods",
          "general_sale.weights",
          "construction.weights",
          "finance.opening_balance_date",
          "opening_cash",
          "scenario.opening_cash_krw",
          "finance.schedule"
        ]
      }
    }
  },
  "candidate_economics": {
    "status": "not_requested",
    "reason": "current_core_totals_available"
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
| `"total_units"` | `983` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"allocations"` | `{"rental": 148, "general_sale": 576, "member_including_reserved": 259}` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"areas"` | `{"commercial_far_m2": null, "below_grade_gfa_m2": null, "legal_site_area_m2": "33672.80", "building_footprint_m2": "6820.3287", "observed_total_gfa_m2": "147240.4031", "above_grade_excluded_m2": null, "other_residential_far_m2": null}` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"reference_date"` | `"2025-05-08"` | `"current_session_plan"` | `"observed"` | `"available"` |
| `"시도"` | `"서울특별시"` | `"project_review_basic_information"` | — | `"available"` |
| `"시군구"` | `"구로구"` | `"project_review_basic_information"` | — | `"available"` |
| `"구역명칭"` | `"고척제4"` | `"project_review_basic_information"` | — | `"available"` |
| `"사업유형"` | `"1)재개발(주택정비)"` | `"project_review_basic_information"` | — | `"available"` |
| `"사업시행자"` | `"1)조합"` | `"project_review_basic_information"` | — | `"available"` |
| `"현 사업추진단계"` | `"7)착공"` | `"project_review_basic_information"` | — | `"available"` |
| `"공급 예정 세대수"` | `"983"` | `"project_review_basic_information"` | — | `"available"` |

## 분양시장

응답 섹션 `market` · 원천 섹션 `comparisons`

### 지역 실거래 표본 (조회 페이지)

표 `market_transactions` · 응답 30행

| row | date | name | district | exclusive_m2 | price_krw | distance_m | krw_per_exclusive_m2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `1` | `"2026-10-31"` | `"우진체리쉬"` | `"11530"` | `"67.21"` | `510000000` | `null` | `7588157` |
| `2` | `"2026-10-31"` | `"센츄리"` | `"11530"` | `"84.56"` | `745000000` | `null` | `8810312` |
| `3` | `"2026-10-31"` | `"한진"` | `"11530"` | `"84.96"` | `880000000` | `null` | `10357815` |
| `4` | `"2026-10-31"` | `"현대홈타운"` | `"11530"` | `"59.49"` | `980000000` | `null` | `16473357` |
| `5` | `"2026-10-31"` | `"우성,현대아파트"` | `"11530"` | `"68.7"` | `780000000` | `null` | `11353712` |
| `6` | `"2026-10-31"` | `"개봉푸르지오"` | `"11530"` | `"71.95"` | `995000000` | `null` | `13829048` |
| `7` | `"2026-10-30"` | `"고척LIG리가2차"` | `"11530"` | `"59.95"` | `1030000000` | `null` | `17180984` |
| `8` | `"2026-10-30"` | `"구로에스케이뷰"` | `"11530"` | `"84.945"` | `800000000` | `null` | `9417859` |
| `9` | `"2026-10-30"` | `"다솜금호"` | `"11530"` | `"84.95"` | `775000000` | `null` | `9123014` |
| `10` | `"2026-10-30"` | `"순영웰라이빌2차"` | `"11530"` | `"66.63"` | `500000000` | `null` | `7504127` |
| `11` | `"2026-10-30"` | `"동부골든"` | `"11530"` | `"59.94"` | `519000000` | `null` | `8658659` |
| `12` | `"2026-10-30"` | `"영풍마드레빌"` | `"11530"` | `"84.741"` | `800000000` | `null` | `9440531` |
| `13` | `"2026-10-29"` | `"금강(343)"` | `"11530"` | `"60.054"` | `840000000` | `null` | `13987411` |
| `14` | `"2026-10-29"` | `"대우"` | `"11530"` | `"84.98"` | `777000000` | `null` | `9143328` |
| `15` | `"2026-10-29"` | `"새솔금호"` | `"11530"` | `"84.89"` | `688000000` | `null` | `8104606` |
| `16` | `"2026-10-29"` | `"한일유앤아이"` | `"11530"` | `"84.726"` | `715000000` | `null` | `8438968` |
| `17` | `"2026-10-29"` | `"한진"` | `"11530"` | `"59.95"` | `735000000` | `null` | `12260217` |
| `18` | `"2026-10-29"` | `"미성"` | `"11530"` | `"66.03"` | `800000000` | `null` | `12115705` |
| `19` | `"2026-10-29"` | `"청구"` | `"11530"` | `"59.94"` | `625000000` | `null` | `10427094` |
| `20` | `"2026-10-28"` | `"우성,현대아파트"` | `"11530"` | `"68.7"` | `810000000` | `null` | `11790393` |
| `21` | `"2026-10-28"` | `"거성푸르뫼2"` | `"11530"` | `"59.9"` | `395000000` | `null` | `6594324` |
| `22` | `"2026-10-28"` | `"신도림팰러티움"` | `"11530"` | `"84.62"` | `830000000` | `null` | `9808556` |
| `23` | `"2026-10-28"` | `"항동중흥에스클래스베르데카운티"` | `"11530"` | `"84.9416"` | `960000000` | `null` | `11301883` |
| `24` | `"2026-10-28"` | `"하버라인2단지"` | `"11530"` | `"59.86"` | `800000000` | `null` | `13364517` |
| `25` | `"2026-10-28"` | `"동아3"` | `"11530"` | `"60"` | `1500000000` | `null` | `25000000` |
| `26` | `"2026-10-27"` | `"동아1"` | `"11530"` | `"59.978"` | `1400000000` | `null` | `23341892` |
| `27` | `"2026-10-27"` | `"센츄리"` | `"11530"` | `"84.56"` | `675000000` | `null` | `7982498` |
| `28` | `"2026-10-26"` | `"순영웰라이빌1차"` | `"11530"` | `"59.5"` | `513000000` | `null` | `8621849` |
| `29` | `"2026-10-26"` | `"순영웰라이빌1차"` | `"11530"` | `"59.5"` | `515000000` | `null` | `8655462` |
| `30` | `"2026-10-26"` | `"온수힐스테이트"` | `"11530"` | `"84.97"` | `940000000` | `null` | `11062728` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "id": "11530:202610:1:17",
    "transaction_complex_id": "11530-232",
    "build_year": 2005,
    "pnu": "1153010200100970010",
    "parcel_edition": null,
    "reb_id": "11530100448408",
    "location_basis": "administrative_region"
  },
  {
    "row": 2,
    "id": "11530:202610:1:24",
    "transaction_complex_id": "11530-58",
    "build_year": 1994,
    "pnu": "1153010600103200000",
    "parcel_edition": null,
    "reb_id": "11530100002029",
    "location_basis": "administrative_region"
  },
  {
    "row": 3,
    "id": "11530:202610:1:27",
    "transaction_complex_id": "11530-90",
    "build_year": 2000,
    "pnu": "1153010700104780000",
    "parcel_edition": null,
    "reb_id": "11530100002062",
    "location_basis": "administrative_region"
  },
  {
    "row": 4,
    "id": "11530:202610:1:29",
    "transaction_complex_id": "11530-92",
    "build_year": 2001,
    "pnu": "1153010700104800000",
    "parcel_edition": null,
    "reb_id": "11530100002064",
    "location_basis": "administrative_region"
  },
  {
    "row": 5,
    "id": "11530:202610:1:30",
    "transaction_complex_id": "11530-61",
    "build_year": 1987,
    "pnu": "1153010600100760055",
    "parcel_edition": null,
    "reb_id": "11530100002032",
    "location_basis": "administrative_region"
  },
  {
    "row": 6,
    "id": "11530:202610:1:32",
    "transaction_complex_id": "11530-3798",
    "build_year": 2014,
    "pnu": "1153010700104920000",
    "parcel_edition": null,
    "reb_id": "11530120289371",
    "location_basis": "administrative_region"
  },
  {
    "row": 7,
    "id": "11530:202610:1:19",
    "transaction_complex_id": "11530-3386",
    "build_year": 2009,
    "pnu": "1153010600103400001",
    "parcel_edition": null,
    "reb_id": "11530120121526",
    "location_basis": "administrative_region"
  },
  {
    "row": 8,
    "id": "11530:202610:1:33",
    "transaction_complex_id": "11530-3229",
    "build_year": 2006,
    "pnu": "1153010200105670004",
    "parcel_edition": null,
    "reb_id": "11530120056076",
    "location_basis": "administrative_region"
  },
  {
    "row": 9,
    "id": "11530:202610:1:36",
    "transaction_complex_id": "11530-4",
    "build_year": 1995,
    "pnu": "1153010200100430004",
    "parcel_edition": null,
    "reb_id": "11530100001972",
    "location_basis": "administrative_region"
  },
  {
    "row": 10,
    "id": "11530:202610:1:37",
    "transaction_complex_id": "11530-231",
    "build_year": 2005,
    "pnu": "1153010200100970002",
    "parcel_edition": null,
    "reb_id": "11530100448407",
    "location_basis": "administrative_region"
  },
  {
    "row": 11,
    "id": "11530:202610:1:39",
    "transaction_complex_id": "11530-102",
    "build_year": 1998,
    "pnu": "1153010800103380000",
    "parcel_edition": null,
    "reb_id": "11530100002074",
    "location_basis": "administrative_region"
  },
  {
    "row": 12,
    "id": "11530:202610:1:40",
    "transaction_complex_id": "11530-115",
    "build_year": 2002,
    "pnu": "1153010800103420000",
    "parcel_edition": null,
    "reb_id": "11530100002087",
    "location_basis": "administrative_region"
  },
  {
    "row": 13,
    "id": "11530:202610:1:20",
    "transaction_complex_id": "11530-153",
    "build_year": 2003,
    "pnu": "1153010800103430000",
    "parcel_edition": null,
    "reb_id": "11530100050675",
    "location_basis": "administrative_region"
  },
  {
    "row": 14,
    "id": "11530:202610:1:42",
    "transaction_complex_id": "11530-51",
    "build_year": 1999,
    "pnu": "1153010600102960000",
    "parcel_edition": null,
    "reb_id": null,
    "location_basis": "administrative_region"
  },
  {
    "row": 15,
    "id": "11530:202610:1:45",
    "transaction_complex_id": "11530-15",
    "build_year": 1996,
    "pnu": "1153010200101080002",
    "parcel_edition": null,
    "reb_id": "11530100001983",
    "location_basis": "administrative_region"
  },
  {
    "row": 16,
    "id": "11530:202610:1:48",
    "transaction_complex_id": "11530-3134",
    "build_year": 2005,
    "pnu": "1153010600103370000",
    "parcel_edition": null,
    "reb_id": "11530120008625",
    "location_basis": "administrative_region"
  },
  {
    "row": 17,
    "id": "11530:202610:1:50",
    "transaction_complex_id": "11530-90",
    "build_year": 2000,
    "pnu": "1153010700104780000",
    "parcel_edition": null,
    "reb_id": "11530100002062",
    "location_basis": "administrative_region"
  },
  {
    "row": 18,
    "id": "11530:202610:1:52",
    "transaction_complex_id": "11530-133",
    "build_year": 1987,
    "pnu": "1153010100102900000",
    "parcel_edition": null,
    "reb_id": "11530100002105",
    "location_basis": "administrative_region"
  },
  {
    "row": 19,
    "id": "11530:202610:1:56",
    "transaction_complex_id": "11530-63",
    "build_year": 1999,
    "pnu": "1153010600103260000",
    "parcel_edition": null,
    "reb_id": "11530100002034",
    "location_basis": "administrative_region"
  },
  {
    "row": 20,
    "id": "11530:202610:1:8",
    "transaction_complex_id": "11530-61",
    "build_year": 1987,
    "pnu": "1153010600100760055",
    "parcel_edition": null,
    "reb_id": "11530100002032",
    "location_basis": "administrative_region"
  },
  {
    "row": 21,
    "id": "11530:202610:1:14",
    "transaction_complex_id": "11530-72",
    "build_year": 1994,
    "pnu": "1153010700100600082",
    "parcel_edition": null,
    "reb_id": "11530100002044",
    "location_basis": "administrative_region"
  },
  {
    "row": 22,
    "id": "11530:202610:1:55",
    "transaction_complex_id": "11530-3233",
    "build_year": 2006,
    "pnu": "1153010100104120003",
    "parcel_edition": null,
    "reb_id": "11530120056138",
    "location_basis": "administrative_region"
  },
  {
    "row": 23,
    "id": "11530:202610:1:58",
    "transaction_complex_id": "11530-4392",
    "build_year": 2019,
    "pnu": "1153011200102360000",
    "parcel_edition": null,
    "reb_id": "11530120396058",
    "location_basis": "administrative_region"
  },
  {
    "row": 24,
    "id": "11530:202610:1:59",
    "transaction_complex_id": "11530-4363",
    "build_year": 2019,
    "pnu": "1153011200102370000",
    "parcel_edition": null,
    "reb_id": "11530120392440",
    "location_basis": "administrative_region"
  },
  {
    "row": 25,
    "id": "11530:202610:1:60",
    "transaction_complex_id": "11530-132",
    "build_year": 2000,
    "pnu": "1153010100106450000",
    "parcel_edition": null,
    "reb_id": "11530100002104",
    "location_basis": "administrative_region"
  },
  {
    "row": 26,
    "id": "11530:202610:1:65",
    "transaction_complex_id": "11530-130",
    "build_year": 1999,
    "pnu": "1153010100106430000",
    "parcel_edition": null,
    "reb_id": "11530100002102",
    "location_basis": "administrative_region"
  },
  {
    "row": 27,
    "id": "11530:202610:1:66",
    "transaction_complex_id": "11530-58",
    "build_year": 1994,
    "pnu": "1153010600103200000",
    "parcel_edition": null,
    "reb_id": "11530100002029",
    "location_basis": "administrative_region"
  },
  {
    "row": 28,
    "id": "11530:202610:1:3",
    "transaction_complex_id": "11530-145",
    "build_year": 2003,
    "pnu": "1153010200101060010",
    "parcel_edition": null,
    "reb_id": "11530100050655",
    "location_basis": "administrative_region"
  },
  {
    "row": 29,
    "id": "11530:202610:1:26",
    "transaction_complex_id": "11530-145",
    "build_year": 2003,
    "pnu": "1153010200101060010",
    "parcel_edition": null,
    "reb_id": "11530100050655",
    "location_basis": "administrative_region"
  },
  {
    "row": 30,
    "id": "11530:202610:1:69",
    "transaction_complex_id": "11530-3391",
    "build_year": 2010,
    "pnu": "1153011000101550000",
    "parcel_edition": null,
    "reb_id": "11530120123690",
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
    "transaction_count": 2701,
    "complex_count": 211,
    "largest_complex_transaction_count": 103,
    "transaction_weighted_krw_per_exclusive_m2": {
      "q1": 8553948,
      "median": 10073477,
      "q3": 12549301
    },
    "complex_weighted_krw_per_exclusive_m2": {
      "q1": 6739638,
      "median": 8803159,
      "q3": 10479856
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
| `1` | `"고척제4"` | `"대우건설"` | `"2026-05-15"` | `null` | `"unverified"` | `"observed"` |
| `2` | `"고척제4"` | `"대우건설"` | `"2026-03-18"` | `null` | `"unverified"` | `"observed"` |
| `3` | `"고척제4"` | `"대우건설"` | `"2025-11-14"` | `null` | `"unverified"` | `"observed"` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "edition": "redevelopment:review:3fcf6e08ff0b40b1e9ee329e14fb4823b6eee000384554731028c179bf173472",
    "record_id": "kind:S08",
    "source_id": "redevelopment:review",
    "observation": {
      "scope": "issuer_reported_order_book_not_full_project_budget",
      "issuer": "대우건설",
      "status": "observed",
      "source_id": "S08",
      "vat_basis": null,
      "source_url": "https://kind.krx.co.kr/external/2026/05/15/002091/20260515004630/11013.htm",
      "project_name": "고척푸르지오힐스테이트사업",
      "source_table": "XII. 상세표 / 4. 수주상황(상세)",
      "original_unit": "백만원",
      "collected_date": "2026-11-05",
      "reference_date": "2026-03-31",
      "publication_date": "2026-05-15",
      "basic_contract_krw": 174899000000,
      "official_project_id": "530900000056X73",
      "review_observations": [
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 기본도급액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 174899000000,
          "edition": "S08",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2026/05/15/002091/20260515004630/11013.htm",
          "document_id": "S08",
          "published_on": "2026-05-15",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2026-03-31",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        },
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 완성공사액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 20700000000,
          "edition": "S08",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2026/05/15/002091/20260515004630/11013.htm",
          "document_id": "S08",
          "published_on": "2026-05-15",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2026-03-31",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        },
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 계약잔액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 154199000000,
          "edition": "S08",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2026/05/15/002091/20260515004630/11013.htm",
          "document_id": "S08",
          "published_on": "2026-05-15",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2026-03-31",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        }
      ],
      "cash_payment_schedule": null,
      "remaining_contract_krw": 154199000000,
      "contract_or_start_month": "2025-05",
      "latest_filing_confirmed": false,
      "expected_completion_month": "2028-07",
      "completed_construction_amount_krw": 20700000000
    },
    "source_sha256": "3fcf6e08ff0b40b1e9ee329e14fb4823b6eee000384554731028c179bf173472"
  },
  {
    "row": 2,
    "edition": "redevelopment:review:3fcf6e08ff0b40b1e9ee329e14fb4823b6eee000384554731028c179bf173472",
    "record_id": "kind:S07",
    "source_id": "redevelopment:review",
    "observation": {
      "scope": "issuer_reported_order_book_not_full_project_budget",
      "issuer": "대우건설",
      "status": "observed",
      "source_id": "S07",
      "vat_basis": null,
      "source_url": "https://kind.krx.co.kr/external/2026/03/18/001387/20260318006450/11011.htm",
      "project_name": "고척푸르지오힐스테이트사업",
      "source_table": "XII. 상세표 / 4. 수주상황(상세)",
      "original_unit": "백만원",
      "collected_date": "2026-11-05",
      "reference_date": "2025-12-31",
      "publication_date": "2026-03-18",
      "basic_contract_krw": 173653000000,
      "official_project_id": "530900000056X73",
      "review_observations": [
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 기본도급액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 173653000000,
          "edition": "S07",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2026/03/18/001387/20260318006450/11011.htm",
          "document_id": "S07",
          "published_on": "2026-03-18",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2025-12-31",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        },
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 완성공사액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 14135000000,
          "edition": "S07",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2026/03/18/001387/20260318006450/11011.htm",
          "document_id": "S07",
          "published_on": "2026-03-18",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2025-12-31",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        },
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 계약잔액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 159518000000,
          "edition": "S07",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2026/03/18/001387/20260318006450/11011.htm",
          "document_id": "S07",
          "published_on": "2026-03-18",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2025-12-31",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        }
      ],
      "cash_payment_schedule": null,
      "remaining_contract_krw": 159518000000,
      "contract_or_start_month": "2025-05",
      "latest_filing_confirmed": false,
      "expected_completion_month": "2028-07",
      "completed_construction_amount_krw": 14135000000
    },
    "source_sha256": "3fcf6e08ff0b40b1e9ee329e14fb4823b6eee000384554731028c179bf173472"
  },
  {
    "row": 3,
    "edition": "redevelopment:review:3fcf6e08ff0b40b1e9ee329e14fb4823b6eee000384554731028c179bf173472",
    "record_id": "kind:S06",
    "source_id": "redevelopment:review",
    "observation": {
      "scope": "issuer_reported_order_book_not_full_project_budget",
      "issuer": "대우건설",
      "status": "observed",
      "source_id": "S06",
      "vat_basis": null,
      "source_url": "https://kind.krx.co.kr/external/2025/11/14/001729/20251114003889/11013.htm",
      "project_name": "고척푸르지오힐스테이트사업",
      "source_table": "XII. 상세표 / 4. 수주상황(상세)",
      "original_unit": "백만원",
      "collected_date": "2026-11-05",
      "reference_date": "2025-09-30",
      "publication_date": "2025-11-14",
      "basic_contract_krw": 173474000000,
      "official_project_id": "530900000056X73",
      "review_observations": [
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 기본도급액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 173474000000,
          "edition": "S06",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2025/11/14/001729/20251114003889/11013.htm",
          "document_id": "S06",
          "published_on": "2025-11-14",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2025-09-30",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        },
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 완성공사액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 12234000000,
          "edition": "S06",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2025/11/14/001729/20251114003889/11013.htm",
          "document_id": "S06",
          "published_on": "2025-11-14",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2025-09-30",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        },
        {
          "kind": "order_backlog",
          "unit": "원",
          "field": "contractor_backlog",
          "label": "수주상황 계약잔액",
          "scope": "대우건설 수주상황 · 시공사 보고 범위",
          "value": 161240000000,
          "edition": "S06",
          "limitation": "사업 전체 계약액과 조합 실제 지급액 미확인",
          "source_url": "https://kind.krx.co.kr/external/2025/11/14/001729/20251114003889/11013.htm",
          "document_id": "S06",
          "published_on": "2025-11-14",
          "verification": "reviewed",
          "source_sha256": null,
          "reference_date": "2025-09-30",
          "source_snapshot": "kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca"
        }
      ],
      "cash_payment_schedule": null,
      "remaining_contract_krw": 161240000000,
      "contract_or_start_month": "2025-05",
      "latest_filing_confirmed": false,
      "expected_completion_month": "2028-07",
      "completed_construction_amount_krw": 12234000000
    },
    "source_sha256": "3fcf6e08ff0b40b1e9ee329e14fb4823b6eee000384554731028c179bf173472"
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
| `1` | `"construction_cost"` | `"공사비 총액"` | `392749198469` | `"KRW"` | `"supported_benchmark"` | `"reference_not_adopted"` | `17` |
| `2` | `"construction_cost"` | `"대표 공사비 단가"` | `2667401` | `"KRW/m2"` | `"supported_benchmark"` | `"reference_not_adopted"` | `17` |
| `3` | `"construction_duration"` | `"대표 공사기간"` | `35.91` | `"month"` | `"supported_benchmark"` | `"reference_not_adopted"` | `160` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "field": "total_construction_cost_krw",
    "source_ref": "urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026",
    "edition": "urf-r3-consolidated-lookup-rules-v1",
    "reference_date": "2026-10-31",
    "area_basis": "total_gfa_m2",
    "vat_basis": "excluded",
    "duration_semantics": null,
    "requires_user_confirmation": true,
    "limitations": [
      "기준시점 2026-10(KICT 주거용 건설공사비지수 136.31, 2020=100 잠정) 기준 통계 벤치마크이며 개별 사업지 도급계약이 아닙니다.",
      "연면적 기준은 지하 포함 건축연면적(total_gfa_m2), 부가세는 별도(vat_basis=excluded) 기준입니다. 용적률 산정 연면적(far_counted_gfa_m2)으로 대체할 수 없습니다.",
      "2024–2026 신규 계약 기준이며 구계약 변경(amended_legacy)과 혼합할 수 없습니다."
    ]
  },
  {
    "row": 2,
    "field": "unit_rate_p50_krw_m2",
    "source_ref": "urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026",
    "edition": "urf-r3-consolidated-lookup-rules-v1",
    "reference_date": "2026-10-31",
    "area_basis": "total_gfa_m2",
    "vat_basis": "excluded",
    "duration_semantics": null,
    "requires_user_confirmation": true,
    "limitations": [
      "기준시점 2026-10(KICT 주거용 건설공사비지수 136.31, 2020=100 잠정) 기준 통계 벤치마크이며 개별 사업지 도급계약이 아닙니다.",
      "연면적 기준은 지하 포함 건축연면적(total_gfa_m2), 부가세는 별도(vat_basis=excluded) 기준입니다. 용적률 산정 연면적(far_counted_gfa_m2)으로 대체할 수 없습니다.",
      "2024–2026 신규 계약 기준이며 구계약 변경(amended_legacy)과 혼합할 수 없습니다."
    ]
  },
  {
    "row": 3,
    "field": "base_months_p50",
    "source_ref": "urf-r3-consolidated-lookup-rules-v1:duration:rule_1_scale_x_underground:mid_large_300_999 | B3+",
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

표 `development_conditions` · 응답 10행

| row | scope | field | label | value | unit | evidence_status | status | reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `1` | `"current_session"` | `"total_units"` | `"총세대수"` | `"983"` | `"units"` | `"observed"` | `"available"` | `null` |
| `2` | `"current_session"` | `"general_sale_units"` | `"일반분양 세대수"` | `"576"` | `"units"` | `"observed"` | `"available"` | `null` |
| `3` | `"current_session"` | `"member_units"` | `"조합원·보류지 세대수"` | `"259"` | `"units"` | `"observed"` | `"available"` | `null` |
| `4` | `"current_session"` | `"rental_units"` | `"임대 세대수"` | `"148"` | `"units"` | `"observed"` | `"available"` | `null` |
| `5` | `"current_session"` | `"legal_site_area_m2"` | `"법정 대지면적"` | `"33672.80"` | `"m2"` | `"observed"` | `"available"` | `null` |
| `6` | `"current_session"` | `"total_gfa_m2"` | `"총연면적"` | `"147240.4031"` | `"m2"` | `"observed"` | `"available"` | `null` |
| `7` | `"current_session"` | `"far_counted_gfa_m2"` | `"용적률 산입 연면적"` | `null` | `"m2"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `8` | `"current_session"` | `"mathematical_far_percent"` | `"산술 용적률"` | `null` | `"percent"` | `"observed"` | `"unavailable"` | `"unknown input, incomplete classification, or unselected basis"` |
| `9` | `"current_session"` | `"bcr_percent"` | `"건폐율"` | `"20.254712111852890166543916751799672138937064930745289966976313226105343185003920"` | `"percent"` | `"observed"` | `"available"` | `null` |
| `10` | `"current_session"` | `"construction_basis_area_m2"` | `"공사비 산정 면적"` | `"147240.4031"` | `"m2"` | `"observed"` | `"available"` | `null` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 2,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 3,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 4,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 5,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 6,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 7,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 8,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 9,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  },
  {
    "row": 10,
    "evidence_ids": [
      "69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6",
      "구로구 고시 제2025-134호"
    ],
    "source_version": "p33-data-gocheok4-partial-v3",
    "reference_date": "2025-05-08",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "input_snapshot_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990"
  }
]
```

</details>

<details>
<summary>표 메타데이터 및 출처</summary>

```json
{
  "candidate_status": "not_requested",
  "candidate_reason": "current_core_totals_available",
  "candidate_binding": null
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
| `"revenue"` | `"일반분양 수입"` | `"KRW"` | `584993500000` | `"supported"` | `null` | `[]` |
| `"cost_before_finance"` | `"금융비 전 지원 공사비"` | `"KRW"` | `392749198469` | `"supported"` | `null` | `[]` |
| `"finance_cost"` | `"금융비용"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["scenario.periods", "finance.schedule"]` |
| `"scoped_margin_before_finance"` | `"금융비 전 부분 차액"` | `"KRW"` | `192244301531` | `"supported"` | `null` | `[]` |
| `"scoped_margin_after_finance"` | `"금융비 후 부분 차액"` | `"KRW"` | `null` | `"unavailable"` | `"missing_required_inputs"` | `["scenario.periods", "finance.schedule"]` |
| `"construction_cost_coverage_ratio"` | `"직접공사비 충당률"` | `"ratio"` | `{"numerator": 584993500000, "denominator": 392749198469}` | `"supported"` | `null` | `[]` |
| `"construction_and_financing_cost_coverage_ratio"` | `"공사비·금융비 충당률"` | `"ratio"` | `null` | `"unavailable"` | `"metric_unavailable"` | `[]` |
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
    "site_id": "seoul:OA-22856:1081",
    "plan_id": "p33-data-gocheok4-partial-v3",
    "plan_version": 3,
    "source_version": "p33-data-gocheok4-partial-v3",
    "scenario_id": "p33-data-gocheok4-partial-v3",
    "scenario_version": 3,
    "quantity_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990",
    "scenario_hash": "24ebc4b9275756d9659c269d9a39d5abe0ed5f873609d8e77111abe715a2b264",
    "input_hash": "212d25ceada2c9243f0cd768b62b2b828e09b19b068124bf64f2d939fa7c6692"
  }
}
```

</details>

### 미채택 개략 후보의 지원 경제지표

표 `candidate_economics` · 응답 0행

`rows: []`

<details>
<summary>표 메타데이터 및 출처</summary>

```json
{
  "notice_price_reference": null,
  "binding": null
}
```

</details>

## 자금부담 및 Risk

응답 섹션 `risk` · 원천 섹션 `risk`

### 현재 조건 민감도 검토

표 `risk_sensitivity` · 응답 4행

| row | kind | scope | status | analysis_status | reason |
| --- | --- | --- | --- | --- | --- |
| `1` | `"construction_cost"` | `"hypothetical_cost_shock_financing_held_fixed"` | — | `"partial"` | — |
| `2` | `"sale_price"` | — | `"blocked"` | `"blocked"` | `"explicit_comparable_price_scenario_required"` |
| `3` | `"interest_rate"` | — | `"unsupported"` | `"unsupported"` | `"ax411_producer_not_connected"` |
| `4` | `"schedule"` | — | `"unsupported"` | `"unsupported"` | `"ax411_producer_not_connected"` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "terms": {
      "version": "fixed-stress-1",
      "mode": "cost_only",
      "construction_increase_percent": 10,
      "receipt_delay_months": 0,
      "sales_start": {},
      "streams": [],
      "financing_fixed": true
    },
    "result": {
      "contract": "fixed-stress-1",
      "baseline": {
        "session_id": "284f4c90357d42578e73c8407465483f",
        "event_version": 1,
        "run": {
          "binding": {
            "contract_version": "dev1-financial-2.0",
            "model_version": "dev1-monthly-2.0",
            "quantity_model_version": "c1-proposal-1",
            "site_id": "seoul:OA-22856:1081",
            "plan_id": "p33-data-gocheok4-partial-v3",
            "plan_version": 3,
            "source_version": "p33-data-gocheok4-partial-v3",
            "scenario_id": "p33-data-gocheok4-partial-v3",
            "scenario_version": 3,
            "quantity_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990",
            "scenario_hash": "24ebc4b9275756d9659c269d9a39d5abe0ed5f873609d8e77111abe715a2b264",
            "input_hash": "212d25ceada2c9243f0cd768b62b2b828e09b19b068124bf64f2d939fa7c6692"
          },
          "mapping": {
            "site_id": "seoul:OA-22856:1081",
            "site_version": "07fc3b2ee27f98099fa661ede66c2dcfc363a9f80bfc0e0d0f323df23a0f1bcd",
            "snapshot_id": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18",
            "plan_site_id": "seoul:OA-22856:1081",
            "basis": "Dated catalog selection; plan and finance inputs are limited to the review scope."
          },
          "revision": 2,
          "request_sequence": 1,
          "source_snapshot": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18",
          "source_mode": "recorded",
          "comparison_basis": {
            "currency": "KRW",
            "periods": null,
            "plan_id": "p33-data-gocheok4-partial-v3",
            "scenario_id": "p33-data-gocheok4-partial-v3",
            "reference_date": "2025-05-08",
            "model": "dev1-monthly-2.0",
            "quantity_definition": {
              "scope": "general_sale_notice",
              "area_unit": "m2",
              "area_partition": "unknown",
              "construction_basis": "total_gfa_m2",
              "source_version": "p33-data-gocheok4-partial-v3"
            },
            "contract": "dev1-financial-2.0",
            "scope_note": "Evidence-only initial offering or site identity. Actual cash and financing remain unknown.",
            "coverage": "partial",
            "semantic_scope": {
              "version": "x1-finance-input-1",
              "source_ref": "urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026",
              "revenue_kinds": {},
              "cost_finance": {
                "construction": {
                  "includes_finance": false,
                  "evidence_ref": "urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026",
                  "periods": [],
                  "vat_basis": "excluded"
                }
              }
            },
            "base_definitions": {
              "construction": [
                "2026-10-31",
                "excluded"
              ],
              "general_sale": [
                "2025-05-08",
                "included"
              ]
            },
            "stream_definitions": {
              "revenues": {},
              "costs": {}
            },
            "borrower": "unknown-research-placeholder",
            "purpose": "Unavailable",
            "interest_mode": "explicit_schedule"
          }
        },
        "run_id": "89e14d840285b570541af8aa2e3ad4d9054bb00b8c54b4e172098c0da71a16c7"
      },
      "operation_id": "axd-auto-stress-863797fab4b7d9ccb7b1e3f810f545d72ef70e3e54f5ced5",
      "result": {
        "state": "calculated",
        "reason": null,
        "overflow": [],
        "baseline": {
          "revenue": 584993500000,
          "cost_before_finance": 392749198469,
          "scoped_margin_before_finance": 192244301531,
          "scoped_margin_after_finance": null,
          "construction_cost_coverage_ratio": {
            "numerator": 584993500000,
            "denominator": 392749198469
          },
          "construction_and_financing_cost_coverage_ratio": null,
          "additional_funding_required": null,
          "remaining_funds": null,
          "finance_cost": null,
          "interest_paid": null,
          "first_shortfall_month": null,
          "first_shortfall_amount": null,
          "maximum_cash_deficit": null,
          "pre_financing_max_cash_shortfall": null,
          "pre_financing_first_shortfall_month": null,
          "pre_financing_max_shortfall_month": null,
          "direct_construction": 392749198469,
          "closing_cash": null
        },
        "stress": {
          "revenue": 584993500000,
          "cost_before_finance": 432024118316,
          "scoped_margin_before_finance": 152969381684,
          "scoped_margin_after_finance": null,
          "construction_cost_coverage_ratio": {
            "numerator": 20892625000,
            "denominator": 15429432797
          },
          "construction_and_financing_cost_coverage_ratio": null,
          "additional_funding_required": null,
          "remaining_funds": null,
          "finance_cost": null,
          "interest_paid": null,
          "first_shortfall_month": null,
          "first_shortfall_amount": null,
          "maximum_cash_deficit": null,
          "pre_financing_max_cash_shortfall": null,
          "pre_financing_first_shortfall_month": null,
          "pre_financing_max_shortfall_month": null,
          "direct_construction": 432024118316,
          "closing_cash": null
        },
        "monthly": {
          "baseline": [],
          "stress": []
        },
        "streams": {
          "baseline": {
            "general_sale": {
              "side": "revenue",
              "economic_total": 584993500000,
              "cash_total": 584993500000,
              "allocations": null
            },
            "construction": {
              "side": "cost",
              "economic_total": 392749198469,
              "cash_total": 392749198469,
              "allocations": null
            }
          },
          "stress": {
            "general_sale": {
              "side": "revenue",
              "economic_total": 584993500000,
              "cash_total": 584993500000,
              "allocations": null
            },
            "construction": {
              "side": "cost",
              "economic_total": 432024118316,
              "cash_total": 432024118316,
              "allocations": null
            }
          }
        },
        "metric_reasons": {
          "pre_financing_max_cash_shortfall": "missing_cash_flow_ledger_inputs",
          "finance_cost": "missing_financing_terms_or_schedule",
          "interest_paid": "missing_financing_terms_or_schedule",
          "scoped_margin_after_finance": "missing_financing_terms_or_schedule",
          "additional_funding_required": "missing_financing_terms_or_schedule",
          "remaining_funds": "missing_financing_terms_or_schedule",
          "construction_and_financing_cost_coverage_ratio": "missing_financing_terms_or_schedule",
          "first_shortfall_month": "missing_cash_flow_ledger_inputs",
          "first_shortfall_amount": "missing_cash_flow_ledger_inputs",
          "maximum_cash_deficit": "missing_cash_flow_ledger_inputs",
          "closing_cash": "missing_cash_flow_ledger_inputs"
        },
        "assumption_provenance": {
          "version": "fixed-stress-1",
          "status": "assumed",
          "source": "ax_default_scenario",
          "actor": "ax_server",
          "created_at": "2026-12-11T02:51:57.391523+00:00",
          "baseline_input_hash": "212d25ceada2c9243f0cd768b62b2b828e09b19b068124bf64f2d939fa7c6692",
          "mode": "cost_only",
          "construction_increase_percent": "10",
          "receipt_delay_months": 0,
          "shifted_sales_start": {},
          "user_confirmed": false
        },
        "delta": {
          "revenue": 0,
          "cost_before_finance": 39274919847,
          "scoped_margin_before_finance": -39274919847,
          "scoped_margin_after_finance": null,
          "construction_cost_coverage_ratio": null,
          "construction_and_financing_cost_coverage_ratio": null,
          "additional_funding_required": null,
          "remaining_funds": null,
          "finance_cost": null,
          "interest_paid": null,
          "first_shortfall_month": null,
          "first_shortfall_amount": null,
          "maximum_cash_deficit": null,
          "pre_financing_max_cash_shortfall": null,
          "pre_financing_first_shortfall_month": null,
          "pre_financing_max_shortfall_month": null,
          "direct_construction": 39274919847,
          "closing_cash": null
        },
        "binding": {
          "contract_version": "dev1-financial-2.0",
          "model_version": "dev1-monthly-2.0",
          "quantity_model_version": "c1-proposal-1",
          "site_id": "seoul:OA-22856:1081",
          "plan_id": "p33-data-gocheok4-partial-v3",
          "plan_version": 3,
          "source_version": "p33-data-gocheok4-partial-v3",
          "scenario_id": "p33-data-gocheok4-partial-v3",
          "scenario_version": 3,
          "quantity_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990",
          "scenario_hash": "8f1c484b7395cfa356eec6b44b51eeca6aedd4c5b4505c5470eed7ec11052780",
          "input_hash": "fe381028e67751ea11158ebc7e1ddf1c5b6bd3a317b323d3511a2926bb0d001e"
        },
        "terms": {
          "version": "fixed-stress-1",
          "mode": "cost_only",
          "construction_increase_percent": 10,
          "receipt_delay_months": 0,
          "sales_start": {},
          "streams": [],
          "financing_fixed": true
        },
        "run_id": "b66699c12a247833bf4a32bd0b04e8d95f2990d80b6f94262ec1c8836e0da23c",
        "limitations": [
          "General-sale residential revenue, direct construction cost, and modeled financing cost only; not total project profit, accounting profit, or IRR.",
          "Excludes member contributions, land and rights, relocation, indirect, tax, and contingency costs; positive partial balance does not establish overall project profitability.",
          "Month-end cash flow only; no debt drawdown, principal repayment, equity injection, loan limit, maturity, or automatic borrowing model.",
          "Modeled cash flow does not establish actual construction payment security or PF eligibility.",
          "X1 adoption, DEV2 transport/persistence/UI and V1 independent signoff are separate gates.",
          "기준시점 2026-10(KICT 주거용 건설공사비지수 136.31, 2020=100 잠정) 기준 통계 벤치마크이며 개별 사업지 도급계약이 아닙니다.",
          "연면적 기준은 지하 포함 건축연면적(total_gfa_m2), 부가세는 별도(vat_basis=excluded) 기준입니다. 용적률 산정 연면적(far_counted_gfa_m2)으로 대체할 수 없습니다.",
          "2024–2026 신규 계약 기준이며 구계약 변경(amended_legacy)과 혼합할 수 없습니다.",
          "건축물대장 착공일~사용승인일 기준 물리적 공사기간(개월)이며, 이주·철거(관리처분→착공 중앙값 21.0개월) 및 준공 후 정산·이전고시 기간은 포함하지 않습니다.",
          "주 기준 코호트는 서울시 완료 아파트 2015–2026(n=1,044)이며, 최근 장기화 추세 확인을 위해 2020–2026(n=593) 민감도를 병행 제공합니다."
        ],
        "unsupported": {
          "pf_eligibility": {
            "value": null,
            "reason": "unsupported"
          },
          "financing_capacity": {
            "value": null,
            "reason": "unsupported"
          },
          "tranches": {
            "value": null,
            "reason": "unsupported"
          }
        }
      }
    },
    "assumption_origin": "ax_default_scenario",
    "user_confirmed": false
  }
]
```

</details>

### 현재 조건 역산 검토

표 `risk_reverse` · 응답 2행

| row | variable | scope | status | analysis_status | baseline_value | best | reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `1` | `"sale_price_krw"` | — | `"blocked"` | `"blocked"` | — | — | `"price_row_not_unique"` |
| `2` | `"construction_rate_krw_m2"` | `"finite_grid_only"` | `"solved"` | `"supported"` | `"2667401"` | `"3734361"` | `null` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 2,
    "search": {
      "variable": "construction_rate_krw_m2",
      "price_row": 0,
      "lower": "1333701",
      "upper": "5334801",
      "step": "266740",
      "targets": [
        {
          "metric": "construction_cost_coverage_ratio",
          "op": ">=",
          "value": {
            "numerator": "1",
            "denominator": "1"
          }
        }
      ]
    },
    "baseline_impact": {
      "metrics": {
        "additional_funding_required": null,
        "closing_cash": null,
        "construction_and_financing_cost_coverage_ratio": null,
        "construction_cost_coverage_ratio": {
          "numerator": "584993500000",
          "denominator": "392749198469"
        },
        "cost_before_finance": "392749198469",
        "finance_cost": null,
        "maximum_cash_deficit": null,
        "no_modeled_cash_shortfall": null,
        "pre_financing_max_cash_shortfall": null,
        "remaining_funds": null,
        "revenue": "584993500000",
        "scoped_margin_after_finance": null,
        "scoped_margin_before_finance": "192244301531"
      },
      "periods": [],
      "binding": {
        "contract_version": "dev1-financial-2.0",
        "model_version": "dev1-monthly-2.0",
        "quantity_model_version": "c1-proposal-1",
        "site_id": "seoul:OA-22856:1081",
        "plan_id": "p33-data-gocheok4-partial-v3",
        "plan_version": 3,
        "source_version": "p33-data-gocheok4-partial-v3",
        "scenario_id": "p33-data-gocheok4-partial-v3",
        "scenario_version": 3,
        "quantity_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990",
        "scenario_hash": "24ebc4b9275756d9659c269d9a39d5abe0ed5f873609d8e77111abe715a2b264",
        "input_hash": "212d25ceada2c9243f0cd768b62b2b828e09b19b068124bf64f2d939fa7c6692"
      }
    },
    "candidate": {
      "metrics": {
        "additional_funding_required": null,
        "closing_cash": null,
        "construction_and_financing_cost_coverage_ratio": null,
        "construction_cost_coverage_ratio": {
          "numerator": "44999500000",
          "denominator": "42296062997"
        },
        "cost_before_finance": "549848818961",
        "finance_cost": null,
        "maximum_cash_deficit": null,
        "no_modeled_cash_shortfall": null,
        "pre_financing_max_cash_shortfall": null,
        "remaining_funds": null,
        "revenue": "584993500000",
        "scoped_margin_after_finance": null,
        "scoped_margin_before_finance": "35144681039"
      },
      "periods": [],
      "binding": {
        "contract_version": "dev1-financial-2.0",
        "model_version": "dev1-monthly-2.0",
        "quantity_model_version": "c1-proposal-1",
        "site_id": "seoul:OA-22856:1081",
        "plan_id": "p33-data-gocheok4-partial-v3",
        "plan_version": 3,
        "source_version": "p33-data-gocheok4-partial-v3",
        "scenario_id": "p33-data-gocheok4-partial-v3",
        "scenario_version": 3,
        "quantity_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990",
        "scenario_hash": "43cefa3452eb3876159ab0a79b9cc1faa04f457f19bd63cb6be2caaeb8a2b81a",
        "input_hash": "60d522907252afb3df737b0f14ccbc2407243567d73c4d7940d52aa670ae1b88"
      }
    },
    "regions": [
      [
        "1333701",
        "3734361"
      ]
    ],
    "operation": {
      "baseline": {
        "session_id": "284f4c90357d42578e73c8407465483f",
        "event_version": 1,
        "run": {
          "binding": {
            "contract_version": "dev1-financial-2.0",
            "model_version": "dev1-monthly-2.0",
            "quantity_model_version": "c1-proposal-1",
            "site_id": "seoul:OA-22856:1081",
            "plan_id": "p33-data-gocheok4-partial-v3",
            "plan_version": 3,
            "source_version": "p33-data-gocheok4-partial-v3",
            "scenario_id": "p33-data-gocheok4-partial-v3",
            "scenario_version": 3,
            "quantity_hash": "2e9e25ee41d2a808b361507ba3287bf291d9c4e7b504336c520c3a2bb0f7b990",
            "scenario_hash": "24ebc4b9275756d9659c269d9a39d5abe0ed5f873609d8e77111abe715a2b264",
            "input_hash": "212d25ceada2c9243f0cd768b62b2b828e09b19b068124bf64f2d939fa7c6692"
          },
          "mapping": {
            "site_id": "seoul:OA-22856:1081",
            "site_version": "07fc3b2ee27f98099fa661ede66c2dcfc363a9f80bfc0e0d0f323df23a0f1bcd",
            "snapshot_id": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18",
            "plan_site_id": "seoul:OA-22856:1081",
            "basis": "Dated catalog selection; plan and finance inputs are limited to the review scope."
          },
          "revision": 2,
          "request_sequence": 1,
          "source_snapshot": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18",
          "source_mode": "recorded",
          "comparison_basis": {
            "currency": "KRW",
            "periods": null,
            "plan_id": "p33-data-gocheok4-partial-v3",
            "scenario_id": "p33-data-gocheok4-partial-v3",
            "reference_date": "2025-05-08",
            "model": "dev1-monthly-2.0",
            "quantity_definition": {
              "scope": "general_sale_notice",
              "area_unit": "m2",
              "area_partition": "unknown",
              "construction_basis": "total_gfa_m2",
              "source_version": "p33-data-gocheok4-partial-v3"
            },
            "contract": "dev1-financial-2.0",
            "scope_note": "Evidence-only initial offering or site identity. Actual cash and financing remain unknown.",
            "coverage": "partial",
            "semantic_scope": {
              "version": "x1-finance-input-1",
              "source_ref": "urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026",
              "revenue_kinds": {},
              "cost_finance": {
                "construction": {
                  "includes_finance": false,
                  "evidence_ref": "urf-r3-consolidated-lookup-rules-v1:cost:seoul:new_2024_2026",
                  "periods": [],
                  "vat_basis": "excluded"
                }
              }
            },
            "base_definitions": {
              "construction": [
                "2026-10-31",
                "excluded"
              ],
              "general_sale": [
                "2025-05-08",
                "included"
              ]
            },
            "stream_definitions": {
              "revenues": {},
              "costs": {}
            },
            "borrower": "unknown-research-placeholder",
            "purpose": "Unavailable",
            "interest_mode": "explicit_schedule"
          }
        },
        "run_id": "89e14d840285b570541af8aa2e3ad4d9054bb00b8c54b4e172098c0da71a16c7"
      },
      "operation_id": "axd-reverse-cb93957fe0d6fbf79735dc13a072dac2fcb7cd5919d980d3"
    }
  }
]
```

</details>

## 종합 및 후속 확인

응답 섹션 `summary` · 원천 섹션 `next_checks`, `limitations`

### 추가 확인 및 재검토

표 `next_checks` · 응답 43행

| row | producer | scope | field | priority | state | reason |
| --- | --- | --- | --- | --- | --- | --- |
| `1` | `"#412"` | `"current_session"` | `"construction.weights"` | `"P2"` | `"unconfirmed"` | — |
| `2` | `"#412"` | `"current_session"` | `"finance.opening_balance_date"` | `"P2"` | `"unconfirmed"` | — |
| `3` | `"#412"` | `"current_session"` | `"finance.schedule"` | `"P2"` | `"unconfirmed"` | — |
| `4` | `"#412"` | `"current_session"` | `"general_sale.weights"` | `"P2"` | `"unconfirmed"` | — |
| `5` | `"#412"` | `"current_session"` | `"opening_cash"` | `"P2"` | `"unconfirmed"` | — |
| `6` | `"#412"` | `"current_session"` | `"scenario.opening_cash_krw"` | `"P2"` | `"unconfirmed"` | — |
| `7` | `"#412"` | `"current_session"` | `"scenario.periods"` | `"P2"` | `"unconfirmed"` | — |
| `8` | `"#412"` | `"current_session"` | `"finance_cost"` | `"P3"` | `"unconfirmed"` | — |
| `9` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `10` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `11` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `12` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `13` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `14` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `15` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `16` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `17` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `18` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `19` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `20` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `21` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `22` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `23` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `24` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `25` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `26` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `27` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `28` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `29` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `30` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `31` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `32` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `33` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `34` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `35` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `36` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `37` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `38` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `39` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `40` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `41` | `"#412"` | `"current_session"` | `"sale_price"` | `"P3"` | `"unconfirmed"` | — |
| `42` | `"#408"` | `"current_session"` | `"supply_announcements"` | — | `"unconfirmed"` | `"evidence_missing"` |
| `43` | `"#408"` | `"current_session"` | `"housing_models"` | — | `"unconfirmed"` | `"evidence_missing"` |

<details>
<summary>행 번호별 원본 추가 필드</summary>

```json
[
  {
    "row": 1,
    "affected_metrics": [
      "periods",
      "project_cash_flow"
    ],
    "reasons": [
      "general_sale_payment_schedule_incomplete",
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 2,
    "affected_metrics": [
      "periods"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 3,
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
    "row": 4,
    "affected_metrics": [
      "periods",
      "project_cash_flow"
    ],
    "reasons": [
      "general_sale_payment_schedule_incomplete",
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
      "periods"
    ],
    "reasons": [
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 7,
    "affected_metrics": [
      "finance_cost",
      "periods",
      "project_cash_flow",
      "scoped_margin_after_finance"
    ],
    "reasons": [
      "general_sale_payment_schedule_incomplete",
      "missing_required_inputs"
    ],
    "limitation": "All other required inputs must also be available."
  },
  {
    "row": 8,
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
    "row": 9,
    "row_id": "G4-001",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-001",
      "applied": 957700000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 10,
    "row_id": "G4-002",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-002",
      "applied": 967800000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 11,
    "row_id": "G4-003",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-003",
      "applied": 977800000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 12,
    "row_id": "G4-004",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-004",
      "applied": 987900000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 13,
    "row_id": "G4-005",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-005",
      "applied": 998000000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 14,
    "row_id": "G4-006",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-006",
      "applied": 922500000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 15,
    "row_id": "G4-007",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-007",
      "applied": 932200000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 16,
    "row_id": "G4-008",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-008",
      "applied": 942000000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 17,
    "row_id": "G4-009",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-009",
      "applied": 951700000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 18,
    "row_id": "G4-010",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-010",
      "applied": 961400000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 19,
    "row_id": "G4-011",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-011",
      "applied": 971100000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 20,
    "row_id": "G4-012",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-012",
      "applied": 908700000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 21,
    "row_id": "G4-013",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-013",
      "applied": 918300000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 22,
    "row_id": "G4-014",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-014",
      "applied": 920200000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 23,
    "row_id": "G4-015",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-015",
      "applied": 929900000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 24,
    "row_id": "G4-016",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-016",
      "applied": 939600000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 25,
    "row_id": "G4-017",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-017",
      "applied": 949300000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 26,
    "row_id": "G4-018",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-018",
      "applied": 958900000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 27,
    "row_id": "G4-019",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-019",
      "applied": 968600000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 28,
    "row_id": "G4-020",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-020",
      "applied": 971800000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 29,
    "row_id": "G4-021",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-021",
      "applied": 982000000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 30,
    "row_id": "G4-022",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-022",
      "applied": 992200000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 31,
    "row_id": "G4-023",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-023",
      "applied": 1002400000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 32,
    "row_id": "G4-024",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-024",
      "applied": 1202600000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 33,
    "row_id": "G4-025",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-025",
      "applied": 1215200000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 34,
    "row_id": "G4-026",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-026",
      "applied": 1227900000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 35,
    "row_id": "G4-027",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-027",
      "applied": 1240600000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 36,
    "row_id": "G4-028",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-028",
      "applied": 1165500000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 37,
    "row_id": "G4-029",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-029",
      "applied": 1177800000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 38,
    "row_id": "G4-030",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-030",
      "applied": 1190000000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 39,
    "row_id": "G4-031",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-031",
      "applied": 1202300000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 40,
    "row_id": "G4-032",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-032",
      "applied": 1214600000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 41,
    "row_id": "G4-033",
    "affected_metrics": [],
    "related_missing_inputs": [],
    "reasons": [
      "Reference notice maxima are neither actual contract prices nor demand forecasts."
    ],
    "evidence": {
      "field": "sale_price",
      "row_id": "G4-033",
      "applied": 1203200000,
      "unit": "KRW_per_dwelling",
      "applied_evidence": {
        "note": "Published initial general-sale prices by type and floor; realized contracts and collections unknown.",
        "as_of": "2025-05-08",
        "status": "observed",
        "vat_basis": "included",
        "source_ref": "https://www.prugio.com/hb/2025/gocheok/assets/pdf/250508_%EA%B3%A0%EC%B2%99%ED%91%B8%EB%A5%B4%EC%A7%80%EC%98%A4%ED%9E%90%EC%8A%A4%ED%85%8C%EC%9D%B4%ED%8A%B8%EC%9E%85%EC%A3%BC%EC%9E%90%EB%AA%A8%EC%A7%91%EA%B3%B5%EA%B3%A0_%EC%B5%9C%EC%A2%85%EB%B3%B8_%EC%A3%BC%EC%B0%A8%EA%B5%AC%ED%9A%8D%EB%86%92%EC%9D%B4%EC%88%98%EC%A0%95.pdf"
      },
      "references": [],
      "status": "insufficient_evidence",
      "reason": "Reference notice maxima are neither actual contract prices nor demand forecasts."
    },
    "limitation": "Related existing engine gaps; this evidence check alone does not resolve them."
  },
  {
    "row": 42,
    "binding": {
      "session_id": "284f4c90357d42578e73c8407465483f",
      "event_version": 1,
      "catalog_id": "molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6:806",
      "session_snapshot": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18",
      "retrieved_snapshot": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18"
    }
  },
  {
    "row": 43,
    "binding": {
      "session_id": "284f4c90357d42578e73c8407465483f",
      "event_version": 1,
      "catalog_id": "molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6:806",
      "session_snapshot": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18",
      "retrieved_snapshot": "b3bb86470c60bb1db3710ff63041c176854d8f13b6f648c3c3a4d64af8bdce18"
    }
  }
]
```

</details>

### 자료 및 기능의 한계

표 `review_limitations` · 응답 8행

| section | reason |
| --- | --- |
| `"macro"` | `"macro_producer_not_connected"` |
| `"economics"` | `"standard_bilateral_comparison_not_implemented"` |
| `"market"` | `"standard_old_new_price_comparison_not_implemented"` |
| `"contracts"` | `"standard_contract_history_comparison_not_implemented"` |
| `"legal"` | `"ax426_retrieval_not_connected"` |
| `"risk"` | `"ax411_rate_and_schedule_not_connected"` |
| `"snapshot"` | `"live_result_only_not_archived"` |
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
      "x": "67.21",
      "y": 510000000,
      "observation_id": "11530:202610:1:17"
    },
    {
      "x": "84.56",
      "y": 745000000,
      "observation_id": "11530:202610:1:24"
    },
    {
      "x": "84.96",
      "y": 880000000,
      "observation_id": "11530:202610:1:27"
    },
    {
      "x": "59.49",
      "y": 980000000,
      "observation_id": "11530:202610:1:29"
    },
    {
      "x": "68.7",
      "y": 780000000,
      "observation_id": "11530:202610:1:30"
    },
    {
      "x": "71.95",
      "y": 995000000,
      "observation_id": "11530:202610:1:32"
    },
    {
      "x": "59.95",
      "y": 1030000000,
      "observation_id": "11530:202610:1:19"
    },
    {
      "x": "84.945",
      "y": 800000000,
      "observation_id": "11530:202610:1:33"
    },
    {
      "x": "84.95",
      "y": 775000000,
      "observation_id": "11530:202610:1:36"
    },
    {
      "x": "66.63",
      "y": 500000000,
      "observation_id": "11530:202610:1:37"
    },
    {
      "x": "59.94",
      "y": 519000000,
      "observation_id": "11530:202610:1:39"
    },
    {
      "x": "84.741",
      "y": 800000000,
      "observation_id": "11530:202610:1:40"
    },
    {
      "x": "60.054",
      "y": 840000000,
      "observation_id": "11530:202610:1:20"
    },
    {
      "x": "84.98",
      "y": 777000000,
      "observation_id": "11530:202610:1:42"
    },
    {
      "x": "84.89",
      "y": 688000000,
      "observation_id": "11530:202610:1:45"
    },
    {
      "x": "84.726",
      "y": 715000000,
      "observation_id": "11530:202610:1:48"
    },
    {
      "x": "59.95",
      "y": 735000000,
      "observation_id": "11530:202610:1:50"
    },
    {
      "x": "66.03",
      "y": 800000000,
      "observation_id": "11530:202610:1:52"
    },
    {
      "x": "59.94",
      "y": 625000000,
      "observation_id": "11530:202610:1:56"
    },
    {
      "x": "68.7",
      "y": 810000000,
      "observation_id": "11530:202610:1:8"
    },
    {
      "x": "59.9",
      "y": 395000000,
      "observation_id": "11530:202610:1:14"
    },
    {
      "x": "84.62",
      "y": 830000000,
      "observation_id": "11530:202610:1:55"
    },
    {
      "x": "84.9416",
      "y": 960000000,
      "observation_id": "11530:202610:1:58"
    },
    {
      "x": "59.86",
      "y": 800000000,
      "observation_id": "11530:202610:1:59"
    },
    {
      "x": "60",
      "y": 1500000000,
      "observation_id": "11530:202610:1:60"
    },
    {
      "x": "59.978",
      "y": 1400000000,
      "observation_id": "11530:202610:1:65"
    },
    {
      "x": "84.56",
      "y": 675000000,
      "observation_id": "11530:202610:1:66"
    },
    {
      "x": "59.5",
      "y": 513000000,
      "observation_id": "11530:202610:1:3"
    },
    {
      "x": "59.5",
      "y": 515000000,
      "observation_id": "11530:202610:1:26"
    },
    {
      "x": "84.97",
      "y": 940000000,
      "observation_id": "11530:202610:1:69"
    }
  ],
  "scope": "returned_page_only",
  "sample_version": "17591bb307ce5f1ef364d4b37dae72725e6316832c7eee36bbcbcf2be42cae86",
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
