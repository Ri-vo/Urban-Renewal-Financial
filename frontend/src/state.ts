import { editorDraftsSchema, type EditorDrafts } from './features/finance/editor-drafts';
import { z } from 'zod';
import {
  claimSchema, comparisonBindingFields, financeSafetySchema, regulatoryEvaluationsSchema,
  requestSchema, selectionSchema,
} from './contracts';
import type { Comparison, RegulatoryEvaluations, ReviewRequest, Session, SiteSource, SourceSelection } from './contracts';

type Comparable = Extract<Comparison['comparison'], { state: 'comparable' }>;
const STORAGE_VERSION = 'review-ui-1';
const judgmentEvidenceSchema = z.object({
  siteId: z.string(),
  siteVersion: z.string(),
  mode: z.enum(['mock', 'recorded', 'live']),
  sourceVersion: z.string(),
  snapshot: z.string().regex(/^[a-f0-9]{64}$/),
  noticeVersion: z.string().regex(/^[a-f0-9]{64}$/).optional(),
  regulatoryDigest: z.string().regex(/^[a-f0-9]{64}$/).optional(),
  references: z.array(z.object({
    sourceId: z.string().nullable(),
    version: z.string().nullable(),
    referenceDate: z.string().nullable(),
  })),
});

export type JudgmentEvidence = z.infer<typeof judgmentEvidenceSchema>;

const automaticValueSchema = z.object({
  field: z.enum(['legal_site_area_m2', 'member']), value: z.string().max(100),
  kind: z.enum(['reference', 'parcel', 'existing', 'planned']), evidenceIds: z.array(z.string()).optional(),
});
export type AutomaticValue = z.infer<typeof automaticValueSchema>;

const reviewDraft = z.object({
  case: z.enum(['manual', 'illustrative', 'synthetic', 'missing_area', 'gocheok_hold']),
  entryMode: z.enum(['candidate', 'assumed']).optional(),
  baseline: requestSchema.nullable(),
  alternative: requestSchema,
  decision: z.enum(['', 'continue', 'revise', 'hold']),
  note: z.string().max(2000),
  decisionBasis: requestSchema.nullish(),
  quantityBaseline: requestSchema.nullish(),
  initialCostReference: requestSchema.optional(),
  editorDrafts: editorDraftsSchema.optional(),
  automaticInputs: requestSchema.optional().catch(undefined),
  automaticSnapshot: z.string().regex(/^[a-f0-9]{64}$/).optional().catch(undefined),
  automaticValues: z.array(automaticValueSchema).max(16).optional().catch(undefined),
  judgmentEvidence: judgmentEvidenceSchema.nullish().catch(null),
  sourceSelection: selectionSchema.nullish(),
  sourceSnapshot: z.string().regex(/^[a-f0-9]{64}$/).optional(),
});

