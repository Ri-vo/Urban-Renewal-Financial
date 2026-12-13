import assert from 'node:assert/strict';
import test from 'node:test';
import { register } from 'node:module';
import { readFileSync } from 'node:fs';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create } from 'react-test-renderer';
import { sessionSchema, type ReviewRequest, type Session } from '../src/contracts';

// Ignore CSS side-effect imports from shared UI components (e.g. RegulationTooltip) in Node ESM tests.
register('data:text/javascript,' + encodeURIComponent(
  'export async function load(url, context, nextLoad) { if (url.endsWith(".css")) return { format: "module", source: "export default {};", shortCircuit: true }; return nextLoad(url, context); }',
));

const hash = 'a'.repeat(64);
const axis = { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'synthetic', next_action: 'inspect' };

function loadSyntheticRequest(): ReviewRequest {
  const r = JSON.parse(readFileSync(new URL('../../urban-renewal-data/fixtures/dev1/synthetic_financed.json', import.meta.url), 'utf8'));
  r.budget.coverage = 'partial';
  r.budget.base_evidence = { general_sale: r.budget.base_evidence.general_sale, construction: r.budget.base_evidence.construction };
  r.budget.revenues = {};
  r.budget.costs = {};
  r.scenario.commercial_price_krw_m2 = null;
  for (const row of r.finance.schedule) delete row.equity_distribution;
  r.finance.loan.interest_mode = 'explicit_schedule';
  for (const row of r.finance.schedule) {
    row.interest_paid = { value: 0, status: 'assumed', unit: 'KRW', as_of: '2026-11-05', note: 'test' };
  }
  r.semantic_scope = {
    version: 'x1-finance-input-1',
    source_ref: 'test-only',
    revenue_kinds: {},
    cost_finance: { construction: { periods: r.scenario.periods, includes_finance: false, evidence_ref: 'test', vat_basis: 'included' } },
  };
  return r;
}

function buildSession({
  request,
  calculation_state = 'current',
  calculation_status = 'not_yet_calculated',
  support = 'not_calculable',
  result = null,
}: {
  request: ReviewRequest;
  calculation_state?: 'current' | 'stale' | 'calculating' | 'error';
  calculation_status?: 'not_yet_calculated' | 'partially_calculated' | 'calculated' | 'recalculation_required' | 'calculation_failed';
  support?: 'limited' | 'partial' | 'not_calculable';
  result?: Record<string, unknown> | null;
}): Session {
  return sessionSchema.parse({
    session_id: 'cf-test-session',
    event_version: 1,
    view: {
      contract_version: 'x1-session-candidate-1',
      revision: 1,
      request_sequence: 1,
      snapshot_id: hash,
      mode: 'mock',
      source_state: 'ready',
      freshness: { retrieval: 'fixture', reference: 'fixture' },
      mapping: { site_id: request.plan.site_id, site_version: '1', snapshot_id: hash, plan_site_id: request.plan.site_id },
      source: {
        contract_version: 'b1-data-v1',
        source: 'sites',
        source_version: request.plan.source_version,
        snapshot_id: hash,
        mode: 'mock',
        state: 'ready',
        freshness: { retrieval: 'fixture', reference: 'fixture' },
        records: [],
      },
      request,
      result,
      calculation_state,
      calculation_status,
      calculation_error: calculation_status === 'calculation_failed' ? { code: 'calc_error', retryable: true } : null,
      screening_state: 'needs_data',
      screening: null,
      screening_mapping: null,
      screening_input: { ok: true },
      rule_id: null,
      legal_status: 'needs_expert',
      mapping_verified: false,
      finance_is_legal_approval: false,
      actual_project_verified: false,
      claim_boundary: {
        version: 'x1-claim-boundary-1',
        source_snapshot: hash,
        plan_version: request.plan.version,
        legal_rule_active: false,
        legal_threshold: null,
        source_state: 'ready',
        mode: 'mock',
        usage_rights: 'internal',
        axes: {
          catalog: axis,
          official_identity: axis,
          spatial: axis,
          administrative_edition: axis,
          legal_applicability: axis,
          finance_input: axis,
          scenario: axis,
        },
      },
      finance_safety: {
        version: 'x1-finance-safety-1',
        support,
        reason: support === 'limited' ? 'scenario_only_declared_scope' : 'not_yet_calculated',
        calculation_status,
        semantic_validation: 'not_assessed',
        unsupported: [],
        warnings: [],
        distribution_eligibility: 'not_assessed',
        actual_pf_eligibility: 'not_assessed',
        next_action: 'inspect',
      },
    },
  });
}

