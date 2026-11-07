# R8-A — API-first spatial/PNU transfer research

Task: https://app.notion.com/p/410fdcc06fc781f4abe6c3c99f08e293
Umbrella R8: https://app.notion.com/p/410fdcc06fc781c88336e39742ab5cff
Separate R8-B: https://app.notion.com/p/410fdcc06fc7813d96e4c3e1a8c0c862

## Operational error and feedback tracking

[Error & Feedback Register](ERROR_FEEDBACK.md) is the maintained operational report,
backed by `reports/error_feedback.json`. It records 15 material issues or explicitly
untested scenarios: exact API operations/timestamps/key variable names, sanitized
parameters/status/provider codes/excerpts, reproducibility, confirmed causes versus
hypotheses, fixes/retests, fallback and exact user action. Historic local tool errors
without captured timestamps are explicitly disclosed; later retests are timestamped.
No untested service is labeled failed. The only current executed provider failure is
the Eum attachment pair (HTTP500 reproduced twice each); unmet evidence claims are
BLOCKED rather than invented API failures. No user intervention is required for R8-A.

Maintain the JSON after each material discovery; `python experiments/r8-api-transfer/feedback.py`
validates states and regenerates the readable report. R8-A Notion carries milestone
progress/decisions and a direct link to this report. No credentials or raw polygons
are included. `reports/validation.json` records the final timestamped 23-test run.

## Owned scope and decisions before PR

- Owned diff: `experiments/r8-api-transfer/**` and `.github/workflows/r8-spatial.yml` only.
- Upstream: main `b9feda1af5ab4de612befe7c80ee16566862327a`. Reuse B1 `field`,
  `feature_items`, R3 `pnu`, `classify`, `redact`; import R6 `validate.parse` directly.
  B1 field JSON Schema remains unchanged. Root B1/B2/X1 tests verify compatibility.
- G1's dated three-parcel evidence and CRS/rights restrictions are regression context;
  this run re-queries only its 148-1 control. R7's historical Seoul/Suwon/Cheongju
  evidence and HTTP500 failures remain closed research, not newly claimed R8 output.
  Read R6, R7, G1, P8, Product Spec/shared contract and execution policy in Notion.
- Gate: offline negative/regression/contract tests, compile, root compatibility, CI,
  no secrets/raw source polygons, no rule activation. No shared product contract change.
- Downstream: B1 owns production acquisition; X1 snapshot/identity consumption; B2/RG1/RG3
  legal rules; DEV2 reference display; I1 E2E and I2 serving rights/release. R8-B owns
  law API approval/credentials, full legal text and quantitative applicability.
- **Do not auto-merge.** Report technical readiness; no legal activation or release.
  R8-A has its own completion criteria; umbrella R8's long-term legal objective stays
  open. November 17 Alpha is not blocked; November 27 R8 deadline is unchanged.

## Executed result, 2026-11-06

One common pipeline ran for Gocheok control and **two previously unseen jurisdictions**,
Daejeon/Jung-gu (redevelopment) and Busan/Suyeong-gu (reconstruction). `holdouts.json`
was fixed before transfer calls. This is purposive transfer testing, not a representative
national sample. There was no replacement of a failed parcel or tuning to obtain overlap.

| Observation | Gocheok control | Daeheung 2 holdout | Namcheon 2 holdout |
| --- | --- | --- | --- |
| Exact PNU cadastral response | 1/1 | 1/1 | 1/1 |
| Valid parcel polygon, explicit response CRS | 1/1 | 1/1 | 1/1 |
| Planning attribute rows / source total | 11/11 | 11/11 | 13/13 |
| Urban thematic response | 1 feature | 1 feature | 1 feature |
| Parcel/thematic positive-area intersection | ~100% | **0%, disjoint** | 100% |
| Verified current legal zone boundary | 0 | 0 | 0 |
| Verified complete current PNU population | 0 | 0 | 0 |

The holdout acquisition rate is 2/2 for each of cadastral, attributes and urban thematic
datasets; authoritative boundary and full membership validation are 0/2. JSON attributes
have **no geometry**. Current feed `lastUpdtDt=2026-10-06` is not a legal effective date.
Urban features report `last_updt_dt=2026-10-05Z`; documentation lists layer dt_d029
as 2026-11-05. Those are distinct metadata, not silently reconciled currentness proof.
PNU/geometry accuracy against independent surveys or complete schedules is `not_measured`.

