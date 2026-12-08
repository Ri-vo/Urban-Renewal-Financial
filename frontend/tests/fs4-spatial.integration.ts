import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createApiClient } from '../src/api';
import { Composition } from '../src/features/finance/FinanceAssumptionForm';
import type { Session } from '../src/contracts';
import { SpatialAnalysisPanel } from '../src/features/spatial-studio/SpatialAnalysisPanel';
import { SpatialStudio } from '../src/features/spatial-studio/SpatialStudio';
import {
  appliedPlanQuantities,
  capturePlan,
  draftFootprintDifference,
  planFootprint,
  quantityForPlan,
  validFootprint,
} from '../src/features/spatial-studio/studio-model';
import { hideResult, reviewState } from '../src/state';

const origin = process.argv[2];
const send: typeof fetch = (path, options) => fetch(new URL(String(path), origin), options);
const api = createApiClient({ fetch: send });
const aRaw = await api.create('synthetic');
const bRaw = await api.create('synthetic');
// P7: C1 quantity_result is available immediately on session creation before Finance calculate.
assert.ok(quantityForPlan(aRaw));
assert.ok(quantityForPlan(bRaw));

const a = await api.command(aRaw, { operation: 'calculate' });
const b = await api.command(bRaw, { operation: 'calculate' });
const baseline = capturePlan(a, a.view.request);
const quantityRow = (base: Session | null, alternative: Session, pending = false, key = 'building_footprint_m2') =>
  appliedPlanQuantities(base, alternative, pending).find(row => row.key === key);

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
const parcelMarkup = renderToStaticMarkup(
  createElement(SpatialAnalysisPanel, { selection: '1153010600101480001,1153010600109110000' }),
);
assert.equal((parcelMarkup.match(/<section/g) ?? []).length, 1);
assert.match(parcelMarkup, /선택한 필지 2건/);

const noop = () => {};
const asyncNoop = async () => {};
const markup = renderToStaticMarkup(
  createElement(SpatialStudio, {
    session: b,
    baseline,
    locked: false,
    applying: false,
    financeDraftDirty: false,
    onDirtyChange: noop,
    onApplyRequest: asyncNoop,
    onUndo: noop,
    onNavigateFinance: noop,
  }),
);
const finance = renderToStaticMarkup(
  createElement(Composition, {
    session: b,
    busy: false,
    footprint: '2600.1',
    onFootprint: noop,
    onEdit: noop,
    onUndo: noop,
  }),
);
assert.match(markup, /수정안 편집/);
assert.match(markup, /총연면적 \(㎡\)/);
assert.match(markup, /일반분양 세대수/);
assert.match(markup, /주택형·세대 구성/);
assert.match(markup, /scope="row">일반분양 세대수<\/th><td>100<\/td>/);
assert.equal((markup.match(/cv-spatial-comparison/g) ?? []).length, 1);
assert.doesNotMatch(markup, /표시 보류|사업수지에 적용된 입력|기준안과 수정안 계산 물량 비교|적용 주택형 상세/);
assert.doesNotMatch(markup, /type="button"[^>]*>수정안 적용/);
assert.match(finance, /name="footprint"[^>]+value="2,600\.1"/);
assert.doesNotMatch(markup, /Fixture|>9000<|>8400</);

const initialComparison = await api.compare(a, b);
assert.equal(initialComparison.comparison.state, 'comparable');
assert.equal(quantityRow(a, b)?.delta, '0');
assert.equal(quantityRow(a, b, true)?.delta, null);
// P7: hideResult hides Finance result while independent C1 quantity_result remains valid.
assert.ok(quantityForPlan(hideResult(b)));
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
const rawQuantity = missing.view.quantity_result as { values: Record<string, unknown> };
rawQuantity.values.building_footprint_m2 = null;
assert.ok(quantity);
assert.equal(quantityRow(a, missing)?.delta, null);
assert.equal(quantityRow(a, missing, false, 'total_gfa_m2')?.delta, '0');

const request = structuredClone(b.view.request);
(request.plan.areas as { building_footprint_m2: string }).building_footprint_m2 = '2600.1';
const applied = await api.command(b, { operation: 'edit', request });
assert.equal(planFootprint(applied.view.request), '2600.1');
// P7: after edit (before Finance recalculate), quantity comparison updates immediately!
assert.equal(quantityRow(a, applied)?.delta, '+100.1');
assert.equal(reviewState.currentComparison(initialComparison, a, applied), null);
const attach = (session: Session) =>
  api.command(session, {
    operation: 'attach_screening',
    input: b.view.screening_input!,
    rule_id: b.view.rule_id!,
    mapping: { ...b.view.screening_mapping!, plan_version: session.view.request.plan.version },
  });
const current = await api.command(await attach(applied), { operation: 'calculate' });
assert.equal(quantityRow(a, current)?.delta, '+100.1');
assert.equal(quantityRow(a, current, false, 'construction_basis_area_m2')?.delta, '0');
const undone = await api.command(current, { operation: 'undo' });
assert.equal(planFootprint(undone.view.request), '2500');
assert.equal(quantityRow(a, undone)?.delta, '0');
const recalculated = await api.command(await attach(undone), { operation: 'calculate' });
assert.equal(quantityRow(a, recalculated)?.delta, '0');
assert.deepEqual((await api.refresh(a)).view.request, a.view.request);
console.log('FS4 shared form, guarded draft and independent C1 quantities, server apply and Undo checks passed');
