import { requestSchema, selectionSchema } from './contracts';
import type { Comparison, ExampleCase, ReviewRequest, Session, SourceSelection } from './contracts';

type View = Session['view'];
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
}

interface RestoredInputs {
  case: 'synthetic' | 'missing_area' | 'gocheok_hold';
  restoreA: unknown;
  restoreB: unknown;
  decision: Decision;
  note: string;
  sourceSelection: unknown;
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

export function createStateAdapters(legacy: LegacyState) {
  function currentResult(session: Session | null) {
    if (!session || !legacy.current(session)) return null;
    const { view } = session;
    const { request, result } = view;
    if (!legacy.boundary(session) || legacy.financeSupport(session)?.support !== 'limited' ||
        result?.status !== 'calculated' || result.binding.plan_id !== request.plan.plan_id ||
        result.binding.scenario_id !== request.scenario.scenario_id ||
        result.binding.source_version !== request.plan.source_version ||
        result.binding.model_version !== request.model_version) return null;
    return result;
  }

  function currentComparison(reply: Comparison | null, baseline: Session | null, alternative: Session | null) {
    if (!reply || !baseline || !alternative) return null;
    if (reply.baseline.session_id !== baseline.session_id || reply.baseline.event_version !== baseline.event_version ||
        reply.alternative.session_id !== alternative.session_id ||
        reply.alternative.event_version !== alternative.event_version) return null;
    if (reply.comparison.state === 'not_comparable') return reply.comparison;

    const { identities } = reply.comparison;
    const matches = [baseline, alternative].every((session, index) => {
      const identity = identities[index];
      const result = currentResult(session);
      return result && identity.binding.input_hash === result.binding.input_hash &&
        identity.revision === session.view.revision && identity.request_sequence === session.view.request_sequence &&
        identity.source_snapshot === session.view.snapshot_id;
    });
    return matches ? reply.comparison : null;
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
