import assert from 'node:assert/strict';
import test from 'node:test';
import * as nodeModule from 'node:module';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create, type ReactTestInstance, type ReactTestRenderer } from 'react-test-renderer';
import { sessionSchema, type RegulatoryEvaluations, type Session } from '../src/contracts';
import { EvidenceReader } from '../src/features/evidence/EvidenceReader';
import { groupSpatialQueries } from '../src/features/evidence/evidence-reader';
import { buildScreeningModel } from '../src/features/screening/screening-presentation';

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
const CATALOG_EDITION = 'molit:15160169:' + HASH_A;
const CATALOG_ID = CATALOG_EDITION + ':1081';
const SOURCE_URL = 'https://example.org/screening/source';

function baseSession(mutate: (raw: Record<string, any>) => void = () => {}): Session {
  const axis = (state: string, reason: string) => ({
    state, reason, source: [], as_of: [], scope: 'recorded', next_action: 'inspect',
  });
  const sharedQuery = (layer: string, status: 'confirmed_observation' | 'verified_absence', matches: object[] = []) => ({
    layer,
    status,
    evidence_status: status === 'confirmed_observation' ? 'spatial_reference' : 'no_match',
    reasons: [],
    coverage: 'full',
    project_coverage: 'partial',
    scope: 'reference_parcel',
    pnu: '1153010600101480001',
    parcel_edition: 'parcel-2026',
    dataset_edition: 'vworld:20261201',
    source: '국토교통부 · VWorld',
    source_url: 'https://example.org/vworld',
    matches,
    references: [{ scope: 'reference_parcel', source_edition: 'atlas-1', source_record: 'rec-1', reference_date: '2026-12-01' }],
  });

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
      reviewed_history_status: 'missing',
      reviewed_history_digest: null,
    },
    spatial: {
      LT_C_UQ111: {
        status: 'confirmed_observation',
        reasons: ['project_extent_unverified'],
        project_coverage: 'partial',
        queries: [sharedQuery('LT_C_UQ111', 'confirmed_observation', [
          { label: '제3종일반주거지역', code: 'UQA123', relation: 'overlap' },
          { label: '제2종일반주거지역', code: 'UQA122', relation: 'overlap' },
        ])] as any,
      },
      LT_C_UQ121: {
        status: 'verified_absence',
        reasons: ['project_extent_unverified'],
        project_coverage: 'partial',
        queries: [sharedQuery('LT_C_UQ121', 'verified_absence')] as any,
      },
      LT_C_UQ123: {
        status: 'verified_absence',
        reasons: ['project_extent_unverified'],
        project_coverage: 'partial',
        queries: [sharedQuery('LT_C_UQ123', 'verified_absence')] as any,
      },
      LT_C_UPISUQ161: {
        status: 'verified_absence',
        reasons: ['project_extent_unverified'],
        project_coverage: 'partial',
        queries: [sharedQuery('LT_C_UPISUQ161', 'verified_absence')] as any,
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
          limit_comparison: { state: 'non_comparable', reason: 'applicable_limit_unverified', delta: null },
        }],
        registry_observations: [],
        historical_changes: [],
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
          limit_comparison: { state: 'non_comparable', reason: 'applicable_limit_unverified', delta: null },
        }],
        registry_observations: [],
        historical_changes: [],
        conflicts: [],
      },
    },
    legal_status: 'needs_expert',
    legal_approval: false,
  };

  const sharedEv = {
    status: 'observed',
    source_id: 'OA-22856',
    source_version: 'catalog-2026',
    source_url: SOURCE_URL,
    reference_date: '2026-12-01',
    spatial_scope: 'Dated source catalog; current participation opportunity not assessed',
  };

  const raw: Record<string, any> = {
    session_id: 'sess-redesign-1',
    event_version: 0,
    view: {
      contract_version: 'x1-session-candidate-1',
      revision: 1,
      request_sequence: 1,
      snapshot_id: HASH_A,
      mode: 'recorded',
      source_state: 'partial',
      freshness: { retrieval: 'recorded', reference: 'current' },
      mapping: { site_id: 'site-1', site_version: HASH_B, snapshot_id: HASH_A, plan_site_id: 'site-1' },
      source: {
        contract_version: 'b1-data-v1',
        source: 'sites',
        source_version: 'source-v1',
        snapshot_id: HASH_A,
        mode: 'recorded',
        state: 'partial',
        freshness: { retrieval: 'recorded', reference: 'current' },
        records: [{
          site_id: 'site-1',
          version: HASH_B,
          fields: {
            site_name: { value: '고척4구역', evidence: { ...sharedEv } },
            district: { value: '서울특별시 구로구', evidence: { ...sharedEv } },
            project_type: { value: '1)재개발', evidence: { ...sharedEv } },
            project_stage: { value: '6)관리처분인가', evidence: { ...sharedEv } },
            housing_total: { value: 983, evidence: { ...sharedEv } },
            lot_address: { value: '고척동 148-1', evidence: { ...sharedEv } },
          },
        }],
        project_review: {
          catalog_id: CATALOG_ID,
          key: 'gocheok4',
          official_project_id: '530900000056X73',
          identity_url: SOURCE_URL,
          catalog_date: '2026-12-01',
          status: 'partial',
          basic_information: {
            fields: { 시도: '서울특별시', 시군구: '구로구', 구역명칭: '고척4구역' },
            source_url: SOURCE_URL,
            reference_date: '2026-12-01',
            catalog_edition: CATALOG_EDITION,
            status: 'observed',
          },
          spatial: [],
          finance: [],
          regulatory_evidence: { binding: { evidence_digest: HASH_C } },
          regulatory_evaluations: evals,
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

test('Screening groups shared regulatory scope once, preserves multiple classifications, and avoids L3/redundant counts', () => {
  const session = baseSession();
  const markup = renderToStaticMarkup(<CandidateSummary session={session} />);

  // Shared group scope notice appears once; PNU and dataset_edition do not clutter default /screening.
  assert.match(markup, /참고 필지 기준으로 조회한 결과입니다\. 사업지 전체 경계는 아직 확인되지 않았습니다/);
  assert.equal(markup.includes('1153010600101480001'), false);
  assert.equal(markup.includes('vworld:20261201'), false);
  assert.equal(markup.includes('건폐율 · 용적률'), true);
  assert.equal(markup.includes('건</li>'), false);
  assert.equal(markup.includes('항목</span>'), false);

  // Multiple observed classifications remain distinguishable.
  assert.match(markup, /제3종일반주거지역 · 제2종일반주거지역/);
  assert.match(markup, /조회 범위 내 해당 규제 없음/);
});

test('Screening surfaces arithmetic mismatch and missing/sparse states accurately without fabricating values', () => {
  const mismatch = baseSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.observations[0].arithmetic = {
      calculated_percent: '21.50',
      arithmetic_status: 'differs_from_published',
      reason: null,
      legal_site_area: '33672.80',
      building_footprint: '7239.65',
    };
  });
  const mismatchMarkup = renderToStaticMarkup(<CandidateSummary session={mismatch} />);
  assert.match(mismatchMarkup, /고시 수치\(20\.25%\)와 재산정\(21\.50%\) 불일치/);
  assert.match(mismatchMarkup, /고시 비율 산식 불일치 확인/);

  // Sparse catalog-only project with missing regulatory_evaluations and missing ratio evidence.
  const sparse = baseSession(raw => {
    raw.view.source.project_review.status = 'catalog_only';
    raw.view.source.project_review.official_project_id = null;
    raw.view.source.project_review.identity_url = null;
    delete raw.view.source.project_review.regulatory_evaluations;
    raw.view.claim_boundary.axes.official_identity = {
      state: 'unknown', reason: 'official_crosswalk_unverified', source: [], as_of: [], scope: 'recorded', next_action: 'verify',
    };
  });
  const sparseMarkup = renderToStaticMarkup(<CandidateSummary session={sparse} />);
  assert.match(sparseMarkup, /사업지 목록 기록/);
  assert.match(sparseMarkup, /공식 사업 연결 확인/);
  assert.match(sparseMarkup, /사업지 전체 경계 확인/);
});

test('EvidenceReader groups identical sources once, keeps differing editions/scopes separate, and isolates restricted fields', async () => {
  const session = baseSession(raw => {
    // Give housing_total a different source edition so it must NOT merge with OA-22856 catalog-2026!
    raw.view.source.records[0].fields.housing_total.evidence.source_version = 'catalog-2025';
    // Restrict lot_address field so it must NOT appear in any shared source group!
    raw.view.source.records[0].fields.lot_address.evidence.usage_rights = 'restricted';
  });

  // Verify spatial query grouping merges identical queries (4 layers -> 1 group) and separates differing scopes.
  const evals = session.view.source.project_review!.regulatory_evaluations!;
  assert.equal(groupSpatialQueries(evals).length, 1);

  const splitEvals = structuredClone(evals);
  splitEvals.spatial.LT_C_UQ123.queries[0].scope = 'partial_schedule_parcel';
  splitEvals.spatial.LT_C_UQ123.queries[0].pnu = '2820010100100010001';
  assert.equal(groupSpatialQueries(splitEvals).length, 2);

  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<EvidenceReader session={session} entry="screening" />); });
  const trigger = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '근거·판본 열람')[0];
  await act(async () => { trigger.props.onClick(); });

  const recordsTab = renderer.root.findAll(node => node.type === 'button' && textOf(node).includes('사업지 기록'))[0];
  await act(async () => { recordsTab.props.onClick(); });

  const sourceGroups = renderer.root.findAll(node => node.props['data-testid'] === 'source-observation-group');
  // 2 distinct groups (catalog-2026 vs catalog-2025), NOT 5 repeated cards, and restricted lot_address is excluded.
  assert.equal(sourceGroups.length, 2);
  const fullText = textOf(renderer.root);
  assert.equal(fullText.includes('고척동 148-1'), false, 'restricted field value must never leak through shared source');
  assert.match(fullText, /기록 주소: 이용 제한으로 이 항목의 근거를 표시할 수 없습니다/);
  await act(async () => { renderer.unmount(); });
});

