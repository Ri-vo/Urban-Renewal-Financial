import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

import { sessionSchema, type ProjectReview, type Session } from '../src/contracts';
import { hasValidPreFinancingBaseline, reviewState } from '../src/state';
import { withBoundDraft, type DealCase } from '../src/features/deal-pipeline/pipeline';
import { resolveDealSource } from '../src/features/deal-pipeline/pipeline-matrix';
import { ScenarioComparison } from '../src/features/scenario-comparison/ScenarioComparison';
import {
  applySchedule,
  applyStandardConstructionPaymentPattern,
  buildStandardConstructionPaymentWeights,
  hasExistingPaymentWeights,
  periodRange,
  scheduleContext,
  scheduleDraft,
} from '../src/features/finance/FinanceScheduleEditor';
import { ProjectFinanceInputs } from '../src/features/finance/FinanceAssumptionForm';
import {
  ConstructionPricing,
  adoptConstructionUnitRate,
  eligibleConstructionUnitRate,
} from '../src/features/finance/ConstructionPricing';
import {
  isFinanceEvidenceApplied,
  isSpatialEvidenceApplied,
  ProjectReviewEvidence,
} from '../src/features/site-selection/ProjectReviewEvidence';

function makeSession(overrides: {
  calcState?: 'current' | 'stale';
  result?: Record<string, unknown> | null;
  requestPatch?: (req: Record<string, any>) => void;
  project?: Partial<ProjectReview>;
} = {}): Session {
  const periods = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06'];
  const snap = 'a'.repeat(64);
  const req: Record<string, any> = {
    contract_version: 'x1-finance-input-1',
    model_version: 'dev1-v1',
    plan: {
      site_id: 'gocheok4',
      plan_id: 'plan-1',
      version: 1,
      source_version: 'v1',
      reference_date: '2025-05-08',
      area_unit: 'm2',
      evidence_status: 'observed',
      evidence_ids: [snap, '고시'],
      scope: 'general_sale_notice',
      products: [{ type_id: '59A', units: 25, supply_m2: '83.1365', contract_m2: '135.0940', allocation: 'general_sale' }],
      total_units: 983,
      allocations: { general_sale: 576, member_including_reserved: 259, rental: 148 },
      areas: {
        legal_site_area_m2: '33672.80',
        building_footprint_m2: '6820.3287',
        other_residential_far_m2: null,
        commercial_far_m2: null,
        above_grade_excluded_m2: null,
        below_grade_gfa_m2: null,
        observed_total_gfa_m2: '147240.4031',
      },
      area_partition: 'unknown',
      construction_basis: 'explicit',
      construction_basis_area_m2: null,
    },
    scenario: {
      site_id: 'gocheok4',
      plan_id: 'plan-1',
      plan_version: 1,
      scenario_id: 'sc-1',
      version: 1,
      currency: 'KRW',
      price_rows: [{ row_id: 'G4-001', type_id: '59A', floor: '5-10', units: 25, price_krw: 987900000 }],
      commercial_price_krw_m2: null,
      construction_rate_krw_m2: '2156825',
      periods,
      receipt_weights: periods.map(() => null),
      payment_weights: periods.map(() => null),
      opening_cash_krw: null,
    },
    budget: {
      scope_note: 'test',
      coverage: 'partial',
      base_evidence: {
        general_sale: { status: 'derived', source_ref: 'notice', as_of: '2025-05-08', vat_basis: 'excluded', note: 'n' },
        commercial: { status: 'unknown', source_ref: 'x', as_of: '2025-05-08', vat_basis: 'not_applicable', note: 'u' },
        construction: { status: 'observed', source_ref: 'https://opengov.seoul.go.kr/test', as_of: '2024-10-30', vat_basis: 'unknown', note: '{"classification":"direct_unit_rate_evidence","original_value":"7130000","original_unit":"원/평"}' },
      },
      revenues: {},
      costs: {},
    },
    finance: {
      opening_cash: { value: null, status: 'unknown', unit: 'KRW', as_of: '2025-05-08', note: 'u' },
      opening_balance_date: null,
      loan: {
        facility_id: 'f1',
        borrower_id: 'b1',
        available_from: null,
        maturity: null,
        interest_mode: 'explicit_schedule',
        annual_rate_bps: { value: 0, status: 'unknown', unit: 'bps_per_year', as_of: '2025-05-08', note: 'u' },
        terms_note: 'structural',
      },
      schedule: periods.map(m => ({
        month: m,
        fees_paid: { value: null, status: 'unknown', unit: 'KRW', as_of: '2025-05-08', note: 'u' },
        interest_paid: { value: null, status: 'unknown', unit: 'KRW', as_of: '2025-05-08', note: 'u' },
      })),
    },
    semantic_scope: {
      version: 'x1-finance-input-1',
      source_ref: 'https://opengov.seoul.go.kr/test',
      revenue_kinds: {},
      cost_finance: {
        construction: { includes_finance: null, evidence_ref: 'https://opengov.seoul.go.kr/test', periods, vat_basis: 'unknown' },
      },
    },
  };
  overrides.requestPatch?.(req);
  const project: ProjectReview = {
    catalog_id: 'molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6:806',
    key: 'gocheok4',
    official_project_id: 'off-806',
    identity_url: 'https://example.org',
    catalog_date: '2026-05-18',
    status: 'partial',
    spatial: [
      { label: '총연면적', value: '147240.4031', unit: '㎡', version: '고시', date: '2025-08-14', url: 'https://example.org', sha256: null, applied: true, status: 'observed', field: 'gross_floor_area_m2' },
    ],
    finance: [
      { label: '변경 공사비', value: '7130000', unit: '원/평', version: '32086338/F0000107999160', date: '2024-10-30', url: 'https://opengov.seoul.go.kr/test', sha256: null, applied: false, status: 'observed', field: 'construction_cost_amendment' },
      { label: '지출', value: '645414444000', unit: '원', version: '고시', date: '2024-08-29', url: 'https://example.org/exp', sha256: null, applied: false, status: 'estimate' },
    ],
    observations: [
      {
        field: 'construction_contract',
        label: '기존 공사비',
        value: '6940000',
        unit: '원/평',
        document_id: 'doc-prior',
        edition: 'ed-1',
        reference_date: '2023-03-01',
        source_url: 'https://opengov.seoul.go.kr/prior',
        source_sha256: null,
        scope: '공사비 변경 전 계약 단가',
        verification: 'reviewed',
        kind: 'initial_contract',
        classification: 'prior',
      },
    ],
    ...overrides.project,
  };
  const session = {
    session_id: 'sess-1',
    event_version: 1,
    view: {
      contract_version: 'x1-session-candidate-1',
      revision: 1,
      request_sequence: 1,
      snapshot_id: snap,
      mode: 'recorded',
      source_state: 'partial',
      freshness: { retrieval: 'recorded', reference: 'unverified' },
      mapping: { site_id: 'gocheok4', site_version: 'v1', snapshot_id: snap, plan_site_id: 'gocheok4' },
      source: {
        contract_version: 'b1-data-v1',
        source: 'sites',
        mode: 'recorded',
        state: 'partial',
        source_version: 'v1',
        freshness: { retrieval: 'recorded', reference: 'unverified' },
        snapshot_id: snap,
        records: [{ site_id: 'gocheok4', version: 'v1', fields: {} }],
        project_review: project,
      },
      request: req,
      result: overrides.result ?? null,
      calculation_state: overrides.calcState ?? 'current',
      calculation_error: null,
      screening_state: 'current',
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
        plan_version: 1,
        legal_rule_active: false,
        legal_threshold: null,
        source_state: 'partial',
        mode: 'recorded',
        usage_rights: 'fixture',
        axes: Object.fromEntries(
          ['catalog', 'official_identity', 'spatial', 'administrative_edition', 'legal_applicability', 'finance_input', 'scenario']
            .map(key => [key, { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'synthetic', next_action: 'inspect' }]),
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
    },
  };
  return session as unknown as Session;
}

test('O4/R3 hasValidPreFinancingBaseline rejects revenue-only and accepts pre-financing revenue+cost+margin', () => {
  const s = makeSession({ calcState: 'current' });
  const snap = s.view.snapshot_id;
  const baseBinding = {
    contract_version: 'x1-finance-input-1',
    model_version: 'dev1-v1',
    quantity_model_version: 'c1-v1',
    site_id: 'gocheok4',
    plan_id: 'plan-1',
    plan_version: 1,
    source_version: 'v1',
    scenario_id: 'sc-1',
    scenario_version: 1,
    quantity_hash: snap,
    scenario_hash: snap,
    input_hash: snap,
  };

  // Revenue-only partial result is insufficient for baseline.
  const revOnly = makeSession({
    calcState: 'current',
    result: {
      binding: baseBinding,
      status: 'blocked_missing_inputs',
      missing_inputs: ['construction_rate'],
      scoped_metrics: { revenue: 584993500000 },
      economics: null,
      periods: null,
    },
  });
  assert.equal(hasValidPreFinancingBaseline(revOnly), false);

  // Stale result is insufficient even if scoped metrics exist.
  const stale = makeSession({
    calcState: 'stale',
    result: {
      binding: baseBinding,
      status: 'blocked_missing_inputs',
      scoped_metrics: {
        revenue: 584993500000,
        cost_before_finance: 317571804215,
        scoped_margin_before_finance: 267421695785,
      },
      economics: null,
      periods: null,
    },
  });
  assert.equal(hasValidPreFinancingBaseline(stale), false);

  // Current pre-financing metrics (without financing costs or monthly cashflow) ARE sufficient.
  const preFinValid = makeSession({
    calcState: 'current',
    result: {
      binding: baseBinding,
      status: 'blocked_missing_inputs',
      missing_inputs: ['finance.opening_cash'],
      scoped_metrics: {
        revenue: 584993500000,
        cost_before_finance: 317571804215,
        scoped_margin_before_finance: 267421695785,
      },
      economics: null,
      periods: null,
    },
  });
  assert.equal(hasValidPreFinancingBaseline(preFinValid), true);
});

test('R2.5 standard construction payment patterns sum to exact 10000 bps and never overwrite without confirmation', () => {
  const periods = periodRange('2026-01', '2029-06'); // 42 months
  for (const [start, end] of [
    ['2026-03', '2029-02'], // 36m
    ['2026-05', '2027-05'], // 13m
    ['2026-06', '2026-06'], // 1m
  ] as const) {
    const uni = buildStandardConstructionPaymentWeights(periods, start, end, 'uniform');
    const mid = buildStandardConstructionPaymentWeights(periods, start, end, 'mid_concentrated');
    assert.equal(uni.totalBps, 10000);
    assert.equal(mid.totalBps, 10000);
    assert.equal(uni.bps.reduce((a, b) => a + b, 0), 10000);
    assert.equal(mid.bps.reduce((a, b) => a + b, 0), 10000);
    // Zero outside construction window
    periods.forEach((m, idx) => {
      if (m < start || m > end) {
        assert.equal(uni.bps[idx], 0);
        assert.equal(mid.bps[idx], 0);
      } else {
        assert.ok(uni.bps[idx] > 0);
        assert.ok(mid.bps[idx] > 0);
      }
    });
    if (start !== end) {
      // Mid-concentrated bell peaks strictly higher at midpoint than start/end
      const startIdx = periods.indexOf(start);
      const endIdx = periods.indexOf(end);
      const midIdx = Math.floor((startIdx + endIdx) / 2);
      assert.ok(mid.bps[midIdx] > mid.bps[startIdx]);
      assert.ok(mid.bps[midIdx] > mid.bps[endIdx]);
    }
  }

  // Deterministic check on repeated invocation
  const a = buildStandardConstructionPaymentWeights(periods, '2026-01', '2028-12', 'mid_concentrated');
  const b = buildStandardConstructionPaymentWeights(periods, '2026-01', '2028-12', 'mid_concentrated');
  assert.deepEqual(a, b);

  // Explicit approval & non-overwrite guards
  const s = makeSession();
  const ctx = scheduleContext(s.view.request)!;
  const draft = scheduleDraft(ctx);
  draft.values.construction_start = '2026-02';
  draft.values.construction_end = '2026-05';
  assert.equal(hasExistingPaymentWeights(ctx, draft), false);
  assert.throws(() => applyStandardConstructionPaymentPattern(ctx, draft, 'uniform', { approved: false }));

  const filled = applyStandardConstructionPaymentPattern(ctx, draft, 'mid_concentrated', { approved: true });
  assert.equal(hasExistingPaymentWeights(ctx, filled), true);
  assert.throws(() =>
    applyStandardConstructionPaymentPattern(ctx, filled, 'uniform', { approved: true, allowOverwrite: false }),
  );
  const replaced = applyStandardConstructionPaymentPattern(ctx, filled, 'uniform', { approved: true, allowOverwrite: true });
  assert.equal(replaced.values['payment.2026-02'], '0.2500');
});

test('R4 ProjectFinanceInputs shows p33 total, direct unit-rate provenance, and inline GFA/VAT/finance confirmations', () => {
  const sRate = makeSession();
  const htmlRate = renderToStaticMarkup(React.createElement(ProjectFinanceInputs, {
    session: sRate,
    project: sRate.view.source.project_review,
    busy: false,
    blocked: false,
    onDraftChange: () => {},
    onCalculate: () => {},
    onEdit: () => {},
  }));
  assert.match(htmlRate, /7,130,000 원\/평 → ㎡ 환산/);
  assert.match(htmlRate, /공시 총연면적\(147,240\.4031㎡\)을 기준면적으로 확인 적용/);
  assert.match(htmlRate, /부가세 별도\(excluded\) 확인/);
  assert.match(htmlRate, /금융비용 별도\(미포함\) 확인/);

  const sTotal = makeSession({
    requestPatch: req => {
      req.scenario.construction_rate_krw_m2 = null;
      req.p33_construction_total = {
        value: '616808000000',
        unit: 'KRW',
        status: 'derived',
        source_ref: 'https://dart.fss.or.kr/test',
        as_of: '2025-12-23',
        note: JSON.stringify({ classification: 'direct_contract_evidence', document_id: '20251223800423' }),
      };
      req.budget.base_evidence.construction.vat_basis = 'excluded';
    },
  });
  const htmlTotal = renderToStaticMarkup(React.createElement(ProjectFinanceInputs, {
    session: sTotal,
    project: sTotal.view.source.project_review,
    busy: false,
    blocked: false,
    onDraftChange: () => {},
    onCalculate: () => {},
    onEdit: () => {},
  }));
  assert.match(htmlTotal, /616,808,000,000원/);
  assert.match(htmlTotal, /도급계약 공시 \(파생 합계 총액\)/);
});

test('R2.2/R4 ConstructionPricing rejects prior observations and ProjectReviewEvidence derives live adoption flags', () => {
  const s = makeSession();
  const project = s.view.source.project_review!;
  assert.equal(eligibleConstructionUnitRate(project.observations![0]), false);
  assert.equal(eligibleConstructionUnitRate(project.finance[0]), true);

  // Live evidence flags in ProjectReviewEvidence
  assert.equal(isFinanceEvidenceApplied(project.finance[0], s), true); // 변경 공사비 7130000 -> 2156825 matches session
  assert.equal(isFinanceEvidenceApplied(project.finance[1], s), false); // 지출 estimate not applied
  assert.equal(isSpatialEvidenceApplied(project.spatial[0], s), false); // explicit GFA not yet confirmed

  const htmlBefore = renderToStaticMarkup(React.createElement(ProjectReviewEvidence, {
    project,
    page: 'finance',
    session: s,
  }));
  assert.match(htmlBefore, /현재 적용/);

  const sGfaConfirmed = makeSession({
    requestPatch: req => { req.plan.construction_basis = 'total_gfa_m2'; },
  });
  assert.equal(isSpatialEvidenceApplied(project.spatial[0], sGfaConfirmed), true);

  // ConstructionPricing hides adopt button for prior observations
  const pricingHtml = renderToStaticMarkup(React.createElement(ConstructionPricing, {
    request: s.view.request,
    disabled: false,
    project,
    onEdit: () => {},
  }));
  assert.match(pricingHtml, /기존 공사비/);
});

test('C1/C2/C3 API schema preserves classification/is_latest_valid, rejects untagged rates, and dispatches p33/sale/duration indicators independently', () => {
  const s = makeSession({
    requestPatch: req => {
      req.scenario.construction_rate_krw_m2 = null;
      req.scenario.price_rows = [{ row_id: 'G4-001', type_id: '59A', floor: '5-10', units: 25, price_krw: 987900000 }];
      req.plan.allocations.general_sale = 25;
      req.budget.base_evidence.general_sale.source_ref = 'https://example.org/sale-notice';
      req.budget.base_evidence.general_sale.as_of = '2025-05-08';
      req.p33_construction_total = {
        value: '616808000000',
        unit: 'KRW',
        status: 'derived',
        source_ref: 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423',
        as_of: '2025-12-23',
        note: JSON.stringify({
          classification: 'initial_consortium_total',
          document_id: '20251223800423 + 20251223800465',
          edition: '20251223800423 + 20251223800465',
        }),
      };
      req.construction_benchmark = {
        benchmark_version: 'r1-r3-v1',
        duration: {
          classification: 'direct_contract_evidence',
          adopted_months: 43,
          source_ref: 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800465',
          as_of: '2025-12-23',
          document_id: 'HDC 최초 계약 공시',
        },
      };
    },
    project: {
      finance: [
        { label: '컨소시엄 공사계약액', value: 616808000000, unit: '원', version: 'GS 51% 및 HDC 49% 최초 공시 합계', date: '2025-12-23', url: 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423', sha256: null, applied: true, status: 'derived', field: 'construction_contract' },
        { label: '공시상 공사기간', value: 43, unit: '개월', version: 'HDC 최초 계약 공시', date: '2025-12-23', url: 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800465', sha256: null, applied: false, status: 'observed', field: 'construction_period_months' },
        { label: '일반분양 합계', value: 24697500000, unit: '원', version: '공고', date: '2025-05-08', url: 'https://example.org/sale-notice', sha256: null, applied: false, status: 'derived', field: 'general_sale_nominal_total' },
        { label: '미분류 참고 단가', value: '7500000', unit: '원/평', version: 'v1', date: '2025-04-01', url: 'https://example.org/untagged-rate', sha256: null, applied: false, status: 'observed' },
        { label: '해지 단가', value: '7400000', unit: '원/평', version: 'v2', date: '2025-04-02', url: 'https://example.org/stale-rate', sha256: null, applied: false, status: 'observed', field: 'construction_cost_amendment', classification: 'prior', is_latest_valid: false },
      ],
      observations: [
        {
          field: 'construction_contract', label: '만료 계약 단가', value: '7200000', unit: '원/평',
          document_id: 'doc-exp', edition: 'ed-exp', reference_date: '2024-01-01',
          source_url: 'https://example.org/expired', source_sha256: null, scope: '과거 계약',
          verification: 'reviewed', kind: 'initial_contract', is_latest_valid: false,
        },
        {
          field: 'general_sale', label: '기존 관측(메타 생략)', value: '100', unit: '세대',
          document_id: 'doc-legacy', edition: 'ed-legacy', reference_date: '2024-01-01',
          source_url: 'https://example.org/legacy', source_sha256: null, scope: '기존 호환',
          verification: 'reviewed', kind: 'observed',
        },
      ],
    },
  });

  // Exercise real API Zod schema boundary (sessionSchema.parse)
  const parsed = sessionSchema.parse(s);
  const parsedProject = parsed.view.source.project_review!;
  assert.equal(parsedProject.finance[4].classification, 'prior');
  assert.equal(parsedProject.finance[4].is_latest_valid, false);
  assert.equal(parsedProject.observations![0].is_latest_valid, false);
  assert.equal(parsedProject.observations![1].is_latest_valid, undefined);

  // C1: Untyped/unclassified finance rate and is_latest_valid=false observations are ineligible for manual adoption
  assert.equal(eligibleConstructionUnitRate(parsedProject.finance[3]), false);
  assert.equal(eligibleConstructionUnitRate(parsedProject.finance[4]), false);
  assert.equal(eligibleConstructionUnitRate(parsedProject.observations![0]), false);
  const pricingNoAdoptHtml = renderToStaticMarkup(React.createElement(ConstructionPricing, {
    request: parsed.view.request,
    disabled: false,
    project: parsedProject,
    onEdit: () => {},
  }));
  assert.doesNotMatch(pricingNoAdoptHtml, /이 단가를 가정으로 채택/);

  // C3: Active p33 total must NOT suppress construction_period_months or general_sale_nominal_total indicators
  assert.equal(isFinanceEvidenceApplied(parsedProject.finance[0], parsed, parsedProject), true);
  assert.equal(isFinanceEvidenceApplied(parsedProject.finance[1], parsed, parsedProject), true);
  assert.equal(isFinanceEvidenceApplied(parsedProject.finance[2], parsed, parsedProject), true);
  assert.equal(isFinanceEvidenceApplied(parsedProject.finance[3], parsed, parsedProject), false);
  assert.equal(isFinanceEvidenceApplied(parsedProject.finance[4], parsed, parsedProject), false);
});

test('F1 persistence saves current inputs with null baseline and keeps deal binding intact without baseline inheritance', async () => {
  const s = makeSession();
  const snap = s.view.snapshot_id;
  const serialized = reviewState.saveInputs({
    case: 'gocheok_hold',
    entryMode: 'candidate',
    restoreA: null,
    restoreB: s.view.request,
    decision: 'hold',
    note: '기준안 이전 사용자 입력 보존',
    sourceSelection: {
      source_case: 'recorded',
      source_snapshot: snap,
      site_id: 'gocheok4',
      use_fallback: false,
      confirm_assumptions: true,
      catalog_id: s.view.source.project_review!.catalog_id,
    },
    sourceSnapshot: snap,
  });

  const read = reviewState.readInputs(serialized);
  assert.equal(read.state, 'ok');
  assert.equal(read.inputs?.restoreA, null);
  assert.equal(read.inputs?.restoreB.scenario.construction_rate_krw_m2, '2156825');
  assert.equal(read.inputs?.note, '기준안 이전 사용자 입력 보존');

  const restored = reviewState.restoreInputs(serialized);
  assert.equal(restored?.restoreA, null);
  assert.equal(restored?.restoreB.plan.site_id, 'gocheok4');

  const deal: DealCase = {
    local_deal_id: '11111111-1111-4111-8111-111111111111',
    display_name: '고척4재개발',
    entry_origin: 'atlas',
    provenance: 'test',
    official_id_hint: 'off-806',
    lifecycle: 'active',
    created_at: '2026-11-05T00:00:00Z',
    identity: {
      officialId: 'off-806',
      jurisdiction: '서울특별시 구로구',
      businessScope: '주택재개발',
      edition: 'molit:15160169',
      sourceMode: 'recorded',
      reviewedCatalog: true,
      sourceState: 'partial',
      sourceVersion: 'v1',
      siteVersion: 'v1',
      evidenceRefs: [snap],
      sourceSnapshot: snap,
      selectedSiteId: 'gocheok4',
    },
    identityReason: '확인됨',
  };
  const bound = withBoundDraft(deal, serialized);
  assert.ok(bound.identity !== null);

  const mockInspect = async () => ({
    response: {
      ...s.view.source,
      records: [{
        site_id: 'gocheok4',
        version: 'v1',
        jurisdiction: '서울특별시 구로구',
        business_scope: '주택재개발',
        official_project_id: 'off-806',
      }],
    } as any,
  });
  const sourceRes = await resolveDealSource(
    deal,
    serialized,
    mockInspect as any,
    undefined,
    mockInspect as any,
  );
  assert.equal(sourceRes.state, 'available');

  // Project mismatch still unbinds instead of inheriting unrelated baseline/inputs
  const otherSnap = 'b'.repeat(64);
  const mismatched = withBoundDraft({ ...deal, identity: { ...deal.identity!, sourceSnapshot: otherSnap, evidenceRefs: [otherSnap] } }, serialized);
  assert.equal(mismatched.identity, null);
});

test('F2 strict evidence adoption flags exclude prior/unmatched/user-entered and verify general-sale row totals', () => {
  const s = makeSession({
    requestPatch: req => {
      req.scenario.price_rows = [{ row_id: 'G4-001', type_id: '59A', floor: '5-10', units: 25, price_krw: 987900000 }];
      req.plan.allocations.general_sale = 25;
      req.plan.construction_basis = 'total_gfa_m2';
    },
  });
  const baseUrl = 'https://opengov.seoul.go.kr/test';
  const baseDate = '2024-10-30';

  // Exact match on field + url + date + converted rate -> true
  assert.equal(isFinanceEvidenceApplied({ label: '변경 공사비', value: '7130000', unit: '원/평', version: 'v1', date: baseDate, url: baseUrl, sha256: null, applied: false, status: 'observed', field: 'construction_cost_amendment' }, s), true);

  // Same URL + amount alone with prior/superseded/wrong-date/field mismatch -> false (reference only)
  assert.equal(isFinanceEvidenceApplied({ label: '기존 공사비', value: '7130000', unit: '원/평', version: 'v0', date: baseDate, url: baseUrl, sha256: null, applied: true, status: 'observed', field: 'construction_contract', classification: 'prior' } as any, s), false);
  assert.equal(isFinanceEvidenceApplied({ label: '과거 일자 공사비', value: '7130000', unit: '원/평', version: 'v0', date: '2023-03-01', url: baseUrl, sha256: null, applied: true, status: 'observed', field: 'construction_cost_amendment' }, s), false);
  assert.equal(isFinanceEvidenceApplied({ label: '미분류 참고', value: '7130000', unit: '원/평', version: 'v1', date: baseDate, url: baseUrl, sha256: null, applied: true, status: 'observed' }, s), false);

  // General-sale total: 25 * 987,900,000 = 24,697,500,000 -> matches ONLY when exact sum & unit count match
  const saleEvidence = { label: '일반분양 수입', value: '24697500000', unit: '원', version: '공고', date: '2025-05-08', url: 'notice', sha256: null, applied: false, status: 'derived', field: 'general_sale_nominal_total' } as any;
  assert.equal(isFinanceEvidenceApplied(saleEvidence, s), true);

  // Different URL fails strict F2 matching even with matching amount -> false (reference)
  assert.equal(isFinanceEvidenceApplied({ ...saleEvidence, url: 'https://example.org/other-notice' }, s), false);

  const sEditedSale = makeSession({
    requestPatch: req => {
      req.scenario.price_rows = [{ row_id: 'G4-001', type_id: '59A', floor: '5-10', units: 25, price_krw: 990000000 }];
      req.plan.allocations.general_sale = 25;
    },
  });
  assert.equal(isFinanceEvidenceApplied(saleEvidence, sEditedSale), false);

  // Benchmark or manual user input NEVER marks direct evidence as applied
  const sUserRate = makeSession({
    requestPatch: req => {
      req.budget.base_evidence.construction.status = 'assumed';
      req.budget.base_evidence.construction.source_ref = 'user-input-construction';
    },
  });
  assert.equal(isFinanceEvidenceApplied(s.view.source.project_review!.finance[0], sUserRate), false);

  // Spatial evidence requires field match (missing field stays reference=false)
  assert.equal(isSpatialEvidenceApplied({ label: '총연면적', value: '147240.4031', unit: '㎡', version: '고시', date: '2025-08-14', url: 'https://example.org', sha256: null, applied: true, status: 'observed' }, s), false);
  assert.equal(isSpatialEvidenceApplied({ label: '총연면적', value: '147240.4031', unit: '㎡', version: '고시', date: '2025-08-14', url: 'https://example.org', sha256: null, applied: false, status: 'observed', field: 'gross_floor_area_m2' }, s), true);
});

test('F4 baseline gating rejects revenue-only partial runs and ScenarioComparison requires baseline', () => {
  const baseBinding = { site_id: 'gocheok4', site_version: 'v1', snapshot_id: 'a'.repeat(64), plan_site_id: 'gocheok4', plan_id: 'plan-1', plan_version: 1, scenario_id: 'sc-1', scenario_version: 1, input_hash: 'h1' };
  const revenueOnly = makeSession({
    calcState: 'current',
    result: {
      binding: baseBinding,
      status: 'blocked_missing_inputs',
      missing_inputs: ['construction.rate_krw_m2'],
      scoped_metrics: { revenue: 584993500000, cost_before_finance: null, scoped_margin_before_finance: null },
      economics: null,
      periods: null,
    },
  });
  assert.equal(hasValidPreFinancingBaseline(revenueOnly), false);

  const compHtml = renderToStaticMarkup(React.createElement(ScenarioComparison, {
    comparison: null,
    baseline: null,
    alternative: revenueOnly,
    lastRun: revenueOnly,
    ready: false,
    baselineConfigured: false,
    onCompare: () => {},
  }));
  assert.match(compHtml, /기준안 미설정/);
});

test('F5 applySchedule saves standard payment pattern independently when receipts are blank and clears assumption on manual edit', () => {
  const s = makeSession();
  const ctx = scheduleContext(s.view.request)!;
  const draft = scheduleDraft(ctx);
  draft.values.construction_start = '2026-02';
  draft.values.construction_end = '2026-05';

  // Blank receipts + approved standard payment pattern -> succeeds and preserves payment_assumption
  const appliedDraft = applyStandardConstructionPaymentPattern(ctx, draft, 'mid_concentrated', { approved: true });
  const reqWithPattern = applySchedule(s.view.request, appliedDraft, true);
  assert.equal((reqWithPattern.scenario.receipt_weights as (string | null)[]).every(w => w === null), true);
  assert.equal((reqWithPattern as any).construction_benchmark?.payment_assumption?.classification, 'simulation_assumption');
  assert.equal((reqWithPattern as any).construction_benchmark?.payment_assumption?.pattern, 'mid_concentrated');

  // Incompatible modified payment weights (same sum=1, different pattern distribution) or changed dates clear pattern metadata
  const ctx2 = scheduleContext(reqWithPattern)!;
  const draft2 = scheduleDraft(ctx2);
  assert.equal(draft2.paymentPattern?.pattern, 'mid_concentrated');
  draft2.values['payment.2026-02'] = '0.250000';
  draft2.values['payment.2026-03'] = '0.250000';
  draft2.values['payment.2026-04'] = '0.250000';
  draft2.values['payment.2026-05'] = '0.250000';
  const reqManualEvenWithMeta = applySchedule(reqWithPattern, draft2, true);
  assert.equal((reqManualEvenWithMeta as any).construction_benchmark?.payment_assumption, undefined);

  // Changed construction dates also invalidate existing pattern metadata even if old weights remain in draft
  const draftDatesChanged = scheduleDraft(ctx2);
  draftDatesChanged.values.construction_end = '2026-04';
  const reqDatesChanged = applySchedule(reqWithPattern, draftDatesChanged, true);
  assert.equal((reqDatesChanged as any).construction_benchmark?.payment_assumption, undefined);
  assert.equal(scheduleDraft(scheduleContext(reqManualEvenWithMeta)!).paymentPattern, undefined);

  // Partially filled weights still fail strict sum/completeness validation
  const badDraft = scheduleDraft(ctx);
  badDraft.values['payment.2026-02'] = '0.500000';
  assert.throws(() => applySchedule(s.view.request, badDraft, true), /배분 비중/);
});


test('area basis survives API parsing and incompatible construction rates cannot inherit total GFA', () => {
  const s = makeSession({
    requestPatch: req => { req.plan.construction_basis = 'total_gfa_m2'; },
    project: {
      finance: [{ field: 'construction_contract', label: '공급면적 단가', value: '7000000', unit: '원/평', version: 'ed', date: '2025-01-01', url: 'https://example.org/rate', sha256: null, applied: false, status: 'observed', area_basis: 'supply_m2' }],
      observations: [{ field: 'construction_contract', label: '공급면적 단가', value: '7000000', unit: '원/평', document_id: 'doc', edition: 'ed', reference_date: '2025-01-01', source_url: 'https://example.org/rate', source_sha256: null, scope: '공급면적', verification: 'reviewed', kind: 'initial_contract', area_basis: 'supply_m2' }],
    },
  });
  const parsed = sessionSchema.parse(s);
  const project = parsed.view.source.project_review!;
  assert.equal(project.finance[0].area_basis, 'supply_m2');
  const item = project.observations![0];
  assert.equal(item.area_basis, 'supply_m2');
  const incompatible = adoptConstructionUnitRate(parsed.view.request, item);
  assert.equal(incompatible.plan.construction_basis, 'explicit');
  assert.equal(incompatible.plan.construction_basis_area_m2, null);
  const unknown = adoptConstructionUnitRate(parsed.view.request, { ...item, area_basis: undefined });
  assert.equal(unknown.plan.construction_basis, 'total_gfa_m2');
  assert.match(String((unknown.budget.base_evidence as Record<string, { note?: string }>).construction.note), /preliminary_total_gfa/);
});
