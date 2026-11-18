# B1 validation and implementation record — 2026-11-05 KST

The C1 commands below record historical runs. For the current offline check, run `python -m tools.verify c1`; for the original command and pinned source, see [C1 archive](../../docs/C1_ARCHIVE.md).


## Source and scope

- Branch: `feat/b1-r3-data-adapter`, based on current main `0442c66`.
- Main advanced concurrently to `5d8380b2ca63b43c82912af128281ad4973b384d`;
  its DEV1 offline runner/integration code was inspected. PR #9 is conflict-free.
- R3 source: `0897c9b2bb1abd2836e262c708df1869ca38680d`, Draft PR #1.
- Requirements: [B1](https://app.notion.com/p/40ffdcc06fc7815b8617ee34d285171b),
  [R3](https://app.notion.com/p/cb2fdcc06fc7839e9b12812d9a5e8787),
  [06 contract](https://app.notion.com/p/09efdcc06fc7832c91da0178a1accdc8),
  [X1](https://app.notion.com/p/b31fdcc06fc7825dbc1d8117cfa38f3e),
  [DEV2](https://app.notion.com/p/67afdcc06fc78203987301c9236afacb).
- R3 remains unmerged/held; original validation records have not been modified.

## Reuse and changes

`r3_imports.json` records the original Git commit/path and original/imported SHA-256
for 21 selected files. R3's `processing/normalize.py` is byte-identical: clean/null,
building normalization, area validation and source-component PNU derivation are reused.
Its dormant workbook/spatial/market transforms are retained in that small module,
not activated or reimplemented by B1. `acquisition/http.py` retains R3 request,
timeout, classification, single capture and redaction behavior; the sole modification
adds a structured transport error type distinguishing Timeout from RequestException.
No new acquisition engine was written. REST extraction comes from R3's
`validation/probe_building.py`; feature extraction follows `export_localhost.py`.
Package markers, JSON service wrapper, state/fallback handling, integrity checks,
consumer seam, schema and tests are new B1 code. `.gitattributes` preserves imported
bytes across Windows/Linux checkouts.

## Automated evidence

Local environment: Windows, Python 3.13.5 (CI runs Python 3.12).
Exact observed version and commands/exit codes are in [archived results](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/services/data_adapter/evidence/results.json).

| Check | Result |
| --- | --- |
| `python -m pytest tests -q -p no:cacheprovider` | 23 passed |
| `PYTHONPATH=experiments/c1-quantity-validation python -m unittest discover -s experiments/c1-quantity-validation/tests -v` | 46 passed |
| `python -m compileall -q services tests experiments/c1-quantity-validation` | passed |
| CLI Mock, Recorded building, Live disabled | executed successfully |
| Formal Draft2020-12 JSON schema | all source/mode states + 7 handoff fixtures validated |
| Recorded response bodies | compared with original R3 saved SHA-256 manifests |
| Recorded normalization | all returned building values equal R3 processed output; 3 parcel geometries equal R3 processed output |
| Fresh local clone of commit `4322f04` | 23 B1 tests passed; clean working tree |
| GitHub CI on implementation commit `4322f04` | [passed](https://github.com/Ri-vo/Urban-Renewal-Financial/actions/runs/42003054490) |

Logs are in the [archived evidence directory](https://github.com/Ri-vo/Urban-Renewal-Financial/tree/d495398392d7189924ad128ebbc2ce16bc5c81e6/services/data_adapter/evidence).
The first local test attempt hit Windows temporary-directory access restrictions;
the recorded successful runs use a writable `.test-tmp` via TMP/TEMP. No tests were
skipped. Root CI installs `requirements-dev.txt` and runs the B1 tests through its
existing root-test gate. No Node project/build is present in this scope.

Covered: recorded success/empty/auth/malformed, deterministic assumed Mock,
zero versus null, missing PK/PNU/geometry/area, duplicate identities, independent
reference/retrieval age, stale empty snapshots, release/body/version conflicts,
timeout/network/storage classification, secret echo redaction, restricted live
query, CRS drift and out-of-scope PNU rejection, opt-in recorded fallback retaining
the live error and scope, Site identity/version conflicts, reference-layer promotion
rejection, and field provenance completeness. No real API acquisition was run for B1;
the live pathway was exercised with R3 bodies and mocked network transport.

## X1/DEV2 and merge assessment

Available main now contains C1, DEV1 offline Finance replay and CI, but no
Atlas/Screening/X1/DEV2 application consumer.
Notion X1 and DEV2 are still pre-implementation and leave detailed shared schemas open.
`consumer.atlas_screening_input`, schema and fixtures are proposed mock-backed seams.
They demonstrate missing/stale/error propagation and Site identity/version checks;
they do not demonstrate completed downstream UI or end-to-end integration. The
DEV1 code on updated main has C1/Finance adapters, not an adopted Atlas consumer.

The initial review kept B1 draft pending actual consumers. The user's subsequent
scope decision explicitly supersedes that hold: B1 independently owns the adapter,
versioned evidence contracts, modes, fixed snapshots/fallback and offline tests;
X1 owns actual contract adoption/cross-object regression; DEV2 owns product wiring,
visible states and end-to-end regression. Consumer adoption remains open in those
tasks, not a B1 completion prerequisite. B1 may be marked complete only after
current-main review, required checks and successful PR #9 merge.

R3 still owns independent public-data accuracy/coverage, official project boundary
and PNU population, missing six lookups, zoning overlap legal meaning, unknown source
reference dates, service operation/licensing and blocked transaction access. Nothing
here establishes legal pass, market value, development revenue, or full Gocheok4
coverage. Those are separate source/consumer dependencies, not a new B1 validation
campaign. R3 PR #1 is unchanged and must not be merged by this work.
