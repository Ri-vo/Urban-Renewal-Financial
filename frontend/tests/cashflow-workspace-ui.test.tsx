import assert from 'node:assert/strict';
import test from 'node:test';
import { register } from 'node:module';
import { readFileSync } from 'node:fs';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create } from 'react-test-renderer';
import { sessionSchema, type ReviewRequest, type Session } from '../src/contracts';

register('data:text/javascript,' + encodeURIComponent(
  'export async function load(u, c, n) { if (u.endsWith(".css")) return { format: "module", source: "export default {};", shortCircuit: true }; return n(u, c); }',
));

const HASH = 'a'.repeat(64);
const AXIS = { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'synthetic', next_action: 'inspect' };

function loadRequest(): ReviewRequest {
  const r = JSON.parse(readFileSync(new URL('../../urban-renewal-data/fixtures/dev1/synthetic_financed.json', import.meta.url), 'utf8'));
  r.budget = { ...r.budget, coverage: 'partial', revenues: {}, costs: {}, base_evidence: { general_sale: r.budget.base_evidence.general_sale, construction: r.budget.base_evidence.construction } };
  r.scenario.commercial_price_krw_m2 = null;
  r.finance.loan.interest_mode = 'explicit_schedule';
  for (const row of r.finance.schedule) {
    delete row.equity_distribution;
    row.interest_paid = { value: 0, status: 'assumed', unit: 'KRW', as_of: '2026-11-05', note: 'test' };
  }
  r.semantic_scope = { version: 'x1-finance-input-1', source_ref: 'test', revenue_kinds: {}, cost_finance: { construction: { periods: r.scenario.periods, includes_finance: false, evidence_ref: 'test', vat_basis: 'included' } } };
  return r;
}

