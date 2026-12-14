import { z } from 'zod';
import { useLayoutEffect, useRef } from 'react';
import { requestSchema, financeCostAllocationMethodSchema } from '../../contracts';
import type { ReviewRequest, Session } from '../../contracts';
import { areaFields } from '../spatial-studio/development-draft';
import type { DevelopmentDraft } from '../spatial-studio/development-draft';
import type { ScheduleDraft } from './FinanceScheduleEditor';
import { reviewEditors, type ReviewEditor, type EditorSessions } from './stage-inputs';

// Raw strings deliberately include blank, zero and incomplete numeric inputs.
const text = z.string();
const strings = z.record(text, text);
const development: z.ZodType<DevelopmentDraft> = z.object({
  references: z.object({ parcel: z.array(text), footprint: z.array(text), gfa: z.array(text), regionalFar: z.array(text) }),
  area: z.object(Object.fromEntries(areaFields.map(([key]) => [key, text]))) as unknown as z.ZodType<DevelopmentDraft['area']>,
  gfaMode: z.enum(['direct', 'far', 'components']), bcrMode: z.enum(['ratio', 'area']), bcr: text,
  farMode: z.enum(['ratio', 'area', 'components']), far: text, basis: text, partition: text,
  scopeType: text, aboveFloors: text, belowFloors: text, generalSale: text, member: text, rental: text,
  productsMode: z.enum(['null', 'empty', 'list']), products: z.array(z.object({
    id: text, sourceTypeId: text.optional(), units: text, private_m2: text, common_m2: text, other_common_m2: text,
  })),
});
const schedule: z.ZodType<ScheduleDraft> = z.object({
  months: z.array(text), values: strings,
  payments: z.array(z.object({ kind: z.enum(['deposit', 'installment', 'balance']), month: text, bps: text })).optional(),
  interestMode: z.enum(['opening_balance_rate', 'explicit_schedule']).optional(),
  costMode: z.enum(['unknown', 'excluded', 'monthly', 'total', 'range']).optional(),
  allocationMethod: financeCostAllocationMethodSchema.optional(),
  paymentPattern: z.object({ pattern: z.enum(['uniform', 'mid_concentrated']),
    classification: z.literal('simulation_assumption'), constructionStart: text, constructionEnd: text, totalBps: z.number() }).optional(),
});
export const rawDraftSchemas = {
  development: z.object({ draft: development, initialDraft: development, memberTouched: z.boolean(), siteAreaTouched: z.boolean(),
    memberSuggestion: z.object({ value: z.number(), kind: z.enum(['existing', 'planned']), evidence_id: z.string().optional() }).optional(),
    referenceSiteArea: z.number().optional(), automaticSiteArea: z.object({ value: text, source: z.enum(['parcel', 'reference']) }).optional() }),
  pricing: z.object({ mode: text, value: text, note: text, vatBasis: text, includesFinance: text,
    basisMode: z.enum(['total_gfa_m2', 'explicit']), basisArea: text, price: text, footprint: text }),
  housing: z.object({ prices: strings, units: strings, vatBasis: text }),
  financeCost: z.object({ initialDraft: schedule, draft: schedule, start: text, end: text, confirmed: z.boolean(),
    betaMode: z.boolean(), peak: z.number(), concentration: z.number(), saleShares: z.array(text),
    installmentCount: text, balanceMonth: text, separateHorizon: z.boolean() }),
};
export type RawDrafts = { [K in keyof typeof rawDraftSchemas]: z.infer<typeof rawDraftSchemas[K]> } & {
  schedule: z.infer<typeof rawDraftSchemas.financeCost>;
};
const scopeSchema = z.object({ snapshot: text, site: text, siteVersion: text, sourceVersion: text });
const entry = <T extends z.ZodType>(data: T) => z.object({ version: z.literal(1), scope: scopeSchema,
  source: requestSchema, data, dirty: z.boolean() });
export const editorDraftsSchema = z.object({
  development: entry(rawDraftSchemas.development).optional(), pricing: entry(rawDraftSchemas.pricing).optional(),
  housing: entry(rawDraftSchemas.housing).optional(), financeCost: entry(rawDraftSchemas.financeCost).optional(),
  schedule: entry(rawDraftSchemas.financeCost).optional(),
});
export type EditorDrafts = z.infer<typeof editorDraftsSchema>;
export type DraftProps<K extends ReviewEditor> = {
  savedDraft?: RawDrafts[K]; onDraftState?: (data: RawDrafts[K], dirty: boolean) => void;
};
// Commit raw input before a refresh. No cleanup write: unmount is not cancellation.
export function useDraftSnapshot<T>(data: T, dirty: boolean, onSave?: (data: T, dirty: boolean) => void) {
  const callback = useRef(onSave); callback.current = onSave;
  const serialized = JSON.stringify(data);
  useLayoutEffect(() => { callback.current?.(JSON.parse(serialized), dirty); }, [serialized, dirty]);
}
function scope(session: Session) {
  return { snapshot: session.view.snapshot_id, site: session.view.mapping.site_id,
    siteVersion: session.view.mapping.site_version, sourceVersion: session.view.request.plan.source_version };
}
export function captureEditorDraft<K extends ReviewEditor>(editor: K, source: Session, data: RawDrafts[K], dirty: boolean): EditorDrafts[K] {
  const schema = editor === 'schedule' ? rawDraftSchemas.financeCost : rawDraftSchemas[editor as keyof typeof rawDraftSchemas];
  return { version: 1, scope: scope(source), source: structuredClone(source.view.request), data: schema.parse(data), dirty } as EditorDrafts[K];
}
// Restore only in the same authenticated review/source. Old transport IDs and results are never stored.
export function restoreEditorDrafts(drafts: EditorDrafts | undefined, applied: ReviewRequest, current: Session) {
  const sessions: EditorSessions = {};
  const restored: EditorDrafts = {};
  for (const editor of reviewEditors) {
    const item = drafts?.[editor];
    if (!item) continue;
    if (JSON.stringify(item.scope) !== JSON.stringify(scope(current)) ||
        item.source.plan.site_id !== applied.plan.site_id || item.source.plan.plan_id !== applied.plan.plan_id ||
        item.source.scenario.scenario_id !== applied.scenario.scenario_id ||
        item.source.plan.source_version !== applied.plan.source_version ||
        item.source.contract_version !== current.view.request.contract_version ||
        item.source.model_version !== current.view.request.model_version ||
        applied.plan.site_id !== current.view.request.plan.site_id ||
        applied.plan.plan_id !== current.view.request.plan.plan_id ||
        applied.scenario.scenario_id !== current.view.request.scenario.scenario_id ||
        item.source.scenario.site_id !== applied.scenario.site_id ||
        item.source.scenario.plan_id !== applied.scenario.plan_id) {
      throw Error('저장된 수정안의 사업지 또는 자료 판본이 달라 복원하지 않았습니다. 기존 저장본을 유지합니다.');
    }
    const request = structuredClone(item.source);
    const held = { ...current, view: { ...current.view, request } };
    sessions[editor] = held;
    (restored as Record<string, unknown>)[editor] = { ...item, source: request };
  }
  return { drafts: restored, sessions };
}

export function retainEditorDrafts(drafts: EditorDrafts, sessions: EditorSessions): EditorDrafts {
  return Object.fromEntries(reviewEditors.filter(editor => drafts[editor] && sessions[editor])
    .map(editor => [editor, drafts[editor]]));
}
