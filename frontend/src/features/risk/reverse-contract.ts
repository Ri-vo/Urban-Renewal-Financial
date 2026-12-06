import { z } from 'zod';
import { riskBaselineSchema } from './risk-contract';

const integer = z.string().regex(/^-?\d+$/);
const ratio = z.object({ numerator: integer, denominator: z.string().regex(/^[1-9]\d*$/) });
const value = z.union([integer, z.boolean(), ratio, z.null()]);
const metrics = z.record(z.string(), value);
const amount = z.object({ metrics, binding: z.record(z.string(), z.unknown()),
  periods: z.array(z.record(z.string(), z.union([z.string(), z.boolean()]))) });
export const reverseBaselineSchema = z.object({
  baseline: riskBaselineSchema, variables: z.record(z.string(), z.string().regex(/^\d+(\.\d+)?$/).nullable()),
  rows: z.array(z.object({ id: z.string(), value: integer.nullable(), units: z.number().nullable() })),
  current: amount, coverage: z.string(), assumptions: z.string(), provenance: z.record(z.string(),z.unknown()),
});
export const reverseResultSchema = z.object({
  status: z.enum(['running','solved','all_feasible','infeasible','incomplete','unsupported_metric','cancelled','failed']),
  reason: z.string().optional(), best: integer.nullable().optional(),
  candidate_hash: z.string().optional(), candidate: amount.optional(), baseline: riskBaselineSchema.optional(),
  operation_id: z.string().optional(), baseline_impact: amount.optional(),
  evaluations: z.array(z.object({ value: integer, state: z.enum(['feasible','infeasible','unknown']),
    metrics: metrics.optional(), reason: z.string().optional() })).optional(),
  regions: z.array(z.tuple([integer,integer])).optional(), elapsed_ms: z.number().optional(),
  search: z.object({variable:z.string(), lower:integer,upper:integer,step:integer,price_row:z.number(),
    targets:z.array(z.object({metric:z.string(),op:z.string(),value}))}).optional(),
});
export type ReverseBaseline = z.infer<typeof reverseBaselineSchema>;
export type ReverseResult = z.infer<typeof reverseResultSchema>;
export type ReverseValue = z.infer<typeof value>;
export type ReverseQuery = {
  variable: string; lower: string; upper: string; step: string; price_row: number;
  targets: { metric: string; op: string; value: string | boolean | { numerator: string; denominator: string } }[];
};