test('Screening contextual entry buttons open the matching EvidenceReader category directly', async () => {
  const session = baseSession();
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<CandidateSummary session={session} />); });

  const spatialBtn = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '상세 근거 보기')[0];
  await act(async () => { spatialBtn.props.onClick({ currentTarget: spatialBtn }); });

  const spatialNav = renderer.root.findAll(node => node.type === 'button' && node.props['aria-pressed'] !== undefined && textOf(node).includes('공간 규제'))[0];
  assert.equal(spatialNav.props['aria-pressed'], true);

  const closeBtn = renderer.root.findAll(node => node.type === 'button' && node.props['aria-label'] === '근거 열람 닫기')[0];
  await act(async () => { closeBtn.props.onClick(); });

  const noticesBtn = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '고시 이력 및 상세 근거')[0];
  await act(async () => { noticesBtn.props.onClick({ currentTarget: noticesBtn }); });

  const noticesNav = renderer.root.findAll(node => node.type === 'button' && node.props['aria-pressed'] !== undefined && textOf(node).includes('인가·고시'))[0];
  assert.equal(noticesNav.props['aria-pressed'], true);
  await act(async () => { renderer.unmount(); });
});

test('Screening model derives non-fabricated document classification from structured metadata', () => {
  const session = baseSession(raw => {
    raw.view.source.project_review.spatial = [
      {
        field: 'total_units',
        label: '총 세대수',
        value: 983,
        unit: '세대',
        version: '구로구 고시 제2025-134호',
        date: '2025-08-14',
        url: SOURCE_URL,
        sha256: null,
        applied: true,
        status: 'observed',
      },
      {
        field: 'general_sale_units',
        label: '일반분양',
        value: 576,
        unit: '세대',
        version: '입주자모집공고',
        date: '2025-05-08',
        url: 'https://example.org/sale-notice',
        sha256: null,
        applied: true,
        status: 'observed',
      },
    ];
  });
  const model = buildScreeningModel(session);
  assert.ok(model.documents.some(d => d.title === '인가 물량'));
  assert.ok(model.documents.some(d => d.title === '최초 분양공고'));
});

