import assert from 'node:assert/strict';
import { createApiClient } from '../src/api';
import type { Session } from '../src/contracts';
import { blankProduct, developmentDraft, developmentRequest } from '../src/features/spatial-studio/development-draft';
import { appliedPlanQuantities, quantityForPlan } from '../src/features/spatial-studio/studio-model';
import { reviewState } from '../src/state';

const origin = process.argv[2];
const send: typeof fetch = (path, options) => fetch(new URL(String(path), origin), options);
const api = createApiClient({ fetch: send });
const selection = ['1111010100100010000', '1111010100100020000'];
const summary = await send('/api/atlas/spatial-summary', {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pnus: selection }),
});
assert.equal(summary.status, 200);
const spatial = await summary.json();
assert.equal(spatial.parcel_count, 2);
assert.equal(spatial.parcel_area_m2, 10000);
assert.equal(spatial.mapped_building_count, 1);

const a = await api.command(await api.create('synthetic'), { operation: 'calculate' });
const b = await api.command(await api.create('synthetic'), { operation: 'calculate' });
const recalculate = async (session: Session) => api.command(await api.command(session, {
  operation: 'attach_screening', input: b.view.screening_input!, rule_id: b.view.rule_id!,
  mapping: { ...b.view.screening_mapping!, plan_version: session.view.request.plan.version },
}), { operation: 'calculate' });
const base = developmentDraft(b.view.request);
const draft = structuredClone(base);
draft.area.legal_site_area_m2 = String(spatial.parcel_area_m2);
draft.bcrMode = 'ratio';
draft.bcr = '30';
draft.farMode = 'ratio';
draft.far = '220';
draft.member = '140';
draft.rental = '30';
draft.products[0].units = '110';
const request = developmentRequest(b.view.request, base, draft);
assert.deepEqual(request.finance, b.view.request.finance);
assert.equal((request.scenario.price_rows as Array<{price_krw: number}>)[0].price_krw, 10);
const invalid = developmentRequest(b.view.request, base, { ...draft, bcr: '101' });
await assert.rejects(api.command(b, { operation: 'edit', request: invalid }));
assert.deepEqual((await api.refresh(b)).view.request, b.view.request);
const accepted = await api.command(b, { operation: 'edit', request });
assert.equal(reviewState.currentResult(accepted), null);
const current = await recalculate(accepted);
const amounts = quantityForPlan(current)!.values;
assert.equal(Number(amounts.building_footprint_m2), 3000);
assert.equal(Number(amounts.far_counted_gfa_m2), 22000);
assert.equal(Number(amounts.total_gfa_m2), 31000);
assert.equal(Number(amounts.unallocated_far_gfa_m2), 1100);
assert.equal(Number(amounts.total_units), 280);
const line = (session: Session, id: string) =>
  (session.view.result!.lines as { id: string; economic_total: number | null }[]).find(row => row.id === id)!.economic_total;
assert.equal(Number(line(current, 'general_sale')), 1100);
assert.equal(Number(line(current, 'construction')), 620);
assert.equal(appliedPlanQuantities(a, current, false).find(row => row.key === 'building_footprint_m2')?.delta, '+500');

const nextBase = developmentDraft(current.view.request);
const next = structuredClone(nextBase);
next.farMode = 'area';
next.far = '21500';
next.bcrMode = 'area';
next.bcr = '2900';
next.products.push({ ...blankProduct, id: 'S72', units: '5', private_m2: '72', common_m2: '28', other_common_m2: '0' });
const added = developmentRequest(current.view.request, nextBase, next);
assert.equal((added.scenario.price_rows as Array<{price_krw: number | null}>).at(-1)?.price_krw, null);
const missing = await recalculate(await api.command(current, { operation: 'edit', request: added }));
assert.equal(missing.view.result!.status, 'blocked_missing_inputs');
assert.equal(Number(quantityForPlan(missing)?.values.total_gfa_m2), 30500);
assert.equal(reviewState.currentResult(missing), null);
const pricedRequest = structuredClone(missing.view.request);
const priceRows = pricedRequest.scenario.price_rows as { price_krw: number | null }[];
priceRows.at(-1)!.price_krw = 20;
const priced = await recalculate(await api.command(missing, { operation: 'edit', request: pricedRequest }));
assert.equal(Number(line(priced, 'general_sale')), 1200);
const unpriced = await api.command(priced, { operation: 'undo' });

const removeBase = developmentDraft(unpriced.view.request);
const removed = developmentRequest(unpriced.view.request, removeBase, { ...removeBase, products: removeBase.products.slice(0, 1) });
const restored = await recalculate(await api.command(unpriced, { operation: 'edit', request: removed }));
assert.equal(Number(line(restored, 'general_sale')), 1100);
assert.equal(Number(line(restored, 'construction')), 610);
const undone = await api.command(restored, { operation: 'undo' });
assert.equal((undone.view.request.plan.products as unknown[]).length, 2);
assert.equal(reviewState.currentResult(undone), null);
assert.deepEqual((await api.refresh(a)).view.request, a.view.request);

const fixed = await api.command(await api.create('synthetic'), { operation: 'calculate' });
const fixedRequest = structuredClone(fixed.view.request);
fixedRequest.scenario.construction_rate_krw_m2 = null;
fixedRequest.p33_construction_total = { status: 'assumed', value: 777, unit: 'KRW', as_of: '2026-11-05', note: 'Synthetic fixed cost' };
const costApplied = await api.command(fixed, { operation: 'edit', request: fixedRequest });
const fixedBase = developmentDraft(costApplied.view.request);
const fixedDraft = structuredClone(fixedBase);
fixedDraft.area.below_grade_gfa_m2 = '9000';
const fixedEdit = developmentRequest(costApplied.view.request, fixedBase, fixedDraft);
assert.deepEqual(fixedEdit.p33_construction_total, fixedRequest.p33_construction_total);
const fixedResult = await recalculate(await api.command(costApplied, { operation: 'edit', request: fixedEdit }));
assert.equal(Number(quantityForPlan(fixedResult)!.values.total_gfa_m2), 30000);
assert.equal(Number(line(fixedResult, 'construction')), 777);
console.log('C3–C5 spatial scope, accepted quantities, Finance, pending prices, comparison and Undo passed');
