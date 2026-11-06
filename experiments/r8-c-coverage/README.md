# R8-C — measured catalog coverage and applicability

Executed 2026-11-06 UTC. [Task / DoD](https://app.notion.com/p/410fdcc06fc7815ebfb0cffb5022d094).
This is the executed report, reproduction guide and downstream evidence packet.
It does not change P8 policy, R8-A architecture, legal activation or the November 17 Alpha.
The additional source-format requirement is integrated below. The original nationwide
reference scan predates that requirement; it is not retroactively called a format-informed
official-boundary extraction. A completed format preflight now gates future national scans.

## Ownership and frozen inputs

- Branch `experiment/r8-c-coverage`, stacked base `experiment/r8-a-api-transfer`.
  R8-A [PR #26](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/26) is unmerged.
  Exact base commit: `bfeefcf820d4eaf125a79675cbc4842e76abba6f`.
  Latest main inspected: `73718035e564493cf56ffc055bb14a8c2b8c6eff`.
  No upstream source files are copied or reimplemented. Retarget only after upstream merge.
- Owned changes: this directory, `.github/workflows/r8-coverage.yml`, and extensions of
  the existing R8-A `reports/error_feedback.json` / `ERROR_FEEDBACK.md` only.
- Reuse R6 `validate.parse`, `load_review_registry`, canonical raw CSV, source manifest,
  exact Seoul crosswalk and independent historical reviews. Reuse R8-A `request`,
  `read_env`, service-specific keys, `transfer`, `parcel_check`, geometry/CRS/overlap and
  same-version parcel-set checks. B1 field/evidence contracts stay unchanged.
- Source snapshot: **2026-05-18, 1,566 rows**, seven original fields, CP949, 123,933 bytes,
  SHA256 `0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6`.
  The versioned source is already at `../r6-nationwide-catalog/raw/molit.csv`;
  [source_manifest.json](source_manifest.json) points to it. No duplicate CSV is created.
- Population retains every source row, original jurisdiction, five raw type labels,
  seven raw stage labels, operator and units (including missing values). The five raw
  types map to P8's three broad families only for sampling; raw labels are never replaced.
  These rows are not a census of all current redevelopment or investable opportunities.
  가로주택정비/소규모재건축/소규모재개발 are `catalog_not_covered`, not failed requests.

## Separate stage measurements

Rates below are observed evidence coverage under the declared method, **not estimated
national accuracy**. Success at one stage never fills a later stage. `failure` means
the declared matching/validation operation failed; it does not necessarily mean HTTP
failure, data absence, or incorrect ground truth. `blocked` means a known prerequisite
is missing; `untested` means no designated expensive verification was undertaken.

| Independent stage | Eligible denominator | Success | Failure | Blocked | Untested | Conditional pass | Catalog evidence coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Catalogued | 1,566 | 1,566 | 0 | 0 | 0 | 100% | 1,566/1,566 = 100% |
| Official source project ID matched | 1,566 | 5 | 5 | 1,556 | 0 | 0.3193% | 5/1,566 = 0.3193% |
| Vicinity cadastral geometry + complete attribute response | 3 | 3 | 0 | 1,563 | 0 | 100% | 3/1,566 = 0.1916% |
| Official urban thematic reference object reviewed | 1,566 | 3 | 1,536 | 27 | 0 | 0.1916% | 3/1,566 = 0.1916% |
| Independently verified official boundary + publication version | 5 holdouts | 0 | 0 | 5 | 1,561 | 0% established | 0/1,566 established |
| Same-version complete incorporation PNU set | 5 holdouts | 0 | 0 | 5 | 1,561 | 0% established | 0/1,566 established |

Denominator definitions:

- ID/thematic: all catalog rows are eligible for the exhaustive evidence audit and
  conservative exact-name diagnostic. Only ten ID rows have review dispositions;
  five successes/ten reviewed is a selected review rate, not national match precision.
  Three inherited Seoul IDs are dated R6 reviews; two new holdout source IDs are reviewed
  against official Incheon/Seoul pages. Four inherited conflict rows and one new type/name
  conflict remain failures. Historical identity is not current legal verification.
- Cadastral: three frozen holdouts supply an unambiguous official-vicinity address.
  Exact `addr` WFS responses provide the PNU; no PNU is constructed from a project name.
  The three PNUs have valid geometry and full first-page attribute counts (11, 5, 12).
  One sample parcel per project does not establish full membership or parcel accuracy.
  Coverage across the five selected holdouts is 3/5; conditional acquisition is 3/3.
- Boundary/PNU: five frozen holdouts are the eligible expensive audit population;
  absence of their required evidence is blocked, not measured boundary/PNU inaccuracy.
  The remaining 1,561 are explicitly untested. There is no national extrapolation.

Machine-readable outputs:

- [Coverage Matrix](reports/coverage_matrix.json): 1,566 rows, six independent stages,
  source-scoped identity, evidence levels/times, reasons and P8 applicability.
- [Summary and sample rates](reports/summary.json).
- [Regional/type/stage summaries](reports/coverage_summaries.csv): separate province,
  raw type, raw project stage, and **province × district × type × stage** cells, each
  with independent denominators, success/failure/blocked/untested and both rates.
- [Row-level Failure Matrix](reports/failure_matrix.json) and
  [actual service Failure Matrix](reports/service_failure_matrix.json).
- [National request manifest](reports/request_manifest.json),
  [sample request manifest](reports/sample_request_manifest.json),
  [official sources](reports/official_source_manifest.json),
  [attachment attempts](reports/attachment_attempts.json), and
  [thematic scalar inventory](reports/thematic_inventory.json).

## National service execution and technical scalability

Before execution, R8-A's inspected official API specifications and key mapping were
reused. Current official API 106/51 pages were also fetched successfully and pinned
in the source manifest. NED urban WFS documents a **1,000 feature maximum**, latitude-first
EPSG:4326 BBOX and hits/results; no documented offset pagination was assumed. Land
attributes require PNU and support `pageNo`/`numOfRows` (maximum 1,000). The sample's
11/5/12 rows each equal totalCount, so additional pages were unnecessary. WFS exact
address requests return one feature each, below the ten-feature cap.

| Operation | Credential variable only | Actual outcome |
| --- | --- | --- |
| `https://api.vworld.kr/req/wfs` exact `addr` | `v_world_api` | 3/3 single matching parcels |
| `https://api.vworld.kr/ned/data/getLandUseAttr` | `v_world_api_ground` | 3/3 complete attribute responses |
| `https://api.vworld.kr/ned/wfs/getCtySpceWFS` | `v_world_api_legal` | 11 national successful/empty calls + 3 sample calls |

The frozen national envelope is XY `[124,32,132,39.5]`, layers dt_d027/28/29.
Root result returned 1,000 of **2,680** reported objects. Longest-axis spatial bisection
finished six leaf tiles with every leaf count below the cap and equal to its reported
total. There are **2,680 unique objects**, exactly matching the root reported total:
82 dt_d027, 354 dt_d028, 2,244 dt_d029. Six objects fail geometry validity; 2,674 are
computationally valid, which is not independent survey accuracy.

There were 12 national execution events: one local restricted-network transport denial,
followed by 11 actual successful/empty provider responses. One actual corrective retry
was retained. Serial concurrency=1, minimum interval=1 second, request ceiling=80,
subdivision depth≤6. Successful requests were reused through hash-verified checkpoints.
Offline replay makes zero calls. This shows scalable bounded retrieval of this service
snapshot, not automatic nationwide project-to-PNU onboarding or an SLA.

Request-generated GeoServer FIDs vary across tiles. A source ID alone is also not globally
unique. Deduplication uses layer + manage_no + src_objectid and canonical property/geometry
hashes (excluding transient FID), retaining conflicts. The 2,711 leaf occurrences become
2,680 unique objects with no conflicting canonical content. Root-total agreement adds a
source-internal completeness check; it does not establish completeness of the source itself.

Only **28/1,566 (1.7880%)** rows have exact whitespace-normalized name + province-code
candidates. Two independently reviewed aliases expand candidate-bearing rows to 30.
Three reviewed district/name/valid-geometry reference objects meet this study's stage 4.
The 1,536 matcher failures are **not failed API requests or proven unsupported projects**.
1,767 thematic objects lack `object_cn`; naming, lineage and source dates constrain recall.
Some codes start with `12`, whose historical/current administrative mapping was not
independently verified. Do not infer absent province data from current-prefix matching.

Account-specific quota/usage entitlement is not exposed by these responses. Documentation's
999,999,999 traffic figure is not an account quota measurement or commercial grant.
No live auth rejection, permission rejection, or quota exhaustion occurred. These error
paths have offline negative tests only. Urban commercial display/cache/redistribution
permissions remain unverified; raw polygons and official-document originals stay private.

## Frozen stratified sample and holdout report

[protocol.json](protocol.json) was fixed **before** R8-C API outcomes. Five P8 macro-region /
type / stage cells were chosen, then the smallest SHA256(`r8-c-v1:<source_row>`) in each
cell selected one row. Known G1/R6/R8-A cases were excluded. Exact eligible cell sizes
after exclusions: 5, 96, 15, 182, 32. No failed case was replaced. All three macro regions,
type families and stage groups appear across these five cells; this is not a full 3×3×3
design or a national probability sample. Other regional/type/stage combinations remain
untested for expensive independent evidence. Source-stage conflicts are observations,
not grounds to relabel the original stratum.

Official-source inspection produced [sample_inputs.json](sample_inputs.json) before parcel
queries. It records explicit source URLs, accepted aliases, district codes and reasons
to omit a query. The sample result pins both protocol and sample-input hashes.

| Catalog row / project | P8 stratum | Official-ID success | Vicinity parcel/attributes | Reviewed reference object | Boundary/full PNU |
| --- | --- | --- | --- | --- | --- |
| 1481 구월3동주거환경개선사업 | Other capital / improvement / early | BARA_0000000000524 | Retrieved, 11 attributes | Supported | Blocked / blocked |
| 447 원대2 | Noncapital / improvement / early | Conflict with 원대2가 redevelopment | Blocked, no substitution | Not verified | Blocked / blocked |
| 1443 송도영남아파트 | Other capital / reconstruction / construction | No source project ID established | Blocked, official page lacks unambiguous address | Supported | Blocked / blocked |
| 691 괴정7(재개발) | Noncapital / redevelopment / approval | Dated notice identified; no project ID established | Retrieved, 5 attributes | Supported | Blocked / blocked |
| 1317 방배임광3차 | Seoul / reconstruction / early | 650900001379Z39 | Retrieved, 12 attributes | Nearby thematic geometry retrieved; exact reviewed object name not established | Blocked / blocked |

Sample IDs=2/5; vicinity acquisition=3/3 eligible (3/5 selected); reviewed reference
objects=3/5; verified boundary=0/5; verified complete PNU=0/5. All three vicinity parcels
have positive-area intersection with a returned thematic object, approximately 100%,
100% and 99.92%. These computational overlaps do not certify legal membership.
See [sample_measurements.json](reports/sample_measurements.json). Independent positional,
area, full membership and present-day legal accuracy remain **not_measured**.

## Source Format × Jurisdiction × Verification Capability assessment

The assessment inspected **22 real source objects**, including byte-pinned G1/R7/R8-A
originals and nine bounded new format-discovery operations: three public directory/map
routes, five alternative official attachment GETs, and one explicit target GML response
on an already measured holdout bbox. No second nationwide extraction was performed.

- [Jurisdiction capability matrix — CSV](reports/source_format_jurisdiction_matrix.csv)
  and [JSON](reports/source_format_jurisdiction_matrix.json): **187 rows**, 17 provinces
  × 11 source-family/format pathways. Includes actual availability, MIME, CRS, parser,
  automation potential, limitations, absence status and manual effort estimates.
- [Format × jurisdiction × stage coverage — CSV](reports/format_stage_coverage.csv)
  and [JSON](reports/format_stage_coverage.json): **1,404 cells**, 13 formats ×
  (17 provinces + overall) × six independent stages. Each has catalog and eligible
  denominators, numerator, success/failure/blocked/untested and conditional/catalog rates.
- [Actual file/response inspections](reports/format_inspections.json),
  [requests](reports/format_discovery_requests.json),
  [route failures](reports/format_discovery_failure_matrix.json),
  [visual review and positional limits](reports/format_visual_review.json), and
  [selected future strategy](reports/format_strategy.json).

| Actually inspected source | Actual format / geometry | Verification boundary |
| --- | --- | --- |
| NED dt_d027/28/29, national representative leaf | GeoJSON, explicit EPSG:4326, polygon coordinates and source IDs/dates | Existing R8-A validators reused; notice/current legal effect still independent |
| NED explicit GML2 request, frozen row1317 bbox | GML dt_d029, actual srsName and coordinate geometry | Same source, one bbox, not independent official-boundary or nationwide GML accuracy |
| R8-A default response to ignored GetCapabilities | GML, EPSG900913, **dt_d022/23/24**, 1000 features | Non-target planning layers: format evidence only, never redevelopment coverage |
| Exact cadastral / land-use attributes | GeoJSON polygons / JSON landUses metadata | Generic cadastral polygons and attributes do not define a redevelopment boundary |
| G1 OA-22712 two official archives | SHP + SHX/DBF/PRJ, CP949, EPSG5174; 2585/2776 source records | Gocheok control has null notice/drawing IDs; KOGL4 restrictions and currentness remain; no geometry redistribution |
| Goejeong7 original notice | 14-page PDF, outlined glyph/table vectors; map page14 has30 images | Vector primitives are not necessarily boundary vectors; actual notice limits attached map to reference use |
| Imgwang3 original notice / decision map | 19-page mixed PDF / 1597×1107 JPG | Native text/table paths differ from map imagery; filename 395 vs notice/PDF385 conflict not resolved |
| Songdo Yeongnam amendment | One-page text/table PDF | Administrative management-plan amendment, not a geometric boundary source |
| R7 Yeongtong2 changed drawing | One-page raster PDF, one embedded image, zero text/line/curve/rectangle objects | Scale1:1500 is not CRS or independent georeferencing; zone/facility lines must remain distinct |
| Goejeong7 separate decision drawing | 1766×2500 JPG | Pixels/labels/scale are reference imagery, not georeferenced legal polygons |

All **five previously failed official originals are now acquired**: generic MIME
`application/download;charset=Windows-31J`, actual magic/structure **three PDFs + two JPGs**.
The R7-observed `DownloadBig.jsp` EUC-KR GET succeeds5/5. Original `FileDownload.do` POST
HTTP500 observations remain true for those operations; the cause of that handler failure
is still unknown. No longer describe these five originals as missing. Acquiring them
does not resolve CRS, currentness, the conflicting publication version or full schedules.

The inspected Eum SHP directory is **land-use zoning**, not evidence that its shapes are
redevelopment boundaries. It was not substituted into the catalog. Two other directory/map
URLs returned404; these are route-specific failures, not provincial or national absence.
No inspected source confirms jurisdiction-wide absence of suitable authoritative vectors.
WMS, GeoPackage, PNG and other regional SHP access remain explicitly **not_tested**;
there is no actual file justifying a new production parser/adapter for those pathways.
WMS would provide rendered images, not feature coordinates or legal-boundary proof.
R8-A's JSON-oriented feature classifier labels a valid GML envelope `invalid_schema`;
the format inspector separately confirms actual GML geometry. This is a parser-envelope
limitation, not authentication failure or provider data absence. No extra GML adapter
is needed while the existing target GeoJSON path works.

Coverage attribution is format-conditioned, not a partition to sum across formats:
GeoJSON contributes3 cadastral and3 reviewed reference-object successes; XLSX contributes
3 dated source-ID successes and official HTML2. Newly acquired PDF access covers3 catalog
rows, JPG2; the reused raster PDF covers1 (R7 row26), and SHP control access1 (G1 row806).
These extra reused sources are not new independent holdouts. All formats still establish
**zero official-boundary/full-PNU successes**. File availability is reported separately.
GeoJSON cadastral eligibility is the three official-address cases; urban matching uses all
1566 rows; HTML ID eligibility is the sampled/inherited HTML-reviewed rows; XLSX eligibility
is the644 Seoul rows; document/SHP boundary eligibility is the linked inspected file rows.
Outside assigned format eligibility is untested in this table; global blocked counts remain
in the canonical Coverage Matrix. GeoJSON geometry acquisition still requires its JSON
attribute companion; neither format alone supplies an official boundary.

Vector extraction evaluation found that PDF paths can be glyph outlines, table rules or
frames. The inspected map pages use image objects; no semantically isolated, georeferenced
official boundary path was established. Raster georeferencing/parcel alignment has **0
independent control points and0 withheld check points**. Positional RMSE, maximum error
and parcel-alignment accuracy are `null/not_measurable`, never zero. Frame coordinate
labels, DPI, scale bars, CRS roundtrip and agreement with the same provider's one parcel
do not provide independent positional truth. No boundary was traced or synthesized.

If independent same-version evidence is later obtained: an affine fit requires at least
three noncollinear controls, plus the declared four independent withheld check points for
error evaluation; report per-point residuals, RMSE/max error and source/version. No accepted
meter threshold is invented. Any extracted boundary remains **reference geometry** until
independently verified against official evidence and the existing P8 gates.

Manual intervention estimates are engineering estimates, **not observed labor**:15–45
minutes/case for native vector identity/version setup;30–120 for document/image semantic
inspection and georeferencing setup after access. Missing independent controls, versions
or rights can make effort unbounded. No national labor total or accuracy extrapolation.

The selected strategy is **native vectors first, reference-only**. Independently current
notice-linked authoritative vectors take precedence if actually obtained; existing
GeoJSON/GML/SHP remain dated reference evidence. Image extraction and nationwide
authoritative-boundary extraction stay disabled. Existing R8-A transport/validators and
G1 SHP handling are reused; new code inspects evidence, not a duplicate acquisition or
legal validation engine. `measure.py scan` requires a matching semantic assessment/visual
review hash and a non-promoting strategy before any future live national request.

## Failures, actual corrections and remaining uncertainty

The maintained [R8-A Error & Feedback Register](../r8-api-transfer/ERROR_FEEDBACK.md)
now has R8C-01…16 entries in the same validated schema, preserving all 15 R8-A entries.
Each contains sanitized operation/parameters/time/status, actual retests, confirmed
cause versus hypothesis, fallback, limitation and explicit user action. The failure
matrices link to this single register.

- Local network denial recovered through permitted execution; it was not a provider outage.
- An empty sea response legitimately has `crs=null`. Initial local orchestration raised
  AttributeError; the empty branch was fixed and successful checkpoints reused. Nonempty
  missing/conflicting CRS still fails closed. Local exception time was not separately
  instrumented; exact source request times remain available, with no invented timestamp.
- Six source polygons have self-intersections. Deterministic replay reproduces them.
  No automatic repair or synthetic legal boundary is introduced.
- **Five original attachments across three holdouts return HTTP500 twice each** (10 POSTs).
  Their notice HTML succeeds. The underlying provider cause is unknown; shared HTML/hash
  is not proof of a national outage. Actual municipal archive alternative for Busan failed
  transport, while historical Eum HTML succeeded. Source-format follow-up recovered all
  five files through the observed alternative GET path; original-route errors remain.
- 원대2 housing-environment vs 원대2가 redevelopment remains an identity/type conflict.
  임광3차 HTML/PDF 2025-385 vs JPG filenames 2025-395 remains a version conflict.
  괴정7's observed thematic reference uses 2021-457; a later official 2025-48 amendment
  was located but its bytes/current geometry were not obtained. No silent temporal repair.
- Current complete schedules, parcel split/merge lineage, official effective dates and
  source-to-current district-code mapping are missing. Exact next evidence: dated official
  boundary with CRS/coordinates and nonpersonal complete incorporation schedule carrying
  the same notice version, followed by the existing R8-A set/geometry comparison.

No immediate user action is required for this bounded research. Continued official-data
acquisition needs independent current-version vectors/controls and complete nonpersonal
parcel schedules, rather than repeating the five now-successful original downloads. Production needs the
account owner's approved per-service quota/domain and display/cache/commercial terms to I2.
No external contact, paid quota change or product permission approval was performed.

## Applicability and handoff

| P8 category / gate | Supported evidence and remaining limit | Existing owner |
| --- | --- | --- |
| candidate-only | 1,566 source-dated rows; no present-day investment-opportunity assertion | B1/X1 acquisition and snapshot identity; DEV2 dated catalog UX |
| reference-spatial | Three reviewed reference objects; three vicinity parcel diagnostics (overlapping, different evidence populations). Rights/currentness still pending; not automatic product serving | B1/X1 reference evidence; DEV2 discrepancy/unknown/date display |
| official-boundary-verified | 0/5 selected, 1,561 untested; authoritative geometry/version independence missing | B1 source evidence; X1 version binding; I1 integration |
| full-PNU-verified | 0/5 selected, 1,561 untested; same-version complete nonpersonal schedule missing | B1/X1 set/lineage contract; I1 consistency |
| operationally permitted / product-ready | Neither established; commercial rights, approved quota, actual UI/E2E/release remain unverified | I2 rights/release, I1 E2E |

Technical executability, availability of source bytes, official legal verification,
operational permission and product readiness are independent fields in the matrix.
No output promotes a reference polygon into a legal boundary. Product geometry,
complete parcel_ids and legal_site_area remain null; legal verdict `needs_expert`, rules OFF.
No B1/X1/DEV2 product functionality is implemented here. R8-B law applicability and
R9 financial/PF modeling are separate and do not block this measurement or Alpha.

Separate conclusions:

1. **Technical scalability:** bounded national thematic retrieval is demonstrated, including
   truncation, subdivision, source-total reconciliation, deduplication and zero-call resume.
   Automatic catalog-to-PNU onboarding is not demonstrated.
2. **Catalog coverage:** 1,566/1,566 accounted for; five dated IDs, three vicinity geometry/
   attribute results, three reviewed reference objects established. National completeness unknown.
3. **Official boundary coverage:** no selected holdout independently verified; exact failures
   and same-version source gaps retained. No national accuracy estimate.
4. **Complete PNU coverage:** no selected holdout verified; sample parcel success supplies
   no complete-membership evidence. All other records remain transparently untested.
5. **Operational readiness:** research-only; not production-ready or commercially approved.

## Reproduce and validate

Python 3.12; from repository root. No actual key file or raw source polygons are committed.
Example variables in the existing private environment file (names retained, placeholders only):

```dotenv
v_world_api=REPLACE_WITH_EXISTING_WFS_CREDENTIAL
v_world_api_ground=REPLACE_WITH_EXISTING_LAND_ATTRIBUTE_CREDENTIAL
v_world_api_legal=REPLACE_WITH_EXISTING_URBAN_THEMATIC_CREDENTIAL
```

```powershell
python -m pip install -r requirements-dev.txt -r experiments/r8-api-transfer/requirements.txt
$env:PYTHONPATH=(Get-Location).Path
New-Item -ItemType Directory -Force .test-tmp | Out-Null
$env:TEMP=Join-Path (Get-Location) '.test-tmp'
$env:TMP=$env:TEMP
python -m unittest discover -s experiments/r8-c-coverage/tests -v
python -m unittest discover -s experiments/r8-api-transfer/tests -v
python -m unittest discover -s experiments/r6-nationwide-catalog -p test_r6.py -v
python -m unittest discover -s experiments/g1-official-boundary/tests -v
python -m pytest tests -q -p no:cacheprovider
python -m compileall -q experiments/r8-c-coverage
python experiments/r8-c-coverage/measure.py report
```

Actual results: R8-C original15 plus8 format contracts =23 tests passed; R8-A23,
R6 11, G1 9 and root138 were verified in the previous CI; the expanded CI runs them again.
B1/B2/X1 root suite 138 passed. Existing R8-A register test separately passed after the
register extension. Root suite required local loopback permission; initial restricted
R8-A temp-directory errors were resolved by a worktree-local TEMP/TMP, and an initial
root collection failure was resolved by explicit PYTHONPATH. These were environment
failures, not synthetic evidence of a live service problem. Compile passed.

The new stacked-base-compatible CI runs these offline contracts and asserts that
regenerating the public matrices creates no diff. It performs no live acquisition.
It additionally rebuilds the source-format matrices/strategy from sanitized inspections.
The first CI passed every test but caught Git's line-ending normalization of the
already-frozen Windows protocol. `protocol.json -text` now preserves its exact original
bytes/hash across platforms; no holdout selection, observed input or response was changed.
Fixtures combine independent synthetic denominator/geometry/empty/error/version/cache
oracles and recorded source scalar counts. Offline tests do not certify legal accuracy.

Authorized live rerun (adapt private env path; creates a *new* dated observation):

```powershell
python experiments/r8-c-coverage/measure.py scan --live --env-file ../../.env --private-dir .test-tmp/r8-c/national-new
python experiments/r8-c-coverage/samples.py --live --env-file ../../.env --private-dir .test-tmp/r8-c/samples-new
python experiments/r8-c-coverage/review_sources.py --live --private-dir .test-tmp/r8-c/official-new
python experiments/r8-c-coverage/review_sources.py --live --attachments --private-dir .test-tmp/r8-c/official-new
```

Keep the committed protocol: **do not run `freeze` again** or replace failed holdouts.
`freeze` refuses overwrite. New live observations overwrite public scalar reports;
preserve prior reports on their versioned branch first. Fresh data is not an exact replay
of this observation. Bounded failure retry is explicit `--retry`; successful calls are
never repeated. Authentication/permission/quota stops national acquisition. An orphan
private response without a checkpoint is preserved and refuses overwrite rather than
being silently re-requested. Actual provider Retry-After/account quota is not measured;
the runner stops instead of attempting to exhaust it.

Exact private replay (requires original hash-pinned private captures):

```powershell
python experiments/r8-c-coverage/measure.py replay --private-dir .test-tmp/r8-c/national
python experiments/r8-c-coverage/samples.py --private-dir .test-tmp/r8-c/samples
python experiments/r8-c-coverage/measure.py report
```

Public matrix rebuild needs no keys/private geometry; full geometric replay requires
privately retained matching source bytes. Missing private evidence is not substituted.
Final code CI / PR / task closure are recorded on the existing R8-C Notion page.
**Do not merge or enable auto-merge without explicit user approval.**

Source-format reproduction (no raw originals committed):

```powershell
python -m pip install -r experiments/r8-c-coverage/requirements-formats.txt
python experiments/r8-c-coverage/discover_formats.py --live
python experiments/r8-c-coverage/discover_formats.py --live --probe-gml --env-file ../../.env
python experiments/r8-c-coverage/formats.py inspect
python experiments/r8-c-coverage/formats.py build
```

`inspect` reuses private G1 files at the main checkout's `tmp/g1-research`, R7's inspected
files in `.r7-work/experiments/r7-data-purity`, R8-A's original private discovery response,
and R8-C's existing sample/national checkpoints. Pass `--g1-raw`, `--r7-dir`,
`--r8a-private` or `--private-dir` for other storage locations. Every original is hash-checked.
Missing originals are a disclosed replay limitation, not permission to synthesize a file.
`formats.py build` requires public reports only and makes zero network calls. The selected
future strategy is generated **after** the completed inspection, never backdated.