function bindingFor(request: ReviewRequest) {
  return {
    contract_version: request.contract_version,
    quantity_model_version: 'q-v1',
    site_id: request.plan.site_id,
    plan_id: request.plan.plan_id,
    plan_version: request.plan.version,
    source_version: request.plan.source_version,
    scenario_id: request.scenario.scenario_id,
    scenario_version: request.scenario.version,
    model_version: request.model_version,
    quantity_hash: hash,
    scenario_hash: hash,
    input_hash: hash,
  };
}

test('1. no_horizon and schedule_only states render compact guidance and never infer missing construction dates', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadSyntheticRequest();
  req.scenario.periods = null;
  req.scenario.receipt_weights = null;
  req.scenario.payment_weights = null;
  req.finance.schedule = null;
  const sNoHorizon = buildSession({ request: req });
  const mNoHorizon = buildCashFlowWorkspaceModel({ session: sNoHorizon });
  assert.equal(mNoHorizon.state, 'no_horizon');
  assert.equal(mNoHorizon.schedule.projectDuration, null);
  assert.equal(mNoHorizon.schedule.constructionDuration, null);
  assert.equal(mNoHorizon.schedule.saleStart, null);
  const htmlNoHorizon = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mNoHorizon }));
  assert.match(htmlNoHorizon, /사업 일정 및 자금수지/);
  assert.match(htmlNoHorizon, /산정 전/);
  assert.match(htmlNoHorizon, /사업기간을 입력하면/);

  const reqSchedOnly = loadSyntheticRequest();
  reqSchedOnly.scenario.periods = ['2026-11', '2026-12', '2027-01'];
  reqSchedOnly.scenario.receipt_weights = [null, null, null];
  reqSchedOnly.scenario.payment_weights = [null, null, null];
  (reqSchedOnly as Record<string, unknown>).project_schedule = {
    construction_start: null,
    construction_end: null,
    sale_start: '2026-12',
    payments: null,
  };
  const mSchedOnly = buildCashFlowWorkspaceModel({ session: buildSession({ request: reqSchedOnly }) });
  assert.equal(mSchedOnly.state, 'schedule_only');
  assert.deepEqual(mSchedOnly.schedule.projectDuration, {
    start: '2026-11',
    end: '2027-01',
    startIdx: 0,
    endIdx: 2,
    monthsCount: 3,
    clippedStart: false,
    clippedEnd: false,
  });
  assert.equal(mSchedOnly.schedule.constructionDuration, null);
  assert.deepEqual(mSchedOnly.schedule.saleStart, { month: '2026-12', idx: 1 });
  const htmlSched = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model: mSchedOnly }));
  assert.match(htmlSched, /data-timeline-bar="project"/);
  assert.doesNotMatch(htmlSched, /data-timeline-bar="construction"/);
  assert.match(htmlSched, /data-timeline-milestone="sale_start"/);
});

test('2. allocation_preview distinguishes missing (null) from explicit zero and labels percentages without mixing KRW', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadSyntheticRequest();
  req.scenario.periods = ['2026-11', '2026-12', '2027-01'];
  req.scenario.receipt_weights = ['0', null, '1'];
  req.scenario.payment_weights = ['0.4', '0.6', null];
  const session = buildSession({ request: req });
  const model = buildCashFlowWorkspaceModel({ session });

  assert.equal(model.state, 'allocation_preview');
  assert.equal(model.allocationSeries[0].receiptPct, 0);
  assert.equal(model.allocationSeries[1].receiptPct, null);
  assert.equal(model.allocationSeries[2].receiptPct, 100);
  assert.equal(model.allocationSeries[2].paymentPct, null);
  assert.equal(model.allocationMeta?.hasMissingReceipt, true);
  assert.equal(model.allocationMeta?.hasMissingPayment, true);

  const html = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model, selectedMonth: '2026-12' }));
  assert.match(html, /단위: 배분 비중 \(%\)/);
  assert.match(html, /data-chart-mode="allocation_preview"/);
  assert.match(html, /data-zero-line="true"/);
  // 2026-12 has missing receiptPct (null -> 미확인) and 60% paymentPct
  assert.match(html, /미확인/);
  assert.match(html, /60%/);
});