interface ReviewInputs {
  case: z.infer<typeof reviewDraft>['case'];
  entryMode?: 'candidate' | 'assumed';
  restoreA: ReviewRequest | null;
  restoreB: ReviewRequest;
  decision: z.infer<typeof reviewDraft>['decision'];
  note: string;
  decisionBasis?: ReviewRequest | null;
  quantityBaseline?: ReviewRequest | null;
  initialCostReference?: ReviewRequest;
  editorDrafts?: EditorDrafts;
  automaticInputs?: ReviewRequest;
  automaticSnapshot?: string;
  automaticValues?: AutomaticValue[];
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
      ...view, result: null, calculation_state: 'stale', calculation_status: 'recalculation_required', calculation_error: null,
      finance_safety: { ...view.finance_safety, ...stale, support: 'not_calculable', calculation_status: 'recalculation_required', warnings: [] },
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

const LEGACY_RESULT_KEYS = ['closing_debt', 'financing_sufficient', 'terminal_debt_unpaid', 'maturity_unpaid', 'peak_debt_before_repayment'] as const;
const LEGACY_PERIOD_KEYS = ['opening_debt', 'debt_draw', 'interest_accrued', 'principal_repayment', 'closing_debt', 'equity_injection', 'equity_cf', 'equity_distribution', 'maturity_unpaid'] as const;

export function isLegacyPreSimplificationResult(result: unknown, request?: unknown) {
  if (!result || typeof result !== 'object' || Array.isArray(result)) return false;
  const raw = result as Record<string, unknown>;
  if (raw.status !== 'calculated') return false;
  if (LEGACY_RESULT_KEYS.some(key => key in raw)) return true;
  if ('closing_cash' in raw && typeof raw.no_modeled_cash_shortfall !== 'boolean') return true;
  if (Array.isArray(raw.periods) && raw.periods.some(row =>
    !!row && typeof row === 'object' && LEGACY_PERIOD_KEYS.some(key => key in (row as Record<string, unknown>)))) {
    return true;
  }
  const loan = (request as { finance?: { loan?: { interest_mode?: unknown } } } | undefined)?.finance?.loan;
  return loan?.interest_mode === 'opening_balance_rate';
}

function boundRun(session: Session) {
  const { view } = session;
  const { request, result } = view;
  if (view.calculation_state !== 'current' ||
      !['ready', 'partial', 'missing_fields'].includes(view.source_state) || (!result || result.status === 'stale')) return null;
  if (isLegacyPreSimplificationResult(result, request)) return null;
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

/**
 * #296: a calculated Run blocked only by its semantic declaration, with the totals that
 * declaration does not touch. Display only: it is not `currentScopedResult`, so no comparison,
 * Risk, P33, P35, Decision Brief, calculation history or registration path reads it.
 */
function semanticDisplayResult(session: Session | null) {
  const result = session && claim(session) ? boundRun(session) : null;
  return result?.status === 'blocked_missing_inputs' && result.semantic_reason && result.display_only_metrics &&
    !result.scoped_metrics && !result.lines ? result : null;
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
      (comparison.periods.length === 0 || (
        !!result.periods &&
        comparison.periods.length === result.periods.length &&
        comparison.periods.every((period, position) => period.month === result.periods?.[position]?.month)
      ));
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

  // 비교 표는 계산 완료 Run과 현재 부분 산출 Run에만 연다(API_CONTRACT '화면 소비(#295)').
  // 지원 범위가 limited가 아닌 계산 결과처럼 둘 다 아닌 Run은 응답이 맞아도 열지 않는다.
  const usable = (session: Session) => currentResult(session) || currentScopedResult(session);
  return usable(baseline) && usable(alternative) &&
    matchesComparison(reply.comparison, baseline, alternative) ? reply.comparison : null;
}

function saveInputs({ case: example, entryMode, restoreA, restoreB, decision, note, decisionBasis, quantityBaseline, initialCostReference, editorDrafts, automaticInputs, automaticSnapshot, automaticValues, judgmentEvidence, sourceSelection, sourceSnapshot }: ReviewInputs) {
  return JSON.stringify({
    version: STORAGE_VERSION, case: example, entryMode, baseline: restoreA, alternative: restoreB, decision, note, decisionBasis,
    quantityBaseline: quantityBaseline ?? null, initialCostReference, editorDrafts, automaticInputs, automaticSnapshot, automaticValues, judgmentEvidence, sourceSelection: sourceSelection ?? null, sourceSnapshot,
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
  const { baseline, alternative, quantityBaseline, sourceSelection, ...context } = parsed.data;
  const inputs = {
    ...context,
    restoreA: baseline,
    restoreB: alternative,
    quantityBaseline: quantityBaseline ?? null,
    sourceSelection: sourceSelection ?? null,
  };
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

export type BoundRegulatoryEvaluations =
  | { state: 'bound'; evaluations: RegulatoryEvaluations }
  | { state: 'binding_conflict'; reason: string; evaluations: RegulatoryEvaluations };

function failClosedEvaluations(
  evals: RegulatoryEvaluations,
  status: 'binding_conflict' | 'missing_evidence',
  reason: string,
): RegulatoryEvaluations {
  const spatial = { status, reasons: [reason], project_coverage: 'unknown' as const, queries: [] };
  const ratio = {
    status, reasons: [reason], observations: [], registry_observations: [],
    historical_changes: [], conflicts: [],
  };
  return {
    binding: evals.binding,
    spatial: {
      LT_C_UQ111: { ...spatial }, LT_C_UQ121: { ...spatial },
      LT_C_UQ123: { ...spatial }, LT_C_UPISUQ161: { ...spatial },
    },
    ratios: { BCR: { ...ratio }, FAR: { ...ratio } },
    legal_status: 'needs_expert',
    legal_approval: false,
  };
}

export function matchesRegulatorySourceBinding(source: SiteSource): boolean {
  const project = source.project_review;
  const rawEvals = project?.regulatory_evaluations;
  if (!project || !rawEvals) return true;
  const parsed = regulatoryEvaluationsSchema.safeParse(rawEvals);
  if (!parsed.success) return false;
  const evals = parsed.data;
  const rows = source.records ?? [];
  if (rows.length !== 1) return false;
  const site = rows[0];
  const expected = evals.binding.expected;
  const lastColon = project.catalog_id.lastIndexOf(':');
  const catalogEdition = lastColon >= 0 ? project.catalog_id.slice(0, lastColon) : '';
  const officialId = project.identity_conflict ? null : project.official_project_id;
  if (expected.catalog_id !== project.catalog_id ||
      expected.catalog_edition !== catalogEdition ||
      expected.site_id !== site.site_id ||
      expected.site_version !== site.version ||
      expected.source_version !== source.source_version ||
      expected.source_snapshot !== source.snapshot_id ||
      expected.official_project_id !== officialId) {
    return false;
  }
  if (project.identity_conflict && evals.binding.status === 'verified') return false;
  if (evals.binding.status === 'verified' && project.regulatory_evidence?.binding &&
      evals.binding.evidence_digest !== project.regulatory_evidence.binding.evidence_digest) {
    return false;
  }
  if (evals.binding.reviewed_history_status === 'verified') {
    const legal = source.legal_notice_evidence;
    if (!legal || evals.binding.reviewed_history_digest !== legal.version ||
        legal.site_id !== site.site_id || legal.site_version !== site.version ||
        legal.source_version !== source.source_version || legal.source_snapshot !== source.snapshot_id) {
      return false;
    }
  }
  return true;
}

export function boundRegulatoryEvaluations(source: SiteSource): BoundRegulatoryEvaluations | null {
  const project = source.project_review;
  if (!project?.regulatory_evaluations) return null;
  const parsed = regulatoryEvaluationsSchema.safeParse(project.regulatory_evaluations);
  if (!parsed.success) return null;
  const evals = parsed.data;
  if (!matchesRegulatorySourceBinding(source)) {
    return {
      state: 'binding_conflict',
      reason: 'regulatory_binding_mismatch',
      evaluations: failClosedEvaluations(evals, 'binding_conflict', 'regulatory_binding_mismatch'),
    };
  }
  if (project.identity_conflict) {
    return {
      state: 'binding_conflict',
      reason: 'project_identity_conflict',
      evaluations: failClosedEvaluations(evals, 'binding_conflict', 'project_identity_conflict'),
    };
  }
  if (evals.binding.status === 'missing') {
    return {
      state: 'bound',
      evaluations: failClosedEvaluations(evals, 'missing_evidence', 'regulatory_evidence_missing'),
    };
  }
  if (evals.binding.status !== 'verified') {
    return {
      state: 'binding_conflict',
      reason: evals.binding.status,
      evaluations: failClosedEvaluations(evals, 'binding_conflict', evals.binding.status),
    };
  }
  // Conflicting notice histories must never render as unqualified observations.
  const sanitizeRatio = (ratio: RegulatoryEvaluations['ratios']['BCR']) => {
    if (ratio.status === 'evidence_conflict' || ratio.conflicts.length > 0) {
      return { ...ratio, status: 'evidence_conflict' as const };
    }
    return ratio;
  };
  return {
    state: 'bound',
    evaluations: {
      ...evals,
      ratios: {
        BCR: sanitizeRatio(evals.ratios.BCR),
        FAR: sanitizeRatio(evals.ratios.FAR),
      },
    },
  };
}

function regulatoryEvaluations(session: Session | null): BoundRegulatoryEvaluations | null {
  if (!session) return null;
  const { view } = session;
  const project = view.source.project_review;
  if (!project?.regulatory_evaluations) return null;
  const parsed = regulatoryEvaluationsSchema.safeParse(project.regulatory_evaluations);
  if (!parsed.success) return null;
  const evals = parsed.data;
  const rows = view.source.records?.filter(
    row => row.site_id === view.mapping.site_id && row.version === view.mapping.site_version,
  ) ?? [];
  if (view.snapshot_id !== view.source.snapshot_id ||
      view.mapping.snapshot_id !== view.snapshot_id ||
      view.mapping.plan_site_id !== view.request.plan.site_id ||
      rows.length !== 1) {
    return {
      state: 'binding_conflict',
      reason: 'regulatory_binding_mismatch',
      evaluations: failClosedEvaluations(evals, 'binding_conflict', 'regulatory_binding_mismatch'),
    };
  }
  return boundRegulatoryEvaluations(view.source);
}

export function hasValidPreFinancingBaseline(session: Session | null): boolean {
  if (!session || session.view.calculation_state !== 'current') return false;
  const full = currentResult(session);
  if (full?.economics) {
    return typeof full.economics.revenue === 'number'
      && typeof full.economics.cost_before_finance === 'number'
      && typeof full.economics.scoped_margin_before_finance === 'number';
  }
  const scoped = currentScopedResult(session);
  if (!scoped?.scoped_metrics) return false;
  return typeof scoped.scoped_metrics.revenue === 'number'
    && typeof scoped.scoped_metrics.cost_before_finance === 'number'
    && typeof scoped.scoped_metrics.scoped_margin_before_finance === 'number';
}

/** A partial run may establish a comparison baseline if the server can compare at least one summary metric. */
export function hasComparableBaseline(session: Session | null): boolean {
  const full = currentResult(session);
  const scoped = currentScopedResult(session);
  const keys = ['revenue', 'cost_before_finance', 'finance_cost', 'scoped_margin_before_finance',
    'scoped_margin_after_finance', 'additional_funding_required', 'remaining_funds',
    'pre_financing_max_cash_shortfall', 'closing_cash', 'maximum_cash_deficit'] as const;
  const metrics = scoped?.scoped_metrics;
  if (metrics && keys.some(key => Number.isSafeInteger((metrics as Record<string, unknown>)[key]))) return true;
  if (!full) return false;
  const values = { ...full.economics, pre_financing_max_cash_shortfall: full.pre_financing_summary?.maximum_cash_shortfall,
    closing_cash: full.closing_cash, maximum_cash_deficit: full.maximum_cash_deficit };
  return keys.some(key => Number.isSafeInteger((values as Record<string, unknown>)[key]));
}

export const reviewState = { claim, financeSupport, canCalculate, currentResult, currentScopedResult, semanticDisplayResult, hasValidPreFinancingBaseline, hasComparableBaseline, currentComparison, regulatoryEvaluations, saveInputs, restoreInputs, readInputs, keepsStoredVersion };
