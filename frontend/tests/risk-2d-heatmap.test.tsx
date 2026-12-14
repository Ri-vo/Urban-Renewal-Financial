import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import { webcrypto } from 'node:crypto';
import { RiskWorkspace } from '../src/features/risk/RiskWorkspace';
import { ApiError } from '../src/api';
import {
  computeCellTone,
  detectBreakEvenEdges,
  formatCompactKrw,
  formatConstructionValue,
} from '../src/features/risk/Heatmap';
import {
  GRID_MAX_CELLS,
  resolveGridAxes,
  riskCapabilities,
  riskGridRunRequest,
} from '../src/features/risk/risk-contract';
import type { FinishedRiskGrid, RiskGridCell } from '../src/features/risk/risk-contract';
import { reviewState } from '../src/state';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
if (!globalThis.crypto) Object.defineProperty(globalThis, 'crypto', { value: webcrypto });

const HASH = 'a'.repeat(64);
const RUN = {
  revision: 1, request_sequence: 1, source_snapshot: HASH, source_mode: 'mock',
  mapping: { site_id: 's1', site_version: 'v1', plan_site_id: 's1', snapshot_id: HASH },
  binding: {
    contract_version: '1', model_version: 'dev1-monthly-2.0', quantity_model_version: 'c1',
    site_id: 's1', plan_id: 'p1', plan_version: 1, source_version: 'sv1',
    scenario_id: 'sc1', scenario_version: 1, quantity_hash: HASH, scenario_hash: HASH, input_hash: HASH,
  },
  comparison_basis: {
    currency: 'KRW', periods: ['2026-11'], plan_id: 'p1', scenario_id: 'sc1',
    reference_date: '2026-11-05', model: 'dev1-monthly-2.0', contract: '1', scope_note: 'test',
    quantity_definition: {}, base_definitions: {}, stream_definitions: { revenues: {}, costs: {} },
    interest_mode: 'explicit_schedule', coverage: 'partial', semantic_scope: null,
  },
} as const;

const BASELINE = { session_id: 's1', event_version: 1, run_id: HASH, run: RUN };

function metric(base: number | null, alt: number | null, reason: string | null = null):
  | { baseline: number; alternative: number; delta: number; reason: null }
  | { baseline: null; alternative: null; delta: null; reason: string } {
  if (base === null || alt === null || reason !== null) {
    return { baseline: null, alternative: null, delta: null, reason: reason ?? 'missing' };
  }
  return { baseline: base, alternative: alt, delta: alt - base, reason: null };
}

function makeCell(
  salePct: string,
  costPct: string,
  preMargin: number | null,
  postMargin: number | null,
  deficit: number | null,
  state: 'calculated' | 'error' = 'calculated',
): RiskGridCell {
  if (state === 'error') {
    return {
      sale_price_pct: salePct,
      construction_cost_pct: costPct,
      applied_construction_value: '2667000',
      applied_construction_unit: 'KRW/m2',
      is_baseline: salePct === '0' && costPct === '0',
      reused_baseline: false,
      run_id: null,
      state: 'error',
      reason: 'calculation_timeout',
      run: null,
      metrics: null,
    };
  }
  return {
    sale_price_pct: salePct,
    construction_cost_pct: costPct,
    applied_construction_value: '2667000',
    applied_construction_unit: 'KRW/m2',
    is_baseline: salePct === '0' && costPct === '0',
    reused_baseline: salePct === '0' && costPct === '0',
    run_id: HASH,
    state: 'calculated',
    reason: null,
    run: RUN as any,
    metrics: {
      revenue: metric(100_000_000_000, 100_000_000_000),
      cost_before_finance: metric(80_000_000_000, 80_000_000_000),
      scoped_margin_before_finance: metric(20_000_000_000, preMargin, preMargin === null ? 'missing' : null),
      scoped_margin_after_finance: metric(15_000_000_000, postMargin, postMargin === null ? 'missing' : null),
      maximum_cash_deficit: metric(5_000_000_000, deficit, deficit === null ? 'missing' : null),
      first_shortfall_month: { baseline: '2026-11', alternative: deficit && deficit > 0 ? '2026-11' : null },
      first_shortfall_status: {
        baseline: deficit === null ? 'not_calculated' : 'shortfall',
        alternative: deficit === null ? 'not_calculated' : deficit > 0 ? 'shortfall' : 'no_shortfall',
      },
    },
  };
}

