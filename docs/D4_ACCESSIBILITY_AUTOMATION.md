# D4 automated accessibility evidence (initial scope)

This is an **offline smoke audit**, not NVDA validation, not WCAG certification and not an eight-screen acceptance. The audit uses the existing `tests.rt6_browser.review_server` loopback fixture server, built React UI, Playwright Chromium and axe-core WCAG 2.0/2.1 A/AA rules.

## Reproduce

From repository root (Python 3.12, Node 22):

```sh
python -m pip install -r requirements-dev.txt
python -m pip install playwright==1.64.1
npm --prefix frontend ci
npm --prefix frontend install --no-save --package-lock=false axe-core@4.10.3
npm --prefix frontend run build
python -m playwright install chromium
python -m tests.d4_accessibility tmp/d4-accessibility
```

Evidence: `report.json`, `report.md`, and screenshots under `tmp/d4-accessibility/`. The command returns nonzero for violations, setup/runtime errors or missing dependencies. The report preserves `not_run` for NVDA and does not claim coverage of unobserved D4 screens.

**Not yet validated:** actual NVDA speech/keyboard reading, manual focus order, all eight D4 states, real-site map, external data, and regulatory/financial correctness. Follow-up should extend state coverage, capture keyboard focus and actual NVDA evidence on Windows. CI status and artifacts are authoritative for execution; code existence is not proof of a passing run.
