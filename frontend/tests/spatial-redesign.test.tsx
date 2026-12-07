import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

import { sessionSchema, type ProjectReview, type ReviewRequest, type Session } from '../src/contracts';
import { DevelopmentPlanEvidence } from '../src/features/site-selection/ProjectReviewEvidence';
import { SpatialStudio } from '../src/features/spatial-studio/SpatialStudio';
import {
  buildDevelopmentEvidenceModel,
  resolveFieldProvenance,
} from '../src/features/spatial-studio/plan-provenance';
import {
  appliedPlanQuantities,
  capturePlan,
  quantityForPlan,
} from '../src/features/spatial-studio/studio-model';

const SNAPSHOT_HEX = 'a'.repeat(64);
const SHA_HEX = 'b'.repeat(64);

function makeSpatialSession(overrides: {
  requestPatch?: (req: Record<string, any>) => void;
  viewPatch?: (view: Record<string, any>) => void;
  project?: Partial<ProjectReview>;
  result?: Record<string, unknown> | null;
} = {}): Session {
  const periods = ['2026-01', '2026-02'];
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
      evidence_ids: ['notice-2025-134', 'sale-notice-1', SHA_HEX],
      scope: 'general_sale_notice',
      project_scope_type: '재건축',
      max_above_ground_floors: null,
      max_underground_floors: null,
      area_partition: 'unknown',
      construction_basis: 'total_gfa_m2',
      construction_basis_area_m2: null,
      products: [
        {
          type_id: '59A',
          permit_type_id: '59A',
          units: 25,
          private_m2: '59.9816',
          common_m2: '23.1549',
          other_common_m2: '51.6525',
          supply_m2: '83.14',
          contract_m2: '134.79',
          allocation: 'general_sale',
        },
        {
          type_id: '84A',
          permit_type_id: '84A',
          units: 110,
          private_m2: '84.9349',
          common_m2: '25.7075',
          other_common_m2: '73.5525',
          supply_m2: '110.64',
          contract_m2: '184.19',
          allocation: 'general_sale',
        },
      ],
      total_units: 983,
      allocations: { general_sale: 135, member_including_reserved: 259, rental: 148 },
      areas: {
        legal_site_area_m2: '33672.80',
        building_footprint_m2: '6820.3287',
        observed_total_gfa_m2: '147240.4031',
        observed_far_gfa_m2: null,
        other_residential_far_m2: null,
        commercial_far_m2: null,
        above_grade_excluded_m2: null,
        below_grade_gfa_m2: null,
        assumed_far_percent: null,
        assumed_total_gfa_m2: null,
      },
    },
    scenario: {
      site_id: 'gocheok4',
      plan_id: 'plan-1',
      scenario_id: 's-1',
      version: 1,
      plan_version: 1,
      currency: 'KRW',
      construction_rate_krw_m2: null,
      construction_cost_area_m2: null,
      construction_period_months: null,
      price_rows: null,
      commercial_price_krw_m2: null,
      periods,
      receipt_weights: periods.map(() => null),
      payment_weights: periods.map(() => null),
      opening_cash_krw: null,
    },
    budget: {
      scope_note: 'test',
      coverage: 'partial',
      base_evidence: {
        general_sale: { status: 'unknown', source_ref: 'x', as_of: '2025-05-08', vat_basis: 'excluded', note: '' },
      },
      revenues: {},
      costs: {},
    },
    finance: {
      opening_cash: { value: null, status: 'unknown', unit: 'KRW', as_of: '2025-05-08', note: '' },
      opening_balance_date: null,
      loan: {
        facility_id: 'f1',
        borrower_id: 'b1',
        available_from: null,
        maturity: null,
        interest_mode: 'explicit_schedule',
        annual_rate_bps: { value: null, status: 'unknown', unit: 'bps_per_year', as_of: '2025-05-08', note: '' },
        terms_note: 'test',
      },
      schedule: [],
    },
  };
  overrides.requestPatch?.(req);

  const defaultQuantity = {
    site_id: 'gocheok4',
    plan_id: 'plan-1',
    plan_version: req.plan.version,
    source_version: 'v1',
    reference_date: '2025-05-08',
    model_version: 'c1-v1',
    input_snapshot_hash: SNAPSHOT_HEX,
    area_unit: 'm2' as const,
    evidence_status: 'observed',
    values: {
      total_units: req.plan.total_units ?? null,
      general_sale_units: req.plan.allocations?.general_sale ?? null,
      member_units: req.plan.allocations?.member_including_reserved ?? null,
      rental_units: req.plan.allocations?.rental ?? null,
      total_supply_area_m2: '14248.90',
      total_contract_area_m2: '23630.65',
      total_gfa_m2: req.plan.areas?.observed_total_gfa_m2 ?? null,
      observed_total_gfa_m2: req.plan.areas?.observed_total_gfa_m2 ?? null,
      assumed_total_gfa_m2: req.plan.areas?.assumed_total_gfa_m2 ?? null,
      observed_far_gfa_m2: req.plan.areas?.observed_far_gfa_m2 ?? null,
      assumed_far_percent: req.plan.areas?.assumed_far_percent ?? null,
      far_counted_gfa_m2: null,
      above_grade_area_m2: null,
      above_grade_excluded_m2: null,
      below_grade_gfa_m2: null,
      legal_site_area_m2: req.plan.areas?.legal_site_area_m2 ?? null,
      building_footprint_m2: req.plan.areas?.building_footprint_m2 ?? null,
      construction_basis_area_m2: req.plan.construction_basis_area_m2 ?? req.plan.areas?.observed_total_gfa_m2 ?? null,
      bcr_percent: '20.25',
      mathematical_far_percent: null,
      other_residential_far_m2: null,
      commercial_far_m2: null,
    },
    issues: {},
  };

  const projectReview: ProjectReview = {
    catalog_id: 'c1:gocheok4',
    key: 'gocheok4',
    official_project_id: 'off-g4',
    identity_url: 'https://example.com/identity',
    catalog_date: '2026-11-05',
    status: 'partial',
    identity_conflict: false,
    notices: [
      {
        reference_date: '2018-12-20',
        edition: 'ed-2018',
        authority: '서울특별시',
        source_url: 'https://example.com/notice-2018',
        source_sha256: null,
        status: 'original_obtained',
        document_id: '고시 2018-257',
      },
    ],
    spatial: [
      {
        label: '총연면적',
        field: 'gross_floor_area_m2',
        value: '147240.4031',
        unit: '㎡',
        date: '2025-08-14',
        url: 'https://example.com/2025-134',
        applied: true,
        status: 'observed',
        version: '구로구 고시 제2025-134호',
        sha256: SHA_HEX,
      },
      {
        label: '전체 세대수',
        field: 'total_units',
        value: '983',
        unit: '세대',
        date: '2025-05-08',
        url: 'https://example.com/sale-notice',
        applied: true,
        status: 'observed',
        version: '최초 입주자모집공고',
        sha256: null,
      },
    ],
    finance: [],
    observations: [
      {
        field: 'site_area_m2',
        label: '대지면적',
        value: '33672.80',
        unit: '㎡',
        document_id: 'molit:parser-row-99',
        edition: 'ed-1',
        reference_date: '2025-08-14',
        source_url: 'https://example.com/molit-internal',
        source_sha256: null,
        scope: '대지면적',
        verification: 'reviewed',
        kind: 'approved_plan',
      },
    ],
    ...overrides.project,
  };

  const view: Record<string, any> = {
    contract_version: 'x1-session-candidate-1',
    revision: 1,
    request_sequence: 1,
    snapshot_id: SNAPSHOT_HEX,
    mode: 'recorded',
    source_state: 'partial',
    freshness: { retrieval: 'recorded', reference: 'unverified' },
    mapping: {
      site_id: 'gocheok4',
      site_version: 'v1',
      snapshot_id: SNAPSHOT_HEX,
      plan_site_id: 'gocheok4',
    },
    request: req,
    result: overrides.result ?? {
      status: 'blocked_missing_inputs',
      binding: {
        contract_version: 'x1-finance-input-1',
        quantity_model_version: 'c1-v1',
        site_id: 'gocheok4',
        plan_id: 'plan-1',
        plan_version: 1,
        source_version: 'v1',
        scenario_id: 's-1',
        scenario_version: 1,
        model_version: 'dev1-v1',
        quantity_hash: SNAPSHOT_HEX,
        scenario_hash: SNAPSHOT_HEX,
        input_hash: SNAPSHOT_HEX,
      },
      economics: null,
      periods: null,
      missing_inputs: ['finance.schedule'],
    },
    quantity_result: defaultQuantity,
    can_undo: false,
    calculation_state: 'current',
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
    claim_boundary: {
      version: 'x1-claim-boundary-1',
      source_snapshot: SNAPSHOT_HEX,
      plan_version: req.plan.version,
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
    source: {
      contract_version: 'b1-data-v1',
      source: 'sites',
      mode: 'recorded',
      state: 'partial',
      freshness: { retrieval: 'recorded', reference: 'unverified' },
      source_version: 'v1',
      snapshot_id: SNAPSHOT_HEX,
      records: [{ site_id: 'gocheok4', version: 'v1', fields: {} }],
      project_review: projectReview,
    },
  };
  overrides.viewPatch?.(view);

  const parsed = sessionSchema.safeParse({
    session_id: 'sess-1',
    event_version: 1,
    calc_state: 'current',
    active_result: null,
    stale_reason: null,
    view,
  });
  if (!parsed.success) {
    throw new Error(JSON.stringify(parsed.error.issues));
  }
  return parsed.data;
}

