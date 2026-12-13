import { z } from 'zod';

const id = z.string().min(1);
const snapshot = z.string().regex(/^[a-f0-9]{64}$/);
const version = z.int().min(1);
const counter = z.int().nonnegative();
const object = z.record(z.string(), z.unknown());
const mode = z.enum(['mock', 'recorded', 'live']);
const sourceState = z.enum([
  'ready', 'empty', 'partial', 'auth_error', 'timeout', 'malformed_response',
  'missing_fields', 'stale', 'version_changed', 'source_failure', 'disabled', 'unsupported',
]);
const freshness = z.looseObject({ retrieval: id, reference: id });
const legalStatus = z.literal('needs_expert');

const ratioNumber = z.string().regex(/^\d{1,24}(?:\.\d{1,16})?$/);
const ratioText = z.string().max(2048);
export const ratioEvidenceInput = z.strictObject({
  site_id: ratioText, scope: ratioText, definition: ratioText, edition: ratioText,
  reference_date: ratioText, source: ratioText, metric: z.enum(['BCR', 'FAR']),
  approved_value: ratioNumber.nullable().optional(), legal_site_area: ratioNumber.nullable().optional(),
  building_footprint: ratioNumber.nullable().optional(), gross_floor_area: ratioNumber.nullable().optional(),
  far_floor_area: ratioNumber.nullable().optional(), plan_limit: ratioNumber.nullable().optional(),
  limit_source: ratioText.nullable().optional(), limit_kind: ratioText.nullable().optional(),
  limit_edition: ratioText.nullable().optional(), limit_applies_to_edition: ratioText.nullable().optional(),
  limit_date: ratioText.nullable().optional(), limit_scope: ratioText.nullable().optional(),
  limit_definition: ratioText.nullable().optional(), source_verified: z.boolean().optional(),
  limit_source_verified: z.boolean().optional(), far_category_resolved: z.boolean().optional(),
});
export type RatioEvidenceInput = z.infer<typeof ratioEvidenceInput>;
export const ratioDiagnosticSchema = z.object({
  contract_version: z.literal('b2-ratio-diagnostic-1'),
  binding: z.object({ site_id: id, site_version: id, source_snapshot: id }),
  evidence: ratioEvidenceInput, evidence_status: z.literal('caller_supplied_unverified'),
  arithmetic: z.object({ calculated_percent: ratioNumber.nullable(), arithmetic_status: id, reason: id.nullable() }),
  comparison: z.discriminatedUnion('state', [
    z.object({ state: z.literal('non_comparable'), reason: id, delta: z.null() }),
    z.object({ state: z.literal('comparable'), reason: z.null(), delta: z.string().regex(/^-?\d+(?:\.\d+)?$/) }),
  ]),
  legal_status: legalStatus, legal_threshold: z.null(), active_real_rules: z.literal(0), legal_approval: z.literal(false),
});
export type RatioDiagnostic = z.infer<typeof ratioDiagnosticSchema>;

export const healthSchema = z.object({
  status: z.literal('ok'), mode: z.literal('offline_examples'), production: z.literal(false),
});
export const exampleCase = z.enum(['manual', 'illustrative', 'synthetic', 'missing_area', 'gocheok_hold', 'edited', 'undo']);
export const sourceCase = z.enum([
  'mock', 'recorded', 'empty', 'auth_error', 'timeout', 'source_failure', 'stale', 'version_changed',
]);

