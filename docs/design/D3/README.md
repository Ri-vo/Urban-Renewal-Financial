# D3 — Ready-to-run UX observation packet v0.2

Current fixture preparation: [observer-only HTTP preflight](FIXTURE_PREFLIGHT.md)
and `python docs/design/D3/http_fixtures.py` add five real offline-HTTP checks.
The tiny-KRW fixture's +1 percentage point rate change can leave displayed
profit unchanged due to monthly rounding; do not require a visible delta from
the participant. The separate +12 point control is explicitly labelled.
These are fixture checks, with zero participant observations.

Task: https://app.notion.com/p/0b1974d21a6d821e8b1601553ee449cf

Uses the existing D3 plan and 김시현 review criteria; does not replace observed outcomes with software assertions. scenarios.json contains 18 cases: T1–T8, P16 F1–F5, D7 resume/storage, D8 Cross-Site distinction, P23 independent Risk interpretation, and two deferred P24 cases. **Participant count=0; observed outcomes=0; success rate/time/misconception frequency=null.** observations.csv intentionally contains only a header.

## Facilitation

Prioritize T3/T5/T6, then T4/T7, while preserving T1/T2 in the full plan. A short session may allocate tasks across participants; explicitly record omitted cases. Use paired normal/limited controls and counterbalance their order. Expected criteria are observer-only; do not show or read them before asking the neutral prompt. Ask “What does this mean?” and “What would you do next?” without naming the correct button.

Business-development practitioners are preferred; if proxies are used, record that category. Sample size/recruitment, facilitator/recorder and schedule remain team decisions. No invented participant or approval. Use anonymous IDs, no personal business material, no recording without consent. Only redacted quotes belong in Git. This packet does not contact or recruit people.

Start timing after the prompt ends; stop after both action and explanation. Record technical interruption/help separately. Outcomes: success (correct meaning and action unaided), partial (one correct), failure (unsafe misunderstanding/wrong action), not_run, unjudgeable_artifact_defect. A hint-assisted completion is not unaided success. Keep numerator and valid-observation denominator alongside any rate; no rate when denominator=0. No population generalization from convenience samples.

## Fixture readiness / limits

T1/T2/T3/T5/T6/T8 have synthetic D4 controls; T4/T7 need existing actual Review/Finance/Brief plus controlled scenarios. D6 provides P16 examples; D7/D8 provide standalone visual candidates. The latter simulate return boundaries and do not prove production routing. Pin exact PR commit/artifact and starting state per observation. Confirm the 1%p interest example against a real valid fixture before asking; never imply its shortage month must change.

P24 remains design-only / not implemented and explicitly deferred until D5/FM3/DEV9. P23 is extended interpretation work; its absence must not silently become a new Alpha Must. Current D3 deadline remains 2026-11-13.

## Agent review findings, not user observations

1. D4 previous Inspector/summary stayed visible for failed/empty/loading queries → actual v0.5 patch in D4; 7 DOM-model checks.
2. D4 had null but no explicit zero fixture → fourth 0㎡ fixture, no legal conclusion.
3. Production API has no independently verified out_of_coverage/rights_denied status → limit that state to synthetic demonstration.
4. D6/D7/D8 static-render review improved heading wrapping and closed dialog visibility. These are author QA findings, not participant misunderstandings.

High-impact misunderstandings (legal/PF permission, old result reuse, missing-as-zero) take priority even if rare; action discoverability follows, then reading friction. Route UI fixes to each design owner, calculation/data defects to producer/validator. For every change retain evidence, affected version, rationale and retest criterion.

## Handoff and remaining gate

D4/D6/D7/D8 use the scenario IDs; D12/FS2 owns Risk UI, D14/FS3 owns Brief/Run, D5 receives the deferred 3D questions. D4-B/I1 receives the PR/artifact reference. Actual participant sessions, redacted observations, issue review and retest remain undone. This packet is preparation complete, **D3 Done=false**.

## v0.3 aggregation correction

The original preparation tool counted not_run rows as observations, mixed artifact versions, admitted helped partial/failure outcomes to the unaided denominator, and allowed duplicate participant/task rows. Those are fixed in schema_version=2. Groups are isolated by artifact_commit/task_id/round_id; default round is initial. Repeated participant within one group is rejected; retests use a separate round, not a larger success denominator. All helped success/partial/failure outcomes are excluded from the unaided denominator and retained in assisted_outcomes. not_run remains recorded but is not observed. Unjudgeable attempted tasks are reported separately from valid outcomes. Negative/nonfinite durations and measured times on not_run are rejected. Top-level success_rate stays null; no pooled cross-version rate is produced.

Reproduce: python docs/design/D3/verify.py (13 tests, all synthetic); python docs/design/D3/summarize.py docs/design/D3/observations.csv. The real observation CSV is still header-only and aggregate.json still has zero observations and null rate. No participant evidence was added.


## v0.4 explicit assistance evidence

Schema version 3 no longer treats blank/missing/unknown help_given as proof of unaided completion. Unknown assistance is retained as help_unknown and unknown_help_outcomes, excluded from the unaided denominator. Record none/no/false/0 explicitly only when no assistance was observed; otherwise record the actual help. Malformed extra CSV columns are rejected. Scalar zero is preserved so a numeric zero duration cannot bypass not_run validation.

Reproduce with the existing verify.py and summarize.py commands: 19 synthetic tests pass. The header-only real CSV still has zero observations and null success rate. This preparation artifact is eligible for source archival after its own code gates; final participant observation and D3 Done remain separate.
