import { z } from 'zod';
import { selectable, sessionSchema } from '../../contracts';
import type {
  RegulatoryEvaluations, Session, SiteSource, SpatialLayerKey, SpatialQueryEvaluation,
} from '../../contracts';
import { boundRegulatoryEvaluations, reviewState } from '../../state';
import type { JudgmentEvidence } from '../../state';

export type EvidenceEntry = 'inspector' | 'screening' | 'brief';
export type EvidenceCategory =
  | 'notices'
  | 'spatial'
  | 'planning'
  | 'construction'
  | 'finance'
  | 'market'
  | 'records';
export interface EvidenceContext {
  entry: EvidenceEntry;
  sessionId: string;
  eventVersion: number;
  siteId: string;
  siteVersion: string;
  snapshot: string;
  planId: string;
  planVersion: number;
  scenarioId: string;
  scenarioVersion: number;
  sourceVersion: string;
  noticeVersion?: string;
  regulatoryDigest?: string;
  regulatoryBinding?: string;
}

// Context identity only: never persist Run amounts, notes or legal conclusions here.
export function evidenceContext(session: Session, entry: EvidenceEntry): EvidenceContext {
  const { view } = session;
  const row = selectedEvidenceRow(view.source, view.mapping.site_id, view.mapping.site_version);
  const noticeVersion = row && boundLegalNotices(view.source, row)?.version;
  const evals = view.source.project_review?.regulatory_evaluations;
  const regulatoryDigest = evals?.binding.evidence_digest ?? undefined;
  const regulatoryBinding = evals ? evals.binding.status : undefined;
  return { entry, sessionId: session.session_id, eventVersion: session.event_version,
    siteId: view.mapping.site_id, siteVersion: view.mapping.site_version,
    snapshot: view.snapshot_id, planId: view.request.plan.plan_id,
    planVersion: view.request.plan.version, scenarioId: view.request.scenario.scenario_id,
    scenarioVersion: view.request.scenario.version, sourceVersion: view.source.source_version,
    ...(noticeVersion ? { noticeVersion } : {}),
    ...(regulatoryDigest ? { regulatoryDigest } : {}),
    ...(regulatoryBinding ? { regulatoryBinding } : {}) };
}

export function sameEvidenceContext(context: EvidenceContext, session: Session): boolean {
  const current = evidenceContext(session, context.entry);
  return current.noticeVersion === context.noticeVersion &&
    current.regulatoryDigest === context.regulatoryDigest &&
    current.regulatoryBinding === context.regulatoryBinding &&
    (Object.keys(current) as (keyof EvidenceContext)[]).every(key => current[key] === context[key]);
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value : null;
}

// A supplied URL is a reference only, not proof of document access or legal authority.
export function evidenceUrl(value: unknown): string | null {
  const raw = text(value);
  if (!raw) return null;
  try {
    const url = new URL(raw);
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password ? url.href : null;
  } catch { return null; }
}

type Candidate = NonNullable<SiteSource['records']>[number];
type EvidenceField = Candidate['fields'][string];
type CandidateContext = {
  siteId: string;
  siteVersion: string;
  mode: SiteSource['mode'];
  sourceVersion: string;
  snapshot: string;
  noticeVersion?: string;
  regulatoryDigest?: string;
  regulatoryBinding?: string;
};

export function candidateEvidenceContext(source: SiteSource, site: Candidate): CandidateContext {
  const noticeVersion = boundLegalNotices(source, site)?.version;
  const evals = source.project_review?.regulatory_evaluations;
  const regulatoryDigest = evals?.binding.evidence_digest ?? undefined;
  const regulatoryBinding = evals ? evals.binding.status : undefined;
  return { siteId: site.site_id, siteVersion: site.version, mode: source.mode,
    sourceVersion: source.source_version, snapshot: source.snapshot_id,
    ...(noticeVersion ? { noticeVersion } : {}),
    ...(regulatoryDigest ? { regulatoryDigest } : {}),
    ...(regulatoryBinding ? { regulatoryBinding } : {}) };
}

