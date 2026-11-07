# DEV4-A: X1 claim-boundary-1

Base: main 55e6de31837d5bfa49e0727e763827466e030aca. Additive `view.claim_boundary`
in Pipeline views, not a replacement B1/B2/DEV1 schema or a new engine.
Consumers without this field remain compatible; consumers receiving it must reject
a projection that differs from the current source/request/result (ViewConsumer).

| P9 axis | Existing path / support | Minimal change / limit |
| --- | --- | --- |
| Catalog | source.records[].fields.*.evidence; snapshot, mode, freshness already supported | Project source evidence with field/date/scope; catalogued only, not a live opportunity |
| Official Identity | source-local Site ID supported | Explicit unknown official crosswalk; no ID or HUB join invented |
| Spatial | geometry null and field evidence already supported | Explicit official-boundary-unverified; no geometry promoted |
| Administrative Edition | R8 source claims are opt-in research, not an adopted project crosswalk | Unknown/version_unverified; source dates/area matches do not establish edition |
| Legal Applicability | B2 needs_expert, held real rules and null threshold supported | Explicit Rule OFF, null legal threshold; synthetic pass never promoted |
| Finance Input | DEV1 missing_inputs/null totals supported | not_calculable vs scenario_only; finance semantics remain DEV5/V2-owned |
| Scenario | result binding, stale, Undo, ordered response, comparison guards supported | Current calculation only; no actual finance/legal claim |

Deferred: authoritative identity/edition join, verified full polygon/PNU and actual
legal/finance suitability. No extra source acquisition or global seven-axis gate.
Unverified usage rights do not become an asserted license. Existing source-state
codes are retained (empty -> filter_empty, auth/timeout/stale/unsupported distinct).
Out-of-coverage and rights-denied are not invented from no response; upstream does
not currently provide those independently verified states. UI must say unknown.

Fields for DEV4-B: `version`, `source_snapshot`, `plan_version`, `axes` (seven fixed
keys; state/reason/source/as_of/scope/next_action), `mode`, `source_state`,
`usage_rights`, `legal_rule_active=false`, `legal_threshold=null`, `missing_inputs`.
`source` entries reuse DataEvidence, preserving reference_date/retrieved_at/scope.
Empty source/as_of means no evidence, never a fabricated reference.

Reuse tests: PipelineTests, ViewConsumer tests, comparison/failure/transport tests.
New regression: independent unknown axes with calculated finance, forged eligible
identity rejected, edit/late reply invalidated, missing cost and empty/auth/timeout
distinct. Full local root run: 140 tests, 15 HTTP errors (Windows 10013); 125 passed
after writable TMP/TEMP was configured. No full-suite pass claimed.
Pure contract run command and final CI are recorded in PR/Notion. Actual browser,
I1 E2E, I2 release, R8-B legal validation and PR25 source-selection integration are
separate. PR25 remains open/draft; its code is not duplicated in this PR.

Schedule discrepancy: task properties Start 11/08, Due 11/10; body contains
11/09-11/11. No dates or DoD changed; user authorized starting now.
