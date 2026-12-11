# #426 Standard — deterministic legal reference producer

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

## Consumer contract (#410)

Call the read-only server function `services.review_ui.legal_retrieval.retrieve(source, site_id=..., reference_date=..., review_topics=[...])` with the existing selected ProjectReview **response** (not untrusted client-supplied source). Use `source["records"][0]["site_id"]` and the same scenario reference date. The caller is responsible for existing session authentication, authorization and revision binding. No new HTTP endpoint, AX workflow or state changes are introduced.

Allowed topic enum:
- `development_scale`: BCR/FAR, development/area and plan references.
- `housing_mix`: rental housing / housing-size / supply references.
- `far_relaxation`: relaxation / incentive reference documents.
- `area_definition`: legal area definitions and calculation references.

Use only the selected topics; the Mother LLM selects the enum, not documents, SQL or legal outcomes. The server uses the existing ProjectReview catalog, source/site version binding and verified regulatory context. First supported scope is ordinary Seoul redevelopment/reconstruction. Unknown or conflicting jurisdiction, mismatched site, unsupported type, and future-effective provisions are excluded. Project-wide parcel/zone coverage is not certified. Existing individual approval evidence remains in ProjectReview/#408, not part of the general law corpus. Do not replace approval values with ordinance general values or total GFA with FAR-counted GFA.

Output `ax-legal-retrieval-1`: binding, topic, source state, P0 manifest, missing/conflicting reasons, and evidence with exact document ID, version, native locator (article with branch, PDF page or HWP extracted paragraph), XML where available, original/extracted text, source URL, capture/retained/article hashes, dates, source kind, origin, and applicability prerequisites. `partial` means reference observations were returned; `no_retained_match` means no match in available retained sources (not proof no law exists); `source_unavailable` means source access/integrity failure; `unsupported_scope` means no retrieval attempted. Missing exact locators are reported even if a BM25 candidate is returned. `reference_only`, `needs_expert`, `current_legal_threshold=null`, `activation_enabled=false` remain invariant. No rule activation, legal ceiling, or legal judgment.

Examples:
- ordinary Seoul redevelopment, `area_definition` -> retained Building Act Enforcement Decree Article 119 where date permits; Article 119-2 is not an exact match.
- `housing_mix` -> explicit missing L13/L17 and missing Article 10 when only a historical excerpt is available, possibly ranked lexical reference candidates, not a verified housing ratio.
- another province or public/small-scale type -> unsupported, no broad query.

## P0 source inventory

[legal_p0_inventory.json](legal_p0_inventory.json) records the 17 approved document families and available historical capture metadata. The inspected R8 assets have 6 families with selected retained provisions, 3 with historical capture metadata but no accessible body, and 8 not acquired. Full body availability: 0/17 in this environment. Historical full responses were kept in ignored private storage. The R8 excerpts do not establish currentness or completeness; supplementary provisions, tables and attachments are not counted as acquired. L13 official administrative-rule link, L16 Seoul official plan link, and L17 2022-493 notice reference are acquisition leads only. Confirm current and historical versions separately.

Runtime reads existing `evidence.legal_articles` with a bounded document/date SQL filter and checks the retained R8 identity/provenance; the known excerpt XML is normalized by the existing R8 code and SHA-verified. The separate real-site fixture is also SHA-pinned. Both are reference-only; do not substitute an older excerpt for a verified current edition. Direct article lookup is preferred; bounded character-bigram BM25 (up to 3 per missing document/topic) is supplementary. No new database, index, API server or ML dependencies.

## Acquiring / updating full bodies (not performed here)

First locate already-retained R8 private captures and check identity, edition, rights and byte hashes before duplicating requests. The opt-in R8 acquisition runner supports only P0 national laws, municipal ordinance and admin-rule API types. Example on an authorized machine, from repository root:

```sh
python experiments/r8-legal-api/capture_p0.py --live --env-file <authorized-env-file> --output experiments/r8-legal-api/private/p0-new --law L09 --law L10
```

Run only the missing or changed documents. It uses existing R8 `capture/credentials/normalize`, requires exact title/authority, pins list ID/serial/effective date, compares body metadata, preserves sanitized XML and separate normalized packet and acquisition manifest. Explicit source/permission/schema failures are not success. No B-list substitute, credential exposure or DB access. When body metadata does not echo the serial, manifest marks it; review before approval. XML supplement/table nodes do not mean linked attachments were downloaded. L16/L17 need separate official municipal document acquisition and reviewed text extraction; no new parser, OCR or table reconstruction is added. Existing prior admin API permissions are not assumed resolved.

For authorized retention only, record the reviewed normalized packet path and SHA256 in `APPROVED_FULL_PACKETS` keyed by (P0 ID, version serial, effective date). Keep original sanitized capture and acquisition record privately; do not commit private content or credentials. Existing `services.source_geo.ingest_l5b_legal` with explicit `--include-p0` uses the existing `insert_packet` hash/identity path and existing schema. Run only under the separately authorized writer after rights review; no write has been performed. The map is deliberately empty until actual approved full packets exist. Consumer verifies pinned packet hash through existing evidence reader. For a changed edition append a new approved pin, keep old versions, and do not infer valid-to dates. Capture status is not proof of legal currentness or applicability. Full XML body support covers reviewed R8 XML-compatible packets. Municipal text packets reuse the same pin/ingest/read path and remain `retained_text_extract`, not a verified full body. No municipal packet is approved yet.