export function selectedEvidenceRow(source: SiteSource, siteId: string, siteVersion: string) {
  const rows = source.records?.filter(row => row.site_id === siteId && row.version === siteVersion);
  return rows?.length === 1 ? rows[0] : undefined;
}

const restrictedRights = ['denied', 'revoked', 'expired', 'restricted'];
export function evidenceRightsRestricted(value: unknown) {
  return typeof value === 'string' && restrictedRights.includes(value);
}

export function boundLegalNotices(source: SiteSource, row: Candidate) {
  const evidence = source.legal_notice_evidence;
  if (!evidence || source.mode !== 'recorded' || evidenceSourceStale(source.freshness) ||
      evidenceRightsRestricted(evidence.usage_rights) ||
      evidence.notices.some(notice => evidenceRightsRestricted(notice.usage_rights)) ||
      evidenceRightsRestricted(evidence.change_record.usage_rights) ||
      evidenceRightsRestricted(row.fields.source_code?.evidence.usage_rights) ||
      evidence.site_id !== row.site_id || evidence.site_version !== row.version ||
      evidence.source_version !== source.source_version || evidence.source_snapshot !== source.snapshot_id) return null;
  const history = evidence.history;
  if (history && (history.notices.some(notice => evidenceRightsRestricted(notice.usage_rights)) ||
      history.ratios.some(ratio => ratio.site_id !== row.site_id || !history.notices.some(notice =>
        notice.edition === ratio.edition && notice.official_url === ratio.source &&
        notice.publication_date === ratio.reference_date)))) {
    return { ...evidence, history: undefined };
  }
  return evidence;
}

const legalHold = { ruleActive: false, threshold: null, status: 'needs_expert' } as const;

function evidenceSourceStale(freshness: SiteSource['freshness']) {
  return freshness.retrieval === 'stale' || freshness.reference === 'stale';
}

function projectLegalNotices(source: SiteSource, row: Candidate) {
  const evidence = boundLegalNotices(source, row);
  if (!evidence) return null;
  return {
    ...evidence,
    comparison: 'available',
    currentApplicability: 'unresolved',
    workflowImpact: { legalDetermination: 'hold', assumedFinance: 'existing_eligibility' },
  } as const;
}

function sourceMetadata(evidence: { source_id?: unknown; source_version?: unknown; reference_date?: unknown }) {
  return {
    sourceId: text(evidence.source_id),
    version: text(evidence.source_version),
    referenceDate: text(evidence.reference_date),
  };
}

// B1 supplies provenance. Review providers may explicitly supply these optional
// document details; absence or invalid values leave the individual facts unknown.
const documentAccess = z.enum(['attachment_unavailable', 'not_found', 'access_denied']);
const versionEvidence = z.object({
  source_id: z.string().nullish().catch(null),
  source_version: z.string().nullish().catch(null),
  reference_date: z.string().nullish().catch(null),
  effective_status: z.enum(['effective', 'not_yet_effective', 'superseded', 'unknown']).optional().catch(undefined),
});

