# R6 nationwide catalog validation

Disposition: **PARTIAL**. The pinned official snapshot is reproducibly usable for catalog research and conservative search proposals. It is not a verified complete or current national project registry. No product activation or merge is requested.

Task: https://app.notion.com/p/410fdcc06fc781c3ba09dc832ae11be2
Base: main 7204589c734df38b46ab1465b21d0fe64fe11d1c. Owned diff: this experiment and `.github/workflows/r6.yml`. Uses unchanged B1 `services/data_adapter/_r3/processing/normalize.py` parser and its 26-column Seoul contract. Downstream owners: B1 (adapter), X1 (shared evidence), DEV2 (catalog display); adoption requires their compatibility checks. November 17 Alpha scope and P5/P7/R3/G1 are unchanged.

## Replay

Python 3.12+, openpyxl==3.1.5. From repository root:

```
python -m pip install openpyxl==3.1.5
python -m unittest discover -s experiments/r6-nationwide-catalog -p test_r6.py -v
python experiments/r6-nationwide-catalog/validate.py
```

10 offline tests passed locally. CI also regenerates reports and requires no diff. No live requests run in CI. For a separate newly acquired snapshot:

```
python experiments/r6-nationwide-catalog/acquire.py --output tmp/r6-new-capture
```

The acquisition script never replaces pinned evidence. HTML pages are dynamic; different hashes require review. The original CSV download was resolved with POST to `/tcs/dss/selectFileDataDownload.do` using publicDataPk=15160169, publicDataDetailPk=uddi:4d7f16a9-b0fd-4d07-b266-d0ad82aeaf34, fileDetailSn=1, publicDataTyCode=PR0051. The captured metadata resolves FILE_000000003667489. A future file ID requires re-resolving the public catalog, not guessing a URL.

## Provenance and quality matrix

Raw files, URLs, exact hashes, acquisition times, encodings and snapshot dates: `source_manifest.json`. CSV: 123,933 bytes, CP949 strict decoding, SHA-256 `0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6`. MOLIT reference date 2026-05-18; acquired 2026-11-06 (172 days later). This is a date advertised for the file, not a verified per-row observation date. Seoul June 30 workbook hash matches the existing R3/B1 captured manifest exactly.

| Check | Numerator / denominator | Interpretation |
|---|---:|---|
| Parsed / advertised records | 1566 / 1566 | Seven columns; no row-width failures |
| Province presence | 17 / 17 | Presence only; national project completeness unknown |
| Observed province/district pairs | 145 | Administrative labels; no verified jurisdiction universe denominator |
| Missing province, district, name, type, stage | 0 / 1566 each | Presence does not establish correctness |
| Missing implementer | 6 / 1566 | Unknown |
| Missing planned households | 68 / 1566 | Unknown |
| Reported zero households | 364 / 1566 | Preserve literal zero; no economic interpretation |
| Invalid nonmissing integer household strings | 0 / 1566 | No range/plausibility validation |
| Exact duplicate excess rows | 1 / 1566 | Preserve lineage; do not silently drop |
| Repeated jurisdiction/name groups | 17 / 1547 unique groups | Candidate identity collisions |
| Conflicting repeated groups | 16 / 1547 unique groups | Differing stage/type/implementer/count |
| Names across multiple jurisdictions | 9 / 1538 unique normalized names | Name-only joins unsafe |
| Seoul exact name/district candidates | 141 / 644 MOLIT Seoul rows | No fuzzy auto-link |
| Seoul no exact candidate | 503 / 644 | Unverified; not proof of absence |

Full counts/rates by province, project type and stage: `reports/quality.json`; all parsed source values and record ordinals: `reports/records.json`; every Seoul crosswalk: `reports/seoul_crosswalk.json`. Missing tokens are explicitly defined in validate.py; zero is not counted as missing. Household strings are trimmed for diagnostics only, with original whitespace preserved. Stage code 17 is a source category, not ordinal progression. The five types and seven stages sum to 1566 each. The Seoul source contains 496 project rows; it has a different date and scope from MOLIT's 644 Seoul rows. Coverage against all real projects is deliberately null.

## Seven-field crosswalk proposal

