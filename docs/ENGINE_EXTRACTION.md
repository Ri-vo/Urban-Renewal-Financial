# C3 — Runtime engine extraction preflight

**Scope:** record the initial fail-closed extraction preflight and C3-A promotion. C3-A promotes the exact R2 bytes to `domain/screening/r2_engine.py`; the original experiment remains frozen for historical replay. C3-B subsequently promotes C1 without changing model arithmetic. The [C0 architecture inventory](ARCHITECTURE_INVENTORY.md) is the baseline; the following are independently checked by `tests/test_c3_runtime_seams.py` inside root `pytest`:

1. B2 loads exactly the pinned bytes of `domain/screening/r2_engine.py`, matching the historical `experiments/r2-screening-rules/screening.py`, and keeps its loader integrity check.
2. DEV1's C1 bridge references exactly the same quantity engine as the DEV1 binding/calculation path.
3. Raw DEV1's synthetic fixture without the required X1 semantic classification is blocked at the X1 boundary, with no exposed economics/periods.

## Extraction sequence

- **C3-A / R2:** promoted a byte-identical runtime copy and retargeted the B2 fail-closed loader. Both files are temporarily retained; test-enforced byte parity prevents silent divergence. Follow-up should decide historical experiment compatibility and remove the redundant source only after all import paths are migrated.
- **C3-B / C1:** promoted identical bytes to `domain/quantity/c1_engine.py`, retargeted the DEV1 bridge, and added runtime/source parity regression. The historical research code remains temporarily for old replay; eliminate duplicate source only after those entrypoints migrate.
- **C3-C / DEV1:** X1 imports the DEV1 model from `domain/finance/`. V1 regression tests replay the independent controls against both the legacy and packaged models. The C1 bridge imports `domain.quantity.c1_engine` directly. The legacy script graph remains at `urban-renewal-data/scripts/` for historical direct imports and CLI replay. R5/R9 lock the original model and quantity adapter bytes, and R9 also locks the V1 runner. Keep runtime and replay ownership distinct when changing either graph.
- **C3-D / R3:** audit B1's `_r3` copies using `services/data_adapter/r3_imports.json`; changes to observed fixture provenance require exact source-hash and permission checks.

## Stop conditions

Reject migration if any existing signed-source hash changes without an explicit reviewed version update, any formerly blocked/unknown/stale case becomes a numeric pass, any finance refundable/duplicate-cost guard is bypassed, or a negative browser/HTTP contract regresses. Keep [raw DEV1 audit issue #35](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/35) separate from directory refactoring.

No real-world Rule activation, PF verification, official cadastral evidence or product approval is established by these tests. Notion owns the applicable task and approval status.