function makeSession(
  request: ReviewRequest,
  opts: {
    calcState?: 'current' | 'stale';
    calcStatus?: 'not_yet_calculated' | 'partially_calculated' | 'calculated' | 'recalculation_required';
    support?: 'limited' | 'partial' | 'not_calculable';
    result?: Record<string, unknown> | null;
  } = {},
): Session {
  const { calcState = 'current', calcStatus = 'not_yet_calculated', support = 'not_calculable', result = null } = opts;
  return sessionSchema.parse({
    session_id: 'cf-test', event_version: 1,
    view: {
      contract_version: 'x1-session-candidate-1', revision: 1, request_sequence: 1, snapshot_id: HASH,
      mode: 'mock', source_state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' },
      mapping: { site_id: request.plan.site_id, site_version: '1', snapshot_id: HASH, plan_site_id: request.plan.site_id },
      source: { contract_version: 'b1-data-v1', source: 'sites', source_version: request.plan.source_version, snapshot_id: HASH, mode: 'mock', state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' }, records: [] },
      request, result, calculation_state: calcState, calculation_status: calcStatus, calculation_error: null,
      screening_state: 'needs_data', screening: null, screening_mapping: null, screening_input: { ok: true }, rule_id: null,
      legal_status: 'needs_expert', mapping_verified: false, finance_is_legal_approval: false, actual_project_verified: false,
      claim_boundary: { version: 'x1-claim-boundary-1', source_snapshot: HASH, plan_version: request.plan.version, legal_rule_active: false, legal_threshold: null, source_state: 'ready', mode: 'mock', usage_rights: 'internal', axes: { catalog: AXIS, official_identity: AXIS, spatial: AXIS, administrative_edition: AXIS, legal_applicability: AXIS, finance_input: AXIS, scenario: AXIS } },
      finance_safety: { version: 'x1-finance-safety-1', support, reason: support === 'limited' ? 'scenario_only_declared_scope' : 'not_yet_calculated', calculation_status: calcStatus, semantic_validation: 'not_assessed', unsupported: [], warnings: [], distribution_eligibility: 'not_assessed', actual_pf_eligibility: 'not_assessed', next_action: 'inspect' },
    },
  });
}

const bindingFor = (r: ReviewRequest) => ({
  contract_version: r.contract_version, quantity_model_version: 'q-v1',
  site_id: r.plan.site_id, plan_id: r.plan.plan_id, plan_version: r.plan.version, source_version: r.plan.source_version,
  scenario_id: r.scenario.scenario_id, scenario_version: r.scenario.version, model_version: r.model_version,
  quantity_hash: HASH, scenario_hash: HASH, input_hash: HASH,
});

function fullCalcResult(req: ReviewRequest) {
  return {
    status: 'calculated', binding: bindingFor(req), actual_project_verified: false, product_contract_approved: false,
    currency: 'KRW', period_unit: 'month', closing_cash: 130_000_000_000, maximum_cash_deficit: 270_000_000_000, no_modeled_cash_shortfall: false,
    economics: { revenue: 500_000_000_000, cost_before_finance: 350_000_000_000, finance_cost: 20_000_000_000, scoped_margin_before_finance: 150_000_000_000, scoped_margin_after_finance: 130_000_000_000, construction_cost_coverage_ratio: { numerator: 500, denominator: 350 }, construction_and_financing_cost_coverage_ratio: { numerator: 500, denominator: 370 }, additional_funding_required: 0, remaining_funds: 130_000_000_000 },
    periods: [
      { month: '2026-11', receipts: 0, payments: 150_000_000_000, interest_paid: 5_000_000_000, fees_paid: 2_000_000_000, closing_cash: 0, cash_deficit: 157_000_000_000 },
      { month: '2026-12', receipts: 100_000_000_000, payments: 200_000_000_000, interest_paid: 10_000_000_000, fees_paid: 3_000_000_000, closing_cash: 0, cash_deficit: 270_000_000_000 },
      { month: '2027-01', receipts: 400_000_000_000, payments: 0, interest_paid: 0, fees_paid: 0, closing_cash: 130_000_000_000, cash_deficit: 0 },
    ],
  };
}

test('no_horizon and schedule_only never infer missing construction dates and align timeline to shared axis', async () => {
  const { buildCashFlowWorkspaceModel, selectAxisLabelIndices } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const noHor = loadRequest();
  noHor.scenario.periods = null; noHor.scenario.receipt_weights = null; noHor.scenario.payment_weights = null; noHor.finance.schedule = null;
  const mEmpty = buildCashFlowWorkspaceModel({ session: makeSession(noHor) });
  assert.equal(mEmpty.state, 'no_horizon');
  assert.match(renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mEmpty })), /산정 전/);

  const schedOnly = loadRequest();
  schedOnly.scenario.receipt_weights = [null, null, null];
  schedOnly.scenario.payment_weights = [null, null, null];
  (schedOnly as Record<string, unknown>).project_schedule = { construction_start: null, construction_end: null, sale_start: '2026-12', payments: null };
  const mSched = buildCashFlowWorkspaceModel({ session: makeSession(schedOnly) });
  assert.equal(mSched.state, 'schedule_only');
  assert.equal(mSched.schedule.constructionDuration, null);
  assert.deepEqual(mSched.schedule.saleStart, { month: '2026-12', idx: 1 });
  const html = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mSched }));
  assert.match(html, /data-timeline-bar="project"/);
  assert.doesNotMatch(html, /data-timeline-bar="construction"/);
  assert.match(html, /data-timeline-milestone="sale_start"/);

  // Long horizon reduces X-axis labels without removing underlying months
  const ticks = selectAxisLabelIndices(60, 7);
  assert.equal(ticks[0], 0);
  assert.equal(ticks.at(-1), 59);
  assert.ok(ticks.length <= 8);
});

