## Change

The repository has no production Composition or Finance calculator. Add an
isolated proposed DevelopmentPlan → QuantityOutputs calculator, optimistic
revision/undo/stale-response adapter, and clearly labelled mock Finance consumer.
Preserve source versions, unknown values and exact notice-area precision.

## Validation

- 46 automated regression tests passed.
- 24 separate integer-oracle assumption combinations passed.
- Gocheok S01: seven types, 576 general-sale units, exact area totals and 33
  price rows totaling 584,993,500,000 KRW from documented transcription.
- Synthetic A/B: GFA 29,000→30,900 m²; mock sales 70→76bn KRW; direct cost
  58→61.8bn KRW; monthly component-only cash conservation verified.
- Invalid/missing inputs, conservation, cross-plan/version conflicts, undo,
  duplicate, stale and out-of-order calculation responses covered.

Reproduce with Python 3.11+: `python experiments/c1-quantity-validation/run_validation.py`.
See `experiments/c1-quantity-validation/reports/VALIDATION.md` and generated reports.

## Review boundary

C1 remains incomplete. Actual DEV1/X1/DEV2 Finance/UI integration is unavailable;
mock outputs are not production or real-project PF validation. Gocheok fixtures
are documented transcriptions, not a fresh source audit or latest permit/design
reconciliation. Legal capacity, member/rental rights, whole-project economics,
debt/taxes/repayment and actual receipts are unsupported. No merge requested.

Branch created from latest fetched main 1f72a87. Existing branches and work
preserved; main unchanged; no force-push.
