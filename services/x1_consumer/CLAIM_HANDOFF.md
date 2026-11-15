# DEV4-A: X1 claim-boundary-1

Base: main 55e6de31837d5bfa49e0727e763827466e030aca. Additive `view.claim_boundary`
in Pipeline views, not a replacement B1/B2/DEV1 schema or a new engine.
Consumers without this field remain compatible; consumers receiving it must reject
a projection that differs from the current source/request/result (ViewConsumer).

| P9 axis | Existing path / support | Minimal change / limit |
| --- | --- | --- |
| Catalog | source.records[].fields.*.evidence; snapshot, mode, freshness already supported | Project source evidence with field/date/scope; catalogued only, not a live opportunity |
| Official Identity | source-local Site ID supported | Explicit unknown official crosswalk; no ID or HUB join invented |
| Spatial | geometry null and field evidence already supported | Explicit official-boundary-unverified; no geometry promoted |
| Administrative Edition | R8 source claims are opt-in research, not an adopted project crosswalk | Unknown/version_unverified; source dates/area matches do not establish edition |
| Legal Applicability | B2 needs_expert, held real rules and null threshold supported | Explicit Rule OFF, null legal threshold; synthetic pass never promoted |
| Finance Input | DEV1 missing_inputs/null totals supported | not_calculable vs scenario_only; finance semantics remain DEV5/V2-owned |
| Scenario | result binding, stale, Undo, ordered response, comparison guards supported | Current calculation only; no actual finance/legal claim |

Deferred: authoritative identity/edition join, verified full polygon/PNU and actual
legal/finance suitability. No extra source acquisition or global seven-axis gate.
Unverified usage rights do not become an asserted license. Existing source-state
codes are retained (empty -> filter_empty, auth/timeout/stale/unsupported distinct).
Out-of-coverage and rights-denied are not invented from no response; upstream does
not currently provide those independently verified states. UI must say unknown.

Fields for DEV4-B: `version`, `source_snapshot`, `plan_version`, `axes` (seven fixed
keys; state/reason/source/as_of/scope/next_action), `mode`, `source_state`,
`usage_rights`, `legal_rule_active=false`, `legal_threshold=null`, `missing_inputs`.
`source` entries reuse DataEvidence, preserving reference_date/retrieved_at/scope.
Empty source/as_of means no evidence, never a fabricated reference.

Historical DEV4-A implementation/test evidence belongs to PR30. Its dated branch,
PR25 status and local transport observations are not the current integration state.

## B3 consumer contract audit (2026-11-08)

Task: https://app.notion.com/p/411605450adc817e9e69febe5de20a76.
Approved P12/P13/P14/P15 policies dated 2026-11-08; code inspected at main
78d5f6ed971a548b45ce202109e9b7b9680ff552, then refreshed to
d825bc65a55a67d626759672b5147d7e1db0dae2 (intervening diff is documentation only).
B1 `b1-data-v1`, B2 `b2-screening-1`, DEV1 `dev1-financial-1.0` retain their provider contracts;
X1 `x1-session-candidate-1`, Claim `x1-claim-boundary-1`, Finance Safety
`x1-finance-safety-1` and comparison `x1-comparison-candidate-1` keep their wire
shape and existing reason/status vocabulary. Pin the B3 PR head for fixture replay:
this patch changes only next-action text, not evidence, eligibility or calculation.

