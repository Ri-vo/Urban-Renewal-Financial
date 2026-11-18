# C0 — Architecture and execution inventory

Snapshot: `main` at `78d5f6ed971a548b45ce202109e9b7b9680ff552` (2026-11-08). **This document inventories repository evidence; it is not an approved product requirement or a current release verdict.** Revalidate paths, CI runs, and Notion task status after changes.

## Product path (verified from imports/entrypoints)

| Layer | Entry / owner | Direct dependencies | Boundary |
| --- | --- | --- | --- |
| React UI | `frontend/src/main.tsx`, `frontend/src/api.ts`, `frontend/src/state.ts` | Review HTTP endpoints, `frontend/src/contracts.ts` | UI cannot authorize finance/legal correctness; suppress stale/invalid values |
| Review HTTP | `services/review_ui/server.py` | `services/x1_consumer/api.py`, `services/review_ui/selection.py` | Loopback-only offline API; serves `frontend/dist` |
| B1 source data | `services/data_adapter/service.py` | `services/data_adapter/_r3/acquisition/http.py`, `_r3/processing/normalize.py` | Recorded/mock/live bounded sources, no inferred official Site membership |
| B2 screening | `services/screening_adapter/service.py` | `_upstream.py` loads **`domain/screening/r2_engine.py`** (byte-identical frozen R2 source) with a pinned SHA256 | Actual legal rules OFF / unknown or needs_expert |
| X1 orchestration | `services/x1_consumer/api.py`, `pipeline.py`, `session.py` | B1, B2, DEV1 | Site/snapshot/revision binding; finance semantic preflight |
| DEV1 finance | `domain/finance/dev1_model.py` | Package-local C1 bridge, quantity adapter and cash ledger | Single-facility assumed ledger, not actual PF verification |
| C1 quantities | `domain/quantity/c1_engine.py` | Imported by `domain/finance/c1_finance_bridge.py` | Replay uses `tools/c1_validation/`; historical source is pinned at `0442c66851233c1e8ffe16c9a95d77825525616d:experiments/c1-quantity-validation/quantity.py` |
| V1 validation | `services/v1_validation/` | synthetic oracle, X1/DEV1 comparisons | Independent offline control, not real legal ground truth |

Start built application: `npm --prefix frontend ci && npm --prefix frontend run build && python -m services.review_ui.server --port 8767`. Prerequisites and local commands: [Review server README](../services/review_ui/README.md). `python -m tools.replay_dev1` is an *offline research/integration replay*, **not** the product HTTP entrypoint.

## Runtime/legacy classification

| Path | Disposition for now | Evidence / required gate before move |
| --- | --- | --- |
| `frontend/src/`, `services/review_ui/`, `services/x1_consumer/` | CURRENT; preserve | Server serves built React; browser regression checks retired paths |
| `experiments/r2-screening-rules/screening.py` | HISTORICAL FROZEN SOURCE; promoted domain runtime must match its bytes | B2 `_upstream.py` verifies exact source bytes. C3-A promoted the byte-identical engine to `domain/screening/r2_engine.py`, retaining the historical source; further changes require contract regression |
| `experiments/c1-quantity-validation/quantity.py` | HISTORICAL FROZEN SOURCE after C3-B promotion | C1 bridge loads the byte-identical promoted `domain/quantity/c1_engine.py`; maintain fixture parity and DEV1/C1 expected-value checks |
| `urban-renewal-data/scripts/dev1_model.py` | FROZEN REPLAY SOURCE | R5/R9 source locks, historical direct imports and CLI entrypoints |
| `services/data_adapter/_r3/` | CURRENT DEPENDENCY; provenance copy | B1 imports normalized/acquisition functions; compare `r3_imports.json` and regression before deduplication |
| `urban-renewal-data/scripts/` DEV1 bridge, ledger and quantity adapter | LEGACY REPLAY DEPENDENCIES | Existing direct CLI and import paths use them. R5/R9 lock the quantity adapter bytes. |
| `experiments/r3-*`, `r5-*`, `r6-*`, `r7-*`, `r8-*`, `r9-*` | RESEARCH EVIDENCE; retain | Existing CI or source provenance may depend on them; archive only after reference inventory |
| Retired HTML/JS UI paths | NOT SERVED by current Review server | `tests/rt6_browser.py` contains 404 expectations for `legacy/`, `candidate/`, `app.js`, `state.js`, `style.css`; **browser not rerun for C0** |

