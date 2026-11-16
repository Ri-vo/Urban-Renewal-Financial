import { z } from 'zod';
import { selectable, sessionSchema } from './contracts';
import type { Session, SiteSource } from './contracts';
import { reviewState } from './state';
import type { JudgmentEvidence } from './state';

export type EvidenceEntry = 'inspector' | 'screening' | 'brief';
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
}

// Context identity only: never persist Run amounts, notes or legal conclusions here.
export function evidenceContext(session: Session, entry: EvidenceEntry): EvidenceContext {
  const { view } = session;
  const row = selectedEvidenceRow(view.source, view.mapping.site_id, view.mapping.site_version);
  const noticeVersion = row && boundLegalNotices(view.source, row)?.version;
  return { entry, sessionId: session.session_id, eventVersion: session.event_version,
    siteId: view.mapping.site_id, siteVersion: view.mapping.site_version,
    snapshot: view.snapshot_id, planId: view.request.plan.plan_id,
    planVersion: view.request.plan.version, scenarioId: view.request.scenario.scenario_id,
    scenarioVersion: view.request.scenario.version, sourceVersion: view.source.source_version,
    ...(noticeVersion ? { noticeVersion } : {}) };
}

export function sameEvidenceContext(context: EvidenceContext, session: Session): boolean {
  const current = evidenceContext(session, context.entry);
  return current.noticeVersion === context.noticeVersion &&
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
};

export function candidateEvidenceContext(source: SiteSource, site: Candidate): CandidateContext {
  const noticeVersion = boundLegalNotices(source, site)?.version;
  return { siteId: site.site_id, siteVersion: site.version, mode: source.mode,
    sourceVersion: source.source_version, snapshot: source.snapshot_id,
    ...(noticeVersion ? { noticeVersion } : {}) };
}

export function selectedEvidenceRow(source: SiteSource, siteId: string, siteVersion: string) {
  const rows = source.records?.filter(row => row.site_id === siteId && row.version === siteVersion);
  return rows?.length === 1 ? rows[0] : undefined;
}

const restrictedRights = ['denied', 'revoked', 'expired', 'restricted'];
export function evidenceRightsRestricted(value: unknown) {
  return typeof value === 'string' && restrictedRights.includes(value);
}

function boundLegalNotices(source: SiteSource, row: Candidate) {
  const evidence = source.legal_notice_evidence;
  if (!evidence || source.mode !== 'recorded' || source.freshness.reference === 'stale' ||
      evidence.site_id !== row.site_id || evidence.site_version !== row.version ||
      evidence.source_version !== source.source_version || evidence.source_snapshot !== source.snapshot_id) return null;
  return evidence;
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
  const access = documentAccess.safeParse(evidence.document_access).data ?? 'not_verified';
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
  return { access, locator, legalEdition: null, conflicts: conflicts.length > 1 ? conflicts : [] };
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
  if (!source || !current || opened.noticeVersion !== current.noticeVersion ||
      (Object.keys(opened) as (keyof CandidateContext)[]).some(key => opened[key] !== current[key])) {
    return { state: 'stale', reason: 'context_changed' } as const;
  }
  if (!selectable(source) || source.freshness.retrieval === 'stale') {
    return { state: 'unavailable', reason: 'source_unavailable' } as const;
  }
  const row = selectedEvidenceRow(source, current.siteId, current.siteVersion);
  if (!row) return { state: 'unavailable', reason: 'selected_site_unavailable' } as const;
  if (evidenceRightsRestricted(source.usage_rights) || evidenceRightsRestricted(row.usage_rights)) {
    return { state: 'unavailable', reason: 'rights_restricted' } as const;
  }
  const value = projectField(source, row, field, 'unknown');
  return value.state === 'available' ? { ...value, notices: boundLegalNotices(source, row), applicability: null } : value;
}

function sessionEvidence(session: Session) {
  const { view } = session;
  const source = view.source;
  if (!['ready', 'partial', 'missing_fields'].includes(view.source_state) ||
      source.freshness.retrieval === 'stale' || view.freshness.retrieval === 'stale') {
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
    ...value, context: { ...context }, notices: boundLegalNotices(source, row),
    applicability: { ruleActive: false as const, threshold: null, status: 'needs_expert' as const,
      reason: claim.axes.legal_applicability.reason, nextAction: claim.axes.legal_applicability.next_action },
    calculation: { state: session.view.calculation_state, legalApproval: false as const },
  };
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
  for (const notice of notices?.notices ?? []) {
    const reference = {
      sourceId: notice.authority, version: notice.number, referenceDate: notice.publication_date,
    };
    references.set(JSON.stringify(reference), reference);
  }
  return {
    ...candidateEvidenceContext(source, row),
    references: [...references.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, reference]) => reference),
  };
}
