import { useEffect, useRef, useState } from 'react';
import { z } from 'zod';
import { read, type Project } from './live';
import { financeCostAssumptionSchema, financeCostScenariosSchema } from '../../contracts';

const basis = z.object({
  scope_id: z.string(), unit: z.literal('KRW'), source_version: z.string(), snapshot_id: z.string(),
});
const amount = z.discriminatedUnion('status', [
  z.object({ status: z.literal('confirmed'), value: z.number().int(), reason: z.null(), comparison_basis: basis.optional() }),
  z.object({ status: z.enum(['missing', 'not_calculated', 'unsupported', 'stale', 'not_applicable']), value: z.null(), reason: z.string(), comparison_basis: basis.optional() }),
]);
const projection = z.object({
  scoped_metrics: z.record(z.string(), z.union([z.int(), z.boolean(), z.object({
    numerator: z.int(), denominator: z.int(),
  })])).optional(),
  finance_cost_assumption: financeCostAssumptionSchema.optional(),
  finance_cost_scenarios: financeCostScenariosSchema.optional(),
  scoped_margin_after_finance: amount,
  first_shortfall_month: z.object({ status: z.string(), value: z.string().nullable(), reason: z.string().nullable() }),
  first_shortfall_amount: amount,
  periods: z.object({ value: z.array(z.object({ month: z.string(), closing_cash: z.number().int() })).nullable() }),
});
const comparison = z.object({
  project_id: z.string(), baseline_version: z.number(), forecast_version: z.number(),
  rows: z.array(z.object({
    month: z.string(), account: z.string(), unit: z.literal('KRW'), baseline: amount, actual: amount, forecast: amount,
    delta: z.object({ actual_minus_baseline: amount, forecast_minus_baseline: amount }),
  })),
  finance: z.object({
    baseline: projection, current: projection, project_profit_delta: amount,
    actuals_integration: amount,
    unsupported: z.object({
      pf_limit_excess_shortfall: amount,
      bridge_loan_balance: amount,
      main_pf_balance: amount,
      contracted_total_project_cost: amount,
    }),
  }),
});
const pf = z.object({
  project_id: z.string(), forecast_version: z.number(), status: z.enum(['undetermined', 'condition_not_met', 'review_required']),
  bridge_maturity: z.string().nullable(), first_pf_expected_draw: z.string().nullable(), risk_id: z.string().nullable(),
});
const decision = z.discriminatedUnion('status', [
  z.object({ status: z.literal('unsupported'), snapshot: z.null(), reason: z.string() }),
  z.object({ status: z.literal('captured'), snapshot: z.object({
    id: z.string(), project_id: z.string(), registered_at: z.string(), baseline_version: z.literal(1),
    decision: z.string(), note: z.string(), plan_ref: z.string(), scenario_ref: z.string(), input_hash: z.string(),
  }) }),
]);

export type Comparison = z.infer<typeof comparison>;
export type ComparisonAmount = z.infer<typeof amount>;

export type ComparisonPart = 'comparison' | 'pf' | 'decision';
type ComparisonState = {
  key: string; comparison: Comparison | null; pf: z.infer<typeof pf> | null;
  decision: z.infer<typeof decision> | null; pending: readonly ComparisonPart[]; failed: readonly ComparisonPart[];
};

export function useManagementComparison(project: Project | null, revision: number) {
  const id = project?.id;
  const baselineVersion = project?.baseline_version;
  const forecastVersion = project?.forecast_version;
  const key = id ? [id, baselineVersion, forecastVersion, revision].join(':') : '';
  const [state, setState] = useState<ComparisonState>();
  // The registration decision is captured once at registration; the PF schedule changes only with the forecast version.
  // The financial comparison is re-read because the server re-validates PF evidence on every read.
  const reuse = useRef<{ pf?: { key: string; value: z.infer<typeof pf> }; decision?: { key: string; value: z.infer<typeof decision> } }>({});
  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    const root = '/api/management/projects/' + encodeURIComponent(id);
    const load = async <T,>(path: string, schema: z.ZodType<T>) => {
      try {
        return schema.parse(await read(root + '/' + path, controller.signal));
      } catch {
        return null;
      }
    };
    const pfKey = id + ':' + forecastVersion;
    const reusedPf = reuse.current.pf?.key === pfKey ? reuse.current.pf.value : null;
    const reusedDecision = reuse.current.decision?.key === id ? reuse.current.decision.value : null;
    let next: ComparisonState = { key, comparison: null, pf: reusedPf, decision: reusedDecision, failed: [],
      pending: (['comparison', 'pf', 'decision'] as const).filter(part =>
        !(part === 'pf' && reusedPf) && !(part === 'decision' && reusedDecision)) };
    setState(next);
    // Publish each part independently; a slow or failed part does not hold back the others.
    const settle = <K extends ComparisonPart>(part: K, value: Promise<ComparisonState[K]>) => void value.then(result => {
      if (controller.signal.aborted) return;
      next = { ...next, [part]: result, pending: next.pending.filter(item => item !== part),
        failed: result === null ? [...next.failed, part] : next.failed };
      setState(next);
    });
    settle('comparison', load('financial-comparison', comparison).then(financial =>
      financial?.project_id === id && financial.baseline_version === baselineVersion && financial.forecast_version === forecastVersion ? financial : null));
    if (!reusedPf) settle('pf', load('pf-schedule', pf).then(schedule => {
      if (schedule?.project_id !== id || schedule.forecast_version !== forecastVersion) return null;
      reuse.current.pf = { key: pfKey, value: schedule };
      return schedule;
    }));
    if (!reusedDecision) settle('decision', load('registration-decision', decision).then(judgment => {
      if (!(judgment?.status === 'unsupported' || judgment?.snapshot.project_id === id)) return null;
      reuse.current.decision = { key: id, value: judgment };
      return judgment;
    }));
    return () => controller.abort();
  }, [id, baselineVersion, forecastVersion, key]);
  return state?.key === key ? state : undefined;
}
