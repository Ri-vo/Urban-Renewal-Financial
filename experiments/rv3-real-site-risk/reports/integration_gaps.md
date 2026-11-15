# RV3 integration gaps

## RS1 and X1

- **BLOCKED — unchanged R5 request.** Run `python -m pytest tests/test_rv3_r5_risk.py -k raw_r5 -q`. DEV1 calculates the raw request independently. X1 suppresses it with `semantic_classification_required` and Risk baseline returns `risk_baseline_not_calculable` (409). RV3 adds only `semantic_scope` in its test fixture. It declares direct construction exclusive of separately modeled interest and finance costs, with excluded revenue streams left as unknown for refundability. All existing R5 fields and values are preserved. A supported ingestion contract remains an X1 owner decision.
- **FAIL — hypothetical price result provenance.** Run `python -m pytest tests/test_rv3_r5_risk.py -k reuse_notice_provenance -q -rx`. The strict xfail invokes RS1 with `sale_price=[1053470000]`. The alternative general-sale line totals KRW 585,089,270,000 while keeping the S01 source reference, `derived` status and original-price collection note. The group is `scenario_only`, but the underlying line provenance still describes a different price basis. RS1/X1 should define how the adjusted input and original source reference travel together.
- **BLOCKED — whole-schedule price sensitivity.** `sale_price` changes only `scenario.price_rows[0].price_krw`. Neither a schedule axis nor a vector for this axis is accepted. Keep any whole-schedule behavior a separate product decision.
- **Contract differences.** The archived R5 sensitivity uses a separate Scenario ID. RS1 keeps the Scenario ID fixed, issues an independent Run ID, and changes only the bound rate input. The R5 draw is in the first ledger month, treated at month-end for interest; the first month bears zero interest. RS1's Python handoff predates FS2 HTTP. Current Review exposes all three routes. Risk responses publish deficit metrics and nullable project profit. The RV3 test captures the unmodified Pipeline reply to inspect full ledgers behind those points.

## FS2

- **FAIL — ambiguous price scope in the rendered UI.** The selected label is `일반분양 단가` and the table caption repeats it. In percentage mode a +10% input changes the first one-unit row, but the form and results omit the first-row limitation. The 1440 px run recorded the exact label, caption and returned value. Use the label and visible result context to disclose the scope that the owner supports.
- **BLOCKED — standard R5 entry.** Review's ordinary recorded selection supplies an assumed one-row financial template. If the test factory supplies the original R5 request under that route, the React selection guard rejects the R5 Plan Site `gocheok4` against the recorded B1 Site `seoul:OA-22856:1081` with `binding_mismatch`. Keep that identity guard until a supported binding exists. RV3 used a separate test-only create factory to exercise React Risk with the original IDs. The fixture's footprint is unknown, so the browser test exercised staleness by applying the unchanged request through X1 edit and refreshing in Review, then invoking UI Undo.

## I1

- **NOT_TESTED — release E2E.** The browser run covers an offline fixture bound through a test entry, real loopback transport and the built React Risk view at 1440 CSS pixels. It verifies partial coverage, null profit, point timeout presentation, stale suppression and the scope-disclosure defect. Release acceptance remains with I1 and requires the supported real-source entry and release checks.
- Actual project feasibility, signed financing, repayment capacity and PF approval remain unverified. Legal Rule OFF stayed effective.