test('resolveGridAxes preserves orientation, includes zero, and constrains capacity without silently shrinking the other axis', () => {
  const def = resolveGridAxes(10, 10, 5);
  assert.deepEqual(def.salePcts, [10, 5, 0, -5, -10]);
  assert.deepEqual(def.costPcts, [-10, -5, 0, 5, 10]);
  assert.equal(def.count, 25);
  assert.equal(def.saleMaxRange, 20);
  assert.equal(def.costMaxRange, 20);

  // Expanding sale range to 20% (9 points) keeps costRange at 10% (5 points -> 45 <= 49) and caps costMaxRange at 10%.
  const wideSale = resolveGridAxes(20, 10, 5);
  assert.equal(wideSale.saleRange, 20);
  assert.equal(wideSale.costRange, 10);
  assert.equal(wideSale.costMaxRange, 10);
  assert.equal(wideSale.count, 45);
  assert.ok(wideSale.count <= GRID_MAX_CELLS);

  for (const step of [2.5, 5, 10]) {
    const resolved = resolveGridAxes(30, 30, step);
    assert.ok(resolved.salePcts.length <= 9 && resolved.costPcts.length <= 9);
    assert.ok(resolved.count <= GRID_MAX_CELLS);
    assert.ok(resolved.salePcts.includes(0) && resolved.costPcts.includes(0));
  }

  assert.equal(riskGridRunRequest.safeParse({
    operation_id: 'op1',
    sale_price_pcts: [10, 5, 0, -5, -10],
    construction_cost_pcts: [-10, -5, 0, 5, 10],
  }).success, true);

  assert.equal(riskGridRunRequest.safeParse({
    operation_id: 'op-too-large',
    sale_price_pcts: [20, 15, 10, 5, 0, -5, -10, -15],
    construction_cost_pcts: [-15, -10, -5, 0, 5, 10, 15],
  }).success, false);
});

test('Korean monetary formatting and heatmap coloring match metric semantics', () => {
  assert.equal(formatCompactKrw(125_400_000_000), '1,254억');
  assert.equal(formatCompactKrw(-5_820_000_000), '-58.2억');
  assert.equal(formatCompactKrw(45_000_000), '4,500만');
  assert.equal(formatCompactKrw(412), '412원');
  assert.equal(formatConstructionValue('2667000', 'KRW/m2'), '266.7만원/㎡');
  assert.equal(formatConstructionValue(125_000_000_000, 'KRW'), '1,250억 (총액)');

  const bounds = { min: -100, max: 200, maxAbs: 200 };
  assert.equal(computeCellTone(100, 'margin', bounds).tone, 'positive');
  assert.equal(computeCellTone(-50, 'margin', bounds).tone, 'negative');
  assert.equal(computeCellTone(0, 'margin', bounds).tone, 'neutral');
  assert.equal(computeCellTone(null, 'margin', bounds).tone, 'unavailable');

  // Deficit: 0 is favorable, positive deficit is unfavorable.
  assert.equal(computeCellTone(0, 'deficit', { min: 0, max: 500, maxAbs: 500 }).tone, 'positive');
  assert.equal(computeCellTone(300, 'deficit', { min: 0, max: 500, maxAbs: 500 }).tone, 'negative');

  // Non-profitability metrics stay neutral.
  assert.equal(computeCellTone(100, 'neutral', bounds).tone, 'neutral');
});

