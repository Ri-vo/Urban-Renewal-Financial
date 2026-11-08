# DEV4-B: minimal claim/status display

Historical legacy evidence. For current validation, use the [React build and startup instructions](README.md) and [Chrome replay](README.md#validation).

Task: https://app.notion.com/p/411fdcc06fc781839b7ced0cb553c2b1
Base main 55e6de31837d5bfa49e0727e763827466e030aca.
Only existing app.js/state.js and their existing tests plus this handoff changed.
No new screen, calculation, legal logic, backend or shared CI.

Exact service dependencies tested:
- DEV4-A PR30 bae3d2790f5d5c9cddfa049c52e622ace9df4702, x1-claim-boundary-1.
- DEV5 PR32 65b30f274f6baa296319a7f8eaa1d6f51408586e, x1-finance-safety-1 and x1-finance-input-1.

Display existing source and Brief sections: seven independent state/reason/date/
scope/next-action rows plus complete original source metadata in disclosure.
Unknown source/edition is not legal failure; no current investment-opportunity
claim. Legal OFF/null remains separate from explicit-assumption scenario.
No Data, actual zero, scenario-only, unsupported structures, and unassessed model
semantics are separate. Final DEV5 guards unclassified/refundable and finance-inclusive
inputs at X1, while raw DEV1 remains unchanged. Explicit declarations do not establish
actual financial truth. Ledger warnings do not imply covenant/distribution eligibility.
Missing/mismatched service versions show contract-not-connected, not invented facts.
Mismatched claim snapshot/version hides finance, comparison AND Brief numbers.
Null remains uncalculated rather than zero; no IRR is added.

## Historical legacy reproduction

Run these regression commands from the repository root at [`95b82ae9e0294a6ca4ab80c6f4f37e7b27ec017d`](https://github.com/Ri-vo/Urban-Renewal-Financial/tree/95b82ae9e0294a6ca4ab80c6f4f37e7b27ec017d).
Use LF line endings on Windows so the screening source passes its byte-for-byte check.
The test counts are from the recorded legacy verification.

`node --test services/review_ui/state.test.cjs` (8 tests)
`python -m unittest discover -s tests -p test_review_ui_flow.py -q` (1 handler flow)
`node --check services/review_ui/app.js`

app_flow uses real app.js handlers and Python SessionStore/B2/C1/DEV1 through stdio
with a tiny DOM double, not a browser. New explicit versioned compatibility fixtures
exercise the 7 axes, model limits, null/zero and stale numeric suppression. Existing
edit/Undo/recalculate/A-B/memo/reload/auth fallback/empty paths remain covered.
Also composed exact A+DEV5 backend sections locally and ran the same handler flow
plus 53 X1 pipeline/session/client/comparison/failure tests successfully.
PR25 source-selection changes are not duplicated: PR25 is still open/draft and the
source-selection path is a separate integration dependency for I1.

Actual Chrome attempt to the composed running loopback server on port8769 returned
ERR_CONNECTION_TIMED_OUT. Local HTTP suite also hits Windows10013. No actual-browser
layout/click/screenshot or I1 E2E pass is claimed. I1 must verify the changed statuses
on the final integrated runtime, including responsive layout and PR25 selection.
I2 remains responsible for rights/security/release. V2 finished during this work;
DEV5 reuses its independent expected values for two corrective guards and keeps
distribution eligibility unsupported. This UI consumes only service support reasons.