// Keep provider-owned fields for round trips. Validate the fields used at the UI boundary.
const siteField = z.looseObject({
  value: z.unknown(),
  evidence: z.looseObject({
    status: id, reference_date: z.string().nullish(), retrieved_at: z.string().nullish(),
    spatial_scope: z.string().nullish(), unit: z.string().nullish(),
  }),
});
const identityText = z.string().regex(/^\S(?:.*\S)?$/u);
export const verifiedSiteIdentitySchema = z.strictObject({
  site_id: identityText, site_version: snapshot, source_version: identityText, source_snapshot: snapshot,
  official_site_id: identityText, jurisdiction: identityText, business_scope: identityText,
  administrative_edition: identityText,
  source_refs: z.array(z.string().regex(/^https:\/\/[^\s/]+(?:\/[^\s]*)?$/u)).min(1)
    .refine(refs => new Set(refs).size === refs.length),
});
const site = z.looseObject({ site_id: id, version: id, fields: z.record(z.string(), siteField) });
const publishedDecimal = z.string().regex(/^\d+(?:\.\d+)?$/).nullable();
const evidenceDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);
const officialUrl = z.url({ protocol: /^https$/ }).refine(value => {
  if (!URL.canParse(value)) return false;
  const url = new URL(value);
  return !url.username && !url.password;
});
const legalNotice = z.object({
  authority: id, number: id, publication_date: evidenceDate, gazette_number: version,
  official_url: officialUrl, pdf_page: version, section: id, sha256: snapshot,
  cites_prior_amendment: id.optional(),
  usage_rights: id.optional(),
  observations: z.object({
    site_area_m2: publishedDecimal, building_footprint_m2: publishedDecimal,
    gross_floor_area_m2: publishedDecimal, building_coverage_ratio_pct: publishedDecimal,
    floor_area_ratio_pct: publishedDecimal,
  }),
});
const signedDecimal = z.string().regex(/^-?\d+(?:\.\d+)?$/).nullable();
const historicalNotice = legalNotice.extend({
  edition: id,
  document_status: z.literal('original_obtained'),
});
const hubCapture = z.object({
  endpoint: officialUrl, retrieved_at: z.iso.datetime({ offset: true }), response_sha256: snapshot,
  params: object, outcome: id, pagination: z.object({ page: version, page_size: version, total: counter }).nullable(),
});
const hubComparison = z.object({
  operation: z.enum(['housing_approval', 'housing_building', 'building_permit', 'permit_building']),
  state: z.enum(['observed', 'unresolved']), reason: id.nullable(),
  captures: z.tuple([z.array(hubCapture), z.array(hubCapture)]),
  collection_complete: z.tuple([z.boolean(), z.boolean()]),
  raw_date_coverage: z.tuple([z.boolean(), z.boolean()]).nullable(),
  counts: z.tuple([counter, counter]).nullable(), added: z.array(id).nullable(), removed: z.array(id).nullable(),
  modified: z.array(z.object({ record_id: id, fields: z.record(id, z.tuple([z.string().nullable(), z.string().nullable()])) })).nullable(),
  official_amendment: z.null(),
});
const legalHistory = z.object({
  notices: z.array(historicalNotice),
  events: z.array(z.object({
    id: id.nullable(), date: evidenceDate, kind: id, official_url: officialUrl, locator: id,
    date_kind: z.enum(['publication', 'administrative_event', 'production']),
    document_status: z.enum(['original_obtained', 'official_nonpublic', 'original_not_obtained', 'disclosure_unverified']),
    effective_date: z.null(), metadata_sha256: snapshot.optional(),
  })),
  edition_comparisons: z.array(z.object({
    before: id, after: id, delta: z.record(id, signedDecimal),
    attributed_approval: id.nullable(), attribution_locator: id.nullable(),
  })),
  explicit_changes: z.array(z.object({ edition: id, pdf_page: version, section: id, description: id })),
  ratios: z.array(z.object({
    site_id: id, edition: id, reference_date: evidenceDate, source: officialUrl,
    scope: id, definition: id, metric: z.enum(['BCR', 'FAR']),
    approved_value: publishedDecimal, calculated_percent: publishedDecimal,
    legal_site_area: publishedDecimal, building_footprint: publishedDecimal,
    gross_floor_area: publishedDecimal, far_floor_area: publishedDecimal,
    plan_limit: publishedDecimal, limit_source: officialUrl.nullable(),
    limit_edition: id.nullable(), limit_applies_to_edition: id.nullable(), limit_date: evidenceDate.nullable(),
    arithmetic_status: z.enum(['matches_published', 'differs_from_published', 'unresolved']),
    reason: id.nullable(),
    limit_comparison: z.object({
      state: z.enum(['comparable', 'non_comparable']), reason: id.nullable(), delta: signedDecimal,
    }),
  })),
  buildinghub: z.object({
    comparisons: z.array(hubComparison),
    identity_verification: z.object({
      population: z.object({ state: id, reason: id, parent_id: id, building_ids: z.array(id).nullable() }),
      relationships: z.object({ project_id: id, project_identity: id, scope: id, approval_version: id, controlling_version: id }),
      quantities: z.array(z.object({ metric: id, numeric: id, difference: signedDecimal, eligibility: id })),
    }).optional(),
    reconciliation: z.object({
      state: z.literal('unresolved'), reason: id,
      notice_edition: id.optional(), housing_record: id.optional(),
      buildinghub_m2: z.object({ archArea: publishedDecimal, totArea: publishedDecimal, vlRatEstmTotArea: publishedDecimal }).nullish(),
      notice_gross_floor_area_m2: publishedDecimal.optional(), candidate_gross_delta_m2: signedDecimal.optional(),
    }),
  }),
});
const legalNoticeEvidence = z.object({
  site_id: id, site_version: snapshot, source_version: id, source_snapshot: snapshot,
  version: snapshot, official_project_id: id, usage_rights: id.optional(),
  notices: z.tuple([legalNotice, legalNotice]).refine(([a, b]) => a.number !== b.number),
  history: legalHistory.optional().catch(undefined),
  change_record: z.object({
    authority: id, number: id, record_date: evidenceDate, official_url: officialUrl,
    metadata_sha256: snapshot, document_access: z.literal('contents_unavailable'), usage_rights: id.optional(),
    change_details: z.null(), effective_date: z.null(), current_disclosure_status: z.null(),
  }),
});
const projectObservation = z.object({
  // 안정 업무 키(#294). 키 도입 전에 적재된 기록에는 없다.
  field: id.optional(),
  label: id, value: z.union([z.string(), z.number()]), unit: z.string(),
  version: id, date: evidenceDate, url: officialUrl, sha256: snapshot.nullable(),
  applied: z.boolean(), status: z.enum(['observed', 'derived', 'estimate']),
  area_basis: z.string().nullish(),
  classification: z.string().nullish(),
  is_latest_valid: z.boolean().nullish(),
});
export const redevelopmentObservation = z.object({
  field: id, label: id, value: z.union([z.string(), z.number()]), unit: z.string(),
  document_id: id, edition: id, reference_date: evidenceDate.nullable(), source_url: officialUrl,
  source_sha256: snapshot.nullable(), scope: id, verification: z.enum(['reviewed', 'derived']),
  kind: z.enum(['observed', 'approved_plan', 'published_plan', 'approved_estimate', 'realized',
    'initial_contract', 'contract_amendment', 'order_backlog', 'derived']),
  locator: z.string().optional(), limitation: z.string().optional(), limitation_detail: z.string().optional(),
  published_on: evidenceDate.optional(), decision_date: evidenceDate.optional(),
  classification: z.string().nullish(),
  is_latest_valid: z.boolean().nullish(),
  area_basis: z.string().nullish(),
  vat_basis: z.enum(['included', 'excluded', 'unknown']).optional(), participation_pct: z.number().min(0).max(100).optional(),
  source_refs: z.array(z.object({ document_id: id, url: officialUrl, sha256: snapshot })).optional(),
});
const redevelopmentNotice = z.object({
  document_id: id, edition: id, reference_date: evidenceDate, source_url: officialUrl,
  source_sha256: snapshot.nullable(), authority: id, status: z.enum(['original_obtained', 'contents_unavailable']),
  published_on: evidenceDate.nullish(),
});
export const retainedContractSchema = z.object({
  edition: id, record_id: id, receipt_no: z.string().nullable(), source_id: id, source_sha256: snapshot,
  status: id, issuer: z.string().nullable(), project_name: z.string().nullable(),
  publication_date: evidenceDate.nullable(), relationship: z.string().optional(),
  observation: z.record(z.string(), z.unknown()),
});
const retainedApproval = z.object({
  document_id: id, official_project_id: id.nullable(), event_type: z.string().nullable(), reference_date: evidenceDate.nullable(),
  publication_date: evidenceDate.nullable(), source_url: officialUrl.nullable(), source_sha256: snapshot.nullable(), edition: id,
  status: id, limitation: id, authority: z.string().optional(), effective_date: evidenceDate.nullish(),
  relationship: z.string().optional(),
  source_refs: z.array(z.object({
    source_url: z.string(), source_sha256: snapshot, source_event: id, method: id,
  })).optional(),
});
const projectAssessment = z.object({
  status: z.enum(['verified', 'observed', 'reference', 'queryable', 'missing', 'unavailable']),
  reason: id, coverage: id, use: id, count: counter.nullable(),
  sources: z.array(z.object({
    source_url: z.string().optional(), source_version: id.optional(), reference_date: z.string().optional(),
    source_record_id: id.optional(), source_id: id.optional(), relationship: z.string().optional(),
    source_sha256: snapshot.optional(), parcel_edition: id.optional(),
  })),
});
const regulatoryBindingExpected = z.object({
  catalog_id: z.string(),
  catalog_edition: z.string(),
  site_id: id,
  site_version: id,
  source_version: z.string().nullable(),
  source_snapshot: z.string().nullable(),
  official_project_id: z.string().nullable(),
});
const regulatoryBinding = z.object({
  status: id,
  expected: regulatoryBindingExpected,
  evidence_digest: snapshot.nullable(),
  reviewed_history_status: id,
  reviewed_history_digest: snapshot.nullable(),
});
const spatialEvalStatus = z.enum([
  'confirmed_observation', 'verified_absence', 'partial_coverage',
  'missing_evidence', 'source_failure', 'binding_conflict',
]);
const spatialQueryMatch = z.looseObject({
  label: z.string().nullish(),
  code: z.string().nullish(),
  relation: z.string().nullish(),
  provider_id: z.string().nullish(),
  dataset_edition: z.string().nullish(),
  geometry_quality: z.string().nullish(),
  notice_id: z.string().nullish(),
  notice_year: z.string().nullish(),
  notice_number: z.string().nullish(),
  notice: z.looseObject({ label: z.string().nullish(), url: z.string().nullish() }).nullish(),
  plan_notices: z.looseObject({
    snapshot_date: z.string().nullish(),
    boundary_status: z.string().nullish(),
    related: z.array(z.looseObject({
      label: z.string().nullish(), url: z.string().nullish(), note: z.string().nullish(),
      missing_from_snapshot: z.boolean().optional(),
    })).optional(),
  }).nullish(),
});
const spatialQueryRef = z.looseObject({
  scope: z.string().nullish(),
  basis: z.string().nullish(),
  status: z.string().nullish(),
  pnu: z.string().nullish(),
  source_edition: z.string().nullish(),
  source_record: z.string().nullish(),
  source_url: z.string().nullish(),
  source_document_url: z.string().nullish(),
  reference_date: z.string().nullish(),
  parcel_edition: z.string().nullish(),
});
const spatialQuery = z.looseObject({
  layer: z.enum(['LT_C_UQ111', 'LT_C_UQ121', 'LT_C_UQ123', 'LT_C_UPISUQ161']),
  status: spatialEvalStatus,
  evidence_status: id,
  reasons: z.array(id),
  coverage: z.enum(['full', 'partial', 'unknown']),
  project_coverage: z.enum(['partial', 'unknown']),
  scope: z.string().nullable().optional(),
  pnu: z.string().nullable().optional(),
  parcel_edition: z.string().nullable().optional(),
  dataset_edition: z.string().nullable().optional(),
  source: z.string().nullable().optional(),
  source_url: z.string().nullable().optional(),
  observed_at: z.string().nullable().optional(),
  reference_date: z.string().nullable().optional(),
  partial_reasons: z.array(z.string()).optional(),
  truncated: z.boolean().optional(),
  omitted_features: counter.optional(),
  matches: z.array(spatialQueryMatch),
  references: z.array(spatialQueryRef),
});
const spatialLayerEvaluation = z.object({
  status: spatialEvalStatus,
  reasons: z.array(id),
  project_coverage: z.enum(['partial', 'unknown']),
  queries: z.array(spatialQuery),
});
const noticeReference = z.looseObject({
  document_id: id,
  edition: id,
  reference_date: z.string().nullable(),
  source_url: z.string().nullable(),
  source_sha256: snapshot.nullable().optional(),
  scope: z.string().nullable().optional(),
  locator: z.union([z.string(), z.record(z.string(), z.unknown())]).nullable().optional(),
  relationship: z.string().nullable().optional(),
});
const ratioEvalStatus = z.enum([
  'observed', 'evidence_conflict', 'binding_conflict', 'source_failure', 'missing_evidence',
]);
const ratioObservation = z.object({
  evidence: noticeReference,
  published_percent: ratioNumber,
  definition: id,
  arithmetic: z.looseObject({
    calculated_percent: ratioNumber.nullable(),
    arithmetic_status: z.enum(['matches_published', 'differs_from_published', 'unresolved']),
    reason: id.nullable(),
    legal_site_area: ratioNumber.nullable().optional(),
    building_footprint: ratioNumber.nullable().optional(),
    far_floor_area: ratioNumber.nullable().optional(),
    gross_floor_area: ratioNumber.nullable().optional(),
    exact_fraction: z.string().optional(),
  }),
  limit_comparison: z.looseObject({
    state: z.enum(['comparable', 'non_comparable']),
    reason: id.nullable(),
    delta: signedDecimal,
    relation: z.enum(['above_limit', 'below_limit', 'at_limit']).optional(),
    evidence: noticeReference.nullable().optional(),
  }),
});
const registryObservation = z.looseObject({
  published_percent: ratioNumber,
  scope: id,
  edition: id,
  operation: id,
  pnu: id,
  record_id: id,
  dates: z.record(z.string(), z.unknown()).optional(),
  provenance: z.looseObject({
    endpoint: z.string().optional(),
    response_sha256: z.string().optional(),
    retrieved_at: z.string().optional(),
    source_url: z.string().optional(),
  }).optional(),
});
const historicalRatioChange = z.union([
  z.object({ state: z.literal('non_comparable'), delta: z.null(), reason: id }),
  z.object({
    state: z.enum(['comparable', 'non_comparable']),
    delta: signedDecimal,
    reason: id.nullable(),
    before: noticeReference,
    after: noticeReference,
  }),
]);
const ratioConflict = z.looseObject({
  evidence: noticeReference,
  fields: z.array(id),
  reason: id.optional(),
});
const ratioEvaluation = z.object({
  status: ratioEvalStatus,
  reasons: z.array(id),
  observations: z.array(ratioObservation),
  registry_observations: z.array(registryObservation),
  historical_changes: z.array(historicalRatioChange),
  conflicts: z.array(ratioConflict),
});
export const regulatoryEvaluationsSchema = z.object({
  binding: regulatoryBinding,
  spatial: z.object({
    LT_C_UQ111: spatialLayerEvaluation,
    LT_C_UQ121: spatialLayerEvaluation,
    LT_C_UQ123: spatialLayerEvaluation,
    LT_C_UPISUQ161: spatialLayerEvaluation,
  }),
  ratios: z.object({
    BCR: ratioEvaluation,
    FAR: ratioEvaluation,
  }),
  legal_status: legalStatus,
  legal_approval: z.literal(false),
});
export type RegulatoryEvaluations = z.infer<typeof regulatoryEvaluationsSchema>;
export type SpatialLayerKey = keyof RegulatoryEvaluations['spatial'];
export type SpatialLayerEvaluation = RegulatoryEvaluations['spatial'][SpatialLayerKey];
export type SpatialQueryEvaluation = SpatialLayerEvaluation['queries'][number];
export type RatioMetricKey = keyof RegulatoryEvaluations['ratios'];
export type RatioEvaluation = RegulatoryEvaluations['ratios'][RatioMetricKey];
const projectReview = z.object({
  assessment: z.record(z.string(), projectAssessment).optional(),
  identity_conflict: z.boolean().optional(),
  assessment_binding: z.object({
    catalog_id: id, catalog_edition: id, site_id: id, site_version: id,
    source_version: id, source_snapshot: snapshot, assessment_digest: snapshot,
  }).optional(),
  regulatory_evidence: z.looseObject({
    binding: z.looseObject({
      catalog_id: z.string().optional(), catalog_edition: z.string().optional(),
      site_id: z.string().optional(), site_version: z.string().optional(),
      source_version: z.string().nullable().optional(), source_snapshot: z.string().nullable().optional(),
      official_project_id: z.string().nullable().optional(), evidence_digest: z.string().optional(),
    }).optional(),
  }).optional(),
  regulatory_evaluations: regulatoryEvaluationsSchema.optional(),
  registry_identity: z.object({
    official_project_id: id, authority: id, scope: id, reference_date: evidenceDate,
    source_url: officialUrl, source_sha256: snapshot, source_event: id, edition: id,
  }).optional(),
  vicinity: z.string().optional(),
  catalog_id: id, key: id, official_project_id: id.nullable(),
  identity_url: officialUrl.nullable(), catalog_date: z.string().nullable(), status: z.enum(['partial', 'catalog_only']),
  spatial: z.array(projectObservation), finance: z.array(projectObservation),
  observations: z.array(redevelopmentObservation).optional(), notices: z.array(redevelopmentNotice).optional(),
  unavailable_fields: z.array(id).optional(),
  published_sale_schedule: z.looseObject({
    source_ref: z.string().optional(),
    reference_date: z.string().nullable().optional(),
    sale_start: z.string().nullable().optional(),
    expected_occupancy_month: z.string().nullable().optional(),
    status: z.string().optional(),
    actual_receipts_verified: z.boolean().optional(),
    note: z.string().nullable().optional(),
    entries: z.array(z.looseObject({
      kind: z.enum(['deposit', 'installment', 'balance']),
      label: z.string().optional(),
      sequence: z.number().int().optional(),
      month: z.string().nullable().optional(),
      scheduled_date: z.string().nullable().optional(),
      reference_month: z.string().nullable().optional(),
      due_rule: z.string().optional(),
      first_deposit_per_unit_krw: z.number().nullable().optional(),
      bps: z.number().int().nullable(),
      status: z.string().optional(),
    })),
  }).optional(),
  regional_evidence: z.object({
    catalog_id: id,
    record_id: id,
    source: z.object({ source_url: officialUrl, edition: id, reference_date: z.string().nullable(), source_record: id }).passthrough(),
    fields: z.record(z.string(), z.object({
      value: z.string().nullable(), raw: z.unknown(), status: id, semantic: z.string().nullable(),
      unit: z.string().nullable(), compatibility: id,
    }).passthrough()),
    assumptions: z.object({
      total_units: z.object({ value: z.number().int().positive(), field: id, evidence_id: id }).optional(),
      assumed_far_percent: z.object({ value: z.string(), field: id, evidence_id: id }).optional(),
    }),
    address: z.object({ location: z.object({
      location: z.object({ pnu: z.string().regex(/^\d{19}$/), point: z.tuple([z.number(), z.number()]) }).passthrough().nullable(),
    }).passthrough() }).passthrough(),
    development: z.record(z.string(), z.unknown()),
    identity: z.record(z.string(), z.unknown()), identity_relationship: z.record(z.string(), z.unknown()),
    scenario_date_basis: z.string().optional(),
  }).optional(),
  catalog_context: z.object({ project_type: id.nullable(), stage: id.nullable(), url: officialUrl }).optional(),
  data_availability: z.record(z.string(), z.enum(['available', 'reference', 'unknown'])).optional(),
  basic_information: z.object({ fields: z.record(z.string(), z.string().nullable()),
    source_url: officialUrl, reference_date: z.string().nullable(), catalog_edition: id, status: z.literal('observed') }).optional(),
  identification: z.looseObject({ state: z.enum(['ready', 'unavailable']), catalog_edition: id,
    relationships: z.array(z.looseObject({ dataset: id, edition: id, record_id: id,
      status: z.enum(['verified', 'supported', 'candidate', 'ambiguous', 'conflicting', 'missing']),
      source_status: z.string().nullish() })) }).optional(),
  external_evidence: z.object({
    contracts: z.array(retainedContractSchema), approvals: z.array(retainedApproval),
    contract_state: z.enum(['available', 'missing', 'unavailable']),
    approval_state: z.enum(['available', 'missing', 'unavailable']),
  }).optional(),
});
export type ProjectReview = z.infer<typeof projectReview>;
export type RedevelopmentObservation = z.infer<typeof redevelopmentObservation>;
const siteSource = z.looseObject({
  contract_version: z.literal('b1-data-v1'),
  source: z.literal('sites'),
  source_version: id,
  snapshot_id: snapshot,
  mode, state: sourceState, freshness,
  records: z.array(site).nullable(),
  total_count: counter.nullable().optional(),
  legal_notice_evidence: legalNoticeEvidence.optional().catch(undefined),
  project_review: projectReview.optional(),
});
const sourceResponse = siteSource.extend({ fallback: siteSource.nullable().optional() });
const sourceView = z.looseObject({
  contract_version: z.literal('x1-session-candidate-1'),
  mode, state: sourceState, freshness, snapshot_id: snapshot, source_version: id,
  sites: z.array(site).nullable(), fallback: siteSource.nullable(), can_select: z.boolean(),
  screening_state: z.literal('needs_data'), legal_status: legalStatus,
});
export function selectable(source: Pick<z.infer<typeof siteSource>, 'state' | 'records'>) {
  return ['ready', 'partial', 'missing_fields'].includes(source.state) && !!source.records?.length;
}

