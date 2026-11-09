import { z } from 'zod';
import { reviewState } from './state';
import type { Session } from './contracts';

export const PIPELINE_KEY = 'urban-deal-pipeline-v1';
const identitySchema = z.object({
  officialId: z.string().min(1), jurisdiction: z.string().min(1), businessScope: z.string().min(1),
  edition: z.string().min(1), sourceMode: z.enum(['recorded','live']),
  sourceState: z.literal('ready'), sourceVersion: z.string().min(1), siteVersion: z.string().min(1),
  evidenceRefs: z.array(z.string().min(1)).min(1),
});
export type SiteIdentity = z.infer<typeof identitySchema>;
const dealSchema = z.object({
  local_deal_id: z.string().uuid(), display_name: z.string().trim().min(1).max(120),
  entry_origin: z.enum(['atlas','manual_proposal']),
  provenance: z.string().max(2000), official_id_hint: z.string().max(200),
  lifecycle: z.enum(['active','archived']), created_at: z.string(),
  identity: identitySchema.nullable(), identityReason: z.string(),
});
export type DealCase = z.infer<typeof dealSchema>;
const registrySchema = z.object({
  version: z.literal(1), activeId: z.string().uuid().nullable(), cases: z.array(dealSchema).max(50),
}).refine(value => new Set(value.cases.map(deal => deal.local_deal_id)).size === value.cases.length &&
  (!value.activeId || value.cases.some(deal => deal.local_deal_id === value.activeId)), 'invalid case references');
export type Pipeline = z.infer<typeof registrySchema>;
export const emptyPipeline = (): Pipeline => ({ version: 1, activeId: null, cases: [] });
export function draftKey(id: string) {
  if (!z.string().uuid().safeParse(id).success) throw Error('invalid_case_id');
  return 'urban-deal-review-v1:' + id;
}
export function readPipeline(storage: Pick<Storage, 'getItem'>) {
  try {
    const raw = storage.getItem(PIPELINE_KEY);
    if (!raw) return { value: emptyPipeline(), warning: '' };
    const parsed = registrySchema.safeParse(JSON.parse(raw));
    return parsed.success ? { value: parsed.data, warning: '' }
      : { value: emptyPipeline(), warning: '저장 버전·형식 불일치 · 기존 자료 보존, 새 저장 차단' };
  } catch { return { value: emptyPipeline(), warning: '탭 저장 접근·복원 실패 · 기존 자료 보존, 새 저장 차단' }; }
}
export function savePipeline(storage: Pick<Storage, 'setItem'>, value: Pipeline) {
  storage.setItem(PIPELINE_KEY, JSON.stringify(registrySchema.parse(value)));
}
export function addDeal(value: Pipeline, deal: DealCase): Pipeline {
  const parsed = dealSchema.parse(deal);
  if (value.cases.some(item => item.local_deal_id === parsed.local_deal_id)) return value;
  return registrySchema.parse({ ...value, cases: [...value.cases, parsed], activeId: parsed.local_deal_id });
}
export function updateDeal(value: Pipeline, id: string, change: Pick<Partial<DealCase>, 'display_name' | 'lifecycle' | 'provenance'>): Pipeline {
  return registrySchema.parse({ ...value, cases: value.cases.map(deal => deal.local_deal_id === id ? { ...deal, ...change } : deal) });
}
export function siteReference(identity: SiteIdentity | null): string | null {
  if (!identity) return null;
  const parsed = identitySchema.parse(identity);
  // Include edition and source state/version: never merge through an unresolved version transition.
  return JSON.stringify([parsed.officialId, parsed.jurisdiction, parsed.businessScope, parsed.edition,
    parsed.sourceMode, parsed.sourceState, parsed.sourceVersion, parsed.siteVersion]);
}
export function siteReferences(value: Pipeline) {
  const references = new Map<string, { caseIds: string[]; evidenceRefs: string[] }>();
  for (const deal of value.cases) {
    const key = siteReference(deal.identity);
    if (!key) continue;
    const previous = references.get(key) ?? { caseIds: [], evidenceRefs: [] };
    references.set(key, { caseIds: [...previous.caseIds, deal.local_deal_id],
      evidenceRefs: [...new Set([...previous.evidenceRefs, ...deal.identity!.evidenceRefs])] });
  }
  return references;
}
export function identityFromSession(session: Session): { identity: SiteIdentity | null; identityReason: string } {
  const view = session.view;
  const claim = reviewState.claim(session);
  if (!claim || view.mode === 'mock' || view.source_state !== 'ready' ||
      claim.axes.official_identity.state !== 'eligible' || claim.axes.administrative_edition.state !== 'eligible') {
    return { identity: null, identityReason: '공식 식별·인가판본 근거 미확인 또는 원천 상태 불충족 · 자동 통합 차단' };
  }
  const record = view.source.records?.find(row => row.site_id === view.mapping.site_id && row.version === view.mapping.site_version);
  const keys = ['official_site_id', 'jurisdiction', 'business_scope', 'administrative_edition'] as const;
  const fields = keys.map(key => record?.fields[key]);
  // Only an explicit provider verification can bind official identity. Observed catalog row codes do not qualify.
  if (fields.some(field => field?.evidence.status !== 'verified' || typeof field.value !== 'string' ||
      !field.value.trim() || typeof field.evidence.source_url !== 'string' || !field.evidence.source_url)) {
    return { identity: null, identityReason: '검증된 공식 ID·관할·동일 사업범위·판본 필드 부족 · 자동 통합 차단' };
  }
  const identity = identitySchema.parse({
    officialId: fields[0]!.value, jurisdiction: fields[1]!.value, businessScope: fields[2]!.value,
    edition: fields[3]!.value, sourceMode: view.mode, sourceState: view.source_state,
    sourceVersion: view.source.source_version, siteVersion: view.mapping.site_version,
    evidenceRefs: fields.map(field => String(field!.evidence.source_url)),
  });
  return { identity, identityReason: '검증된 동일 Site 참조만 정규화 · 제안·판단·시나리오는 독립' };
}
