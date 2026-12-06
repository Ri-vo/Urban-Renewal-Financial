import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

import { sessionSchema, type ProjectReview, type Session } from '../src/contracts';
import { hasValidPreFinancingBaseline } from '../src/state';
import {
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
      evidence_ids: [snap],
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
  assert.match(htmlTotal, /직접 도급계약 근거/);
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
