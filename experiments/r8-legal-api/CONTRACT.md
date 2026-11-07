# R8-B bounded legal-source experiment

BuildingHUB followup extends PR29 with research code/fixtures here and the two
B2 service/transport entry points only. Reuse main 7371803, existing R3 parser,
R2 arithmetic and X1 HTTP handler. Existing legal route and RG1/RG3 gate remain
intact; source claims are explicit opt-in, separately typed and never legal output.
Direct gates: deterministic offline parse/ID/page/area/date/matching, actual
loopback HTTP and current R2/B1/B2/X1 regressions. No deployment or merge.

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

Initial API pass stopped after evaluating its seven deliverables. The real-site
followup below supersedes that stopping/completion contract.
Handoff: RG1/RG3/B2 source evidence and blockers; V1 independent real-site oracle;
P8 promotion; I2 account quota/terms. No downstream implementation included.

## Real-site followup authorized 2026-11-07

Continue PR29 on its existing branch; no duplicate upstream/spatial patches.
Additional owned production diff: services/screening_adapter/service.py only,
adding an explicit server-constructor path for strictly inactive real candidates
to its EXISTING rule collection. No new registry/ledger/activation mechanism or
client registration/threshold capability. Production defaults unchanged.
Reuse X1 Handler's actual /api/b2/evaluate HTTP route, B2 transport and R2 evaluator.
R8 evidence mapping and execution tests stay under this experiment. Root tests
exercise existing B1/B2/X1/RG fail-closed compatibility; dedicated CI includes
real HTTP execution on loopback, no external API or financial scenario acquisition.

Selection: compare named R8 cases plus RG2 MM7 and R7 cases by source readiness;
primary MM7 Lot1, Gocheok4 negative transfer. A missing full PNU is not by itself
an all-rule blocker; BCR/FAR need reliable same-site denominator/numerator and
applicable conditions, which may be established by authoritative documents.
Reuse original RG2 PDF and historical R8 law bodies before bounded new calls.
No new task pages, spatial reconstruction or PF work.

Done=true now requires a real-site applicable quantitative rule, independent
oracle, actual backend execution and RG1/RG3 scoped activation, plus regressions.
If any prerequisite remains, Rule OFF and Done=false; report strongest supported
partial integration and specific acquisition requirements, then stop.