test('break-even boundary marks only adjacent calculated margin sign flips', () => {
  const rows = ['5', '0'];
  const cols = ['-5', '0', '5'];
  const lookup = new Map<string, RiskGridCell>([
    ['5:-5', makeCell('5', '-5', 100, 80, 0)],
    ['5:0', makeCell('5', '0', -20, -40, 20)],
    ['5:5', makeCell('5', '5', null, null, null, 'error')],
    ['0:-5', makeCell('0', '-5', 50, 30, 0)],
    ['0:0', makeCell('0', '0', 10, -10, 10)],
    ['0:5', makeCell('0', '5', -50, -70, 50)],
  ]);

  const marginEdges = detectBreakEvenEdges(rows, cols, lookup, 'scoped_margin_before_finance', 'margin');
  // Sign flips: (5,-5)->(5,0) right, (5,0)->(0,0) bottom, (0,0)->(0,5) right. Never across (5,5) error cell.
  assert.equal(marginEdges.edges['5:-5']?.right, true);
  assert.equal(marginEdges.edges['5:0']?.right, false);
  assert.equal(marginEdges.edges['5:0']?.bottom, true);
  assert.equal(marginEdges.edges['0:0']?.right, true);
  assert.equal(marginEdges.count, 3);

  // Unrelated metrics never show profitability boundaries.
  assert.equal(detectBreakEvenEdges(rows, cols, lookup, 'revenue', 'neutral').count, 0);
  assert.equal(detectBreakEvenEdges(rows, cols, lookup, 'maximum_cash_deficit', 'deficit').count, 0);
});

test('riskCapabilities distinguishes ready, partial, baseline_required, and recalculation_required states', () => {
  const origFull = reviewState.currentResult;
  const origScoped = reviewState.currentScopedResult;
  const session = {
    session_id: 's1', event_version: 1,
    view: {
      calculation_status: 'calculated',
      request: {
        scenario: {
          price_rows: [{ row_id: 'R1', units: 10, price_krw: 500_000_000 }],
          construction_rate_krw_m2: '2667000',
        },
        finance: { loan: {} },
      },
    },
  } as any;

  try {
    (reviewState as any).currentResult = () => ({ status: 'calculated', economics: { scoped_margin_before_finance: 100 } });
    (reviewState as any).currentScopedResult = () => null;
    assert.equal(riskCapabilities(session).state, 'ready');
    assert.equal(riskCapabilities(session).badge, null);

    // Partial pre-financing result
    (reviewState as any).currentResult = () => null;
    (reviewState as any).currentScopedResult = () => ({ status: 'blocked_missing_inputs', scoped_metrics: { scoped_margin_before_finance: 100 } });
    assert.equal(riskCapabilities(session).state, 'partial');
    assert.equal(riskCapabilities(session).badge, '부분 분석 가능');
    assert.equal(riskCapabilities(session).canRun2D, true);

    // Draft dirty -> recalculation_required
    assert.equal(riskCapabilities(session, { draftBlocked: true }).state, 'recalculation_required');
    assert.equal(riskCapabilities(session, { draftBlocked: true }).badge, '재산정 필요');
    assert.equal(riskCapabilities(session, { draftBlocked: true }).canRun2D, false);

    // Missing construction cost with sale prices available -> partial (sale-only 1D supported, 2D unavailable)
    const noCost = { ...session, view: { ...session.view, request: { ...session.view.request, scenario: { price_rows: session.view.request.scenario.price_rows, construction_rate_krw_m2: null } } } };
    assert.equal(riskCapabilities(noCost).state, 'partial');
    assert.equal(riskCapabilities(noCost).badge, '부분 분석 가능');
    assert.equal(riskCapabilities(noCost).supportedMode, 'sale_only');
    assert.equal(riskCapabilities(noCost).canRun2D, false);
    assert.equal(riskCapabilities(noCost).canRun1D, true);

    // Missing both sale prices and construction cost -> baseline_required
    const neither = { ...session, view: { ...session.view, request: { ...session.view.request, scenario: { price_rows: null, construction_rate_krw_m2: null } } } };
    assert.equal(riskCapabilities(neither).state, 'baseline_required');
    assert.equal(riskCapabilities(neither).badge, '기준값 필요');
    assert.equal(riskCapabilities(neither).supportedMode, 'unavailable');
    assert.equal(riskCapabilities(neither).canRun2D, false);
    assert.equal(riskCapabilities(neither).canRun1D, false);
  } finally {
    (reviewState as any).currentResult = origFull;
    (reviewState as any).currentScopedResult = origScoped;
  }
});