test('allocation_preview separates missing (null) from explicit zero and clarifies installment vs commercial semantics', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadRequest();
  req.scenario.receipt_weights = ['0', null, '1'];
  req.scenario.payment_weights = ['0.4', '0.6', null];
  const mWeights = buildCashFlowWorkspaceModel({ session: makeSession(req) });
  assert.equal(mWeights.state, 'allocation_preview');
  assert.equal(mWeights.series[0].positive, 0);
  assert.equal(mWeights.series[1].positive, null);
  assert.equal(mWeights.series[2].negative, null);
  const htmlW = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mWeights, selectedMonth: '2026-12' }));
  assert.match(htmlW, /단위: 배분 비중 \(%\)/);
  assert.match(htmlW, /미확인/);
  assert.match(htmlW, /60%/);

  // Installment mode clearly labels 일반분양 납부 비중 and notes separate commercial allocation
  const instReq = loadRequest();
  (instReq as Record<string, unknown>).project_schedule = {
    construction_start: '2026-11', construction_end: '2026-12', sale_start: '2026-11',
    payments: [{ kind: 'deposit', month: '2026-11', bps: 2000 }, { kind: 'balance', month: '2027-01', bps: 8000 }],
  };
  const mInst = buildCashFlowWorkspaceModel({ session: makeSession(instReq) });
  assert.equal(mInst.allocationMeta?.receiptSource, 'installments');
  assert.equal(mInst.series[0].positive, 20);
  assert.equal(mInst.series[1].positive, null);
  const htmlI = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mInst, selectedMonth: '2026-11' }));
  assert.match(htmlI, /일반분양 납부 비중/);
  assert.match(htmlI, /상가 수납은 별도 월별 배분 가정을 따르며/);
});

test('completed monetary chart, financing stack, LiquidityOverview, and baseline comparison access work together', async () => {
  const { buildCashFlowWorkspaceModel, monthBandGeometry } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');
  const { Finance } = await import('../src/features/finance/FinanceResults');

  const req = loadRequest();
  (req as Record<string, unknown>).project_schedule = { construction_start: '2026-11', construction_end: '2026-12', sale_start: '2026-12', payments: null };
  const session = makeSession(req, { calcStatus: 'calculated', support: 'limited', result: fullCalcResult(req) });
  const model = buildCashFlowWorkspaceModel({ session });

  assert.equal(model.state, 'calculated_monetary');
  assert.equal(model.series[1].cumulativeBalance, -270_000_000_000);
  assert.equal(model.series[1].isMaxShortfall, true);
  assert.equal(monthBandGeometry(0, 3, 74, 22, 920).x1, monthBandGeometry(1, 3, 74, 22, 920).x0);

  const chartHtml = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model, selectedMonth: '2026-12' }));
  assert.match(chartHtml, /data-zero-line="true"/);
  assert.match(chartHtml, /data-bar="receipts"/);
  assert.match(chartHtml, /data-bar="payments"/);
  assert.match(chartHtml, /data-bar="financing"/);
  assert.match(chartHtml, /data-series="cumulative-balance"/);
  assert.match(chartHtml, /data-max-shortfall="2026-12"/);

  // Finance in cashflow mode preserves LiquidityOverview (first shortfall, shortfall months, recovery) & baseline comparison link
  const financeHtml = renderToStaticMarkup(createElement(Finance, {
    session, baselineSession: session, mode: 'cashflow', onComparisonView: () => {},
  }));
  assert.match(financeHtml, /자금부족 핵심 지표/);
  assert.match(financeHtml, /최초 자금부족/);
  assert.match(financeHtml, /2개월/);
  assert.match(financeHtml, /2027-01/);
  assert.match(financeHtml, /기준·대안 자금수지 비교 →/);
});