test('C1: restricted logical fields never fall back to basic_information, catalog_context, or regional_evidence', () => {
  const session = baseSession(raw => {
    raw.view.source.records[0].fields.site_name.evidence.usage_rights = 'restricted';
    raw.view.source.records[0].fields.district.evidence.usage_rights = 'denied';
    raw.view.source.records[0].fields.project_type.evidence.usage_rights = 'revoked';
    raw.view.source.records[0].fields.project_stage.evidence.usage_rights = 'expired';
    raw.view.source.records[0].fields.housing_total.evidence.usage_rights = 'restricted';
    raw.view.source.project_review.basic_information.fields = {
      시도: '서울특별시',
      시군구: '구로구',
      구역명칭: '비밀구역',
      사업유형: '1)재개발',
      '현 사업추진단계': '6)관리처분인가',
      '공급 예정 세대수': '983',
    };
    raw.view.source.project_review.catalog_context = {
      project_type: '1)재개발',
      stage: '6)관리처분인가',
      url: SOURCE_URL,
    };
  });
  const model = buildScreeningModel(session);
  assert.equal(model.context.siteName, null);
  assert.deepEqual(model.context.attributes, []);

  // Missing (non-restricted) fields still fall back normally.
  const missingSession = baseSession(raw => {
    delete raw.view.source.records[0].fields.district;
    raw.view.source.project_review.basic_information.fields = { 시도: '서울특별시', 시군구: '구로구' };
  });
  const missingModel = buildScreeningModel(missingSession);
  assert.ok(missingModel.context.attributes.some(a => a.label === '관할 지역' && a.value === '서울특별시 구로구'));
});

