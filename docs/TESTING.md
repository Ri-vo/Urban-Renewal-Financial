# C2 — Offline verification command registry

The mandatory Python CI **job name remains `Python validation`** and the required Node job remains `Node validation`, matching protected-main rules. This change centralizes only the six previously executed Python steps into one inspectable registry; it does not expand or waive any source, financial, screening or HTTP tests.

```sh
python -m tools.verify list
python -m tools.verify core
python -m tools.verify c1
python -m tools.verify root
```

`core` runs Python compileall, C1, DEV1, R2, R3 and root pytest in their original sequence, failing on the first nonzero exit rather than silently skipping a missing directory. The registry makes Python interpreter and C1 import path explicit. Node/React typecheck, build, unit tests and HTTP-loopback tests remain with the unchanged Node CI job; dedicated experimental workflows and their frozen report replays remain unchanged.

## What remains separate and intentional

- `dev1.yml` replays full C1/DEV1 example contracts, output generation and independent checks; it may overlap some baseline tests intentionally. Do not delete its evidence contract merely to reduce runtime.
- G1, R5, R6, R7, R8 and R9 workflows retain their different PR/push/manual filters; *a green mandatory core job does not imply all experiment gates ran*.
- Browser acceptance `python -m tests.rt6_browser tmp/rt6-evidence` is not in routine core CI.
- Live source API or legal applicability checks are excluded from routine CI.

Future consolidation must compare tests collected/executed before and after, workflow status-check names, artifact outputs and path filters. Protect the Notion product/DoD and GitHub code-merge distinction in [AGENTS.md](../AGENTS.md).
