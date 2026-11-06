# R8-B bounded legal-source experiment

Task: https://app.notion.com/p/410fdcc06fc7813d96e4c3e1a8c0c862
Base: main 73718035e564493cf56ffc055bb14a8c2b8c6eff.
Owned diff: experiments/r8-legal-api/** and .github/workflows/r8-legal.yml.
No production/shared-schema changes; no activation and no merge/auto-merge.

Reuse main's R3 secret redaction and R2 Evidence dataclass via B2's verified
engine loader. LegalRuleVersion/Evidence Ledger in R8/RG3 are semantic contracts;
main has R2 RuleDefinition/Evidence, not classes with those names. Keep a research
source envelope, map to Evidence, and never construct an active RuleDefinition.
R8-A #26/R8-C #27/#28 are unmerged spatial research: consume their published
limitations only, do not copy their infrastructure or reopen their scopes.

Frozen sample before calls: two national acts (urban renewal and land planning),
their decrees/rules, Seoul and previously untested Sejong urban-planning ordinances,
and urban-management-plan administrative guidance. Current plus historical
versions where documented. No GIS/PNU/financial acquisition. Reference date is
2026-11-07; dates returned by providers are observations, not project applicability.

Compare document IDs, version IDs, dates and source metadata on common results.
Only equivalent demonstrated list coverage can support fallback; bodies/history
must not silently fall back to a list. No fallback on auth/permission errors.

Direct gates: deterministic request/parsing/date/jurisdiction/extraction/redaction,
failure/fallback/evidence-state tests, existing R2/B2/X1 regression, compile, CI.
No network in CI. Live runner opt-in, bounded timeout and requests, no retries.
Raw responses stay ignored; public evidence contains sanitized metadata/hashes
and selected public-law source fixtures. Unresolved values remain null+reason,
needs_expert, activation_enabled=false. Independently checked document arithmetic
is separate from current legal applicability.

Stop when seven requested deliverables and all DoD criteria have a supported
disposition (including partial/blocked), not when nationwide coverage is reached.
Handoff: RG1/RG3/B2 source evidence and blockers; V1 independent real-site oracle;
P8 promotion; I2 account quota/terms. No downstream implementation included.