Daeheung 2 is an important negative result: the exact cadastral response is only about
5.76 m² and disjoint from the returned dt_d029 polygon. Its query box intersects the
theme's extent; BBOX return does not establish positive polygon overlap. The historical
notice says "385-15 vicinity", not that today's exact parcel must be fully included.
Possible survey/vintage/partial-inclusion/source differences are **unresolved**, not
diagnosed from these two provider layers. Do not substitute nearby parcels, buffer the
geometry or repair this result into legal membership.

Gocheok's theme `manage_no=61100001153020140087UDT1000001001` and `ntfc_de=20140313`
are historical notice clues, not confirmation of the latest legal boundary. Daeheung
and Namcheon's `ntfc_de` are null. Their object names identify candidate thematic features,
but notice version, effective date and independent complete schedules are missing.

## Actual API/environment mapping

`reports/service_mapping.json` contains **names only**, 9 final bounded live probes and
9 initial discovery probes. Existing credentials were read without modification.

| Existing variable | Explicit selected service | Independent real verification |
| --- | --- | --- |
| `v_world_api` | `https://api.vworld.kr/req/wfs` (existing R3/B1 path) | capabilities + exact parcel queries |
| `v_world_api_ground` | `https://api.vworld.kr/ned/data/getLandUseAttr` | all 3 sample PNUs, 35 attribute rows |
| `v_world_api_legal` | `https://api.vworld.kr/ned/wfs/getCtySpceWFS` | all 3 observed parcel extents, dt_d029 geometry |
| `data_go_api` | existing R3 building service; not needed by this pipeline | not re-probed in R8-A |

All three VWorld variables were also accepted by all three tested services. This
observation does **not** authorize a shared-key fallback or prove permissions on other APIs.
Each service still uses its configured variable. The variable name `legal` here maps
to the spatial urban theme, **not** the unconnected National Law Information API.
No new credentials are needed for the executed spatial methodology. Authentication
rejection, domain/mapping rejection, request error, quota, permission, provider outage,
transport failure, malformed schema and successful empty results are distinct states.
No such live authentication rejection/outage occurred in the final matrix; error
classification was tested with explicitly synthetic negative fixtures.

Initial discovery limitation: generic `GetCapabilities` on the NED urban endpoint was
ignored and returned a default GML feature collection. It is **not** capabilities
success. R3's `invalid_schema` for valid NED `landUses` meant an unsupported envelope,
not an invalid credential. The final probes use the documented bounded parameters.
There were 18 mapping/discovery + 9 transfer service calls; no historical theme calls.

## Capability and response-field register

Official documentation, inspected text, URLs, acquisition file timestamps and SHA-256
are in `reports/source_documents.json`; actual request parameters/status/counts/hashes
are in `reports/request_manifest.json`. Source geometry remains private.