function sameCandidates(left: z.infer<typeof site>[], right: z.infer<typeof site>[]) {
  return left.length === right.length && new Set(left.map(row => row.site_id)).size === left.length &&
    left.every((row, i) => row.site_id === right[i].site_id && row.version === right[i].version);
}

export const sourceSchema = z.looseObject({
  contract_version: z.literal('review-source-1'),
  fixture_case: sourceCase,
  simulated: z.boolean(),
  response: sourceResponse,
  view: sourceView,
  financial_mapping_verified: z.literal(false),
}).refine(({ response, view }) => (
  response.snapshot_id === view.snapshot_id && response.state === view.state &&
  response.source_version === view.source_version && response.mode === view.mode &&
  view.can_select === selectable(response) &&
  (response.records === null) === (view.sites === null) &&
  sameCandidates(response.records ?? [], view.sites ?? []) &&
  (response.fallback?.snapshot_id ?? null) === (view.fallback?.snapshot_id ?? null)
), 'Source view does not match its snapshot');

export const selectionSchema = z.object({
  source_case: sourceCase,
  source_snapshot: snapshot,
  site_id: id,
  use_fallback: z.boolean(),
  confirm_assumptions: z.literal(true),
  catalog_id: id.optional(),
  regional_assumptions: z.tuple([z.literal('total_units')]).optional(),
});
const selectionReply = selectionSchema.extend({
  selected_mode: mode, original_state: sourceState, mapping_verified: z.literal(false),
});