test('SpatialStudio는 4개 KPI 요약, 기본 접힘 상세, 통합 주택형 테이블, 하단 액션바를 렌더링한다', () => {
  const session = makeSpatialSession();
  const html = renderToStaticMarkup(
    <SpatialStudio
      session={session}
      baseline={capturePlan(session, session.view.request)}
      locked={false}
      applying={false}
      financeDraftDirty={false}
      onDirtyChange={() => {}}
      onApplyRequest={async () => {}}
      onUndo={() => {}}
      onNavigateFinance={() => {}}
    />,
  );

  assert.match(html, /전체 세대수/);
  assert.match(html, /일반분양/);
  assert.match(html, /총연면적/);
  assert.match(html, /공사비 적용 면적/);
  assert.match(html, /983/);
  assert.match(html, /135/);
  assert.match(html, /147,240\.4/);

  assert.match(html, /수정안 편집/);
  assert.match(html, /주택형 구성 편집/);
  assert.match(html, /<span[^>]*>—<\/span><\/td>/);

  assert.match(html, /주택형·세대 구성/);
  assert.match(html, /59A/);
  assert.match(html, /84A/);
  assert.match(html, /일반분양 합계/);
  assert.match(html, /조합원 배정/);
  assert.match(html, /임대 배정/);

  assert.match(html, /편집 취소/);
  assert.match(html, /수정안 적용/);
  assert.match(html, /사업수지 검토/);

  assert.doesNotMatch(html, /molit:/);
  assert.doesNotMatch(html, new RegExp(SHA_HEX));
});

