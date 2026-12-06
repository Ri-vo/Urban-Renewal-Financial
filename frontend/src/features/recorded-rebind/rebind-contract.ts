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
    originRequest: structuredClone(origin.view.request),
    rebinding: { origin_session_id: origin.session_id, origin_event_version: origin.event_version, operation_id: operationId, fields } };
}
export type RebindIntent = NonNullable<ReturnType<typeof rebindIntent>>;
export function matchesRebind(reply: z.infer<typeof rebindReplySchema>, intent: RebindIntent) {
  const {view, source_selection: selected, rebinding} = reply;
  const expected = intent.selection;
  const from = intent.originRequest;
  const sourcePlan = from.plan as Record<string, any>, targetPlan = view.request.plan as Record<string, any>;
  const sourceBudget = from.budget as Record<string, any>, targetBudget = view.request.budget as Record<string, any>;
  const sourceFinance = from.finance as Record<string, any>, targetFinance = view.request.finance as Record<string, any>;
  const canonical = (value: unknown): string => JSON.stringify(value, (_key, item) =>
    item && typeof item === 'object' && !Array.isArray(item)
      ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item);
  const same = (left: unknown, right: unknown) => canonical(left) === canonical(right);
  const checks: Record<RebindField, () => boolean> = {
    footprint: () => sourcePlan.evidence_status === 'assumed' && sourcePlan.areas?.building_footprint_m2 != null &&
      same(sourcePlan.areas.building_footprint_m2, targetPlan.areas?.building_footprint_m2) && targetPlan.evidence_status === 'assumed',
    construction_rate: () => from.scenario.construction_rate_krw_m2 != null && sourceBudget.base_evidence?.construction?.status === 'assumed' &&
      same(from.scenario.construction_rate_krw_m2, view.request.scenario.construction_rate_krw_m2) &&
      same(sourceBudget.base_evidence?.construction, targetBudget.base_evidence?.construction),
    interest_rate: () => sourceFinance.loan?.annual_rate_bps?.status === 'assumed' && sourceFinance.loan.annual_rate_bps.value != null &&
      same(sourceFinance.loan.annual_rate_bps, targetFinance.loan?.annual_rate_bps),
    sale_price: () => {
      const a = from.scenario.price_rows as Array<{type_id: string; price_krw: number}> | null;
      const b = view.request.scenario.price_rows as Array<{type_id: string; price_krw: number}> | null;
      return a?.length === 1 && b?.length === 1 && a[0].price_krw != null && sourceBudget.base_evidence?.general_sale?.status === 'assumed' && a[0].type_id === b[0].type_id &&
        a[0].price_krw === b[0].price_krw && same(sourceBudget.base_evidence?.general_sale, targetBudget.base_evidence?.general_sale);
    },
  };
  return reply.event_version === 0 && reply.session_id !== intent.rebinding.origin_session_id &&
    rebinding.origin_session_id === intent.rebinding.origin_session_id && rebinding.origin_event_version === intent.rebinding.origin_event_version &&
    rebinding.operation_id === intent.rebinding.operation_id && JSON.stringify(rebinding.fields) === JSON.stringify(intent.rebinding.fields) &&
    !!selected && selected.site_id === expected.site_id && selected.source_snapshot === expected.source_snapshot &&
    selected.catalog_id === expected.catalog_id && selected.source_case === expected.source_case &&
    selected.use_fallback === expected.use_fallback && selected.original_state === intent.originalState &&
    selected.selected_mode === 'recorded' && view.mode === 'recorded' && view.source_state === intent.sourceState &&
    view.snapshot_id === expected.source_snapshot && view.mapping.site_id === expected.site_id &&
    view.mapping.plan_site_id === expected.site_id && view.mapping.site_version === intent.siteVersion &&
    view.source.source_version === intent.sourceVersion && view.source.records?.length === 1 &&
    view.source.records[0].site_id === expected.site_id && view.source.records[0].version === intent.siteVersion &&
    intent.rebinding.fields.every(field => checks[field]()) && view.result === null;
}

// A validated destination belongs to this operation until the workspace accepts it.
export function publishRebound(target: Session, active: boolean, publish: (session: Session) => boolean,
  release: (session: Session) => void) {
  if (active && publish(target)) return true;
  release(target);
  return false;
}