test('RiskWorkspace runs 2D grid, switches metrics without re-fetching, selects cells, and marks stale on draftBlocked', async () => {
  const origFull = reviewState.currentResult;
  const origScoped = reviewState.currentScopedResult;
  (reviewState as any).currentResult = () => ({
    status: 'calculated',
    binding: { input_hash: HASH },
    economics: { scoped_margin_before_finance: 20_000_000_000, scoped_margin_after_finance: 15_000_000_000 },
    maximum_cash_deficit: 5_000_000_000,
    periods: [{ month: '2026-11', cash_deficit: 5_000_000_000 }],
  });
  (reviewState as any).currentScopedResult = () => null;

  const session = {
    session_id: 's1', event_version: 1,
    view: {
      revision: 1, request_sequence: 1, snapshot_id: HASH, calculation_status: 'calculated',
      mapping: { site_id: 's1' },
      request: {
        scenario: {
          price_rows: [{ row_id: 'R1', type_id: '84A', floor: '기준', units: 100, price_krw: 1_000_000_000 }],
          construction_rate_krw_m2: '2667000',
        },
        finance: { loan: {} },
      },
    },
  } as any;

  let gridCalls = 0;
  const salePcts = ['10', '5', '0', '-5', '-10'];
  const costPcts = ['-10', '-5', '0', '5', '10'];
  const gridReply: FinishedRiskGrid = {
    baseline: BASELINE as any,
    operation_id: 'grid-op',
    scope: 'scenario_only',
    sale_price_pcts: salePcts,
    construction_cost_pcts: costPcts,
    axes: {
      sale_price: { total_rows: 1, eligible_rows: 1, unavailable_rows: 0, eligible_units: 100, available: true },
      construction_cost: { mode: 'rate', unit: 'KRW/m2', baseline_value: '2667000', available: true },
    },
    state: 'finished',
    elapsed_ms: 42,
    cells: salePcts.flatMap(s => costPcts.map(c => {
      const margin = (Number(s) - Number(c)) * 1_000_000_000 + 5_000_000_000;
      return makeCell(s, c, margin, margin - 2_000_000_000, Math.max(0, -margin + 2_000_000_000));
    })),
  };

  const api = new Proxy({
    riskBaseline: async () => BASELINE,
    runRiskGrid: async (_s: unknown, _b: unknown, req: any) => {
      gridCalls += 1;
      assert.deepEqual(req.sale_price_pcts, [10, 5, 0, -5, -10]);
      assert.deepEqual(req.construction_cost_pcts, [-10, -5, 0, 5, 10]);
      return { ...gridReply, operation_id: req.operation_id };
    },
  }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });

  try {
    let renderer: any;
    await act(async () => {
      renderer = create(<RiskWorkspace api={api} session={session} />);
    });

    // Execute 2D analysis
    const runBtn = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    assert.ok(runBtn && !runBtn.props.disabled);
    await act(async () => {
      runBtn.props.onClick();
      await Promise.resolve();
      await Promise.resolve();
    });
    assert.equal(gridCalls, 1);

    // Baseline cell highlighted and detail panel rendered
    const json1 = JSON.stringify(renderer.toJSON());
    assert.match(json1, /기준/);
    assert.match(json1, /선택 조건 상세/);

    // Switch metric tab -> no new API call
    const deficitTab = renderer.root.findAllByType('button').find((b: any) => b.props.role === 'tab' && b.props.children === '최대 부족액');
    assert.ok(deficitTab);
    await act(async () => {
      deficitTab.props.onClick();
    });
    assert.equal(gridCalls, 1);
    assert.equal(deficitTab.props['aria-selected'], true);

    // Click (-10%, +10%) cell -> detail panel updates
    const worstBtn = renderer.root.findAllByType('button').find((b: any) =>
      typeof b.props['aria-label'] === 'string' && b.props['aria-label'].includes('분양가 -10%, 공사비 +10%'),
    );
    assert.ok(worstBtn);
    await act(async () => {
      worstBtn.props.onClick();
    });
    const detailHeading = renderer.root.findByType('h5');
    assert.equal(detailHeading.children.filter((x: unknown) => typeof x === 'string').join(''), '선택 조건 상세 · 분양가 -10% / 공사비 +10%');

    // Marking draftBlocked invalidates previous heatmap results as stale and disables run
    await act(async () => {
      renderer.update(<RiskWorkspace api={api} session={session} draftBlocked />);
    });
    const staleJson = JSON.stringify(renderer.toJSON());
    assert.match(staleJson, /이전 히트맵 결과를 최신 결과로 사용할 수 없습니다/);
    const disabledRun = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    assert.equal(disabledRun.props.disabled, true);

    await act(async () => renderer.unmount());
  } finally {
    (reviewState as any).currentResult = origFull;
    (reviewState as any).currentScopedResult = origScoped;
  }
});

