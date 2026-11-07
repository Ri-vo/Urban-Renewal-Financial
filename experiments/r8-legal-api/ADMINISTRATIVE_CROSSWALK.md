# R8-B administrative identity and claim evidence

The three-site experiment verified documented project-to-notice identity, exact cadastral references, and provider parent-child relationships at their respective scopes. Official project-to-approval and controlling approval editions remain unresolved. Legal activation remains blocked and the task remains Done=false.

The [feasibility boundary](FEASIBILITY_BOUNDARY.md) documents the institutional basis, tested source limits, and stopping and reopening criteria. The current evaluator distinguishes successful empty anchor queries from unavailable, incomplete or nonmatching results, and suppresses verified provider links for conflicting record IDs while preserving their source observations.

| Gate | Result |
| --- | --- |
| Identity crosswalk | LIMITED. Three official project/notice pairs, three exact anchor matches, zero authority-issued project-to-HUB approval links. |
| Version crosswalk | BLOCKED. Zero verified controlling approval editions. |
| Quantitative evidence | LIMITED. Exact source quantities and parent-child sums verified at recorded scope. Legal area definitions and edition alignment unresolved. |
| Generalization | LIMITED. Three purposive projects in Seoul and Incheon, one shared adapter and three curated source contexts. |
| Backend integration | VERIFIED. Actual HTTP produced separately scoped observations, calculations, comparisons and blocked results. |
| Legal Rule activation | BLOCKED. No approved controlling edition, legal inputs, oracle or activation record. |

## Reused contracts and change scope

- R6 review_evidence.json and validate.py bind a review to the exact source snapshot, row identity and authority provenance, and fail closed on drift. This experiment reuses that check pattern with B1's canonical digest and stable source IDs. R6's CSV ordinal and review registry are specific to its catalog and do not supply HUB or notice IDs.
- R5 reports/crosswalk.json uses the B1 field shape and records source path, definition, unit, epistemic status and rejection reason. This adapter calls B1 field() directly. It retains the same evidence dimensions and uses exact fractions for calculations. R5 financial paths and inputs have no role here.
- R7/R8 separate municipal identity, notice, boundary, event and effective date. The Guwol project ID and the published notice/partial table use the existing pinned R8 official investigation. MM7 uses the previously reviewed RG2/R8-B packet. Gocheok reuses R3/B1, R2 and G1. Prior authority evidence stays attached to its dated scope.
- P8 independent eligibility is applied per claim and separately from release/activation. Reused existing BuildingHUB captures, child-page completeness checks, the B2 opt-in source-claim envelope, X1 HTTP handler and R2 legal gate. The only B2 transport extension is one consistency claim name.
- New: reviewed source bindings for three cases, administrative edges, field evidence, exact cross-source comparisons, bounded plot adapter and actual HTTP replay. Retained BuildingHUB baseline reports are unchanged. The context is a bounded review packet; its source IDs do not come from catalog ordinals.

## Administrative evidence and Gocheok chronology

