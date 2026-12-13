import assert from 'node:assert/strict';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { comparisonSchema, sessionSchema, type ReviewRequest, type Session } from '../src/contracts';
import {
  buildAssumptionDiff,
  formatComparisonDelta,
  formatComparisonEok,
} from '../src/features/scenario-comparison/comparison-diff';
import { ScenarioComparison } from '../src/features/scenario-comparison/ScenarioComparison';
import { reviewState } from '../src/state';

const snap = 'b'.repeat(64);
const hashA = '1'.repeat(64);
const hashB = '2'.repeat(64);

function makeRequest(overrides?: (req: Record<string, any>) => void): ReviewRequest {
  const req: Record<string, any> = {
    contract_version: 'x1-finance-input-1',
    model_version: 'dev1-v1',
    plan: {
      site_id: 'gocheok4',
      plan_id: 'plan-1',
      version: 1,
      source_version: 'v1',
      construction_basis: 'total_gfa_m2',
      construction_basis_area_m2: '100000',
      allocations: { general_sale: 500 },
      areas: {
        observed_total_gfa_m2: '100000',
        building_footprint_m2: '6500',
      },
    },
    scenario: {
      site_id: 'gocheok4',
      plan_id: 'plan-1',
      plan_version: 1,
      scenario_id: 'sc-1',
      version: 1,
      currency: 'KRW',
      construction_rate_krw_m2: '2000000',
      price_rows: [{ row_id: 'r1', type_id: '59A', units: 500, price_krw: 800000000 }],
      periods: ['2026-01', '2026-02', '2026-03'],
      receipt_weights: ['0.3', '0.3', '0.4'],
      payment_weights: ['0.4', '0.4', '0.2'],
      opening_cash_krw: 10000000000,
    },
    budget: {
      coverage: 'partial',
      base_evidence: {
        construction: { vat_basis: 'excluded', status: 'observed' },
      },
    },
    finance: {
      opening_cash: { value: 10000000000, status: 'assumed', unit: 'KRW' },
      cost_assumption: { mode: 'total', total: { value: 15000000000, unit: 'KRW', status: 'assumed', note: 'test', as_of: '2026-01-01' } },
      loan: { annual_rate_bps: { value: 550, unit: 'bps_per_year' }, terms_note: '기준 약정' },
      schedule: [],
    },
    semantic_scope: {
      cost_finance: {
        construction: { includes_finance: false, periods: ['2026-01', '2026-02', '2026-03'] },
      },
    },
    project_schedule: {
      construction_start: '2026-01',
      construction_end: '2026-03',
    },
  };
  overrides?.(req);
  return req as unknown as ReviewRequest;
}

