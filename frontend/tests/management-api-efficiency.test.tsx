// #244 E2-01/E5-01 and E2-02: management detail requests, partial publication and version-keyed reuse.
import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import { loadBaselineCalculation } from '../src/features/project-management/finance-api';
import { MANAGEMENT_MODEL } from '../src/features/project-management/finance-boundary';
import { useManagementDetail } from '../src/features/project-management/management-data';
import { useManagementComparison } from '../src/features/project-management/management-comparison';
import type { Project } from '../src/features/project-management/live';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const pid = 'f'.repeat(32);
const hash = 'a'.repeat(64);
const input = { model_version: MANAGEMENT_MODEL, plan: { site_id: 's', plan_id: 'p', source_version: 'v', version: 2 },
  scenario: { site_id: 's', plan_id: 'p', scenario_id: 'q', plan_version: 2, version: 3 }, budget: { cost: 0 }, finance: { debt: 0 } };
const token = { contract_version: 'c', quantity_model_version: 'qm', site_id: 's', plan_id: 'p', plan_version: 2,
  source_version: 'v', scenario_id: 'q', scenario_version: 3, model_version: MANAGEMENT_MODEL,
  quantity_hash: hash, scenario_hash: hash, input_hash: hash };
const calculated = (profit: number) => ({ status: 'calculated', binding: token, actual_project_verified: false,
  product_contract_approved: false, currency: 'KRW', period_unit: 'month',
  economics: { revenue: 100, cost_before_finance: 80, finance_cost: 20,
    scoped_margin_before_finance: 20, scoped_margin_after_finance: profit ?? 0,
    construction_cost_coverage_ratio: { numerator: 5, denominator: 4 },
    construction_and_financing_cost_coverage_ratio: { numerator: 1, denominator: 1 },
    additional_funding_required: 0, remaining_funds: Math.max(0, profit ?? 0) },
  periods: [{ month: '2026-01', receipts: 100, payments: 80, debt_draw: 0, principal_repayment: 0, interest_paid: 20,
    closing_cash: 0, closing_debt: 0, cash_deficit: 0 }], closing_cash: 0, closing_debt: 0, maximum_cash_deficit: 0 });
type Calc = { id: string; input: unknown; binding: Record<string, unknown>; result: Record<string, unknown> };
const calc = (id: string, forecastVersion: number, change: Partial<Calc> = {}): Calc => ({ id, input,
  binding: { project_id: pid, baseline_version: 1, forecast_version: forecastVersion, model_version: MANAGEMENT_MODEL, x1_binding: token },
  result: calculated(forecastVersion), scope: 'scenario_only', actual_pf_eligibility: 'not_assessed',
  distribution_eligibility: 'not_assessed', ...change } as Calc);
const baseline = { version: 1, snapshot: { finance_input: input }, reason: 'registration', timestamp: '2026-01-01T00:00:00Z', milestone_dates: {} };
const A = 'a'.repeat(32), B = 'b'.repeat(32), C = 'c'.repeat(32);
// Newest has another input, the next is blocked, the oldest is the reusable baseline result.
const calculations = [calc(A, 1), calc(B, 2, { result: { status: 'blocked_missing_inputs', binding: token, economics: null, periods: null } }),
  calc(C, 3, { input: { ...input, finance: { debt: 9 } } })];
function projectWith(rows: Calc[], forecastVersion = 4): Project {
  return { id: pid, baseline_version: 1, forecast_version: forecastVersion,
    registration: { proposal_id: 'proposal', management_start_date: '2026-01-01', site: { id: 's' }, plan_ref: 'p',
      scenario_ref: 'q', source_snapshot: { source_version: 'v' } },
    milestones: {}, risks: {}, actuals: {}, forecast: { finance_input: { ...input, finance: { debt: 9 } } },
    calculations: Object.fromEntries(rows.map(row => [row.id, { id: row.id, binding: row.binding,
      status: row.binding.forecast_version === forecastVersion ? 'current' : 'stale' }])) } as Project;
}
const root = '/api/management/projects/' + pid;
const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });

type Route = (url: string) => Promise<Response> | Response;
function server(state: { project: Project; rows: Calc[] }, override: Record<string, Route> = {}) {
  const urls: string[] = [];
  const route = (url: string): Promise<Response> | Response => {
    const path = url.replace(root, '');
    if (override[path]) return override[path](url);
    if (path === '') return json(state.project);
    if (path === '/history') return json([]);
    if (path === '/baselines/1') return json(baseline);
    if (path === '/baselines/1/calculations') return json({ baseline, calculations: state.rows
      .filter(row => row.result.status === 'calculated' && JSON.stringify(row.input) === JSON.stringify(input))
      .sort((a, b) => Number(b.binding.forecast_version) - Number(a.binding.forecast_version)) });
    const match = /^\/calculations\/([a-f0-9]{32})(\?historical=1)?$/.exec(path);
    if (match) return json(state.rows.find(row => row.id === match[1]) ?? { error: 'not_found' }, state.rows.some(row => row.id === match[1]) ? 200 : 404);
    if (path === '/financial-comparison') return json({ error: 'not_found' }, 404);
    if (path === '/pf-schedule') return json({ project_id: pid, forecast_version: state.project.forecast_version, status: 'undetermined',
      bridge_maturity: null, first_pf_expected_draw: null, risk_id: null });
    if (path === '/registration-decision') return json({ status: 'unsupported', snapshot: null, reason: 'registration_decision_not_captured' });
    return json({ error: 'not_found' }, 404);
  };
  return { urls, fetch: async (url: string) => { urls.push(url.replace(root, '')); return route(url); } };
}
const flush = async () => { for (let i = 0; i < 8; i += 1) await new Promise(resolve => setTimeout(resolve, 0)); };
function deferred() {
  let resolve!: (value: Response) => void;
  return { promise: new Promise<Response>(done => { resolve = done; }), resolve };
}

test('E2-02 baseline result is selected by the server in one request and still re-validated by the client', async context => {
  const api = server({ project: projectWith(calculations), rows: calculations });
  context.mock.method(globalThis, 'fetch', api.fetch);
  const selected = await loadBaselineCalculation(projectWith(calculations), new AbortController().signal);
  assert.equal(selected?.id, A);
  // Before #244: /baselines/1 plus one ?historical=1 read per candidate, newest first (1 + K = 4).
  assert.deepEqual(api.urls, ['/baselines/1/calculations']);
});

test('E2-02 a server-selected row that fails the client binding check falls through to the next candidate', async context => {
  const forged = calc(C, 3, { result: { ...calculated(3), binding: { ...token, plan_version: 1 } } });
  const rows = [calc(A, 1), forged];
  const api = server({ project: projectWith(rows), rows }, { '/baselines/1/calculations': () =>
    json({ baseline, calculations: [forged, calc(B, 2), calc(A, 1)] }) });
  context.mock.method(globalThis, 'fetch', api.fetch);
  const selected = await loadBaselineCalculation(projectWith(rows), new AbortController().signal);
  // B is not a candidate in the project's own calculation index, so it cannot be adopted.
  assert.equal(selected?.id, A);
  assert.equal(api.urls.length, 1);
});

test('E2-02 no local candidate means no baseline calculation request', async context => {
  const api = server({ project: projectWith([]), rows: [] });
  context.mock.method(globalThis, 'fetch', api.fetch);
  assert.equal(await loadBaselineCalculation(projectWith([]), new AbortController().signal), null);
  assert.deepEqual(api.urls, []);
});

type Seen = { detail: ReturnType<typeof useManagementDetail>; comparison: ReturnType<typeof useManagementComparison> };
function Probe({ revision, seen }: { revision: number; seen: Seen[] }) {
  const detail = useManagementDetail(pid, revision);
  const comparison = useManagementComparison(detail.project, revision);
  seen.push({ detail, comparison });
  return null;
}

