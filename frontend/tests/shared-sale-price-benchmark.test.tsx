import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import TestRenderer, { act } from 'react-test-renderer';
import {
  formatCompactSalePrice,
  salePriceRowProvenance,
  salePriceTypeReference,
} from '../src/features/finance/price-adoption';
import { geographicMarketSchema } from '../src/features/market/geographic-contract';
import { HousingPrices } from '../src/features/finance/HousingPrices';
import { HousingTypesTable } from '../src/features/spatial-studio/HousingTypesTable';
import {
  baselineRiskValue,
  matchesRiskGroup,
  priceRowOptions,
  riskCapabilities,
  salePriceScope,
} from '../src/features/risk/risk-contract';
import { RiskWorkspace } from '../src/features/risk/RiskWorkspace';
import { reviewState } from '../src/state';
import type { ReviewRequest, Session } from '../src/contracts';

function makeRequest(overrides: Partial<ReviewRequest> = {}): ReviewRequest {
  return {
    contract_version: 'dev1-financial-2.0',
    model_version: 'dev1-monthly-2.0',
    plan: {
      site_id: 'site-1',
      plan_id: 'plan-1',
      version: 1,
      source_version: 'v1',
      products: [
        { type_id: '59A', units: 120, allocation: 'general_sale', private_m2: '59.9' },
        { type_id: '84A', units: 180, allocation: 'general_sale', private_m2: '84.9' },
        { type_id: '114A', units: 40, allocation: 'general_sale', private_m2: '114.5' },
      ],
      areas: {},
    },
    scenario: {
      site_id: 'site-1',
      plan_id: 'plan-1',
      scenario_id: 'scen-1',
      version: 1,
      plan_version: 1,
      construction_rate_krw_m2: '8500000',
      periods: null,
      price_rows: [
        { row_id: 'r-59', type_id: '59A', units: 120, price_krw: 850_000_000, floor: '미지정' },
        { row_id: 'r-84', type_id: '84A', units: 180, price_krw: 1_120_000_000, floor: '미지정' },
        { row_id: 'r-114', type_id: '114A', units: 40, price_krw: null, floor: '미지정' },
      ],
    },
    budget: {
      scope_note: 'test',
      coverage: 'partial',
      base_evidence: {
        general_sale: { status: 'assumed', as_of: '2026-10-31', vat_basis: 'not_applicable' },
        construction: { status: 'assumed', as_of: '2026-10-31', vat_basis: 'excluded' },
      },
      revenues: {},
      costs: {},
    },
    finance: { loan: { interest_mode: 'explicit_schedule' } },
    sale_price_benchmarks: {
      benchmark_version: 'urf-sale-price-benchmark-v1',
      rows: {
        'r-59': {
          row_id: 'r-59',
          type_id: '59A',
          private_m2: '59.9',
          resolved_price_krw: 850_000_000,
          source_classification: 'official_project_sale_notice',
          value_kind: 'observed',
          source_date: '2026-09-15',
        },
        'r-84': {
          row_id: 'r-84',
          type_id: '84A',
          private_m2: '84.9',
          resolved_price_krw: 1_120_000_000,
          source_classification: 'comparable_new_apartment_transactions',
          value_kind: 'market_assumed',
          source_date: '2026-10-31',
          geographic_scope: { region: '서울특별시 동작구' },
          transaction_count: 15,
          complex_count: 5,
          supporting_distribution_krw: { q1: 1_050_000_000, median: 1_120_000_000, q3: 1_180_000_000 },
          uniform_across_floors: true,
        },
      },
    },
    ...overrides,
  } as unknown as ReviewRequest;
}

