# DEV2 / DEV3 actual browser acceptance — 2026-11-06 KST

Historical legacy evidence. For current validation, use the [React build and startup instructions](README.md) and [Chrome replay](README.md#validation).

Chrome extension controlled the real page http://127.0.0.1:8767/ on the user's computer.
The user launched the server from normal CMD. Earlier tool-launched server cross-process
access failed with Windows socket10013; this was not resolved by changing network security.

Verified against actual UI events and visible DOM/screenshot:

1. Select synthetic fixture; provenance, Unknown fields, needs_expert/active0 visible.
2. Calculate baseline: revenue1350, profit562, final cash192, three monthly rows.
3. Price10→9 and apply: old finance/comparison hidden; recalculate gives revenue1250,
   profit462, final cash92, total delta-100 and monthly cash deltas-10/-40/-100.
4. Set manual hold and Korean note; reload same tab preserves price9/hold/note.
   Old result numbers absent. Explicit reconstruct+recalculate returns current results.
5. Input Undo restores price10 and hides old result before recalculation.
6. Auth-error fixture shows unknown count, not0. Explicit recorded fallback preserves
   original auth_error and observed Gocheok Site dates/scope and Unknown geometry.
7. Empty fixture shows legitimate0 rows; stale fixture labels stale.
8. Missing legal-area fixture remains needs_expert, active real rules0, separate synthetic
   finance calculation. It is not a real-site legal/financial validation.
9. Mobile viewport override390x844 produced content/client width375/375, one-column cards,
   readable controls and no whole-page horizontal overflow. Override was reset.
10. Actual browser exposed duplicate-change note Undo failure. Fixed by recording a note
    snapshot on first changed input in a focus edit, not again on change/blur. Retested:
    edited note→Undo returns previous note while preserving hold. Regression delivers a
    repeated change event before Undo to reproduce the browser boundary.

Actual screenshots were visually inspected in the task conversation (mobile/source and desktop
A/B table). No screenshot binary is committed in this report. Final comparison tab kept open.

## Historical legacy reproduction

Use a checkout of [`e16025db70262aebf159c99cf1492fa7985ece86`](https://github.com/Ri-vo/Urban-Renewal-Financial/tree/e16025db70262aebf159c99cf1492fa7985ece86) and its [legacy startup and test instructions](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/e16025db70262aebf159c99cf1492fa7985ece86/services/review_ui/README.md).
Use LF line endings on Windows so the screening source passes its byte-for-byte check.
Run `python -m services.review_ui.server --port 8767` from that checkout, open the URL above,
and select, apply and recalculate explicitly.

DEV3 acceptance: functional versioned A/B+Brief/manual review/tab recovery consumer verified.
Its API handoff is the same page's X1 session/compare operations; no new shared contract.
This is not D1/D2/D4 design completion, whole-product I1 E2E, release or deployment.

DEV2 remains in progress: recorded-source inspector is separate from the financial fixture
selector. Full Atlas candidate→explicit source/assumption mapping→Plan/Finance UI adoption
is not proven by this inspector or synthetic flow. No automatic recorded financial mapping,
verified official polygon or live-source acquisition is claimed.
