# DEV2 acceptance — 2026-11-06

Historical legacy evidence. For current validation, use the [React build and startup instructions](README.md) and [Chrome replay](README.md#validation).

Scope: selected B1 source identity/evidence through Plan and assumed Finance in the review UI. PR #25; no deployment or real-project approval.

## Actual Chrome on the user's normal CMD server

For historical reproduction, use a checkout of [`91c0f6ec1e83eb1f270219ed64688f564e1872f7`](https://github.com/Ri-vo/Urban-Renewal-Financial/tree/91c0f6ec1e83eb1f270219ed64688f564e1872f7) with the legacy selected-source UI and its handler regressions.
Use LF line endings on Windows so the screening source passes its byte-for-byte check.
Run `python -m services.review_ui.server --port 8767` from that checkout and open `http://127.0.0.1:8767/`.

1. Inspect Recorded, choose Gocheok4, acknowledge assumed inputs, connect. Source and Plan show `seoul:OA-22856:1081`, recording version and field provenance. Observed 983 housing units remain distinct from assumed finance inputs; geometry/PNU/legal area are Unknown, needs_expert and active rules 0 remain visible.
2. Calculate: monthly closing cash 27/169/192. Change sale price 10 to 9, apply and recalculate: closing cash 92, revenue/profit/cash deltas -100, monthly cash deltas -10/-40/-100. These are synthetic assumed-input arithmetic, not verified project finance.
3. Keep hold and Korean note, reload: inputs and note restored; prior results hidden. Reconstruct and recalculate: same selected Site identity and price 9. Input Undo returns price 10 and hides results until recalculated.
4. Inspect auth_error: original failure shown. Explicitly open Recorded fallback, acknowledge and connect: selected Site stays the same; source panel discloses original lookup error and preserved recording provenance. Recalculation succeeds with assumed inputs.
5. Empty and stale source inspection: source-to-plan selection section unavailable. Neither is selectable as a current source.

Screenshots were visually inspected during the browser session; no image binaries are committed. Earlier responsive/UI checks are in BROWSER_QA.md; this record adds the new selected-source route rather than claiming a new mobile run.

## Regression and remaining boundaries

Actual browser testing exposed a brief old-result display while an edit request was pending. The client now immediately invalidates affected finance/comparison/Brief displays before awaiting edit, Undo or calculation responses. The actual app.js/Python-service regression asserts suppression before the response settles.

Local: selected-source tests 5 passed; actual frontend/service handler regression 1 passed; app.js syntax passed. Server HTTP tests and full repository regression run in GitHub Actions; consult the final PR head checks. Local full HTTP suite is not claimed because the tool shell has Windows socket 10013 restrictions.

Source selection re-reads server-owned snapshots and rejects missing acknowledgment, wrong Site, changed snapshot, invalid source state and injected financial fields. Session tests cover stale/late events and revision conflicts. These contract checks are automated, not browser-injected network failure tests.

Live acquisition remains disabled. Recorded means stored observations, not present-day verification. Official boundary, current parcel membership, legal suitability and PF approval remain unverified. DEV2 acceptance does not complete design or product-wide I1/I2.
