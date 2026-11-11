import assert from 'node:assert/strict';
import test from 'node:test';
import { createReviewController, fieldText, selectable, validateInspection, validateSelection } from './review-api.mjs';
const origin = process.env.D4_TEST_ORIGIN;
assert.ok(origin, 'Run through test_api_demo.py to use the actual Review HTTP server');
const send = (path, options) => fetch(origin + path, options);
const raw = async (path, options) => { const response = await send(path, options); return { response, body: await response.json() }; };
const first = controller => controller.state.source.records[0].site_id;
const deferred = () => { let resolve; const promise = new Promise(r => { resolve = r; }); return { promise, resolve }; };

test('same-origin harness serves external modules under the unchanged restrictive CSP', async () => {
  for (const path of ['/design/d4/', '/design/d4/api-review.css', '/design/d4/api-review.mjs', '/design/d4/review-api.mjs']) {
    const response = await send(path); assert.equal(response.status, 200);
    assert.match(response.headers.get('content-security-policy'), /script-src 'self'/);
    assert.doesNotMatch(response.headers.get('content-security-policy'), /unsafe-inline/);
    assert.equal(response.headers.get('cache-control'), 'no-store');
  }
  assert.equal((await send('/design/d4/review-api.mjs?invalid=1')).status, 400);
});

test('Mock actual HTTP selection requires confirmation, preserves binding, and releases only its own session', async () => {
  const controller = createReviewController({ send });
  assert.equal(controller.state.source, null);
  await controller.inspect('mock'); assert.equal(controller.state.source.mode, 'mock');
  await controller.select(first(controller));
  await assert.rejects(controller.connect(false), /explicit_assumed_mapping_required/);
  await controller.connect(true);
  const session = controller.state.session; assert.ok(session, controller.state.error);
  assert.equal(session.view.snapshot_id, controller.state.source.snapshot_id);
  assert.equal(session.view.claim_boundary.legal_rule_active, false);
  assert.equal(session.view.legal_status, 'needs_expert');
  assert.equal(session.view.result, null);
  await controller.clearSelection();
  assert.equal(controller.state.session, null);
  assert.equal((await send('/api/x1/sessions/' + session.session_id)).status, 404);
});

test('Recorded HTTP data is dated observation, not invented fixture identity/area/geometry', async () => {
  const controller = createReviewController({ send }); await controller.inspect('recorded');
  const site = controller.state.source.records[0];
  assert.notEqual(site.site_id, 'MOCK-001'); assert.equal(site.fields.geometry.value, null);
  assert.equal(site.fields.legal_site_area_m2.value, null);
  assert.ok(site.fields.site_name.evidence.reference_date);
  assert.ok(site.fields.site_name.evidence.retrieved_at);
  await controller.select(site.site_id); await controller.connect(true);
  assert.ok(controller.state.session, controller.state.error);
  assert.equal(controller.state.session.view.claim_boundary.axes.official_identity.state, 'unknown');
  assert.equal(controller.state.session.view.claim_boundary.legal_threshold, null);
  await controller.dispose();
});

test('successful empty differs from failure/stale and cannot select a previous candidate', async () => {
  const controller = createReviewController({ send });
  for (const name of ['empty', 'auth_error', 'timeout', 'source_failure', 'stale', 'version_changed']) {
    await controller.inspect('mock'); await controller.select(first(controller));
    await controller.inspect(name);
    assert.equal(controller.state.selected, null); assert.equal(controller.state.session, null);
    assert.equal(selectable(controller.state.source), false);
    assert.equal(controller.state.source.state, name);
    if (name === 'empty') assert.deepEqual(controller.state.source.records, []);
    else if (['auth_error', 'timeout', 'source_failure'].includes(name)) assert.equal(controller.state.source.records, null);
    await assert.rejects(controller.select('MOCK-001'), /source_not_selectable/);
  }
  await controller.dispose();
});

test('Recorded fallback is explicit and retains original failed state through POST', async () => {
  const controller = createReviewController({ send }); await controller.inspect('auth_error');
  assert.equal(controller.state.fallback, false); assert.equal(controller.state.source.mode, 'mock');
  await controller.useFallback(); assert.equal(controller.state.source.mode, 'recorded');
  assert.equal(controller.state.inspection.response.state, 'auth_error');
  await controller.select(first(controller)); await controller.connect(true);
  assert.ok(controller.state.session, controller.state.error);
  assert.equal(controller.state.session.source_selection.original_state, 'auth_error');
  assert.equal(controller.state.session.source_selection.use_fallback, true);
  await controller.dispose();
});

test('response mismatch and duplicate candidate IDs fail closed', async () => {
  const base = (await raw('/api/review/source?case=mock')).body;
  for (const mutate of [
    reply => { reply.view.snapshot_id = '0'.repeat(64); },
    reply => { reply.fixture_case = 'recorded'; },
    reply => { reply.response.records.push(reply.response.records[0]); },
    reply => { reply.financial_mapping_verified = true; },
  ]) {
    const reply = structuredClone(base); mutate(reply);
    assert.throws(() => validateInspection(reply, 'mock'));
  }
});

