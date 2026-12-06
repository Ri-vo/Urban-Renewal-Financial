# RS1 univariate Risk service

[RS1 scope](https://app.notion.com/p/413605450adc81c8ab35fbfa8a834834) ·
[P23 approved policy](https://app.notion.com/p/413605450adc8126a996d03fdfe74d86)

## Reuse and gap

| Current seam | Evidence and decision |
| --- | --- |
| X1 session, commands, A/B | The existing single-pair comparison can be repeated against one baseline. The regression in `tests/test_rs1_risk.py` does this for three prices and verifies the baseline stays intact. The ordinary alternative-session edit increments Plan version and clears the screening attachment. Session creation also takes a case or selected source, with no exact-current-run fork operation. |
| X1 comparison | Reuse `comparison.compare` for each point, including its accounting/horizon gate and partial-profit suppression. Risk additionally fixes Plan identity/version and the complete source/request context and checks the exact changed path. |
| DEV1 and DEV5 | Reuse the existing `Pipeline`/DEV1 execution, semantic input safety, monthly ledger and maximum deficit. The first shortage is the first ledger month with `cash_deficit > 0` after validating the deficit series. |
| Review API, P5/P6 | Existing route, session envelope, A/B and Brief schemas stay intact. RS1 exposes a Python service on the same `SessionStore`, so no new HTTP route or service process is required for this checkpoint. |

## FS2 / RV3 consumption

```python
baseline = store.risk_baseline(session_id)
group = store.run_risk(
    baseline, "price-study-1", "sale_price", [9, 10, 11],
    goal={"metric": "project_profit", "target": 0},
    row_id="S60-2F",  # optional, sale_price only (#299)
)
group = store.get_risk(baseline, "price-study-1")
```

Call with the baseline reference returned for the active session and keep the complete reference with the operation. It includes session and event, Run ID, X1 result binding (Site, Plan, scenario/model/contract versions and hashes), B1 snapshot/mapping, and X1 comparison basis (date, accounting, coverage, currency and periods). A deleted session is unavailable. Any new session event (including edit, Undo, recalculation or job transition) invalidates prior groups and removes their values from the store. A reference to a previous event fails with `risk_baseline_changed` (409), including when the operation finishes after the event. For display, re-read the group using the active baseline and correlate both the reference and operation ID before accepting a response.

| Axis | Exact replacement | Unit |
| --- | --- | --- |
| `sale_price` | Integer `scenario.price_rows[i].price_krw` of the target row: the row named by the optional `row_id`, or the first row when omitted | KRW per unit |
| `construction_cost` | DEV1/C1 decimal text or integer `scenario.construction_rate_krw_m2`; when the baseline is priced by an explicit total, integer `p33_construction_total.value` instead (same input as P33 and Fixed Stress; the rate stays null and the changed total is marked `assumed`) | KRW/m², or KRW for the total |
| `interest_rate` | Integer `finance.loan.annual_rate_bps.value` | bp per year |

**Sale-price target row (#299).** A `sale_price` request may name one `row_id`; without it the first row stays the target, as before. Only that row's price changes; every other row, including other floors of the same type, is unchanged, and the scenario-only evidence note of a named row states its row, type and floor (without `row_id` the earlier first-row note is unchanged byte for byte). A named row that is absent, duplicated or has no positive integer unit count makes each point `not_calculable` with `risk_target_row_unavailable` and no run or metrics; a target row without a price keeps the existing `invalid_or_missing_point_input`. `row_id` with another axis is `invalid_risk_request`. The group echoes the requested `row_id` (null when omitted) and the resolved `target_row` (`row_id`, `type_id`, `floor`, `units`; null for other axes or an unresolved row). The target row is a property of the operation, not of the baseline: the baseline reference and `comparison_basis` stay request-derived and shared with P33 and Fixed Stress, and `comparison_basis` is the A/B gate, so it does not carry the row. Groups run on different rows are told apart by `row_id`/`target_row` and by the operation fingerprint.

Each group varies one axis. The values list is the explicit set of analysis conditions and the result preserves its order. Point values are absolute. The baseline value and unit accompany each point where known. The existing scenario supplies provenance and account definitions, and the tested values are hypothetical (`scenario_only`). A zero-change point has an independent Run ID and preserves the input hash. Its metrics match the baseline.

The group is `calculating` with null points or `finished` with ordered points. Each point has its Run ID, requested value, original value if available, unit, state and reason. A calculated point carries its Run context, `monthly_deficits`, and `metrics`. Profit and maximum deficit contain baseline, alternative, alternative-minus-baseline delta and reason. A calculated first shortage has baseline/alternative months. Each month is null when there is no shortage, and also when that side has no monthly series. `first_shortfall_status` (`shortfall`, `no_shortfall` or `not_calculated` for each side) tells these cases apart (#354). Failed, blocked and duplicate points have null metrics and monthly deficits. Profit is suppressed for partial coverage. A Run blocked only by missing inputs is accepted as a baseline when it carries `scoped_metrics` (since aa2821f). Its points report the computable `revenue`, `cost_before_finance`, `finance_cost` and `peak_debt_before_repayment`, with `monthly_deficits` `[]` and null maximum deficit and profit with a reason; missing values are never zero. A baseline without `scoped_metrics`, such as one with unsupported inputs or a semantic error in complete inputs, uses `risk_baseline_not_calculable`; the current X1 view carries its existing Finance Safety reason. A standard Recorded selection starts from unconfirmed inputs (a145f6c), so it needs user-entered values before it can serve as a baseline.

The same operation ID and exact request replay the same group for the same baseline, including a pending reply if called concurrently. A different payload using that key conflicts; a named `row_id` is part of that payload, and a request without one keeps its previous fingerprint. Duplicate values within one group are flagged separately. Storage is process-local and uses the existing store command/job limits for groups and points. A reported execution timeout is isolated as a point error. The local synchronous calculator has no new timer or remote-worker cancellation policy.

An optional explicit goal uses `project_profit >= target` or `maximum_cash_deficit <= target`, in integer KRW. A candidate identifies two adjacent tested Run IDs in ascending input order whose target status differs. The service suppresses candidates if any sample is invalid, the target metric is unavailable, or its response is non-monotonic. There is no interpolation, recommendation, two-variable grid, IRR, probability or legal/PF eligibility calculation.

**Transport decisions for FS2.** Browser wiring, HTTP schema if needed, request budgets, preset ranges and timing policies remain decisions for the consuming implementation. The in-process methods above are the RS1 handoff. RV3 can reconstruct the exact perturbations from the fixture and compare the output independently. The current checks are service regressions using synthetic fixtures.

## Reproduction

```sh
python -m pytest tests/test_rs1_risk.py tests/test_risk_target_row_299.py services/x1_consumer/test_comparison.py services/x1_consumer/test_sessions.py -q
python -m tools.verify core
```

Use the repository's LF checkout for byte-pinned tests on Windows.

| Source fixture | Repository SHA-256 |
| --- | --- |
| `urban-renewal-data/fixtures/dev1/synthetic_financed.json` | `5f13931df4fc444981862102ac2314b0085c570fe98b19bfe9b02df69be18756` |
| `services/screening_adapter/fixtures/synthetic.json` | `dfa40eb3c10b8149302ea97ac39ad576707797ec870477c7fb8728ba56706658` |
