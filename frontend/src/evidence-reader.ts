import { sessionSchema } from './contracts';
import type { Session } from './contracts';
import { reviewState } from './state';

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
}

// Context identity only: never persist Run amounts, notes or legal conclusions here.
export function evidenceContext(session: Session, entry: EvidenceEntry): EvidenceContext {
  const { view } = session;
  return { entry, sessionId: session.session_id, eventVersion: session.event_version,
    siteId: view.mapping.site_id, siteVersion: view.mapping.site_version,
    snapshot: view.snapshot_id, planId: view.request.plan.plan_id,
    planVersion: view.request.plan.version, scenarioId: view.request.scenario.scenario_id,
    scenarioVersion: view.request.scenario.version, sourceVersion: view.source.source_version };
}

export function sameEvidenceContext(context: EvidenceContext, session: Session): boolean {
  const current = evidenceContext(session, context.entry);
  return (Object.keys(current) as (keyof EvidenceContext)[]).every(key => current[key] === context[key]);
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

export function projectEvidence(input: Session, context: EvidenceContext, field: string) {
  const parsed = sessionSchema.safeParse(input);
  if (!parsed.success) return { state: 'unavailable', reason: 'invalid_session' } as const;
  const session = parsed.data;
  if (!sameEvidenceContext(context, session)) return { state: 'stale', reason: 'context_changed' } as const;
  const sourceState = session.view.source_state;
  if (sourceState !== 'ready' && sourceState !== 'partial' && sourceState !== 'missing_fields') {
    return { state: 'unavailable', reason: 'source_unavailable', sourceState } as const;
  }
  const claim = reviewState.claim(session);
  if (!claim) return { state: 'unavailable', reason: 'claim_unbound' } as const;
  if (['denied', 'revoked', 'expired', 'restricted'].includes(claim.usage_rights)) {
    return { state: 'unavailable', reason: 'rights_restricted' } as const;
  }
  const rows = session.view.source.records?.filter(row => row.site_id === context.siteId && row.version === context.siteVersion) ?? [];
  if (rows.length !== 1) return { state: 'unavailable', reason: 'selected_site_unavailable' } as const;
  const item = Object.hasOwn(rows[0].fields, field) ? rows[0].fields[field] : undefined;
  if (!item) return { state: 'unavailable', reason: 'field_unavailable' } as const;
  const evidence = item.evidence;
  return {
    state: 'available' as const,
    context: { ...context }, field,
    observation: { value: item.value, status: evidence.status, unit: text(evidence.unit) },
    source: { id: text(evidence.source_id), url: evidenceUrl(evidence.source_url),
      version: text(evidence.source_version), recordId: text(evidence.source_record_id),
      referenceDate: text(evidence.reference_date), retrievedAt: text(evidence.retrieved_at),
      scope: text(evidence.spatial_scope), mode: session.view.mode, state: session.view.source_state },
    // Provider has no reader locator/access/controlling-edition contract yet.
    original: { access: 'not_verified' as const, locator: null, legalEdition: null },
    rights: { status: claim.usage_rights, documentPermission: 'unknown' as const },
    applicability: { ruleActive: false as const, threshold: null, status: 'needs_expert' as const,
      reason: claim.axes.legal_applicability.reason, nextAction: claim.axes.legal_applicability.next_action },
    calculation: { state: session.view.calculation_state, legalApproval: false as const },
  };
}