const claimAxis = z.looseObject({
  state: z.enum(['eligible', 'limited', 'blocked', 'unknown', 'not_tested']),
  reason: id,
  source: z.array(object),
  as_of: z.array(z.string()),
  scope: id,
  next_action: id,
});
export const claimSchema = z.looseObject({
  version: z.literal('x1-claim-boundary-1'),
  source_snapshot: snapshot,
  plan_version: version,
  legal_rule_active: z.literal(false),
  legal_threshold: z.null(),
  source_state: sourceState,
  mode, usage_rights: id,
  analytical_capabilities: z.object({
    supply_quantity: z.boolean(), sale_allocation: z.boolean(), revenue: z.boolean(),
    partial_financial_analysis: z.boolean(), cash_flow: z.boolean(),
  }).optional(),
  axes: z.object({
    catalog: claimAxis, official_identity: claimAxis, spatial: claimAxis,
    administrative_edition: claimAxis, legal_applicability: claimAxis,
    finance_input: claimAxis, scenario: claimAxis,
  }),
});
export const calculationStatusSchema = z.enum([
  'not_yet_calculated',
  'partially_calculated',
  'calculated',
  'recalculation_required',
  'missing_or_conflicting_inputs',
  'calculation_failed',
  'calculating',
]);

export const unavailableMetricSchema = z.object({
  reason: z.string(),
  missing_inputs: z.array(z.string()),
});

