# C3 — Runtime engine extraction preflight

**Scope:** establish a traceable fail-closed test before relocating any runtime engine. This phase does **not** migrate, vendor or delete code. The [C0 architecture inventory](ARCHITECTURE_INVENTORY.md) is the baseline; the following are independently checked by `tests/test_c3_runtime_seams.py` inside root `pytest`:

1. B2 loads exactly the pinned bytes of `experiments/r2-screening-rules/screening.py` and keeps its loader integrity check.
2. DEV1's C1 bridge references exactly the same quantity engine as the DEV1 binding/calculation path.
3. Raw DEV1's synthetic fixture without the required X1 semantic classification is blocked at the X1 boundary, with no exposed economics/periods.

## Planned extraction sequence, not yet executed

- **C3-A / R2:** move engine ownership out of the experiment namespace only after retaining original SHA, updating B2's fail-closed loader, and passing R2/B2/X1, negative rule/HOLD and HTTP regressions. Do not create two independently mutable copies of the rules engine.
- **C3-B / C1:** change the bridge to import a maintained domain engine only after exact fixture and independent quantity expected-value parity; preserve source assumptions and numeric units.
- **C3-C / DEV1:** eliminate `sys.path` mutation only after packaging its entire import graph (DEV1 model, C1 bridge, quantity adapter, cashflow ledger), replaying X1 finance semantics, V1 independent oracle and comparison guards.
- **C3-D / R3:** audit B1's `_r3` copies using `services/data_adapter/r3_imports.json`; changes to observed fixture provenance require exact source-hash and permission checks.

## Stop conditions

Reject migration if any existing signed-source hash changes without an explicit reviewed version update, any formerly blocked/unknown/stale case becomes a numeric pass, any finance refundable/duplicate-cost guard is bypassed, or a negative browser/HTTP contract regresses. Keep [raw DEV1 audit issue #35](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/35) separate from directory refactoring.

No real-world Rule activation, PF verification, official cadastral evidence or product approval is established by these tests. Notion owns the applicable task and approval status.
