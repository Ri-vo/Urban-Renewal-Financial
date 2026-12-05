import { z } from 'zod';
import { claimSchema, comparisonBindingFields, financeSafetySchema, requestSchema, selectionSchema } from './contracts';
import type { Comparison, ReviewRequest, Session, SourceSelection } from './contracts';

type Comparable = Extract<Comparison['comparison'], { state: 'comparable' }>;
const STORAGE_VERSION = 'review-ui-1';
const judgmentEvidenceSchema = z.object({
  siteId: z.string(),
  siteVersion: z.string(),
  mode: z.enum(['mock', 'recorded', 'live']),
  sourceVersion: z.string(),
  snapshot: z.string().regex(/^[a-f0-9]{64}$/),
  noticeVersion: z.string().regex(/^[a-f0-9]{64}$/).optional(),
  references: z.array(z.object({
    sourceId: z.string().nullable(),
    version: z.string().nullable(),
    referenceDate: z.string().nullable(),
  })),
});

export type JudgmentEvidence = z.infer<typeof judgmentEvidenceSchema>;

const reviewDraft = z.object({
  case: z.enum(['manual', 'illustrative', 'synthetic', 'missing_area', 'gocheok_hold']),
  entryMode: z.enum(['candidate', 'assumed']).optional(),
  baseline: requestSchema,
  alternative: requestSchema,
  decision: z.enum(['', 'continue', 'revise', 'hold']),
  note: z.string().max(2000),
  decisionBasis: requestSchema.nullish(),
  judgmentEvidence: judgmentEvidenceSchema.nullish().catch(null),
  sourceSelection: selectionSchema.nullish(),
  sourceSnapshot: z.string().regex(/^[a-f0-9]{64}$/).optional(),
});

interface ReviewInputs {
  case: z.infer<typeof reviewDraft>['case'];
  entryMode?: 'candidate' | 'assumed';
  restoreA: ReviewRequest;
  restoreB: ReviewRequest;
  decision: z.infer<typeof reviewDraft>['decision'];
  note: string;
  decisionBasis?: ReviewRequest | null;
  judgmentEvidence?: JudgmentEvidence | null;
  sourceSelection?: SourceSelection | null;
  sourceSnapshot?: string;
}

/** Results are shown as current only when the displayed inputs are settled (#244 E3-02). */
export function displayedReview(session: Session | null, { draftBlocked, needsRefresh, busy, redevelopment }: {
  draftBlocked: boolean; needsRefresh: boolean; busy: boolean; redevelopment: boolean;
}) {
  // needsRefresh means the server change (e.g. a market price adoption) is unconfirmed: never show the old result as current.
  const hidden = draftBlocked || needsRefresh || (redevelopment && busy);
  return { hidden, session: hidden && session ? hideResult(session) : session };
}

export function hideResult(session: Session): Session {
  const view = session.view;
  if (view.calculation_state === 'stale' && !view.result && !view.calculation_error) return session;
  const boundary = view.claim_boundary;
  const next_action = '현재 서버 상태를 확인한 뒤 현재 입력으로 다시 계산하세요.';
  const stale = { reason: 'stale', next_action };
  return {
    ...session,
    view: {
      ...view, result: null, calculation_state: 'stale', calculation_error: null,
      finance_safety: { ...view.finance_safety, ...stale, support: 'not_calculable', warnings: [] },
      claim_boundary: {
        ...boundary, missing_inputs: [], axes: {
          ...boundary.axes,
          finance_input: { ...boundary.axes.finance_input, ...stale, state: 'unknown' },
          scenario: { ...boundary.axes.scenario, ...stale, state: 'blocked' },
        },
      },
    },
  };
}

function boundRun(session: Session) {
  const { view } = session;
  const { request, result } = view;
  if (view.calculation_state !== 'current' ||
      !['ready', 'partial', 'missing_fields'].includes(view.source_state) || (!result || result.status === 'stale')) return null;
  const binding = result.binding;
  return binding.contract_version === request.contract_version &&
    binding.site_id === request.plan.site_id && binding.plan_id === request.plan.plan_id &&
    binding.plan_version === request.plan.version && binding.source_version === request.plan.source_version &&
    binding.scenario_id === request.scenario.scenario_id && binding.scenario_version === request.scenario.version &&
    binding.model_version === request.model_version ? result : null;
}

function boundResult(session: Session) {
  const result = boundRun(session);
  return result?.status === 'calculated' && session.view.finance_safety?.support === 'limited' ? result : null;
}

function currentScopedResult(session: Session | null) {
  const result = session && claim(session) ? boundRun(session) : null;
  return result?.status === 'blocked_missing_inputs' && (result.scoped_metrics || result.lines) ? result : null;
}

export function matchesComparison(comparison: Comparable, baseline: Session, alternative: Session) {
  const a = baseline.view;
  const b = alternative.view;
  if (baseline.session_id === alternative.session_id || a.mapping.site_id !== b.mapping.site_id ||
      a.mapping.site_version !== b.mapping.site_version || a.mapping.plan_site_id !== b.mapping.plan_site_id ||
      a.mode !== b.mode || a.snapshot_id !== b.snapshot_id) return false;

  return [baseline, alternative].every((session, index) => {
    const { view } = session;
    const identity = comparison.identities[index];
    const result = boundRun(session);
    if (!result || identity.source_snapshot !== view.snapshot_id || identity.revision !== view.revision ||
        identity.request_sequence !== view.request_sequence) return false;
    const { binding } = identity;
    return comparisonBindingFields.every(key => binding[key] === result.binding[key]) &&
      (a.result?.periods && b.result?.periods
        ? comparison.periods.length === result.periods?.length &&
          comparison.periods.every((period, position) => period.month === result.periods?.[position]?.month)
        : comparison.periods.length === 0);
  });
}

