# Repository execution contract

Scope: code-changing tasks in this repository. This is an instruction for compatible coding agents, not proof of completed verification.

## Source of truth
- Task scope, ownership, due date, and Definition of Done (DoD): [Notion Session Tracker](https://app.notion.com/p/2cdfdcc06fc782158c64010c39de3e29).
- Approved product requirements: [Product Specification](https://app.notion.com/p/f64fdcc06fc782b2b447010634526a93).
- Execution policy: [Execution & Collaboration](https://app.notion.com/p/844fdcc06fc782a6888001b5f01a2194).
- Research & Evidence contains observations, limitations, hypotheses; do not elevate proposals into approved requirements.
- Read only the relevant task, module specification, and necessary supporting evidence. Report unresolved contradictions instead of guessing.

## Code-changing task (default)
1. Inspect the latest `main` and target task DoD. Do not alter existing unrelated experiment branches.
2. Create a new scoped branch off `main` (`feature/<task>-<scope>`, `fix/<task>-<scope>`, `chore/<scope>`, or `experiment/<task>-<scope>`). Never implement directly on `main`.
3. Implement the smallest approved scope, with deterministic regression tests and independent expected values for financial/quantity/legal calculations where available.
4. Run relevant local tests plus applicable build/type checks. Record commands, pass/fail, fixture provenance, and untested boundaries. Never claim real API or legal verification from synthetic mocks.
5. Commit and push the branch; open a pull request against `main` with the Notion task URL, change scope, tests, limitations, and explicit DoD status.
6. Inspect GitHub CI. Fix failed checks. Set auto-merge only when available and when the task is **eligible to merge**.
7. Merge eligibility: CI passes, changes are appropriately scoped, no conflicts, and there is **no documented hold** (draft PR, unresolved external dependency, unapproved spec change, missing required real-world evidence, or explicit user hold). A passing CI does **not** remove a hold. No human approval is required by project policy.
8. Verify the PR is actually merged and capture merge SHA. Update the Notion task evidence. Mark Done only when its entire DoD has independently verifiable evidence; a merged PR alone does not imply Done.
9. If merging is blocked, leave an open/draft PR with exact blocker and next action; do not force-push, bypass protection, or falsely report completion.

## Validation boundary
- CI is a reproducible code gate, not proof of production data coverage, project feasibility, legal correctness, or PF model validity.
- For financial/risk/regulatory models, retain assumptions, source versions, boundary and missing-value cases, reproducible expected outputs, and limitations.
- Never commit credentials, `.env`, raw restricted data, or key-bearing response bodies.
- Do not run real external data acquisition in routine CI. Use deterministic offline tests; run authorized live validation separately.
- Changes to shared contracts/specifications require cross-module impact checks and decision records.

## Practical operation
- A coding agent must have GitHub permission to push branches and open PRs; this file cannot give permissions or trigger work by itself.
- Keep the rule short; do not request redundant agent reviews. GitHub Actions checks enforce machine-verifiable conditions.
- Never auto-merge an existing draft/held R2, R3 or C1 PR solely because tests pass.
