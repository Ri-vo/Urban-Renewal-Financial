import assert from 'node:assert/strict';
import test from 'node:test';
import * as nodeModule from 'node:module';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create, type ReactTestInstance, type ReactTestRenderer } from 'react-test-renderer';
import { ApiError, createApiClient } from '../src/api';
import { sessionSchema, sourceSchema, type RegulatoryEvaluations, type Session } from '../src/contracts';
import { reviewState } from '../src/state';
import { briefEvidenceState, evidenceContext, judgmentEvidence, projectRegulatoryEvaluations } from '../src/features/evidence/evidence-reader';
import { ClaimBoundary } from '../src/features/screening/ClaimBoundary';
import { EvidenceReader } from '../src/features/evidence/EvidenceReader';

type Load = (url: string, context: unknown, next: (url: string, context: unknown) => unknown) => unknown;
const cssLoader = `export function load(url, context, next) {
  if (url.endsWith('.css')) return { format: 'module', source: '', shortCircuit: true };
  return next(url, context);
}`;
if (typeof (nodeModule as unknown as { registerHooks?: unknown }).registerHooks === 'function') {
  (nodeModule as unknown as { registerHooks(hooks: { load: Load }): void }).registerHooks({
    load: (url, context, next) => url.endsWith('.css') ? { format: 'module', source: '', shortCircuit: true } : next(url, context),
  });
} else if (typeof nodeModule.register === 'function') {
  nodeModule.register('data:text/javascript,' + encodeURIComponent(cssLoader));
}
if (!('self' in globalThis)) Object.assign(globalThis, { self: globalThis });
const { CandidateSummary } = await import('../src/features/screening/ScreeningSummary');

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const HASH_A = 'a'.repeat(64);
const HASH_B = 'b'.repeat(64);
const HASH_C = 'c'.repeat(64);
const HASH_D = 'd'.repeat(64);
const CATALOG_EDITION = 'molit:15160169:' + HASH_A;
const CATALOG_ID = CATALOG_EDITION + ':806';
const SOURCE_URL = 'https://example.org/regulatory/notice';
const LIMIT_URL = 'https://example.org/regulatory/limit';