test('C2: rejected legal_notice_evidence binding prevents raw notice documents and amendment warnings', () => {
  const session = baseSession(raw => {
    raw.view.source.legal_notice_evidence = {
      site_id: 'site-1',
      site_version: 'wrong-site-version',
      source_version: 'source-v1',
      source_snapshot: HASH_A,
      version: HASH_B,
      official_project_id: '530900000056X73',
      notices: [
        {
          authority: '구로구', number: '2022-121', publication_date: '2022-09-29', gazette_number: 1,
          official_url: SOURCE_URL, pdf_page: 1, section: '1', sha256: HASH_A,
          observations: { site_area_m2: '100', building_footprint_m2: '20', gross_floor_area_m2: '200', building_coverage_ratio_pct: '20.00', floor_area_ratio_pct: '200.00' },
        },
        {
          authority: '구로구', number: '2025-134', publication_date: '2025-08-14', gazette_number: 2,
          official_url: SOURCE_URL, pdf_page: 1, section: '1', sha256: HASH_B,
          observations: { site_area_m2: '100', building_footprint_m2: '20', gross_floor_area_m2: '200', building_coverage_ratio_pct: '20.25', floor_area_ratio_pct: '269.80' },
        },
      ],
      change_record: {
        authority: '구로구', number: '도시개발과-8442', record_date: '2026-08-28',
        official_url: SOURCE_URL, metadata_sha256: HASH_C, document_access: 'contents_unavailable',
        change_details: null, effective_date: null, current_disclosure_status: null,
      },
    };
  });
  const model = buildScreeningModel(session);
  assert.equal(model.ratios?.BCR.laterChangeNote, null);
  assert.equal(model.documents.some(d => d.detail?.includes('도시개발과-8442')), false);
  assert.equal(model.documents.some(d => d.title === '인가·변경 고시'), false);
});

test('C3: historical change is omitted when it does not correspond to the displayed primary observation', () => {
  const session = baseSession(raw => {
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.historical_changes = [{
      state: 'comparable',
      delta: '0.48',
      reason: null,
      before: { document_id: '2018-257', edition: '2018-257', reference_date: '2018-12-20', source_url: SOURCE_URL },
      after: { document_id: '2022-121', edition: '2022-121', reference_date: '2022-09-29', source_url: SOURCE_URL },
    }];
  });
  const model = buildScreeningModel(session);
  assert.equal(model.ratios?.BCR.publishedPercent, '20.25');
  assert.equal(model.ratios?.BCR.historicalNote, null);
});

