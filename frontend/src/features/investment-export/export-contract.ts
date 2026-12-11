import { z } from 'zod';
import { bindingSchema, comparisonBindingFields } from '../../contracts';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import { disclosureSchema } from '../corporate-policy/policy-contract';

export const exportVersion = 'p34-export-1';
export const xlsxMime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
export const labels = {
  summary: '심사 요약', assumptions: '분석 가정', economics: '사업수지',
  cashflow: '월별 현금흐름', comparison: '대안 비교',
  risk: '위험 및 제약', sources: '출처 및 판본',
} as const;
export type Section = keyof typeof labels;
export const sections = Object.keys(labels) as Section[];
export const requiredSections: Section[] = ['summary', 'assumptions', 'sources'];
const key = z.string().regex(/^[a-f0-9]{32}$/);
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const id = z.string().trim().min(1).max(250);
const count = z.int().nonnegative();
const scope = z.enum(['finance', 'decision_brief']);
const target = z.strictObject({
  session_id: key, event_version: count, revision: count.positive(), request_sequence: count.positive(),
  site_id: id, site_version: id, source_snapshot: hash, catalog_version: id, binding: bindingSchema.strict(),
});
const comparison = z.strictObject({ pair_id: hash, baseline: target });
export const exportRequestSchema = z.strictObject({
  contract_version: z.literal(exportVersion), operation_id: key, scope, format: z.literal('xlsx'),
  snapshot_kind: z.enum(['current', 'historical']), target,
  sections: z.array(z.enum(sections)).refine(value =>
    new Set(value).size === value.length && requiredSections.every(section => value.includes(section))),
  comparison: comparison.nullable(),
  decision: z.strictObject({ value: z.enum(['continue', 'revise', 'hold']).nullable(),
    note: z.string().max(2000), target }).nullable(),
  policy_details: disclosureSchema.optional(),
});
export type ExportRequest = z.infer<typeof exportRequestSchema>;
export const exportCancelSchema = z.strictObject({ cancelled: z.literal(true) });

const coverage = z.strictObject({ included: z.boolean(), reason: id.nullable() });
export const exportManifestSchema = z.strictObject({
  export_id: key, operation_id: key, contract_version: z.literal(exportVersion),
  template_version: z.literal('p34-investment-review-ko-1'), scope, snapshot_kind: z.enum(['current', 'historical']),
  target, run_id: hash, analysis_reference_date: z.iso.date(), snapshot_hash: hash,
  sections: z.record(z.enum(sections), coverage),
  comparison: comparison.nullable(),
  rights: z.strictObject({ status: z.literal('limited'), evidence_rows: count, permitted_rows: count })
    .refine(value => value.permitted_rows <= value.evidence_rows),
  limitations: z.array(id).min(1), generated_at: z.iso.datetime({ offset: true }),
  filename: z.string().regex(/^investment-review-[a-f0-9]{12}\.xlsx$/),
  mime_type: z.literal(xlsxMime), size: count.positive().max(8 * 1024 * 1024), sha256: hash,
}).refine(value => value.filename === 'investment-review-' + value.export_id.slice(0, 12) + '.xlsx');
export type ExportManifest = z.infer<typeof exportManifestSchema>;

const partialCostSemanticReasons = new Set([
  'semantic_classification_required', 'semantic_scope_unverified',
  'finance_cost_scope_unresolved', 'finance_inclusive_cost_unsupported',
]);

export function exportTarget(session: Session) {
  const full = reviewState.currentResult(session);
  const fullEligible = !!full && full.periods.length > 0;
  const scoped = full ? null : reviewState.currentScopedResult(session);
  const hasScopedMetrics = Boolean(scoped?.scoped_metrics && Object.keys(scoped.scoped_metrics).length);
  const scopedEligible = !!scoped
    && (scoped as { financing_constraints?: { state?: string } }).financing_constraints?.state !== 'violated'
    && (!scoped.semantic_reason
      ? hasScopedMetrics || Boolean(scoped.project_cash_flow?.length)
      : partialCostSemanticReasons.has(scoped.semantic_reason)
        && hasScopedMetrics && !scoped.project_cash_flow?.length);
  const binding = fullEligible ? full.binding : (scopedEligible ? scoped.binding : undefined);
  if (!binding) return null;
  const view = session.view;
  const parsed = target.safeParse({
    session_id: session.session_id, event_version: session.event_version, revision: view.revision,
    request_sequence: view.request_sequence, site_id: view.mapping.site_id, site_version: view.mapping.site_version,
    source_snapshot: view.snapshot_id, catalog_version: view.source.source_version,
    binding: Object.fromEntries(comparisonBindingFields.map(key => [key, binding[key]])),
  });
  return parsed.success ? parsed.data : null;
}

function sameTarget(a: z.infer<typeof target>, b: z.infer<typeof target>) {
  return a.session_id === b.session_id && a.event_version === b.event_version &&
    a.revision === b.revision && a.request_sequence === b.request_sequence && a.site_id === b.site_id &&
    a.site_version === b.site_version && a.source_snapshot === b.source_snapshot && a.catalog_version === b.catalog_version &&
    comparisonBindingFields.every(key => a.binding[key] === b.binding[key]);
}

export function matchesExport(request: ExportRequest, manifest: ExportManifest) {
  return manifest.operation_id === request.operation_id && manifest.scope === request.scope &&
    manifest.snapshot_kind === request.snapshot_kind && sameTarget(manifest.target, request.target) &&
    sections.every(section => manifest.sections[section].included === request.sections.includes(section)) &&
    (manifest.comparison === null ? (!request.comparison || !!manifest.sections.comparison.reason) :
      request.comparison?.pair_id === manifest.comparison.pair_id &&
      sameTarget(request.comparison.baseline, manifest.comparison.baseline));
}
