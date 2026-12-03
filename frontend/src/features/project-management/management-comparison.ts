import { useEffect, useState } from 'react';
import { z } from 'zod';
import { read, type Project } from './live';

const basis = z.object({
  scope_id: z.string(), unit: z.literal('KRW'), source_version: z.string(), snapshot_id: z.string(),
});
const amount = z.discriminatedUnion('status', [
  z.object({ status: z.literal('confirmed'), value: z.number().int(), reason: z.null(), comparison_basis: basis.optional() }),
  z.object({ status: z.enum(['missing', 'not_calculated', 'unsupported', 'stale', 'not_applicable']), value: z.null(), reason: z.string(), comparison_basis: basis.optional() }),
]);
const projection = z.object({
  scoped_metrics: z.record(z.string(), z.union([z.int(), z.boolean()])).optional(),
  project_profit: amount,
  first_shortfall_month: z.object({ status: z.string(), value: z.string().nullable(), reason: z.string().nullable() }),
  first_shortfall_amount: amount,
  peak_borrowing_balance: amount,
  periods: z.object({ value: z.array(z.object({ month: z.string(), closing_debt: z.number().int() })).nullable() }),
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

export function useManagementComparison(project: Project | null, revision: number) {
  const id = project?.id;
  const baselineVersion = project?.baseline_version;
  const forecastVersion = project?.forecast_version;
  const key = id ? [id, baselineVersion, forecastVersion, revision].join(':') : '';
  const [state, setState] = useState<{
    key: string; comparison: Comparison | null; pf: z.infer<typeof pf> | null;
    decision: z.infer<typeof decision> | null;
  }>();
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
    void Promise.all([
      load('financial-comparison', comparison), load('pf-schedule', pf), load('registration-decision', decision),
    ]).then(([financial, schedule, judgment]) => {
      if (controller.signal.aborted) return;
      setState({ key,
        comparison: financial?.project_id === id && financial.baseline_version === baselineVersion && financial.forecast_version === forecastVersion ? financial : null,
        pf: schedule?.project_id === id && schedule.forecast_version === forecastVersion ? schedule : null,
        decision: judgment?.status === 'unsupported' || judgment?.snapshot.project_id === id ? judgment : null,
      });
    });
    return () => controller.abort();
  }, [id, baselineVersion, forecastVersion, key]);
  return state?.key === key ? state : undefined;
}