function originalDocument(evidence: EvidenceField['evidence'], sourceUrl: string | null) {
  const access: z.infer<typeof documentAccess> | 'not_verified' =
    documentAccess.safeParse(evidence.document_access).data ?? 'not_verified';
  const page = sourceUrl?.match(/#page=([1-9][0-9]*)(?:&|$)/)?.[1];
  const locator = access === 'access_denied' ? null : text(evidence.document_locator) ?? (page ? `페이지 ${page}` : null);
  const conflicts = Array.isArray(evidence.conflicting_versions) && access !== 'access_denied'
    ? evidence.conflicting_versions.flatMap(value => {
      const parsed = versionEvidence.safeParse(value);
      if (!parsed.success) return [];
      const provenance = sourceMetadata(parsed.data);
      return provenance.sourceId || provenance.version || provenance.referenceDate
        ? [{ ...provenance, effectiveStatus: parsed.data.effective_status ?? 'unknown' as const }]
        : [];
    })
    : [];
  return { access, locator, legalEdition: null, conflicts: conflicts.length > 1 ? conflicts : [] } as const;
}

function projectField(source: SiteSource, row: Candidate, field: string, rights: string) {
  const item = Object.hasOwn(row.fields, field) ? row.fields[field] : undefined;
  if (!item) return { state: 'unavailable', reason: 'field_unavailable' } as const;
  const evidence = item.evidence;
  if (evidenceRightsRestricted(evidence.usage_rights)) {
    return { state: 'unavailable', reason: 'rights_restricted' } as const;
  }
  const sourceUrl = evidenceUrl(evidence.source_url);
  const original = originalDocument(evidence, sourceUrl);
  const recordId = typeof evidence.source_record_id === 'number' && Number.isInteger(evidence.source_record_id)
    ? String(evidence.source_record_id) : text(evidence.source_record_id);
  return {
    state: 'available' as const, field,
    observation: { value: item.value, status: evidence.status, unit: text(evidence.unit) },
    source: { id: text(evidence.source_id), url: original.access === 'access_denied' ? null : sourceUrl,
      version: text(evidence.source_version), recordId, referenceDate: text(evidence.reference_date),
      retrievedAt: text(evidence.retrieved_at), scope: text(evidence.spatial_scope), mode: source.mode, state: source.state },
    original,
    rights: { status: rights, documentPermission: 'unknown' as const },
  };
}

export function projectCandidateEvidence(source: SiteSource | undefined, current: CandidateContext | null,
  opened: CandidateContext, field: string) {
  if (!source || !current) return { state: 'stale', reason: 'context_changed' } as const;
  if (!selectable(source) || evidenceSourceStale(source.freshness)) {
    return { state: 'unavailable', reason: 'source_unavailable' } as const;
  }
  const row = selectedEvidenceRow(source, current.siteId, current.siteVersion);
  if (!row) return { state: 'unavailable', reason: 'selected_site_unavailable' } as const;
  const actual = candidateEvidenceContext(source, row);
  const keys = Object.keys(actual) as (keyof CandidateContext)[];
  if (opened.noticeVersion !== actual.noticeVersion || current.noticeVersion !== actual.noticeVersion ||
      opened.regulatoryDigest !== actual.regulatoryDigest || current.regulatoryDigest !== actual.regulatoryDigest ||
      opened.regulatoryBinding !== actual.regulatoryBinding || current.regulatoryBinding !== actual.regulatoryBinding ||
      keys.some(key => actual[key] !== opened[key] || actual[key] !== current[key])) {
    return { state: 'stale', reason: 'context_changed' } as const;
  }
  if (evidenceRightsRestricted(source.usage_rights) || evidenceRightsRestricted(row.usage_rights)) {
    return { state: 'unavailable', reason: 'rights_restricted' } as const;
  }
  const value = projectField(source, row, field, 'unknown');
  return value.state === 'available' ? { ...value, notices: projectLegalNotices(source, row), applicability: { ...legalHold, nextAction: null } } : value;
}

/** 근거를 열 수 없는 원천 상태 코드. 조회 가능한 상태인데 막히는 경우는 기준일(stale)뿐이다. */
export function evidenceSourceIssue(state: string, ...freshness: SiteSource['freshness'][]) {
  if (!['ready', 'partial', 'missing_fields'].includes(state)) return state;
  return freshness.some(evidenceSourceStale) ? 'stale' : null;
}

// Shared access gate for every Session evidence surface (Reader, Screening claims and summary).
export function sessionEvidence(session: Session) {
  const { view } = session;
  const source = view.source;
  if (evidenceSourceIssue(view.source_state, source.freshness, view.freshness)) {
    return { state: 'unavailable', reason: 'source_unavailable', sourceState: view.source_state } as const;
  }
  const claim = reviewState.claim(session);
  if (!claim) return { state: 'unavailable', reason: 'claim_unbound' } as const;
  if (evidenceRightsRestricted(claim.usage_rights) || evidenceRightsRestricted(source.usage_rights)) {
    return { state: 'unavailable', reason: 'rights_restricted' } as const;
  }
  const row = selectedEvidenceRow(source, view.mapping.site_id, view.mapping.site_version);
  if (!row) return { state: 'unavailable', reason: 'selected_site_unavailable' } as const;
  if (evidenceRightsRestricted(row.usage_rights)) return { state: 'unavailable', reason: 'rights_restricted' } as const;
  return { state: 'available', row, source, claim } as const;
}

export function projectEvidence(input: Session, context: EvidenceContext, field: string) {
  const parsed = sessionSchema.safeParse(input);
  if (!parsed.success) return { state: 'unavailable', reason: 'invalid_session' } as const;
  const session = parsed.data;
  if (!sameEvidenceContext(context, session)) return { state: 'stale', reason: 'context_changed' } as const;
  const bound = sessionEvidence(session);
  if (bound.state !== 'available') return bound;
  const { source, row, claim } = bound;
  const value = projectField(source, row, field, claim.usage_rights);
  if (value.state !== 'available') return value;
  return {
    ...value, context: { ...context }, notices: projectLegalNotices(source, row),
    applicability: { ...legalHold,
      reason: claim.axes.legal_applicability.reason, nextAction: claim.axes.legal_applicability.next_action },
    calculation: { state: session.view.calculation_state, legalApproval: false as const },
  };
}

export type ProjectedRegulatoryEvaluations =
  | { state: 'available'; evaluations: RegulatoryEvaluations; bindingState: 'bound' | 'binding_conflict'; bindingReason?: string }
  | { state: 'stale'; reason: 'context_changed' }
  | { state: 'unavailable'; reason: string; sourceState?: string };

export function projectRegulatoryEvaluations(input: Session, context: EvidenceContext): ProjectedRegulatoryEvaluations {
  const parsed = sessionSchema.safeParse(input);
  if (!parsed.success) return { state: 'unavailable', reason: 'invalid_session' };
  const session = parsed.data;
  if (!sameEvidenceContext(context, session)) return { state: 'stale', reason: 'context_changed' };
  const bound = sessionEvidence(session);
  if (bound.state !== 'available') return bound;
  const result = reviewState.regulatoryEvaluations(session);
  if (!result) return { state: 'unavailable', reason: 'regulatory_evaluations_missing' };
  return result.state === 'bound'
    ? { state: 'available', evaluations: result.evaluations, bindingState: 'bound' }
    : { state: 'available', evaluations: result.evaluations, bindingState: 'binding_conflict', bindingReason: result.reason };
}

export function projectCandidateRegulatoryEvaluations(
  source: SiteSource | undefined,
  current: CandidateContext | null,
  opened: CandidateContext,
): ProjectedRegulatoryEvaluations {
  if (!source || !current) return { state: 'stale', reason: 'context_changed' };
  if (!selectable(source) || evidenceSourceStale(source.freshness)) {
    return { state: 'unavailable', reason: 'source_unavailable', sourceState: source.state };
  }
  const row = selectedEvidenceRow(source, current.siteId, current.siteVersion);
  if (!row) return { state: 'unavailable', reason: 'selected_site_unavailable' };
  const actual = candidateEvidenceContext(source, row);
  const keys = Object.keys(actual) as (keyof CandidateContext)[];
  if (opened.noticeVersion !== actual.noticeVersion || current.noticeVersion !== actual.noticeVersion ||
      opened.regulatoryDigest !== actual.regulatoryDigest || current.regulatoryDigest !== actual.regulatoryDigest ||
      opened.regulatoryBinding !== actual.regulatoryBinding || current.regulatoryBinding !== actual.regulatoryBinding ||
      keys.some(key => actual[key] !== opened[key] || actual[key] !== current[key])) {
    return { state: 'stale', reason: 'context_changed' };
  }
  if (evidenceRightsRestricted(source.usage_rights) || evidenceRightsRestricted(row.usage_rights)) {
    return { state: 'unavailable', reason: 'rights_restricted' };
  }
  const result = boundRegulatoryEvaluations(source);
  if (!result) return { state: 'unavailable', reason: 'regulatory_evaluations_missing' };
  return result.state === 'bound'
    ? { state: 'available', evaluations: result.evaluations, bindingState: 'bound' }
    : { state: 'available', evaluations: result.evaluations, bindingState: 'binding_conflict', bindingReason: result.reason };
}

export function judgmentEvidence(session: Session | null): JudgmentEvidence | null {
  if (!session) return null;
  const bound = sessionEvidence(session);
  if (bound.state !== 'available') return null;
  const { row, source } = bound;
  const references = new Map<string, JudgmentEvidence['references'][number]>();
  for (const { evidence } of Object.values(row.fields)) {
    if (evidenceRightsRestricted(evidence.usage_rights)) continue;
    const reference = sourceMetadata(evidence);
    if (reference.sourceId || reference.version || reference.referenceDate) {
      references.set(JSON.stringify(reference), reference);
    }
  }
  const notices = boundLegalNotices(source, row);
  for (const notice of notices?.history?.notices ?? notices?.notices ?? []) {
    const reference = {
      sourceId: notice.authority, version: notice.number, referenceDate: notice.publication_date,
    };
    references.set(JSON.stringify(reference), reference);
  }
  const context = candidateEvidenceContext(source, row);
  return {
    siteId: context.siteId,
    siteVersion: context.siteVersion,
    mode: context.mode,
    sourceVersion: context.sourceVersion,
    snapshot: context.snapshot,
    ...(context.noticeVersion ? { noticeVersion: context.noticeVersion } : {}),
    ...(context.regulatoryDigest ? { regulatoryDigest: context.regulatoryDigest } : {}),
    references: [...references.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, reference]) => reference),
  };
}