| MOLIT field | Catalog field | Seoul comparator | Restrictions |
|---|---|---|---|
| 시도 | province_label | 서울특별시 constant | No administrative code inferred |
| 시군구 | district_label | 자치구 / district | Keep original; municipality aliases require review |
| 구역명칭 | project_name | 구역명 / site_name | Whitespace normalization only for candidates |
| 현 사업추진단계 | source_stage_label | 사업추진단계 / stage | Different vocabularies; no automatic equivalence |
| 사업유형 | source_type_label | 사업유형 / project_type | No legal type approval inferred |
| 사업시행자 | source_implementer_label | No direct comparable field | Category is not a named legal entity |
| 공급 예정 세대수 | planned_households_raw | 건립세대수:총합계 / housing_total | Snapshot observation; never a Finance input |

MOLIT supplies no project ID. A record ID is `molit:15160169:<snapshot-sha>:<CSV-record-ordinal>`; ordinals start at 2 after the header and are not stable across snapshots. Seoul CODE is a provider project ID, never PNU. Record number denotes CSV record ordinal, not physical line for quoted multiline values.

## Reviewed matches and false-match cases

Purposive identity checks, not a representative precision estimate. Confirmation applies to named project identity only; no current status, geometry, units, financial or legal confirmation.

| MOLIT ordinal | Review | Evidence and conclusion |
|---|---|---|
| 762 강남구 개포주공5단지 | Confirmed identity | Seoul CODE 1008, workbook row 79: same district, distinctive name, 공동주택재건축. Stage/count remain separate source observations. |
| 763 강남구 개포주공6,7단지 | Confirmed identity | Seoul CODE 1009, row 436: same district/name and apartment redevelopment category. |
| 769 강남구 은마아파트 | Confirmed identity | Seoul CODE 1007, row 426: same district/name and 공동주택재건축. Seoul stage 건축심의 cannot be forced into MOLIT stage categories. |
| 26 경기 수원영통구 영통2구역 | Confirmed identity, stage discrepancy | Suwon official release dated 2023-11-23 names 영통2구역 재건축조합 and construction safety agreement; MOLIT says 관리처분인가 in 2026. Keep conflict; do not overwrite either date. |
| 28 경기 수원권선구 113-6 | Confirmed identity | Same Suwon release names 113-6 재개발조합 and construction project. No household count independently confirmed. |
| 29 경기 수원팔달구 115-10 | Confirmed identity | Same release names 115-10 재개발조합. Identity confirmation is bounded to Suwon jurisdiction. |
| 1558 충북 청주서원구 사직1 | Confirmed historical identity | Eum official notice, 청주시 고시 제2016-12호, names 사직1구역 주택재개발 and 서원구 사직동. Only historical identity supported; 2026 construction/count not validated. |
| 354 vs 360 대구 남구 대명3지구 | Ambiguous; reject auto-merge | Same name and jurisdiction, but different type, stage, implementer and counts (560 vs 0). Similarity is insufficient to call them one project. |
| 362 vs 365 대구 남구 봉덕1동 | Ambiguous; reject auto-merge | Same name and type but implementer/count conflict (1091 vs 621). |

Reviewed positive identities: Seoul 3/644 MOLIT Seoul rows; Gyeonggi 3/241 regional rows; Chungbuk 1/14 regional rows. Total 7/1566 confirmed identities under this review; 4/922 non-Seoul rows reviewed positively across 2/16 non-Seoul provinces. The 138 remaining exact Seoul candidates require review; they are not confirmed. Two ambiguous pairs cover four distinct rows. Thus reviewed confirmed 7, ambiguous 4, unverified 1555 of all 1566 rows; these mutually exclusive research dispositions are separate from automated candidate statuses. All unreviewed rows remain unverified. The sample selection targeted distinctive names and observed collisions; it cannot estimate population false-match rates.

Official regional snapshots are preserved as `raw/gyeonggi.html` (UTF-8 Suwon release) and `raw/chungbuk.html` (EUC-KR Eum notice). The Cheongju current-status page was blocked in the web reader; it is not used as confirmed current evidence. Initial ordinary network access failed DNS; elevated public download succeeded. Web-reader Eum/Suwon notice requests timed out; direct public retrieval succeeded for the sources retained here. No API authentication or quota experiment was performed.