test('C4: conflicting notice hashes or incompatible editions are never merged across screening and EvidenceReader', async () => {
  const session = baseSession(raw => {
    raw.view.source.legal_notice_evidence = {
      site_id: 'site-1',
      site_version: HASH_B,
      source_version: 'source-v1',
      source_snapshot: HASH_A,
      version: HASH_B,
      official_project_id: '530900000056X73',
      notices: [
        {
          authority: '구로구', number: '2022-121', publication_date: '2022-09-29', gazette_number: 1,
          official_url: SOURCE_URL, pdf_page: 1, section: '1', sha256: HASH_A,
          observations: { site_area_m2: '100', building_footprint_m2: '20', gross_floor_area_m2: '200', building_coverage_ratio_pct: '20.07', floor_area_ratio_pct: '269.80' },
        },
        {
          authority: '구로구', number: '2025-134', publication_date: '2025-08-14', gazette_number: 2,
          official_url: SOURCE_URL, pdf_page: 1, section: '1', sha256: HASH_B,
          observations: { site_area_m2: '100', building_footprint_m2: '20', gross_floor_area_m2: '200', building_coverage_ratio_pct: '20.25', floor_area_ratio_pct: '269.80' },
        },
      ],
      change_record: {
        authority: '구로구', number: '도시개발과-8442', record_date: '2026-08-28',
        official_url: SOURCE_URL, metadata_sha256: HASH_C, document_access: 'contents_unavailable',
        change_details: null, effective_date: null, current_disclosure_status: null,
      },
    };
    // Add an approval record with the SAME document_id '2025-134' but a DIFFERENT sha256!
    raw.view.source.project_review.notices = [{
      document_id: '2025-134',
      edition: '2025-134-alt',
      reference_date: '2025-08-14',
      source_url: SOURCE_URL,
      source_sha256: HASH_C,
      authority: '구로구',
      status: 'original_obtained',
    }];
    // Add an unmatched ratio observation with the same document_id '2025-134' but a DIFFERENT sha256!
    raw.view.source.project_review.regulatory_evaluations.ratios.BCR.observations[0].evidence.source_sha256 = HASH_C;
  });

  const model = buildScreeningModel(session);
  // Both the bound notice and the conflicting-hash approval survive in documents!
  assert.equal(model.documents.filter(d => d.detail?.includes('2025-134')).length, 2);
  // C5: no screening-level finance-terms requirement.
  assert.equal(model.requirements.some(r => r.id === 'finance-terms'), false);

  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<EvidenceReader session={session} entry="screening" />); });
  const trigger = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '근거·판본 열람')[0];
  await act(async () => { trigger.props.onClick(); });
  const noticesText = textOf(renderer.root);
  assert.match(noticesText, /비교표 외 독립 고시 관측/);
  assert.match(noticesText, /연결된 인가·고시 기록/);
  await act(async () => { renderer.unmount(); });
});

test('C6 & C8: conflicting-version details are preserved and internal PF tracking identifiers are omitted', async () => {
  const session = baseSession(raw => {
    raw.view.source.records[0].fields.site_name.evidence.conflicting_versions = [
      { source_id: 'OA-22856', source_version: 'v1', reference_date: '2025-01-01', effective_status: 'superseded' },
      { source_id: 'OA-22856', source_version: 'v2', reference_date: '2026-01-01', effective_status: 'effective' },
    ];
    raw.view.source.project_review.identification = {
      state: 'ready',
      catalog_edition: CATALOG_EDITION,
      relationships: [{
        dataset: 'pf:internal_track',
        edition: 'pf:internal:snapshot:123',
        record_id: 'obs-9999',
        status: 'supported',
      }],
    };
  });

  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<EvidenceReader session={session} entry="screening" />); });
  const trigger = renderer.root.findAll(node => node.type === 'button' && textOf(node) === '근거·판본 열람')[0];
  await act(async () => { trigger.props.onClick(); });

  const financeTab = renderer.root.findAll(node => node.type === 'button' && textOf(node).includes('금융·PF'))[0];
  await act(async () => { financeTab.props.onClick(); });
  const financeText = textOf(renderer.root);
  assert.equal(financeText.includes('pf:internal_track'), false);
  assert.equal(financeText.includes('obs-9999'), false);

  const recordsTab = renderer.root.findAll(node => node.type === 'button' && textOf(node).includes('사업지 기록'))[0];
  await act(async () => { recordsTab.props.onClick(); });
  const recordsText = textOf(renderer.root);
  assert.match(recordsText, /상충 판본 비교/);
  assert.match(recordsText, /2025-01-01/);
  assert.match(recordsText, /대체됨/);
  assert.match(recordsText, /효력 있음/);
  await act(async () => { renderer.unmount(); });
});
