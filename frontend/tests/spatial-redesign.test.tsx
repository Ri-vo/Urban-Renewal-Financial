import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

import { sessionSchema, type ProjectReview, type ReviewRequest, type Session } from '../src/contracts';
import { ProjectFinanceInputs } from '../src/features/finance/FinanceAssumptionForm';
import { DevelopmentPlanEvidence } from '../src/features/site-selection/ProjectReviewEvidence';
import { SpatialStudio } from '../src/features/spatial-studio/SpatialStudio';
import { developmentDraft, developmentRequest, withFarSubtotalAssumption } from '../src/features/spatial-studio/development-draft';
import {
  buildDevelopmentEvidenceModel,
  resolveFieldProvenance,
} from '../src/features/spatial-studio/plan-provenance';
import {
  appliedPlanQuantities,
  capturePlan,
  quantityForPlan,
} from '../src/features/spatial-studio/studio-model';
import { reviewState } from '../src/state';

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
  assert.match(html, /계산에 필요한 값/);
  assert.match(html, /공사비 기준면적/);
  assert.match(html, /983/);
  assert.match(html, /135/);
  assert.match(html, /147,240\.4/);

  assert.match(html, /수정안 편집/);
  assert.doesNotMatch(html, /주택형 구성 편집|사업유형·층수 등은 하단 상세 조건에서 확인/);
  assert.match(html, /<span[^>]*>—<\/span><\/td>/);

  assert.match(html, /주택형·세대 구성/);
  assert.match(html, /59A/);
  assert.match(html, /84A/);
  assert.match(html, /일반분양 세대수/);
  assert.match(html, /조합원 세대수/);
  assert.match(html, /임대 세대수/);

  assert.doesNotMatch(html, /편집 취소|수정안 적용|미적용 변경사항 없음|현재 확인 가능한 물량의 변경사항이 없습니다/);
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

  // R7: 사용자 가정 상태에서 근거 ID 링크가 빠진 수치는 숫자만 우연히 같아도 '공식 문서 기록'으로 표기하지 않는다.
  const unlinkedAssumed = makeSpatialSession({
    requestPatch: req => {
      req.plan.evidence_status = 'assumed';
      req.plan.evidence_ids = ['unrelated-user-note'];
      req.plan.products = null;
    },
  });
  const unlinkedProv = resolveFieldProvenance(unlinkedAssumed.view.request, unlinkedAssumed.view.source.project_review);
  assert.equal(unlinkedProv.siteArea.kind, 'assumed');
  assert.equal(unlinkedProv.totalUnits.kind, 'assumed');
});

test('R1: capturePlan은 명시적 null 또는 다른 개발안 요청에 대안 물량을 대체하지 않고 reviewState는 quantityBaseline을 독립 보존한다', () => {
  const session = makeSpatialSession();
  const baseReq = structuredClone(session.view.request);
  (baseReq.plan.areas as Record<string, unknown>).observed_total_gfa_m2 = '100000';

  // 명시적 null은 session의 물량으로 대체되지 않는다.
  const failedCapture = capturePlan(session, baseReq, null);
  assert.equal(failedCapture.quantity, null);

  // 인자를 생략해도 요청이 세션과 다른 개발안이면 세션의 대안 물량을 넣지 않는다.
  const mismatchedCapture = capturePlan(session, baseReq);
  assert.equal(mismatchedCapture.quantity, null);

  // Finance restoreA가 null이어도 quantityBaseline이 저장·복원되며, legacy JSON도 계속 읽힌다.
  const serialized = reviewState.saveInputs({
    case: 'manual',
    restoreA: null,
    restoreB: session.view.request,
    quantityBaseline: baseReq,
    decision: '',
    note: '',
  });
  const read = reviewState.readInputs(serialized);
  assert.equal(read.state, 'ok');
  if (read.state === 'ok') {
    assert.equal(read.inputs.restoreA, null);
    assert.equal((read.inputs.quantityBaseline?.plan.areas as Record<string, unknown>).observed_total_gfa_m2, '100000');
  }
  const legacyRaw = JSON.stringify({
    version: 'review-ui-1',
    case: 'manual',
    baseline: null,
    alternative: session.view.request,
    decision: '',
    note: '',
  });
  const legacyRead = reviewState.readInputs(legacyRaw);
  assert.equal(legacyRead.state, 'ok');
});