function makeSession(request: ReviewRequest, scopedMetrics: Record<string, number> | null = { cost_before_finance: 170_000_000_000 }): Session {
  const hash = 'a'.repeat(64);
  return {
    session_id: 's'.repeat(32),
    event_version: 1,
    view: {
      contract_version: 'x1-session-candidate-1',
      revision: 1,
      request_sequence: 1,
      snapshot_id: hash,
      mode: 'recorded',
      source_state: 'partial',
      freshness: { retrieval: 'recorded', reference: 'unverified' },
      mapping: { site_id: 'site-1', site_version: hash, snapshot_id: hash, plan_site_id: 'site-1' },
      source: { snapshot_id: hash, state: 'partial', mode: 'recorded', source_version: 'v1', records: [] },
      request,
      result: scopedMetrics
        ? {
            status: 'blocked_missing_inputs',
            currency: 'KRW',
            binding: {
              contract_version: 'dev1-financial-2.0', quantity_model_version: 'c1-1',
              site_id: 'site-1', plan_id: 'plan-1', plan_version: 1, source_version: 'v1',
              scenario_id: 'scen-1', scenario_version: 1, model_version: 'dev1-monthly-2.0',
              quantity_hash: hash, scenario_hash: hash, input_hash: hash,
            },
            economics: null,
            periods: null,
            scoped_metrics: scopedMetrics,
          }
        : null,
      calculation_state: 'current',
      calculation_status: 'partially_calculated',
      calculation_error: null,
    },
  } as unknown as Session;
}

test('salePriceRowProvenance and salePriceTypeReference classify official, market-assumed, manual, and unresolved prices', () => {
  const req = makeRequest();
  const p59 = salePriceRowProvenance(req, 'r-59', 850_000_000);
  assert.equal(p59.label, '공식 분양가');
  assert.equal(p59.kind, 'official');

  const p84 = salePriceRowProvenance(req, 'r-84', 1_120_000_000);
  assert.equal(p84.label, '시장 기반 가정');
  assert.equal(p84.kind, 'market_assumed');
  assert.match(p84.detail ?? '', /서울특별시 동작구/);
  assert.match(p84.detail ?? '', /5개 단지/);
  assert.match(p84.detail ?? '', /동일 주택형 층별 균일 가정/);

  // Manual edit changes price -> classified as 직접 입력
  const p84Manual = salePriceRowProvenance(req, 'r-84', 1_200_000_000);
  assert.equal(p84Manual.label, '직접 입력');
  assert.equal(p84Manual.kind, 'user_entered');

  const p114 = salePriceRowProvenance(req, 'r-114', null);
  assert.equal(p114.label, '가격 미확인');
  assert.equal(p114.kind, 'unresolved');

  assert.deepEqual(salePriceTypeReference(req, '59A'), { priceText: '8.5억', label: '공식 분양가' });
  assert.deepEqual(salePriceTypeReference(req, '84A'), { priceText: '11.2억', label: '시장 기반 가정' });
  assert.deepEqual(salePriceTypeReference(req, '114A'), { priceText: '미확인', label: '가격 미확인' });
  assert.equal(formatCompactSalePrice(850_000_000), '8.5억');
});

test('HousingTypesTable renders compact 참고 분양가 column and HousingPrices renders badges and refresh button', () => {
  const req = makeRequest();
  let spatialTree!: TestRenderer.ReactTestRenderer;
  act(() => {
    spatialTree = TestRenderer.create(
      React.createElement(HousingTypesTable, {
        id: 'housing-test',
        products: [
          { id: '59A', sourceTypeId: '59A', units: '120', private_m2: '59.9', common_m2: '', other_common_m2: '' },
          { id: '114A', sourceTypeId: '114A', units: '40', private_m2: '114.5', common_m2: '', other_common_m2: '' },
        ],
        baseProducts: [],
        rawProducts: [],
        aggregateGeneralSale: '',
        observedTotalUnits: null,
        observedTotalProvenance: '미확인',
        member: '',
        rental: '',
        locked: false,
        priceReferenceByType: {
          '59A': salePriceTypeReference(req, '59A'),
          '114A': salePriceTypeReference(req, '114A'),
        },
        onProductsChange: () => {},
        onGeneralSaleChange: () => {},
        onMemberChange: () => {},
        onRentalChange: () => {},
      }),
    );
  });
  const spatialText = JSON.stringify(spatialTree.toJSON());
  assert.match(spatialText, /참고 분양가/);
  assert.match(spatialText, /8\.5억/);
  assert.match(spatialText, /공식 분양가/);
  assert.match(spatialText, /가격 미확인/);

  let refreshed = false;
  let financeTree!: TestRenderer.ReactTestRenderer;
  act(() => {
    financeTree = TestRenderer.create(
      React.createElement(HousingPrices, {
        request: req,
        locked: false,
        onDirty: () => {},
        onApply: async () => {},
        onRefreshBenchmarks: async () => { refreshed = true; },
      }),
    );
  });
  const financeText = JSON.stringify(financeTree.toJSON());
  assert.match(financeText, /시장 기반 가정/);
  assert.doesNotMatch(financeText, /시장 기준가 새로고침/);
  assert.match(financeText, /전용면적/);
  assert.equal(financeTree.root.findAllByType('input').length, 0);
  const editBtn = financeTree.root.findAllByType('button').find(b => b.children.includes('가격 수정'));
  assert.ok(editBtn);
  act(() => { editBtn.props.onClick(); });
  assert.match(JSON.stringify(financeTree.toJSON()), /시장 기준가 새로고침/);
  const refreshBtn = financeTree.root.findAllByType('button').find(b => b.children.includes('시장 기준가 새로고침'));
  assert.ok(refreshBtn);
  act(() => { refreshBtn.props.onClick(); });
  assert.equal(refreshed, true);
});

