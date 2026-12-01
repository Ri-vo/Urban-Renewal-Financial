# Repository execution contract

Scope: repository work by coding agents. This document defines execution rules, not evidence of completed verification.

## Scope and sources

- Follow the user's current approved task and inspect the latest `main`, relevant implementation, contracts, and acceptance criteria before changing anything. Do not modify unrelated work or branches.
- Use Notion only when requested or necessary to resolve missing task scope, ownership, approved requirements, or policy. Do not routinely read or update it. Respect explicit restrictions on access.
- When applicable, [Session Tracker](https://app.notion.com/p/a98605450adc82ac9fce0164aee5e3ff) owns tracked task status and DoD; [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032) and its relevant legal/finance policies own approved product requirements; [Execution & Collaboration](https://app.notion.com/p/50f605450adc83ae9c4081d7c76d06fc) owns team governance. This file owns executable coding-agent rules.
- Use only relevant current sources. Historical plans, experiments, PRs and exceptions are evidence, not current instructions or proof of completion. Revalidate time-dependent facts and report unresolved contradictions. Do not treat research proposals as approved requirements.

## Implementation and integration

1. Define the smallest approved change, affected contracts, verification criteria, and any necessary downstream handoff.
2. Choose the integration method proportionate to scope and risk:
   - Direct commits to `main` are permitted for documentation, small isolated fixes, and other explicitly approved work when the change is validated, conflicts are absent, and repository rules allow it.
   - Use a scoped branch and PR for substantial, risky, cross-module, or concurrent work requiring integration or review, and whenever explicitly requested or required by repository rules. Prefer one focused PR per coherent change.
   - Preserve upstream dependencies. Merge prerequisites first or use an explicit stacked PR base; do not duplicate prerequisite changes in independent PRs.
3. Implement only the approved scope. Use deterministic regressions and independent expected values for financial, quantity, and legal calculations where applicable.
4. Before integrating, verify the changed behavior and affected contracts using the smallest sufficient set of local tests, type checks, and builds. Do not request redundant reviews. Record results, fixture provenance, and unverified boundaries proportionately.
5. Apply the same integration criteria to direct commits and PRs: applicable checks pass, ownership is clear, no conflicts or unsafe changes remain, and no unapproved product or policy change is introduced. Remote GitHub Actions are required only when explicitly requested or enforced by repository rules. If unavailable, report the reason. Never bypass required checks or protection.
6. If using a PR, describe the change, verification, limitations, and relevant dependencies or merge conditions. Link a tracked task only when applicable. Draft or held PRs require an explicit readiness decision; passing tests alone does not clear a hold. Auto-merge only when eligible. No additional human review is required unless explicitly requested or mandated by repository rules.
7. Verify the resulting remote commit or merge SHA. If integration is blocked, report the concrete blocker and next action. Never force-push, overwrite unrelated work, or falsely report completion.

## Validation and safety

- Distinguish synthetic tests from real external API, production database, legal, and financial verification. Production data coverage, project feasibility, legal correctness, and PF validity each require their own evidence.
- Preserve assumptions, source versions, reproducible expected outputs, missing-value and boundary cases, and limitations for financial, risk, quantity, and regulatory models.
- Preserve applicable `UNKNOWN`, `BLOCKED`, `Rule OFF`, `scenario_only`, `needs_expert`, null, unsupported and stale/invalid states. Unapproved legal rules and underwriting decisions must remain inactive; never bypass safeguards or silently change claim boundaries.
- Never commit credentials, `.env`, restricted raw data, or key-bearing responses. Do not acquire real external data in routine CI; use deterministic fixtures and separately authorized live validation.
- Shared contract changes require applicable producer/consumer compatibility checks and decision records. For Review UI or X1 responses, consult the [API contract](services/review_ui/API_CONTRACT.md).

## Completion and release boundaries

- **Code integration:** the proposed change passes its own applicable safety, contract, and regression checks.
- **Task Done:** the entire approved DoD and required handoff have verifiable evidence.
- **Feature activation:** required real-world legal/financial validation and authorized approval are satisfied.
- **Product release:** applicable browser/end-to-end and release verification is satisfied.

A downstream UI/E2E task, unavailable real-world evidence, or inactive rule does not by itself block integrating a safe, fail-closed implementation. A code-integration hold requires a concrete defect or failing check within the change's scope. Keep activation holds effective and record remaining work under its actual owner; integration is not proof of activation or release.

## Records and rule ownership

- Use Git commits, PRs, and applicable Actions results as implementation evidence. Report changed paths, checks, results, limitations, and unresolved blockers in the appropriate work report or PR. Keep records proportional to the work.
- GitHub Issues are optional for independently tracked defects, multi-step work, or engineering proposals. Do not create an Issue, PR, or duplicate Notion record solely to document a small direct commit. Update an existing tracked task only when requested or necessary for its agreed handoff.
- Maintain one authoritative source per rule. Engineering rule changes require approval and corresponding updates to their authoritative instructions or enforcement. Record the change in Git history; use an Issue or PR when additional coordination or traceability is useful.
- Product, legal, and financial policy changes require approval from the authorized owner; implementation records alone cannot grant that approval. Resolve conflicting requirements at their authoritative source rather than selecting a stale copy.

## Writing language

Write PR titles and descriptions, commit messages, GitHub Issues, and work reports in Korean by default. Keep code identifiers, file paths, API names, and error messages in English where appropriate.