test('partial calculation shows explicit limitations and stale inputs suppress monetary results', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadRequest();
  const partialSession = makeSession(req, {
    calcStatus: 'partially_calculated', support: 'partial',
    result: {
      status: 'blocked_missing_inputs', binding: bindingFor(req), economics: null, periods: null,
      scoped_metrics: { revenue: 300_000_000_000, cost_before_finance: 200_000_000_000 },
      project_cash_flow: [
        { month: '2026-11', receipts: 0, payments: 100_000_000_000, project_cf: -100_000_000_000, cumulative_project_cf: -100_000_000_000, cash_shortfall: 100_000_000_000 },
        { month: '2026-12', receipts: 300_000_000_000, payments: 100_000_000_000, project_cf: 200_000_000_000, cumulative_project_cf: 100_000_000_000, cash_shortfall: 0 },
      ],
      pre_financing_summary: { maximum_cash_shortfall: 100_000_000_000, first_shortfall_month: '2026-11', max_shortfall_month: '2026-11', shortfall_months: 1 },
    },
  });
  const mPartial = buildCashFlowWorkspaceModel({ session: partialSession });
  assert.equal(mPartial.state, 'partial_monetary');
  assert.equal(mPartial.series[0].interestPaid, null);
  const htmlP = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mPartial }));
  assert.doesNotMatch(htmlP, /data-bar="financing"/);
  assert.match(htmlP, /금융비용 전 자금수지입니다/);

  const staleSession = makeSession(req, { calcState: 'stale', calcStatus: 'recalculation_required' });
  const mStale = buildCashFlowWorkspaceModel({ session: staleSession, scheduleDirty: true });
  assert.equal(mStale.isStale, true);
  assert.equal(mStale.summaryMetrics.length, 0);
  const htmlS = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mStale }));
  assert.match(htmlS, /재산정 필요/);
  assert.doesNotMatch(htmlS, /data-chart-mode="monetary"/);
});

test('month click toggles selection and FinanceScheduleEditor reflects copy, duration card, and synced row highlight', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');
  const { FinanceScheduleEditor } = await import('../src/features/finance/FinanceScheduleEditor');

  const req = loadRequest();
  const session = makeSession(req);
  const model = buildCashFlowWorkspaceModel({ session });
  const picks: Array<string | null> = [];
  let renderer: ReturnType<typeof create>;
  act(() => {
    renderer = create(createElement(CashFlowWorkspaceChart, { model, selectedMonth: null, onSelectMonth: m => picks.push(m) }));
  });
  act(() => { renderer!.root.findByProps({ 'data-month-slot': '2026-12' }).props.onClick(); });
  assert.deepEqual(picks, ['2026-12']);
  act(() => { renderer!.unmount(); });

  const benchmark = {
    benchmark_version: 'v1', combined_classification: 'supported_benchmark' as const,
    cost: { classification: 'supported_benchmark' as const, evidence_status: 'observed', warnings: [], limitations: [] },
    duration: { classification: 'supported_benchmark' as const, evidence_status: 'observed', sample_n: 42, p25_months: 30, base_months_p50: 36, base_months_rounded: 36, p75_months: 42, p90_months: 48, rule_id: 'R-DUR-1', cell_key: 'seoul_apt', warnings: [], limitations: [] },
  };
  const editorHtml = renderToStaticMarkup(createElement(FinanceScheduleEditor, {
    session, busy: false, onEdit: () => {}, benchmark, view: 'cashflow', selectedMonth: '2026-12',
  }));
  assert.match(editorHtml, /사업 일정/);
  assert.match(editorHtml, /수납·지급 조건/);
  assert.match(editorHtml, /자금 조건/);
  assert.match(editorHtml, /분양 시작월/);
  assert.match(editorHtml, /분양대금 수납 방식/);
  assert.match(editorHtml, /주택·상가 공통 배분/);
  assert.match(editorHtml, /배분 합계 100% 필요 · 빈칸은 미확인/);
  assert.match(editorHtml, /기초 현금 \(원\)/);
  assert.match(editorHtml, /표본 42건/);
  assert.match(editorHtml, /pf-cost-range/);
  assert.doesNotMatch(editorHtml, /상세 근거/);
  assert.match(editorHtml, /data-month-row="2026-12" class="pf-selected"/);
});
