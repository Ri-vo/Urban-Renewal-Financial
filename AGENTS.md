# Repository execution contract

Scope: code-changing tasks in this repository. This is an instruction for compatible coding agents, not proof of completed verification.

## Source of truth
- Task scope, ownership, due date, status, and Definition of Done (DoD), for all tracks including design: [Notion Session Tracker](https://app.notion.com/p/a98605450adc82ac9fce0164aee5e3ff).
- Approved product requirements: [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032).
- Execution policy: [Execution & Collaboration](https://app.notion.com/p/50f605450adc83ae9c4081d7c76d06fc).
- Research & Evidence contains observations, limitations, hypotheses; do not elevate proposals into approved requirements.
- Read only the relevant task, module specification, and necessary supporting evidence. Report unresolved contradictions instead of guessing.

## Code-changing task (default)
1. Inspect the latest `main` and target task DoD. Do not alter existing unrelated experiment branches.
2. Create a new scoped branch off `main` (`feature/<task>-<scope>`, `fix/<task>-<scope>`, `chore/<scope>`, or `experiment/<task>-<scope>`). Never implement directly on `main`.
3. Implement the smallest approved scope, with deterministic regression tests and independent expected values for financial/quantity/legal calculations where available.
4. Run local regression and contract tests and build/type checks that apply to the changed files and affected behavior. Record commands, pass/fail, fixture provenance, and untested boundaries. Never claim real API or legal verification from synthetic mocks.
5. Commit and push the branch; open a pull request with the Notion task URL, owned file paths, directly tested contracts, verification results, limitations, explicit merge criteria, downstream owner, and DoD status. Target `main` after prerequisite PRs have merged; otherwise use an explicit stacked PR base. Do not copy all prerequisite files into a second independent `main` PR.
6. Remote GitHub Actions checks are required only when explicitly requested for the task or enforced by GitHub for merging. Run or monitor remote checks when required and available. If Actions cannot run because of budget limits, record `Not run — Actions budget limit` in the PR. Fix applicable failures in the proposed change. Set auto-merge only when available and when the task is **eligible to merge**.
7. Merge eligibility is scoped to the proposed code: applicable local validation and any required remote checks pass, the diff has clear ownership, no conflicts/secret leaks or unsafe behavior, and the PR does not introduce an unapproved product/spec change. An explicit *code-merge* hold requires a concrete failing check or unsafe change in the PR's own scope. A downstream UI/E2E task, unavailable real-project evidence, or inactive legal rule does **not** automatically hold an offline, assumption-based, fail-closed adapter/contract PR. Draft PRs require an explicit readiness decision; passing checks alone never automatically flips a draft to ready. No human review approval is required by project policy.
8. Verify the PR is actually merged and capture merge SHA in GitHub. In Notion, link the PR and record only task DoD disposition, user-facing limitations/policy impact, unresolved blockers, and handoff. Keep remote run links when available, test commands/output, changed paths, and merge SHA in the GitHub PR/Actions/repository; do not copy full technical logs to Notion. Mark Done only when its entire DoD has independently verifiable evidence; a merged PR alone does not imply Done.
9. If a PR's own checks or safety contract block merging, leave it open/draft with the exact blocker and next action. If only downstream validation remains, record that under its owning task instead of inventing a code-merge hold. Do not force-push, bypass protection, or falsely report completion.

## Writing language
- Write PR titles and descriptions, commit messages, GitHub Issues, and work reports in Korean by default. Keep code identifiers, file paths, API names, and error messages in English when appropriate.

## Validation boundary
- Local tests and available remote checks provide reproducible evidence for the code under review. Production data coverage, project feasibility, legal correctness, and PF model validity each require their own evidence.
- For financial/risk/regulatory models, retain assumptions, source versions, boundary and missing-value cases, reproducible expected outputs, and limitations.
- Never commit credentials, `.env`, raw restricted data, or key-bearing response bodies.
- Do not run real external data acquisition in routine CI. Use deterministic offline tests; run authorized live validation separately.
- Changes to shared contracts/specifications require relevant producer/consumer compatibility checks and decision records. Handoff to a downstream consumer is required when part of the task; completed downstream UI adoption or release E2E is not a prerequisite for merging a safe contract implementation.
- For Review UI or X1 response changes, see the [Review UI API contract](services/review_ui/API_CONTRACT.md) for ownership, schema coverage, and the compatibility test command.

## Separate gates and bounded holds
- **Code merge:** the proposed implementation and its own safety/contract/regression checks. **Task Done:** only that task's approved DoD and handoff. **Feature activation:** real-world regulatory/financial validation and the named owner approval. **Product release:** actual browser/end-to-end evidence and release checks. These are four distinct decisions.
- A legal or financial **activation HOLD** must remain effective in code: unapproved Gocheok BCR/FAR rules remain inactive, legal verdicts remain `needs_expert`, and unsupported values stay `null`. Such a HOLD is **not a blanket ban on merging the safe inactive implementation**. Conversely, never merge a PR that itself activates unapproved real-world pass/underwriting outputs, bypasses the guard, or mishandles stale/unknown/secret data.
- Before starting a PR, record the smallest owned diff, explicit upstream version/contract, direct verification criteria, and deferred downstream owner. Prefer one scoped PR per module. For dependent work, either merge the upstream PR first, or use stacked PRs with the upstream branch as base and rebase/retarget after its merge. Do not create multiple independent `main` PRs with the same prerequisite code/files.
- **Historical exceptions are not current PR instructions.** The one-time 2026-11-05 B2/X1/UI #14–#16 overlap resolution is retained in [historical operations](docs/history/2026-11-05-pr-ci-operations.md). Determine the state of any current PR from its live diff, checks and base branch; do not replay historical merge candidates.

## Current-first evidence and context purity
- Read only the active Notion task's current objective/DoD, approved Product Specification, and directly required source evidence. Never use dated session narratives, old PR plans, experiment conclusions, or historical indexes as current instructions or proof of completion; consult them only for a named root-cause/lineage question, and label their date and applicability.
- Revalidate time-dependent PR status, branch heads, applicable check results, API coverage, external data/version and activation. A past successful check or archived plan is neither the current main state nor a present release gate. Historical observations may not silently overwrite approved requirements or evidence limitations.
- Keep `UNKNOWN`, `BLOCKED`, `Rule OFF`, `scenario_only`, unsupported and stale/invalid states as current safety constraints when applicable. Archiving narrative history never removes its unresolved limitation.

## Rule ownership and change lifecycle
- **One rule, one owner.** Project Home (Notion) sets project-wide goal/values; [Execution & Collaboration](https://app.notion.com/p/50f605450adc83ae9c4081d7c76d06fc) owns team collaboration, task governance and cross-tool decision routing; [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032) and relevant RG/finance policy pages own approved product, legal/regulatory, financial and release-claim decisions. This file alone owns executable **coding-agent instructions** (branch/PR/CI, code changes, test/merge safety). Do not treat duplicate summaries elsewhere as independent authority; link to the owner instead.
- **Technical rule change proposal:** an undecided change to coding, branch, PR/CI, testing or shared engineering process **may** be raised in a GitHub **Open Issue** with old rule, proposed rule, reason, scope, failure examples, options and impact. Open does not mean approved. A proposed rule must not be followed before a governing decision and corresponding verified code/CI/AGENTS change.
- **Rule Change History:** after a rule is approved and actually changed, use a focused GitHub **Closed Issue** to summarize reason, previous rule, replacement policy, evidence/PR, approval source, affected scope and effective state. A Closed Issue is historical evidence, **never the current normative rule** or proof of product/policy approval. Avoid copying full Notion bodies into Issues.
- **Product/legal/financial policy changes:** GitHub Issue comments and PRs can document proposals/implementation but **cannot grant final approval**. Only an approved change in the owner Notion specification/policy becomes authoritative; link its approval from the PR or historical issue. No engineer or coding agent silently activates a Rule or changes a claim boundary.
- **Conflict resolution:** identify whether conflict concerns task status (Notion Tracker), product or legal meaning (Notion approved spec/policy), team operation (Notion Execution), or executable coding steps (this file). Report conflicts; do not silently choose a stale copy. Existing safeguards for UNKNOWN/BLOCKED/Rule OFF, stale, unsupported outputs remain in force.

## Cross-tool boundary
- Notion Session Tracker is the single schedule/assignee/status/DoD view for every track, including designers. No duplicate GitHub Projects board.
- GitHub Issues are **optional** for independently tracked technical defects and multi-PR tasks, **Open** for undecided engineering-rule proposals, and **Closed** for bounded Historical/Rule Change History. The Issue is not a second task tracker, approval queue or current product specification. Direct PR links are sufficient for simple Notion tasks.
- GitHub PR/Actions are the canonical implementation/test evidence; repository `docs/` only for version-sensitive source-linked schemas/API/model contracts. GitHub Wiki is not required. Notion retains current product policy, approved legal/finance decision, design meaning and research evidence.

## Practical operation
- A coding agent must have GitHub permission to push branches and open PRs; this file cannot give permissions or trigger work by itself.
- Keep the rule short; do not request redundant agent reviews. Use the smallest set of checks that covers the changed behavior and affected contracts.
- Never auto-merge any existing draft/held PR solely because tests pass. Re-evaluate a hold by its specific target (technical code safety vs. real legal activation vs. release) and document whether its cause still applies to the PR. Historical R2/R3/C1 notes do not become permanent prohibitions on unrelated, safely disabled technical PRs.
