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


## Optional Guro-gu boundary preview (internal loopback only)

The candidate screen offers an internal administrative reference independently of
B1 geometry and candidate selection. The preview starts closed. External requests
require the server flag and the explicit open action.

With the React build and Python dependencies installed, use an existing VWorld
key registered for `http://localhost` and launch from the repository root:

```sh
export ATLAS_ENABLE_REFERENCE_WMS=1
export VWORLD_API_KEY="<existing-key>"
python -m services.review_ui.server --port 8767
```

On Windows, set equivalent environment variables in the launching shell.
Visit `http://127.0.0.1:8767/` and click **참고 지도 열기 (내부 실험)**.
MapLibre first requests `GET /api/atlas/reference-wfs` and draws fill and line
layers. On vector retrieval, validation, or rendering failure, it switches to the
BM3 raster at `GET /api/atlas/reference-wms?bbox={bbox-epsg-3857}`. If raster
fails, the candidate list remains usable. Closing aborts the browser's vector
fetch and discards map state. Unset `ATLAS_ENABLE_REFERENCE_WMS` to disable both
endpoints.

The read-only vector endpoint takes no parameters. A successful response is a
no-store GeoJSON FeatureCollection with one WGS84 longitude/latitude MultiPolygon
for district `11530` from VWorld WFS `lt_c_adsigg_info`. The `source` member
identifies the provider, layer, CRS and retrieval time, with
`source_edition: null` and `reference_only: true`. Failure responses contain
only a stable error code (400 invalid query, 404 disabled, 503 missing credential,
504 timeout, 502 invalid or unavailable upstream data). Credentials stay on the
loopback server and responses are transient. Both modes identify the provider and
unverified edition and label the boundary as administrative reference.

With Chrome and Playwright installed, run the offline tests and optional live
replay. The latter uses the existing R3 credential loader and requires
`python-dotenv` from the R3 requirements. CI uses only local fixtures.

```sh
python -m pytest tests/test_reference_wfs.py tests/test_reference_wms.py -q -p no:cacheprovider
python -m tests.bm4_browser tmp/bm4-offline
python -m tests.bm4_browser tmp/bm4-live --live-env /path/to/existing/.env
```