export function briefEvidenceState(saved: JudgmentEvidence | null | undefined, session: Session | null) {
  const historical = saved ?? null;
  const current = judgmentEvidence(session);
  if (!historical) return { historical, current, recheck: null } as const;
  if (!current) return { historical, current, recheck: 'current_unavailable' } as const;
  const changed = historical.siteId !== current.siteId || historical.siteVersion !== current.siteVersion ||
    historical.mode !== current.mode || historical.sourceVersion !== current.sourceVersion ||
    historical.snapshot !== current.snapshot || historical.noticeVersion !== current.noticeVersion ||
    historical.regulatoryDigest !== current.regulatoryDigest ||
    historical.references.length !== current.references.length || historical.references.some((reference, i) => {
      const match = current.references[i];
      return reference.sourceId !== match.sourceId || reference.version !== match.version ||
        reference.referenceDate !== match.referenceDate;
    });
  return { historical, current, recheck: changed ? 'evidence_changed' : null } as const;
}

const SPATIAL_LAYER_ORDER: readonly SpatialLayerKey[] = [
  'LT_C_UQ111',
  'LT_C_UQ121',
  'LT_C_UQ123',
  'LT_C_UPISUQ161',
];

export interface SpatialQueryGroupLayer {
  key: SpatialLayerKey;
  status: SpatialQueryEvaluation['status'];
  reasons: string[];
  matches: SpatialQueryEvaluation['matches'];
}

