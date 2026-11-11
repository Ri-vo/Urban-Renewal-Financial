# D4 — Atlas / Screening v0.5 safety follow-up

Task: https://app.notion.com/p/c33974d21a6d839dac7481cf1960b7cd

Original [research v0.4](research-v0.4.html), [prototype v0.4](prototype-v0.4.html) and [corrected prototype v0.5](prototype-v0.5.html) are committed as independently reviewable design artifacts. The original includes NPS Unigrid, MoMA Mondrian and GOV.UK summary list, direct principle experiments, both screen A/B variants and a heuristic recommendation of A. Original visual comparison and static images remain in the [Notion submission](https://app.notion.com/p/415974d21a6d8131a375d5074edc187e); linked asset availability is not a new approval.

v0.5 addresses issues found in the API/UI review: hide previous Inspector values and summary for loading/failure/empty/outside/no-match search; label summary as total synthetic fixtures; add a fourth explicit 0㎡ fixture separate from null; label out-of-coverage as synthetic only because the real API has no verified independent coverage signal. Stale keeps numbers hidden. Rule OFF remains. This is an actual artifact patch, not a production React change.

Run `node docs/design/D4/verify.cjs`: 7 deterministic DOM-model checks PASS. Scope is fixture logic, not Chrome, keyboard, mobile or users. The prototype remains synthetic and is **not connected to external Live APIs**. Existing production React/Python HTTP integration was separately checked at main 2eec71e9edbe9d2ebc21125789c631b061c291ff; 62 Python tests + 3 subtests, 20 Node tests, RT1 contracts/state/HTTP, RV1 5 checks, typecheck and build passed. Those do not validate this HTML's browser behavior.

Data mapping: B1 candidate records[].site_id/version; fields.site_name/district/project_type.value; fields.*.evidence.reference_date/retrieved_at/source_url/spatial_scope/unit/source_version; source state/mode/snapshot/limitations; explicit POST /api/review/sessions selection; view.mapping/claim_boundary.axes/finance_safety/calculation_state/result. Preserve null/0, confirmed unit only, independent official identity/spatial/legal status and needs_expert. Do not inject synthetic official-ID/area/date into API modes. Actual Recorded legal_site_area_m2 and geometry are null.

FM2-B owns Atlas React consumption; Screening visual implementation owner is still to be resolved by D4-B. D13 approved token component absent; provisional style only. DESIGN_CANDIDATE / unapproved. Final adoption, receiver acknowledgement and actual browser proof remain open. No real geometry or legal Rule activation.
