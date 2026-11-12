# D4 — Atlas / Screening authored final v0.7

Task: https://app.notion.com/p/c33974d21a6d839dac7481cf1960b7cd

Current authored visual/flow artifact: **A, prototype-v0.7.html**. Read [FINAL_HANDOFF.md](FINAL_HANDOFF.md) for fixes, 13 static width/state samples, reproduction and outstanding adoption/D13/accessibility/receiver evidence. Authored final does not mean approved production adoption.

Original [research v0.4](research-v0.4.html), [prototype v0.4](prototype-v0.4.html) and [corrected prototype v0.5](prototype-v0.5.html) are committed as independently reviewable design artifacts. The original includes NPS Unigrid, MoMA Mondrian and GOV.UK summary list, direct principle experiments, both screen A/B variants and a heuristic recommendation of A. Original visual comparison and static images remain in the [Notion submission](https://app.notion.com/p/415974d21a6d8131a375d5074edc187e); linked asset availability is not a new approval.

v0.5 addresses issues found in the API/UI review: hide previous Inspector values and summary for loading/failure/empty/outside/no-match search; label summary as total synthetic fixtures; add a fourth explicit 0㎡ fixture separate from null; label out-of-coverage as synthetic only because the real API has no verified independent coverage signal. Stale keeps numbers hidden. Rule OFF remains. This is an actual artifact patch, not a production React change.

Run `node docs/design/D4/verify.cjs`: 7 deterministic DOM-model checks PASS. Scope is fixture logic, not Chrome, keyboard, mobile or users. The prototype remains synthetic and is **not connected to external Live APIs**. Existing production React/Python HTTP integration was separately checked at main 2eec71e9edbe9d2ebc21125789c631b061c291ff; 62 Python tests + 3 subtests, 20 Node tests, RT1 contracts/state/HTTP, RV1 5 checks, typecheck and build passed. Those do not validate this HTML's browser behavior.

Data mapping: B1 candidate records[].site_id/version; fields.site_name/district/project_type.value; fields.*.evidence.reference_date/retrieved_at/source_url/spatial_scope/unit/source_version; source state/mode/snapshot/limitations; explicit POST /api/review/sessions selection; view.mapping/claim_boundary.axes/finance_safety/calculation_state/result. Preserve null/0, confirmed unit only, independent official identity/spatial/legal status and needs_expert. Do not inject synthetic official-ID/area/date into API modes. Actual Recorded legal_site_area_m2 and geometry are null.

D4-B routed Atlas and the Screening summary/seven-axis visual gap to FM2-B. DEV10 retains the detailed P16 reader; D13 retains common state components. This resolves the unowned routing gap without changing assignees/dates/product scope; actual FM2-B acceptance and approved visual adoption remain pending. D13 approved token component absent; provisional style only. DESIGN_CANDIDATE / unapproved. Final adoption, receiver acknowledgement and actual browser proof remain open. No real geometry or legal Rule activation.


## v0.6 — actual Review HTTP candidate mode

The previous v0.4/v0.5 files remain synthetic state demonstrations. New api-review.html + api-review.mjs + review-api.mjs form a separate A/B-compatible **actual Review API** inspection/selection candidate. All displayed candidate/field/Claim values in this mode come from validated server replies; no original synthetic sites/official IDs/areas/dates are substituted.

From repository root, with Node22+ and Python requirements-dev installed:

```sh
python docs/design/D4/serve_api_demo.py --port 8768
# Open http://127.0.0.1:8768/design/d4/
python docs/design/D4/test_api_demo.py
node docs/design/D4/verify.cjs
node --test docs/design/D4/api-review-ui.test.mjs
```

The opt-in loopback harness subclasses the existing Review Handler to serve only four fixed artifact paths. Production frontend/server files are unchanged. It reuses the original restrictive CSP, external local modules/styles and same-origin requests; no unsafe-inline, credential entry, remote proxy or external Live source is added. The provider is the shipped offline Review API: Mock, dated Recorded and explicitly simulated failure/stale cases. Actual HTTP transport is not proof of current external agency data.

| Interaction | Direct behavior / limit |
| --- | --- |
| Inspect | GET /api/review/source?case=...; clear old detail/Claim immediately, validate source/view/snapshot/mode/candidate equality |
| Source failure | Keep failed original state distinct from empty; no automatic Recorded fallback or inferred out_of_coverage |
| Explicit fallback | User chooses the dated Recorded candidate; preserve original error and use_fallback in selection |
| Candidate selection | Same source Site/version only; clear old session/Claim and release known demo-owned session |
| Assumption confirmation | POST /api/review/sessions only after explicit checkbox; no Finance calculate, observed-money promotion or legal verdict |
| Reply | Match echoed selection, Site/version/snapshot/mode/source, Plan Site, seven Claim axes and Rule OFF/null threshold; reject mismatches |
| Cancellation/late reply | Generation token prevents old GET/POST publishing; a valid known abandoned created destination is released; never guess IDs |
| Timeout | Session/Claim stays absent, creation outcome is unresolved, no automatic repeat creation |
| Evidence | textContent-based fields, actual dates/units/scope and safe HTTP(S) source links; source link is not proof of exact original approval attachment |
| Null/zero | null remains Unknown; explicit zero preserves supplied unit; missing unit is not inferred from field name |

Local verification: **13 actual-server HTTP/controller tests PASS**, including recorded selection, all source states, explicit fallback, snapshot conflict, delayed GET/POST, abandoned session cleanup, timeout/no retry, identity/legal guards, full source disposal and original CSP. Existing v0.5 DOM model still passes 7 checks. Another **7 event/DOM-model tests** exercise the API UI wiring: evidence invalidation, no-match search, focus return, late selection focus, fresh confirmation and executable-link rejection. The scoped D4 design API workflow replays all three; ordinary repository checks alone would not execute these artifact-specific assertions.

Follow-up fixes: changing the source selector now resets the old inspection, fallback path, error and uncertain-creation display before any new query. Changing candidate/source context closes and clears old evidence and invalidates assumption confirmation. A late selection completion cannot move focus into the newer source's Inspector. The injectable UI mount exists only to verify these actual event handlers without substituting a browser. DOM-model focus assertions do not establish keyboard, layout or screen-reader behavior in Chrome.

No local Chrome/keyboard/mobile/SR or participant pass is asserted. The API candidate initially displays no results; it must be served over the loopback harness, not opened as a file. The new API mode is an implementation/review aid for FM2-B, not approved production React adoption. D13 visual tokens, final A/B decision and receiving acceptance remain pending.