export interface SpatialQueryGroup {
  groupKey: string;
  queried: boolean;
  scope: string | null;
  pnu: string | null;
  parcelEdition: string | null;
  coverage: SpatialQueryEvaluation['coverage'];
  projectCoverage: SpatialQueryEvaluation['project_coverage'];
  datasetEdition: string | null;
  source: string | null;
  sourceUrl: string | null;
  referenceDate: string | null;
  observedAt: string | null;
  partialReasons: string[];
  truncated: boolean;
  omittedFeatures?: number;
  references: SpatialQueryEvaluation['references'];
  layers: SpatialQueryGroupLayer[];
}

function spatialQueryContextKey(q: SpatialQueryEvaluation): string {
  const refs = q.references
    .map(r => [
      r.scope ?? '',
      r.basis ?? '',
      r.source_edition ?? '',
      r.source_record ?? '',
      r.reference_date ?? '',
      r.parcel_edition ?? '',
      r.pnu ?? '',
      r.source_document_url ?? r.source_url ?? '',
    ].join(':'))
    .sort()
    .join(';');
  return [
    'queried',
    q.scope ?? '',
    q.pnu ?? '',
    q.parcel_edition ?? '',
    q.coverage,
    q.project_coverage,
    q.dataset_edition ?? '',
    q.source ?? '',
    q.source_url ?? '',
    q.reference_date ?? '',
    q.observed_at ?? '',
    [...(q.partial_reasons ?? [])].sort().join(','),
    q.truncated ? '1' : '0',
    q.omitted_features ?? '',
    refs,
  ].join('|');
}

