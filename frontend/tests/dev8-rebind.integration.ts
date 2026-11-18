import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createApiClient } from '../src/api';
import { RecordedRebind } from '../src/features/recorded-rebind/RecordedRebind';
import { carriedAssumptions, publishRebound, rebindIntent } from '../src/features/recorded-rebind/rebind-contract';
import { reviewState } from '../src/state';

const origin = process.argv[2];
const send: typeof fetch = (path, options) => fetch(new URL(String(path), origin), options);
const api = createApiClient({ fetch: send });
const original = await api.create('synthetic');
const request = structuredClone(original.view.request);
const areas = request.plan.areas as Record<string, unknown>;
areas.building_footprint_m2 = '2600';
request.scenario.construction_rate_krw_m2 = '0.021';
(request.scenario.price_rows as {price_krw: number}[])[0].price_krw = 2041;
(request.finance.loan as { annual_rate_bps: {value: number} }).annual_rate_bps.value = 0;
const committed = await api.command(original, { operation: 'edit', request });
const note = { case: 'synthetic' as const, entryMode: 'assumed' as const, restoreA: original.view.request,
  restoreB: committed.view.request, decision: 'hold' as const, note: '원본 메모', decisionBasis: committed.view.request };
const originalDraft = reviewState.saveInputs(note);
const preview = renderToStaticMarkup(createElement(RecordedRebind, { api, origin: committed,
  blocked: false, onOpen: () => false, onRecover: () => {} }));
assert.match(preview, /기록 사업지 선택/);
const { response } = await api.source('recorded');
const site = response.records![0];
const intent = rebindIntent(committed, 'recorded', response, site.site_id, false, randomUUID());
assert.ok(intent);
assert.equal(rebindIntent(committed, 'recorded', response, 'other', false, randomUUID()), null);
assert.equal(rebindIntent(committed, 'recorded', response, site.site_id, true, randomUUID()), null);
const lostResponse = createApiClient({ fetch: async (path, options) => {
  const response = await send(path, options);
  await response.arrayBuffer();
  throw new Error('transport lost after server response');
} });
await assert.rejects(lostResponse.rebind(intent), { kind: 'network' });
const target = await api.rebind(intent);
assert.deepEqual(carriedAssumptions(target.view.request), [2041, 0.021, 0, 2600]);
assert.equal(target.view.mapping.site_id, site.site_id);
assert.equal(target.view.snapshot_id, response.snapshot_id);
assert.equal(target.event_version, 0);
assert.ok(reviewState.currentResult(target));
assert.deepEqual(await api.rebind(intent), target);
const stillOriginal = await api.refresh(committed);
assert.equal(stillOriginal.event_version, committed.event_version);
assert.deepEqual(stillOriginal.view.request, committed.view.request);
assert.deepEqual(reviewState.restoreInputs(originalDraft), { ...note, sourceSelection: null });

const mismatched = structuredClone(target);
mismatched.rebinding.operation_id = randomUUID();
await assert.rejects(createApiClient({ fetch: async () => Response.json(mismatched) }).rebind(intent),
  { kind: 'binding_mismatch' });
const wrongSiteVersion = structuredClone(target);
wrongSiteVersion.view.mapping.site_version = 'wrong';
await assert.rejects(createApiClient({ fetch: async () => Response.json(wrongSiteVersion) }).rebind(intent),
  { kind: 'binding_mismatch' });
await assert.rejects(api.rebind({ ...intent, selection: { ...intent.selection, source_snapshot: 'a'.repeat(64) },
  rebinding: { ...intent.rebinding, operation_id: randomUUID() } }), { status: 409, code: 'source_snapshot_changed' });
await assert.rejects(api.rebind({ ...intent, rebinding: { ...intent.rebinding, origin_event_version: 0, operation_id: randomUUID() } }),
  { status: 409, code: 'rebind_origin_changed' });
const failed = await api.source('auth_error');
const explicitFallback = rebindIntent(committed, 'auth_error', failed.response, site.site_id, true, randomUUID());
assert.ok(explicitFallback);
assert.equal(rebindIntent(committed, 'auth_error', failed.response, site.site_id, false, randomUUID()), null);
const fallbackTarget = await api.rebind(explicitFallback);
assert.equal(fallbackTarget.source_selection?.original_state, 'auth_error');
assert.equal(fallbackTarget.source_selection?.use_fallback, true);
const released: string[] = [];
assert.equal(publishRebound(target, false, () => assert.fail('a cancelled result must never publish'),
  session => released.push(session.session_id)), false);
assert.deepEqual(released, [target.session_id]);
assert.equal(publishRebound(target, true, () => true, () => assert.fail('an owned target must not be released')), true);
console.log('DEV8 origin isolation, BF1 retry, cancellation, and stale/rejected reply checks passed');
