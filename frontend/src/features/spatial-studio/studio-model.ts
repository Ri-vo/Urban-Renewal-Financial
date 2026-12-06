import { z } from 'zod';
import type { ReviewRequest, Session } from '../../contracts';

const decimal = z.union([z.string(), z.number().finite()]).transform(String)
  .refine(value => /^\d{1,24}(?:\.\d{1,24})?$/.test(value));
const planShape = z.object({
  scope: z.literal('general_sale_notice'), area_unit: z.literal('m2'), area_partition: z.string().min(1),
  construction_basis: z.enum(['total_gfa_m2', 'explicit']),
});
const quantities = z.object({
  site_id: z.string(), plan_id: z.string(), plan_version: z.int().positive(), source_version: z.string(),
  model_version: z.string(), input_snapshot_hash: z.string(), area_unit: z.literal('m2'),
  values: z.record(z.string(), z.unknown()),
});
export const quantityRows = [
  ['general_sale_units', '일반분양 세대수'],
  ['building_footprint_m2', '건축면적 (㎡)'],
  ['total_gfa_m2', '건축연면적 (㎡)'],
  ['far_counted_gfa_m2', '용적률 산정 연면적 (㎡)'],
  ['unallocated_far_gfa_m2', '미배분 용적률 산정 면적 (㎡)'],
  ['above_grade_excluded_m2', '지상 용적률 제외 면적 (㎡)'],
  ['below_grade_gfa_m2', '지하 연면적 (㎡)'],
  ['total_units', '전체 세대수'],
  ['member_units', '조합원 배정 (보류분 포함)'],
  ['rental_units', '임대 배정'],
  ['construction_basis_area_m2', '공사비 기준면적 (㎡)'],
] as const;

export function planFootprint(request: ReviewRequest) {
  const areas = z.object({ building_footprint_m2: decimal.nullable() }).safeParse(request.plan.areas);
  return areas.data?.building_footprint_m2 ?? null;
}

// A user edit is an assumption even when it equals an observed value.
export function withFootprintAssumption(request: ReviewRequest, footprint: string): ReviewRequest {
  const ids = request.plan.evidence_ids as string[] | undefined;
  return { ...request, plan: { ...request.plan, evidence_status: 'assumed',
    ...(ids?.some(id => id.startsWith('planning-footprint|'))
      ? { evidence_ids: ids.filter(id => !id.startsWith('planning-footprint|')) } : {}),
    areas: { ...request.plan.areas as object, building_footprint_m2: footprint,
      ...((request.plan.areas as Record<string, unknown>).assumed_bcr_percent != null ? { assumed_bcr_percent: null } : {}) } } };
}

export function validFootprint(raw: string, precision = 1) {
  return /^\d{1,24}(?:\.\d+)?$/.test(raw) && Number(raw) > 0 &&
    Number.isFinite(Number(raw)) && !/[1-9]/.test(raw.split('.')[1]?.slice(precision) ?? '');
}

function compatiblePlans(a: ReviewRequest, b: ReviewRequest) {
  const left = planShape.safeParse(a.plan).data;
  const right = planShape.safeParse(b.plan).data;
  return a.plan.site_id === b.plan.site_id && a.plan.source_version === b.plan.source_version &&
    left && right && left.area_partition === right.area_partition && left.scope === right.scope;
}

function usableSource(session: Session) {
  return ['ready', 'partial', 'missing_fields'].includes(session.view.source_state) &&
    session.view.freshness.retrieval !== 'stale' &&
    session.view.snapshot_id === session.view.source.snapshot_id &&
    session.view.snapshot_id === session.view.mapping.snapshot_id &&
    session.view.mapping.plan_site_id === session.view.request.plan.site_id;
}

function sameSite(a: Session, b: Session) {
  const left = a.view;
  const right = b.view;
  return left.snapshot_id === right.snapshot_id && left.mode === right.mode &&
    left.source.source_version === right.source.source_version &&
    left.mapping.site_id === right.mapping.site_id && left.mapping.site_version === right.mapping.site_version;
}

export function quantityForPlan(session: Session | null) {
  if (!session || session.view.calculation_state !== 'current' || !usableSource(session)) return null;
  const { request, result } = session.view;
  if (!result || !['calculated', 'blocked_missing_inputs'].includes(result.status)) return null;
  const quantity = quantities.safeParse(result?.quantity).data;
  if (!quantity) return null;
  const { binding } = result;
  if (binding.contract_version !== request.contract_version || binding.model_version !== request.model_version ||
      binding.site_id !== request.plan.site_id || binding.plan_id !== request.plan.plan_id ||
      binding.plan_version !== request.plan.version || binding.source_version !== request.plan.source_version ||
      binding.scenario_id !== request.scenario.scenario_id || binding.scenario_version !== request.scenario.version) return null;
  return quantity.site_id === binding.site_id && quantity.plan_id === binding.plan_id &&
    quantity.plan_version === binding.plan_version && quantity.source_version === binding.source_version &&
    quantity.model_version === binding.quantity_model_version && quantity.input_snapshot_hash === binding.quantity_hash
    ? quantity : null;
}

function difference(a: string, b: string) {
  const [aw, af = ''] = a.split('.');
  const [bw, bf = ''] = b.split('.');
  const scale = Math.max(af.length, bf.length);
  const amount = BigInt(bw + bf.padEnd(scale, '0')) - BigInt(aw + af.padEnd(scale, '0'));
  const digits = (amount < 0n ? -amount : amount).toString().padStart(scale + 1, '0');
  const fraction = scale ? digits.slice(-scale).replace(/0+$/, '') : '';
  const whole = digits.slice(0, digits.length - scale);
  return `${amount < 0n ? '−' : amount > 0n ? '+' : ''}${whole}${fraction ? '.' + fraction : ''}`;
}

export function capturePlan(session: Session, request: ReviewRequest) {
  const { view } = session;
  return { request, snapshot: view.snapshot_id, site: view.mapping.site_id, siteVersion: view.mapping.site_version };
}
export type BaselinePlan = ReturnType<typeof capturePlan>;

export function draftFootprintDifference(baseline: BaselinePlan | null, alternative: Session, raw: string) {
  const a = baseline && planFootprint(baseline.request);
  const { view } = alternative;
  return a !== null && baseline && validFootprint(a, alternative.view.source.project_review ? 4 : 1) &&
    validFootprint(raw, alternative.view.source.project_review ? 4 : 1) && usableSource(alternative) &&
    baseline.snapshot === view.snapshot_id && baseline.site === view.mapping.site_id &&
    baseline.siteVersion === view.mapping.site_version && compatiblePlans(baseline.request, view.request)
    ? difference(a, raw) : null;
}

export function appliedPlanQuantities(baseline: Session | null, alternative: Session, pending: boolean) {
  const a = quantityForPlan(baseline);
  const b = pending ? null : quantityForPlan(alternative);
  const compatible = a && b && baseline && baseline.session_id !== alternative.session_id &&
    a.model_version === b.model_version && sameSite(baseline, alternative) &&
    compatiblePlans(baseline.view.request, alternative.view.request);
  return quantityRows.map(([key, label]) => {
    const left = decimal.safeParse(a?.values[key]).data ?? null;
    const right = decimal.safeParse(b?.values[key]).data ?? null;
    const sameBasis = key !== 'construction_basis_area_m2' ||
      baseline?.view.request.plan.construction_basis === alternative.view.request.plan.construction_basis;
    return { key, label, a: left, b: right,
      delta: compatible && sameBasis && left !== null && right !== null ? difference(left, right) : null };
  });
}
