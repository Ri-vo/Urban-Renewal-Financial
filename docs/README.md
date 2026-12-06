# Repository documentation index

This directory provides **navigation**, not a second source of requirements or task status. Product policy and completion live in the current Notion owner pages linked from [root README](../README.md) and [AGENTS.md](../AGENTS.md).

## Current implementation contracts (read with code at the same commit)

| Topic | Read first | Next |
| --- | --- | --- |
| Architecture and entrypoints | [Architecture inventory](ARCHITECTURE_INVENTORY.md) (C0; may be in a separate PR) | [Review server](../services/review_ui/server.py), [React entry](../frontend/src/main.tsx) |
| Review routes and claims | [Review API contract](../services/review_ui/API_CONTRACT.md) | [X1 schema](../services/x1_consumer/schema.json), [comparison schema](../services/x1_consumer/comparison.schema.json) |
| React input / API behavior | [Review API contract](../services/review_ui/API_CONTRACT.md) | [React API](../frontend/src/api.ts), [state](../frontend/src/state.ts) |
| Source provenance | [B1 README](../services/data_adapter/README.md) | [B1 schema](../services/data_adapter/schema.json), [R3 import provenance](../services/data_adapter/r3_imports.json) |
| Screening safety | [B2 README](../services/screening_adapter/README.md) | [B2 schema](../services/screening_adapter/schema.json), [R2 engine](../experiments/r2-screening-rules/screening.py) |
| Session/finance/claims | [X1 README](../services/x1_consumer/README.md) | [Finance safety handoff](../services/x1_consumer/FINANCE_SAFETY_HANDOFF.md) |
| Finance equations and model inputs | [DEV1 contract](../urban-renewal-data/notes/DEV1_CONTRACT.md) | [Exchange schema](../urban-renewal-data/contracts/dev1-v1.schema.json), [model](../urban-renewal-data/scripts/dev1_model.py) |
| Quantity contract | [C1 contract](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/0442c66851233c1e8ffe16c9a95d77825525616d/experiments/c1-quantity-validation/CONTRACT.md) | [C1 tests](../tools/c1_validation/tests/test_contract.py) |
| Independent arithmetic | [V1 README](../services/v1_validation/README.md) | [Independent oracle](../services/v1_validation/oracle.py) |

These documents contain some **historical PR/task-state language** from their authoring time. Contract semantics must be checked against current code and approved Notion policy. A date in an experiment does not update a current release or legal gate.

## Experiments: preserve execution and evidence locally

| Research | Path |
| --- | --- |
| C1 quantity | [historical C1 README](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/0442c66851233c1e8ffe16c9a95d77825525616d/experiments/c1-quantity-validation/README.md) / [archive and replay](C1_ARCHIVE.md) |
| G1 official boundary | [g1-official-boundary](../experiments/g1-official-boundary/README.md) |
| R2 screening | [r2-screening-rules](../experiments/r2-screening-rules/README.md) |
| R3 live-source validation | [r3-public-data-validation](../experiments/r3-public-data-validation/README.md) |
| R5 source/model validation | [r5-input-validation](../experiments/r5-input-validation/README.md) |
| R6 catalog | [r6-nationwide-catalog](../experiments/r6-nationwide-catalog/README.md) |
| R7 data purity | [r7-data-purity](../experiments/r7-data-purity/README.md) |
| R8-A spatial transfer | [r8-api-transfer](../experiments/r8-api-transfer/README.md) |
| R8-B legal API | [r8-legal-api](../experiments/r8-legal-api/README.md) |
| R8-C coverage | [r8-c-coverage](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/experiments/r8-c-coverage/README.md) |
| R9 financial generalization | [r9-financial-generalization](../experiments/r9-financial-generalization/README.md) |

An experiment report's summary/status is **dated research evidence only**. Use the Notion task for the current DoD and successor responsibilities. Retain source/version hashes and reproduction instructions when archiving. Do not copy raw restricted data or credentials into Notion or GitHub.

## Test/CI entrypoints

- Mandatory Python baseline: `python -m tools.verify core`; see [C2 test registry](TESTING.md) for its six named suites.
- Root contract/API tests: `python -m tools.verify root`.
- React: `npm --prefix frontend run typecheck`, `npm --prefix frontend test`, `npm --prefix frontend run build`.
- Offline HTTP fixture loopback: `python -m tests.rt1_http_runner`.
- Optional Chrome replay: `python -m tests.rt6_browser tmp/rt6-evidence` after browser prerequisites and build.
- Experiment-specific tests: follow each experiment's README and workflow in [GitHub Actions](../.github/workflows/).
- Existing aggregate offline research replay: `python -m tools.replay_dev1` (different from the product UI/server startup).

Only active workflows and their triggered jobs establish CI evidence. Not every dedicated experiment suite runs on every `main` push. Tests cannot alone establish official boundary/legal validity, PF feasibility or release approval.

## Historical material and changes

- [PEAK PF public-evidence verification (2026-12-01)](evidence/2026-12-01-peak-pf-validation.md) records checks, source references, and evidence limits; it is not current task status or release approval.
- [Dated PR/CI history](history/2026-11-05-pr-ci-operations.md) and [Notion property snapshot](history/2026-11-07-notion-tracker-property-snapshots.json) are **not** current policy.
- GitHub closed Issues record historical technical rule changes. Current agent coding process is [AGENTS.md](../AGENTS.md); approved product/finance/legal policy remains in Notion.
- Avoid creating a second GitHub task board or duplicating long Notion session narratives in this repository.