| Service / official specification | Request contract actually used | Observed fields and semantic boundary |
| --- | --- | --- |
| [Land-use attributes API 51](https://www.vworld.kr/dtna/dtna_apiSvcFc_s001.do?apiNum=51) / [15123973](https://www.data.go.kr/data/15123973/openapi.do) | exact 19-digit `pnu`, `format=json`, `numOfRows=100`, `pageNo=1`, mapped `key`, registered `domain=http://localhost` | `landUses.field`, total/page counts; `pnu`, `ldCode`, `ldCodeNm`, `regstrSeCode/Nm`, `mnnmSlno`, `manageNo`, `cnflcAt/Nm`, `prposAreaDstrcCode/Nm`, `registDt`, `lastUpdtDt`. Preserve 포함/저촉/접함 separately; no statutory ceilings or geometry |
| Official WFS GetCapabilities / DescribeFeatureType via existing R3/B1 | WFS 1.1.0 `lp_pa_cbnd_bubun`, exact OGC PNU filter, JSON, `srsName=EPSG:4326`, maxFeatures=10 | `id`, PNU/address components, `gosi_year/month`, jiga, MultiPolygon; response CRS explicitly checked. Price year is not geometry vintage |
| [Current urban thematic API 106](https://www.vworld.kr/dtna/dtna_apiSvcFc_s001.do?apiNum=106) | `typename=dt_d027,dt_d028,dt_d029`, documented latitude-first 4326 BBOX from observed parcel geometry, maxFeatures=100, `output=application/json`, `srsName=EPSG:4326` | `src_objectid`, `manage_no`, `last_updt_dt`, `src_signgu_code`, `spfc_dstrc_code/Nm`, `ntfc_de`, `object_cn`, `job_refrn_cn`, geometry. 3 returned features all dt_d029; dt_d027/28 lack independent positive controls |
| [Land-use vector API 50](https://www.vworld.kr/dtna/dtna_apiSvcFc_s001.do?apiNum=50) | specification inspected; not acquired because cadastral + urban vectors cover this test | dt_d154 is parcel-associated land-use spatial information, not independently authoritative redevelopment boundary |

The urban service's **actual official layer list** includes dt_d022/23/24, dt_d025
택지개발, dt_d026 토지구획정리, dt_d027 도시재개발, dt_d028 주거환경개선,
dt_d029 도시및주거환경정비, dt_d030 국민임대주택, dt_d031 토지형질변경,
dt_d032 개발제한구역, dt_d033 도시개발, dt_d034 도청이전. Only dt_d027/28/29 were
selected for this scope after inspecting the specification. General req/wfs capabilities
do not advertise dt_d029; their full observed list is `reports/wfs_layers.json`.
Do not infer nonexistence from that catalog; the separate NED service supplies it.

Provider portal 15123973 advertises nationwide coverage, free access and unrestricted
dataset license, but operational approval is separately reviewed and traffic depends
on provider policy. Documentation displays 999,999,999 daily traffic per operation;
this is a documentation figure, **not** measured account quota or a production grant.
Urban linked metadata's license field is blank. Commercial serving, caching and
redistribution rights remain unverified. This research exports scalar diagnostics
and selected noncoordinate attributes, no parcel/thematic polygons or restricted G1 SHP.

## Local datasets — separate sources

`reports/local_inventory.json` records schemas, exact hashes and observed coverage.

- `CH_D157_00_20261104.zip`: 184,020 bytes, SHA-256
  `123f0476fb1ecca7d7fa69574d680e3cec58db2206ed0263a6c3382e14eb866f`.
  One CSV `CH_D157_00_20261104.csv`, 1,204,712 bytes, CP949, 20 fields, 6,762 rows,
  4,953 distinct source identifiers, 1,215 rows with a closure date. B1 PNU syntax
  accepts 4,914 rows. 1,649 identifiers have historical closed-register flags
  8 (1,634 토지대장 폐쇄) or 9 (15 임야대장 폐쇄), consistent with their source labels;
  199 identifiers are empty. These are not silently corrected or discarded. Closed
  source records are not described as corrupt current PNUs. Source jurisdiction codes
  are retained as supplied.
  Internal data dates span **2026-10-23 to 2026-11-04**; filename date is an export
  label, not proof every row is a complete November 4 snapshot. CSV SHA-256 is
  `efe33096a8c181cc0ad154eebbf8800b15a86f44a74283f82c70987cd3269c0e`.
  [Official 15045904 source](https://www.data.go.kr/data/15045904/fileData.do) links to
  [VWorld dsId=13](https://www.vworld.kr/dtmk/dtmk_ntads_s002.do?svcCde=NA&dsId=13).
  Exact user download request/selected region/date filters are unavailable; this
  uncertainty is explicit. Split/merge reasons exist, but structured parent/child
  lineage and temporal completeness are not validated. All 3 queried sample PNUs
  have 0 matching rows in this particular subset; that does not mean no movement.
- `국토교통부_전국 도시정비사업 통합 데이터_20260518.csv`: 123,933 bytes,
  CP949, 1,566 rows/7 fields, SHA-256
  `0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6`.
  Local bytes are **identical to the existing R6 source**. Reuse its canonical
  manifest and parser; no fresh download is needed for this fixed snapshot.
  [Source 15160169](https://www.data.go.kr/data/15160169/fileData.do).
  Catalog source rows 495 and 654 are pinned in holdout configuration; historical
  notice/white-paper locators and hashes are in the source document register.

## Reuse, manual work and remaining gaps

Pipeline: Official source → service-specific request/envelope adapter → B1 Evidence
fields → PNU/CRS/geometry validator → six-claim transfer report. There is no second
Site architecture, financial model or legal Rule Engine. `compare_parcel_sets` accepts
an independently supplied official schedule only with matching boundary/schedule
version; missing schedule, duplicates, omitted/extra PNUs and mismatched versions
fail closed. A spatial join alone cannot supply that official set.

Initial extensions: NED land envelope + NED urban request adapters and generic GIS
validators; existing WFS/R6/B1 code is reused. After freezing cases, both holdouts ran
the same `transfer` function with **0 jurisdiction-specific branches, 0 new per-region
adapter modules and 0 manual edits during execution**. Manual setup per holdout was
1 catalog-row selection, 1 official identity-source inspection and 1 explicit sample
PNU entry; legal-dong prefix/address agreement was checked against returned cadastral
and attribute names, not independently certified from a separate code registry.
Elapsed manual work time was not measured. These are research setup counts, not
claims of fully automatic nationwide onboarding.

Six claims stay separate: candidate project identity; retrieved cadastral geometry;
inferred spatial intersection; independently verified official boundary; independently
verified complete PNU membership; retrieved current-feed planning attributes.
No combination of the first three certifies claims four/five or legal applicability.

An actual authoritative-boundary path was attempted for Daeheung 2: official Eum notice
2019-150 HTML succeeds, but POST downloads for its notice PDF and boundary JPG each
returned **HTTP500 / 1,932-byte HTML**. Exact POST parameters and response hashes are
in `reports/attachment_attempts.json`. The independent urban API is a successful vector
alternative for *reference comparison*, not a substitute legal original. No raster
tracing, assumed current geometry or parcel union is presented as official boundary.
Next source step: obtain dated boundary coordinates/CRS and complete nonpersonal
parcel schedule from the responsible municipality or alternate official notice archive,
then compare the same versions. No external contact/request was sent.

Unsupported/unmeasured: full national coverage, independent boundary/PNU accuracy,
current legal effective dates, official complete schedules, temporal split/merge
resolution, commercial display rights, historic-versus-current thematic comparison,
other urban layers/types and UI E2E. All legal verdicts remain `needs_expert`, rules
OFF, product geometry/full parcel_ids/legal_site_area null. National law API integration,
LLM statutory interpretation and financial/PF calculations are excluded from R8-A.

## Reproduce

From repository root, Python 3.12:

```powershell
python -m pip install -r requirements-dev.txt -r experiments/r8-api-transfer/requirements.txt
$env:PYTHONPATH=(Get-Location).Path
python -m unittest discover -s experiments/r8-api-transfer/tests -v
python -m unittest discover -s experiments/g1-official-boundary/tests -v
python -m unittest discover -s experiments/r6-nationwide-catalog -p test_r6.py -v
python -m pytest tests -q -p no:cacheprovider
python -m compileall -q experiments/r8-api-transfer
```

Existing byte-pinned R2/B2/V1 sources require repository LF bytes. Windows
`core.autocrlf=true` converted 4 existing files on checkout; local validation restored
those files from the identical HEAD blobs, without changing source or pinned hashes.
Loopback integration tests also need local socket permission. These environment issues
were resolved before the recorded 138 root tests + 8 subtests passed; Linux CI checks
the unchanged repository blobs. Existing modules are outside this PR's diff.

Explicit live execution (private ignored directories; never commit them):

```powershell
python experiments/r8-api-transfer/probe_services.py --live --env-file ../../.env --private-dir .test-tmp/r8/new-mapping
python experiments/r8-api-transfer/run.py --live --env-file ../../.env --private-dir .test-tmp/r8/new-transfer --report .test-tmp/r8/new-transfer-report.json
python experiments/r8-api-transfer/inspect_sources.py --history C:/Users/sunny/Downloads/CH_D157_00_20261104.zip --catalog "C:/Users/sunny/Downloads/국토교통부_전국 도시정비사업 통합 데이터_20260518.csv" --output .test-tmp/r8/new-inventory.json
```

The env path above is relative to this isolated worktree, pointing to the existing
repository `.env`; adapt the path if running from another checkout. No variable is
renamed or overwritten. Public endpoints are fixed HTTPS with redirects disabled.
Timeouts are bounded; no retries; existing observations refuse overwrite.

Offline private replay verifies every response hash and the holdout config hash:

```powershell
python experiments/r8-api-transfer/run.py --private-dir .test-tmp/r8/transfer-1 --report .test-tmp/r8/replay.json
```

Published report/manifest metadata is available without keys or private raw geometry.
Full geometric replay requires privately acquired matching source bytes; source drift
or unavailable snapshots must be reported, not relabeled as the original observation.
Routine CI uses independent synthetic geometry oracles (200m² rectangle, partial/touch/
hole/disjoint intersections), bad PNU/CRS/version/duplicate/empty/error cases, secret
echo/timeout transport tests, real recorded scalar safety claims and B1 schema checks.
CI does not repeat live acquisition, certify legal evidence or establish product release.

## Pass

B1/X1: consume provenance/unknown reasons and service-specific credential mapping only
after separate production adapter adoption; do not auto-merge candidate identities or
promote sample PNUs to complete membership. B2/RG1/RG3: no rule activation; R8-B owns
law evidence acquisition and quantitative applicability. DEV2: reference-layer rights/
dates and discrepancy UX require separate adoption; Daeheung disjoint result must remain
visible. I1/I2: UI integration, caching/serving rights and release are separate tasks.
Research-method completion is independent of the unresolved official-boundary claims.
