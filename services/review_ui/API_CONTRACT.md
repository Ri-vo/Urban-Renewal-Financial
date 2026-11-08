# Review UI API contract

## Ownership and sources of truth

- **Review UI** owns requests, state, and presentation. Start with the [React entry](../../frontend/src/main.tsx), [API client](../../frontend/src/api.ts), [state selectors and restoration](../../frontend/src/state.ts), and [startup instructions](README.md).
- **Providers** own routes and wire behavior. Read [Review UI server](server.py) and [source selection](selection.py) for inspection and Site binding, then [X1 API](../x1_consumer/api.py) and [session store](../x1_consumer/sessions.py) for session and comparison behavior. X1 delegates screening and calculations to the existing services. The UI displays their results.
- **Schemas** define payloads inside the HTTP responses. [B1](../data_adapter/schema.json) covers the inspected source, [X1](../x1_consumer/schema.json) covers the session view and references B1/B2, [B2](../screening_adapter/schema.json) covers screening, and the [comparison schema](../x1_consumer/comparison.schema.json) covers comparisons. The [DEV1 exchange schema](../../urban-renewal-data/contracts/dev1-v1.schema.json) covers the engine boundary. The X1 schema only partially constrains nested requests, results, Claim, and Finance Safety. Use code and tests for route wrappers and cross-payload bindings.
- **Fixtures and checks** live in [source fixtures](../../tests/fixtures/b1/), [DEV1 fixtures](../../urban-renewal-data/fixtures/dev1/), [HTTP tests](../../tests/test_review_ui.py), [state tests](../../frontend/tests/state.integration.ts) and the [Chrome replay](../../tests/rt6_browser.py). Use these for examples and expected behavior. Approved product policy lives in [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032).

## Invariants

- **Official evidence and assumptions.** A selected source binds Site identity and provenance. Plan and finance values retain their assumed status. Unverified identity, boundary, and approval edition stay unverified independently of scenario calculation.
- **Null and zero.** Preserve null for unknown or unsupported values. Zero represents an explicit value or a successful empty result. Keep failed or stale retrieval distinct from an empty result.
- **Stale snapshots.** Keep session, event, and result bindings aligned with current inputs and source. Edit, undo, or incompatible replies invalidate old results and comparison deltas. Restore inputs and context, then recalculate.
- **Rule OFF.** Keep unapproved real rules inactive, legal status at `needs_expert`, and unknown thresholds null. A supported assumption-based scenario can still calculate.
- **Finance safety.** Surface unsupported inputs and warnings, and suppress results when the current model cannot calculate. Scenario output carries no actual PF or distribution eligibility. See the [finance safety handoff](../x1_consumer/FINANCE_SAFETY_HANDOFF.md).

## Run the checks

From the repository root with Python and Node available:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest tests/test_review_ui.py tests/test_x1_api.py tests/test_x1_comparison.py -q
python -m tests.rt1_http_runner
```

Use an LF checkout on Windows (`git clone -c core.autocrlf=false`) because the screening adapter verifies the upstream source bytes.

The root Python suite and loopback React contracts run in CI. See the [startup instructions](README.md) to replay the built Review app in Chrome. I1 owns product-level integration.