## Review Evidence Registry / Data Purity

`review_evidence.json` is the versioned, source-linked adjudication record for the **seven purposive dated identity checks** and **four catalog ambiguity rows**. Each verdict cites the exact MOLIT raw snapshot hash and CSV ordinal, three unmodified identity fields, an independently pinned official reference (or a reciprocal raw-row conflict), its original URL, source SHA-256 and locator. A review source is not a current-date legal/geometry verification.

`load_review_registry()` now rejects a changed raw snapshot, missing/mismatched ordinal or identity, changed external evidence hash/URL, self-confirming catalog source, or unpaired/nonreproducible conflict. Unreviewed rows remain `unverified`. The report's previous dispositions and denominators remain unchanged; this adds provenance and stale-row safety, not evidence or product approval. `test_review_registry_traceability_and_fail_closed` covers incorrect identity, snapshot and peer links. **R6 research was accepted and marked Done in Notion on 2026-11-06; data trust remains PARTIAL.** PR merge, nationwide adoption, R7 official polygon/legal validation, rights and deployment remain independent.

## B1 / X1 / DEV2 proposed adapter contract

This is a proposal and offline spike, not a replacement for approved shared schemas. `catalog_row()` demonstrates safe defaults. Production implementation belongs to B1/X1; DEV2 owns presentation and consumer checks.

- Envelope: contract_version=r6-catalog-proposal-v1, mode=catalog_only, source_id=15160169, snapshot SHA/URL/retrieved_at/reference_date/encoding, records, total_snapshot_records, filtered_count, query, coverage_limitations, state, match_review. Retain all seven raw fields and record ordinal; field evidence uses B1's source_id/source_url/reference_date/retrieved_at/spatial_scope/transformation_version/source_version/source_record_id/response_sha256/saved_sha256/limitations. Derived values must identify their transform. Null is unknown.
- Proposed filters: literal province, district, project type, stage and case-insensitive name substring. No ranking as investment opportunities. Query returning zero is `empty` within a named snapshot, never 'no projects exist'. Missing fields remain null in normalized fields, raw tokens remain intact. Duplicates retain separate snapshot identities and collision flags.
- Source states reuse B1 states: ready, empty, partial, auth_error, timeout, malformed_response, missing_fields, stale, version_changed, source_failure, disabled, unsupported. Ready means structurally readable catalog only. Unknown schema/hash mismatch fails closed as version_changed; undecodable/truncated data is malformed_response. Do not serve partially parsed rows as complete; include parse counts/failures.
- Freshness: include age at request and a caller-owned explicit maximum age policy; missing reference date yields partial/unknown freshness. Beyond that policy use stale, visibly dated cache only when explicitly allowed. Never relabel retrieved_at as reference_date. The 172-day-old snapshot has no established currentness guarantee.
- Auth/timeout/source failure may return an explicitly dated, hash-verified local snapshot under a configured fallback policy, preserving the failure state and fallback metadata. Without one, return unavailable/empty records with failure state, not successful zero coverage. No credential/body leakage into evidence.
- PNU, official geometry, coordinates, current investment availability and financial feasibility remain null. Legal verdict stays needs_expert. Matching a Seoul CODE does not transfer its enrichment or turn a catalog row into an approved Site; require separate authoritative evidence and owner adoption. No map placement from names or administrative centroids.
- Catalog metadata states 이용허락범위 제한 없음. This is a catalog license observation, not an independent legal determination of all linked material or operating terms. Preserve attribution and license URL/source snapshot. Regional HTML is validation evidence, not approved product redistribution material. API application, keys, quota, update cadence and operational permission remain unverified; block API activation until separately established.

Research PASS: acquisition, full parsing, explicit quality denominators, crosswalk candidates and bounded samples. Overall PARTIAL: only 7 reviewed identities, 16 conflict groups, most rows unverified, currentness/completeness and operational API terms unverified. Remaining work is explicit, with no new Alpha gate. R6 research was accepted as complete in Notion on 2026-11-06; data trust remains PARTIAL and the pull request is not a product activation. No merged code, feature activation, or release claim.
