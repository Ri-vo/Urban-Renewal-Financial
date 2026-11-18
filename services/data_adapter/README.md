# B1 data adapter v1

Library and JSON CLI for Atlas/Screening, based on R3 commit
`0897c9b2bb1abd2836e262c708df1869ca38680d` (Draft PR #1, still held).
Branch base main: `0442c66` (C1 merge plus CI). During B1 execution, main advanced to
`5d8380b` with DEV1's C1/Finance replay; its runner and integration code were inspected.
No Atlas/Screening implementation, X1 schema implementation, or DEV2 consumer exists
there. DEV1 does not implement an Atlas consumer. This package provides
an explicitly proposed seam and executable contract tests, not completed UI/Finance integration.

## Run from repository root (Python 3.12+)

```sh
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt  # tests only
python -m services.data_adapter --mode mock --now 2026-11-05T10:00:00+00:00
python -m services.data_adapter --mode recorded --source sites --now 2026-11-05T10:00:00+00:00
python -m services.data_adapter --mode recorded --source buildings --now 2026-11-05T10:00:00+00:00
python -m services.data_adapter --mode recorded --source parcels --now 2026-11-05T10:00:00+00:00
python -m services.data_adapter --mode recorded --source zones
python -m services.data_adapter --mode recorded --source land_use
python -m services.data_adapter --mode recorded --source market
python -m unittest discover -s tests -v
```

Fixed `--now` and the pinned release produce identical snapshots. Default time is UTC now.
Recorded requests never access the network. `mock` returns a synthetic Site with assumed
values (including explicit numeric zero) and unknown parcel/geometry; other mock sources
are explicitly unsupported. It never relabels R3 observed samples as synthetic.

Live access requires `--enable-live` and credentials provided through the process environment:
`DATA_GO_KR_SERVICE_KEY`, or `VWORLD_API_KEY` and the user's registered `VWORLD_DOMAIN`
(R3 used `http://localhost`). Do not put keys in command arguments, fixtures, or output.
The portal key is decoded once as in R3 before requests encodes the query. No `.env`
is read implicitly. Endpoints are fixed HTTPS; no supplied URL is fetched.

```sh
python -m services.data_adapter --mode live --source buildings --enable-live
python -m services.data_adapter --mode live --source parcels --pnu 1153010600100010003 --enable-live
python -m services.data_adapter --mode live --source buildings --enable-live --fallback
```

Only R3's bounded building query (11530/10600, first page, 10 rows) and explicit PNU
WFS query (EPSG:4326, 10 max features) are live operations. Other sources return
`unsupported`; they do not trigger acquisition. Live transport is bounded by R3's
10s connect/30s read timeouts, with no retries. Sanitized capture uses a private
temporary directory deleted on exit; there is no persistent live cache. Set `TMP`
and `TEMP` to a writable local directory if your Windows environment requires it.
No new external API calls were performed for B1 validation: live paths are exercised
through the same acquisition function with mocked transport/recorded response bodies.

## Interface and schema

```python
from services.data_adapter.service import DataService
from services.data_adapter.consumer import atlas_screening_input

service = DataService(now='2026-11-05T10:00:00+00:00')
response = service.query('sites', mode='recorded')
seam = atlas_screening_input(response)
```

`query(source='sites', mode='mock', query=None, expected_source_version=None)` returns
JSON-compatible `b1-data-v1`. Unknown source/mode or queries in fixed snapshot modes
raise `ValueError` (caller programming error). Remote failures return service states.
`DataService(enable_live=False, fallback=False, max_age_days=30,
reference_max_age_days=180, now=None)` configures transport and freshness.

See [schema.json](schema.json) for the JSON Schema (Draft 2020-12),
[r3_imports.json](r3_imports.json) for exact per-file import provenance, and
[VALIDATION.md](VALIDATION.md) for results and boundaries.
The follow-up scope/merge review and current-main regression results are in
[REVIEW.md](REVIEW.md) and [archived review results](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/d495398392d7189924ad128ebbc2ce16bc5c81e6/services/data_adapter/evidence/review-results.json).

| Object | Fields and meaning |
| --- | --- |
| Response | contract_version, source_version, source, mode, state, records, duplicates, freshness, limitations, snapshot_id |
| Site | site_id (internal OA CODE or mock ID, never PNU), version (content SHA), fields (DataEvidence-wrapped values) |
| FieldValue | value + evidence; null is unknown, numeric zero is retained |
| DataEvidence | status observed/derived/assumed/unknown; source_id/URL; reference_date; retrieved_at; spatial_scope; unit; transformation_version; source_version; source_record_id; original and saved body SHA; limitations |
| Reference record | Building fields or feature_id/PNU/geometry/CRS + provider properties, each wrapped with evidence. Source-level scope is legal-dong first page or bounded reference lookup, never official site membership |
| Freshness | retrieval current/stale/unknown; reference current/stale/unknown. Null source date stays unknown; crtnDay is a record creation date, not as_of |

Metadata such as IDs/versions and service diagnostics are structural, not observations.
Every returned domain value has evidence. Geometry is one atomic GeoJSON value with
shared provenance for its coordinates. Raw provider properties retain source names;
unestablished units remain null (not a guessed conversion). `housing_sale=835` is
the statistical category, never renamed general-sale. Site area, authoritative rule,
land price and development revenue remain null. The observed cadastral PNU is a
provider assertion; building PNU remains derived even after a lookup matches.

## State and fallback contract

| State | Meaning |
| --- | --- |
| ready | Parsed bounded response, not complete site coverage |
| empty | Legitimate source 0 records; `records=[]`, never no-rule or no-risk |
| partial | Duplicate provider identities removed (first retained), or partial source failures; diagnostics preserved |
| missing_fields | Parsed records missing required PK/PNU/geometry/area components; nulls retained |
| auth_error | HTTP401/403 or known R3 service authentication error |
| timeout | requests Timeout or provider timeout code05 |
| malformed_response | Invalid/truncated response or missing response envelope/count |
| source_failure | Other HTTP/service/transport failures, scope mismatch, or storage error |
| stale | Nonempty recorded data beyond configured retrieval/reference age |
| version_changed | Pinned release hash/contract mismatch or caller's expected source version conflicts |
| disabled / unsupported | Network not enabled/missing registered domain, or operation not implemented |

Freshness is orthogonal: an empty result can be stale. `issues` preserves simultaneous
stale, missing and duplicate conditions. Unknown totals stay null. Recorded parcel
`lookups` retain all nine outcomes (3 nonempty/6 empty); overlapping zoning features
are not collapsed by name or converted into a legal rule.

Fallback is opt-in and appears only as a separate `fallback` result. The live error,
mode, null records and original recorded timestamps are retained. It is never mock.
For explicit PNU lookups only that PNU's recorded records are eligible. No cached match
returns `missing_fields`/null, never a new legitimate live zero result.
Fallback is a pinned immutable release, not a refreshable cache. Source errors do not
update it. SHA-256 guards recorded bodies/manifests/processed samples; an intentional
update needs reviewed provenance and tests. Source version labels identify the R3
recording release, WFS1.1.0 or the unversioned building service. Upstream semantic drift
without a version declaration cannot be proven absent; parsing guards fail closed on
unrecognized envelopes, while missing optional fields remain unknown.

## X1/DEV2 handoff and hold

`consumer.atlas_screening_input` checks the contract, expected Site identity/version,
field evidence and mock status. It returns `needs_data`/`needs_expert`, never a legal
pass. Representative JSON fixtures under `tests/fixtures/b1` demonstrate Mock, Recorded,
empty, missing, stale, auth and fallback outputs. There is no automatic feed into C1's
legal site area or DEV1's prices. C1's site/plan/version/units/null invariants are
compatible in principle; downstream schema adoption remains X1/DEV2 work.

B1 is independently deliverable when its versioned adapter, evidence schema, fixed
recorded release, supported modes, failure/fallback states and mock-backed handoff
contracts are verified, current-main regression/CI passes, and PR #9 is merged.
The user's subsequent scope decision transfers actual consumer integration and
end-to-end regression to X1/DEV2; these are not prerequisites for B1 completion.
X1 owns schema adoption and cross-object identity/version/unit/state regressions.
DEV2 owns real Atlas/Screening wiring, user-visible mode/error/stale/fallback handling,
and the Site-selection → Plan → Finance end-to-end demonstration. Both retain an
explicit dependency on B1's versioned contract/fixtures and R3's source limitations.
R3's legal/operating restrictions, official site boundary/PNU population, six unmatched
lookups, polygon overlap interpretation, source dates, and market access remain external
dependencies. Do not merge R3 PR #1 or change its historical validation evidence.