function makeSession(
  id: string,
  req: ReviewRequest,
  inputHash: string,
  economics: {
    revenue: number;
    cost_before_finance: number;
    finance_cost: number;
    scoped_margin_before_finance: number;
    scoped_margin_after_finance: number;
    additional_funding_required: number;
    remaining_funds: number;
  },
  options: { calcState?: 'current' | 'stale' | 'error'; withPeriods?: boolean } = {},
): Session {
  const binding = {
    contract_version: req.contract_version,
    quantity_model_version: 'c1-v1',
    site_id: req.plan.site_id,
    plan_id: req.plan.plan_id,
    plan_version: req.plan.version,
    source_version: req.plan.source_version,
    scenario_id: req.scenario.scenario_id,
    scenario_version: req.scenario.version,
    model_version: req.model_version,
    quantity_hash: inputHash,
    scenario_hash: inputHash,
    input_hash: inputHash,
  };
  const axis = { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'test', next_action: 'inspect' };
  const result = options.withPeriods === false
    ? {
        status: 'blocked_missing_inputs',
        binding,
        economics: null,
        periods: null,
        reason: 'missing_opening_cash',
        missing_inputs: ['opening_cash'],
        scoped_metrics: {
          revenue: economics.revenue,
          cost_before_finance: economics.cost_before_finance,
          scoped_margin_before_finance: economics.scoped_margin_before_finance,
        },
      }
    : {
        status: 'calculated',
        binding,
        actual_project_verified: false,
        product_contract_approved: false,
        currency: 'KRW',
        period_unit: 'month',
        economics: {
          ...economics,
          construction_cost_coverage_ratio: { numerator: 2, denominator: 1 },
          construction_and_financing_cost_coverage_ratio: { numerator: 2, denominator: 1 },
        },
        periods: [
          { month: '2026-01', receipts: 100000000000, payments: 80000000000, interest_paid: 5000000000, fees_paid: 0, closing_cash: 25000000000, cash_deficit: 0 },
          { month: '2026-02', receipts: 150000000000, payments: 80000000000, interest_paid: 5000000000, fees_paid: 0, closing_cash: 90000000000, cash_deficit: 0 },
          { month: '2026-03', receipts: 150000000000, payments: 40000000000, interest_paid: 5000000000, fees_paid: 0, closing_cash: 195000000000, cash_deficit: 0 },
        ],
        pre_financing_summary: {
          maximum_cash_shortfall: 0,
          first_shortfall_month: null,
          max_shortfall_month: null,
          shortfall_months: 0,
        },
        closing_cash: 195000000000,
        maximum_cash_deficit: 0,
        no_modeled_cash_shortfall: true,
      };
  return sessionSchema.parse({
    session_id: id,
    event_version: 1,
    view: {
      contract_version: 'x1-session-candidate-1',
      revision: 1,
      request_sequence: 1,
      snapshot_id: snap,
      mode: 'recorded',
      source_state: 'ready',
      freshness: { retrieval: 'fixture', reference: 'fixture' },
      mapping: { site_id: 'gocheok4', site_version: 'v1', snapshot_id: snap, plan_site_id: 'gocheok4' },
      source: {
        contract_version: 'b1-data-v1',
        source: 'sites',
        source_version: 'v1',
        snapshot_id: snap,
        mode: 'recorded',
        state: 'ready',
        freshness: { retrieval: 'fixture', reference: 'fixture' },
        records: [{ site_id: 'gocheok4', version: 'v1', fields: { site_name: { value: '고척4재개발', evidence: { status: 'observed' } } } }],
      },
      request: req,
      calculation_state: options.calcState ?? 'current',
      calculation_error: null,
      screening_state: 'needs_data',
      screening: null,
      screening_mapping: null,
      screening_input: null,
      rule_id: null,
      legal_status: 'needs_expert',
      mapping_verified: false,
      finance_is_legal_approval: false,
      actual_project_verified: false,
      claim_boundary: {
        version: 'x1-claim-boundary-1',
        source_snapshot: snap,
        plan_version: req.plan.version,
        legal_rule_active: false,
        legal_threshold: null,
        source_state: 'ready',
        mode: 'recorded',
        usage_rights: 'fixture',
        axes: Object.fromEntries(
          ['catalog', 'official_identity', 'spatial', 'administrative_edition', 'legal_applicability', 'finance_input', 'scenario']
            .map(key => [key, axis]),
        ),
      },
      finance_safety: {
        version: 'x1-finance-safety-1',
        support: 'limited',
        reason: 'scenario_only_declared_scope',
        semantic_validation: 'not_assessed',
        unsupported: [],
        warnings: [],
        distribution_eligibility: 'not_assessed',
        actual_pf_eligibility: 'not_assessed',
        next_action: 'inspect',
      },
      result,
    },
  });
}