| Policy | Actual contract paths | Audit disposition / consumer responsibility |
| --- | --- | --- |
| P12 task-dependent evidence priority | axes.*.{state,reason,source,as_of,scope,next_action}; source_snapshot/plan_version; result.binding | Supported evidence; visual hierarchy UI-only (D1/D2/D4). No new priority score/API. |
| P13 independent task readiness | axes.catalog/official_identity/spatial/administrative_edition/legal_applicability/finance_input/scenario; legal_rule_active/threshold; result.missing_inputs | Supported independent limitations; task labels, neutral sort and stable ties UI-only. No global ranking. |
| P13 source absence vs failed retrieval | source.{state,mode,freshness,limitations}, axes.catalog.reason/source/as_of | Existing empty/auth/timeout/failure/stale/version_changed distinct. Gap: identical next_action for all; corrected only the remedy. |
| P13 verified identity / geographic coverage | official_identity and administrative_edition are eligible only with verified B1 evidence for the selected record and snapshot. Usage rights and coverage remain independent. | Recorded Gocheok remains unknown. See [Pipeline Site references](../review_ui/API_CONTRACT.md#pipeline-site-references) for the producer contract. |
| P14 saved candidate, manual choice and Run | mapping/site/snapshot; request plan/scenario versions; calculation_state/result; frontend reviewState.saveInputs/restoreInputs decision/note/sourceSelection | Backend Run guards supported. Storage and inherited-decision context UI-only; current storage has no decision-time Run reference. DEV3/RT1 must assess prior-condition vs reconfirmed labels; no server CRM/audit store added. |
| P15 missing / unsupported / error / stale / real zero | finance_safety.{support,reason,unsupported,warnings,next_action}; calculation_error; result.{missing_inputs,economics,periods} | Gap: one generic next_action. Fixed missing-declaration/value, model limitation, stale-recalculate, calculating-wait, error-development and scenario scope remedies. Existing status/reason/null/0 unchanged. |
| P15 valid partial scope and incompatible A/B | request.budget.coverage; comparison.{state,reason,metrics,periods}; metrics.project_profit.reason | Supported: partial_coverage hides whole profit, supported cash remains; other Site/scope/horizon/stale suppress all Delta. UI must display the reason, not synthesize 0. |

### Seven counterexamples and reproducible fixtures

`tests/test_b3_contract.py` reuses build_pipeline, Review source fixtures, DEV1
unknown_cost, semantic preflight, pipeline edit/Undo and comparison guards.

| Case | Fixture / expected current behavior | Verification boundary |
| --- | --- | --- |
| 1 | Source-local identity plus caller verified assertion: Catalog limited, official/spatial/edition unknown, Rule OFF/null, Finance independent | Negative guard executed. A genuine officially verified-ID input is unsupported/Deferred, not reported as verified coverage. |
| 2 | gocheok_hold with complete explicit assumptions: scenario_only, needs_expert, no actual PF/project verification | Real provider pipeline with offline fixtures, not legal validation. |
| 3 | empty/auth/timeout/source_failure/stale/version_changed/recorded: retain source/date/limitations and distinct reasons; filter reset differs from auth/retry | Coverage-unknown limitation preserved; no actual out_of_coverage signal invented. |
| 4 | unknown_cost, missing receipt weights or schedule: null economics/periods; complete control has real zero deficit; partial scope has null whole-profit Delta and valid zero cash Delta | Required inputs and partial-account meaning checked independently. |
| 5 | Declared refundable / finance-inclusive structure: unsupported reason/model review, null totals; aborted calculation: error/development; zero control remains calculated | Distribution eligibility stays not_assessed/unsupported, no payout policy implemented. |
| 6 | Edit/Undo and late result: monotonic versions, inputs restored, Run/Delta hidden, recalculate remedy | Backend regression plus existing frontend state.integration.ts for input-only decision/note restore. Prior-condition/reconfirmed UI labels remain a downstream handoff. |
| 7 | Other Site, accounting scope or shifted valid horizon: not_comparable, concrete reason, metrics/periods null | No cross-candidate or mismatched-period ranking/Delta. |

Fixture serialization: `python -m tests.rt1_contract_fixtures`; compatibility replay:
`python -m tests.rt1_http_runner`. Existing React contracts/state/HTTP/RV1 consumers
parse the same versioned payloads. `source`/`as_of` can legitimately be empty for
unverified claims. No missing metadata is fabricated to fill a card.

DEV3/DEV4-B/RT1: consume reason-specific next_action, keep manual choice separate
from current Run, and retain incompatible-comparison reasons. D1/D2/D4 own visual
priority, neutral task sorting, unknown display and previous-condition labels.
I1 owns actual browser path/late-response/Undo/restore acceptance; I2 owns release.
Current CI, exact commands/results and any browser limitation live in the B3 PR;
none of this audit establishes real-project financial/legal/PF suitability.

Follow-up regression: a dated empty snapshot keeps `filter_empty` and asks for a
refresh before its zero-result response is relied on. An available Recorded
snapshot asks for evidence review. Calculation cancellation calls for a restart,
changed screening/source binding calls for refresh and recalculation, and a
reproducible calculation failure goes to development. During local invalidation
the Review UI retires the previous finance actions and warnings alongside its
numbers while keeping the independent catalog and legal claims visible.