export const financeSafetySchema = z.looseObject({
  version: z.literal('x1-finance-safety-1'),
  support: z.enum(['limited', 'partial', 'not_calculable']),
  reason: id,
  calculation_status: calculationStatusSchema.optional(),
  semantic_validation: z.literal('not_assessed'),
  unsupported: z.array(z.string()),
  warnings: z.array(z.string()),
  distribution_eligibility: z.literal('not_assessed'),
  actual_pf_eligibility: z.literal('not_assessed'),
  next_action: id,
});

export const requestSchema = z.looseObject({
  contract_version: id, model_version: id,
  plan: z.looseObject({ site_id: id, plan_id: id, version, source_version: id }),
  scenario: z.looseObject({ site_id: id, plan_id: id, scenario_id: id, version, plan_version: version }),
  budget: object, finance: object,
  semantic_scope: object.optional(),
});
export const bindingSchema = z.looseObject({
  contract_version: id, quantity_model_version: id,
  site_id: id, plan_id: id, plan_version: version, source_version: id,
  scenario_id: id, scenario_version: version, model_version: id,
  quantity_hash: snapshot, scenario_hash: snapshot, input_hash: snapshot,
});
export const comparisonBindingFields = Object.keys(bindingSchema.shape) as (keyof typeof bindingSchema.shape)[];
const period = z.looseObject({
  month: z.string().regex(/^\d{4}-\d{2}$/),
  receipts: z.int(), payments: z.int(),
  interest_paid: z.int().nullable(),
  fees_paid: z.int().nullable().optional(),
  financing_cost: z.int().optional(),
  financing_cf: z.int().optional(),
  closing_cash: z.int(), cash_deficit: z.int(),
});
const preFinancingSummarySchema = z.object({
  maximum_cash_shortfall: z.int(),
  first_shortfall_month: z.string().nullable(),
  max_shortfall_month: z.string().nullable(),
  shortfall_months: z.int(),
});
const ratioSchema = z.object({ numerator: z.int(), denominator: z.int() });
const resultLine = z.object({
  id: z.string(), side: z.enum(['revenue', 'cost']),
  economic_total: z.int().nullable(), cash_total: z.int().nullable().optional(),
  allocations: z.array(z.int()).nullable().optional(),
});
const financeCostEvidence = z.object({
  value: z.int().nonnegative(), unit: z.literal('KRW'), status: z.literal('assumed'),
  note: z.string().trim().min(1), as_of: z.string(),
});
export const financeCostAllocationMethodSchema = z.enum(['cumulative_deficit', 'uniform', 'manual']);
export type FinanceCostAllocationMethod = z.infer<typeof financeCostAllocationMethodSchema>;
export const financeCostAssumptionSchema = z.discriminatedUnion('mode', [
  z.object({ mode: z.enum(['unknown', 'excluded', 'monthly']) }),
  z.object({ mode: z.literal('total'), total: financeCostEvidence.nullable(), allocation_method: financeCostAllocationMethodSchema.optional(), allocation_weights: z.record(z.string(), z.string()).optional() }),
  z.object({ mode: z.literal('range'), lower: financeCostEvidence.nullable(), upper: financeCostEvidence.nullable() }),
]);
export type FinanceCostAssumption = z.infer<typeof financeCostAssumptionSchema>;
const financeCostScenario = z.object({
  finance_cost: z.int(), scoped_margin_after_finance: z.int().optional(),
  construction_and_financing_cost_coverage_ratio: ratioSchema.optional(),
  additional_funding_required: z.int().optional(), remaining_funds: z.int().optional(),
});
export const financeCostScenariosSchema = z.object({ lower: financeCostScenario, upper: financeCostScenario });
export type FinanceCostScenarios = z.infer<typeof financeCostScenariosSchema>;
const result = z.discriminatedUnion('status', [
  z.looseObject({
    status: z.literal('calculated'), binding: bindingSchema,
    unavailable_metrics: z.record(z.string(), unavailableMetricSchema).optional(),
    actual_project_verified: z.literal(false), product_contract_approved: z.literal(false),
    currency: z.literal('KRW'), period_unit: z.literal('month'),
    finance_cost_assumption: financeCostAssumptionSchema.optional(),
    economics: z.looseObject({
      revenue: z.int(), cost_before_finance: z.int(), finance_cost: z.int(),
      scoped_margin_before_finance: z.int(), scoped_margin_after_finance: z.int(),
      construction_cost_coverage_ratio: ratioSchema.nullable(),
      construction_and_financing_cost_coverage_ratio: ratioSchema.nullable(),
      additional_funding_required: z.int(), remaining_funds: z.int(),
    }),
    periods: z.array(period).min(1),
    pre_financing_summary: preFinancingSummarySchema.optional(),
    lines: z.array(resultLine).optional(),
    closing_cash: z.int(), maximum_cash_deficit: z.int(),
  }),
  z.looseObject({
    status: z.enum(['stale', 'blocked_missing_inputs']),
    binding: bindingSchema, economics: z.null(), periods: z.null(),
    finance_cost_assumption: financeCostAssumptionSchema.optional(),
    finance_cost_scenarios: financeCostScenariosSchema.optional(),
    priced_sale_rows: z.array(z.object({ row_id: z.string(), type_id: z.string(), units: z.int(),
      price_krw: z.int(), amount_krw: z.int() })).optional(),
    project_cash_flow: z.array(z.object({ month: z.string(), receipts: z.int(), payments: z.int(),
      project_cf: z.int(), cumulative_project_cf: z.int(), cash_shortfall: z.int().optional() })).nullable().optional(),
    pre_financing_summary: preFinancingSummarySchema.nullable().optional(),
    financing_cost_dependency: z.string().optional(),
    scoped_metrics: z.record(z.string(), z.union([z.int(), z.boolean(), ratioSchema])).optional(),
    lines: z.array(resultLine).optional(),
    reason: z.string().optional(),
    semantic_reason: z.string().optional(),
    unavailable_metrics: z.record(z.string(), unavailableMetricSchema).optional(),
    // #296: display-only totals of a calculated Run with a semantic error; never a gate input.
    display_only_metrics: z.record(z.string(), z.int()).optional(),
  }),
]);
export const mappingSchema = z.looseObject({ site_id: id, site_version: id, snapshot_id: snapshot, plan_site_id: id });
const screening = z.looseObject({
  contract_version: z.literal('b2-screening-1'),
  state: id,
  rule_scope: z.looseObject({ active_real_rules: z.literal(0), activation: id.optional() }),
  result: z.looseObject({ threshold: z.string().nullable() }).nullable(),
}).refine(s => s.result === null || (s.rule_scope.activation !== undefined &&
  (s.rule_scope.activation === 'synthetic' || s.result.threshold === null)));
