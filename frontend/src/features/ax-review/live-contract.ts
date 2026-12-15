import { z } from 'zod';
import { sessionSchema } from '../../contracts';
import { riskBaselineSchema } from '../risk/risk-contract';

const hash = z.string().regex(/^[a-f0-9]{64}$/);
const token = z.string().regex(/^[a-f0-9]{32}$/);
const row = z.record(z.string(), z.unknown());
const decimal = z.union([z.number(), z.string().regex(/^-?\d+(?:\.\d+)?$/)]);
export const axBinding = z.object({
  session_id: token, event_version: z.number().int().nonnegative(),
  revision: z.number().int().nonnegative(), source_snapshot: hash,
});
const sectionUpdates = z.record(z.string(), z.object({
  stale: z.boolean(), status: z.string(), query_id: z.string().optional(),
  operation_id: z.string().nullish(),
}));
const developmentApproval = z.object({
  path: z.literal('preliminary_apply'), preview_intent: z.looseObject({ path: z.literal('preliminary') }),
  event_version: z.number().int().nonnegative(), scope: z.string(), candidate_hash: hash,
});
const reverseFields = { baseline: riskBaselineSchema, operation_id: z.string().regex(/^[a-zA-Z0-9_-]{1,96}$/) };
const approvalSchema = z.union([
  developmentApproval,
  z.strictObject({ ...reverseFields, candidate_hash: hash }),
]);
export type AxApproval = z.infer<typeof approvalSchema>;
export const tableSchema = z.object({
  id: z.string(), title: z.string(), rows: z.array(row),
  display_columns: z.array(z.object({ key: z.string(), label: z.string() })).optional(),
  note: z.string().nullish(), display_status: z.string().optional(), display_reason: z.string().optional(),
  sample: row.nullish(), period: z.union([row, z.array(z.string())]).nullish(),
  sample_count: z.number().nullish(), p50_krw_m2: decimal.nullish(),
  reference_date: z.string().nullish(), calculation_note: z.string().nullish(),
  total_check_count: z.number().nullish(), sources: z.union([row, z.array(z.unknown())]).nullish(),
  approval: approvalSchema.optional(),
});
export const reportSchema = z.object({
  title: z.string(), tables: z.array(tableSchema),
  sections: z.array(z.object({ id: z.string(), title: z.string(), table_ids: z.array(z.string()) })),
  charts: z.array(z.object({
    id: z.string(), title: z.string(), table_id: z.string(), kind: z.enum(['line', 'scatter']),
    x_unit: z.string(), y_unit: z.string(), scope: z.string().optional(),
    points: z.array(z.object({x: z.union([z.string(), z.number()]), y: decimal,
      cohort: z.enum(['old', 'new', 'other', 'unknown']).optional(), name: z.string().nullish(), build_year: z.number().nullish()})),
  })),
  selection: z.object({
    complete: z.boolean(), row_number: z.number().int().positive().nullish(),
    omitted_section_ids: z.array(z.string()),
  }).optional(),
});
export const balancePeriodsSchema = z.array(z.object({
  month: z.union([z.string(), z.number()]).transform(String), closing_cash: decimal, cash_deficit: decimal,
}));
const taskPayload = z.looseObject({
  status: z.string().optional(), operation_id: z.string().optional(),
  report: reportSchema.optional(), snapshot_hash: hash.optional(),
  section_updates: sectionUpdates.optional(),
  approval: approvalSchema.nullish(),
  document: z.object({
    schema_version: z.literal('ax-working-document-1'), title: z.string(), draft: z.literal(true),
    project_name: z.string().nullish(), reference_date: z.string().nullish(), note: z.string(),
  }).optional(),
});
const interpretationItemSchema = z.object({
  text: z.string(),
  evidence_refs: z.array(z.string()),
});
export const axInterpretationSchema = z.object({
  conclusion: interpretationItemSchema,
  insights: z.array(interpretationItemSchema),
  risks: z.array(interpretationItemSchema),
  follow_up: z.array(interpretationItemSchema),
  evidence_map: z.record(z.string(), z.object({
    section_id: z.string().nullish(),
    table_id: z.string().nullish(),
    label: z.string().optional(),
  })).optional(),
  scope: z.enum(['integrated_review', 'standalone_task', 'cross_project_comparison']),
  operation_id: z.string().nullish(),
  snapshot_hash: hash.nullish(),
  stale: z.boolean().optional(),
  stale_sections: z.array(z.string()).optional(),
});
export type AxInterpretation = z.infer<typeof axInterpretationSchema>;
export const axExecutionSchema = z.object({
  schema_version: z.literal('ax-composite-1'), operation_id: z.string(), context_ref: token.nullable(),
  status: z.enum(['supported', 'partial', 'blocked']), binding: axBinding,
  results: z.array(z.object({
    query_id: z.string(), query: z.string(), path: z.string().optional(), status: z.string(),
    reason: z.string().optional(), clarification: z.string().optional(),
    presentation_only: z.boolean().optional(), result: taskPayload.optional(), tables: z.array(tableSchema).default([]),
  })),
  review: z.object({
    report: reportSchema, snapshot: z.object({
      snapshot_hash: hash, binding: axBinding.extend({ site_id: z.string() }),
      sections: z.object({ economics: row.optional(), candidate_economics: row.optional() }),
    }),
    section_updates: sectionUpdates.optional(),
  }).nullable(),
  interpretation: axInterpretationSchema.nullish(),
  report_interpretation: axInterpretationSchema.nullish(),
});
export const axGlobalExecutionSchema = z.object({
  operation_id: z.string(), path: z.enum(['discover', 'compare_projects', 'reassess']),
  status: z.enum(['supported', 'partial', 'blocked', 'unsupported']), reason: z.string().nullish(),
  tables: z.array(tableSchema),
  project_binding: z.object({ project_id: token }).optional(),
  interpretation: axInterpretationSchema.nullish(),
});
export type AxGlobalQuery = { message: string } | { intent:
  | { path: 'compare_projects'; projects: { catalog_id: string }[] }
  | { path: 'reassess'; project_id: string }
};
export const axAppliedSchema = z.object({
  path: z.literal('preliminary_apply'), status: z.literal('applied'), alternative: sessionSchema,
  baseline: axBinding.pick({ session_id: true, event_version: true }),
});
export type AxExecution = z.infer<typeof axExecutionSchema>;
export type AxReport = z.infer<typeof reportSchema>;
export type AxChart = AxReport['charts'][number];
export type AxTable = z.infer<typeof tableSchema>;
export type AxTask = AxExecution['results'][number];
export type DevelopmentApproval = z.infer<typeof developmentApproval>;
export type AxQuery =
  | { message: string; context_ref?: string; answer_to?: string }
  | { tasks: { query: string; depends_on: string[]; intent: { path: 'review' } }[]; context_ref?: string };
