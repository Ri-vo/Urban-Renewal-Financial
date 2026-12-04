# DEV5: X1 semantic preflight and support disclosure

Base main 55e6de31837d5bfa49e0727e763827466e030aca.
Task https://app.notion.com/p/411fdcc06fc781beb95cea0a8d268c14.
V2 initially was not started; during this work V2 completed in PR31 commit
cb192461de735499716876704e6f28152cc03ccf. Its final REPAIR_REQUIRED evidence
supersedes that earlier state. V2-01/02 are confirmed defects; V2-03 is unsupported
distribution eligibility under P10-B O1=A, not an arithmetic defect.

## Minimal correction in our X1 boundary

Raw DEV1 Git history belongs to sunnunderbar0 and remains unchanged. X1 strips its
own request.semantic_scope before calling DEV1, then binds the complete X1 input
including declarations into the dispatch hash. This is an X1 extension, not a new
finance engine or replacement raw DEV1 schema.

semantic_scope.version=x1-finance-input-1; source_ref; revenue_kinds (member,
rental, other: nonrefundable/refundable/unknown); cost_finance (construction and
each budget cost: includes_finance true/false/null, evidence_ref, modeled periods,
matching vat_basis). These are explicit source or assumption declarations, not
verified actual finance facts. No keyword classifier, amount-equality detector or
source-ref join. Missing/unresolved declarations fail closed. Finance-inclusive
cost structures and refundable liability schedules are explicitly unsupported.

| Case | Corrected X1 behavior | Independent positive control |
| --- | --- | --- |
| V2-01 exact label-only raw input | semantic_classification_required; no numbers | Explicit nonrefundable rent: revenue940m/profit265.25m KRW |
| Declared refundable/unknown | refundable_amount_unsupported/refundability_unresolved | No free-text inference or new deposit ledger |
| V2-02 missing/unknown scope | semantic_classification_required/finance_cost_scope_unresolved | Single fee baseline: finance cost4.75m/profit265.25m |
| Declared inclusive fee OR interest | finance_inclusive_cost_unsupported; no numbers/Delta | Separately declared equal2m cost accepted: profit263.25m/cash278.25m |
| V2-03 supplied payout | Original cash/debt ledger, explicit warnings, no eligibility | Deficit13.2m; maturity debt150m; terminal debt60m |

Blocks use existing blocked_missing_inputs/null economics/null periods with concrete
reason and missing_inputs=['semantic_scope']; contaminated lines/balances are not
released. Session/ViewConsumer reject calculated results for unclassified inputs.
Semantic changes participate in binding and A/B definition; stale results lose
numbers. Missing required amounts preserve the original missing-input path.
Every semantic block also sets `semantic_reason` (same code), separate from
`missing_inputs` and `financing_constraints`. When a run is already partial,
only the scoped totals that depend on the failed side are removed: revenue
declarations (`refundability_unresolved`, `refundable_amount_unsupported`) remove
`revenue` and `scoped_margin_before_finance`; cost declarations
(`finance_cost_scope_unresolved`, `finance_inclusive_cost_unsupported`) remove
`cost_before_finance` and the margin; a missing or unverified declaration removes
all three. Debt-path scoped values are independent of these declarations.

Only the known offline example builder supplies explicit nonrefundable/disjoint
synthetic declarations. Arbitrary incoming edits are never automatically enriched.
A caller remains responsible for truth of explicit declarations; raw DEV1 outside
X1 still has historical semantic gaps and must not be exposed as a safe alternative.

## Regression / handoff

Tests reuse V2 baseline numbers and exact R9 mutations: missing/refundable/unknown
receipt, valid rent, inclusive fee and analogous interest, unknown cost scope/VAT,
separate equal costs, stale semantic hash/null, blocked A/B, ledger conservation,
and existing tranche/covenant/waterfall rejection. This is development regression
against independent expectations, not a new independent reviewer signoff.

view.finance_safety x1-finance-safety-1 carries support/reason/unsupported/warnings,
not_assessed distribution and PF eligibility. Warnings reflect actual modeled rows.
DEV4-B must pin the final PR commit. A overlap is limited to separate client/schema
blocks and test_pipeline setUp declaration versus A's claim tests. No duplicated A
files, shared CI, other contributor or research changes. Raw DEV1 schema unchanged.

Local HTTP checks are blocked by Windows10013; CI verifies loopback transport.
Actual browser/I1 E2E, I2 release and actual PF/legal verification remain separate.