test('riskCapabilities and RiskWorkspace promote 1D analysis when only construction cost is available', () => {
  const origFull = reviewState.currentResult;
  const origScoped = reviewState.currentScopedResult;
  try {
    (reviewState as any).currentResult = () => null;
    (reviewState as any).currentScopedResult = (s: Session | null) => s?.view.result ?? null;

    const costOnlyReq = makeRequest({
      scenario: {
        site_id: 'site-1', plan_id: 'plan-1', scenario_id: 'scen-1', version: 1, plan_version: 1,
        construction_rate_krw_m2: '8500000', periods: null, price_rows: null,
      },
    });
    const session = makeSession(costOnlyReq, { cost_before_finance: 170_000_000_000 });
    const caps = riskCapabilities(session);
    assert.equal(caps.supportedMode, 'construction_only');
    assert.equal(caps.state, 'partial');
    assert.equal(caps.badge, '부분 분석 가능');
    assert.equal(caps.canRun1D, true);
    assert.equal(caps.canRun2D, false);

    // Sale-only mode
    const saleOnlyReq = makeRequest({
      scenario: {
        site_id: 'site-1', plan_id: 'plan-1', scenario_id: 'scen-1', version: 1, plan_version: 1,
        construction_rate_krw_m2: null, periods: null,
        price_rows: [{ row_id: 'r-59', type_id: '59A', units: 120, price_krw: 850_000_000, floor: '미지정' }],
      },
    });
    const saleCaps = riskCapabilities(makeSession(saleOnlyReq, { revenue: 102_000_000_000 }));
    assert.equal(saleCaps.supportedMode, 'sale_only');
    assert.equal(saleCaps.state, 'partial');
    assert.equal(saleCaps.canRun1D, true);
    assert.equal(saleCaps.canRun2D, false);

    // Full 2D mode
    const bothCaps = riskCapabilities(makeSession(makeRequest(), { revenue: 100, cost_before_finance: 80 }));
    assert.equal(bothCaps.supportedMode, '2d');
    assert.equal(bothCaps.canRun2D, true);

    // Render RiskWorkspace in construction_only mode with a mocked baseline -> 1D promoted to primary
    const fakeApi = {
      riskBaseline: async () => ({
        session_id: session.session_id,
        event_version: session.event_version,
        run_id: 'f'.repeat(64),
        run: {
          binding: session.view.result!.binding,
          mapping: session.view.mapping,
          revision: 1,
          request_sequence: 1,
          source_snapshot: session.view.snapshot_id,
          source_mode: 'recorded',
          comparison_basis: { coverage: 'partial' },
        },
      }),
    } as unknown as Parameters<typeof RiskWorkspace>[0]['api'];

    let riskTree!: TestRenderer.ReactTestRenderer;
    act(() => {
      riskTree = TestRenderer.create(React.createElement(RiskWorkspace, { api: fakeApi, session }));
    });
    const riskText = JSON.stringify(riskTree.toJSON());
    assert.match(riskText, /부분 분석 가능/);
    assert.doesNotMatch(riskText, /분양가 \\\\ 공사비/);

    // C3: unverified_restored benchmark stays classified as 시장 기반 가정 (never 직접 입력)
    const unverifiedReq = makeRequest({
      sale_price_benchmarks: {
        benchmark_version: 'urf-sale-price-benchmark-v1',
        rows: {
          'r-84': {
            row_id: 'r-84',
            resolved_price_krw: 1_120_000_000,
            value_kind: 'market_assumed',
            eligibility_status: 'unverified_restored',
            stale: true,
          },
        },
      },
    } as unknown as Partial<ReviewRequest>);
    const restoredProv = salePriceRowProvenance(unverifiedReq, 'r-84', 1_120_000_000);
    assert.equal(restoredProv.label, '시장 기반 가정');
    assert.match(restoredProv.detail ?? '', /저장본 복원/);
  } finally {
    (reviewState as any).currentResult = origFull;
    (reviewState as any).currentScopedResult = origScoped;
  }
});