test('3. completed monetary chart aligns schedule timeline, diverging bars, financing stack, balance line, and peak shortfall', async () => {
  const { buildCashFlowWorkspaceModel, monthBandGeometry } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadSyntheticRequest();
  (req as Record<string, unknown>).project_schedule = {
    construction_start: '2026-11',
    construction_end: '2026-12',
    sale_start: '2026-12',
    payments: null,
  };
  const calculatedResult = {
    status: 'calculated',
    binding: bindingFor(req),
    actual_project_verified: false,
    product_contract_approved: false,
    currency: 'KRW',
    period_unit: 'month',
    economics: {
      revenue: 500_000_000_000,
      cost_before_finance: 350_000_000_000,
      finance_cost: 20_000_000_000,
      scoped_margin_before_finance: 150_000_000_000,
      scoped_margin_after_finance: 130_000_000_000,
      construction_cost_coverage_ratio: { numerator: 500, denominator: 350 },
      construction_and_financing_cost_coverage_ratio: { numerator: 500, denominator: 370 },
      additional_funding_required: 0,
      remaining_funds: 130_000_000_000,
    },
    periods: [
      { month: '2026-11', receipts: 0, payments: 150_000_000_000, interest_paid: 5_000_000_000, fees_paid: 2_000_000_000, closing_cash: 0, cash_deficit: 157_000_000_000 },
      { month: '2026-12', receipts: 100_000_000_000, payments: 200_000_000_000, interest_paid: 10_000_000_000, fees_paid: 3_000_000_000, closing_cash: 0, cash_deficit: 270_000_000_000 },
      { month: '2027-01', receipts: 400_000_000_000, payments: 0, interest_paid: 0, fees_paid: 0, closing_cash: 130_000_000_000, cash_deficit: 0 },
    ],
    closing_cash: 130_000_000_000,
    maximum_cash_deficit: 270_000_000_000,
    no_modeled_cash_shortfall: false,
  };
  const session = buildSession({ request: req, calculation_status: 'calculated', support: 'limited', result: calculatedResult });
  const model = buildCashFlowWorkspaceModel({ session });

  assert.equal(model.state, 'calculated_monetary');
  assert.equal(model.isStale, false);
  assert.equal(model.summaryMetrics.length, 4);
  assert.equal(model.summaryMetrics[0].label, '총 수납액');
  assert.equal(model.summaryMetrics[3].sublabel, '2026-12 발생');
  assert.equal(model.monetarySeries[1].isMaxShortfall, true);
  assert.equal(model.monetarySeries[1].cumulativeBalance, -270_000_000_000);
  assert.equal(model.monetarySeries[1].financingOutflow, 13_000_000_000);

  // Verify shared horizontal coordinate geometry between timeline and chart
  const g0 = monthBandGeometry(0, 3, 74, 22, 920);
  const g1 = monthBandGeometry(1, 3, 74, 22, 920);
  assert.ok(g0.x1 === g1.x0);

  const html = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model, selectedMonth: '2026-12' }));
  assert.match(html, /data-timeline-bar="project"/);
  assert.match(html, /data-timeline-bar="construction"/);
  assert.match(html, /data-timeline-milestone="sale_start"/);
  assert.match(html, /data-zero-line="true"/);
  assert.match(html, /data-bar="receipts"/);
  assert.match(html, /data-bar="payments"/);
  assert.match(html, /data-bar="financing"/);
  assert.match(html, /data-series="cumulative-balance"/);
  assert.match(html, /data-max-shortfall="2026-12"/);
  assert.match(html, /수수료/);
  assert.match(html, /이자/);
});

test('4. partial calculation shows pre-financing monetary results with explicit limitations and no fabricated financing costs', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadSyntheticRequest();
  const partialResult = {
    status: 'blocked_missing_inputs',
    binding: bindingFor(req),
    economics: null,
    periods: null,
    scoped_metrics: { revenue: 300_000_000_000, cost_before_finance: 200_000_000_000 },
    project_cash_flow: [
      { month: '2026-11', receipts: 0, payments: 100_000_000_000, project_cf: -100_000_000_000, cumulative_project_cf: -100_000_000_000, cash_shortfall: 100_000_000_000 },
      { month: '2026-12', receipts: 100_000_000_000, payments: 100_000_000_000, project_cf: 0, cumulative_project_cf: -100_000_000_000, cash_shortfall: 100_000_000_000 },
      { month: '2027-01', receipts: 200_000_000_000, payments: 0, project_cf: 200_000_000_000, cumulative_project_cf: 100_000_000_000, cash_shortfall: 0 },
    ],
    pre_financing_summary: {
      maximum_cash_shortfall: 100_000_000_000,
      first_shortfall_month: '2026-11',
      max_shortfall_month: '2026-11',
      shortfall_months: 2,
    },
  };
  const session = buildSession({ request: req, calculation_status: 'partially_calculated', support: 'partial', result: partialResult });
  const model = buildCashFlowWorkspaceModel({ session });

  assert.equal(model.state, 'partial_monetary');
  assert.equal(model.monetarySeries[0].interestPaid, null);
  assert.equal(model.monetarySeries[0].feesPaid, null);
  assert.equal(model.monetarySeries[0].hasFinancingCost, false);
  assert.ok(model.limitations.some(line => line.includes('금융비용 전 자금수지')));

  const html = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model }));
  assert.match(html, /부분 산정 · 금융 전/);
  assert.doesNotMatch(html, /data-bar="financing"/);
  assert.match(html, /금융비용 전 자금수지입니다/);
});

