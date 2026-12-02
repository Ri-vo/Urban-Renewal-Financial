import { z } from 'zod';
import { selectable, sessionSchema } from '../../contracts';
import type { ReviewRequest, Session, SiteSource, SourceCase, SourceSelection } from '../../contracts';

const decimal = z.union([z.number().finite().nonnegative(), z.string().regex(/^\d+(?:\.\d+)?$/)]);
const assumed = z.object({ status: z.literal('assumed') });
const inputs = z.object({
  plan: z.object({ evidence_status: z.literal('assumed'), areas: z.object({ building_footprint_m2: decimal }) }),
  scenario: z.object({ price_rows: z.tuple([z.object({ price_krw: z.int().nonnegative() })]), construction_rate_krw_m2: decimal }),
  finance: z.object({ loan: z.object({ annual_rate_bps: z.object({
    value: z.int().nonnegative(), status: z.literal('assumed'), unit: z.literal('bps_per_year'),
  }) }) }),
  budget: z.object({ base_evidence: z.object({ general_sale: assumed, construction: assumed }) }),
});

export function carriedAssumptions(request: ReviewRequest) {
  const value = inputs.safeParse(request).data;
  return value && [
    value.scenario.price_rows[0].price_krw,
    Number(value.scenario.construction_rate_krw_m2),
    value.finance.loan.annual_rate_bps.value,
    Number(value.plan.areas.building_footprint_m2),
  ] as const;
}

const id = z.string().min(1);
const rebindIdentity = z.object({
  origin_session_id: id, origin_event_version: z.int().nonnegative(), operation_id: id, fields: z.array(z.enum(['construction_rate','interest_rate','footprint','sale_price'])).min(1),
});
export const rebindReplySchema = sessionSchema.extend({ rebinding: rebindIdentity });

export type RebindField = 'construction_rate' | 'interest_rate' | 'footprint' | 'sale_price';
export function rebindIntent(origin: Session, sourceCase: SourceCase,
  inspection: SiteSource & { fallback?: SiteSource | null }, siteId: string,
  useFallback: boolean, operationId: string, fields: RebindField[] = [], catalogId?: string) {
  const source = useFallback ? inspection.fallback : inspection;
  const sites = source?.records?.filter(row => row.site_id === siteId);
  if (origin.source_selection || !source || source.mode !== 'recorded' || !selectable(source) || sites?.length !== 1 || !fields.length) return null;
  const selection: SourceSelection = { source_case: sourceCase, source_snapshot: source.snapshot_id,
    site_id: siteId, use_fallback: useFallback, confirm_assumptions: true, ...(catalogId ? {catalog_id: catalogId} : {}) };
  return { selection, siteVersion: sites[0].version, sourceVersion: source.source_version,
    sourceState: source.state, originalState: inspection.state,
    rebinding: { origin_session_id: origin.session_id, origin_event_version: origin.event_version, operation_id: operationId, fields } };
}
export type RebindIntent = NonNullable<ReturnType<typeof rebindIntent>>;
export function matchesRebind(reply: z.infer<typeof rebindReplySchema>, intent: RebindIntent) {
  const {view, source_selection: selected, rebinding} = reply;
  const expected = intent.selection;
  return reply.event_version === 0 && reply.session_id !== intent.rebinding.origin_session_id &&
    rebinding.origin_session_id === intent.rebinding.origin_session_id && rebinding.origin_event_version === intent.rebinding.origin_event_version &&
    rebinding.operation_id === intent.rebinding.operation_id && JSON.stringify(rebinding.fields) === JSON.stringify(intent.rebinding.fields) &&
    !!selected && selected.site_id === expected.site_id && selected.source_snapshot === expected.source_snapshot &&
    selected.catalog_id === expected.catalog_id && selected.selected_mode === 'recorded' && view.mode === 'recorded' &&
    view.snapshot_id === expected.source_snapshot && view.mapping.site_id === expected.site_id &&
    view.mapping.plan_site_id === expected.site_id && view.mapping.site_version === intent.siteVersion &&
    view.source.source_version === intent.sourceVersion && view.result === null;
}

// A validated destination belongs to this operation until the workspace accepts it.
export function publishRebound(target: Session, active: boolean, publish: (session: Session) => boolean,
  release: (session: Session) => void) {
  if (active && publish(target)) return true;
  release(target);
  return false;
}