export const quantityResultSchema = z.looseObject({
  site_id: id,
  plan_id: id,
  plan_version: version,
  source_version: id,
  reference_date: z.string(),
  model_version: id,
  input_snapshot_hash: z.string(),
  area_unit: z.literal('m2'),
  evidence_status: z.string().optional(),
  values: z.record(z.string(), z.unknown()),
  issues: z.record(z.string(), z.string()).optional(),
});
export type QuantityResult = z.infer<typeof quantityResultSchema>;
export const restoreVerificationSchema = z.object({
  revision: version,
  items: z.array(z.object({
    kind: z.enum(['pf', 'market_price']),
    target: z.enum(['interest_rate', 'price_row']),
    row_id: z.string().nullable(), state: z.enum(['verified', 'unverified']), reason: z.string().nullable(),
  })),
});
export type RestoreVerification = z.infer<typeof restoreVerificationSchema>;
export const viewSchema = z.looseObject({
  contract_version: z.literal('x1-session-candidate-1'),
  revision: version, request_sequence: counter, snapshot_id: snapshot,
  mode, source_state: sourceState, freshness, mapping: mappingSchema, source: sourceResponse,
  request: requestSchema,
  result: result.nullable(),
  quantity_result: quantityResultSchema.nullable().optional(),
  can_undo: z.boolean().optional(),
  calculation_state: z.enum(['current', 'stale', 'calculating', 'error']),
  calculation_status: calculationStatusSchema.optional(),
  calculation_error: z.object({ code: id, retryable: z.literal(true) }).nullable(),
  screening_state: id,
  screening: screening.nullable(), screening_mapping: object.nullable(), screening_input: object.nullable(), rule_id: id.nullable(),
  legal_status: legalStatus,
  mapping_verified: z.literal(false), finance_is_legal_approval: z.literal(false),
  actual_project_verified: z.literal(false),
  claim_boundary: claimSchema,
  finance_safety: financeSafetySchema,
  restore_verification: restoreVerificationSchema.optional(),
}).refine(view => (
  view.snapshot_id === view.source.snapshot_id && view.snapshot_id === view.mapping.snapshot_id &&
  view.source_state === view.source.state && view.mode === view.source.mode &&
  view.claim_boundary.source_snapshot === view.snapshot_id &&
  view.claim_boundary.source_state === view.source_state && view.claim_boundary.mode === view.mode &&
  view.claim_boundary.plan_version === view.request.plan.version &&
  view.mapping.plan_site_id === view.request.plan.site_id &&
  view.request.scenario.site_id === view.request.plan.site_id &&
  view.request.scenario.plan_id === view.request.plan.plan_id &&
  view.request.scenario.plan_version === view.request.plan.version
), 'Session evidence does not match its source or plan');

