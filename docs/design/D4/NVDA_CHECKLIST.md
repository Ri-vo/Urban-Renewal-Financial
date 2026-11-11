# D4 TSX v1.1 — Windows Chrome + NVDA verification

This checklist is **not executed**. Earlier v0.5 HTML NVDA observations are preserved separately. Do not mark any item passed without hearing/observing it in this exact TSX build.

## Open the offline review bundle

1. Extract `D4_NVDA_PREVIEW.zip` into a normal folder on Windows.
2. Open a terminal in that folder. With existing Python 3, run `py -3 -m http.server 8778 --bind 127.0.0.1 --directory dist` (or `python -m http.server ...` if Python is exposed as `python`). Keep this window open. Nothing installs automatically.
3. Open `http://127.0.0.1:8778/d4.html?layout=a` in Chrome. Start NVDA and use your normal speech settings. B is available at `?layout=b` and remains an unapproved structural experiment.
4. Record `manifest.json` source head and hashes with your results. This bundle has synthetic fixtures, no live API/map/calculation connection and no real project data. The source manifest is provenance, not an accessibility certificate.

If Python 3 is unavailable, the existing repository `npm --prefix frontend run dev` path can serve the preview instead. No specific NVDA speech wording or voice is required; semantic content and focus behavior are the acceptance target.

## Environment and evidence (fill manually)

| Field | Observed value |
| --- | --- |
| Tester / timestamp / timezone | NOT RECORDED |
| Bundle source head / manifest hash | NOT RECORDED |
| Windows / Chrome / NVDA versions | NOT RECORDED |
| Viewport / browser zoom / Windows scaling | NOT RECORDED |
| Speech Viewer/log/screenshot reference, if used | NOT RECORDED |
| A/B layout | NOT RECORDED |

## Checks (all NOT RUN)

| ID | Action | Expected observable result | Actual / pass-fail |
| --- | --- | --- | --- |
| SR-01 | Tab to `본문으로 이동`, Enter | Main content is reached, next Tab can reach candidate search | NOT RUN |
| SR-02 | Reach candidate search by Tab, type `신길`, Enter | Search result/status feedback is perceivable; source is synthetic, stage/scope unverified; no old excluded detail | NOT RUN |
| SR-03 | Tab to `신길 B 검토 후보`, Enter | Focus moves to selected candidate heading and candidate name is heard without extra navigation | NOT RUN |
| SR-04 | Tab to `근거 확인`, Enter | A named dialog (`근거와 확인 범위`) is announced. Source/date/area/unknown scope can be read in a sensible order | NOT RUN |
| SR-05 | Tab / Shift+Tab inside dialog, then Escape | Focus remains in dialog; Escape returns to its opener; background controls are not operated while modal is open | NOT RUN |
| SR-06 | Activate `사전 검토 →` | Screening heading is focused/heard; legal assessment is unknown, Rule OFF and necessary follow-up documents remain perceivable | NOT RUN |
| SR-07 | Change state to Loading, empty and error | State feedback is heard after changing state; error is not described as successful zero; prior candidate numbers/Claim are absent | NOT RUN |
| SR-08 | Restore normal, select valid-zero and unknown fixtures | `0 ㎡` and `미확인 — 0 아님` remain distinguishable by speech | NOT RUN |
| SR-09 | Choose stale state | Prior values are hidden; stale reason and next action are perceivable, not narrated as current finance/legal results | NOT RUN |
| SR-10 | Open Finance entry guidance, then close | It is guidance only, no calculation/session is performed; focus returns to the initiating control | NOT RUN |
| SR-11 | Return to Atlas and to candidate list | Same selected candidate and search context are retained; selected state is perceivable | NOT RUN |
| SR-12 | At narrow width, reach Screening table with keyboard and scroll horizontally | Table name, headers and independent axes remain navigable; only the table needs horizontal scroll | NOT RUN |
| SR-13 | Repeat relevant checks in B | Collapsed axis summaries expose label/state and expanded reasons are readable; legal limitation stays outside collapsed details | NOT RUN |

Actual Windows browser zoom 200%/400% and Windows contrast settings should be recorded separately when tested. Automated 640/320 CSS-pixel reflow and Chromium forced-colors emulation are not substitutes for these observations. A silent state announcement or wrong focus is a failure: record the exact action/source version and fix/retest; do not infer a pass from CI.

Final D4 also needs approved D13 assets, P26 acceptance, FM2-B actual receipt and the required repository merge. This checklist does not grant any of those approvals.
