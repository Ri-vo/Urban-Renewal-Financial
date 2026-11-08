# C3-D — B1/R3 evidence duplication audit

This assessment covers the 21 imports in [the B1 provenance manifest](../services/data_adapter/r3_imports.json) at `main` commit `b9adb2b2`. It uses Git blob bytes and offline B1 tests. It does not re-query providers or expand the approved internal-reference scope.

## Verified

| Check | Result |
| --- | --- |
| R3 blobs at provenance commit `0897c9b2bb1abd2836e262c708df1869ca38680d` | 21 of 21 match `original_sha256` |
| B1 blobs under `services/data_adapter/_r3/` | 21 of 21 match `imported_sha256` |
| B1 versus R3 at the audited main commit | 19 of 21 pairs are byte-identical |
| B1 recorded-release hashes in `runtime_sha256` | 5 of 5 match |
| Saved bodies selected by B1's recorded modes | 13 of 13 match `saved_sha256` in the two raw manifests |
| B1 regression suite (`python -m pytest tests/test_data_adapter.py -q`) | 26 passed |

`acquisition/http.py` differs by design. B1 added a typed transport error to distinguish timeout from other transport failures. `processing/normalize.py` matches the original pin. Current R3 adds a finite-area check in `aggregate_market`, so the two current copies differ. R6 imports the B1 normalizer, and R8 uses B1 normalization and acquisition helpers.

The localhost manifest has 19 entries and B1 selects 11. The quoted manifest has 15 entries and B1 selects two. B1 bundles all selected bodies and one additional pinned quoted sample. The full R3 manifests document a broader capture than B1's recorded modes.

## Disposition

Retain both trees. B1 uses its own release root and checks the five recorded-release files and selected saved-body hashes. The identical blobs establish duplication at this commit. They do not establish that an alternate path preserves release ownership, capture history or offline replay.

Any future consolidation should account for B1's release and failure behavior, the R6/R8 imports, R3 replay, and the two code differences. The [R3 integration handoff](../experiments/r3-public-data-validation/reports/closure-20261105/integration_handoff.md) limits the evidence to internal reference. Operational use and commercial redistribution permission remain unverified.