test('C2: invalidating an active calculation releases the execution lock and allows execution on the next valid baseline', async () => {
  const origFull = reviewState.currentResult;
  const origScoped = reviewState.currentScopedResult;
  const hash2 = 'b'.repeat(64);
  (reviewState as any).currentResult = (s: any) => s ? ({
    status: 'calculated',
    binding: { input_hash: s.event_version === 1 ? HASH : hash2 },
    economics: { scoped_margin_before_finance: 20_000_000_000, scoped_margin_after_finance: 15_000_000_000 },
    maximum_cash_deficit: 5_000_000_000,
    periods: [{ month: '2026-11', cash_deficit: 5_000_000_000 }],
  }) : null;
  (reviewState as any).currentScopedResult = () => null;

  const makeSession = (eventVersion: number) => ({
    session_id: 's1', event_version: eventVersion,
    view: {
      revision: eventVersion, request_sequence: eventVersion, snapshot_id: HASH, calculation_status: 'calculated',
      mapping: { site_id: 's1' },
      request: {
        scenario: {
          price_rows: [{ row_id: 'R1', type_id: '84A', floor: '기준', units: 100, price_krw: 1_000_000_000 }],
          construction_rate_krw_m2: '2667000',
        },
        finance: { loan: {} },
      },
    },
  } as any);

  let resolveFirst!: (value: FinishedRiskGrid) => void;
  let calls = 0;
  const salePcts = ['10', '5', '0', '-5', '-10'];
  const costPcts = ['-10', '-5', '0', '5', '10'];
  const buildReply = (opId: string, margin: number): FinishedRiskGrid => ({
    baseline: BASELINE as any,
    operation_id: opId,
    scope: 'scenario_only',
    sale_price_pcts: salePcts,
    construction_cost_pcts: costPcts,
    axes: {
      sale_price: { total_rows: 1, eligible_rows: 1, unavailable_rows: 0, eligible_units: 100, available: true },
      construction_cost: { mode: 'rate', unit: 'KRW/m2', baseline_value: '2667000', available: true },
    },
    state: 'finished',
    elapsed_ms: 12,
    cells: salePcts.flatMap(s => costPcts.map(c => makeCell(s, c, margin, margin - 1_000_000_000, 0))),
  });

  const api = new Proxy({
    riskBaseline: async (s: any) => ({ ...BASELINE, event_version: s.event_version }),
    runRiskGrid: (_s: unknown, _b: unknown, req: any) => {
      calls += 1;
      if (calls === 1) {
        return new Promise<FinishedRiskGrid>(resolve => { resolveFirst = resolve; });
      }
      return Promise.resolve(buildReply(req.operation_id, 99_000_000_000));
    },
  }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });

  try {
    let renderer: any;
    await act(async () => {
      renderer = create(<RiskWorkspace api={api} session={makeSession(1)} />);
    });

    // Start first request; stays pending.
    const runBtn1 = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    await act(async () => { runBtn1.props.onClick(); });
    assert.equal(calls, 1);

    // Duplicate click while active is blocked.
    const busyBtn = renderer.root.findAllByType('button').find((b: any) =>
      typeof b.props.children === 'string' && b.props.children.startsWith('분석 중'),
    );
    assert.ok(busyBtn && busyBtn.props.disabled);

    // Baseline changes while first request is in flight -> invalidates first request and unlocks workspace.
    await act(async () => {
      renderer.update(<RiskWorkspace api={api} session={makeSession(2)} />);
      await Promise.resolve();
      await Promise.resolve();
    });

    // Late resolution of invalidated first request must not publish stale result.
    await act(async () => {
      resolveFirst(buildReply('stale-op', 11_000_000_000));
      await Promise.resolve();
    });
    assert.equal(renderer.root.findAllByProps({ 'aria-label': '선택 조건 상세' }).length, 0);

    // New execution against the updated valid baseline succeeds (lock was properly released).
    const runBtn2 = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    assert.ok(runBtn2 && !runBtn2.props.disabled);
    await act(async () => {
      runBtn2.props.onClick();
      await Promise.resolve();
      await Promise.resolve();
    });
    assert.equal(calls, 2);
    assert.equal(renderer.root.findAllByProps({ 'aria-label': '선택 조건 상세' }).length, 1);
    assert.match(JSON.stringify(renderer.toJSON()), /990억/);

    await act(async () => renderer.unmount());
  } finally {
    (reviewState as any).currentResult = origFull;
    (reviewState as any).currentScopedResult = origScoped;
  }
});