test('expanded L2-L4 references display as 참고 분양가 in Spatial, adopt button in Finance, and opt-in 2D toggle in Risk', () => {
  const origFull = reviewState.currentResult;
  const origScoped = reviewState.currentScopedResult;
  try {
    (reviewState as any).currentResult = () => null;
    (reviewState as any).currentScopedResult = (s: Session | null) => s?.view.result ?? null;

    const reqWithExpanded = makeRequest({
      scenario: {
        site_id: 'site-1', plan_id: 'plan-1', scenario_id: 'scen-1', version: 1, plan_version: 1,
        construction_rate_krw_m2: '8500000', periods: null,
        price_rows: [
          { row_id: 'r-84', type_id: '84A', units: 100, price_krw: null, floor: '미지정' },
        ],
      },
      sale_price_benchmarks: {
        benchmark_version: 'urf-sale-price-benchmark-v1',
        rows: {},
        references: {
          'r-84': {
            row_id: 'r-84',
            type_id: '84A',
            resolved_price_krw: 850_000_000,
            benchmark_level: 'L3',
            source_classification: 'comparable_expanded_age_transactions',
            value_kind: 'market_assumed',
            eligibility_status: 'reference_only',
            source_date: '2026-10-31',
            source_edition: 'molit:ed-2026-10',
            geographic_scope: { region: '서울특별시 동작구', area_band_m2: [80, 85], area_band_width_m2: 5 },
            temporal_scope: { building_age_years: [0, 10] },
            transaction_count: 12,
            complex_count: 4,
            supporting_distribution_krw: { q1: 810_000_000, median: 850_000_000, q3: 900_000_000 },
          },
        },
      },
    } as unknown as Partial<ReviewRequest>);

    // Case 16: Spatial distinguishes reference-only L2-L4 as 참고 분양가
    assert.deepEqual(salePriceTypeReference(reqWithExpanded, '84A'), { priceText: '8.5억', label: '참고 분양가' });

    // Finance shows concise Korean evidence (no L1-L4 code) + explicit adopt button bound to displayed reference (C3)
    let adoptedArgs: { rowId: string; price: number; level: string | null | undefined; edition: string | null | undefined } | null = null;
    let financeTree!: TestRenderer.ReactTestRenderer;
    act(() => {
      financeTree = TestRenderer.create(
        React.createElement(HousingPrices, {
          request: reqWithExpanded,
          locked: false,
          onDirty: () => {},
          onApply: async () => {},
          onAdoptBenchmarkReference: async (rowId, ref) => {
            adoptedArgs = { rowId, price: ref.resolved_price_krw, level: ref.benchmark_level, edition: ref.source_edition };
          },
        }),
      );
    });
    const financeText = JSON.stringify(financeTree.toJSON());
    assert.match(financeText, /참고 분양가/);
    assert.match(financeText, /8\.5억/);
    assert.match(financeText, /준공 0–10년/);
    assert.match(financeText, /전용 80–85㎡/);
    assert.match(financeText, /거래 12건/);
    assert.match(financeText, /4개 단지/);
    assert.doesNotMatch(financeText, /\bL3\b/);
    const adoptBtn = financeTree.root.findAllByType('button').find(b => b.children.includes('참고 분양가 채택'));
    assert.ok(adoptBtn);
    act(() => { adoptBtn.props.onClick({ preventDefault: () => {} }); });
    assert.deepEqual(adoptedArgs, { rowId: 'r-84', price: 850_000_000, level: 'L3', edition: 'molit:ed-2026-10' });

    // Risk: without opt-in -> construction_only (cannot run 2D); with opt-in -> 2D enabled!
    const session = makeSession(reqWithExpanded, { cost_before_finance: 170_000_000_000 });
    const capsOff = riskCapabilities(session, { useExpandedSaleReferences: false });
    assert.equal(capsOff.supportedMode, 'construction_only');
    assert.equal(capsOff.canRun2D, false);
    assert.equal(capsOff.expandedReferences.length, 1);

    const capsOn = riskCapabilities(session, { useExpandedSaleReferences: true });
    assert.equal(capsOn.supportedMode, '2d');
    assert.equal(capsOn.canRun2D, true);
    assert.equal(capsOn.usingExpandedReferences, true);

    // C4: Temporary price rows (studio-0) work for 1D target selection & baseline extraction when scenario.price_rows is null
    const noRowsReq = makeRequest({
      plan: {
        site_id: 'site-1', plan_id: 'plan-1', version: 1, reference_date: '2026-10-31',
        products: [{ type_id: '84A', allocation: 'general_sale', units: 100, private_m2: '84.9' }],
      },
      scenario: {
        site_id: 'site-1', plan_id: 'plan-1', scenario_id: 'scen-1', version: 1, plan_version: 1,
        construction_rate_krw_m2: '8500000', periods: null, price_rows: null,
      },
      sale_price_benchmarks: {
        benchmark_version: 'urf-sale-price-benchmark-v1',
        rows: {},
        references: {
          'studio-0': {
            row_id: 'studio-0',
            type_id: '84A',
            resolved_price_krw: 850_000_000,
            benchmark_level: 'L3',
            source_classification: 'comparable_expanded_age_transactions',
            value_kind: 'market_assumed',
            eligibility_status: 'reference_only',
            source_edition: 'molit:ed-2026-10',
          },
        },
      },
    } as unknown as Partial<ReviewRequest>);
    const noRowsSession = makeSession(noRowsReq, { cost_before_finance: 170_000_000_000 });
    assert.deepEqual(priceRowOptions(noRowsSession, { useExpandedSaleReferences: false }), []);
    assert.deepEqual(priceRowOptions(noRowsSession, { useExpandedSaleReferences: true }), [
      { row_id: 'studio-0', label: '84A · 미지정 · 100세대' },
    ]);
    assert.equal(baselineRiskValue(noRowsSession, 'sale_price', 'studio-0', { useExpandedSaleReferences: true }), 850_000_000);
    assert.match(salePriceScope(noRowsSession, 'studio-0', { useExpandedSaleReferences: true }), /studio-0.*100세대/);

    // C5.2: matchesRiskGroup validates mode consistency & analytical baseline metrics (partial & full)
    const basis = {
      currency: 'KRW' as const, periods: ['2026-11'], plan_id: 'plan-1', scenario_id: 'scen-1',
      reference_date: '2026-10-31', model: 'dev1', contract: 'c1', scope_note: 's',
      quantity_definition: { scope: undefined, area_unit: undefined, area_partition: undefined, construction_basis: undefined, source_version: 'v1' },
      base_definitions: { general_sale: ['2026-10-31', 'not_applicable'] as [string, string] },
      stream_definitions: { revenues: {}, costs: {} },
      borrower: null, purpose: null, interest_mode: 'explicit_schedule',
      coverage: 'partial' as const, semantic_scope: null,
    };
    const fullReq = {
      ...reqWithExpanded,
      plan: { ...reqWithExpanded.plan, reference_date: '2026-10-31' },
      model_version: 'dev1', contract_version: 'c1',
      budget: {
        scope_note: 's', coverage: 'partial',
        base_evidence: { general_sale: { as_of: '2026-10-31', vat_basis: 'not_applicable' } },
        revenues: {}, costs: {},
      },
      finance: { loan: { interest_mode: 'explicit_schedule' } },
      scenario: { ...reqWithExpanded.scenario, periods: ['2026-11'] },
    } as unknown as ReviewRequest;
    const matchSession = makeSession(fullReq, { cost_before_finance: 170_000_000_000 });
    const runObj = {
      binding: matchSession.view.result!.binding,
      mapping: matchSession.view.mapping,
      revision: 1, request_sequence: 1,
      source_snapshot: matchSession.view.snapshot_id,
      source_mode: 'recorded' as const,
      comparison_basis: basis,
    };
    const riskBaseline = {
      session_id: matchSession.session_id,
      event_version: matchSession.event_version,
      run_id: 'e'.repeat(64),
      run: runObj,
    };
    const mkMetric = (b: number, a: number) => ({ baseline: b, alternative: a, delta: a - b, reason: null });
    const missingMetric = { baseline: null, alternative: null, delta: null, reason: 'missing_or_invalid_numeric_value' };
    const req1D = {
      operation_id: 'op-1d', variable: 'sale_price' as const, values: [900_000_000], goal: null,
      row_id: 'r-84', use_expanded_sale_references: true,
    };
    // Partial analytical baseline (monthly_deficits = [])
    const partialGroup = {
      baseline: riskBaseline, operation_id: 'op-1d', variable: 'sale_price' as const, goal: null,
      scope: 'scenario_only' as const, row_id: 'r-84',
      target_row: { row_id: 'r-84', type_id: '84A', floor: '미지정', units: 100 },
      reference_assumptions: {
        mode: 'risk_expanded_sale_benchmark' as const, isolated_from_finance: true as const,
        applied_rows: [{ row_id: 'r-84', type_id: '84A', resolved_price_krw: 850_000_000 }],
      },
      state: 'finished' as const, boundary_candidate: null,
      points: [{
        value: 900_000_000, baseline_value: 850_000_000, unit: 'KRW/unit' as const,
        state: 'calculated' as const, reason: null, run_id: '1'.repeat(64), run: runObj,
        metrics: {
          scoped_margin_after_finance: missingMetric, maximum_cash_deficit: missingMetric,
          revenue: mkMetric(85_000_000_000, 90_000_000_000),
          first_shortfall_month: { baseline: null, alternative: null },
          first_shortfall_status: { baseline: 'not_calculated' as const, alternative: 'not_calculated' as const },
        },
        monthly_deficits: [],
      }],
    };
    assert.equal(matchesRiskGroup(partialGroup, riskBaseline, matchSession, req1D), true);
    // Rejects when caller did NOT request expanded references
    assert.equal(matchesRiskGroup(partialGroup, riskBaseline, matchSession, { ...req1D, use_expanded_sale_references: false }), false);
    // Fully calculable analytical baseline (monthly_deficits populated even though authoritative Finance had periods=null)
    const fullGroup = {
      ...partialGroup,
      points: [{
        ...partialGroup.points[0],
        metrics: {
          scoped_margin_after_finance: mkMetric(10_000_000_000, 15_000_000_000),
          maximum_cash_deficit: mkMetric(5_000_000_000, 2_000_000_000),
          first_shortfall_month: { baseline: '2026-11', alternative: '2026-11' },
          first_shortfall_status: { baseline: 'shortfall' as const, alternative: 'shortfall' as const },
        },
        monthly_deficits: [{ month: '2026-11', cash_deficit: 2_000_000_000 }],
      }],
    };
    assert.equal(matchesRiskGroup(fullGroup, riskBaseline, matchSession, req1D), true);

    // Geographic market schema accepts district fallback provenance fields
    const geoParsed = geographicMarketSchema.safeParse({
      context: { point: [126.94, 37.5] },
      filters: { scope: 'primary', radius_m: 1000, months: 12, deal: 'brokered' },
      sources: { transactions: { edition_id: 'ed-1', reference_date: '2026-10-31', acquired_at: '2026-11-01' } },
      districts: ['11590'],
      regions: ['서울특별시 동작구'],
      missing_pnus: [],
      page_size: 30,
      analysis: {
        state: 'observed',
        sample_version: 'a'.repeat(64),
        period: ['2025-11-01', '2026-10-31'],
        geographic_basis: 'district_fallback',
        fallback_used: true,
        effective_scope: 'district',
        effective_radius_m: null,
        fallback_reason: 'sparse',
        missing_location: null,
        indistinguishable_rows: 0,
        district_months: { '11590': 12 },
        summary: { transaction_count: 12, complex_count: 4 },
        observations: [],
        complexes: [],
      },
      supply: { state: 'no_matching_observations', count: 0, rows: [] },
      occupancy: { state: 'no_matching_observations', count: 0, rows: [] },
    });
    assert.equal(geoParsed.success, true);
  } finally {
    (reviewState as any).currentResult = origFull;
    (reviewState as any).currentScopedResult = origScoped;
  }
});
