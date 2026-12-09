import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createApiClient } from '../src/api';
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
const { response } = await api.source('recorded');
const site = response.records![0];
const fields = ['construction_rate', 'interest_rate', 'footprint'] as const;
const intent = rebindIntent(committed, 'recorded', response, site.site_id, false, randomUUID(), [...fields]);
assert.ok(intent);
assert.equal(rebindIntent(committed, 'recorded', response, 'other', false, randomUUID(), [...fields]), null);
assert.equal(rebindIntent(committed, 'recorded', response, site.site_id, true, randomUUID(), [...fields]), null);
assert.equal(rebindIntent(committed, 'recorded', response, site.site_id, false, randomUUID(), []), null);
const lostResponse = createApiClient({ fetch: async (path, options) => {
  const response = await send(path, options);
  await response.arrayBuffer();
  throw new Error('transport lost after server response');
} });
await assert.rejects(lostResponse.rebind(intent), { kind: 'network' });
const target = await api.rebind(intent);
assert.equal(carriedAssumptions(target.view.request), undefined);
assert.equal(target.view.request.scenario.construction_rate_krw_m2, '0.021');
assert.equal((target.view.request.plan.areas as {building_footprint_m2: string}).building_footprint_m2, '2600');
assert.equal((target.view.request.finance.loan as {annual_rate_bps: {value: number}}).annual_rate_bps.value, 0);
assert.equal(target.view.request.scenario.price_rows, null);
assert.deepEqual(target.view.request.finance.schedule, []);
assert.equal(target.view.mapping.site_id, site.site_id);
assert.equal(target.view.snapshot_id, response.snapshot_id);
assert.equal(target.event_version, 0);
assert.equal(reviewState.currentResult(target), null);
assert.deepEqual(await api.rebind(intent), target);
const stillOriginal = await api.refresh(committed);
assert.equal(stillOriginal.event_version, committed.event_version);
assert.deepEqual(stillOriginal.view.request, committed.view.request);
// 물량 기준안(quantityBaseline)을 저장본에 따로 보존하게 된 뒤(#391, c1c08c2) 복원 결과는 값이 없으면 null을 함께 돌려준다.
assert.deepEqual(reviewState.restoreInputs(originalDraft), { ...note, quantityBaseline: null, sourceSelection: null });

const mismatched = structuredClone(target);
mismatched.rebinding.operation_id = randomUUID();
await assert.rejects(createApiClient({ fetch: async () => Response.json(mismatched) }).rebind(intent),
  { kind: 'binding_mismatch' });
const wrongSiteVersion = structuredClone(target);
wrongSiteVersion.view.mapping.site_version = 'wrong';
await assert.rejects(createApiClient({ fetch: async () => Response.json(wrongSiteVersion) }).rebind(intent),
  { kind: 'binding_mismatch' });
const wrongValue = structuredClone(target);
(wrongValue.view.request.finance.loan as {annual_rate_bps: {value: number}}).annual_rate_bps.value = 123;
await assert.rejects(createApiClient({ fetch: async () => Response.json(wrongValue) }).rebind(intent),
  { kind: 'binding_mismatch' });
const wrongProvenance = structuredClone(target);
(wrongProvenance.view.request.budget.base_evidence as {construction: {source_ref: string}}).construction.source_ref = 'other';
await assert.rejects(createApiClient({ fetch: async () => Response.json(wrongProvenance) }).rebind(intent),
  { kind: 'binding_mismatch' });
const wrongFallback = structuredClone(target);
wrongFallback.source_selection!.use_fallback = true;
await assert.rejects(createApiClient({ fetch: async () => Response.json(wrongFallback) }).rebind(intent),
  { kind: 'binding_mismatch' });
await assert.rejects(api.rebind({ ...intent, selection: { ...intent.selection, source_snapshot: 'a'.repeat(64) },
  rebinding: { ...intent.rebinding, operation_id: randomUUID() } }), { status: 409, code: 'source_snapshot_changed' });
await assert.rejects(api.rebind({ ...intent, rebinding: { ...intent.rebinding, origin_event_version: 0, operation_id: randomUUID() } }),
  { status: 409, code: 'rebind_origin_changed' });
const failed = await api.source('auth_error');
const explicitFallback = rebindIntent(committed, 'auth_error', failed.response, site.site_id, true, randomUUID(), [...fields]);
assert.ok(explicitFallback);
assert.equal(rebindIntent(committed, 'auth_error', failed.response, site.site_id, false, randomUUID(), [...fields]), null);
const fallbackTarget = await api.rebind(explicitFallback);
assert.equal(fallbackTarget.source_selection?.original_state, 'auth_error');
assert.equal(fallbackTarget.source_selection?.use_fallback, true);
const released: string[] = [];
assert.equal(publishRebound(target, false, () => assert.fail('a cancelled result must never publish'),
  session => released.push(session.session_id)), false);
assert.deepEqual(released, [target.session_id]);
assert.equal(publishRebound(target, true, () => true, () => assert.fail('an owned target must not be released')), true);
console.log('DEV8 origin isolation, BF1 retry, cancellation, and stale/rejected reply checks passed');