const sessionRef = z.object({ session_id: id, event_version: counter });
export const sessionSchema = sessionRef.extend({
  view: viewSchema, operation_id: id.optional(), job_id: id.optional(), source_selection: selectionReply.optional(),
});
export const deletionSchema = z.object({ deleted: z.literal(true) });

export const metricSchema = z.union([
  z.object({ baseline: z.int(), alternative: z.int(), delta: z.int(), reason: z.null() }),
  z.object({ baseline: z.null(), alternative: z.null(), delta: z.null(), reason: id }),
]);
// #295: 각 Run 자신의 요약 값. 한쪽만 산출돼도 산출된 쪽 값을 유지한다(서버 comparison.schema.json summary_values).
const independentSide = z.object({
  revenue: z.int().nullable(), cost_before_finance: z.int().nullable(), finance_cost: z.int().nullable(),
  scoped_margin_before_finance: z.int().nullable(), scoped_margin_after_finance: z.int().nullable(),
  additional_funding_required: z.int().nullable(), remaining_funds: z.int().nullable(),
  pre_financing_max_cash_shortfall: z.int().nullable().optional(),
  closing_cash: z.int().nullable(), maximum_cash_deficit: z.int().nullable(),
});
const comparisonScope = {
  contract_version: z.literal('x1-comparison-candidate-1'),
  scope: z.literal('scenario_only'), legal_status: legalStatus,
};
const comparison = z.discriminatedUnion('state', [
  z.object({
    ...comparisonScope, state: z.literal('not_comparable'), reason: id,
    pair_id: z.null(), metrics: z.null(), periods: z.null(),
  }),
  z.object({
    ...comparisonScope, state: z.literal('comparable'), reason: z.null(), pair_id: snapshot,
    currency: z.literal('KRW'), delta_definition: z.literal('alternative_minus_baseline'),
    metrics: z.object({
      revenue: metricSchema, cost_before_finance: metricSchema, finance_cost: metricSchema,
      scoped_margin_before_finance: metricSchema, scoped_margin_after_finance: metricSchema,
      additional_funding_required: metricSchema, remaining_funds: metricSchema,
      pre_financing_max_cash_shortfall: metricSchema.optional(),
      closing_cash: metricSchema, maximum_cash_deficit: metricSchema,
    }),
    periods: z.array(z.object({
      month: period.shape.month,
      metrics: z.object({
        receipts: metricSchema, payments: metricSchema, project_cf: metricSchema, financing_cf: metricSchema,
        closing_cash: metricSchema,
        interest_paid: metricSchema, fees_paid: metricSchema,
      }),
    })),
    changed_input_paths: z.array(z.string()),
    identities: z.tuple([comparisonIdentity(), comparisonIdentity()]),
    // 서버 스키마에서 선택 필드: 없으면 화면은 지금처럼 metrics만 쓴다.
    independent_values: z.object({ baseline: independentSide, alternative: independentSide }).optional(),
  }),
]);
function comparisonIdentity() {
  return z.object({ binding: bindingSchema.strict(), revision: version, request_sequence: counter, source_snapshot: snapshot });
}
export const comparisonSchema = z.object({
  comparison, baseline: sessionRef, alternative: sessionRef,
});

export type ExampleCase = z.infer<typeof exampleCase>;
export type SourceCase = z.infer<typeof sourceCase>;
export type SiteSource = z.infer<typeof siteSource>;
export type SourceSelection = z.infer<typeof selectionSchema>;
export type ReviewRequest = z.infer<typeof requestSchema>;
export type Session = z.infer<typeof sessionSchema>;
export type Comparison = z.infer<typeof comparisonSchema>;
export type Command =
  | { operation: 'edit'; request: ReviewRequest }
  // 저장본 복원(#317): edit와 같되 서버가 저장된 PF·시장 근거를 대상별로 다시 확인한다.
  | { operation: 'restore'; request: ReviewRequest }
  | { operation: 'attach_screening'; input: Record<string, unknown>; rule_id: string; mapping: Record<string, unknown> }
  | { operation: 'undo' | 'begin' | 'calculate' }
  | { operation: 'complete' | 'cancel'; job_id: string };