Open technical boundary: [Issue #35](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/35) investigates raw DEV1 entrypoints bypassing X1 finance semantics. Do not assume vulnerability or close without reachability evidence.

## Tests and workflow ownership

| Check group | Tracked tests / entrypoints | CI owner and observed trigger |
| --- | --- | --- |
| Core Python/API | `tests/test_*.py` (including B2/X1/V1 import shims) | `.github/workflows/ci.yml`: PR and main push |
| React type/state/API | `frontend/tests/`, `frontend/package.json`, `tests/rt1_http_runner.py` | `ci.yml` Node job: PR and main push |
| C1 / R2 / R3 / DEV1 | respective `experiments/*/tests`, `urban-renewal-data/tests` | core `ci.yml` and `dev1.yml`; overlapping discovery |
| R5 | `experiments/r5-input-validation/tests`, `validate.py` | `r5.yml`: PR and main push |
| G1 / R6 / R7 / R8 / R9 | each experiment tests, offline replay | `g1-evidence.yml`, `r6.yml`, `r7-evidence.yml`, `r8-coverage.yml`, `r8-legal.yml`, `r8-spatial.yml`, `r9-financial.yml`; **different event filters** |
| Browser replay | `tests/rt6_browser.py` | documented manual command; verify browser availability rather than treating core CI as browser acceptance |

At this snapshot, the five checks reported on `main` SHA `78d5f6ed` succeeded: Python validation, Node validation, DEV1 independent benchmark, R5 hybrid scenario, R8 spatial transfer. **These do not mean all experimental workflows ran on that SHA.**

## Document and evidence placement

- **Approved policy, schedule, DoD, owners:** Notion [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032), [Session Tracker](https://app.notion.com/p/a98605450adc82ac9fce0164aee5e3ff), [Execution & Collaboration](https://app.notion.com/p/50f605450adc83ae9c4081d7c76d06fc).
- **Executable rules:** root [AGENTS.md](../AGENTS.md). Keep one authoritative copy; do not duplicate policy in a second GitHub tracker.
- **Version-bound API/model/schema:** service schemas and [Review API contract](../services/review_ui/API_CONTRACT.md), [DEV1 contract](../urban-renewal-data/notes/DEV1_CONTRACT.md), [C1 contract](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/0442c66851233c1e8ffe16c9a95d77825525616d/experiments/c1-quantity-validation/CONTRACT.md).
- **Experiment evidence:** keep frozen inputs, provenance, negative cases, reproduction instructions and reports next to experiment code. Notion retains the *decision and limitation* with a link.
- **Historical prose:** `docs/history/` and dated experiment reports are evidence, not current executable instructions.

## C2/C3 follow-up gates (not performed in C0)

1. Establish a test execution matrix with a no-network default and no duplicate suite execution; verify branch protection requirements before changing workflow job names.
2. Trace **all** CLI/server/UI raw DEV1 consumers (Issue #35); preserve blocked/unknown semantics.
3. Extract R2/C1/DEV1 into importable domain packages only with source hash/provenance continuity, stable schema snapshots, deterministic finance/quantity/legal negative controls, X1/B2 comparison and React HTTP regression.
4. Audit B1 R3 copied fixtures and raw samples against licenses, exact hashes and live read paths before deduplicating.
5. Document archive/delete candidates separately. This inventory authorizes **no deletion, relocation, rule activation, or experiment conclusion change**.

## Verification scope

Performed: GitHub main tree enumeration; direct reads of named service/frontend/finance/CI/docs paths; main workflow result inspection. Not performed: local test execution, exhaustive Python call graph, live APIs, browser replay, Notion task-state revalidation or full branch deletion audit.
