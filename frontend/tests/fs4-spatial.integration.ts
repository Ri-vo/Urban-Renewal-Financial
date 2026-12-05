import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createApiClient } from '../src/api';
import { Composition } from '../src/features/finance/FinanceAssumptionForm';
import type { Session } from '../src/contracts';
import { SpatialAnalysisPanel } from '../src/features/spatial-studio/SpatialAnalysisPanel';
import { SpatialStudio } from '../src/features/spatial-studio/SpatialStudio';
import { appliedPlanQuantities, capturePlan, draftFootprintDifference, planFootprint,
  quantityForPlan, validFootprint } from '../src/features/spatial-studio/studio-model';
import { hideResult, reviewState } from '../src/state';

const origin = process.argv[2];
const send: typeof fetch = (path, options) => fetch(new URL(String(path), origin), options);
const api = createApiClient({ fetch: send });
const a = await api.command(await api.create('synthetic'), { operation: 'calculate' });
const b = await api.command(await api.create('synthetic'), { operation: 'calculate' });
const baseline = capturePlan(a, a.view.request);
const quantityRow = (baseline: Session | null, alternative: Session, pending = false, key = 'building_footprint_m2') =>
  appliedPlanQuantities(baseline, alternative, pending).find(row => row.key === key);

assert.equal(planFootprint(a.view.request), '2500');
assert.equal(draftFootprintDifference(baseline, b, '2600.1'), '+100.1');
assert.equal(draftFootprintDifference(baseline, b, '2500'), '0');
for (const raw of ['', '0', '-1', '3.21', 'NaN']) {
  assert.equal(validFootprint(raw), false);
  assert.equal(draftFootprintDifference(baseline, b, raw), null);
}
assert.equal(draftFootprintDifference({ ...baseline, snapshot: 'changed' }, b, '2600.1'), null);
const differentSite = { ...baseline, site: 'elsewhere' };
assert.equal(draftFootprintDifference(differentSite, b, '2600.1'), null);
const wrongArea = structuredClone(baseline);
wrongArea.request.plan.area_unit = 'other';
assert.equal(draftFootprintDifference(wrongArea, b, '2600.1'), null);
const wrongScope = structuredClone(baseline);
wrongScope.request.plan.scope = 'unsupported';
assert.equal(draftFootprintDifference(wrongScope, b, '2600.1'), null);

assert.equal(renderToStaticMarkup(createElement(SpatialAnalysisPanel, { selection: '' })), '');
const parcelMarkup = renderToStaticMarkup(createElement(SpatialAnalysisPanel, { selection: '1153010600101480001,1153010600109110000' }));
assert.equal((parcelMarkup.match(/<section/g) ?? []).length, 1);
assert.match(parcelMarkup, /선택한 필지 2건/);

const noop = () => {};
const markup = renderToStaticMarkup(createElement(SpatialStudio, {
  session: b, baseline, baselineRun: a, footprint: '2600.1', financeDraftDirty: false, onApply: noop, pending: true,
  applying: false, developmentEditor: null, recovery: null, locked: false, compareReady: false, onFootprint: noop, onCancel: noop, onUndo: noop, onCompare: noop,
}));
const finance = renderToStaticMarkup(createElement(Composition, {
  session: b, busy: false, footprint: '2600.1', onFootprint: noop, onEdit: noop, onUndo: noop,
}));
assert.match(markup, /수정안 편집/);
assert.match(markup, /scope="row">일반분양 세대수<\/th><td>100<\/td>/);
assert.equal((markup.match(/cv-spatial-comparison/g) ?? []).length, 1);
assert.doesNotMatch(markup, /표시 보류|사업수지에 적용된 입력/);
assert.match(markup, /type="button"[^>]*>수정안에 적용/);
assert.match(markup, /value="2600.1"/);
assert.match(finance, /name="footprint"[^>]+value="2,600\.1"/);
assert.doesNotMatch(markup, /Fixture|>9000<|>8400</);

const initialComparison = await api.compare(a, b);
assert.equal(initialComparison.comparison.state, 'comparable');
assert.equal(quantityRow(a, b)?.delta, '0');
assert.equal(quantityRow(a, b, true)?.delta, null);
assert.equal(quantityRow(a, hideResult(b))?.b, null);
const corrupted = structuredClone(b);
corrupted.view.result!.binding.quantity_hash = 'f'.repeat(64);
assert.equal(quantityForPlan(corrupted), null);
assert.equal(quantityRow(a, corrupted)?.delta, null);
const stalePlan = structuredClone(b);
stalePlan.view.request.plan.version++;
assert.equal(quantityRow(a, stalePlan)?.delta, null);
const incompatible = structuredClone(b);
incompatible.view.request.plan.area_partition = 'different-definition';
assert.equal(quantityRow(a, incompatible)?.delta, null);
const missing = structuredClone(b);
const quantity = quantityForPlan(missing)!;
const rawQuantity = missing.view.result!.quantity as { values: Record<string, unknown> };
rawQuantity.values.building_footprint_m2 = null;
assert.ok(quantity);
assert.equal(quantityRow(a, missing)?.delta, null);
assert.equal(quantityRow(a, missing, false, 'total_gfa_m2')?.delta, '0');

const request = structuredClone(b.view.request);
(request.plan.areas as { building_footprint_m2: string }).building_footprint_m2 = '2600.1';
const applied = await api.command(b, { operation: 'edit', request });
assert.equal(planFootprint(applied.view.request), '2600.1');
assert.equal(quantityRow(a, applied)?.delta, null);
assert.equal(reviewState.currentComparison(initialComparison, a, applied), null);
const attach = (session: Session) => api.command(session, {
  operation: 'attach_screening', input: b.view.screening_input!, rule_id: b.view.rule_id!,
  mapping: { ...b.view.screening_mapping!, plan_version: session.view.request.plan.version },
});
const current = await api.command(await attach(applied), { operation: 'calculate' });
assert.equal(quantityRow(a, current)?.delta, '+100.1');
assert.equal(quantityRow(a, current, false, 'construction_basis_area_m2')?.delta, '0');
const undone = await api.command(current, { operation: 'undo' });
assert.equal(planFootprint(undone.view.request), '2500');
assert.equal(quantityRow(a, undone)?.delta, null);
const recalculated = await api.command(await attach(undone), { operation: 'calculate' });
assert.equal(quantityRow(a, recalculated)?.delta, '0');
assert.deepEqual((await api.refresh(a)).view.request, a.view.request);
console.log('FS4 shared form, guarded draft and C1 quantities, server apply and Undo checks passed');