function claim(session: Session | null) {
  if (!session) return null;
  const { view } = session;
  const parsed = claimSchema.safeParse(view.claim_boundary);
  if (!parsed.success) return null;
  const boundary = parsed.data;
  return boundary.source_snapshot === view.snapshot_id && boundary.plan_version === view.request.plan.version &&
    boundary.source_state === view.source_state && boundary.mode === view.mode ? boundary : null;
}

function financeSupport(session: Session | null) {
  return financeSafetySchema.safeParse(session?.view.finance_safety).data ?? null;
}

function canCalculate(session: Session | null, { busy, needsRefresh, footprintValid }: {
  busy: boolean; needsRefresh: boolean; footprintValid: boolean;
}, screeningTemplate?: Session['view'] | null) {
  return !!session && !busy && !needsRefresh && footprintValid &&
    ['ready', 'partial', 'missing_fields'].includes(session.view.source_state) &&
    !!(session.view.screening_input || screeningTemplate?.screening_input);
}

function currentResult(session: Session | null) {
  if (!session || !claim(session) || financeSupport(session)?.support !== 'limited') return null;
  return boundResult(session);
}

function currentComparison(reply: Comparison | null, baseline: Session | null, alternative: Session | null) {
  if (!reply || baseline?.view.calculation_state !== 'current' || alternative?.view.calculation_state !== 'current') return null;
  if (reply.baseline.session_id !== baseline.session_id || reply.baseline.event_version !== baseline.event_version ||
      reply.alternative.session_id !== alternative.session_id || reply.alternative.event_version !== alternative.event_version) return null;
  if (reply.comparison.state === 'not_comparable') return reply.comparison;

  return matchesComparison(reply.comparison, baseline, alternative) ? reply.comparison : null;
}

function saveInputs({ case: example, entryMode, restoreA, restoreB, decision, note, decisionBasis, judgmentEvidence, sourceSelection, sourceSnapshot }: ReviewInputs) {
  return JSON.stringify({
    version: STORAGE_VERSION, case: example, entryMode, baseline: restoreA, alternative: restoreB, decision, note, decisionBasis,
    judgmentEvidence, sourceSelection: sourceSelection ?? null, sourceSnapshot,
  });
}

export type StoredReview = ReviewInputs & { case: z.infer<typeof reviewDraft>['case']; sourceSelection: SourceSelection | null };
/**
 * 보관 검토 읽기 결과(#303): 없음·정상·다른 저장 형식 판본·손상을 구분한다.
 * 다른 판본이라도 입력 형식이 맞으면 지금처럼 복원할 수 있게 inputs를 함께 준다(c55a8ca의 이전 저장본 계약).
 */
export type StoredReviewRead =
  | { state: 'none' }
  | { state: 'ok'; inputs: StoredReview }
  | { state: 'version_mismatch'; version: string; inputs?: StoredReview }
  | { state: 'corrupt' };

function readInputs(raw: string | null): StoredReviewRead {
  if (!raw) return { state: 'none' };
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return { state: 'corrupt' };
  }
  // 판본 값은 스키마가 지우기 전에 원문에서 본다. 판본이 없는 이전 저장본은 현재 판본과 같이 다룬다.
  const version = value && typeof value === 'object' && !Array.isArray(value) && 'version' in value
    ? (value as { version: unknown }).version : undefined;
  const foreign = version !== undefined && version !== STORAGE_VERSION
    ? typeof version === 'string' ? version : JSON.stringify(version) : null;
  const parsed = reviewDraft.safeParse(value);
  if (!parsed.success) return foreign === null ? { state: 'corrupt' } : { state: 'version_mismatch', version: foreign };
  const { baseline, alternative, sourceSelection, ...context } = parsed.data;
  const inputs = { ...context, restoreA: baseline, restoreB: alternative, sourceSelection: sourceSelection ?? null };
  return foreign === null ? { state: 'ok', inputs } : { state: 'version_mismatch', version: foreign, inputs };
}

/** 기존 호출자 호환: 입력 형식이 맞으면 판본과 관계없이 돌려준다. */
function restoreInputs(raw: string | null) {
  const read = readInputs(raw);
  return read.state === 'ok' || read.state === 'version_mismatch' ? read.inputs ?? null : null;
}

/**
 * 탭 저장본을 지금 다시 쓰지 않고 그대로 둘지(#317 후속).
 * 다른 판본 저장본은 세션이 없고 편집 값(메모·판단·사례·진입 방식·판단 근거)이 마운트 때와 같으면 다시 쓰지 않는다.
 * 그래야 새로고침해도 판본 불일치 안내와 원래 판본 문자열이 남는다. 복원·새로 시작·편집하면 현재 판본으로 저장한다.
 */
function keepsStoredVersion(stored: StoredReviewRead, hasSession: boolean, mounted: readonly unknown[], current: readonly unknown[]) {
  return !hasSession && stored.state === 'version_mismatch' && mounted.length === current.length &&
    mounted.every((value, index) => Object.is(value, current[index]));
}

export const reviewState = { claim, financeSupport, canCalculate, currentResult, currentScopedResult, currentComparison, saveInputs, restoreInputs, readInputs, keepsStoredVersion };
