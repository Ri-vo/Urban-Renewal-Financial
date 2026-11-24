import { z } from 'zod';
import { requestSchema, selectable, sessionSchema } from '../../contracts';
import type { ReviewRequest, Session, SiteSource, SourceCase, SourceSelection } from '../../contracts';
import { reviewState } from '../../state';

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
  origin_session_id: id, origin_event_version: z.int().nonnegative(), operation_id: id,
});
export const rebindReplySchema = sessionSchema.extend({ rebinding: rebindIdentity });

export function rebindIntent(origin: Session, sourceCase: SourceCase,
  inspection: SiteSource & { fallback?: SiteSource | null },
  siteId: string, useFallback: boolean, operationId: string) {
  const source = useFallback ? inspection.fallback : inspection;
  const sites = source?.records?.filter(row => row.site_id === siteId);
  const carried = carriedAssumptions(origin.view.request);
  if (origin.source_selection || origin.view.request.plan.site_id !== 'synthetic' ||
      !source || source.mode !== 'recorded' || !selectable(source) || sites?.length !== 1 || !carried) return null;
  const selection: SourceSelection = { source_case: sourceCase, source_snapshot: source.snapshot_id,
    site_id: siteId, use_fallback: useFallback, confirm_assumptions: true };
  return {
    selection, carried, siteVersion: sites[0].version, sourceVersion: source.source_version,
    sourceState: source.state, originalState: inspection.state,
    rebinding: { origin_session_id: origin.session_id, origin_event_version: origin.event_version, operation_id: operationId },
  };
}

export type RebindIntent = NonNullable<ReturnType<typeof rebindIntent>>;

export function matchesRebind(reply: z.infer<typeof rebindReplySchema>, intent: RebindIntent) {
  const { view, source_selection: selection, rebinding } = reply;
  const site = view.source.records?.[0];
  const current = reviewState.currentResult(reply);
  const requested = intent.selection;
  const matchesAmounts = (request: ReviewRequest) => {
    const values = carriedAssumptions(request);
    return values?.every((value, index) => value === intent.carried[index]);
  };
  const runInput = current?.input_snapshot;
  const runRequest = view.request;
  const matchingInput = requestSchema.safeParse(runInput);
  const canonical = (value: unknown) => JSON.stringify(value, (_key, item) =>
    item && typeof item === 'object' && !Array.isArray(item)
      ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item);
  return reply.event_version === 0 && reply.session_id !== intent.rebinding.origin_session_id &&
    rebinding.origin_session_id === intent.rebinding.origin_session_id &&
    rebinding.origin_event_version === intent.rebinding.origin_event_version &&
    rebinding.operation_id === intent.rebinding.operation_id && selection &&
    selection.site_id === requested.site_id && selection.source_snapshot === requested.source_snapshot &&
    selection.source_case === requested.source_case && selection.use_fallback === requested.use_fallback &&
    selection.original_state === intent.originalState && selection.selected_mode === 'recorded' &&
    view.source_state === intent.sourceState && view.mode === 'recorded' &&
    view.snapshot_id === requested.source_snapshot && view.mapping.site_id === requested.site_id &&
    view.mapping.plan_site_id === requested.site_id && view.mapping.site_version === intent.siteVersion &&
    view.source.source_version === intent.sourceVersion && view.source.records?.length === 1 &&
    site?.site_id === requested.site_id && site.version === intent.siteVersion &&
    !!current && matchingInput.success && canonical(matchingInput.data) === canonical(runRequest) && matchesAmounts(runRequest);
}

// A validated destination belongs to this operation until the workspace accepts it.
export function publishRebound(target: Session, active: boolean, publish: (session: Session) => boolean,
  release: (session: Session) => void) {
  if (active && publish(target)) return true;
  release(target);
  return false;
}
