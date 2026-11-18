# B1 scope and merge review — 2026-11-05

The user's follow-up explicitly separates the independently deliverable B1 adapter
from actual X1/DEV2 consumption. This decision supersedes the initial consumer-based
draft hold; it does not waive an adapter defect, CI failure or R3 source limitation.

## Ownership / acceptance

| Owner | Required evidence |
| --- | --- |
| B1 | Exact R3 reuse provenance; executable versioned Site/DataEvidence API/schema; deterministic Mock/Recorded modes and bounded opt-in Live seams; explicit missing/zero/empty/auth/timeout/malformed/stale/version/source-failure states; safe recorded fallback; representative handoff fixtures and automated contract tests; current-main regressions/CI; successful merge |
| X1 | Adopt/align b1-data-v1 with Site→Screening→Plan→Finance contracts; consumer-level identity/version/unit/provenance/unknown checks; stale/out-of-order/changed/undo/error regressions; preserve source restrictions and reject reference-sample promotion |
| DEV2 | Wire actual Atlas/Screening consumers to B1 through the X1 contract; expose Mock/Recorded/Live and stale/error/fallback states; Site selection→Plan edit→Finance refresh end-to-end tests including invalid/late responses and missing PNU/geometry |
| R3 / R2 | Independent accuracy/coverage, official boundaries/PNU population, legal interpretation, source dates, service operating/licensing conditions and market access; unchanged by B1 completion |

X1 and DEV2 explicitly depend on B1's API/schema, source version, evidence metadata
and `tests/fixtures/b1`, and on R3 evidence for any observed-data claims. B1's
`consumer.py` is a proposed handoff seam, never evidence of finished downstream work.

## Review and bounded repairs

- Reviewed current main `5d8380b2ca63b43c82912af128281ad4973b384d` against PR #9.
  Merged it into the B1 branch (rather than rewriting published history). DEV1
  adds offline C1/Finance code; no Atlas/X1/DEV2 application consumer exists there.
- Verified 21 selectively imported R3 files against their exact original commit
  and import hashes. Original R3 evidence/branch/PR #1 remain unchanged.
- Found and reproduced two adapter defects before fixing them: Mock unnecessarily
  read the recorded Site file, and inconsistent feature totals could be classified
  as legitimate empty. Mock now runs independently of recorded files; invalid,
  negative, boolean or nonzero totals accompanying empty records fail closed as
  `malformed_response`. Added regression tests, plus capture-storage failure coverage.
- No financial calculations, GIS campaign, live data acquisition or frontend changes.
- Expanded existing CI to run the 33 DEV1 regressions after current-main integration.

## Verification

Historical run logs and command/exit-code records are in the [archived evidence directory](https://github.com/Ri-vo/Urban-Renewal-Financial/tree/d495398392d7189924ad128ebbc2ce16bc5c81e6/services/data_adapter/evidence).
Required local gates: B1 26 tests, C1 46 tests, DEV1 33 tests, source/import hash
verification, source compilation and diff whitespace checks. GitHub PR and merge
CI links and final merge SHA are recorded in the B1 Notion task and PR #9.

Disposition: adapter review passes when those gates pass. B1 stays incomplete until
merge is confirmed. X1/DEV2 remain incomplete after B1 merge. R3 source limitations
listed in README/VALIDATION are retained; no official coverage, legal pass, land
price, development revenue or commercial operating approval is established.
