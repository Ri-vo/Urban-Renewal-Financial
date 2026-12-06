# R5 — Gocheok4 public-source input validation

Task: https://app.notion.com/p/40ffdcc06fc781f1adfbeaa34cb89a6b

## Owned diff and gates (recorded before implementation)

Base: main `96abf17` (X1/B2 merged). This PR owns only
`experiments/r5-input-validation/` and `.github/workflows/r5.yml`.
Reuse the unchanged C1 `c1-proposal-1`, DEV1 `dev1-financial-1.0` /
`dev1-monthly-1.0`, R3 closure snapshots and existing financial/quantity tests.
No collectors, shared schemas, engines, legal rules or UI are changed.

Direct gate: official S01 PDF price/payment reconciliation; source/schema hashes;
field crosswalk; one newly constructed partial hybrid DEV1 scenario and a 5%→7%
rate comparison; schema/runtime validation; unknown/stale/invalid join rejection;
independent integer cash/debt/receipt/interest checks and CI. Real API collection
is excluded from CI. Code merge does not activate real underwriting outputs.

Deferred owners: X1 consumer provenance adoption; DEV2/DEV3 UI/Brief copy and
null presentation; V1 independent financial review; I1 browser negative paths.
Their completion, G1 full parcel boundaries and confidential PF contracts are
not R5 completion or this technical PR's merge prerequisites.

## Compatibility decision

**S01 initial general-sale price rows and advertised payment structure are
eligible for a partial derived hybrid scenario. Actual whole-project economics,
signed financing terms and repayment capacity remain not calculable.**

The official contractor-hosted 2025-05-08 notice was downloaded on 2026-11-05.
Raw PDF SHA-256: `69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6`.
PDF p6 was rendered and visually inspected; its 33 price rows, land+building
consideration, all deposit/installment/balance columns and six installment dates
were machine reconciled with the DEV1 dataset. C1's separate transcription
matches that dataset's type/units/price multiset. Two transcriptions of the same
document are not independent sources. The p5 area table was not independently
reverified; product areas are therefore null in the R5 request and unused.

This is a historical initial-notice scenario, not a reconstruction of current
contracts after subsequent approvals/sales changes. Reported 983 total units,
259 member/reserved and 148 rental units are not multiplied by general-sale
prices. No parcel, GFA, legal BCR/FAR or market-price inference is made.

| Source path / date / scope | Model path | Classification and decision |
| --- | --- | --- |
| `gocheok4_dataset.json: $.prices[0..32]`; S01 p6, 2025-05-08, 576 general-sale units | `$.scenario.price_rows` | Observed units and KRW/unit prices, verified against PDF; 33 rows sum to **584,993,500,000 KRW**. C1 computes Derived nominal consideration, not receipts or entire-project revenue. |
| `$.payment_rules`; same document/date | `$.scenario.receipt_weights` | Observed 10/60/30 structure and installment dates; Derived modeled calendar under explicit 100% sale/collection and date assumptions. |
| R3 `r3_alpha_handoff.json: $.field_examples.site.*` | Context only | Observed statistics-row identity/source date; geometry, official site area and project financial fields remain Unknown. OA June 2026 statistics do not update May 2025 prices. |
| R3 `$.field_examples.market.*`; 11530/202606, 302 fetched/296 eligible/6 cancelled | No financial assignment | Derived district-month transaction aggregate; **Invalid join** to new-sale price, land acquisition cost or project receipts. Original 10,000-KRW transaction units are already normalized to KRW; never multiply them again. |
| R3 `$.field_examples.parcel.*`, `building.*`, `unavailable.*` | No legal/construction assignment | Observed/Derived bounded samples or Unknown; 3/9 lookup success, dong-building first page and zones are not full project membership, legal capacity or billable construction area. |
| `refinancing_guidelines_202509.json: $.construction_cost` | Context only | Recorded tender statement 317,569 million KRW = 317,569,000,000 KRW, VAT excluded; R5 did not reverify the original HWP. Not used as observed cost. |
| `financing_notice.json`, `refinancing_guidelines_202509.json: $.reported_project_pf`, `$.tender_requirements`; September 2025 | No assignment to loan/balances | Recorded tender request/history; **Invalid join** to signed limit/rate/fees, starting/current debt or repayment terms. 220bn requested facility and approx. 170.2bn booked history are neither cash nor same-date opening debt. |
| `assumptions.json`; explicit hypothetical horizon | Construction basis/rate, all budget extras, finance terms/schedule | Assumed only. Zeros exclude categories from this partial scenario; actual unknowns are not asserted to be zero. |
| Actual receipts, complete costs, actual balances/terms/taxes/rights | No actual-project result | Unknown/null + reason. Full project profit, confirmed finance and verified repayment capacity remain null. |

