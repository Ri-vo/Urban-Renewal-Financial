# FS1 current B1 product projection

Upstream: B1 `b1-data-v1`, Review `review-source-1`, current `SiteSource`.
Consumer: `frontend/src/features/site-selection/SiteSourceMatrix.tsx`, mounted by `CandidateSelection`.

| Current path | Consumer behavior / missing contract |
| --- | --- |
| `response.records[].site_id/version` | Select 2–3 unique IDs from the current source only; duplicate IDs excluded. Source mode/version/snapshot or explicit fallback changes remount selection. |
| `response.records[].fields.site_name.value` | Catalog display name only; no official identity assertion. Unknown name stays unknown. |
| `response.mode/state/source_version/freshness/snapshot_id` | Preserve source provenance; unavailable/stale source cannot supply Matrix candidates. |
| `fields.<metric>.value/evidence.status/unit/spatial_scope/reference_date` | Observation is insufficient to establish equal metric definition, period, accounting/VAT, coverage and display/comparison rights. All quantitative cells remain unavailable; no values, URLs, deltas or ranking in cells/disclosures. |
| Per-Site Claim 7 axes | Review source response has no per-candidate Claim. Matrix states remain explicitly unverified, except catalog inclusion and system Rule OFF; source rows cannot establish legal/finance eligibility. |
| DEV6 DealCase registry | Owned by DEV6, unchanged. Per-Case draftKey is read only. Explicit sourceSelection is re-inspected through the existing source API; baseline/alternative Site/Plan and source version/snapshot must agree. Manual/unbound cases remain unknown; duplicate Site references remain separate Cases and are excluded from different-Site comparison. No second registry is created; no notes, values, URLs or Runs are copied. |

The source API currently supplies fewer than two candidates in common offline fixtures.
The product reports this directly. Browser multirow tests use an explicitly mocked
B1 wire response; they verify selection, nonexposure and Inspector focus return,
not real candidate coverage, rights, N2 quantitative acceptance or FS1 visual approval.

Remaining producer decisions: supply version-bound metric definition, accounting scope,
period, spatial/coverage scope, provenance and per-field display/comparison permission;
retain explicit per-Case selection for Pipeline references (now resolved read only). Do not infer these fields from
an observation, public URL, same unit, catalog ID or a successful calculation.
No backend schema is added by this consumer change.

Review `services/review_ui/selection.py` binds the Plan source version as
`assumed-plan@` + B1 `source_version`. The resolver checks that producer-owned
provenance exactly for both baseline and alternative; it does not equate the
assumed Plan version with a B1 document edition.

Final D8 visual adoption and conditionally authorized numeric
cells, real NVDA/zoom and FS1/I1 human acceptance remain separate.
