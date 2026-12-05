import { z } from 'zod';
import { reviewState } from '../../state';
import { verifiedSiteIdentitySchema } from '../../contracts';
import type { Session } from '../../contracts';
import { fundingSummary } from '../finance/FinanceResults';

export const PIPELINE_KEY = 'urban-deal-pipeline-v1';
const identitySchema = z.object({
  officialId: z.string().min(1), jurisdiction: z.string().min(1), businessScope: z.string().min(1),
  edition: z.string().min(1), sourceMode: z.enum(['recorded','live']),
  reviewedCatalog: z.boolean().optional(),
  sourceState: z.enum(['ready', 'partial', 'missing_fields']), sourceVersion: z.string().min(1), siteVersion: z.string().min(1),
  evidenceRefs: z.array(z.string().min(1)).min(1),
  sourceSnapshot: z.string().regex(/^[a-f0-9]{64}$/).optional(),
  selectedSiteId: z.string().min(1).optional(),
});
export type SiteIdentity = z.infer<typeof identitySchema>;
const dealSchema = z.object({
  local_deal_id: z.string().uuid(), display_name: z.string().trim().min(1).max(120),
  entry_origin: z.enum(['atlas','manual_proposal']),
  provenance: z.string().max(2000), official_id_hint: z.string().max(200),
  lifecycle: z.enum(['active','archived']), created_at: z.string(),
  identity: identitySchema.nullable().default(null),
  identityReason: z.string().default('저장된 공식 사업 식별·인가판본 근거 없음 · 별도 관리'),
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
  if (!parsed.sourceSnapshot || !parsed.selectedSiteId) return null;
  // Evidence remains attached to each DealCase. Only the verified official tuple identifies the shared reference.
  if (parsed.reviewedCatalog) return JSON.stringify(['reviewed_catalog', parsed.selectedSiteId, parsed.officialId]);
  return JSON.stringify([parsed.officialId, parsed.jurisdiction, parsed.businessScope]);
}
export function withBoundDraft(deal: DealCase, rawDraft: string | null): DealCase {
  const identity = deal.identity;
  if (!identity?.sourceSnapshot || !identity.selectedSiteId) return deal;
  const draft = reviewState.restoreInputs(rawDraft);
  if (draft?.sourceSnapshot === identity.sourceSnapshot &&
      draft.sourceSelection?.source_snapshot === identity.sourceSnapshot &&
      draft.sourceSelection.site_id === identity.selectedSiteId &&
      [draft.restoreA, draft.restoreB].every(request =>
        request.plan.site_id === identity.selectedSiteId && request.scenario.site_id === identity.selectedSiteId)) return deal;
  return { ...deal, identity: null, identityReason: '저장된 제안의 선택 사업지·스냅샷과 식별 근거가 다름 · 별도 관리' };
}
export function identityStatus(deal: DealCase, cases: DealCase[], references: ReturnType<typeof siteReferences>) {
  const key = siteReference(deal.identity);
  if (!key) return deal.identity ? '저장된 식별 근거의 원천 결속 미확인 · 별도 관리' : deal.identityReason;
  const identity = deal.identity!;
  if ((references.get(key)?.caseIds.length ?? 0) > 1)
    return '동일 Site 참조 통합 · 제안별 기록 보존';
  if (cases.some(other => other.local_deal_id !== deal.local_deal_id && siteReference(other.identity) &&
      (other.identity?.officialId === identity.officialId || other.identity?.selectedSiteId === identity.selectedSiteId)))
    return '공식 ID·관할·사업범위의 근거 불일치 · 별도 관리';
  if (cases.some(other => other.display_name === deal.display_name && siteReference(other.identity) &&
      other.identity?.officialId !== identity.officialId)) return '이름이 같은 제안과 공식 Site ID가 다름 · 별도 관리';
  return identity.reviewedCatalog ? '검토된 카탈로그 사업 연결' : '검증된 공식 Site 참조 · 일치하는 제안 없음';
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
  const separate = (reason: string) => ({ identity: null, identityReason: reason + ' · 별도 관리' });
  const reviewed = z.object({ catalog_id: z.string(), site_id: z.string(), evidence_snapshot: z.string() })
    .safeParse(claim?.reviewed_project_binding);
  const project = view.source.project_review;
  if (project?.identity_conflict || claim?.axes.official_identity.reason === 'project_identity_conflict') {
    return separate('공식 사업 식별 자료 충돌');
  }
  if (reviewed.success && project?.official_project_id && view.mode === 'recorded' &&
      reviewed.data.catalog_id === project.catalog_id && reviewed.data.site_id === view.mapping.site_id &&
      ['ready', 'partial', 'missing_fields'].includes(view.source_state)) {
    return { identity: identitySchema.parse({
      reviewedCatalog: true, officialId: project.official_project_id, jurisdiction: reviewed.data.site_id,
      businessScope: 'reviewed_catalog', edition: reviewed.data.evidence_snapshot,
      sourceMode: view.mode, sourceState: view.source_state, sourceVersion: view.source.source_version,
      siteVersion: view.mapping.site_version, sourceSnapshot: view.snapshot_id, selectedSiteId: view.mapping.site_id,
      evidenceRefs: [project.identity_url ?? project.catalog_id],
    }), identityReason: '검토된 카탈로그 사업 연결' };
  }
  if (view.mode === 'mock') return separate('모의 후보의 공식 사업 식별 미확인');
  if (view.source_state !== 'ready' || view.source.freshness.reference !== 'current' ||
      view.source.freshness.retrieval !== 'current') return separate('원천 상태 또는 최신성 확인 필요');
  const bindingReason = '선택한 후보·원천 스냅샷과 근거의 결속 불일치';
  if (!claim || claim.axes.official_identity.reason === 'identity_binding_mismatch') return separate(bindingReason);
  if (claim.axes.official_identity.state !== 'eligible' || claim.axes.administrative_edition.state !== 'eligible') {
    return separate('공식 ID·관할·사업범위·적용 인가판본의 검증 근거 부족');
  }
  const records = view.source.records ?? [];
  const [record] = records;
  const selected = verifiedSiteIdentitySchema.safeParse(record?.verified_site_identity);
  const verified = verifiedSiteIdentitySchema.safeParse(claim.verified_site_identity);
  if (!selected.success || !verified.success) return separate('공식 식별·인가판본의 검증 근거 형식 불충족');
  const evidence = verified.data;
  if (records.length !== 1 || evidence.site_id !== record.site_id || evidence.site_version !== record.version ||
      evidence.site_id !== view.mapping.site_id || evidence.site_version !== view.mapping.site_version ||
      evidence.source_version !== view.source.source_version || evidence.source_snapshot !== view.snapshot_id ||
      evidence.source_snapshot !== view.source.snapshot_id || evidence.source_snapshot !== view.mapping.snapshot_id ||
      JSON.stringify(evidence) !== JSON.stringify(selected.data)) return separate(bindingReason);
  const identity = identitySchema.parse({
    officialId: evidence.official_site_id, jurisdiction: evidence.jurisdiction, businessScope: evidence.business_scope,
    edition: evidence.administrative_edition, sourceMode: view.mode, sourceState: view.source_state,
    sourceVersion: evidence.source_version, siteVersion: evidence.site_version,
    sourceSnapshot: evidence.source_snapshot, selectedSiteId: evidence.site_id, evidenceRefs: evidence.source_refs,
  });
  return { identity, identityReason: '공식 사업 식별·인가판본 검증됨' };
}

/** #240: a Review key change remounts it and drops unapplied edits, so ask only when that would happen. */
export function reviewSwitchDecision(currentReviewId: string, nextReviewId: string, unapplied: boolean): 'proceed' | 'confirm' {
  return unapplied && currentReviewId !== nextReviewId ? 'confirm' : 'proceed';
}

const proposalRunSchema = z.object({
  inputHash: z.string(), sourceSnapshot: z.string(), planVersion: z.number(),
  scenarioVersion: z.number(), metrics: z.record(z.string(), z.union([z.number(), z.boolean(), z.null()])).optional(),
  scope: z.string().optional(), financingConstraints: z.object({ state: z.string(), violations: z.array(z.string()) }).optional(), sourceVersion: z.string().optional(), missingInputs: z.array(z.string()).optional(),
  // #295: X1 semantic error kept beside the partial metrics; older records simply lack it.
  semanticReason: z.string().optional(), state: z.enum(['calculated', 'blocked_missing_inputs']), recordedAt: z.string(),
});
const proposalRunsSchema = z.array(proposalRunSchema).max(50);
export type ProposalRun = z.infer<typeof proposalRunSchema>;
/** #293: an absent key is a normal empty history; access failure and a damaged record are not. */
export type ProposalRunHistory = { state: 'empty' | 'saved'; runs: ProposalRun[] } | { state: 'unavailable' | 'invalid'; runs: [] };
export function readProposalRuns(storage: Pick<Storage, 'getItem'>, proposalId: string): ProposalRunHistory {
  let raw: string | null;
  try { raw = storage.getItem(draftKey(proposalId) + ':runs'); }
  catch { return { state: 'unavailable', runs: [] }; }
  if (raw === null) return { state: 'empty', runs: [] };
  try {
    const parsed = proposalRunsSchema.safeParse(JSON.parse(raw));
    return parsed.success ? { state: 'saved', runs: parsed.data } : { state: 'invalid', runs: [] };
  } catch { return { state: 'invalid', runs: [] }; }
}
export type ProposalRunRecord = 'recorded' | 'skipped' | 'invalid_history' | 'unavailable';
/** Message for a run that was not recorded; empty when nothing needs attention. */
export function proposalRunNotice(record: ProposalRunRecord) {
  return record === 'invalid_history' ? '계산 이력 저장 형식 불일치 · 기존 이력 보존, 새 계산은 이력에 기록하지 않음 · 입력·판단·메모는 별도 보관 · 업무 홈 제안 상세에서 손상 이력을 따로 보관하면 다시 기록'
    : record === 'unavailable' ? '계산 이력 저장 실패 · 입력과 현재 결과는 유지, 다시 계산하면 이력 기록을 재시도'
      : '';
}
/** #293 recovery: keep the damaged history under a separate key (never deleted) so new runs can be recorded again. */
export function setAsideProposalRuns(storage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>, proposalId: string): boolean {
  try {
    const key = draftKey(proposalId) + ':runs';
    const raw = storage.getItem(key);
    if (raw === null) return true;
    storage.setItem(key + ':damaged:' + new Date().toISOString(), raw);
    storage.removeItem(key);
    return true;
  } catch { return false; }
}
export function recordProposalRun(storage: Pick<Storage, 'getItem' | 'setItem'>, proposalId: string, session: Session): ProposalRunRecord {
  const result = reviewState.currentResult(session) ?? reviewState.currentScopedResult(session);
  if (!result) return 'skipped';
  const history = readProposalRuns(storage, proposalId);
  // Same rule as readPipeline: keep a damaged record untouched and block the new write.
  if (history.state === 'invalid') return 'invalid_history';
  if (history.state === 'unavailable') return 'unavailable';
  const runs = history.runs;
  if (runs.at(-1)?.inputHash === result.binding.input_hash && runs.at(-1)?.sourceSnapshot === session.view.snapshot_id && runs.at(-1)?.metrics) return 'skipped';
  try {
    storage.setItem(draftKey(proposalId) + ':runs', JSON.stringify([...runs, {
      inputHash: result.binding.input_hash, sourceSnapshot: session.view.snapshot_id,
      planVersion: result.binding.plan_version, scenarioVersion: result.binding.scenario_version,
      metrics: result.status === 'calculated' ? {
        revenue: result.economics.revenue, cost_before_finance: result.economics.cost_before_finance,
        finance_cost: result.economics.finance_cost, scoped_margin_after_finance: result.economics.scoped_margin_after_finance,
        closing_cash: result.closing_cash, closing_debt: result.closing_debt,
        maximum_cash_deficit: result.maximum_cash_deficit,
        // Same definitions as the partial-run scoped metrics, so completing a run never drops them.
        scoped_margin_before_finance: result.economics.revenue - result.economics.cost_before_finance,
        peak_debt_before_repayment: fundingSummary(result.periods).peakDebt,
        terminal_debt_unpaid: result.closing_debt > 0, duration: result.periods.length,
        maturity_unpaid: result.periods.every(row => typeof row.maturity_unpaid === 'boolean')
          ? result.periods.some(row => row.maturity_unpaid === true) : null,
      } : result.scoped_metrics ?? {},
      ...(result.status === 'blocked_missing_inputs' && result.financing_constraints ? { financingConstraints: result.financing_constraints } : {}),
      ...(result.status === 'blocked_missing_inputs' && result.semantic_reason ? { semanticReason: result.semantic_reason } : {}),
      scope: String(session.view.request.budget.coverage ?? 'unknown'),
      sourceVersion: session.view.source.source_version,
      missingInputs: result.status === 'blocked_missing_inputs' && Array.isArray(result.missing_inputs)
        ? result.missing_inputs.filter((value): value is string => typeof value === 'string') : [],
      state: result.status, recordedAt: new Date().toISOString(),
    }].slice(-50)));
    return 'recorded';
  } catch {
    // Existing proposal inputs are still usable when history storage is unavailable.
    return 'unavailable';
  }
}
