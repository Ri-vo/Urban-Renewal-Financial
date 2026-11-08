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


## Optional Guro-gu WMS reference preview (internal loopback only)

This is an exploratory map image, **not** a verified site location, redevelopment
boundary, or production-ready administrative edition. It is independent of B1
geometry and can be opened or closed from the candidate screen. The default is
off; the candidate list and district filtering do not require it.

Use an existing VWorld key registered for `http://localhost`. With the React
build and Python dependencies already installed, launch from the repository root:

```sh
export ATLAS_ENABLE_REFERENCE_WMS=1
export VWORLD_API_KEY="<existing-key>"
python -m services.review_ui.server --port 8767
```

On Windows, set equivalent environment variables in the launching shell. Visit
`http://127.0.0.1:8767/`, then click **참고 지도 열기 (내부 실험)**. The server
fetches VWorld WMS 1.3.0 `GetMap` images for the fixed `lt_c_adsigg` layer in
Web Mercator (`EPSG:900913`, equivalent to MapLibre's EPSG:3857 tile bounds).
The credential is never passed to the browser. Responses are PNG-only, no-store,
and limited to the loopback application; failed requests leave the candidate list
unaffected. To disable the preview, unset `ATLAS_ENABLE_REFERENCE_WMS`.

This does not implement WFS-to-GeoJSON conversion or use WMS as cadastral proof.
VWorld WMS `GetMap` with the current key has **not yet been independently
observed** in this branch; only WMS capabilities and the WFS feature were observed
under BM2. Verify that the PNG actually paints in the browser with the registered
credential before treating the demo as live-validated. No live network calls run
in CI. The prototype is not an external deployment or a product-use authorization.

Offline proxy checks:

```sh
python -m pytest tests/test_reference_wms.py -q -p no:cacheprovider
```