/**
 * Group spatial queries only when queried parcel/geometry, query scope, coverage,
 * project coverage, dataset edition, parcel edition, source identity, and limitations match.
 */
export function groupSpatialQueries(evaluations: RegulatoryEvaluations): SpatialQueryGroup[] {
  const groups = new Map<string, SpatialQueryGroup>();
  for (const layerKey of SPATIAL_LAYER_ORDER) {
    const layer = evaluations.spatial[layerKey];
    if (layer.queries.length === 0) {
      const key = `unqueried|${layer.status}|${layer.project_coverage}|${[...layer.reasons].sort().join(',')}`;
      const existing = groups.get(key);
      if (existing) {
        existing.layers.push({ key: layerKey, status: layer.status, reasons: layer.reasons, matches: [] });
      } else {
        groups.set(key, {
          groupKey: key,
          queried: false,
          scope: null,
          pnu: null,
          parcelEdition: null,
          coverage: 'unknown',
          projectCoverage: layer.project_coverage,
          datasetEdition: null,
          source: null,
          sourceUrl: null,
          referenceDate: null,
          observedAt: null,
          partialReasons: [],
          truncated: false,
          references: [],
          layers: [{ key: layerKey, status: layer.status, reasons: layer.reasons, matches: [] }],
        });
      }
      continue;
    }

    for (const q of layer.queries) {
      const key = spatialQueryContextKey(q);
      const existing = groups.get(key);
      if (existing) {
        existing.layers.push({ key: layerKey, status: q.status, reasons: q.reasons, matches: q.matches });
      } else {
        groups.set(key, {
          groupKey: key,
          queried: true,
          scope: q.scope ?? null,
          pnu: q.pnu ?? null,
          parcelEdition: q.parcel_edition ?? null,
          coverage: q.coverage,
          projectCoverage: q.project_coverage,
          datasetEdition: q.dataset_edition ?? null,
          source: q.source ?? null,
          sourceUrl: evidenceUrl(q.source_url),
          referenceDate: q.reference_date ?? null,
          observedAt: q.observed_at ?? null,
          partialReasons: q.partial_reasons ?? [],
          truncated: Boolean(q.truncated),
          omittedFeatures: q.omitted_features,
          references: q.references,
          layers: [{ key: layerKey, status: q.status, reasons: q.reasons, matches: q.matches }],
        });
      }
    }
  }
  return [...groups.values()];
}

