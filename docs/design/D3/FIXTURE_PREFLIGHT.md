# D3 observer fixture preflight

Task: https://app.notion.com/p/0b1974d21a6d821e8b1601553ee449cf

Provider baseline inspected: `43762ea90609210903120cf08ef99c423368760c`.
Sources: `services/review_ui/API_CONTRACT.md`, `services/x1_consumer/RISK_HANDOFF.md`,
`urban-renewal-data/fixtures/dev1/synthetic_financed.json`, and the existing
`tests/test_fs2_risk_http.py` / `tests/test_rs1_risk.py` expectations.

Run `python docs/design/D3/http_fixtures.py` from the repository root with
requirements-dev installed. Five tests start the actual Review Handler on an
ephemeral loopback port, create synthetic sessions, use HTTP commands and Risk
routes, and delete only their own created sessions. No production endpoint,
external source, credentials or participant data is used. The existing scenario
and observation files remain unchanged.

This sheet is **observer-only**. Do not give the expected answers to a participant.
The numbers are intentionally tiny **KRW**, not millions/billions of KRW, and are
not real project economics. Keep units and assumed-source labels visible.

| D3 task / state | Exact controlled input | Checked expected display meaning |
| --- | --- | --- |
| T4, +1 percentage point | `interest_rate`: 1200 → 1300 annual basis points, same synthetic baseline | 12% → 13%; project profit stays 562 KRW, maximum deficit 0 KRW, first shortage month null. Monthly whole-KRW rounding can mask a small rate change; do not score unchanged output as user error. |
| T4, separate visible control | `interest_rate`: 1200 → 2400 bps | 12% → 24%, a **12 percentage point** control, not the +1 point task. Profit 562 → 557 KRW, delta −5; maximum deficit remains 0, first shortage month null. Never silently substitute this for the +1 point task. |
| T4, profit vs liquidity | `construction_cost`: absolute `0.030` KRW/m² | Profit 272 KRW and maximum cash deficit 118 KRW coexist; first shortage 2026-11. Positive profit does not mean funds are sufficient in every month. |
| T5, partial cost coverage | Edit `budget.coverage=partial`, reattach screening to the new Plan version, calculate; Risk `sale_price=0` | Baseline/alternative/delta total profit all null, reason `partial_coverage`; modelled maximum deficit 808 KRW remains independently available. No zero-filled total profit or boundary candidate. |
| T6, edit then Undo | Calculate, capture Risk reference, edit the same request, then Undo | Result is null after each command. Old Risk lookup returns 409 `risk_baseline_changed` after both. Restoring inputs does not restore a current Run. |
| P23-S, missing/zero/duplicate | `interest_rate`: `[null,0,0]` | Missing point has null metrics; explicit 0 bps is valid (profit 567 KRW); duplicate point has null metrics and `duplicate_point`. Do not interpolate a failed/missing point as zero. |

The 562/557/567 rate expectations also follow the fixture's hand-checkable
1000 revenue − 430 nonfinance costs − 3 fees − monthly interest. Opening-debt
interest is rounded per month: 300 and 200 KRW balances give 3+2 at 12%/13%,
6+4 at 24%, and 0+0 at 0%. Other expected values retain the existing RS1/FS2
regression provenance. This is bounded fixture preparation, not independent
real-project model validation.

## Before and during a participant session

Pin the actual UI artifact commit/variant, provider commit and starting state.
Confirm the displayed inputs, units, source mode and current Run agree with the
controlled fixture before timing. The HTTP preflight does **not** confirm that a
browser renders the expected state or that a user understands it. If UI state
cannot be established, record `not_run` or `unjudgeable_artifact_defect`, with
the reason; do not replace it with a software-test success.

Use the existing neutral T4 prompt asking what changed and what stayed the same.
Ask why without suggesting that either profit or shortage must change. Record
help explicitly; unknown assistance is excluded from unaided rates. Store real
observations only in the redacted CSV after actual sessions.

T7 judgment/note/Brief interaction still needs its actual UI and participant
observation. This preflight does not exercise that browser flow. P24 actual 3D
observation remains deferred. Participant recruitment, facilitator/recorder,
schedule and consent remain unresolved; participant count and observations are
still zero and success rate remains null.