test('C6: baseline change clears completed 1D results, obsolete retries, and pending grid lookups; late resolution cannot break a newer active request', async () => {
  const origFull = reviewState.currentResult;
  const origScoped = reviewState.currentScopedResult;
  const hashB = 'b'.repeat(64);
  (reviewState as any).currentResult = (s: any) => s ? ({
    status: 'calculated',
    binding: { input_hash: s.session_id === 's1' ? HASH : hashB },
    economics: { scoped_margin_before_finance: 20_000_000_000, scoped_margin_after_finance: 15_000_000_000 },
    maximum_cash_deficit: 5_000_000_000,
    periods: [{ month: '2026-11', cash_deficit: 5_000_000_000 }],
  }) : null;
  (reviewState as any).currentScopedResult = () => null;

  const makeSession = (sessionId: string) => ({
    session_id: sessionId, event_version: 1,
    view: {
      revision: 1, request_sequence: 1, snapshot_id: HASH, calculation_status: 'calculated',
      mapping: { site_id: sessionId },
      request: {
        scenario: {
          price_rows: [{ row_id: 'R1', type_id: '84A', floor: '기준', units: 100, price_krw: 1_000_000_000 }],
          construction_rate_krw_m2: '2667000',
        },
        finance: { loan: {} },
      },
    },
  } as any);

  const salePcts = ['10', '5', '0', '-5', '-10'];
  const costPcts = ['-10', '-5', '0', '5', '10'];
  const buildFinishedGrid = (opId: string, margin: number): FinishedRiskGrid => ({
    baseline: BASELINE as any,
    operation_id: opId,
    scope: 'scenario_only',
    sale_price_pcts: salePcts,
    construction_cost_pcts: costPcts,
    axes: {
      sale_price: { total_rows: 1, eligible_rows: 1, unavailable_rows: 0, eligible_units: 100, available: true },
      construction_cost: { mode: 'rate', unit: 'KRW/m2', baseline_value: '2667000', available: true },
    },
    state: 'finished',
    elapsed_ms: 10,
    cells: salePcts.flatMap(s => costPcts.map(c => makeCell(s, c, margin, margin - 1_000_000_000, 0))),
  });

  let gridMode: 'calculating' | 'timeout' | 'deferred' = 'calculating';
  const gridOps: string[] = [];
  let resolveFirstDeferred!: (value: FinishedRiskGrid) => void;
  let resolveSecondDeferred!: (value: FinishedRiskGrid) => void;
  let deferredIdx = 0;

  const api = new Proxy({
    riskBaseline: async (s: any) => ({ ...BASELINE, session_id: s.session_id }),
    runRisk: async (_s: unknown, _b: unknown, req: any) => ({
      baseline: BASELINE, operation_id: req.operation_id, variable: 'sale_price', goal: null, scope: 'scenario_only',
      row_id: null, target_row: { row_id: 'R1', type_id: '84A', floor: '기준', units: 100 },
      state: 'finished', boundary_candidate: null,
      points: [{
        value: 900_000_000, baseline_value: 1_000_000_000, unit: 'KRW/unit', state: 'calculated', reason: null,
        run_id: HASH, run: RUN,
        metrics: {
          scoped_margin_after_finance: metric(15_000_000_000, 5_000_000_000),
          maximum_cash_deficit: metric(5_000_000_000, 7_000_000_000),
          first_shortfall_month: { baseline: '2026-11', alternative: '2026-11' },
        },
        monthly_deficits: [{ month: '2026-11', cash_deficit: 7_000_000_000 }],
      }],
    }),
    runRiskGrid: (_s: unknown, _b: unknown, req: any) => {
      gridOps.push(req.operation_id);
      if (gridMode === 'calculating') {
        return Promise.resolve({
          baseline: BASELINE, operation_id: req.operation_id, scope: 'scenario_only',
          sale_price_pcts: salePcts, construction_cost_pcts: costPcts,
          axes: {
            sale_price: { total_rows: 1, eligible_rows: 1, unavailable_rows: 0, eligible_units: 100, available: true },
            construction_cost: { mode: 'rate', unit: 'KRW/m2', baseline_value: '2667000', available: true },
          },
          state: 'calculating', cells: null, elapsed_ms: null,
        });
      }
      if (gridMode === 'timeout') {
        return Promise.reject(new ApiError('timeout'));
      }
      deferredIdx += 1;
      if (deferredIdx === 1) {
        return new Promise<FinishedRiskGrid>(resolve => { resolveFirstDeferred = resolve; });
      }
      return new Promise<FinishedRiskGrid>(resolve => { resolveSecondDeferred = resolve; });
    },
  }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });

  try {
    let renderer: any;
    await act(async () => {
      renderer = create(<RiskWorkspace api={api} session={makeSession('s1')} />);
    });

    // 1. Run 1D analysis and produce a completed 1D result + trigger a pending 2D grid under s1.
    await act(async () => {
      renderer.root.findByType('textarea').props.onChange({ target: { value: '900000000' } });
    });
    await act(async () => {
      renderer.root.findByType('form').props.onSubmit({ preventDefault() {} });
      await Promise.resolve();
      await Promise.resolve();
    });
    assert.equal(renderer.root.findAllByProps({ 'aria-label': '민감도 계산 결과' }).length, 1);

    const runBtn1 = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    await act(async () => {
      runBtn1.props.onClick();
      await Promise.resolve();
      await Promise.resolve();
    });
    assert.ok(renderer.root.findAllByType('button').some((b: any) => b.props.children === '계산 결과 다시 조회'));

    // 2. Switch to project s2 -> completed 1D result and pending 2D lookup from s1 must NOT survive.
    await act(async () => {
      renderer.update(<RiskWorkspace api={api} session={makeSession('s2')} />);
      await Promise.resolve();
      await Promise.resolve();
    });
    assert.equal(renderer.root.findAllByProps({ 'aria-label': '민감도 계산 결과' }).length, 0);
    assert.equal(renderer.root.findAllByType('button').filter((b: any) => b.props.children === '계산 결과 다시 조회').length, 0);

    // 3. Trigger a timeout error under s2 -> retry is shown and preserves same operation_id.
    gridMode = 'timeout';
    const runBtn2 = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    await act(async () => {
      runBtn2.props.onClick();
      await Promise.resolve();
      await Promise.resolve();
    });
    const retryBtn = renderer.root.findAllByType('button').find((b: any) => b.props.children === '동일 분석 다시 요청');
    assert.ok(retryBtn);
    const failedOpId = gridOps[gridOps.length - 1];
    await act(async () => {
      retryBtn.props.onClick();
      await Promise.resolve();
      await Promise.resolve();
    });
    assert.equal(gridOps[gridOps.length - 1], failedOpId);

    // 4. Switch to project s3 -> obsolete error and retry button from s2 disappear.
    await act(async () => {
      renderer.update(<RiskWorkspace api={api} session={makeSession('s3')} />);
      await Promise.resolve();
      await Promise.resolve();
    });
    assert.equal(renderer.root.findAllByType('button').filter((b: any) => b.props.children === '동일 분석 다시 요청').length, 0);

    // 5. Start deferred request on s3, invalidate by switching to s4, start newer request on s4,
    // then resolve the obsolete s3 request WHILE s4's request is still active.
    gridMode = 'deferred';
    const runBtn3 = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    await act(async () => { runBtn3.props.onClick(); });

    await act(async () => {
      renderer.update(<RiskWorkspace api={api} session={makeSession('s4')} />);
      await Promise.resolve();
      await Promise.resolve();
    });

    const runBtn4 = renderer.root.findAllByType('button').find((b: any) => b.props.children === '분석 실행');
    await act(async () => { runBtn4.props.onClick(); });
    // Newer s4 request is currently active (button disabled & shows 분석 중).
    assert.ok(renderer.root.findAllByType('button').some((b: any) =>
      typeof b.props.children === 'string' && b.props.children.startsWith('분석 중') && b.props.disabled,
    ));

    // Late resolution of obsolete s3 request must NOT publish or unlock s4's active request.
    await act(async () => {
      resolveFirstDeferred(buildFinishedGrid('stale-s3', 11_000_000_000));
      await Promise.resolve();
    });
    assert.equal(renderer.root.findAllByProps({ 'aria-label': '선택 조건 상세' }).length, 0);
    assert.ok(renderer.root.findAllByType('button').some((b: any) =>
      typeof b.props.children === 'string' && b.props.children.startsWith('분석 중') && b.props.disabled,
    ));

    // Now resolve s4's active request -> publishes s4 result and unlocks.
    await act(async () => {
      resolveSecondDeferred(buildFinishedGrid('fresh-s4', 88_000_000_000));
      await Promise.resolve();
    });
    assert.equal(renderer.root.findAllByProps({ 'aria-label': '선택 조건 상세' }).length, 1);
    assert.match(JSON.stringify(renderer.toJSON()), /880억/);
    assert.ok(renderer.root.findAllByType('button').some((b: any) => b.props.children === '분석 실행' && !b.props.disabled));

    await act(async () => renderer.unmount());
  } finally {
    (reviewState as any).currentResult = origFull;
    (reviewState as any).currentScopedResult = origScoped;
  }
});