test('E2-01 the project is shown before slower independent parts, which publish and fail individually', async context => {
  const history = deferred();
  const comparison = deferred();
  const api = server({ project: projectWith(calculations), rows: calculations }, {
    '/history': () => history.promise, '/financial-comparison': () => comparison.promise,
  });
  context.mock.method(globalThis, 'fetch', api.fetch);
  const seen: Seen[] = [];
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(<Probe revision={0} seen={seen} />); await flush(); });
  let last = seen.at(-1)!;
  assert.equal(last.detail.project?.id, pid, 'project must not wait for history');
  assert.deepEqual(last.detail.pending, ['history']);
  assert.equal(last.detail.baseline?.id, A);
  assert.equal(last.detail.current, null);
  assert.equal(last.comparison?.pf?.status, 'undetermined', 'PF schedule must not wait for the financial comparison');
  assert.deepEqual(last.comparison?.pending, ['comparison']);
  await act(async () => { history.resolve(json({ error: 'down' }, 500)); comparison.resolve(json({ error: 'down' }, 500)); await flush(); });
  last = seen.at(-1)!;
  assert.deepEqual(last.detail.pending, []);
  assert.deepEqual(last.detail.failed, ['history']);
  assert.equal(last.detail.status, '일부 기록 조회 실패');
  assert.equal(last.detail.baseline?.id, A, 'a failed part does not discard independent results');
  assert.deepEqual(last.comparison?.failed, ['comparison']);
  await act(async () => renderer.unmount());
});

test('E2-01 a refresh reuses immutable or version-bound parts and refetches the rest', async context => {
  const state = { project: projectWith(calculations), rows: calculations };
  const api = server(state);
  context.mock.method(globalThis, 'fetch', api.fetch);
  const seen: Seen[] = [];
  let renderer!: ReturnType<typeof create>;
  await act(async () => { renderer = create(<Probe revision={0} seen={seen} />); await flush(); });
  // Initial entry: project, history, baseline calculations (current is absent), comparison, PF schedule and decision.
  assert.deepEqual([...api.urls].sort(), ['', '/baselines/1/calculations', '/financial-comparison', '/history',
    '/pf-schedule', '/registration-decision']);
  api.urls.length = 0;
  await act(async () => { renderer.update(<Probe revision={1} seen={seen} />); await flush(); });
  assert.deepEqual([...api.urls].sort(), ['', '/financial-comparison', '/history'], 'unchanged versions reuse baseline, PF and decision');
  assert.equal(seen.at(-1)!.detail.baseline?.id, A);
  assert.equal(seen.at(-1)!.comparison?.pf?.status, 'undetermined');
  api.urls.length = 0;
  // A forecast revision changes the PF schedule version; the baseline candidate set stays the same.
  state.project = projectWith(calculations, 5);
  await act(async () => { renderer.update(<Probe revision={2} seen={seen} />); await flush(); });
  assert.deepEqual([...api.urls].sort(), ['', '/financial-comparison', '/history', '/pf-schedule']);
  api.urls.length = 0;
  // A new calculation bound to the baseline input changes the candidate set and is selected.
  const D = 'd'.repeat(32);
  state.rows = [...calculations, calc(D, 5)];
  state.project = projectWith(state.rows, 5);
  await act(async () => { renderer.update(<Probe revision={3} seen={seen} />); await flush(); });
  assert.ok(api.urls.includes('/baselines/1/calculations'));
  assert.ok(api.urls.includes('/calculations/' + D), 'current calculation is always re-read and re-validated by the server');
  assert.equal(seen.at(-1)!.detail.baseline?.id, D);
  await act(async () => renderer.unmount());
});

test('E2-01 an unresolved current read is not reported as a missing result', async () => {
  const { currentResultMissing } = await import('../src/features/project-management/management-data');
  const detail = { project: projectWith(calculations), status: '', current: null, pending: ['current'] as const };
  assert.equal(currentResultMissing(detail, false), false);
  assert.equal(currentResultMissing({ ...detail, pending: [] }, false), true);
  assert.equal(currentResultMissing({ ...detail, pending: [], status: '일부 기록 조회 실패' }, false), false);
  assert.equal(currentResultMissing({ ...detail, pending: [] }, true), false);
});
