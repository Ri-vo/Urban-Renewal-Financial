# R8-B BuildingHUB: claim-specific deterministic validation

The [feasibility boundary](FEASIBILITY_BOUNDARY.md) separates provider management keys, dates and area observations from authority-issued project linkage, controlling approval editions and legal area definitions. Any new acquisition needs a specific official source, identifier or edition that could resolve the named gap.

**Outcome:** three services connected; deterministic record observations, arithmetic and conditional comparison demonstrated through existing HTTP. Actual legal applicability and activation remain BLOCKED, Rule OFF, Done=false. No production publication, no LLM in parsing, matching, selection or evaluation, no GIS reconstruction.

## 1. Methodology reassessment

| Prior blocker | Evidence and classification | Changed validation boundary |
|---|---|---|
| Fragmented sources, different administrative stages | Existing R03/RG2 notices, B1/R3 project rows and HUB approvals/permits/registers describe different entities and dates. Gocheok shares a parcel but returns seven separate building-permit records. | Preserve stage and original IDs; do not deduce equivalent coverage or one-to-one mapping. Institutional constraint. |
| Missing detailed approval schedules | MM7 notice PDF p20 explicitly omits decision documents; Gocheok's 2026 change is known by nonpublic metadata. Existing sources do not prove missing documents were never created or are inaccessible everywhere. | Access limitation. Seek only the relevant same-version area and conditions sheets, plus approval-event links. |
| Evidence may not yet exist | A notice precedes some approval/register stages; two exact-plot permit lookups returned no rows for MM7 and Guwol. These results do not distinguish not-yet-issued, different principal lot, scope, update lag or omitted coverage. | Coverage unresolved beyond the exact tested query; never claim nationwide absence or blame transport. |
| Date/version mismatch | The prior R8-B date exercise rejects a September decree for an August notice. HUB approval date, permit date and record creation date are different. The Gocheok approval and permit sources are not version-linked. | Necessary for legal applicability, not a prerequisite to quote an attributed value. |
| Universal legal gate | Prior R2 needs same legal site, areas, exceptions, historical version and independent legal expectation for actual compliance. Whole-district GIS/full PNU, exact legal oracle and every historical annex are unnecessary for an attributed observation or arithmetic. | Keep strict legal/policy gates for D below. Use claim-specific sufficiency for A/B/C. |
| Conflation / inactive-only architecture | Existing B2 already returned needs_expert/null; no evidence of a false legal pass. It lacked a separate output for verified non-legal facts. | Data-model/interface limitation, not a wrong legal verdict. Added an opt-in claim envelope. Existing legal route unchanged. |
| Parser defect exposed by real data | Some provider dates were whitespace. Initial parsing flagged those as invalid. One scoped repeat confirmed same selected row hash and blank dates. | Trim and preserve missing dates without fabricating dates. Inconsistent nonblank dates still block arithmetic/scenario use. |

Legal applicability needs authoritative scope, controlling version, definitions and relevant exceptions. Technical evidence needs exact grain/IDs, source/hash and compatible numerator/denominator. Activation, withdrawal and public exposure are product-policy gates under RG1/RG3/P8. Collecting every document or reconstructing whole boundaries for A/B/C is optional research, not a universal gate. No new external legal interpretation was encoded.

## 2. API capability matrix