test('R4-A/R4-B: 직접 총액 대안 비교 시 기준안 면적을 보존하고 미확인 기준 단가는 총연면적 기준 가정으로 표기한다', () => {
  const baseSession = makeSpatialSession({
    requestPatch: req => {
      req.plan.construction_basis = 'total_gfa_m2';
      req.scenario.construction_rate_krw_m2 = '2400000';
      req.budget.base_evidence.construction = {
        status: 'observed',
        source_ref: 'https://example.com/rate',
        as_of: '2025-08-14',
        vat_basis: 'excluded',
        note: JSON.stringify({
          classification: 'direct_unit_rate_evidence',
          area_basis: 'unknown',
          area_basis_assumption: 'preliminary_total_gfa',
        }),
      };
    },
  });
  const baseline = capturePlan(baseSession, baseSession.view.request);

  const altSession = makeSpatialSession({
    requestPatch: req => {
      req.p33_construction_total = {
        value: 120_000_000_000,
        status: 'observed',
        source_ref: 'https://example.com/contract',
        as_of: '2025-08-14',
        note: '{}',
      };
      req.plan.construction_basis = null;
      req.plan.construction_basis_area_m2 = null;
    },
  });

  const rows = appliedPlanQuantities(baseline, altSession, false);
  const basisRow = rows.find(r => r.key === 'construction_basis_area_m2');
  assert.equal(basisRow?.aNotApplicable, false);
  assert.equal(basisRow?.bNotApplicable, true);
  assert.equal(basisRow?.incompatibleBasis, true);

  const spatialHtml = renderToStaticMarkup(
    <SpatialStudio
      session={altSession}
      baseline={baseline}
      locked={false}
      applying={false}
      financeDraftDirty={false}
      onDirtyChange={() => {}}
      onApplyRequest={async () => {}}
      onUndo={() => {}}
      onNavigateFinance={() => {}}
    />,
  );
  // 기준안 면적(147,240.40)은 보존되고 수정안에만 '해당 없음', 증감에는 '기준 상이'가 표시된다.
  assert.match(spatialHtml, /147,240\.40/);
  assert.match(spatialHtml, /해당 없음/);
  assert.match(spatialHtml, /기준 상이/);

  // R4-A: 계약 기준면적이 미확인인 직접 단가는 '총연면적 기준 가정'으로 표시된다.
  const financeHtml = renderToStaticMarkup(
    <ProjectFinanceInputs
      session={baseSession}
      project={baseSession.view.source.project_review}
      busy={false}
      blocked={false}
      onDraftChange={() => {}}
      onCalculate={() => {}}
    />,
  );
  assert.match(financeHtml, /총연면적 기준 가정/);
});

test('#394 two-input FAR plan remains usable with unknown total GFA and no inactive area references', () => {
  const request = makeSpatialSession().view.request;
  const base = developmentDraft(request);
  const draft = structuredClone(base);
  draft.gfaMode = 'far';
  draft.farMode = 'ratio';
  draft.far = '250';
  draft.area.legal_site_area_m2 = '10000';
  draft.area.above_grade_excluded_m2 = '';
  draft.area.below_grade_gfa_m2 = '';
  draft.references.gfa = ['planning-gfa|old|old'];
  const partial = developmentRequest(request, base, draft);
  const areas = partial.plan.areas as Record<string, unknown>;
  assert.equal(areas.assumed_far_percent, '250');
  assert.equal(areas.assumed_total_gfa_m2, null);
  assert.equal(areas.observed_total_gfa_m2, null);
  assert.equal(areas.above_grade_excluded_m2, null);
  assert.equal(areas.below_grade_gfa_m2, null);
  assert.equal((partial.plan.evidence_ids as string[]).includes('planning-gfa|old|old'), false);
  assert.equal(developmentDraft(partial).gfaMode, 'far');
  draft.references.parcel = ['parcel-area|snapshot|reference-parcel'];
  const withParcel = developmentRequest(request, base, draft);
  assert.equal((withParcel.plan.areas as Record<string, unknown>).legal_site_area_m2, '10000');
  assert.equal((withParcel.plan.areas as Record<string, unknown>).assumed_far_percent, '250');
  assert.equal((withParcel.plan.evidence_ids as string[]).includes('parcel-area|snapshot|reference-parcel'), true);
});