test('buildAssumptionDiff distinguishes unverified, identical, calculation inputs, reference metadata, and missing values', () => {
  const baseReq = makeRequest();

  // Unverified when baseline is missing — never claims identical.
  const unverified = buildAssumptionDiff({ baselineRequest: null, alternativeRequest: baseReq });
  assert.equal(unverified.state, 'unverified');

  // Preview before server comparison never claims all conditions are identical.
  const previewSame = buildAssumptionDiff({ baselineRequest: baseReq, alternativeRequest: structuredClone(baseReq) });
  assert.equal(previewSame.state, 'preview');
  assert.equal(previewSame.rows.length, 0);

  // Verified identical comparison returns state='verified' with empty rows.
  const verifiedSame = buildAssumptionDiff({ baselineRequest: baseReq, alternativeRequest: structuredClone(baseReq), changedInputPaths: [] });
  assert.equal(verifiedSame.state, 'verified');
  assert.equal(verifiedSame.rows.length, 0);

  // C2: Assumed total GFA changes are detected canonically.
  const assumedGfaBase = makeRequest(req => {
    req.plan.areas.observed_total_gfa_m2 = null;
    req.plan.areas.assumed_total_gfa_m2 = '95000';
  });
  const assumedGfaAlt = makeRequest(req => {
    req.plan.areas.observed_total_gfa_m2 = null;
    req.plan.areas.assumed_total_gfa_m2 = '104500';
  });
  const gfaDiff = buildAssumptionDiff({ baselineRequest: assumedGfaBase, alternativeRequest: assumedGfaAlt });
  const gfaRow = gfaDiff.rows.find(r => r.key === 'total_gfa');
  assert.ok(gfaRow);
  assert.equal(gfaRow.baseline, '95,000㎡');
  assert.equal(gfaRow.alternative, '104,500㎡');
  assert.equal(gfaRow.delta, '+9,500㎡ (+10.0%)');

  // C3: finance.schedule change is classified separately from finance.cost_assumption.
  const schedAlt = makeRequest(req => {
    req.finance.schedule = [{ month: '2026-01', interest_paid: { value: 100000000 }, fees_paid: { value: 0 } }];
  });
  const schedDiff = buildAssumptionDiff({ baselineRequest: baseReq, alternativeRequest: schedAlt });
  assert.ok(schedDiff.rows.some(r => r.key === 'finance_schedule' && r.label === '월별 이자·수수료 일정' && r.delta === '일정 변경'));
  assert.ok(!schedDiff.rows.some(r => r.key === 'finance_cost_assumption'));

  // Changed rate, price, reference rate, and missing -> present (must not treat missing as 0 or divide by 0).
  const altReq = makeRequest(req => {
    req.scenario.version = 2;
    req.scenario.construction_rate_krw_m2 = '2200000';
    req.scenario.price_rows = [{ row_id: 'r1', type_id: '59A', units: 500, price_krw: 850000000 }];
    req.finance.loan.annual_rate_bps = { value: 625, unit: 'bps_per_year' };
    req.p33_construction_total = { value: '220000000000', unit: 'KRW' };
  });
  const diff = buildAssumptionDiff({
    baselineRequest: baseReq,
    alternativeRequest: altReq,
    changedInputPaths: [
      'scenario.version',
      'scenario.construction_rate_krw_m2',
      'scenario.price_rows[0].price_krw',
      'finance.loan.annual_rate_bps.value',
      'p33_construction_total.value',
    ],
  });
  assert.equal(diff.state, 'verified');

  const rateRow = diff.rows.find(r => r.key === 'construction_rate');
  assert.ok(rateRow);
  assert.equal(rateRow.kind, 'input');
  assert.equal(rateRow.baseline, '2,000,000원/㎡');
  assert.equal(rateRow.alternative, '2,200,000원/㎡');
  assert.equal(rateRow.delta, '+200,000원/㎡ (+10.0%)');

  const totalRow = diff.rows.find(r => r.key === 'construction_total');
  assert.ok(totalRow);
  assert.equal(totalRow.baseline, '미확인');
  assert.equal(totalRow.alternative, '2,200억 원');
  assert.equal(totalRow.delta, '—');

  const priceRow = diff.rows.find(r => r.key.startsWith('price:r1'));
  assert.ok(priceRow);
  assert.equal(priceRow.label, '일반분양가 · 59A');
  assert.equal(priceRow.baseline, '8억 원');
  assert.equal(priceRow.alternative, '8.5억 원');
  assert.match(priceRow.delta, /\+0\.5억 원 \(\+6\.3%\)/);

  const refRateRow = diff.rows.find(r => r.key === 'ref_annual_rate');
  assert.ok(refRateRow);
  assert.equal(refRateRow.kind, 'reference');
  assert.equal(refRateRow.baseline, '5.50%');
  assert.equal(refRateRow.alternative, '6.25%');
  assert.equal(refRateRow.delta, '+0.75%p');

  // Must not expose raw JSON path strings.
  assert.ok(diff.rows.every(r => !r.label.includes('scenario.') && !r.label.includes('finance.')));
});