Six authenticated exact-anchor calls exercised getHpPlatPlcInfo and getApPlatPlcInfo (see administrative_plot_evidence.json). Both operations succeeded for all three anchors. Gocheok returned one housing plot row and seven permit plot rows. MM7 and Guwol returned empty results on both. This sample observes three designated anchors and does not exhaust parcels or alternative administrative identifiers. [Housing permit operation specification](https://www.data.go.kr/data/15136560/openapi.do) · [Building permit operation specification](https://www.data.go.kr/data/15136267/openapi.do)

Gocheok internal Site gocheok4 connects through the retained R3 statistics record to Seoul information portal project 530900000056X73 and Guro notice 2025-134. The notice cites 2018-257 (initial approval, 2018-12-20) and 2022-121 (amendment, 2022-07-21). Reopened the Seoul project page, Guro notice and Guro chronology in three bounded official HTTP200 requests. Snapshot hashes and explicit inspected tokens are in administrative_context.json. 2026-08-28 document 도시개발과-8442 is known from G1's retained disclosure metadata. Its approval changes and legal effective date remain unknown. [Seoul project](https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do?cafeId=530900000056X73) · [Guro 2025-134](https://www.guro.go.kr/www/selectBbsNttGosiView.do?bbsNo=663&key=1791&nttNo=47668) · [G1 2026 record](https://www.open.go.kr/othicInfo/infoList/infoListDetl.do?nstSeCd=B&prdnDt=20260828174107&prdnNstRgstNo=DCT9EC644C4B98B238922055DEFB2741E4C)

The date reported on HUB housing approval 1018100016747 agrees with the 2018 initial approval date. Date agreement corroborates the candidate and leaves the source record edition unresolved. The plot operation directly ties that housing ID to the 148-1 anchor and reports 19 m² at plot-row grain. This recorded area has a separate definition from the selected building permit's 33,672.8 m² overview site area. The seven permit plot rows each tie a separate permit ID to the same anchor, including permit 1000000000000000880269 and its plot ID 1000000000000006862036. Plot dong IDs are blank. The 29 housing children and 17 building-permit children are tied by their explicit parent IDs and matching cadastral tuple in the retained source. Permit multiplicity remains ambiguous for project selection. The one selected permit for a named scenario is a reviewed input choice.

Relationships distinguish same_location, same_project, same_approval_version, related_amendment and unresolved. Edges carry source identifiers, dates, hash and method, with rejection reasons on unresolved edges. A verified amendment edge means that the authority document names a related event. Scope effects, supersession and any BoundaryVersion remain unknown. The housing and building permits are different source families; the evidence does not determine whether particular editions correspond to each other or represent separate modifications. Identical location, date or area does not establish that linkage.

## Claim and field eligibility

| Claim | Scope-specific eligibility and result |
| --- | --- |
| A Source observation | Requires scoped authority/record ID, value with unit and definition, source snapshot and provenance. Three sites returned observations, including unknown fields. |
| B Arithmetic | Requires compatible source-grain operands or the returned complete provider child set, a formula, independent expectation where compared, and pinned inputs. Gocheok housing child sum eligible (29/29 unique, two pages and one parent); other projects lack project-grain area operands. |
| C Cross-source consistency | Requires records on both sides with explicit linkage state, comparable reported labels, versions and exact difference or stated precision policy. Gocheok compares reported quantities with edition and legal-scope ambiguity explicit. MM7/Guwol existing-building record and project notice refer to different grains and block this comparison. |
| D Conditional | Requires explicit reference, inputs, assumptions and unresolved conditions. Gocheok compares one named permit calculation with the published design display. MM7 compares the same notice's published 19.62% design value and 50% reference. Guwol lacks a comparable ratio pair. |
| E Verified legal applicability | Existing legal route remains needs_expert/null. Requires authoritative same-version relation, legal area/definitions, controlling dates, exceptions, V1 independent expectation and RG1/RG3 controls. |

Field output carries the original field locator and B1 DataEvidence, original grain, unit, source version/hash and date. Null fields carry rejection reasons. Source decimal values are observed. Exact ratios, sums and differences are derived. Scenario assumptions are explicit. No observed, derived or assumed value can populate a legal threshold through this route. P8's whole-project evidence requirements apply only to claims that need that scope.

## Independent numerical results

- Housing sum of footprint **6,820.3287 m²** equals the separate 2025-134 observation exactly. Reported footprint labels align; approval edition and legal scope remain unresolved.
- Housing sum of total GFA **147,256.7401 m²** minus notice **147,240.4031 m²** is exactly **16.3370 m²**. The compared definitions are reported total GFA, with cross-source scope unverified. The records contain no authoritative explanation for the difference.
- Housing counted GFA **90,848.5408 m²** is a parent-child aggregate. The retained notice counted GFA is null. The selected permit reports zero counted GFA. A cross-source counted-area agreement and a combined FAR are unsupported.
- Selected permit BCR is exactly **852540/42091%**. The difference from displayed **20.25%** is inside the half-unit at two decimal places. Positive truncation also yields 20.25%. The publication method is unknown. Precision compatibility, exact equality, definition alignment, edition correspondence and legal compliance are separate outputs. No violation follows from the raw comparison.

## Transfer and actual backend

| Sample | Official project/notice | Returned register / housing plot / permit plot | Observed fields / emitted fields | A/B/C/D |
| --- | --- | --- | --- | --- |
| Gocheok4, Seoul Guro | 530900000056X73 / 2025-134 | 0 / 1 / 7 | 48/102 | observed / calculated / compared / conditional |
| MM7, Seoul Jungnang | 260900001189v94 / 2026-94 | 1 / 0 / 0 | 8/9 | observed / blocked / blocked / conditional |
| Guwol3, Incheon Namdong | BARA_0000000000524 / 2025-309 | 1 / 0 / 0 | 7/8 | observed / blocked / blocked / blocked |

Observed field counts include recorded zeros and refer to the emitted notice and title/overview/plot fields. They do not count child fields again. Project-to-notice identity 3/3, exact anchor candidates 3/3, verified project-to-approval and controlling edition 0/3. Cross-source consistency is evaluable in 1/3 and includes one exact footprint agreement and one total-GFA discrepancy. The non-Seoul case reused the same adapter and validator without new jurisdiction-specific code. Three manually bound project/notice/anchor contexts and a chosen Gocheok comparison permit were needed. This is a bounded transfer check. Imgwang3, Goejeong7 and Songdo were outside this trial.

Existing X1 HTTP -> B2 opt-in claims exercised 16 requests (administrative_backend.json). The runner includes verified source observations, parent-child arithmetic, consistency, conditionals, ambiguous permit selection, missing scope, stale snapshot, cross-site token, legal evaluation and activation injection. A separate actual HTTP regression sends a fresh token after editing plot evidence and receives stale because reviewed hashes differ. Cross-site and insufficient fields block only their corresponding claim. Existing legal response remains needs_expert/null and client activation injection returns 400. No finance runtime, production publication or activation is introduced.

Offline replay uses run_hub_backend.py and the checked-in source packets. For a separate bounded live capture, pass --plots --live --env-file LOCAL_ENV --output PATH to buildinghub.py. New snapshots require a reviewed binding before the server will use them. Local validation includes 60 focused, 38 R2, 138 root and eight root subtests, compile and credential/diff checks.

## Remaining link and completion decision

The authority needs to connect housing ID 1018100016747 and permit ID 1000000000000000880269 to the controlling project approval edition and change record. Obtain the corresponding area schedules and approval conditions, reconcile the 16.3370 m² discrepancy and relevant exceptions/dates, then obtain the independent legal expectation and RG1/RG3 scoped authorization. Institutional fragmentation and the unavailable 2026 amendment body constrain the official join. Data gaps include empty plot queries, conflicting grain, unavailable comparable counted GFA and incomplete project correspondence. The bounded backend integration and fail-closed controls passed.

Separate tracking of observed, arithmetic, consistency and conditional research milestones is justified. Full R8-B completion and activation criteria remain in force. PR #29 is the existing scoped review and no unrelated research status changes were made.
