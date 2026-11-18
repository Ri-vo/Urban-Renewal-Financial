# DEV1 Financial Contract 1.0

Implementation: `scripts/dev1_model.py`. Wire contract `dev1-financial-1.0`;
calculator `dev1-monthly-1.0`; quantity dependency `c1-proposal-1`.
Runtime validation is normative. This is DEV1's versioned exchange contract for
X1/DEV2 to adopt through their own integration decision; it does not change the
Product Specification or claim cross-module acceptance.

## Authority and scope

Sources read 2026-11-05: [DEV1](https://app.notion.com/p/6d7fdcc06fc783f7862601c83e5fb448),
[Finance/PF](https://app.notion.com/p/6a3fdcc06fc78320b1f5814433602975),
[shared-state specification](https://app.notion.com/p/09efdcc06fc7832c91da0178a1accdc8),
[M3 research handoff](https://app.notion.com/p/381fdcc06fc7838c992d01cbf34ceca3),
and the historical C1 contract at `0442c66851233c1e8ffe16c9a95d77825525616d:experiments/c1-quantity-validation/CONTRACT.md`.

Alpha implements explicit, deterministic scenario budgets and monthly cash/debt
arithmetic for a project account and one loan facility. The existing C1 bridge
and ledger remain compatible and unchanged. No automatic tax, rights valuation,
member contribution, bank borrowing, loan approval, participant waterfall,
probability, IRR or covenant formula is adopted. M3 recommendations are used to
define limitations, not promoted to approved detailed financial rules.

## Input dictionary

The JSON example `fixtures/dev1/synthetic_financed.json` is a complete executable
request. All objects owned by DEV1 require exactly the documented keys except
evidence objects, whose optional reference/note fields are listed below.
`contracts/dev1-v1.schema.json` describes the wire shape; runtime additionally
validates arithmetic, identities, C1 compatibility and cross-field invariants.

| Object | Fields and meaning |
| --- | --- |
| request | contract_version, model_version, plan, scenario, budget, finance |
| plan | Unmodified C1 DevelopmentPlan. Recompute QuantityOutputs through actual C1 calculate; no caller-supplied quantities are trusted. Area m2, decimal strings; quantity/version/price validation remains C1-owned. |
| scenario | Unmodified C1 FinancialScenario; site/plan/version bindings, price_rows, selected commercial/construction unit rates, periods, receipt_weights/payment_weights, opening_cash_krw. Currency KRW. DEV1 requires contiguous actual YYYY-MM months, including year transitions. |
| budget | scope_note; coverage partial/declared_complete; base_evidence; revenues; costs. Declared completeness is a caller assertion about the modeled horizon, not independent validation. |
| base_evidence | Exactly general_sale, commercial, construction metadata: status, source_ref, note, as_of, vat_basis. C1-derived amounts inherit these explicit valuation assumptions plus the quantity/scenario/input hashes. |
| revenues | Exactly member, rental, other streams. General sale and explicitly selected commercial area are already C1 base streams; do not repeat them here. |
| costs | Exactly land_rights, relocation, indirect, tax, contingency, other streams. Construction is already a C1 base stream. Financing interest/fees must appear only in finance. |
| stream | economic_total, cash_total (separate evidence amounts), weights, basis_note, vat_basis. Null stream blocks calculation. Economic amount can differ from cash total only under a caller's documented reconciliation. |
| finance | opening_cash, opening_debt evidence; opening_balance_date; loan; schedule. Both opening balances are at the first day of the first model month. The mirrored C1 opening cash must agree. |
| loan | facility_id, borrower_id, purpose, limit evidence (KRW), annual_rate_bps evidence (bps_per_year), available_from, maturity (YYYY-MM), revolving (boolean), interest_mode, terms_note. Even a zero-debt scenario supplies explicit zero limit/rate/flows. |
| finance.schedule[] | month plus equity_injection, debt_draw, principal_repayment, fees_paid, equity_distribution, interest_paid. Explicit evidence amounts; no omitted fees default. Exactly one row per scenario month. |

Evidence: `value` nonnegative JSON integer or null; `unit` KRW or bps_per_year;
`status` observed/derived/assumed/unknown; `as_of` valid YYYY-MM-DD; `source_ref`
required for observed/derived and `note` for assumed. Unknown requires null.
Known status plus null still blocks calculation. A missing item is Unknown, not
zero. Source document dates may differ; opening balance effective date is
separately constrained. Scope, exclusions and source interpretation belong in
basis_note/scope_note/terms_note, with versioned source references.

Amounts are integer won. Weights are finite, nonnegative decimal **strings**,
at most 32 characters each, with exact sum 1 and length equal to the horizon.
Cumulative half-up rounding conserves each stream's total and never creates a
negative residual. All categories, including explicitly inapplicable zero
categories, require evidence. `vat_basis` is included/excluded/not_applicable;
the engine never computes VAT or automatically combines a tax rate with a
tax-inclusive price. The caller must reconcile and prevent double counting.

## Financial definitions and ordering

The base general-sale amount is sum(units × price). Commercial amount uses the
explicit C1 commercial area × explicit rate. Construction uses the explicitly
selected C1 construction basis × rate, not inferred supply/contract area. Base
economic and cash totals are equal **scenario assumptions**, scheduled using C1
weights, not observed recognition/collection ledgers. Other streams can supply
distinct economic and cash totals. This allows partial collection schedules and
explicit noncash rights adjustments without treating them as cash receipts.

For each month:

```
project_cf   = project receipts - project payments
financing_cf = draws - principal repayment - interest paid - fees paid
equity_cf    = equity injection - equity distribution
investor_cf  = -equity_cf                 # aggregate equity account only
closing_cash = opening_cash + project_cf + financing_cf + equity_cf
closing_debt = opening_debt + draws - principal repayment
cash_deficit = max(0, -closing_cash)
```

`opening_balance_rate`: interest = opening debt × annual bps / 120000, half-up
to one won, paid that month. Draws/repayments occur at month-end and do not alter
that month's opening-balance interest. Each interest_paid input must be null in
this mode because it is derived; this specific null is not an unknown amount.
`explicit_schedule`: all interest_paid amounts are supplied as evidence. Loan
rate is still explicit metadata. No accrual/capitalization or penalty inferred.

Draws are allowed in the inclusive availability/maturity month range. Capacity
is tested before repayment: opening principal + draw <= limit. Non-revolving
loans also cap opening debt + cumulative modeled draws at limit; this assumes no
unmodeled pre-horizon capacity usage. Caller must select a conservative limit or
extend the horizon if prior repaid draws consumed a non-revolving facility.
Repayment cannot exceed available principal. Outstanding debt at/after maturity
is flagged `maturity_unpaid`; it is not automatically refinanced. Closing debt
beyond the horizon remains `terminal_debt_unpaid`. Negative cash is carried and
reported; `financing_sufficient` concerns modeled month-end cash only. It does
not certify distributions, debt service, intramonth liquidity or facility terms.

Economics reports revenue, cost_before_finance, finance_cost, scoped margins
before/after finance. Debt proceeds/repayments and equity flows never enter
profit. `project_profit` is null for partial coverage; otherwise it is the
caller-declared modeled-horizon budget margin after finance. It is not a lifetime
project valuation, accounting profit or realized income. Pre-horizon costs are
excluded unless explicitly included in the economic budget. Opening debt alone
does not reconstruct historical costs. No investor return is inferred from it.

Refundable rental deposits, financial guarantees, participant-specific rights,
tax treatment, reserve restrictions and multiple borrower/tranche structures are
unsupported. Do not put a refundable deposit in rental income; extend the
versioned liability contract through X1 before representing that case.

## Output and errors

All successful returns carry binding, currency, period_unit, actual_project_verified=false,
product_contract_approved=false and limitations. Results are immutable snapshots
with input_snapshot, recomputed quantity and per-line totals, allocations and
provenance. Serialize C1 Decimal quantities as decimal strings (`run_dev1.py`).

| Status | Meaning and payload |
| --- | --- |
| calculated | economics, periods, closing_cash/debt, maximum_cash_deficit, financing_sufficient, terminal_debt_unpaid. Each period carries all flows, balances, interest provenance and maturity flag. No implication of actual feasibility. |
| blocked_missing_inputs | missing_inputs paths; economics=null, periods=null. Known line values and original Unknowns remain available for inspection; no partial totals are invented. |
| stale | binding mismatch; economics=null, periods=null, reason=binding_mismatch. Do not display as a current result. |
| ContractError / C1 ContractError (ValueError) | Invalid units/dates/values/fields/conservation, incompatible model or internally inconsistent C1 identity. Adapter must map to validation error, never successful zero results. |

Binding contains contract/model/quantity-model versions, site_id, plan_id,
plan_version, source_version, scenario_id/version, quantity_hash, scenario_hash,
input_hash. The complete request hash covers budget, financing terms, schedules
and evidence. Type-sensitive comparison prevents boolean/integer version aliasing.
`binding(request)` is captured at dispatch; `calculate(request, expected)` rejects
mismatches. Unsupported versions fail explicitly. Deterministic SHA-256 identifies
an input snapshot; it is not an authentication signature or database lock.

## Verification and examples

```
python -m tools.replay_dev1
python -m unittest discover -s urban-renewal-data/tests -v
python -m pip install -r urban-renewal-data/requirements-dev1.txt
python urban-renewal-data/scripts/validate_dev1_exchange.py
python urban-renewal-data/scripts/run_dev1.py urban-renewal-data/fixtures/dev1/synthetic_financed.json --expected urban-renewal-data/fixtures/dev1/expected_binding.json --output urban-renewal-data/validation/dev1-example.json
```

The example has synthetic prices/rates of intentionally small magnitude.
`reference_monthly.csv` is a fixed, independently tabulated Excel-equivalent
benchmark. `tests/dev1_reference.py` separately implements Fraction arithmetic,
quantities, rounding, allocation and finance without importing production
calculators. The 24-case rate/price/construction grid includes cash deficits;
it is an implementation arithmetic benchmark, not a V1 signoff.

Example budget: revenue 1,350; cost before finance 780; interest 5 + fees 3;
scenario profit 562 won. Collections 1,270 differ from economic revenue by the
explicit 80-won member reconciliation. Opening cash 10 + receipts 1,270 -
payments 780 - interest/fees 8 + net equity -300 + net debt 0 = closing cash 192.
Investor CF is -100, 0, 400; loan closes at 0. These are independent concepts.
CSV first-month cash 27, second 169, third 192.

Actual-project unknown fixture from PR #7 remains
`scenarios/gocheok4_actual_template.json`; old replay keeps it blocked.
`fixtures/dev1/zero_debt.json` exercises explicit zero loan and insufficient cash;
`fixtures/dev1/unknown_cost.json` preserves a missing cost instead of fabricating
zero. No confidential external project input is needed to implement this contract.