test('직접 총액 공사비 모드에서는 공사비 적용 면적이 해당 없음 상태로 표시된다', () => {
  const session = makeSpatialSession({
    requestPatch: req => {
      req.p33_construction_total = {
        value_krw: 120_000_000_000,
        pricing_mode: 'direct_total',
        vat_basis: 'vat_excluded',
        evidence_status: 'observed',
        source_ref: 'https://example.com/contract',
        as_of: '2025-08-14',
        note: '{}',
      };
      req.plan.construction_basis = null;
      req.plan.construction_basis_area_m2 = null;
    },
  });

  const html = renderToStaticMarkup(
    <SpatialStudio
      session={session}
      baseline={capturePlan(session, session.view.request)}
      locked={false}
      applying={false}
      financeDraftDirty={false}
      onDirtyChange={() => {}}
      onApplyRequest={async () => {}}
      onUndo={() => {}}
      onNavigateFinance={() => {}}
    />,
  );

  assert.match(html, /도급 총액 직접 적용/);
  assert.match(html, /해당 없음/);
});

test('quantityForPlan은 Finance 결과와 무관하게 server quantity_result를 우선 읽고 compatibility check를 분리한다', () => {
  const baselineSession = makeSpatialSession();
  const baseline = capturePlan(baselineSession, baselineSession.view.request);

  const session = makeSpatialSession({
    requestPatch: req => {
      req.plan.construction_basis = 'explicit';
      req.plan.construction_basis_area_m2 = '90000';
      req.scenario.construction_rate_krw_m2 = 2_400_000;
      req.scenario.construction_cost_area_m2 = '147240';
    },
  });

  const q = quantityForPlan(session);
  assert.equal(q?.values.observed_total_gfa_m2, '147240.4031');

  const rows = appliedPlanQuantities(baseline, session, false);
  const gfaRow = rows.find(r => r.key === 'total_gfa_m2');
  const basisRow = rows.find(r => r.key === 'construction_basis_area_m2');
  assert.equal(gfaRow?.b, '147240.4031');
  assert.equal(basisRow?.incompatibleBasis, true);
});

test('개발안 근거 모달은 문서별 그룹만 노출하고 molit/sha256/내부 ID를 숨긴다', () => {
  const session = makeSpatialSession();
  const project = session.view.source.project_review!;
  const evidence = buildDevelopmentEvidenceModel(project, session);

  assert.ok(evidence.supply);
  assert.equal(evidence.supply?.totalUnits, 983);
  assert.equal(evidence.supply?.generalSaleUnits, 135);
  assert.equal(evidence.areaDocuments.length, 2);
  assert.equal(
    evidence.areaDocuments.some(doc => doc.documentName.includes('molit:')),
    false,
  );

  const html = renderToStaticMarkup(
    <DevelopmentPlanEvidence
      project={project}
      session={session}
      siteName="고척4"
      loading={false}
      open={true}
      hideTrigger={true}
    />,
  );
  assert.match(html, /개발안 근거/);
  assert.match(html, /기타 관련 문서/);
  assert.match(html, /고시 2018-257/);
  assert.match(html, /문서에 기록된 시점의 수치이며 현재 인허가 확정을 보증하지 않습니다\./);
  assert.doesNotMatch(html, /molit:/);
  assert.doesNotMatch(html, new RegExp(SHA_HEX));

  const editedReq: ReviewRequest = structuredClone(session.view.request);
  editedReq.plan.evidence_status = 'assumed';
  (editedReq.plan.areas as Record<string, unknown>).observed_total_gfa_m2 = null;
  (editedReq.plan.areas as Record<string, unknown>).assumed_total_gfa_m2 = '150000';
  const editedSession = makeSpatialSession({
    requestPatch: req => {
      Object.assign(req.plan, editedReq.plan);
    },
  });
  const prov = resolveFieldProvenance(editedSession.view.request, editedSession.view.source.project_review);
  assert.equal(prov.totalGfa.kind, 'assumed');
  assert.equal(prov.totalGfa.label, '사용자 가정');
});
