# B2 screening service adapter

Draft service contract `b2-screening-1`, task https://app.notion.com/p/40ffdcc06fc78167a7b3e43c61f4ce06.

This wraps the existing R2 engine without changing its arithmetic, legal gates,
states or upstream files. R2 PR #2 is now merged in main `848cc961cd858229340f2a2530463b332f655b07`.
The adapter loads the promoted runtime engine `domain/screening/r2_engine.py` through
`_upstream.py`, verifying the original pinned SHA256 before execution and before cache reuse.
The frozen source remains at `experiments/r2-screening-rules/screening.py` for historical R2 replay;
CI asserts byte-for-byte parity. The service no longer loads the experiment path.
Verified bytes are executed without a second source read; registered module caching
preserves dataclass identity. Missing or changed source fails closed; there is no
vendored fallback. No new legal engine or public rule activation API exists.

```python
from services.screening_adapter import ScreeningService
service = ScreeningService()  # real-site registry: inactive Gocheok SC-03 / SC-04 only
response = service.evaluate(screening_input, "SC-03",
                            expected_site_version="site-1",
                            expected_plan_version="plan-1")
guarded = service.accept(response, current_screening_input, "SC-03")
```

`screening_input` is the unchanged R2 ScreeningInput JSON shape (see fixtures).
It must carry legal site area, footprint or FAR-counted GFA, units, evidence,
jurisdiction, parcel/zoning scope, plan/site versions and legal review date.
Never substitute C1 total GFA for FAR-counted GFA or GIS area for legal site area.
Requests cannot supply rules/review approval. Unknown sites/rules return unknown.

The envelope contains `contract_version`, `state`, `outcome`, `freshness`, `result`,
`binding`, `rule_scope`, `hold`, `errors`. The full upstream result preserves
evidence/source URLs, hashes, locators, basis/retrieval dates, jurisdiction,
versions, digest and disclaimer. `rule_scope` additionally exposes effective dates,
review horizon, notice, activation and pinned upstream commit.

| State | Consumer behavior |
| --- | --- |
| precheck_pass / precheck_fail | One bounded synthetic condition only; no whole-site or legal approval |
| unknown / needs_expert / conditional | Show next action/reasons; observed value/threshold remain null |
| stale | Outcome unknown; discard old numeric values and explicitly request a new evaluation |
| error | No result/binding; sanitized error code; discard old values |

`expected_*` guards response/request versions. `previous=response` or `accept`
checks the exact input/evidence/rule snapshot, including changes under identical
version labels. `accept` returns a newly evaluated result rather than trusting
caller-provided numbers. X1/DEV2 must additionally enforce their own monotonic
request/session sequence: an equal snapshot cannot distinguish duplicate requests.
This is an in-process adapter, not HTTP authentication, persistence, an asynchronous
job system, a reviewed production registry, or a realtime law-update detector.

For mock integration only, load `fixtures/synthetic.json` and construct
`ScreeningService(synthetic_rules=[fixture['rule']])`; evaluate `fixture['input']`.
The synthetic site prefix and activation are mandatory. This constructor is
trusted server/test configuration, never a request-body option. Real registries
cannot be added through it. Instances copy configured rules to avoid caller mutation.

## Verification and HOLD

```powershell
python -m unittest discover -s services/screening_adapter/tests -v
python -m compileall -q services/screening_adapter
```

17 adapter tests pass (normal/boundary/excess, null, conditional/special/mixed zone,
review expiry, old site/plan/rule/evidence snapshots, malformed input, engine error,
binding/provenance and real inactive registry). Existing R2 38 tests also pass
against a separate exact local snapshot of PR #2; no upstream source is changed.
PROVENANCE.json pins the merged main engine and unchanged local fixture blobs. Synthetic expected values are
invented 1000m2 site / 30% threshold / 300m2 boundary, not legal expectations.

All output retains HOLD: actual active rules 0, Gocheok BCR/FAR `needs_expert`,
null values and thresholds. R2 legal evidence and V1 independent validation remain
pending. No production activation, main merge, legal accuracy, or V1 completion is
claimed. B2 remains in progress: DEV2/UI and full X1 integration evidence remain.
Shared CI and other people's code are unchanged. A new root discovery shim
`tests/test_b2_screening_adapter.py` imports these 17 tests into existing CI.

## Strict transport and serialized schema

`transport.evaluate_request(body, server_owned_service)` accepts input and rule_id,
plus optional nonempty string expected_site_version/expected_plan_version. Explicit
null, Boolean or numeric versions and unrecognized outer/input fields are rejected
with sanitized ValueError codes. Caller-supplied rules/activation/previous results
cannot enter this boundary. Valid domain input is evaluated by the existing service
without changing its envelope, statuses, provenance or arithmetic.

`schema.json` (urn:urban-renewal:b2-screening-1) validates the JSON-serialized
envelope, including version, states, binding/provenance fields, HOLD, active rules 0,
and stale null masking. Convert tuples through a JSON roundtrip before validating
in-process dataclasses. Schema does not prove binding equality or legal correctness;
the existing accept guard and X1 consumer handle lifecycle consistency.

10 transport/schema regression tests plus 17 adapter tests pass. New root shims
tests/test_b2_transport.py and tests/test_b2_screening_adapter.py make all 27 visible
to existing CI without modifying its configuration. X1 PR #11 consumes this exact
transport/schema increment in a loopback HTTP API and tests real HTTP response
serialization, stale/null and activation injection rejection. The B2 branch remains
independent of X1 implementation files; it contains no server deployment or UI.

The merged-main engine migration adds five loader regressions: actual upstream
execution, engine/fixture pins, missing source without fallback, altered source
after cache creation, and dataclass/cache identity. All 32 B2 tests pass. Upstream
R2 sources remain unchanged. R2's merge does not activate actual rules or remove
the B2/V1 legal evidence HOLD; response/schema and pinned original provenance are
unchanged. Source snapshots under experiments are read-only dependencies.