/** Share display headers while keeping the underlying query conditions intact. */
export function groupSpatialDisplayScopes(groups: SpatialQueryGroup[]): SpatialQueryGroup[][] {
  const scopes = new Map<string, SpatialQueryGroup[]>();
  for (const group of groups) {
    const key = group.queried ? JSON.stringify([
      group.scope, group.pnu, group.parcelEdition, group.coverage, group.projectCoverage, group.source,
      group.source ? null : group.sourceUrl,
    ]) : group.groupKey;
    const scope = scopes.get(key);
    if (scope) scope.push(group);
    else scopes.set(key, [group]);
  }
  return [...scopes.values()];
}

export type ProjectedFieldUnion = ReturnType<typeof projectEvidence> | ReturnType<typeof projectCandidateEvidence>;

type AvailableField = Extract<ReturnType<typeof projectCandidateEvidence>, { state: 'available' }>;

export interface SourceObservationItem {
  field: string;
  label: string;
  observation: AvailableField['observation'];
  original: AvailableField['original'];
}

export interface SourceObservationGroup {
  groupKey: string;
  source: AvailableField['source'];
  originalAccess: AvailableField['original']['access'];
  rightsStatus: string;
  items: SourceObservationItem[];
}

export interface GroupedFieldObservations {
  groups: SourceObservationGroup[];
  restrictedFields: { field: string; label: string }[];
}

/**
 * Group accessible observations by full source identity, edition, reference date, scope,
 * URL, and access conditions. Restricted fields are separated before grouping so they
 * never leak through shared source metadata.
 */
export function groupObservedFields(
  fields: readonly string[],
  projectFn: (field: string) => ProjectedFieldUnion | null,
  fieldLabels: Record<string, string>,
): GroupedFieldObservations {
  const groups = new Map<string, SourceObservationGroup>();
  const restrictedFields: { field: string; label: string }[] = [];

  for (let i = 0; i < fields.length; i++) {
    const key = fields[i];
    const label = Object.hasOwn(fieldLabels, key) ? fieldLabels[key] : `기타 관측 항목 ${i + 1}`;
    const projected = projectFn(key);
    if (!projected) continue;
    if (projected.state === 'unavailable') {
      if (projected.reason === 'rights_restricted') {
        restrictedFields.push({ field: key, label });
      }
      continue;
    }
    if (projected.state !== 'available') continue;

    const { source, original, rights, observation } = projected;
    const groupKey = [
      source.id ?? '',
      source.version ?? '',
      source.referenceDate ?? '',
      source.retrievedAt ?? '',
      source.scope ?? '',
      source.url ?? '',
      source.mode,
      source.state,
      original.access,
      rights.status,
    ].join('|');

    const existing = groups.get(groupKey);
    if (existing) {
      existing.items.push({ field: key, label, observation, original });
    } else {
      groups.set(groupKey, {
        groupKey,
        source,
        originalAccess: original.access,
        rightsStatus: rights.status,
        items: [{ field: key, label, observation, original }],
      });
    }
  }

  return { groups: [...groups.values()], restrictedFields };
}

export interface EvidenceCategoryInfo {
  id: EvidenceCategory;
  label: string;
  availability: 'available' | 'reference' | 'unavailable' | 'missing';
}

