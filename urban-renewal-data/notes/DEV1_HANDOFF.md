# DEV1 handoff to X1, DEV2 and V1

## DEV1 deliverables and ownership

DEV1 owns `scripts/dev1_model.py`, `notes/DEV1_CONTRACT.md`, exchange fixtures,
schema, independent arithmetic benchmark and offline CI. C1 source/contracts
are unchanged. PR #7 was checked at head 5f15419c6ffacad9c25587377c5656d0720b1edb
against main 0442c66851233c1e8ffe16c9a95d77825525616d; no C1 changes, no unresolved
review threads, no conflicts, successful CI run 41997501869. Offline replay
passed before merge. Merge commit 5d8380b2ca63b43c82912af128281ad4973b384d preserves
ancestry, matching PR #6's convention. Its older CI did not discover DEV1 tests;
the new dedicated DEV1 workflow closes that coverage gap without editing shared CI.

## X1 — contract adoption

Review `DEV1_CONTRACT.md` and versioned fixture/schema together with the C1
contract. Cross-module impact: additional evidence/amount categories, mirrored
opening balance, loan purpose/borrower, complete request hash, separate economics
and cash projections, and blocked/stale outcomes. No existing C1 field is renamed.
Record adoption/mapping/version policy in X1. DEV1 publishes a stable API for
adoption, not a declaration that X1 integration has already happened. Unknown
commercial prices block totals even if other sales are known; explicit zero
requires an assumption/source. Gocheok actual project data is not synthesized.

## DEV2 — API/Adapter implementation requirements

This handoff defines requirements; DEV1 does not implement HTTP, storage or UI.

1. Maintain current Site/Plan/Scenario revisions and source/model versions.
   At dispatch, persist `binding(request)` with a unique request sequence/id.
2. Map C1 inputs without modifying units/bases. Provide all budget categories,
   evidence, financing rows and the explicit first-day balance date. Preserve
   nulls. Reject unsupported deposits/tranches and explain required inputs.
3. Invoke `calculate(request, dispatch_binding)`; map ValueError to a validation
   response with a field/reason (proposed HTTP 422), stale to conflict (409),
   blocked to an explicit missing-input state. Final transport choices are DEV2/X1.
4. At response acceptance, recompute binding from the **current** request and
   compare with returned binding; also require the latest pending request id.
   Same token alone cannot detect duplicate deliveries. After edits/undo/source
   refresh, invalidate outstanding results. Do not generate a new token from the
   old returned input and treat it as current.
5. Publish results atomically with a database optimistic revision check. The
   Python hash comparison is not cross-process concurrency protection.
6. Display economics, project CF, loan/finance CF and aggregate equity/investor
   CF separately. Show partial budget/assumptions/unknowns/deficits/unpaid debt,
   VAT basis, source date and scope. Do not call scoped margin actual profit.
7. Persist input snapshot, binding, output, request sequence, execution timestamp
   and calculator code revision. C1 Decimal quantities serialize as strings;
   all KRW JSON values are integers. Browser adapters must avoid Number precision
   loss above 2^53-1 (string/BigInt transport mapping requires X1 agreement).

## V1 — independent financial validation (not closed by developer tests)

- Rebuild an independently owned spreadsheet/model from the request and fixed
  CSV. Confirm 1,350/780/8/562 economics and monthly cash 27/169/192, debt
  300/200/0, investor CF -100/0/400. Reconcile the 80-won revenue/receipt difference.
- Reconcile every stream, monthly allocation, opening/closing cash and principal;
  distinguish direct finance fees from project indirect costs to avoid duplication.
- Review opening-balance interest convention, half-up rounding, draw/repayment
  order, capacity and maturity inclusivity, non-revolving pre-horizon usage,
  schedule boundaries, negative cash and terminal unpaid principal.
- Independently challenge zero debt, missing inputs, unknown values with source
  dates, stale revisions, unit mismatch, invalid dates, low funding, delays,
  price/cost/rate shocks, economic versus cash rights/member amounts and VAT basis.
- For a real project, obtain authorized same-date opening balances, actual
  collection/payment schedules, complete cost/VAT budget and executed financing
  documents; reconcile scope, borrower, restricted cash, deposits, member rights
  and tax treatment. Public notice totals or assumed zeros cannot substitute.
- Record independent expected values, source/file versions, tolerances and
  reviewer disposition. Developer Fraction code is independent implementation
  arithmetic evidence; it is not a separate financial professional or V1 approval.

## DEV1 DoD gates

| Criterion | Evidence |
| --- | --- |
| Versioned input/output, units, periods, formulas and scope | DEV1_CONTRACT.md, schema, runtime validator |
| C1 consumption and preserved references | Actual calculate/mock_finance, binding, unchanged C1 source |
| Remaining Alpha finance arithmetic | Explicit category budgets, separate economics/cash, equity, one facility, interest/fees/repayment/deficits |
| Provenance / Unknown / invalid / stale behavior | Evidence validator, snapshots, negative and mutation tests |
| Independent benchmark and reconciliation | Fixed CSV + independent Fraction implementation + 24 grid comparisons |
| Regression and CI | Existing offline replay + DEV1 workflow and shared CI; final results recorded in DEV1 Notion |
| Published interface/fixtures and validation handoff | Contract, three request examples, expected binding, this handoff |

DEV1's own bounded implementation DoD is distinct from X1 adoption, DEV2
integration and V1 independent financial signoff. Actual confidential financial
data remains unavailable; that limits real-project validation, not deterministic
contract implementation. Do not claim the overall Alpha or actual PF model is
validated when DEV1 implementation closes. Approval of broader financial formulas
and detailed rights/tax/waterfall models remains outside this version.