test('disposing a failed or fallback source removes every old selection path before the next query', async () => {
  const controller = createReviewController({ send });
  for (const fallback of [false, true]) {
    await controller.inspect('auth_error');
    if (fallback) await controller.useFallback();
    await controller.dispose();
    assert.equal(controller.state.inspection, null); assert.equal(controller.state.source, null);
    assert.equal(controller.state.fallback, false); assert.equal(controller.state.error, null);
    assert.equal(controller.state.uncertainCreation, false);
    await assert.rejects(controller.useFallback(), /fallback_not_selectable/);
  }
  await controller.inspect('mock'); assert.equal(controller.state.source.mode, 'mock');
  await controller.dispose();
});

test('late GET cannot replace a newer source even when cancellation is ignored', async () => {
  const ready = deferred(), deliver = deferred(); let hold = true;
  const controlled = async (path, options) => {
    if (hold && path.includes('case=mock')) {
      hold = false; const { body } = await raw(path, { ...options, signal: undefined });
      ready.resolve(); await deliver.promise; return Response.json(body);
    }
    return send(path, options);
  };
  const controller = createReviewController({ send: controlled });
  const old = controller.inspect('mock'); await ready.promise;
  await controller.inspect('recorded'); const snapshot = controller.state.source.snapshot_id;
  deliver.resolve(); await old;
  assert.equal(controller.state.source.mode, 'recorded'); assert.equal(controller.state.source.snapshot_id, snapshot);
  await controller.dispose();
});

test('late successful selection is not shown and its known abandoned destination is released', async () => {
  const ready = deferred(), deliver = deferred(); let created;
  const controlled = async (path, options) => {
    if (path === '/api/review/sessions') {
      const { body } = await raw(path, { ...options, signal: undefined }); created = body.session_id;
      ready.resolve(); await deliver.promise; return Response.json(body, { status: 201 });
    }
    return send(path, options);
  };
  const controller = createReviewController({ send: controlled }); await controller.inspect('mock');
  await controller.select(first(controller)); const pending = controller.connect(true); await ready.promise;
  await controller.inspect('recorded'); deliver.resolve(); await pending;
  assert.equal(controller.state.session, null); assert.equal(controller.state.source.mode, 'recorded');
  assert.equal((await send('/api/x1/sessions/' + created)).status, 404); await controller.dispose();
});

test('selection mismatches and legal promotion never produce a displayed session', async () => {
  const inspection = (await raw('/api/review/source?case=mock')).body;
  const source = inspection.response, site = source.records[0];
  const body = { source_case: 'mock', source_snapshot: source.snapshot_id, site_id: site.site_id, use_fallback: false, confirm_assumptions: true };
  const reply = (await raw('/api/review/sessions', { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } })).body;
  const expected = { source, site, body, originalState: source.state };
  for (const mutate of [
    value => { value.view.mapping.site_id = 'another-site'; },
    value => { value.view.claim_boundary.source_snapshot = '0'.repeat(64); },
    value => { value.view.claim_boundary.legal_rule_active = true; },
    value => { value.view.claim_boundary.legal_threshold = 50; },
    value => { value.source_selection.use_fallback = true; },
  ]) { const wrong = structuredClone(reply); mutate(wrong); assert.throws(() => validateSelection(wrong, expected)); }
  await send('/api/x1/sessions/' + reply.session_id, { method: 'DELETE' });
});

test('timeout does not retry creation automatically', async () => {
  const inspection = (await raw('/api/review/source?case=mock')).body;
  let posts = 0;
  const controlled = (path, options) => {
    if (path.startsWith('/api/review/source')) return Promise.resolve(Response.json(inspection));
    if (path !== '/api/review/sessions') return send(path, options);
    posts++; return new Promise((resolve, reject) => options.signal.addEventListener('abort', () => reject(Error('aborted')), { once: true }));
  };
  const controller = createReviewController({ send: controlled, timeoutMs: 30 });
  await controller.inspect('mock'); await controller.select(first(controller)); await controller.connect(true);
  assert.equal(posts, 1); assert.equal(controller.state.session, null);
  assert.equal(controller.state.error, 'transport_timeout'); assert.equal(controller.state.uncertainCreation, true);
  await controller.dispose();
});

test('server snapshot conflict stays blocked rather than binding a different candidate', async () => {
  const controlled = (path, options) => {
    if (path === '/api/review/sessions') {
      const body = JSON.parse(options.body); body.source_snapshot = '0'.repeat(64);
      return send(path, { ...options, body: JSON.stringify(body) });
    }
    return send(path, options);
  };
  const controller = createReviewController({ send: controlled });
  await controller.inspect('mock'); await controller.select(first(controller)); await controller.connect(true);
  assert.equal(controller.state.session, null); assert.equal(controller.state.error, 'source_snapshot_changed');
  assert.equal(controller.state.fallback, false); await controller.dispose();
});

test('null and explicit zero retain original units without guessed square metres', () => {
  assert.match(fieldText({ value: null, evidence: { unit: 'm2' } }), /미확인/);
  assert.equal(fieldText({ value: 0, evidence: { unit: 'm2' } }), '0 m2');
  assert.equal(fieldText({ value: 0, evidence: { unit: null } }), '0 · 단위 미확인');
});