## Limited L16/L17 reuse

After obtaining an official PDF or HWP v5, retain the original privately and supply a reviewed metadata JSON with `law_id`, `document_id`, exact `title`, `version_id`, `effective_date` (ISO date), `retrieved_at` and official Seoul `source_url` (HTTPS); optionally `promulgation_date` and `amendment_id`. Do not invent dates or document identities.

```sh
python -m experiments.r8-legal-api.prepare_municipal --source <official-document> --metadata <reviewed-metadata.json> --output <private-candidate.json>
```

The offline preparation reuses P32's pypdf page extraction approach and `urban-renewal-data/scripts/extract_hwp_text.py` directly. PDF page numbers are preserved even for blank text pages; HWP locators are extracted paragraph indices, not original pagination. Confirm source bytes, exact official title, version, dates, text/locators and rights before pinning the candidate in the existing approval map. Extracted text is not proof of table completeness, legal currentness or applicability. Missing text, HWPX, image-only documents or unsupported files remain explicit manual-review cases. No automatic OCR, HWPX parser or general document service is needed. The existing BM25 fallback searches only selected approved documents.

## Approved complexity limit (2026-12-11)

C1: Capture SHA-256 proves individual source integrity, not edition identity. Use the law ID, edition ID and effective date for edition selection; compare retained text by article/branch and report article-level conflicts without dropping the entire edition for differing capture hashes.

C2: Reuse existing extractors with page/paragraph locators; no artificial legal XML for municipal documents. The actual L16/L17 files and extraction quality have not been verified.

C3: Retain original supplement/table/attachment acquisition status and official source location. No automatic reference traversal, transition interpretation, table reconstruction/value extraction or legal applicability inference; refer to the original and keep `needs_expert`.

## Validation boundary

Focused regression file: `experiments/r8-legal-api/tests/test_legal_retrieval_standard.py`. It checks retained articles/branch, future date, jurisdiction/site scope, missing direct locator, source failure, repeated capture of the same edition and municipal text reference contract. No comprehensive search benchmark, operational source DB query, actual acquisition, #410 consumer integration or rule activation has been performed. Existing R8 CI can execute the focused tests. Do not describe tests as passed until run results are available.

Critic: separate source-level failures to preserve partial results, use exact article branch and dates, reject DB projections conflicting with retained source, keep source manifest separate from legal outcome, and keep full packets behind explicit approval. Re-review: no separate search infrastructure or broader AX execution changes justified. Remaining material blockers are authorized corpus acquisition, municipal document adaptation and service-level execution verification; keep #426 open.


## Standard development constraints (#426 -> #410)

Existing advisory evidence, missing references and manifest stay unchanged. The
separate `legal_constraints` object returns conditional ordinary residential-zone
BCR/FAR upper bounds from the exact retained Seoul ordinance Articles 44/48
when a verified, fully queried reference geometry has one supported zone and a
dated planning edition no later than the review date. Reference coverage is not
project-wide coverage. Mixed zones, partial coverage, missing location, verified
absence, invalid binding, unsupported scope and missing provisions do not
produce numerical constraints. The source edition, locator, digests, numerator,
denominator and conditions are retained. No Rule activation or current legal
threshold is introduced.

The preliminary workflow consumes these limits before comparable supply and
Finance calculation. For a requested development-scale scenario it fills a
missing BCR/FAR assumption only after C1 validates it, as a conditional upper
bound scenario, not an expected building size. Existing observations, user
conditions and fixed inputs are preserved. C1 rejects incompatible supply
prototypes. Existing physical-change handling invalidates unsupported direct
contract totals; Finance is still evaluated independently where possible.
`legal_constraint_application` records before/after, constraint, applicability
and conflict. Explicit fixed/requested conflicts prevent approval of that
candidate; the preview remains available for independent arithmetic. Existing
session replay and approval mechanisms are unchanged.

Rental/size ratios are not calculated without verified ordinary-rule sources
and the correct whole-project population; C1 products only describe public
sale. Project-specific plan limits are not confirmed by observed approval
ratios. Exceptions, incentives and actual legal applicability remain outside
Standard. Production DB, actual legal applicability and full-source acquisition
remain integration-validation tasks.

## 최신 연결 정정 (2026-12-12 KST)

`10dcdda9`에서 _development_constraints 호출을 _manifest가 아닌 retrieve의 최종 결과 조립으로 이동한 수정 확인. 앞 validation 절의 “#410 consumer integration”은 당시 실행 검증 기록이다. 현재 #410 apply_legal_constraints와 #427 소비는 정적 소스에서 확인되며, 실제 실행/운영 검증 및 원문 확보/적재는 미완료. [09](09_AX_IMPLEMENTATION_MAP.md).