function makeEvaluations(override: (e: RegulatoryEvaluations) => void = () => {}): RegulatoryEvaluations {
  const evals: RegulatoryEvaluations = {
    binding: {
      status: 'verified',
      expected: {
        catalog_id: CATALOG_ID,
        catalog_edition: CATALOG_EDITION,
        site_id: 'site-1',
        site_version: HASH_B,
        source_version: 'source-v1',
        source_snapshot: HASH_A,
        official_project_id: '530900000056X73',
      },
      evidence_digest: HASH_C,
      reviewed_history_status: 'verified',
      reviewed_history_digest: HASH_D,
    },
    spatial: {
      LT_C_UQ111: {
        status: 'confirmed_observation',
        reasons: ['project_extent_unverified'],
        project_coverage: 'partial',
        queries: [{
          layer: 'LT_C_UQ111',
          status: 'confirmed_observation',
          evidence_status: 'spatial_reference',
          reasons: [],
          coverage: 'full',
          project_coverage: 'partial',
          scope: 'reference_parcel',
          pnu: '1153010600101480001',
          parcel_edition: 'parcel-ed-1',
          dataset_edition: 'vworld:planning:20261201',
          source: '국토교통부 · VWorld 2D Data',
          source_url: 'https://example.org/planning/zoning',
          matches: [{ label: '제2종일반주거지역', code: 'UQA122', relation: 'overlap' }],
          references: [{ scope: 'reference_parcel', source_edition: 'atlas-ed-1', source_record: 'rec-1', reference_date: '2026-12-01' }],
        }],
      },
      LT_C_UQ121: {
        status: 'verified_absence',
        reasons: ['project_extent_unverified'],
        project_coverage: 'partial',
        queries: [{
          layer: 'LT_C_UQ121',
          status: 'verified_absence',
          evidence_status: 'no_match',
          reasons: [],
          coverage: 'full',
          project_coverage: 'partial',
          scope: 'reference_parcel',
          pnu: '1153010600101480001',
          parcel_edition: 'parcel-ed-1',
          dataset_edition: 'vworld:planning:20261201',
          matches: [],
          references: [{ scope: 'reference_parcel', source_edition: 'atlas-ed-1' }],
        }],
      },
      LT_C_UQ123: {
        status: 'partial_coverage',
        reasons: ['outside_dataset_footprint', 'project_extent_unverified'],
        project_coverage: 'partial',
        queries: [{
          layer: 'LT_C_UQ123',
          status: 'partial_coverage',
          evidence_status: 'partial',
          reasons: ['outside_dataset_footprint'],
          coverage: 'partial',
          project_coverage: 'partial',
          scope: 'partial_schedule_parcel',
          pnu: '2820010100100010001',
          parcel_edition: 'parcel-ed-2',
          dataset_edition: 'vworld:planning:20261201',
          matches: [{ label: '최고고도지구', code: 'UQC001', relation: 'contained' }],
          references: [{ scope: 'partial_schedule_parcel', source_edition: 'r8:membership', source_record: 'lot-1' }],
        }],
      },
      LT_C_UPISUQ161: {
        status: 'source_failure',
        reasons: ['planning_edition_unavailable', 'project_extent_unverified'],
        project_coverage: 'unknown',
        queries: [{
          layer: 'LT_C_UPISUQ161',
          status: 'source_failure',
          evidence_status: 'unavailable',
          reasons: ['planning_edition_unavailable'],
          coverage: 'unknown',
          project_coverage: 'unknown',
          scope: 'reference_point',
          matches: [],
          references: [],
        }],
      },
    },
    ratios: {
      BCR: {
        status: 'observed',
        reasons: [],
        observations: [{
          evidence: {
            document_id: '2025-134',
            edition: '2025-134',
            reference_date: '2025-08-14',
            source_url: SOURCE_URL,
            source_sha256: HASH_A,
            scope: 'published_project_site',
            locator: { pdf_page: 4, section: '6' },
          },
          published_percent: '20.25',
          definition: 'footprint_over_site_area',
          arithmetic: {
            calculated_percent: '20.25',
            arithmetic_status: 'matches_published',
            reason: null,
            legal_site_area: '33672.80',
            building_footprint: '6820.3287',
          },
          limit_comparison: {
            state: 'comparable',
            reason: null,
            delta: '0.25',
            relation: 'above_limit',
            evidence: {
              document_id: 'limit-2024',
              edition: 'limit-2024',
              reference_date: '2024-01-01',
              source_url: LIMIT_URL,
            },
          },
        }],
        registry_observations: [{
          published_percent: '19.80',
          scope: 'retained_parcel_record',
          edition: 'bh-snap-1',
          operation: 'building_permit',
          pnu: '1153010600101480001',
          record_id: 'permit-99',
          provenance: { source_url: 'https://example.org/bh/permit-99' },
        }],
        historical_changes: [{
          state: 'comparable',
          delta: '0.18',
          reason: null,
          before: { document_id: '2022-121', edition: '2022-121', reference_date: '2022-09-29', source_url: SOURCE_URL },
          after: { document_id: '2025-134', edition: '2025-134', reference_date: '2025-08-14', source_url: SOURCE_URL },
        }],
        conflicts: [],
      },
      FAR: {
        status: 'observed',
        reasons: ['applicable_limit_unverified'],
        observations: [{
          evidence: {
            document_id: '2025-134',
            edition: '2025-134',
            reference_date: '2025-08-14',
            source_url: SOURCE_URL,
          },
          published_percent: '269.80',
          definition: 'far_counted_floor_area_over_site_area',
          arithmetic: {
            calculated_percent: null,
            arithmetic_status: 'unresolved',
            reason: 'far_floor_area_missing',
          },
          limit_comparison: {
            state: 'non_comparable',
            reason: 'applicable_limit_unverified',
            delta: null,
          },
        }],
        registry_observations: [],
        historical_changes: [{ state: 'non_comparable', delta: null, reason: 'comparable_historical_editions_unverified' }],
        conflicts: [],
      },
    },
    legal_status: 'needs_expert',
    legal_approval: false,
  };
  override(evals);
  return evals;
}