test('5. stale inputs after calculation indicate recalculation required and do not display stale monetary results as current', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadSyntheticRequest();
  const staleSession = buildSession({
    request: req,
    calculation_state: 'stale',
    calculation_status: 'recalculation_required',
    support: 'not_calculable',
    result: null,
  });
  const model = buildCashFlowWorkspaceModel({ session: staleSession, scheduleDirty: true });
  assert.equal(model.isStale, true);
  assert.notEqual(model.state, 'calculated_monetary');
  assert.equal(model.summaryMetrics.length, 0);

  const html = renderToStaticMarkup(createElement(CashFlowWorkspaceChart, { model }));
  assert.match(html, /재산정 필요/);
  assert.doesNotMatch(html, /data-chart-mode="monetary"/);
});

test('6. clicking a month slot synchronizes selection and toggles cleanly without mutating inputs', async () => {
  const { buildCashFlowWorkspaceModel } = await import('../src/features/finance/cashflow-workspace-model');
  const { CashFlowWorkspaceChart } = await import('../src/features/finance/CashFlowWorkspaceChart');

  const req = loadSyntheticRequest();
  const model = buildCashFlowWorkspaceModel({ session: buildSession({ request: req }) });
  const selected: Array<string | null> = [];
  let renderer: ReturnType<typeof create>;
  act(() => {
    renderer = create(createElement(CashFlowWorkspaceChart, {
      model,
      selectedMonth: null,
      onSelectMonth: m => selected.push(m),
    }));
  });
  const slot = renderer!.root.findByProps({ 'data-month-slot': '2026-12' });
  act(() => { slot.props.onClick(); });
  assert.deepEqual(selected, ['2026-12']);
  act(() => { renderer!.unmount(); });
});

test('7. long project durations preserve all monthly observations while reducing X-axis label density', async () => {
  const { selectAxisLabelIndices } = await import('../src/features/finance/cashflow-workspace-model');
  const indices = selectAxisLabelIndices(60, 7);
  assert.equal(indices[0], 0);
  assert.equal(indices[indices.length - 1], 59);
  assert.ok(indices.length <= 8);
});

test('8. FinanceScheduleEditor renders localized Korean copy, compact duration quartile bar, and synced row highlight', async () => {
  const { FinanceScheduleEditor } = await import('../src/features/finance/FinanceScheduleEditor');
  const req = loadSyntheticRequest();
  const session = buildSession({ request: req });
  const benchmark = {
    benchmark_version: 'v1',
    combined_classification: 'supported_benchmark' as const,
    cost: { classification: 'supported_benchmark' as const, evidence_status: 'observed', warnings: [], limitations: [] },
    duration: {
      classification: 'supported_benchmark' as const,
      evidence_status: 'observed',
      sample_n: 42,
      p25_months: 30,
      base_months_p50: 36,
      base_months_rounded: 36,
      p75_months: 42,
      p90_months: 48,
      rule_id: 'R-DUR-1',
      cell_key: 'seoul_apt',
      warnings: [],
      limitations: [],
    },
  };
  const html = renderToStaticMarkup(createElement(FinanceScheduleEditor, {
    session,
    busy: false,
    onEdit: () => {},
    benchmark,
    view: 'cashflow',
    selectedMonth: '2026-12',
  }));

  // Revised Korean copy
  assert.match(html, /사업 일정/);
  assert.doesNotMatch(html, /01 <span>사업 일정/);
  assert.match(html, /수납·지급 조건/);
  assert.doesNotMatch(html, /02 <span>수납·지급 일정/);
  assert.match(html, /자금 조건/);
  assert.doesNotMatch(html, /03 자금 조건/);
  assert.match(html, /분양 시작월/);
  assert.match(html, /분양대금 수납 방식/);
  assert.match(html, /주택·상가 공통 배분/);
  assert.match(html, /배분 합계 100% 필요 · 빈칸은 미확인/);
  assert.match(html, /기초 현금 \(원\)/);
  assert.doesNotMatch(html, /기초 현금 \(원, 선택\)/);

  // Reference duration card matches reference cost presentation without detailed-evidence expansion
  assert.match(html, /참고 공사기간/);
  assert.match(html, /표본 42건/);
  assert.match(html, /pf-cost-range/);
  assert.match(html, /30개월/);
  assert.match(html, /42개월/);
  assert.doesNotMatch(html, /상세 근거/);

  // Selected month row synchronized in monthly input tables
  assert.match(html, /data-month-row="2026-12" class="pf-selected"/);
});