`reports/crosswalk.json` preserves each actual R3 field's full source evidence,
reference/retrieval date, unit, original response/saved hashes and limitations;
each price row's actual JSON paths; the actual B1 field-schema validation;
transformation rules, decision and source snapshot hashes. `source_lock.json`
pins upstream text snapshots and schemas (LF-normalized SHA-256); PDF hash is raw
bytes. Original response hashes remain raw and are not replaced by text hashes.
R3 closure evidence, not its historical authentication failures, is authoritative
for the completed bounded R3 scope. No R3 collector is rerun.

## Offline C1 input and source lock

The active notice fixture is `tools/c1_validation/fixtures/gocheok_notice.json`
and the active quantity engine is `domain/quantity/c1_engine.py`. The source
lock retains its original C1 path identifiers and LF-normalized digests. R5
verifies those historical files from local Git commit
`0442c66851233c1e8ffe16c9a95d77825525616d` and checks the active copies against
the same hashes. The pinned commit must be available for offline replay.

The active C1 engine has since changed (80803a3, a00da06). Its current digest is
pinned separately in `active_runtime_lock.json`; `source_lock.json` is unchanged.
`reports/` remains the original 2026-11-05 evidence and is never rewritten.
`validate.py` now writes to `reports_active_runtime/` by default, the edition
replayed with the active engine. `tests/test_r5.py` checks that this edition
equals `reports/` except for `quantity.values.member_units` and
`quantity.values.rental_units` in the three result reports (259 and 148, the
Gocheok 4 dataset split) and the `active_runtime` record in `validation.json` (#354).

## One new representative scenario

Horizon: May 2025–August 2028 (40 months). This R5 request is newly constructed
for **DEV1 1.0**, not a relabeling of the old five-case ledger experiment or a
synthetic DEV1 benchmark.

- Assume all 576 units retain initial notice prices and pay in full. Both
  deposits are paid in June 2025; six 10% installments retain the published
  months November 2025, May/October 2026, March/August 2027, January 2028.
  The final 30% is assumed in August 2028. Actual contracts, collections and
  bank business-day adjustments remain unknown. Second deposit within the
  contract month is compatible with the notice's “within one month” rule.
- Separating the fixed first deposit (5,760,000,000 KRW) into June and the second
  (52,739,350,000 KRW) into July requires a repeating ratio to total revenue.
  C1 accepts at most eight fractional places. The exact split is **rejected**,
  with error saved in `deposit_split_rejection.json`; it is not silently rounded
  and presented as observed cash. The selected same-month assumption gives an
  exact 0.1 weight. A future exact cross-month amount contract is X1/DEV1 work,
  not required for R5's representative case.
- Assume 100,000 m² construction basis × 3,000,000 KRW/m² = **300bn KRW**,
  paid **7.5bn KRW every month**, 40 months. This is an arbitrary explicit cost
  scenario, not an observed Gocheok area, actual contract sum, measured GFA or
  a replacement for the tender's 317.569bn figure. C1's explicit basis is used;
  neither supply area nor GFA is automatically substituted.
- Assume opening cash/debt zero, a 30bn KRW fixed draw at first month-end and
  30bn repayment at final month-end, non-revolving limit 30bn, no equity flows,
  fees or distributions. Monthly interest = opening debt × annual bps /120000,
  rounded half-up to won. Sensitivity changes only 500→700 annual bps.
- Other revenue/cost categories and commercial area are explicitly excluded
  at Assumed zero. Actual costs/revenue remain Unknown. Coverage is `partial`.
  General-sale `vat_basis=included` means retain the full published consideration
  without adding VAT; it does not certify a tax assessment or tax decomposition.
  Hypothetical construction is VAT excluded; VAT/taxes are excluded, not estimated.
  Tender total cost and construction cost are never added or subtracted to
  invent an “other cost” balancing amount.

| Scenario-only result (KRW) | 5% baseline | 7% sensitivity |
| --- | ---: | ---: |
| Modeled general-sale collections | 584,993,500,000 | 584,993,500,000 |
| Hypothetical construction payments | 300,000,000,000 | 300,000,000,000 |
| Interest | 4,875,000,000 | 6,825,000,000 |
| Peak modeled debt | 30,000,000,000 | 30,000,000,000 |
| Closing modeled debt | 0 | 0 |
| Maximum modeled month-end cash deficit | 0 | 0 |
| Closing cash in partial account | 280,118,500,000 | 278,168,500,000 |
| Actual entire-project profit / financing / repayment capacity | Unknown | Unknown |

Interest rises **1,950,000,000 KRW**. Fixed draws/repayments are held constant;
there is no automatic borrowing optimizer. Zero deficit and terminal debt in
this assumed account do not certify actual repayment capacity, restricted cash,
intramonth liquidity, lending eligibility, covenants or distributable profit.
The large partial residual is **not actual profit** and is not an investor return.
DEV1 `project_profit=null`, `actual_project_verified=false`, and C1
`legal_status=needs_expert` remain effective. No IRR is computed.

Both scenarios have 40 zero cash residuals and 40 zero debt residuals. Independent
integer expectations verify every month's receipts, 7.5bn payments, interest,
draw, repayment and closing cash/debt. Aggregate baseline cash identity:
`0 + 584993500000 - 300000000000 - 4875000000 + 30000000000 - 30000000000 = 280118500000`.
Missing opening debt produces `blocked_missing_inputs`, with no periods/economics;
changing terms against the saved binding produces `stale`. Unit, duplicate-price,
missing fees/cost/commercial and cross-scope join negative paths are tested.

## Reproduction and evidence

From repository root, Python 3.12:

```sh
python -m pip install -r urban-renewal-data/requirements-dev1.txt
python -m unittest discover -s experiments/r5-input-validation/tests -v
python experiments/r5-input-validation/validate.py --output tmp/r5-replay
python urban-renewal-data/scripts/run_dev1.py experiments/r5-input-validation/reports/baseline_input.json --expected experiments/r5-input-validation/reports/baseline_binding.json --output tmp/r5-direct-result.json
```

The offline replay makes **zero public-data API calls**. It checks snapshot locks,
actual B1 field schema, DEV1 input/output schema, actual C1/DEV1 runtime and writes
input/binding/result JSON, monthly CSV, crosswalk, missing/stale/rejection evidence
and comparison. CI compares every generated artifact with the saved
`reports_active_runtime/` edition and fails if `reports/` was modified.
Dependency installation uses the package registry; no live data is acquired.

Optional independent official-document check (not routine CI): download the S01
URL recorded in `reports/official_pdf_check.json`, install `pypdf` as needed, then:

```sh
python experiments/r5-input-validation/validate.py --pdf /path/to/S01.pdf --output tmp/r5-with-pdf
```

R5 did this source check plus a rendered p6 visual check. PDF version/hash changes
fail closed. The original PDF is not committed; public access does not imply
unrestricted redistribution/commercial rights. Existing R3 raw snapshots and
license/production limitations are preserved. There are no API keys or external
authenticated calls in this validation.

## Handoffs and bounded closure

| Owner | Concrete delivered evidence / next action |
| --- | --- |
| X1 | Consume `crosswalk.json`, source locks, DEV1 request/binding and Unknown/Blocked/Stale distinctions. Do not promote tender history to observed loan terms. If supporting distinct-month fixed deposits, design an exact amount schedule/versioned contract rather than rounding an observed value. |
| DEV2 | Use the baseline JSON only as `scenario_only` with visible scope/assumptions/date; keep real project profit/repayment unknown. Missing source values stay null with reason; do not show zero or legal pass. |
| DEV3 | Brief copy: “Initial-notice general-sale consideration with hypothetical cost/funding; not actual project profit or confirmed PF repayment.” Show source vs assumption and sensitivity, not an investment recommendation. |
| V1 | Independent tabulated expectations, 40-month CSVs, exact money identity, fixed-draw 500/700bps inputs and rejection cases are delivered for independent financial review. Developer arithmetic checks do not claim V1 signoff. |
| I1 | Exercise missing opening debt → no result, stale terms → no current result, incompatible market/tender mapping → validation error, and partial-scenario labeling in browser E2E. R5 does not claim those UI checks have run. |

Needed only for actual-project analysis: same-date balances, actual contracts/
receipts and cost/payment ledgers, complete tax/rights/revenue scope and signed
financing terms. They are **activation/actual-project analysis blockers**, not
R5's representative-case or unrelated technical merge blockers. Stop here:
one representative scenario, one rate comparison and the compatibility decision
are reproducible. No nationwide collection, additional case, 202-parcel boundary,
confidential PF contract or downstream UI integration is required for this closure.