function makeRawSession(mutate: (raw: Record<string, any>) => void = () => {}): Session {
  const axis = (state: string, reason: string) => ({
    state, reason, source: [], as_of: [], scope: 'recorded', next_action: 'inspect',
  });
  const notice = (num: string, day: string) => ({
    authority: '서울특별시 구로구', number: num, publication_date: day, gazette_number: 1,
    official_url: SOURCE_URL, pdf_page: 1, section: '1', sha256: HASH_A,
    observations: {
      site_area_m2: '33672.80', building_footprint_m2: '6820.3287',
      gross_floor_area_m2: '147240.4031', building_coverage_ratio_pct: '20.25', floor_area_ratio_pct: '269.80',
    },
  });
  const raw: Record<string, any> = {
    session_id: 'sess-reg-1',
    event_version: 0,
    view: {
      contract_version: 'x1-session-candidate-1',
      revision: 1,
      request_sequence: 1,
      snapshot_id: HASH_A,
      mode: 'recorded',
      source_state: 'partial',
      freshness: { retrieval: 'recorded', reference: 'unverified' },
      mapping: { site_id: 'site-1', site_version: HASH_B, snapshot_id: HASH_A, plan_site_id: 'site-1' },
      source: {
        contract_version: 'b1-data-v1',
        source: 'sites',
        source_version: 'source-v1',
        snapshot_id: HASH_A,
        mode: 'recorded',
        state: 'partial',
        freshness: { retrieval: 'recorded', reference: 'unverified' },
        records: [{
          site_id: 'site-1',
          version: HASH_B,
          fields: {
            site_name: { value: '고척4 테스트', evidence: { status: 'observed', source_id: 'OA-22856', source_url: SOURCE_URL, reference_date: '2026-12-01' } },
          },
        }],
        legal_notice_evidence: {
          site_id: 'site-1',
          site_version: HASH_B,
          source_version: 'source-v1',
          source_snapshot: HASH_A,
          version: HASH_D,
          official_project_id: '530900000056X73',
          notices: [notice('2022-121', '2022-09-29'), notice('2025-134', '2025-08-14')],
          change_record: {
            authority: '구로구', number: '도시개발과-8442', record_date: '2026-01-01',
            official_url: SOURCE_URL, metadata_sha256: HASH_A, document_access: 'contents_unavailable',
            change_details: null, effective_date: null, current_disclosure_status: null,
          },
        },
        project_review: {
          catalog_id: CATALOG_ID,
          key: 'gocheok4',
          official_project_id: '530900000056X73',
          identity_url: SOURCE_URL,
          catalog_date: '2026-12-01',
          status: 'partial',
          spatial: [],
          finance: [],
          regulatory_evidence: { binding: { evidence_digest: HASH_C } },
          regulatory_evaluations: makeEvaluations(),
        },
      },
      request: {
        contract_version: 'dev1-v1',
        model_version: 'model-1',
        plan: { site_id: 'site-1', plan_id: 'p1', version: 1, source_version: 'source-v1' },
        scenario: { site_id: 'site-1', plan_id: 'p1', scenario_id: 's1', version: 1, plan_version: 1 },
        budget: {},
        finance: {},
      },
      result: null,
      calculation_state: 'stale',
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
        source_snapshot: HASH_A,
        plan_version: 1,
        legal_rule_active: false,
        legal_threshold: null,
        source_state: 'partial',
        mode: 'recorded',
        usage_rights: 'unverified',
        axes: {
          catalog: axis('eligible', 'catalog_row_observed'),
          official_identity: axis('eligible', 'reviewed_project_link'),
          spatial: axis('limited', 'dated_spatial_evidence'),
          administrative_edition: axis('limited', 'dated_approval_evidence'),
          legal_applicability: axis('blocked', 'needs_expert'),
          finance_input: axis('unknown', 'stale'),
          scenario: axis('blocked', 'stale'),
        },
      },
      finance_safety: {
        version: 'x1-finance-safety-1',
        support: 'not_calculable',
        reason: 'stale',
        semantic_validation: 'not_assessed',
        unsupported: [],
        warnings: [],
        distribution_eligibility: 'not_assessed',
        actual_pf_eligibility: 'not_assessed',
        next_action: 'refresh',
      },
    },
  };
  mutate(raw);
  return sessionSchema.parse(raw);
}