test('#394 partial FAR shows calculated quantity without requiring detailed areas, and restores components separately', () => {
  const render = (session: Session) => renderToStaticMarkup(<SpatialStudio session={session} baseline={null}
    locked={false} applying={false} financeDraftDirty={false} onDirtyChange={() => {}}
    onApplyRequest={async () => {}} onUndo={() => {}} onNavigateFinance={() => {}} />);
  const partial = makeSpatialSession({ requestPatch: req => {
    Object.assign(req.plan.areas, { legal_site_area_m2: '10000', assumed_far_percent: '250',
      observed_total_gfa_m2: null, above_grade_excluded_m2: null, below_grade_gfa_m2: null });
    req.plan.evidence_status = 'assumed';
  } });
  const markup = render(partial);
  assert.match(markup, /25,000(?:\.00)? ㎡/);
  assert.match(markup, /총연면적 상세 산정/);
  assert.doesNotMatch(markup, /지하 연면적 \(㎡\)<\/span><span class="cv-input"/);
  assert.match(markup, /사업수지 검토/);
  const components = makeSpatialSession({ requestPatch: req => {
    req.plan.area_partition = 'synthetic_assumed';
    req.plan.evidence_status = 'assumed';
    req.plan.areas.observed_total_gfa_m2 = null;
  } });
  assert.equal(developmentDraft(components.view.request).gfaMode, 'components');
  assert.match(render(components), /구성 면적 합계 방식 적용 중/);
  assert.match(render(components), /기타 주거 용적률 산정 면적/);
});

test('manual FAR review saves the known-area subtotal without filling unknown components', () => {
  const request = makeSpatialSession().view.request;
  const base = developmentDraft(request);
  const draft = structuredClone(base);
  draft.gfaMode = 'far';
  draft.farMode = 'ratio';
  draft.far = '250';
  draft.area.legal_site_area_m2 = '195554.9609';
  draft.area.above_grade_excluded_m2 = '';
  draft.area.below_grade_gfa_m2 = '';
  draft.references.parcel = [];
  draft.basis = 'total_gfa_m2';

  const saved = developmentRequest(request, base, withFarSubtotalAssumption(base, draft));
  assert.equal(saved.plan.areas.assumed_total_gfa_m2, '488887.40225');
  assert.equal(saved.plan.areas.observed_total_gfa_m2, null);
  assert.equal(saved.plan.areas.above_grade_excluded_m2, null);
  assert.equal(saved.plan.areas.below_grade_gfa_m2, null);
  assert.equal(saved.plan.construction_basis, 'total_gfa_m2');
  assert.equal(resolveFieldProvenance(saved).totalGfa.label, '면적 합계 기준');

  const reopened = developmentDraft(saved);
  assert.deepEqual(withFarSubtotalAssumption(reopened, reopened), reopened);
  const detailed = structuredClone(reopened);
  detailed.area.above_grade_excluded_m2 = '1000';
  const updated = developmentRequest(saved, reopened, withFarSubtotalAssumption(reopened, detailed));
  assert.equal(updated.plan.areas.assumed_total_gfa_m2, '489887.40225');
  assert.equal(updated.plan.areas.below_grade_gfa_m2, null);

  const updatedBase = developmentDraft(updated);
  const complete = structuredClone(updatedBase);
  complete.area.below_grade_gfa_m2 = '2000';
  const full = developmentRequest(updated, updatedBase, withFarSubtotalAssumption(updatedBase, complete));
  assert.equal(full.plan.areas.assumed_total_gfa_m2, null);
  assert.equal(full.plan.areas.below_grade_gfa_m2, '2000');
});
