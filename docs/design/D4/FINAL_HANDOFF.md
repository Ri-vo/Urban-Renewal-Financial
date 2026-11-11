# D4 final authored design v0.7 — A

Task: https://app.notion.com/p/c33974d21a6d839dac7481cf1960b7cd

Canonical authored visual/flow artifact: [prototype-v0.7.html](prototype-v0.7.html),
variant A. B and v0.4/v0.5 remain comparison/history artifacts. This final authored
selection does not claim team adoption, D13 asset approval or receiver acceptance.

v0.7 closes two remaining state defects: filtering to another candidate cannot
leave the excluded candidate's Inspector or Finance-entry evidence visible;
Screening hides prior candidate values for loading, empty, error and synthetic
outside states. Invalidating a source closes/clears open evidence. Candidate
rows use explicit stacked layout and minimum height to avoid text collisions.

## Source / visual / implementation boundary

The canonical artifact is a synthetic design prototype. `api-review.html` remains
a separate actual-offline-HTTP inspection aid; its narrow-screen layout is not
silently substituted for A's separate-detail/return flow. FM2-B consumes A's
visual/flow rules and the API aid's validated Site/version/snapshot/Claim binding.
Production React implementation, product E2E and release remain separate tasks.
Rule OFF, null/zero/unit and source/currentness boundaries remain unchanged.

## Reproduce

```
node --test docs/design/D4/final-state.test.cjs
node docs/design/D4/build_static_samples.cjs
```

Six VM/DOM-model regressions validate the new state behavior. The exporter
produces 13 labelled static HTML states at explicit 390/768/1440px width rules.
For optional print QA, install WeasyPrint 70.0, PyMuPDF and Pillow in a local
environment, then run `python docs/design/D4/render_static_samples.py`.
These optional rendering dependencies are not added to production requirements.

Committed QA boards:

- [Atlas widths and separate detail](samples/final-atlas-widths.png)
- [Screening widths](samples/final-screen-widths.png)
- [Screening counterexamples](samples/final-screen-states.png)

Boards are VM-produced markup rendered by a print engine, **not Chrome captures**.
Width rules are explicitly resolved for the print renderer. Native controls,
flex/grid layout, horizontal scrolling, focus, keyboard and screen-reader behavior
can differ in a browser. The narrow Screening table intentionally retains a
610px semantic table within a focusable scrolling container; the print engine
clips its offscreen columns instead of demonstrating interactive scrolling.
Generated HTML files are reproducible intermediates, not claimed browser results.

## Remaining closeout evidence

| Gate | Current evidence | Required next input |
| --- | --- | --- |
| Final design adoption | Authored A selection and critique recorded | Actual final adoption/approval disposition in D4 |
| D13 reuse | Provisional labels/colors and independent Claim axes | Approved D13 asset version, mapping and applied artifact |
| Candidate accessibility/interaction | Contrast arithmetic, labels, native controls, VM focus/state checks, static widths | Actual candidate mobile/keyboard/focus/SR verification with exact version and limitations |
| FM2-B receiving | Versioned visual/field/state/Gap package submitted | Actual receiver's accept/revise/hold disposition and evidence |

Do not turn a submitted package, CI result or authored decision into somebody
else's acknowledgement. Detailed progress/DoD stays in the Notion task; this
file only describes versioned source and reproducibility. D4 Done remains false
until its original remaining gates have evidence.
