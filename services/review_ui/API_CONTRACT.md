# Review UI API contract

## Ownership and sources of truth

- **Review UI** owns requests, state, and presentation. Start with [app.js](app.js) for calls and rendering, [state.js](state.js) for reply acceptance and restore, and [README](README.md) to start the offline UI.
- **Providers** own routes and wire behavior. Read [Review UI server](server.py) and [source selection](selection.py) for inspection and Site binding, then [X1 API](../x1_consumer/api.py) and [session store](../x1_consumer/sessions.py) for session and comparison behavior. X1 delegates screening and calculations to the existing services. The UI displays their results.
- **Schemas** define payloads inside the HTTP responses. [B1](../data_adapter/schema.json) covers the inspected source, [X1](../x1_consumer/schema.json) covers the session view and references B1/B2, [B2](../screening_adapter/schema.json) covers screening, and the [comparison schema](../x1_consumer/comparison.schema.json) covers comparisons. The [DEV1 exchange schema](../../urban-renewal-data/contracts/dev1-v1.schema.json) covers the engine boundary. The X1 schema only partially constrains nested requests, results, Claim, and Finance Safety. Use code and tests for route wrappers and cross-payload bindings.
- **Fixtures and checks** live in [source fixtures](../../tests/fixtures/b1/), [DEV1 fixtures](../../urban-renewal-data/fixtures/dev1/), [the HTTP/UI flow](../../tests/test_review_ui_flow.py), and [state tests](state.test.cjs). Use these for examples and expected behavior. Approved product policy lives in [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032).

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
python -m pytest tests/test_review_ui_flow.py tests/test_review_ui.py tests/test_review_ui_state.py tests/test_x1_api.py tests/test_x1_comparison.py -q
```

Use an LF checkout on Windows (`git clone -c core.autocrlf=false`) because the screening adapter verifies the upstream source bytes.

The existing root suite runs these offline checks in CI. The flow uses actual UI handlers and the local HTTP provider with a DOM double. Browser E2E belongs to [I1](https://app.notion.com/p/298605450adc83b2a769814bbed1f2da).
