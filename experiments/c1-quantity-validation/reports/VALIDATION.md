# C1 validation evidence — 2026-11-05 (Asia/Seoul)

**Disposition: PARTIAL. Keep C1 진행 중 / Done=false.** The standalone candidate
contract and mock handoff are implemented and reproducibly tested. The
documented production Finance and UI/shared-object integration DoD is not met.

## Repository inspection and isolation

Fetched origin and inspected all three advertised branches before editing.
Latest main at branch creation: `1f72a87f9bf9268dd956a109c04a5aacdcbe1bff`,
containing only README.md and .gitignore. Existing experiment branches R2
(`751d028`) and R3 (`0897c9b`) contain separate screening/public-data experiments;
neither supplies a production DevelopmentPlan/QuantityOutputs/DEV1 Finance app.
GitHub connector reads returned 404; authenticated local Git fetch/ls-remote
worked and provided the repository inspection evidence.

Created `experiment/c1-quantity-validation` from fetched origin/main in a new
`.worktrees/c1-quantity-validation` worktree. Original checkout remains on R2,
and its pre-existing untracked .serena/ and R3 run directories were preserved.
No reset, stash, force-push, branch deletion, main modification or merge.
All proposed changes live under experiments/c1-quantity-validation/.

## Actual verification

Python standard library test runner: **46 tests, 0 failures, 0 errors**.
Separate whole-number oracle: **24/24 combinations passed** (units 0/1/100/110,
basement 0/8000/9000, site 10000/20000). Exact input/code SHA-256 hashes and
machine Python version are in results.json. Detailed individual test names
are in test_results.txt. No external packages or live API dependencies.

Clean export replay: commit `50d3b90edcfcdc22d0e358ec06ee7cea1d728cdd`
was exported with git archive into a fresh isolated directory and run from the
exported repository root on Python 3.13.5. All 46 tests and 24 integer cases
passed; normalized source/input hashes exactly matched the committed report.
See clean_replay.json. Earlier replays also passed arithmetic tests but exposed
two evidence portability issues (CRLF/LF bytes and ignored replay-directory
enumeration); both were fixed before the successful hash-equality replay.
Subsequent report-only changes do not change the tested implementation.

Successful command on authoring machine:

```powershell
E:\miniconda3\python.exe run_validation.py
```

The WindowsApps python alias could not launch in the restricted context;
the installed Miniconda interpreter ran the same standard-library checks.

| Evidence class | Actual result | Limit |
| --- | --- | --- |
| Gocheok documented S01 notice | 7 types / 576 general-sale units; exact sums private 37,645.8667, residential common 13,514.5160, supply 51,160.3827, other common 32,609.6939, contract 83,770.0766 m² | Recomputed from documented transcription, not new original PDF extraction or whole-project GFA |
| Gocheok units | 983=576+259+148, reserved 6 already inside 259; invalid total/row count/double classification rejected | No member entitlement or rental allocation model |
| Gocheok price-quantity join | 33 rows match all 7 type quantities; 584,993,500,000 KRW matches independent integer sum | Potential notice-price supply sum; not actual receipts/project income. Cost/full CF remain null |
| Separate August permit | 6,820.3287/33,672.80×100 rounds to posted BCR 20.25%; observed total GFA 147,240.4031 retained | FAR counted and mathematical FAR unknown; no reverse-engineering from published FAR, no legal cap |
| Synthetic A → B | Units 100→110; basement 8,000→9,000; FAR area 20,000→20,900; GFA 29,000→30,900 m² | Entirely synthetic assumptions |
| Mock Finance A → B | Gross sales 70→76bn KRW; direct cost 58→61.8bn; two-component difference 12→14.2bn | Not total project profit or production DEV1 output |
| Mock CF A | Monthly closing balances −22bn, +12bn KRW with explicit zero opening cash | Explicit synthetic receipt/payment weights, no automatic financing |
| Mock CF B | Monthly closing balances −23.3bn, +14.2bn KRW | No real calendar, debt, interest, taxes or repayment |
| Dependencies | Units only, basement only, site/footprint, use/type mix, price, cost rate, receipts/payments tested for changes and invariants | No inferred construction duration/parking capacity |
| Boundaries | Missing values/basis/schedules, invalid number/unit/date/shape, conservation and mixed-source errors, version conflicts, cross-plan identity, atomic invalid edits, undo/new revision, out-of-order/duplicate/stale responses passed | In-memory adapter only, not UI/API/DB concurrency |

Independent validation means fixed C1 reference values and separate scaled-integer
arithmetic, including a representation different from the Decimal implementation.
The same agent authored code and tests; no independent human/source transcription
audit or external reviewer approval is claimed.

## DoD closure and required follow-up

| Documented C1 requirement | Evidence now | Remaining |
| --- | --- | --- |
| Area dictionary and unsupported scope | CONTRACT.md, source snapshots | Adopt field-level schema/evidence compatibility with X1/DEV1; proposal is not approved product contract |
| Reference/independent fixture comparison | S01 exact sums, separate permit BCR, synthetic A/B, integer grid | Source double transcription and latest permit/design reconciliation remain unperformed; fixed fixture route is satisfied at arithmetic level |
| At least two edits → QuantityOutputs | Real executable candidate calculator, units/basement and additional dependency regressions | Product edit UI and persistent shared objects absent |
| QuantityOutputs → Finance revenue/cost/monthly CF | Actual mock consumer execution and cash-conservation checks | **DEV1 production calculator does not exist in inspected branches; cannot claim actual integration pass** |
| Version/undo/stale/missing/error regression | Deterministic in-memory request delivery and optimistic revisions | X1/DEV2 API/DB/UI end-to-end states and concurrent writes untested |
| Supported/unsupported supply/rights | Notice types/allocation checks, reserved-unit non-double-counting | Actual rights/member/rental/retail definitions and whole-project input data remain unsupported |

Next: DEV1 provides/adopts revenue/cost/monthly Finance contract; X1 aligns
site/plan/scenario IDs, source evidence, units and revisions; DEV2 wires edit,
undo and response invalidation into persistence/UI; V1 runs the same fixtures
through the real product path. Pass this branch/PR and reproducible reports to
those task owners without marking their tasks complete. R2 must independently
resolve applicable legal area/exemptions/caps; R1 supplies latest reconciled
plans and actual construction/financial evidence. Legal verification is
separate from arithmetic and mock validation.

No legal compliance, approved capacity, current sales outcome, verified
investment return, financing approval or completed C1 is asserted.

## Submission

- [Draft PR #3](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/3):
  base main, head experiment/c1-quantity-validation; open/draft, not merged.
- Initial implementation commit: `f8c523d8bce8ed8c3924ffd8139fef163b2451cd`.
- Final tested implementation/replay: `50d3b90edcfcdc22d0e358ec06ee7cea1d728cdd`.
- Clean-replay evidence commit: `36361e2a7461cb8622db47d9b89e7b934b39308f`.
- The GitHub connector returned 404 for reads/PR creation. Existing Git credential
  authentication was used in memory for the GitHub API, with no credential
  printing, persistence or new connection. Draft state was read back in the API
  creation result. Local current R2 branch and pre-existing work remain intact.
- Authoritative follow-up/status record:
  [C1 Notion task](https://app.notion.com/p/08bfdcc06fc783a1ac5401ab0aa27052).
