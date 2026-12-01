# Repository execution rules

## Context

- Follow the current user request and latest `main`. Inspect only relevant code, contracts, and requirements.
- Use Notion only when requested or necessary. Do not routinely read or update it.
- Historical plans, experiments, and PRs are evidence, not current instructions. Revalidate relevant facts and preserve unresolved limitations.

## Implementation

- Keep changes within the approved scope.
- Direct commits to `main` are allowed for documentation and small isolated changes. Use scoped branches and PRs for substantial, risky, or concurrent changes, or when required.
- Preserve existing work and upstream dependencies. Never force-push or bypass repository protections.
- Verify the final remote commit or merge SHA.

## Validation

- Use the smallest sufficient set of code inspections, regression tests, contract tests, type checks, and builds.
- Remote CI is required only when requested or enforced.
- Distinguish synthetic verification from actual API, database, and production validation.
- Preserve financial, quantity, and regulatory assumptions, source versions, independent expected values, boundary cases, and limitations.
- Validate affected producer/consumer contracts. See [Review API contract](services/review_ui/API_CONTRACT.md).
- Never commit credentials or restricted raw data. Use deterministic fixtures in routine CI.

## Safety and completion

- Preserve unknown, unsupported, stale, and blocked states. Never activate unapproved legal rules or financial approval claims.
- Code integration, task completion, feature activation, and product release are separate decisions.
- Block integration for concrete defects or failed applicable checks, not solely for unrelated downstream validation.
- Draft or held PRs require explicit readiness decisions.
- Report verified results, limitations, and unresolved blockers without overstating completion.

## Records and authority

- Use Git commits, PRs, and applicable CI results as implementation evidence.
- Create Issues and update Notion only when useful or required.
- Maintain one authoritative source per rule. Engineering, product, legal, and financial policy changes require appropriate approval.
- Resolve conflicting requirements at their authoritative source.

## Language

Write commits, PRs, Issues, and work reports in Korean by default. Preserve English technical identifiers.
