import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createApiClient } from '../src/api';
import type { RiskRequest } from '../src/features/risk/risk-contract';
import { hideResult, reviewState as state } from '../src/state';

const origin = process.argv[2];
const send: typeof fetch = (path, options) => fetch(new URL(String(path), origin), options);
const api = createApiClient({ fetch: send });

assert.equal((await api.health()).production, false);
const { response: recorded } = await api.source('recorded');
assert.equal(recorded.mode, 'recorded');
assert.equal(recorded.records?.length, 1);
const fields = recorded.records![0].fields;
assert.deepEqual([fields.district?.value, fields.project_type?.value, fields.stage?.value],
  ['구로구', '주택정비형 재개발', '착공']);
console.log('Recorded B1: district, project_type, and stage parsed for the offline candidate');

const source = await api.source('auth_error');
assert.equal(source.response.state, 'auth_error');
assert.equal(source.response.records, null);
const fallback = source.response.fallback!;
const selected = await api.select({
  source_case: 'auth_error', source_snapshot: fallback.snapshot_id,
  site_id: fallback.records![0].site_id, use_fallback: true, confirm_assumptions: true,
});
assert.equal(selected.source_selection?.original_state, 'auth_error');
assert.equal(selected.view.mode, 'recorded');
await assert.rejects(api.select({
  source_case: 'auth_error', source_snapshot: 'a'.repeat(64),
  site_id: fallback.records![0].site_id, use_fallback: true, confirm_assumptions: true,
}), { kind: 'http', status: 409, code: 'source_snapshot_changed' });

const original = await api.create('synthetic');
const other = await api.create('synthetic');
assert.equal((await api.refresh(original)).event_version, 0);
const key = randomUUID();
const current = await api.command(original, { operation: 'calculate' }, undefined, key);
assert.deepEqual(await api.command(original, { operation: 'calculate' }, undefined, key), current);
assert.equal((await api.compare(current, other)).comparison.state, 'not_comparable');

// synthetic 기말 현금: 계약 2.0(#373, 4b1b6cc)에서 192→522, 월별 자금수지 단순화(#378, ebf13fa)에서 522→422.
// 10 + 수입 1000 - 지급 580 - 금융비용 8 = 422 (services/x1_consumer/test_pipeline.py:45, tests/test_review_ui.py:290).
assert.equal(state.currentResult(current)?.closing_cash, 422);
assert.equal(state.currentResult(hideResult(current)), null);
const pending = await api.command(other, { operation: 'begin' });
assert.equal(pending.view.calculation_state, 'calculating');
assert.equal(state.currentResult(pending), null);
const complete = await api.command(pending, { operation: 'complete', job_id: pending.job_id! });
assert.equal(state.currentResult(complete)?.closing_cash, 422);
assert.equal(state.currentComparison(await api.compare(current, complete), current, complete)?.metrics?.closing_cash.delta, 0);

const baseline = await api.riskBaseline(current);
const riskInput: RiskRequest = {
  operation_id: randomUUID(), variable: 'construction_cost', values: ['0.030', '0.020'], goal: null,
};
const group = await api.runRisk(current, baseline, riskInput);
assert.equal(group.state, 'finished');
// 공사비 0.030의 최대 현금 부족액 차이: 계약 2.0(#373)에서 118→0, 월별 자금수지 단순화(#378, ebf13fa) 뒤 145.
// 대안 328 - 기준 183 = 145 (tests/test_fs2_risk_http.py:11이 328을, tests/test_b3_contract.py:110이 183을 단언).
assert.deepEqual(group.points?.map(point => point.metrics?.maximum_cash_deficit.delta), [145, 0]);
assert.deepEqual(await api.runRisk(current, baseline, riskInput), group);
await assert.rejects(api.riskResult(complete, baseline, riskInput), { kind: 'binding_mismatch' });
const wrongAccounting = structuredClone(baseline);
wrongAccounting.run.comparison_basis.base_definitions.construction[1] = 'excluded';
await assert.rejects(createApiClient({
  fetch: async () => Response.json(wrongAccounting),
}).riskBaseline(current), { kind: 'binding_mismatch' });
for (const override of [
  { operation_id: randomUUID() },
  { baseline: { ...baseline, event_version: baseline.event_version + 1 } },
  { points: [...group.points!].reverse() },
]) {
  await assert.rejects(createApiClient({
    fetch: async () => Response.json({ ...group, ...override }),
  }).riskResult(current, baseline, riskInput), { kind: 'binding_mismatch' });
}

const edited = await api.command(current, { operation: 'edit', request: current.view.request });
await assert.rejects(api.command(current, { operation: 'calculate' }),
  { kind: 'http', status: 409, code: 'revision_conflict' });
await assert.rejects(api.compare(current, other),
  { kind: 'http', status: 409, code: 'comparison_snapshot_conflict' });

const wrongSession = createApiClient({ fetch: async () => Response.json(other) });
await assert.rejects(wrongSession.refresh(original), { kind: 'binding_mismatch' });
const wrongSnapshot = structuredClone(edited);
wrongSnapshot.view.snapshot_id = wrongSnapshot.view.source.snapshot_id =
  wrongSnapshot.view.mapping.snapshot_id = wrongSnapshot.view.claim_boundary.source_snapshot = 'a'.repeat(64);
await assert.rejects(createApiClient({
  fetch: async () => Response.json(wrongSnapshot),
}).refresh(original), { kind: 'binding_mismatch' });
for (const change of [
  (request: typeof original.view.request) => {
    request.plan.plan_id = request.scenario.plan_id = 'foreign-plan';
  },
  (request: typeof original.view.request) => { request.scenario.scenario_id = 'foreign-scenario'; },
  (request: typeof original.view.request) => { request.plan.source_version = 'foreign-source'; },
  (request: typeof original.view.request) => { request.model_version = 'foreign-model'; },
  (request: typeof original.view.request) => { request.contract_version = 'foreign-contract'; },
]) {
  const changed = structuredClone(original);
  change(changed.view.request);
  await assert.rejects(createApiClient({
    fetch: async () => Response.json(changed),
  }).refresh(original), { kind: 'binding_mismatch' });
}
const wrongRevision = structuredClone(current);
wrongRevision.view.revision += 1;
await assert.rejects(createApiClient({
  fetch: async () => Response.json(wrongRevision),
}).command(original, { operation: 'calculate' }, undefined, key), { kind: 'binding_mismatch' });

await assert.rejects(api.riskResult(current, baseline, riskInput),
  { kind: 'http', status: 409, code: 'risk_baseline_changed' });
const undone = await api.command(edited, { operation: 'undo' });
assert.equal(undone.view.calculation_state, 'stale');
assert.equal(undone.view.result, null);
assert.equal(state.currentResult(undone), null);
assert.equal(undone.view.revision, edited.view.revision + 1);
// #317: 저장본 복원 명령도 입력 수정과 같은 revision 계약을 지키고 근거 판정을 돌려준다.
const fresh = await api.create('synthetic');
const restored = await api.command(fresh, { operation: 'restore', request: edited.view.request });
assert.equal(restored.view.revision, fresh.view.revision + 1);
assert.deepEqual(restored.view.restore_verification, { revision: restored.view.revision, items: [] });
await assert.rejects(api.command(restored, { operation: 'restore', request: edited.view.request }),
  { kind: 'http', status: 422, code: 'restore_requires_new_session' });
for (const session of [original, other, selected, restored]) assert.equal((await api.delete(session)).deleted, true);
console.log('RT1 HTTP session, revision, comparison, and snapshot checks passed');