function textOf(node: ReactTestInstance | string): string {
  return typeof node === 'string' ? node : node.children.map(textOf).join('');
}

test('contracts & api client reject regulatory_evaluations binding mismatches on projectSource and select', async () => {
  const validSession = makeRawSession();
  const validSourceReply = sourceSchema.parse({
    contract_version: 'review-source-1',
    fixture_case: 'recorded',
    simulated: false,
    response: validSession.view.source,
    view: {
      contract_version: 'x1-session-candidate-1',
      mode: 'recorded',
      state: 'partial',
      freshness: validSession.view.freshness,
      snapshot_id: HASH_A,
      source_version: 'source-v1',
      sites: validSession.view.source.records,
      fallback: null,
      can_select: true,
      screening_state: 'needs_data',
      legal_status: 'needs_expert',
    },
    financial_mapping_verified: false,
  });

  const okClient = createApiClient({
    fetch: async () => new Response(JSON.stringify(validSourceReply), { status: 200 }),
  });
  const ok = await okClient.projectSource(CATALOG_ID);
  assert.equal(ok.response.project_review?.regulatory_evaluations?.spatial.LT_C_UQ111.status, 'confirmed_observation');

  const badSourceReply = structuredClone(validSourceReply);
  badSourceReply.response.project_review!.regulatory_evaluations!.binding.expected.catalog_id = CATALOG_EDITION + ':999';
  const badClient = createApiClient({
    fetch: async () => new Response(JSON.stringify(badSourceReply), { status: 200 }),
  });
  await assert.rejects(() => badClient.projectSource(CATALOG_ID), (err: unknown) => err instanceof ApiError && err.kind === 'binding_mismatch');

  const badSelectReply = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.binding.evidence_digest = HASH_B;
  });
  const selectReply = {
    ...badSelectReply,
    source_selection: {
      source_case: 'recorded',
      source_snapshot: HASH_A,
      site_id: 'site-1',
      use_fallback: false,
      confirm_assumptions: true,
      catalog_id: CATALOG_ID,
      selected_mode: 'recorded',
      original_state: 'partial',
      mapping_verified: false,
    },
  };
  const selectClient = createApiClient({
    fetch: async () => new Response(JSON.stringify(selectReply), { status: 200 }),
  });
  await assert.rejects(() => selectClient.select({
    source_case: 'recorded',
    source_snapshot: HASH_A,
    site_id: 'site-1',
    use_fallback: false,
    confirm_assumptions: true,
    catalog_id: CATALOG_ID,
  }), (err: unknown) => err instanceof ApiError && err.kind === 'binding_mismatch');
});

test('state validation suppresses misbound, conflicted, or mismatched regulatory evaluations', () => {
  const valid = makeRawSession();
  const bound = reviewState.regulatoryEvaluations(valid);
  assert.equal(bound?.state, 'bound');

  const digestMismatch = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.binding.evidence_digest = HASH_B;
  });
  const blockedDigest = reviewState.regulatoryEvaluations(digestMismatch);
  assert.equal(blockedDigest?.state, 'binding_conflict');
  assert.deepEqual(blockedDigest?.evaluations.spatial.LT_C_UQ111.queries, []);
  assert.deepEqual(blockedDigest?.evaluations.ratios.BCR.observations, []);

  const wrongSite = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.binding.expected.site_id = 'other-site';
  });
  assert.equal(reviewState.regulatoryEvaluations(wrongSite)?.state, 'binding_conflict');

  const serverConflict = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.binding.status = 'source_snapshot_mismatch';
  });
  const blockedServer = reviewState.regulatoryEvaluations(serverConflict);
  assert.equal(blockedServer?.state, 'binding_conflict');
  assert.equal(blockedServer?.reason, 'source_snapshot_mismatch');
  assert.deepEqual(blockedServer?.evaluations.ratios.BCR.observations, []);

  const serverMissing = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.binding.status = 'missing';
  });
  const missingResult = reviewState.regulatoryEvaluations(serverMissing);
  assert.equal(missingResult?.state, 'bound');
  assert.equal(missingResult?.evaluations.spatial.LT_C_UQ111.status, 'missing_evidence');
  assert.equal(missingResult?.evaluations.ratios.BCR.status, 'missing_evidence');
});

