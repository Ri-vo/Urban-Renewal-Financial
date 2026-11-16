# C2 — Offline verification command registry

Use the checks that cover the files and behavior changed by the PR. The Python registry groups six existing checks. GitHub Actions uses the job names `Python validation` and `Node validation`. See [AGENTS.md](../AGENTS.md) for when remote checks are required and how to record a budget-related skip.

```sh
python -m tools.verify list
python -m tools.verify core
python -m tools.verify c1
python -m tools.verify root
```

`core` runs Python compileall, C1, DEV1, R2, R3 and root pytest in their original sequence, failing on the first nonzero exit rather than silently skipping a missing directory. The registry makes Python interpreter and C1 import path explicit. See the [local core commands](../README.md#core-checks) for Node/React typecheck, build, unit tests and HTTP-loopback tests. The `Node validation` job runs those checks in GitHub Actions.

## What remains separate and intentional

- `dev1.yml` replays full C1/DEV1 example contracts, output generation and independent checks; it may overlap some baseline tests intentionally. Do not delete its evidence contract merely to reduce runtime.
- G1, R5, R6, R7, R8 and R9 workflows retain their different PR/push/manual filters; *a passing core job covers only the checks it ran*.
- Browser acceptance `python -m tests.rt6_browser tmp/rt6-evidence` is not in routine core CI.
- Live source API or legal applicability checks are excluded from routine CI.

Future consolidation must compare tests collected/executed before and after, workflow status-check names, artifact outputs and path filters. Protect the Notion product/DoD and GitHub code-merge distinction in [AGENTS.md](../AGENTS.md).
