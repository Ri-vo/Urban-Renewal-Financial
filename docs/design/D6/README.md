# D6 — Evidence reader candidate v0.1

## R1–R4 result and decision

New references in [research.html](research.html)/[references.json](references.json): LOC card catalog, NPS wayside exhibition and GOV.UK details. Two non-software sources supply repeated label positions, information scale and margin rhythm. Each source was checked 2026-11-11. Linked originals carry their own rights; no image or font license is presumed. The directly authored [copy experiment](copy-experiments.svg) isolates those principles before transforming them into two evidence readers.

Open [A](a.html) and [B](b.html). A uses a narrow numbered index and one continuous reading sheet; B makes source index and reading sheet two equally prominent panels. [Comparison](comparison.png) places the old UI-03 screening baseline beside both independent variants; old UI-03 never included this detailed reader. Different screen coverage prevents any numeric usability-performance claim.

| Criterion | Existing UI-03 baseline | A | B | Disposition |
| --- | --- | --- | --- | --- |
| First reading | Screening facts/constraints | Primary limitation before document value | Split metadata/reading panels | Recommend A: less competing first attention |
| Source/edition | Supporting context but no full reader | Fixed fields then on-demand locator | Wide side panel | B makes metadata visible but reduces reading width |
| Number truth | Observation vs permission needs explanation | 50% documented example beside null legal value | Same safety contract | Keep text and null, no green PASS |
| Narrow layout | Desktop PNG only | Numbered index stacks before reader | Two columns collapse to one | Both need Chrome validation |
| State failure | High-level warning | 404/rights/unknown/conflict/stale/retired choices | Same states | State-specific remedy maintained |

This is a heuristic review of code/static renderings, not a user success-rate comparison. Static render inspection corrected unwanted closed-dialog exposure in the print renderer and heading orphan wraps. Final team acceptance is pending.

## P16 nine-field exposure/action matrix

| Semantic group | Exposure | Action / missing fallback | Actual provider boundary |
| --- | --- | --- | --- |
| Identity | Supporting, conflict promoted Primary | Keep local and official IDs separate; unresolved crosswalk unlinked | B1 site_id/version; official crosswalk not supplied |
| Source | Supporting → on-demand locator | Exact source/title/article/page; 404 vs rights vs attachment unknown | DataEvidence source_id/source_url; page locator not guaranteed |
| Version | Conflict/currentness Primary; dates Supporting | Do not auto-select latest edition; compare publication/effective/collection dates | reference_date/retrieved_at/source_version; legal edition chain missing |
| Scope | Missing applicability scope Primary | Jurisdiction/stage/lot/legal area/exception must bind; adjacency is not applicability | spatial_scope/Claim reason; legal parcel/exception linkage missing |
| Applicability | Primary | Rule OFF/needs_expert; no legal permission conclusion | claim_boundary legal_rule_active=false, legal_threshold=null |
| Calculation | Observation label Primary/Supporting | Source 50% or explicit 0% distinct from checked limit null | Observed field + evidence.unit; no invented legal quantity |
| Reason | Primary for current task blocker | Unknown, 404, denied, conflict, stale each gets remedy | Existing reason/source/claim state; semantic examples are not new API enums |
| Action/Return | Primary next action + on-demand original | Return to same Site/Scenario/Brief; no old result revival | UI context contract for DEV10; current API lacks reader routing model |
| Rights | Supporting or Primary if access blocked | No copied original/PDF/summary presented as official | usage_rights/limitations; attachment permissions not verified |

## State / transition / acceptance

Normal Inspector→specific source→same Inspector (N1); Screening observed value→missing applicability→safe return (N2); Brief historical snapshot→source→same memo (N3). Entry selector explicitly identifies each context. The prototype simulates return boundaries; it does not navigate the production router.

F1 documented value is not legal PASS; F2 version conflict shows both v1=50%/v2=60% without average/latest selection; F3 adjacent geometry has no legal conclusion; F4 404/denied/unknown remains distinct from law absence; F5 stale Brief hides historical numeric value. Explicit 0% belongs only to synthetic source observation; legal value remains null. Rule status is still OFF. `evidence_reviewed`, `validated`, `active_limited`, `blocked`, `retired` remain operations vocabulary, not permission to activate. Retired is an explicitly future-state example; current active real Rules remain zero.

## DEV10 handoff / implementation gap

Owner: DEV10; common states: D13; user observation: D3. Reuse existing ClaimBoundary, DataEvidence and Site/snapshot guards; add staged reading component, exact locator availability, context-return token, original-access reason, current/historical distinction and source conflict grouping. Do not invent absent legal edition/scope/API data or duplicate the legal engine. Exact same-context focus restoration and mobile reader need browser proof. Receiving acknowledgement is pending; this document is a submitted candidate, not acceptance.

Task: https://app.notion.com/p/96d974d21a6d829abde801eff92c587a
Base inspected: `2eec71e9edbe9d2ebc21125789c631b061c291ff`.

## Component and accessibility contract

Body text 15px/1.6; secondary 13px; page heading 35px (29px narrow). Ink #192E37, action #205E55, paper #FFFFFF, canvas #F4F1EB; warnings #73480D on #FFF0DD. Spacing 8/12/16/20/24/32px; 1px boundaries; radius 3–7px. Status always includes text and reason, never color alone. No decorative motion. D13 values remain provisional, not an approved shared token set.

Keyboard: skip link → review controls → main task actions → evidence details → return. Native buttons/selects/details/dialog; 3px visible outline; input labels and dialog names. Dialog close/Escape must return to the initiating control. Narrow: ≤1000px single main column, ≤600px stacked entry/record cards; D8 preserves semantic table with contained horizontal scroll and focusable wrapper. Browser focus order, SR behavior, 390/768/1440px overflow, contrast and touch target audit remain unexecuted. The Node DOM model cannot validate those properties.

## Verification boundary

Run `node docs/design/D6/verify.cjs` from repository root. `verification.json` contains the executed deterministic handler/state assertions. This is Node VM + a minimal DOM model, not browser E2E or participant observation. PNGs are static print-renderer previews; JavaScript state transitions are not executed by the image renderer. Native details/form layout may differ from Chrome. Original source images, third-party artwork, fonts and brand assets are not redistributed. All screen names/numbers/dates are synthetic.

This candidate is **DESIGN_CANDIDATE / unapproved**. A is the author's recommendation; B is retained as a rejected/alternate hypothesis. Final adoption, D13 approval, actual receiving-owner acceptance, React implementation, browser evidence and release are separate gates. Do not mark the task Done from this PR alone. No production frontend/API/model/rule is modified.


## A/B regression follow-up

No screen behavior changed in this follow-up. Both HTML variants are now executed independently: `node docs/design/D6/verify.cjs a` and `node docs/design/D6/verify.cjs b`. Current local result: 4 checks per variant, 8 total. The scoped design-prototype CI matrix runs the same handlers on each PR change. verification.json records both variants; it does not claim visual, browser focus-order, keyboard, screen-reader, participant, legal or production API acceptance. Existing PNGs remain the original static visual previews; these changes do not alter their layout.
