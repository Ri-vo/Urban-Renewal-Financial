# D4-B — current design/code/PR audit, 2026-11-11

Task: https://app.notion.com/p/414974d21a6d817aaffac2e631ce3c2d

## Outcome

Reviewed the live main branch, open PRs, closed PR/merge history, all returned repository branches, active D4/D6–D14 design ownership and receiving tasks. Initial main was 2eec71e9edbe9d2ebc21125789c631b061c291ff. The only initially open PR was functional FS2 #83. No existing session design branches or docs/design tree were present at that initial main. New user-owned candidate branches are listed below. These are submissions, not approved designs or React adoption.

After head-pinned review and successful checks, merged functional FS2 #83 with a normal merge, without changing its files or bypassing branch protection. Merge/main: **2208ee24296503e4a51e2c10abc300de3d95214e**. Verified GitHub reports merged=true, main points at that SHA, risk.tsx exists at the merge, and merged tree **ff1fad1d10f53f4c6263a8ca43d41b2c27ecea1e** exactly equals the validated PR head's tree. D12 final visual adoption and independent users/release remain pending; FS2 is not marked Done.

## Candidate artifact / code ownership matrix

| Task | Design submission | State | React owner / current evidence | Gap |
| --- | --- | --- | --- | --- |
| D4 | [#84](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/84), `870081b189484076216704b74c71e65a63da0905`, `docs/design/D4/` | CANDIDATE / Draft / unapproved | FM2-B Atlas + Screening summary/7 axes; existing FM2 #75 | Final adoption + D13 + actual receiver acceptance + new browser proof |
| D6 | [#85](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/85), `5a3bfae8641892dd1d0013f86e4c69b6767d97cb`, `docs/design/D6/` | CANDIDATE / Draft / unapproved | DEV10; current Evidence/Claim baseline only | Final adoption + D13 + actual receiver acceptance + new browser proof |
| D7 | [#86](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/86), `8db84bc9d03a4adc4f476cb8a8e8d8e26e8ac4d5`, `docs/design/D7/` | CANDIDATE / Draft / unapproved | FS5; DEV6 #80 + integration #81 baseline | Final adoption + D13 + actual receiver acceptance + new browser proof |
| D8 | [#87](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/87), `74a1d8f274e0d08398fa078d3bda6387ddbfebe1`, `docs/design/D8/` | CANDIDATE / Draft / unapproved | FS1; no Cross-Site Matrix in initial main | Final adoption + D13 + actual receiver acceptance + new browser proof |
| D9 | No new design PR in initial audit | DESIGN_MISSING / not approved | FS5 + DEV8, DEV7 #81/BF1 #82 baseline | Distinguish visual restyle vs explicit Site rebind |
| D10 | No new design PR in initial audit | DESIGN_MISSING / later implementation | FS4 | No 2D Plan implementation inferred from functional Composition |
| D11 | No new design PR in initial audit | DESIGN_MISSING | FS6; 3D separately D5/FM3/DEV9 | 2D accounting/rights and 3D timeline are separate |
| D12 | No approved new design artifact at review | DESIGN_MISSING; functional implementation separate | FS2 #83 now merged | Function/CI/browser PASS is not final Visual PASS |
| D13 | No approved component asset at review | DESIGN_MISSING | Consumers FM2-B/DEV10/FS3/FS5 etc | Provisional tokens cannot count as shared approval |
| D14 | No approved new design artifact at review | DESIGN_MISSING | FS3; existing comparison/Brief/Run baseline | New final layout not inferred from old DEV3/DEV4-B |
| D3 | [#88](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/88) preparation files | PREPARATION_ONLY | Design owners / I1 | Participant count 0; observations and rates not fabricated |

These dispositions refer to fetched current Notion task bodies and the initial live GitHub inventory. Initial metadata did not establish later absent-owner completion. Existing completed DEV6/DEV7/DEV3/DEV4-B remain completed; do not reopen them.

## Functional FS2 #83 merge review

Pinned head afe060d7cd73449275eace7491ffefa7ccf96c26; main base 2eec71e. Read full changed-file diff and the Risk input, contract, UI and Review transport. Scope: current-RS1 same-origin HTTP endpoints, typed baseline/group guards, independent one-axis execution UI; no new calculation engine, legal rule or financial activation.

Checks directly rerun against exact head content: Python HTTP/RS1/BF1/Review **27 passed**; TypeScript; Node **22 passed**; Vite build; RT1 contracts/state/HTTP + RV1 **5 passed**. Dependencies restored with byte hashes; original runtime source hash guard retained. Build warnings are existing large MapLibre chunk and dependency annotation notices.

All **10** PR-head GitHub checks completed success. Independently read [Node CI job](https://github.com/Ri-vo/Urban-Renewal-Financial/actions/runs/42851614218/job/129953520505): actual Chrome **156.0.8078.79** replay reports PASS for all three axes, zero, timeout gap, duplicate point, discrete goal boundary, partial coverage, delayed edit/Undo, keyboard/390px and Finance/A-B/Brief. PR prose said Chrome157, while this specific CI run log says Chrome156; the log is the version evidence for that CI replay. This environment did not locally execute Chrome and no local browser PASS is asserted.

Safety review: retained strict session/event/Run/source/mapping/accounting/horizon binding; re-read result before publish; no numbers for failed points or partial profit; zero retained; old Risk display invalidates on edit/Undo/source/workspace changes; results excluded from Brief/draft persistence; unit conversion uses decimal integer arithmetic; no exact interpolated breakeven or actual PF/legal claims. Origin/no-store/body-shape guards retained. CI addition extends rather than weakens tests.

Merge eligibility was assessed for the functional code, not future D12 visual adoption or release. No draft-design PR was made ready or merged. Post-merge main CI is a separate run; status must be read live rather than inferred from head checks.

## Existing main code mapping / do not duplicate

| Screen / contract | Current files | Functional lineage | New visual owner |
| --- | --- | --- | --- |
| Atlas / Inspector / Claim | frontend/src/features/site-selection/CandidateSelection.tsx, atlas-map.tsx, atlas-candidate.ts | FM1 #71, BM4 #74, FM2 #75; source/snapshot guards | D4 → FM2-B; Screening summary/7-axis visual gap routed to FM2-B; acceptance pending |
| Workspace / proposals | main.tsx, deal-pipeline.tsx, pipeline.ts | DEV6 #80 and integration #81 | D7 → FS5 |
| Finance / explicit binding | finance.tsx, api.ts; review_ui/selection.py | #81, BF1 #82 | D9 → FS5; explicit Site rebinding DEV8 |
| Legal detailed source reader | candidate.tsx Evidence/Claim only | Partial baseline, no P16 complete-reader proof | D6 → DEV10 |
| Cross-Site | No new Matrix implementation in initial main | X1 comparison.py remains SAME Site; different_site guard | D8 → FS1 |
| Risk | risk.tsx/risk-contract.ts/risk-input.ts; review_ui/server.py | FS2 #83 functional merge | D12 → FS2 final visual pass later |
| Same-Site A/B / Brief / Run | comparison.tsx, decision-brief.tsx, state.ts | Existing functional baseline | D14 → FS3 |

## Ready handoff / remaining D4-B gates

I1 receives functional #83 merged main, known visual gaps, candidate design PRs and current validation bounds. A submitted candidate is not an owner acceptance. Task status remains in Notion only; this is a dated technical evidence artifact, not a duplicate task tracker or policy.

Unresolved: approved versions and source rights review, actual receiving acknowledgement, FM2-B Screening routing acceptance, D13 approved components, final visual React PRs for all in-scope screens, corresponding browser Before/After, main verification and I1 final acceptance. D5/3D future implementation remains separate and is not retroactively added to current Alpha or D4-B closure. **D4-B Done=false**.

## Subsequent ownership resolution

D4-B routed the previously unowned UI-03 Screening summary/seven-axis visual gap to FM2-B, reusing existing CandidateSummary/ClaimBoundary alongside Atlas. Detailed legal reader remains D6→DEV10; shared Status components remain D13. No assignee/date/product-scope change, duplicate registry or new Rule. This is implementation routing, not final design approval or actual receiver acknowledgement. Canonical decision is in the D4-B Notion task; consumer tasks link the decision.


## Later source-integration supplement — 2026-11-11

This supplements the initial inventory above. Its earlier Draft/head/Screening-gap descriptions are a dated snapshot, not the current integration state. Screening summary/seven-axis routing was resolved to FM2-B; actual receiver acknowledgement remains pending.

Explicit code-readiness decisions were recorded in each PR after reviewing owned/disjoint paths, no production runtime/shared contract/rule/dependency changes, preserved synthetic/offline/unapproved labels, no restricted captures or redistributed source artwork, and combined replay against FS2 main 2208ee24296503e4a51e2c10abc300de3d95214e. D4 HTTP 13 + UI model 7 + original model 7, D6 A/B 8, D7 A/B 12, D8 A/B 12 and D3 synthetic aggregation 19 passed. The Review server blob matched main e9c49730f6d7021b175a951eba0d8eb38c0b1682. This was an explicit source-integration readiness assessment, not automatic readiness based only on CI.

| PR | Validated artifact head | Actual merge SHA | Disposition |
| --- | --- | --- | --- |
| #84 | 920fc4658d2281960984114f5d21011ae83dd885 | c16c504ab29d5324dea0ed813c3205d4296ae473 | Integrated candidate/preparation source; visual/participant acceptance pending |
| #85 | 81d102b1053388351a81bf8e9b115e57978413da | ce6b15e286adae79df89e9b6ca4ac626875e761d | Integrated candidate/preparation source; visual/participant acceptance pending |
| #86 | dd6ff54d0ff88936d325cec16d868b0f5347c676 | 60432a0c5d583affb7f316199831b030bee874c6 | Integrated candidate/preparation source; visual/participant acceptance pending |
| #87 | bbb9ae786cf31b3e3316042f7ec7ece9a90ab058 | e7682fcba628d39761c743430d9aed60ed0a2aac | Integrated candidate/preparation source; visual/participant acceptance pending |
| #88 | e737d9d8a67016071754f3c323feefb392808fe5 | db79dc1dba3f7995cd5fe24ed5951ad0aa32d87c | Integrated candidate/preparation source; visual/participant acceptance pending |

All PR-head gates passed: D4 11, D6/D7/D8 12 each, D3 11. D3 schema 3 additionally excludes blank/missing/unknown assistance from unaided success and rejects malformed CSV rows. Its real CSV remains header-only: zero participants, zero observations, success_rate=null.

Main after these five integrations is db79dc1dba3f7995cd5fe24ed5951ad0aa32d87c. Postmerge CI is a distinct live check; do not infer its outcome from head checks. This audit supplement itself changes no product code or policy. Final visual selection, D13 approved assets, receiving acknowledgement, production React adoption, new browser/participant evidence and I1 release remain outstanding under their owning Notion tasks. All six design/research tasks remain ongoing / Done=false. Source merge completes only their repository-integration substep.
