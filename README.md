# Urban-Renewal-Financial

Domestic urban-renewal project review **Alpha**, with an offline React + TypeScript review UI and Python data, screening, scenario-finance and comparison services. **This is decision support under explicitly declared assumptions—not an approved legal determination, real-project PF underwriting, or distribution-eligibility assessment.**

## Start here

| Need | Current source |
| --- | --- |
| Product scope, approved requirements and claim limits | [Notion Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032) |
| Tasks, owners, deadlines, DoD and statuses | [Notion Session Tracker](https://app.notion.com/p/a98605450adc82ac9fce0164aee5e3ff) |
| Cross-team operations | [Notion Execution & Collaboration](https://app.notion.com/p/50f605450adc83ae9c4081d7c76d06fc) |
| Coding-agent, branch, PR and CI execution rules | [AGENTS.md](AGENTS.md) |
| Current code/contract navigation | [Documentation index](docs/README.md) |
| Product startup and offline limitations | [Review UI server guide](services/review_ui/README.md) |
| React frontend integration | [Frontend guide](frontend/README.md) |
| Actual code imports, legacy/runtime dependencies and test ownership | [Architecture inventory](docs/ARCHITECTURE_INVENTORY.md) (C0 review; if not yet merged, see the corresponding PR) |

## Offline local review

From the repository root with Python and Node installed:

```sh
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m services.review_ui.server --port 8767
```

Open `http://127.0.0.1:8767/`. This serves the React build and loopback Python Review/X1 API. See [server instructions](services/review_ui/README.md) for development mode, fixtures and browser replay. No real-site or legal approval is implied by synthetic or recorded demonstrations.

### Core checks

```sh
python -m tools.verify root
python -m tests.rt1_http_runner
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
```

Independent experiment workflows and live evidence validation are **not** equivalent to these checks. See [documentation index](docs/README.md) and GitHub Actions.

## Code map

| Path | Responsibility |
| --- | --- |
| `frontend/` | React screens, input state, session/claim rendering |
| `services/` | API, data, screening and review orchestration services |
| `services/review_ui/` | Loopback HTTP server, source selection, built UI |
| `services/data_adapter/` | B1 source evidence and retrieval boundary |
| `services/screening_adapter/` | B2 screening boundary; real legal rules remain inactive |
| `services/x1_consumer/` | Session/finance/claim/comparison safety and orchestration |
| `domain/screening/` | Promoted R2 runtime engine (exact frozen source; Rule OFF) |
| `domain/quantity/` | Promoted C1 runtime quantity engine (byte-identical frozen source) |
| `domain/finance/` | DEV1 runtime model, C1 bridge and cash ledger |
| `urban-renewal-data/` | Legacy DEV1 and C1-linked scripts, frozen source and finance fixtures |
| `experiments/` | Independent research, source evidence, reproducible tests and some **currently imported** engines |
| `tests/` | Root Python integration and API tests |
| `tools/` | Repository checks and offline replay commands |
| `docs/` | Cross-module navigation and dated historical material |

**Do not remove modules based on directory names.** The B2 runtime loads the frozen R2 engine from `domain/screening/r2_engine.py` (historical original retained under `experiments/`); DEV1 imports the promoted C1 quantity engine through its bridge; B1 uses copied R3 normalizers. A separate refactor is required before relocating these engines.

## Rules for reading documentation

- Treat code/schema/contract files at the **checked-out commit** as version-bound implementation references.
- Treat dated PR reports, experiment README history and old statuses as evidence **from their recorded date**, not current task decisions.
- For active product policy or task completion, read the relevant **current** Notion owner page; do not substitute a historical GitHub report.
- `requirements*.txt` are Python dependency manifests; they are **not** product requirements.
- Never infer real legal validation, official full boundary/PNU coverage or real PF feasibility from offline green CI.
