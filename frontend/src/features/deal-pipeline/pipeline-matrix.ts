import { verifiedSiteIdentitySchema, type SiteSource, type SourceCase } from '../../contracts';
import type { DealCase } from './pipeline';
import { reviewState } from '../../state';
import { matrixCandidates } from '../site-selection/source-matrix';

type Inspect = (sourceCase: SourceCase, signal?: AbortSignal) => Promise<{ response: SiteSource & { fallback?: SiteSource | null } }>;
export type DealSource = { state: 'unbound' | 'unavailable'; reason: string } | {
  state: 'available'; siteId: string; siteVersion: string; sourceVersion: string; snapshot: string;
  mode: SiteSource['mode']; originalState: SiteSource['state']; reason: string; identityIssue?: string;
};
export type DealSourceReview = { deal: DealCase; source: DealSource };

// Resolve only the explicit per-Case draft selection; names/addresses/hints never bind a Site.
export async function resolveDealSource(deal: DealCase, raw: string | null, inspect: Inspect, signal?: AbortSignal, inspectProject?: (catalogId: string, signal?: AbortSignal) => ReturnType<Inspect>): Promise<DealSource> {
  const draft = reviewState.restoreInputs(raw);
  const selection = draft?.sourceSelection;
  const boundRequests = draft ? (draft.restoreA ? [draft.restoreA, draft.restoreB] : [draft.restoreB]) : [];
  if (!draft || !selection) return { state: 'unbound', reason: '원천 명시 선택 없음 · 수동 제안은 공식 Site와 자동 연결하지 않습니다.' };
  if (!boundRequests.every(input => input.plan.site_id === selection.site_id &&
    input.scenario.site_id === selection.site_id && input.scenario.plan_id === input.plan.plan_id &&
    input.scenario.plan_version === input.plan.version)) {
    return { state: 'unavailable', reason: '제안 입력의 Site/Plan 결속 불일치 · 기존 근거와 자동 연결하지 않습니다.' };
  }
  const response = (await (selection.catalog_id && inspectProject
    ? inspectProject(selection.catalog_id, signal) : inspect(selection.source_case, signal))).response;
  const source = selection.use_fallback ? response.fallback : response;
  if (source && (source.state === 'stale' || source.freshness.retrieval === 'stale' || source.freshness.reference === 'stale')) {
    return { state: 'unavailable', reason: '원천 최신성 확인 필요 · 다시 조회·선택하세요.' };
  }
  if (!source || source.snapshot_id !== selection.source_snapshot ||
      draft.sourceSnapshot !== source.snapshot_id ||
      // Review selection.py owns this explicit Plan provenance prefix; it is not a B1 edition.
      !(selection.catalog_id && source.project_review?.catalog_id === selection.catalog_id) &&
      !boundRequests.every(input => input.plan.source_version === 'assumed-plan@' + source.source_version)) {
    return { state: 'unavailable', reason: '저장한 원천 판본·snapshot과 현재 자료가 다름 · 다시 조회·선택하세요.' };
  }
  const row = matrixCandidates(source).find(item => item.site_id === selection.site_id);
  if (!row || draft.restoreB.plan.site_id !== selection.site_id) return { state: 'unavailable', reason: '현재 원천에서 같은 후보를 확인할 수 없음 · 이전 근거는 표시하지 않습니다.' };
  const identity = deal.identity;
  if (identity && (identity.siteVersion !== row.version || identity.sourceVersion !== source.source_version || identity.sourceMode !== source.mode)) {
    return { state: 'unavailable', reason: '제안에 기록된 Site/원천 판본과 현재 자료가 다름 · 다시 확인하세요.' };
  }
  const verified = verifiedSiteIdentitySchema.safeParse(row.verified_site_identity);
  const reviewedMatches = identity?.reviewedCatalog && source.project_review?.catalog_id === selection.catalog_id &&
    source.project_review?.official_project_id === identity.officialId &&
    source.project_review?.assessment?.identity?.sources.some(ref => ref.source_version === identity.edition);
  const identityIssue = identity && !reviewedMatches && (
    source.state !== 'ready' || source.freshness.retrieval !== 'current' || source.freshness.reference !== 'current' ||
    !verified.success || verified.data.site_id !== row.site_id || verified.data.site_version !== row.version ||
    verified.data.source_snapshot !== source.snapshot_id || verified.data.source_version !== source.source_version ||
    verified.data.official_site_id !== identity.officialId || verified.data.jurisdiction !== identity.jurisdiction ||
    verified.data.business_scope !== identity.businessScope || verified.data.administrative_edition !== identity.edition ||
    verified.data.source_refs.length !== identity.evidenceRefs.length ||
    !identity.evidenceRefs.every(ref => verified.data.source_refs.includes(ref))
  ) ? '현재 원천의 공식 사업 식별·인가판본 근거를 다시 확인하세요.' : undefined;
  // Metadata only: no copied values, evidence URLs, draft notes, Run or legal verdict.
  return { state: 'available', siteId: row.site_id, siteVersion: row.version, sourceVersion: source.source_version,
    snapshot: source.snapshot_id, mode: source.mode, originalState: response.state,
    reason: '명시 선택한 원천 일치 · 공식 식별/법적 적용/비교 권리는 별도 미확인', identityIssue };
}