The official data.go.kr specifications were read, including operation and field schemas. [Register](https://www.data.go.kr/data/15134735/openapi.do), [Housing permit](https://www.data.go.kr/data/15136560/openapi.do), [Building permit](https://www.data.go.kr/data/15136267/openapi.do); pinned HTML hashes and request/selected response schemas: reports/buildinghub_capabilities.json.

| Service base under apis.data.go.kr/1613000 | Operations exercised | Grain and key limitations |
|---|---|---|
| BldRgstHubService | getBrTitleInfo, getBrRecapTitleInfo, getBrFlrOulnInfo | Building title vs site aggregate vs floors; mgmBldrgstPk and documented upper-register IDs where returned. Floor records share a parent PK and cannot replace an aggregate or counted GFA. |
| HsPmsHubService | getHpBasisOulnInfo, getHpDongOulnInfo | Housing approval and building children by mgmHsrgstPk/mgmDongOulnPk. Tested approval overview lacked site area, footprint, counted GFA and ratios; child rows contain some building-scale areas. |
| ArchPmsHubService | getApBasisOulnInfo, getApDongOulnInfo | Building-permit overview and child rows by mgmPmsrgstPk/mgmDongOulnPk. Same parcel may host permits of very different scales. Parent zero counted GFA/ratios need corroboration, not substitution. |

GET with serviceKey, mandatory 5+5 digit sigunguCd/bjdongCd and optional platGbCd/bun/ji, date filters, pageNo/numOfRows. XML live; JSON documented and offline tested. All three catalog pages advertise monthly updates, development traffic 10,000 and no catalog use restriction. Account quota and production redistribution review were not measured; no historical completeness or effective-version guarantees. Date filters were documented, not tested as legal date selectors. Gateway auth, permission, quota, malformed response, page mismatch and transport failures are separate from empty pages. No live failure was induced to test quota. No request logging of secrets.

## 3. Bounded live evidence

21 authenticated GETs, all successful provider envelopes: 16 nonempty, 5 empty. The fixed plan ran title/approval/permit for three exact anchors, eight bounded control pages, three Gocheok child calls and one permit date recheck. Page size 20, page cap 2, no crawler/retry loop. Full per-call metadata, page totals, sanitized selected rows, raw response hashes and per-claim matrix: reports/buildinghub_evidence.json. Broad controls retain one row per call, and their metrics use the entire page, not retained rows.

| Existing project / anchor | Register | Housing approval | Building permit |
|---|---:|---:|---:|
| MM7 vicinity 69-14 | 1 existing building, use approval 1983; no valid site denominator | 0 | 0 |
| Gocheok dated 148-1 parcel | 0 | 1 parent, 29 children across 2 pages | 7 parents and 17 building rows across those query responses; the chosen permit has 2 returned children, not a reconciled building set |
| Guwol dated 1349 residential parcel | 1 existing building, use approval 1991; no valid site denominator | 0 | 0 |

The three cadastral anchors came from the MM7 notice vicinity, G1 2021-793 and R8 official followup 2025-309 partial table respectively. Exact target-lot rows: 10/10 returned overview/title rows, across 4/9 nonempty exact-anchor operations; exact **project-to-approval-version** links: 0. MM7 vicinity is not an official full parcel set. Imgwang3, Goejeong7 and Songdo were not queried in this bounded run; no inference about their coverage. No new GIS acquisition.

Control pages: 160 rows, 320 ratio attempts (BCR/FAR). Eligible 54/320, all 54 agreed within 0.01 percentage point; 266 blocked. This is the conservative original-capture denominator; the date-normalization correction was checked only on the selected permit recheck, not by rerunning the control pages. Not independent legal accuracy. Register title/recap and permit controls had real usable ratios. Housing overview 20/20 with a total GFA field, 0/20 with a usable denominator or published BCR/FAR; child rows 20/20 with footprint and counted-area fields, no denominator. No complete housing ratio control was found in that page. Exact-anchor original title/overview queries: 0/10 field-complete positive BCR/FAR records, 0 paired internal ratios verified. All 3 projects have unresolved legal applicability; false legal-pass rate null (no oracle); emitted legal passes 0.

## 4. Canonical contract and matching

BuildingHUB adapter references existing Site/project and separately records a cadastral anchor, register/approval/permit entity and grain, source-specific IDs and parent IDs. No new project registry. Published notice and legal-rule evidence retain original version/hash; no permit populates a RuleDefinition threshold. Fields are exact decimal strings (m² or % by original field definition), null+reason, with separate total versus counted GFA. Dates are event-specific and retrieval timestamp is separate. Evidence includes fixed endpoint/operation, response hash and whitelisted row hash. Zero area/ratio is retained as reported but unusable as positive verification evidence. A register existing building cannot stand in for a future redevelopment approval.

Exact cadastral tuple normalizes to PNU only for land/mountain and complete numeric parts; block codes or missing parts yield null. Exact rows deduplicate by operation, record ID and hash; same ID with conflicting content is ambiguous. Distinct IDs at one parcel stay separate. Parent/child linkage uses exact IDs and parcel agreement; provider total and page coverage are checked, duplicate/conflicting children block aggregation. No name similarity or nearby address autojoin. Stable source snapshot token binds claim responses; no assumption of transactionally consistent provider pages beyond observed checks.

## 5. Deterministic rules and four claim levels

- **A Observation:** attributed source value by ID, grain, dates and hash. No legal oracle required.
- **B Arithmetic:** same record basis or explicit parent-child set, exact rational math. Published ratio comparisons use a declared research tolerance; independent project oracle is unnecessary for internal consistency. No summing of unrelated permit IDs.
- **C Conditional:** one pinned declarative reference and explicit inputs; exact comparison via existing R2 decimal validation and rational arithmetic. Conditions use TRUE/FALSE/UNKNOWN. The Gocheok reference is the independently observed 2025-134 rounded design ratio, not a legal threshold. A date candidate can be rejected if later than the comparison date; it cannot become an applicable version by date alone.
- **D Legal applicability:** remains in existing R2/B2 and RG1/RG3 controls. Exact version/site/jurisdiction/zoning, relevant exceptions, compatible legal areas, independent expectation and approval required; UNKNOWN cannot become TRUE. Unsupported layout/exception stays unknown. No text-derived rule generation, dynamic approval or LLM.

The declarative packet records reference ID/version, source, jurisdiction/category, input definitions, unknown zoning/effective interval/exceptions and permitted claim type. Runtime never turns a document comparison into a legal rule or promotes any external free text.

## 6. Real-project backend result

Gocheok housing parent 1018100016747 has the same parcel and first approval date 2018-12-20 as the retained dated R3 context. 29 distinct child IDs link to that parent across two complete returned pages. Exact sums: footprint **6820.3287 m²**, total GFA **147256.7401 m²**, counted GFA **90848.5408 m²**. Footprint matches existing R2 2025-134 observation exactly; total GFA differs from the notice's 147240.4031 by 16.3370 m². This is corroboration and a version discrepancy, not verified approved current area. The 2026-01-26 building permit has site 33672.8 m² and footprint 6820.32 m², but counted GFA and both published ratios are zero. Its same-row conditional BCR is 20.254686…%; the published design 20.25% is a rounded comparison reference, not a ceiling. Exact greater-than does not signal violation. Do not combine housing counted GFA with permit site denominator.

Actual loopback X1 HTTP route -> B2 strict request transport -> opt-in source evaluator/R2 numeric validation. Observation and arithmetic and conditional outputs all exercised. Existing legal request exercised separately and returns needs_expert/null; cross-site blocked, stale snapshot rejected and attempted activation injection HTTP400. Default B2 does not expose source claims. Separate b2-source-claim-1 envelope holds legal threshold null and activation false. The request supplies only known site/snapshot/claim; no customer-provided thresholds, rules or activation. Existing X1 legal consumer/schema and old B2 contract unchanged. Backend execution is research opt-in, not public release.

Still required: official mapping of parent/permit IDs to the controlling notice/approval and subsequent amendment; same-edition legal site/counting schedules (especially Gocheok total-GFA discrepancy, permit zero counted GFA, and MM7 missing denominator), relevant conditions and approval events; independent real legal expectation and RG3-scoped activation/withdrawal. Full PNU and entire approval book are not blanket prerequisites for A/B/C. No actual legal input was newly verified.

## 7. Generalization and source strategy

| Method | Coverage / cost | Refresh, identity and use |
|---|---|---|
| On-demand region+exact anchor | 3 primary requests per anchor plus bounded child pages. Same adapter ran in Seoul and Incheon without jurisdiction-specific parser code. Tested matches cannot establish nationwide project coverage. | Cache raw-hash/time and exact IDs, retain missing/ambiguous. Best first action for identified project. |
| Cached project-level acquisition | Reuses a dated query set for consumers and replays offline; misses alternative principal lots without official crosswalk. | Hash/version every capture, expire on source change, retain old snapshots. Recommended current option. |
| Local materialization | Could support batch joins and paging, but storage/refresh/provenance overhead not justified by this sample. | Use only once actual demand and data rights establish need; preserve entity grain. |
| Regional CSV / bulk incremental | HUB documents cumulative and monthly-change files. Regional CSV availability/format and actual target coverage not measured. | Candidate batch route; require schema/version/deletion checks and identity audit before adoption. No bulk download in this task. |
| Existing GIS/building links | Can supply verified cadastral anchors; reference geometries or partial lists cannot prove permit-plan linkage. | Reuse previous work only. Prefer small authority crosswalk/approval schedule for unresolved version, rather than a nationwide crawl. |

Official [BuildingHUB bulk service](https://www.hub.go.kr/portal/psg/idx-hub-service-info.do?section=indust) documents cumulative and monthly change data; not a claim that every API field or project is present there. Shared adapters generalize structurally (three services, seven operations, two municipalities); target-level evidence and document condition mapping remain source-dependent.

## 8. Implementation, tests and completion policy

The scoped code adds BuildingHUB capture/normalization, deterministic claims and an opt-in B2 transport branch, with no automatic activation or public publication. Existing PR #29; no new task or merge. Tests cover bounded pages/errors, XML/JSON, cadastral exactness, duplicate/ambiguous versions, parent scope, missing/zero quantities and date conflicts, exact arithmetic, historical counterexample, three-valued gates, actual HTTP and stale/unauthorized rejection. Local: 54 focused, 38 R2, 138 root plus 8 subtests, compile and credential scan passed. Live opt-in only; CI uses committed captures.

Replay from repo root: python experiments/r8-legal-api/run_hub_backend.py. Regenerate live evidence explicitly with buildinghub.py --live --env-file LOCAL_ENV --output experiments/r8-legal-api/private/hub/new.json, then hub_claims.py --capture that file; outputs are new snapshots, not expected to byte-match an older run.

**Proposed DoD revision, not approved or applied:** track A/B/C research delivery and technical integration as a separately reportable milestone with pinned sources, version-bound outputs, tests and no legal-pass language. A/B/C publication would need separate explicit product authorization under P8, RG1 ownership and RG3 provenance/change/withdrawal principles, without creating a legal ActivationRecord. Keep full R8-B Done gated on D as currently approved unless the owner explicitly revises it. Current stop: bounded API and deterministic experiment complete; legal applicability BLOCKED, active real rules 0, Done=false.
