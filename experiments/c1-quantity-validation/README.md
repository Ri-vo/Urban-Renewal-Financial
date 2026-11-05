# C1 quantity validation — proposed contract, not production integration

Status: **PARTIAL / C1 remains 진행 중, Done=false**. This isolated experiment
implements DevelopmentPlan → QuantityOutputs, an in-memory revision adapter,
and an explicitly separate mock Finance consumer. It does not establish legal
compliance, verified development capacity, actual receipts, project profit or PF feasibility.

## Reproduce

Python 3.11+; standard library only; no API keys, network access or packages needed.
From this directory:

```powershell
python run_validation.py
```

Or from repository root:

```powershell
python experiments/c1-quantity-validation/run_validation.py
```

On the authoring machine the Windows Python alias was inaccessible inside the
restricted execution environment; `E:\miniconda3\python.exe run_validation.py`
is the actual successful command. `reports/test_results.txt` and `results.json`
are regenerated on every successful run. Results serialize Decimals as strings;
money is integer KRW. The JSON contains LF-normalized SHA-256 hashes of fixtures, source snapshots,
implementation and checks. Test timings are observational and may vary.

## Files and evidence

- `quantity.py`: calculator, input checks, mock Finance adapter and PlanSession.
- `tests/test_contract.py`: fixed expected values, independent scaled-integer
  Gocheok sums, dependency checks and boundary/revision regression tests.
- `independent_check.py`: 24 combinations of unit count, basement and site area
  with integer arithmetic expectations, independent of calculator helpers.
- `fixtures/gocheok_notice.json`: 7 types / 33 price rows from documented R1 S01
  transcription, May 8 2025. Notice/permit type names retained separately.
- `fixtures/gocheok_permit.json`: separate August 14 2025 observations from R2
  commit 751d028; no May quantities grafted onto that amendment.
- `fixtures/synthetic_a.json`: C1 A assumptions; runner explicitly creates B.
- `evidence/sources.json`: read Notion specifications/research snapshots with
  URLs and edit times. C1 task/DoD: [C1](https://app.notion.com/p/08bfdcc06fc783a1ac5401ab0aa27052).
- `CONTRACT.md`: dictionary, dependency and error/state contract, unsupported scope.
- `reports/VALIDATION.md`: actual execution, DoD gaps and follow-up.

The Gocheok checks validate arithmetic against documented transcription. They
are not a new original PDF extraction, double transcription, latest-design
reconciliation, or independent human review. Synthetic Finance assumptions do
not apply to Gocheok. No law or permission limit is inferred from these results.
