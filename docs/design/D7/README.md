# D7 — Workspace / Deal Pipeline candidate v0.1

## R1–R4 result and decision

[Research](research.html) directly studies NPS outdoor exhibition typography, LOC card-catalog repeated labels and GOV.UK summary-list alignment. NPS and LOC are non-software sources. The [authored Copy experiment](copy-experiments.svg) tests a title strip, margin hierarchy and repeated field rhythm. Rights are recorded in references.json; no third-party photographs/fonts/marks/code are copied.

[A](a.html): three equal entry cards plus continuous record ledger. [B](b.html): broad workspace with separate proposal cards. [Comparison](comparison.png): original UI-01 dashboard and A/B placed together. A is recommended for repeated resume work; B remains an alternate for low proposal counts. This is a design hypothesis, not team approval.

| Criterion | UI-01 old baseline | A | B | Review |
| --- | --- | --- | --- | --- |
| Entry | Six workflow-stage cards | Atlas / received proposal / assumed Finance equally visible | Same three entry choices, wider cards | Avoid serial Atlas-only dependency |
| Proposal density | Recent-project summary | Fixed record fields and action position | Three independent cards | A exposes more context with predictable reading order |
| Identity | Single project context | Same SITE-EXAMPLE-A across two separate cases | Same two proposal cards retained | Site reference normalization never merges proposals |
| Judgment/Run | High-level current-work label | Archived / manual judgment / no current Run separate | Same labels in each card | No old numbers restored on resume |
| Mobile | Desktop image only | Entry cards and ledger stack | Cards one column | Real overflow and keyboard return unverified |

## P17/P18 State/Field/Action mapping

| UX meaning | Shipped producer contract | Candidate display/action | Failure / limit |
| --- | --- | --- | --- |
| Local proposal identity | pipeline.ts DealCase.local_deal_id/display_name/entry_origin | Register local proposal without official Site | CASE-xxx in prototype is a synthetic display key, not the production UUID schema |
| Source/hint | provenance/official_id_hint | Keep manual hint distinct from verified link | Never resolve official Site from same name/address |
| Lifecycle | lifecycle active/archived | Archive or unarchive without deletion | Save failure leaves original record and entered text intact |
| Official Site reference | identity/identityReason/siteReferences | Same Site may have multiple independent proposals | officialId/jurisdiction/scope/edition/source/version must all match before normalization |
| Review inputs/decision/note | per-case draftKey + reviewState | Resume same proposal; inherited judgment label | Never fall back to another case's draft key; never restore a Run from draft |
| Current analysis | Session.view and currentResult selector | Current Run absent / needs recalculation | Site/inputs/source changed → hide output; old judgment not newly approved |
| Persistence | urban-deal-pipeline-v1 and urban-deal-review-v1:UUID | Product same-tab limit displayed | Prototype uses memory only; same-tab reload persistence not implemented in candidate |

Transitions: Workspace→Atlas boundary; Workspace→manual registration→A/B case switch→resume→same list; archive→archive view→unarchive. Saving failure retains text and original objects. Empty name is rejected. Identical names create separate local proposals. Two same-Site examples preserve distinct manual decisions. Entry buttons explicitly announce downstream screen boundaries instead of claiming working APIs.

## FS5 visual handoff

Reuse DEV6/DEV7 main functions in pipeline.ts/deal-pipeline.tsx/main.tsx. DEV6 PR80 and integrated PR81 are functional baseline, not a new visual approval. FS5 owns layout/token/component style changes: equal entry cards, ledger vs record cards, review-resume status, lifecycle vs decision vs Run, save/error recovery, mobile/focus continuity. D9/DEV8 owns actual Finance creation and explicit Site rebinding. Candidate registration/archive is memory-only; production same-tab storage remains existing DEV6-owned behavior. Do not add a second registry.

D3 observation: select non-Atlas entry, register two same-name proposals, resume same Site different proposal without mixing notes, distinguish archive/hold/legal suitability, recover failed save, explain same-tab limit. Receiving acknowledgement and final visual approval pending.

Task: https://app.notion.com/p/414974d21a6d811bae2ac32a1946e431
Base inspected: `2eec71e9edbe9d2ebc21125789c631b061c291ff`.

## Component and accessibility contract

Body text 15px/1.6; secondary 13px; page heading 35px (29px narrow). Ink #192E37, action #205E55, paper #FFFFFF, canvas #F4F1EB; warnings #73480D on #FFF0DD. Spacing 8/12/16/20/24/32px; 1px boundaries; radius 3–7px. Status always includes text and reason, never color alone. No decorative motion. D13 values remain provisional, not an approved shared token set.

Keyboard: skip link → review controls → main task actions → evidence details → return. Native buttons/selects/details/dialog; 3px visible outline; input labels and dialog names. Dialog close/Escape must return to the initiating control. Narrow: ≤1000px single main column, ≤600px stacked entry/record cards; D8 preserves semantic table with contained horizontal scroll and focusable wrapper. Browser focus order, SR behavior, 390/768/1440px overflow, contrast and touch target audit remain unexecuted. The Node DOM model cannot validate those properties.

## Verification boundary

Run `node docs/design/D7/verify.cjs` from repository root. `verification.json` contains the executed deterministic handler/state assertions. This is Node VM + a minimal DOM model, not browser E2E or participant observation. PNGs are static print-renderer previews; JavaScript state transitions are not executed by the image renderer. Native details/form layout may differ from Chrome. Original source images, third-party artwork, fonts and brand assets are not redistributed. All screen names/numbers/dates are synthetic.

This candidate is **DESIGN_CANDIDATE / unapproved**. A is the author's recommendation; B is retained as a rejected/alternate hypothesis. Final adoption, D13 approval, actual receiving-owner acceptance, React implementation, browser evidence and release are separate gates. Do not mark the task Done from this PR alone. No production frontend/API/model/rule is modified.


## A/B regression follow-up

Resume return now restores the initiating proposal control; failed archive and blank registration preserve the previous record/key state. Both HTML variants are now executed independently: `node docs/design/D7/verify.cjs a` and `node docs/design/D7/verify.cjs b`. Current local result: 6 checks per variant, 12 total. The scoped design-prototype CI matrix runs the same handlers on each PR change. verification.json records both variants; it does not claim visual, browser focus-order, keyboard, screen-reader, participant, legal or production API acceptance. Existing PNGs remain the original static visual previews; these changes do not alter their layout.
