import { comparisonBindingFields, requestSchema, selectionSchema } from './contracts';
import type { Comparison, ExampleCase, ReviewRequest, Session, SourceSelection } from './contracts';

type View = Session['view'];
type Comparable = Extract<Comparison['comparison'], { state: 'comparable' }>;
type Decision = '' | 'continue' | 'revise' | 'hold';

interface ReviewInputs {
  case: ExampleCase;
  a?: Session | null;
  b?: Session | null;
  restoreA?: ReviewRequest | null;
  restoreB?: ReviewRequest | null;
  decision: Decision;
  note: string;
  sourceSelection?: SourceSelection | null;
  sourceSnapshot?: string;
}

interface RestoredInputs {
  case: 'synthetic' | 'missing_area' | 'gocheok_hold';
  restoreA: unknown;
  restoreB: unknown;
  decision: Decision;
  note: string;
  sourceSelection: unknown;
  sourceSnapshot?: string;
  versionChanged: boolean;
}

// The browser bridge and the parity test both supply the actual legacy implementation.
export interface LegacyState {
  boundary(session: Pick<Session, 'view'> | null): View['claim_boundary'] | null;
  financeSupport(session: Pick<Session, 'view'> | null): View['finance_safety'] | null;
  current(session: Session | null): boolean;
  save(state: ReviewInputs): string;
  restore(raw: string | null): RestoredInputs | null;
}

export function hideResult(session: Session): Session {
  return {
    ...session,
    view: { ...session.view, result: null, calculation_state: 'stale' },
  };
}

function boundResult(session: Session) {
  const { view } = session;
  const { request, result } = view;
  if (view.calculation_state !== 'current' || view.finance_safety.support !== 'limited' ||
      !['ready', 'partial', 'missing_fields'].includes(view.source_state) || result?.status !== 'calculated') return null;
  const binding = result.binding;
  return binding.contract_version === request.contract_version &&
    binding.site_id === request.plan.site_id && binding.plan_id === request.plan.plan_id &&
    binding.plan_version === request.plan.version && binding.source_version === request.plan.source_version &&
    binding.scenario_id === request.scenario.scenario_id && binding.scenario_version === request.scenario.version &&
    binding.model_version === request.model_version ? result : null;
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
    const result = boundResult(session);
    if (!result || identity.source_snapshot !== view.snapshot_id || identity.revision !== view.revision ||
        identity.request_sequence !== view.request_sequence) return false;
    const { binding } = identity;
    return comparisonBindingFields.every(key => binding[key] === result.binding[key]) &&
      comparison.periods.length === result.periods.length &&
      comparison.periods.every((period, position) => period.month === result.periods[position].month);
  });
}

export function createStateAdapters(legacy: LegacyState) {
  function currentResult(session: Session | null) {
    if (!session || !legacy.current(session) || !legacy.boundary(session) ||
        legacy.financeSupport(session)?.support !== 'limited') return null;
    return boundResult(session);
  }

  function currentComparison(reply: Comparison | null, baseline: Session | null, alternative: Session | null) {
    if (!reply || !baseline || !alternative) return null;
    if (reply.baseline.session_id !== baseline.session_id || reply.baseline.event_version !== baseline.event_version ||
        reply.alternative.session_id !== alternative.session_id ||
        reply.alternative.event_version !== alternative.event_version) return null;
    if (reply.comparison.state === 'not_comparable') return reply.comparison;

    return currentResult(baseline) && currentResult(alternative) &&
      matchesComparison(reply.comparison, baseline, alternative) ? reply.comparison : null;
  }

  function restoreInputs(raw: string | null) {
    const restored = legacy.restore(raw);
    if (!restored) return null;
    const a = requestSchema.safeParse(restored.restoreA);
    const b = requestSchema.safeParse(restored.restoreB);
    const selection = selectionSchema.nullable().safeParse(restored.sourceSelection);
    if (!a.success || !b.success || !selection.success) return null;
    return { ...restored, restoreA: a.data, restoreB: b.data, sourceSelection: selection.data };
  }

  return {
    claim: legacy.boundary,
    financeSupport: legacy.financeSupport,
    currentResult,
    currentComparison,
    saveInputs: legacy.save,
    restoreInputs,
  };
}