export function computeEvidenceCategories({
  source,
  hasNotices,
  hasRegulatory,
  hasFields,
  regionalPermitted,
}: {
  source: SiteSource | undefined;
  hasNotices: boolean;
  hasRegulatory: boolean;
  hasFields: boolean;
  regionalPermitted: boolean;
}): EvidenceCategoryInfo[] {
  const project = source?.project_review;
  const evals = project?.regulatory_evaluations;
  const categories: EvidenceCategoryInfo[] = [];

  const hasNoticeData = hasNotices
    || Boolean(project?.notices?.length)
    || Boolean(project?.external_evidence?.approvals?.length)
    || Boolean(evals && (
      evals.ratios.BCR.observations.length > 0
      || evals.ratios.FAR.observations.length > 0
      || evals.ratios.BCR.registry_observations.length > 0
      || evals.ratios.FAR.registry_observations.length > 0
      || evals.ratios.BCR.conflicts.length > 0
      || evals.ratios.FAR.conflicts.length > 0
    ));
  const approvalUnavailable = project?.external_evidence?.approval_state === 'unavailable'
    || evals?.ratios.BCR.status === 'source_failure'
    || evals?.ratios.FAR.status === 'source_failure';

  if (hasNoticeData || approvalUnavailable || project) {
    categories.push({
      id: 'notices',
      label: '인가·고시',
      availability: approvalUnavailable && !hasNoticeData ? 'unavailable' : hasNoticeData ? 'available' : 'missing',
    });
  }

  if (hasRegulatory || project) {
    const spatialLayers = evals ? Object.values(evals.spatial) : [];
    const anySpatialAvailable = spatialLayers.some(
      l => l.status === 'confirmed_observation' || l.status === 'verified_absence' || l.status === 'partial_coverage',
    );
    const anySpatialFailure = spatialLayers.some(l => l.status === 'source_failure');
    categories.push({
      id: 'spatial',
      label: '공간 규제',
      availability: anySpatialAvailable ? 'available'
        : anySpatialFailure ? 'unavailable'
        : project?.assessment?.spatial?.status === 'reference' ? 'reference'
        : 'missing',
    });
  }

  const planningObs = project?.observations?.filter(o => o.field === 'development_plan' || o.field === 'post_development_buildings') ?? [];
  const hasPlanning = Boolean(
    project?.spatial?.length
    || planningObs.length
    || (regionalPermitted && project?.regional_evidence?.assumptions && Object.keys(project.regional_evidence.assumptions).length > 0)
    || project?.assessment?.planning,
  );
  if (hasPlanning && project) {
    const pStatus = project.assessment?.planning?.status;
    categories.push({
      id: 'planning',
      label: '개발 계획',
      availability: project.spatial.length > 0 || planningObs.length > 0 ? 'available'
        : pStatus === 'reference' ? 'reference'
        : pStatus === 'unavailable' ? 'unavailable'
        : 'missing',
    });
  }

  if (project) {
    const contracts = project.external_evidence?.contracts ?? [];
    const costObs = project.observations?.filter(o => o.field === 'construction_contract' || o.field === 'construction_cost_amendment') ?? [];
    const cState = project.external_evidence?.contract_state;
    const cStatus = project.assessment?.construction?.status;
    categories.push({
      id: 'construction',
      label: '공사비·도급',
      availability: contracts.length > 0 || costObs.length > 0 ? 'available'
        : cState === 'unavailable' || cStatus === 'unavailable' ? 'unavailable'
        : cStatus === 'reference' ? 'reference'
        : 'missing',
    });

    const hasFinance = Boolean(
      project.finance.length
      || project.published_sale_schedule
      || project.observations?.some(o => [
        'association_revenue', 'association_expenditure', 'pre_development_valuation',
        'post_development_valuation', 'official_proportional_rate',
      ].includes(o.field))
      || project.identification?.relationships.some(r => r.dataset.startsWith('pf:') && r.status !== 'missing'),
    );
    const fStatus = project.assessment?.finance?.status;
    categories.push({
      id: 'finance',
      label: '금융·PF',
      availability: hasFinance ? 'available'
        : fStatus === 'unavailable' ? 'unavailable'
        : fStatus === 'reference' ? 'reference'
        : 'missing',
    });

    const mStatus = project.assessment?.market?.status;
    categories.push({
      id: 'market',
      label: '시장 자료',
      availability: mStatus === 'queryable' ? 'reference' : mStatus === 'unavailable' ? 'unavailable' : 'missing',
    });
  }

  if (hasFields || (regionalPermitted && project?.regional_evidence) || project?.basic_information) {
    categories.push({
      id: 'records',
      label: '사업지 기록',
      availability: 'available',
    });
  }

  return categories;
}
