# Offline Review UI

From the repository root with an LF checkout:

```sh
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m services.review_ui.server --port 8767
```

Open `http://127.0.0.1:8767/`. The loopback server serves the built React application
and the existing Python Review/X1 API at the same origin. If the frontend has not
been built, the root reports `frontend_not_built` and the API remains available
for Vite development.

Choose a fixture or inspect mock/recorded candidates. An explicit recorded fallback
retains the original failure, dates, scope and snapshot. Candidate selection binds
the Site and provenance to assumed Plan and Finance inputs. All seven Claim dimensions
remain separate, including unknown official geometry and approval edition, Rule OFF
and `needs_expert`.

Edit or undo assumptions, calculate the monthly ledger, then compare the current
alternative against the same-Site baseline. The Python API supplies all results and
deltas. A current calculation under declared assumptions is `scenario_only`. Missing
or unsupported finance inputs suppress numerical output as `not_calculable`.

Same-tab storage keeps inputs, exact source context, decision and notes. Use explicit
session reconstruction after reload and calculate again. Prior run data and comparison
deltas stay hidden. All examples are offline fixtures. I1 and I2 own integrated
acceptance and release decisions.

## Validation

```sh
npm --prefix frontend run typecheck
npm --prefix frontend test
python -m pytest tests -q -p no:cacheprovider
python -m tests.rt1_http_runner
```

With Chrome and Python Playwright installed, run the browser replay after building.
It starts the Python server, tests the built React app and writes screenshots.

```sh
python -m tests.rt6_browser tmp/rt6-evidence
```
