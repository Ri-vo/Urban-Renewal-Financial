# FS1 current B1 product projection

Upstream: B1 `b1-data-v1`, Review `review-source-1`, current `SiteSource`.
Consumer: `frontend/src/source-matrix*`, mounted by `CandidateSelection`.

| Current path | Consumer behavior / missing contract |
| --- | --- |
| `response.records[].site_id/version` | Select 2–3 unique IDs from the current source only; duplicate IDs excluded. Source mode/version/snapshot or explicit fallback changes remount selection. |
| `response.records[].fields.site_name.value` | Catalog display name only; no official identity assertion. Unknown name stays unknown. |
| `response.mode/state/source_version/freshness/snapshot_id` | Preserve source provenance; unavailable/stale source cannot supply Matrix candidates. |
| `fields.<metric>.value/evidence.status/unit/spatial_scope/reference_date` | Observation is insufficient to establish equal metric definition, period, accounting/VAT, coverage and display/comparison rights. All quantitative cells remain unavailable; no values, URLs, deltas or ranking in cells/disclosures. |
| Per-Site Claim 7 axes | Review source response has no per-candidate Claim. Matrix states remain explicitly unverified, except catalog inclusion and system Rule OFF; source rows cannot establish legal/finance eligibility. |
| DEV6 DealCase registry | Owned by DEV6, unchanged. Registry has identity/input references but no reusable source payload or authorized quantitative comparison contract. No second registry is created. Pipeline-to-Matrix source resolution remains a Gap. |

The source API currently supplies fewer than two candidates in common offline fixtures.
The product reports this directly. Browser multirow tests use an explicitly mocked
B1 wire response; they verify selection, nonexposure and Inspector focus return,
not real candidate coverage, rights, N2 quantitative acceptance or FS1 visual approval.

Remaining producer decisions: supply version-bound metric definition, accounting scope,
period, spatial/coverage scope, provenance and per-field display/comparison permission;
decide read-only resolution for Pipeline references. Do not infer these fields from
an observation, public URL, same unit, catalog ID or a successful calculation.
No backend schema is added by this consumer change.

Final D8 visual adoption, Pipeline source resolution, conditionally authorized numeric
cells, real NVDA/zoom and FS1/I1 human acceptance remain separate.