test('Screening UI displays independent spatial layers, partial intersections, ratio diagnostics, and preserves expert hold', () => {
  const session = makeRawSession();
  const markup = renderToStaticMarkup(<CandidateSummary session={session} />);

  // Overall legal applicability stays expert-review / undetermined.
  assert.match(markup, /법적 적용 상태/);
  assert.match(markup, /전문가 검토 필요/);
  assert.match(markup, /미판정/);

  // 4 independent spatial layers and distinct evidence-derived statuses.
  assert.match(markup, /용도지역.*교차 확인/);
  assert.match(markup, /제2종일반주거지역.*걸침/);
  assert.match(markup, /경관지구.*조회 범위 내 부재/);
  assert.match(markup, /고도지구.*부분 커버리지/);
  // Partial coverage preserves observed intersection!
  assert.match(markup, /최고고도지구.*포함.*부분 범위 관측/);
  assert.match(markup, /지구단위계획.*원천 실패/);
  assert.match(markup, /계획 자료 기준 범위 밖/);
  assert.match(markup, /활성 계획 판본 조회 불가/);

  // BCR & FAR independent ratio evaluations, arithmetic, history, limit comparison, and BuildingHUB.
  assert.match(markup, /건폐율 \(BCR\).*고시 관측 확인/);
  assert.match(markup, /20\.25%/);
  assert.match(markup, /산식: 산식 일치/);
  assert.match(markup, /상한 비교: .*상한 초과.*0\.25%p.*법적 준수 판정 아님/);
  assert.match(markup, /역사 비교: 2022-121 \(2022-09-29\) → 2025-134 \(2025-08-14\) · 변화 0\.18%p/);
  assert.match(markup, /BuildingHUB 보존 기록/);
  assert.match(markup, /19\.80%/);
  assert.match(markup, /용적률 \(FAR\).*고시 관측 확인/);
  assert.match(markup, /269\.80%/);
  assert.match(markup, /용적률 산정 연면적 없음/);
  assert.match(markup, /적용 상한 근거·판본 미확인/);

  // ClaimBoundary axes reflect regulatory evaluations.
  const claimMarkup = renderToStaticMarkup(<ClaimBoundary session={session} />);
  assert.match(claimMarkup, /근거별 평가/);
  assert.match(claimMarkup, /고시 관측/);
});

