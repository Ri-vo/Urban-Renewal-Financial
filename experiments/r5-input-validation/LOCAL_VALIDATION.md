# R5 local validation evidence — 2026-11-05

The C1 commands below record historical runs. For the current offline check, run `python -m tools.verify c1`; for the original command and pinned source, see [C1 archive](../../docs/C1_ARCHIVE.md).


Python 3.12 bundled runtime on Windows; JSON Schema validator 4.26.0 locally.
CI installs DEV1's pinned 4.25.1. Test scope below is offline; only the separate
official S01 PDF download/check used live network access. No authenticated API
calls, credentials or restricted data were used.

| Command from repository root | Result |
| --- | --- |
| `python -m unittest discover -s experiments/r5-input-validation/tests -v` | PASS, 6 R5 tests; two 40-month independent integer expectations, source/B1/DEV1 schemas, unit/duplicate/missing/stale and deposit precision rejection |
| `PYTHONPATH=experiments/c1-quantity-validation python -m unittest discover -s experiments/c1-quantity-validation/tests -v` | PASS, 46 existing C1 regression tests |
| `python -m unittest discover -s urban-renewal-data/tests -v` | PASS, 49 existing DEV1/bridge/ledger/collector tests; not 49 new R5 financial tests |
| `python experiments/r5-input-validation/validate.py --pdf tmp/r5/S01.pdf` | PASS; official PDF raw SHA, 33 price/payment rows, 576 units, six dates; new DEV1 baseline/comparison and 40/40 cash/debt residuals zero in each |
| `python -m compileall -q experiments/r5-input-validation` | PASS |
| `git diff --check` | PASS |

Schema and arithmetic checks are reproducible code evidence, not legal/tax/PF
validation or V1 approval. UI/API/DB/E2E, actual contract coverage, actual cash
balances, source commercial rights, signed PF terms and actual repayment capacity
are untested. Those are downstream/activation limitations, not failures of this
bounded R5 DoD.