test('formatComparisonEok and formatComparisonDelta keep genuine zero distinct from missing values', () => {
  assert.equal(formatComparisonEok(null), '—');
  assert.equal(formatComparisonEok(0), '0');
  assert.equal(formatComparisonEok(400000000000), '4,000');
  assert.equal(formatComparisonDelta(null), '—');
  assert.equal(formatComparisonDelta(0), '0');
  assert.equal(formatComparisonDelta(25000000000), '+250');
  assert.equal(formatComparisonDelta(-15000000000), '−150');
});

test('ScenarioComparison renders redesigned full-width layout with targets, diff table, KPIs, visual bars, CashFlowChart, collapsible monthly detail, and decision link', () => {
  const baseReq = makeRequest();
  const altReq = makeRequest(req => {
    req.scenario.version = 2;
    req.scenario.construction_rate_krw_m2 = '2200000';
  });
  const baseEcon = {
    revenue: 400000000000,
    cost_before_finance: 200000000000,
    finance_cost: 15000000000,
    scoped_margin_before_finance: 200000000000,
    scoped_margin_after_finance: 185000000000,
    additional_funding_required: 0,
    remaining_funds: 185000000000,
  };
  const altEcon = {
    revenue: 400000000000,
    cost_before_finance: 220000000000,
    finance_cost: 15000000000,
    scoped_margin_before_finance: 180000000000,
    scoped_margin_after_finance: 165000000000,
    additional_funding_required: 0,
    remaining_funds: 165000000000,
  };
  const base = makeSession('base', baseReq, hashA, baseEcon);
  const alt = makeSession('alt', altReq, hashB, altEcon);
  const bBind = base.view.result!.binding;
  const aBind = alt.view.result!.binding;
  const cmp = comparisonSchema.parse({
    baseline: { session_id: 'base', event_version: 1 },
    alternative: { session_id: 'alt', event_version: 1 },
    comparison: {
      contract_version: 'x1-comparison-candidate-1',
      state: 'comparable',
      reason: null,
      pair_id: snap,
      currency: 'KRW',
      delta_definition: 'alternative_minus_baseline',
      metrics: {
        revenue: { baseline: baseEcon.revenue, alternative: altEcon.revenue, delta: 0, reason: null },
        cost_before_finance: { baseline: baseEcon.cost_before_finance, alternative: altEcon.cost_before_finance, delta: 20000000000, reason: null },
        finance_cost: { baseline: baseEcon.finance_cost, alternative: altEcon.finance_cost, delta: 0, reason: null },
        scoped_margin_before_finance: { baseline: baseEcon.scoped_margin_before_finance, alternative: altEcon.scoped_margin_before_finance, delta: -20000000000, reason: null },
        scoped_margin_after_finance: { baseline: baseEcon.scoped_margin_after_finance, alternative: altEcon.scoped_margin_after_finance, delta: -20000000000, reason: null },
        additional_funding_required: { baseline: 0, alternative: 0, delta: 0, reason: null },
        remaining_funds: { baseline: baseEcon.remaining_funds, alternative: altEcon.remaining_funds, delta: -20000000000, reason: null },
        pre_financing_max_cash_shortfall: { baseline: 0, alternative: 0, delta: 0, reason: null },
        closing_cash: { baseline: 195000000000, alternative: 175000000000, delta: -20000000000, reason: null },
        maximum_cash_deficit: { baseline: 0, alternative: 0, delta: 0, reason: null },
      },
      periods: [
        {
          month: '2026-01',
          metrics: {
            receipts: { baseline: 100000000000, alternative: 100000000000, delta: 0, reason: null },
            payments: { baseline: 80000000000, alternative: 90000000000, delta: 10000000000, reason: null },
            project_cf: { baseline: 20000000000, alternative: 10000000000, delta: -10000000000, reason: null },
            financing_cf: { baseline: -5000000000, alternative: -5000000000, delta: 0, reason: null },
            closing_cash: { baseline: 25000000000, alternative: 15000000000, delta: -10000000000, reason: null },
            interest_paid: { baseline: 5000000000, alternative: 5000000000, delta: 0, reason: null },
            fees_paid: { baseline: 0, alternative: 0, delta: 0, reason: null },
          },
        },
      ],
      changed_input_paths: ['scenario.version', 'scenario.construction_rate_krw_m2'],
      identities: [
        { binding: bBind, revision: 1, request_sequence: 1, source_snapshot: snap },
        { binding: aBind, revision: 1, request_sequence: 1, source_snapshot: snap },
      ],
      scope: 'scenario_only',
      legal_status: 'needs_expert',
    },
  }).comparison;

  const html = renderToStaticMarkup(createElement(ScenarioComparison, {
    comparison: cmp,
    baseline: base,
    baselineRequest: baseReq,
    alternative: alt,
    reviewLabel: '고척4재개발',
    ready: true,
    baselineConfigured: true,
    onCompare() {},
    onEstablishBaseline() {},
    onInputs() {},
    onOpenCashflow() {},
    onOpenSpatial() {},
    onOpenDecision() {},
  }));

  // 1. Target identity uses version info without internal run hashes or misleading baseline navigation (C4).
  assert.match(html, /시나리오 v1/);
  assert.match(html, /시나리오 v2/);
  assert.doesNotMatch(html, /Run #111111/);
  assert.doesNotMatch(html, /조건 확인 →/);
  assert.match(html, /현재 조건으로 기준안 갱신/);
  assert.match(html, /사업성 조건 →/);
  assert.match(html, /자금 일정 →/);
  assert.match(html, /물량 편집 →/);

  // 2. Changed assumptions section shows only differing assumptions with actual values.
  assert.match(html, /주요 변경 조건/);
  assert.match(html, /공사비 단가/);
  assert.match(html, /2,000,000원\/㎡/);
  assert.match(html, /2,200,000원\/㎡/);
  assert.match(html, /\+200,000원\/㎡ \(\+10\.0%\)/);

  // 3. No standalone KPI cards (C5); labels in 억 원 with exact KRW tooltips.
  assert.doesNotMatch(html, /pf-cmp-kpi/);
  assert.match(html, /단위: 억 원/);
  assert.match(html, /비교 결과 · 억 원/);
  assert.match(html, /<th scope="col">증감<\/th>/);
  assert.doesNotMatch(html, /차이 \(대안 − 기준안\)/);
  assert.doesNotMatch(html, /기준안과 대안 비교 \(원\)/);
  assert.match(html, /title="220,000,000,000원"/);

  // 4. Visual comparisons & collapsible monthly detail.
  assert.match(html, /사업수지 비교/);
  assert.match(html, /자금수지 비교/);
  assert.match(html, /<details class="pf-cmp-disclosure"><summary>월별 비교 상세 \(1개월 · 억 원\)<\/summary>/);
  assert.match(html, /계산 범위 및 유의사항/);
  assert.match(html, /검토 판단 기록 →/);

  // 5. No duplicated assumption editor controls.
  assert.doesNotMatch(html, /<input /);
  assert.doesNotMatch(html, /<select /);
});

test('ScenarioComparison hides stale results when draftBlocked or comparison is null, and shows cashflow CTA when periods are missing', () => {
  const baseReq = makeRequest();
  const base = makeSession('base', baseReq, hashA, {
    revenue: 400000000000, cost_before_finance: 200000000000, finance_cost: 15000000000,
    scoped_margin_before_finance: 200000000000, scoped_margin_after_finance: 185000000000,
    additional_funding_required: 0, remaining_funds: 185000000000,
  }, { withPeriods: false });
  const alt = makeSession('alt', baseReq, hashB, {
    revenue: 400000000000, cost_before_finance: 200000000000, finance_cost: 15000000000,
    scoped_margin_before_finance: 200000000000, scoped_margin_after_finance: 185000000000,
    additional_funding_required: 0, remaining_funds: 185000000000,
  }, { calcState: 'stale' });

  const staleHtml = renderToStaticMarkup(createElement(ScenarioComparison, {
    comparison: null,
    baseline: base,
    baselineRequest: baseReq,
    alternative: alt,
    draftBlocked: true,
    ready: false,
    baselineConfigured: true,
    onCompare() {},
  }));
  assert.match(staleHtml, /적용되지 않은 입력 변경이 있습니다/);
  assert.match(staleHtml, /주요 변경 조건 미리보기/);
  assert.match(staleHtml, /확인된 주요 변경 조건 없음/);
  assert.doesNotMatch(staleHtml, /변경된 조건 없음/);
  assert.doesNotMatch(staleHtml, /비교 결과 · 억 원/);
});

test('buildAssumptionDiff ignores empty representation differences and avoids misleading unset-to-unset rows', () => {
  const baseReq = makeRequest(req => {
    req.scenario.periods = [];
    req.scenario.receipt_weights = [];
    req.scenario.payment_weights = [];
    req.finance.cost_assumption = { mode: 'unknown' };
    req.finance.schedule = [];
  });
  const altReq = makeRequest(req => {
    req.scenario.periods = [];
    req.scenario.receipt_weights = [null, ''];
    req.scenario.payment_weights = undefined;
    req.finance.cost_assumption = undefined;
    req.finance.schedule = [{ month: '2026-01', interest_paid: { value: null }, fees_paid: { value: null } }];
  });
  const diff = buildAssumptionDiff({ baselineRequest: baseReq, alternativeRequest: altReq });
  assert.equal(diff.rows.length, 0);
});

test('ScenarioComparison shows partial badge, accurate suppression reasons, baseline choices, and hides misleading basis details when basis matches', () => {
  const baseReq = makeRequest(req => { req.scenario.periods = ['2026-01', '2026-02', '2026-03']; });
  const altReq = makeRequest(req => {
    req.plan.version = 2;
    req.scenario.plan_version = 2;
    req.scenario.version = 2;
    req.scenario.periods = ['2026-01', '2026-02', '2026-03', '2026-04'];
    req.scenario.construction_rate_krw_m2 = '2200000';
  });
  const baseEcon = {
    revenue: 400000000000, cost_before_finance: 200000000000, finance_cost: 15000000000,
    scoped_margin_before_finance: 200000000000, scoped_margin_after_finance: 185000000000,
    additional_funding_required: 0, remaining_funds: 185000000000,
  };
  const altEcon = {
    revenue: 400000000000, cost_before_finance: 220000000000, finance_cost: 15000000000,
    scoped_margin_before_finance: 180000000000, scoped_margin_after_finance: 165000000000,
    additional_funding_required: 0, remaining_funds: 165000000000,
  };
  const base = makeSession('base', baseReq, hashA, baseEcon);
  const alt = makeSession('alt', altReq, hashB, altEcon);
  const bBind = base.view.result!.binding;
  const aBind = alt.view.result!.binding;
  const partialCmp = comparisonSchema.parse({
    baseline: { session_id: 'base', event_version: 1 },
    alternative: { session_id: 'alt', event_version: 1 },
    comparison: {
      contract_version: 'x1-comparison-candidate-1',
      state: 'comparable',
      reason: null,
      pair_id: snap,
      currency: 'KRW',
      delta_definition: 'alternative_minus_baseline',
      metrics: {
        revenue: { baseline: baseEcon.revenue, alternative: altEcon.revenue, delta: 0, reason: null },
        cost_before_finance: { baseline: baseEcon.cost_before_finance, alternative: altEcon.cost_before_finance, delta: 20000000000, reason: null },
        finance_cost: { baseline: null, alternative: null, delta: null, reason: 'missing_or_invalid_numeric_value' },
        scoped_margin_before_finance: { baseline: baseEcon.scoped_margin_before_finance, alternative: altEcon.scoped_margin_before_finance, delta: -20000000000, reason: null },
        scoped_margin_after_finance: { baseline: null, alternative: null, delta: null, reason: 'missing_or_invalid_numeric_value' },
        additional_funding_required: { baseline: null, alternative: null, delta: null, reason: 'missing_or_invalid_numeric_value' },
        remaining_funds: { baseline: null, alternative: null, delta: null, reason: 'missing_or_invalid_numeric_value' },
        pre_financing_max_cash_shortfall: { baseline: null, alternative: null, delta: null, reason: 'incompatible_periods' },
        closing_cash: { baseline: null, alternative: null, delta: null, reason: 'incompatible_periods' },
        maximum_cash_deficit: { baseline: null, alternative: null, delta: null, reason: 'incompatible_periods' },
      },
      independent_values: {
        baseline: { ...baseEcon, finance_cost: null, scoped_margin_after_finance: null, additional_funding_required: null, remaining_funds: null, pre_financing_max_cash_shortfall: 0, closing_cash: 195000000000, maximum_cash_deficit: 0 },
        alternative: { ...altEcon, finance_cost: null, scoped_margin_after_finance: null, additional_funding_required: null, remaining_funds: null, pre_financing_max_cash_shortfall: 0, closing_cash: 175000000000, maximum_cash_deficit: 0 },
      },
      periods: [],
      changed_input_paths: ['plan.version', 'scenario.periods', 'scenario.construction_rate_krw_m2'],
      identities: [
        { binding: bBind, revision: 1, request_sequence: 1, source_snapshot: snap },
        { binding: aBind, revision: 1, request_sequence: 1, source_snapshot: snap },
      ],
      scope: 'scenario_only',
      legal_status: 'needs_expert',
    },
  });

  // matchesComparison accepts suppressed monthly periods when both runs have periods.
  assert.equal(reviewState.currentComparison(partialCmp, base, alt)?.state, 'comparable');

  const html = renderToStaticMarkup(createElement(ScenarioComparison, {
    comparison: partialCmp.comparison,
    baseline: base,
    baselineRequest: baseReq,
    baselineOptions: [
      { key: 'saved', label: '저장된 기준안', planVersion: 1, scenarioVersion: 1, scopeNote: '개발안·재무 입력' },
      { key: 'initial', label: '보존된 개발안', planVersion: 1, scenarioVersion: 1, scopeNote: '개발안 물량 기준' },
    ],
    selectedBaselineKey: 'saved',
    onSelectBaseline() {},
    alternative: alt,
    ready: true,
    baselineConfigured: true,
    onCompare() {},
  }));

  assert.match(html, /부분 비교 · 확인된 지표 기준/);
  assert.match(html, /사업기간 불일치로 월별 비교 제외/);
  assert.match(html, /금융비용 미확인/);
  assert.match(html, /저장된 기준안 v1/);
  assert.match(html, /보존된 개발안 v1/);
  const interestRow = html.match(/<th scope="row">누적 지급 이자<\/th>((?:<td[^>]*>.*?<\/td>){3})/)?.[1];
  assert.ok(interestRow);
  assert.match(interestRow, /<span[^>]*>—<\/span>/);
  const financeBar = html.match(/<div class="pf-economics-row"><div class="pf-cmp-bar-title"><strong>금융비용<\/strong>.*?(?=<div class="pf-economics-row">)/)?.[0];
  assert.ok(financeBar);
  assert.doesNotMatch(financeBar, /<i class="(?:base|alt)"/);
  assert.doesNotMatch(html, /<select /);

  // Blocked by incompatible_definition_unit_or_horizon when construction basis & area match must NOT show misleading basis detail.
  const blockedHtml = renderToStaticMarkup(createElement(ScenarioComparison, {
    comparison: {
      contract_version: 'x1-comparison-candidate-1',
      state: 'not_comparable',
      reason: 'incompatible_definition_unit_or_horizon',
      pair_id: null,
      metrics: null,
      periods: null,
      scope: 'scenario_only',
      legal_status: 'needs_expert',
    },
    baseline: base,
    baselineRequest: baseReq,
    alternative: alt,
    ready: true,
    baselineConfigured: true,
    onCompare() {},
  }));
  assert.doesNotMatch(blockedHtml, /공사비 기준면적 불일치 상세/);
});