test('Screening UI suppresses conflicting notice observations, preserves verified ones, and respects evidence gates', () => {
  const conflicted = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.status = 'evidence_conflict';
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.observations = [];
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.conflicts = [{
      evidence: { document_id: 'same-day', edition: 'same-day', reference_date: '2025-01-01', source_url: SOURCE_URL },
      fields: ['legal_site_area_m2'],
    }];
  });
  const conflictMarkup = renderToStaticMarkup(<CandidateSummary session={conflicted} />);
  assert.match(conflictMarkup, /건폐율 \(BCR\).*고시 판본 충돌/);
  assert.match(conflictMarkup, /고시 판본·수치 충돌이 확인되어 해당 고시 이력을 단일 관측값으로 채택하지 않습니다/);
  assert.equal(conflictMarkup.includes('20.25%'), false, 'conflicting BCR observation must not appear as unqualified');

  // Independently verified observation survives alongside unrelated conflict record.
  const partialConflict = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.status = 'evidence_conflict';
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.conflicts = [{
      evidence: { document_id: 'same-day', edition: 'same-day', reference_date: '2025-01-01', source_url: SOURCE_URL },
      fields: ['legal_site_area_m2'],
    }];
  });
  const partialConflictMarkup = renderToStaticMarkup(<CandidateSummary session={partialConflict} />);
  assert.match(partialConflictMarkup, /건폐율 \(BCR\).*고시 판본 충돌/);
  assert.match(partialConflictMarkup, /same-day/);
  assert.match(partialConflictMarkup, /20\.25%/);

  // Restricted rights or stale freshness hides source URLs, match labels, PNUs, values, and ClaimBoundary summary badges.
  for (const mutateGate of [
    (raw: Record<string, any>) => { raw.view.claim_boundary.usage_rights = 'restricted'; },
    (raw: Record<string, any>) => { raw.view.freshness.reference = 'stale'; raw.view.source.freshness.reference = 'stale'; },
    (raw: Record<string, any>) => { raw.view.source_state = 'timeout'; raw.view.source.state = 'timeout'; raw.view.claim_boundary.source_state = 'timeout'; },
  ]) {
    const gated = makeRawSession(mutateGate);
    const gatedMarkup = renderToStaticMarkup(<CandidateSummary session={gated} />);
    assert.equal(gatedMarkup.includes('제2종일반주거지역'), false);
    assert.equal(gatedMarkup.includes('20.25%'), false);
    assert.equal(gatedMarkup.includes('1153010600101480001'), false);

    const claimGated = renderToStaticMarkup(<ClaimBoundary session={gated} />);
    assert.equal(claimGated.includes('범위 내 관측'), false, 'gated ClaimBoundary must not show 범위 내 관측');
    assert.equal(claimGated.includes('고시 관측'), false, 'gated ClaimBoundary must not show 고시 관측');
    assert.match(claimGated, /표시 제한/);
  }
});

test('EvidenceReader exposes regulatory provenance and invalidates immediately on project, snapshot, or binding changes', async () => {
  const session = makeRawSession();
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<EvidenceReader session={session} entry="screening" />); });
  const trigger = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '근거·판본 열람')[0];
  await act(async () => { trigger.props.onClick(); });

  const openText = JSON.stringify(renderer.toJSON());
  assert.match(openText, /규제 근거·판본 및 조회 범위/);
  assert.match(openText, /vworld:planning:20261201/);
  assert.match(openText, /1153010600101480001/);
  assert.match(openText, /limit-2024/);
  assert.match(openText, /permit-99/);

  // Changing snapshot or regulatory digest while open invalidates immediately and hides data.
  const changed = makeRawSession(raw => {
    raw.view.snapshot_id = HASH_B;
    raw.view.mapping.snapshot_id = HASH_B;
    raw.view.source.snapshot_id = HASH_B;
    raw.view.claim_boundary.source_snapshot = HASH_B;
    raw.view.source.legal_notice_evidence.source_snapshot = HASH_B;
    raw.view.source.project_review.regulatory_evaluations.binding.expected.source_snapshot = HASH_B;
  });
  await act(async () => { renderer.update(<EvidenceReader session={changed} entry="screening" />); });
  const staleText = JSON.stringify(renderer.toJSON());
  assert.match(staleText, /열람 중 후보·판본·입력 또는 자료 상태가 바뀌었습니다/);
  assert.equal(staleText.includes('제2종일반주거지역'), false);
  assert.equal(staleText.includes('permit-99'), false);
  await act(async () => { renderer.unmount(); });

  // Direct projection check for digest change & briefEvidenceState check.
  const context = evidenceContext(session, 'brief');
  const digestChanged = makeRawSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.binding.evidence_digest = HASH_B;
    raw.view.source.project_review.regulatory_evidence.binding.evidence_digest = HASH_B;
  });
  assert.deepEqual(projectRegulatoryEvaluations(digestChanged, context), { state: 'stale', reason: 'context_changed' });

  const savedEvidence = judgmentEvidence(session);
  assert.equal(savedEvidence?.regulatoryDigest, HASH_C);
  assert.equal(briefEvidenceState(savedEvidence, digestChanged).recheck, 'evidence_changed');
});
