# DEV5 bounded support disclosure (not semantic defect closure)

Base main 55e6de3. Task https://app.notion.com/p/411fdcc06fc781beb95cea0a8d268c14
V2 was Start not started/Done=false on 2026-11-07; no independent acceptance exists.
DEV1 file Git history belongs to sunnunderbar0; user explicitly prohibits changes to
other contributor code. This patch changes only our X1 transport/support projection.

Replayed R9 `negative_cases.observe()` on current DEV1: 12 known validation boundaries
hold; all three raw semantic gaps remain reproducible. Existing structured tranche,
covenant, waterfall inputs already reject. No duplicate rejection or keyword matching
was added. The original frozen R9 code/fixtures/reports are not part of this PR.

| Case | Expected/actual before | This patch / unresolved |
| --- | --- | --- |
| Refundable deposit described as revenue | calculated | Explicit unsupported liability schedule; not auto-detected or repaired |
| Finance fee repeated in other cost | margin decreases another 2,000,000 KRW | Cost reconciliation unsupported; raw duplicate still calculated |
| S2 shortage-month distribution +1,000,000 | maximum deficit 13,200,000 KRW | Warning cash_deficit/maturity_unpaid/distribution_during_funding_shortfall; no arbitrary covenant or payout block |

`view.finance_safety`, version x1-finance-safety-1 is an additive output. It reports
limited scenario support, semantic_validation/not_assessed, unsupported structures,
and warnings derived from actual ledger rows. It never returns defect-free, payout
permission or PF eligibility. Before/recalculate/Undo no previous warnings survive.
ViewConsumer recomputes the projection and rejects forged support declarations.
DEV4-B should show reasons and scope, not call every raw run a reproduced defect.

Regression reuses test_session/test_pipeline/test_comparison/FailureTests; exact R9
inputs plus expected shortage and cash/debt conservation tested in test_session.
No DEV1 calculation formula, money classification policy, shared CI or research code
is changed. V2 must classify the gaps and confirm expectations; typed classification
and finance-cost reconciliation need an approved contract and owning-module change.
This is a partial safety disclosure PR, not complete DEV5 DoD. Keep Done=false.

Overlap with DEV4-A: schema adds only finance_safety vs claim_boundary; client adds
only finance_safety validation vs claim_boundary. Session owns finance support while
Pipeline owns P9 projection. Neither PR embeds the other's files; compose both exact
commits for UI/I1. Local full HTTP checks are blocked by Windows socket 10013.
