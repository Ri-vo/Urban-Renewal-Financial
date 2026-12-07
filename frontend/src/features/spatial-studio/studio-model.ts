import { z } from 'zod';
import { quantityResultSchema, type QuantityResult, type ReviewRequest, type Session } from '../../contracts';

const decimal = z.union([z.string(), z.number().finite()]).transform(String)
  .refine(value => /^\d{1,24}(?:\.\d{1,24})?$/.test(value));
const planShape = z.object({
  scope: z.literal('general_sale_notice'),
  area_unit: z.literal('m2'),
  area_partition: z.enum(['unknown', 'synthetic_assumed', 'documented_partition']),
  construction_basis: z.enum(['total_gfa_m2', 'explicit']).nullable().optional(),
});

export const primaryQuantityKeys = [
  'total_units',
  'general_sale_units',
  'total_gfa_m2',
  'construction_basis_area_m2',
] as const;

export const quantityRows = [
  ['total_units', '전체 세대수'],
  ['general_sale_units', '일반분양 세대수'],
  ['total_gfa_m2', '총연면적 (㎡)'],
  ['construction_basis_area_m2', '공사비 기준면적 (㎡)'],
  ['legal_site_area_m2', '대지면적 (㎡)'],
  ['building_footprint_m2', '건축면적 (㎡)'],
  ['bcr_percent', '건폐율 (%)'],
  ['mathematical_far_percent', '용적률 (%)'],
  ['far_counted_gfa_m2', '용적률 산정 연면적 (㎡)'],
  ['unallocated_far_gfa_m2', '미배분 용적률 산정 면적 (㎡)'],
  ['other_residential_far_m2', '기타 주거 용적률 면적 (㎡)'],
  ['commercial_far_m2', '상가 용적률 면적 (㎡)'],
  ['above_grade_excluded_m2', '지상 용적률 제외 면적 (㎡)'],
  ['below_grade_gfa_m2', '지하 연면적 (㎡)'],
  ['member_units', '조합원 배정'],
  ['rental_units', '임대 배정'],
] as const;

export function planFootprint(request: ReviewRequest) {
  const areas = z.object({ building_footprint_m2: decimal.nullable() }).safeParse(request.plan.areas);
  return areas.data?.building_footprint_m2 ?? null;
}

// A user edit is an assumption even when it equals an observed value.
export function withFootprintAssumption(request: ReviewRequest, footprint: string): ReviewRequest {
  const ids = request.plan.evidence_ids as string[] | undefined;
  return {
    ...request,
    plan: {
      ...request.plan,
      evidence_status: 'assumed',
      ...(ids?.some(id => id.startsWith('planning-footprint|'))
        ? { evidence_ids: ids.filter(id => !id.startsWith('planning-footprint|')) }
        : {}),
      areas: {
        ...(request.plan.areas as object),
        building_footprint_m2: footprint,
        ...((request.plan.areas as Record<string, unknown>).assumed_bcr_percent != null
          ? { assumed_bcr_percent: null }
          : {}),
      },
    },
  };
}

export function validFootprint(raw: string, precision = 1) {
  return /^\d{1,24}(?:\.\d+)?$/.test(raw) && Number(raw) > 0 &&
    Number.isFinite(Number(raw)) && !/[1-9]/.test(raw.split('.')[1]?.slice(precision) ?? '');
}

function compatiblePlans(a: ReviewRequest, b: ReviewRequest) {
  const left = planShape.safeParse(a.plan).data;
  const right = planShape.safeParse(b.plan).data;
  return a.plan.site_id === b.plan.site_id && a.plan.source_version === b.plan.source_version &&
    left && right && left.scope === right.scope;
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

export function quantityForPlan(session: Session | null): QuantityResult | null {
  if (!session || !usableSource(session)) return null;
  const { request, result } = session.view;
  const raw = session.view.quantity_result ?? (
    session.view.calculation_state === 'current' &&
    result &&
    ['calculated', 'blocked_missing_inputs'].includes(result.status)
      ? result.quantity
      : null
  );
  const quantity = quantityResultSchema.safeParse(raw).data;
  if (!quantity) return null;
  if (
    quantity.site_id !== request.plan.site_id ||
    quantity.plan_id !== request.plan.plan_id ||
    quantity.plan_version !== request.plan.version ||
    quantity.source_version !== request.plan.source_version
  ) {
    return null;
  }
  if (session.view.calculation_state === 'current' && result?.binding) {
    const { binding } = result;
    if (
      binding.contract_version !== request.contract_version ||
      binding.model_version !== request.model_version ||
      binding.site_id !== request.plan.site_id ||
      binding.plan_id !== request.plan.plan_id ||
      binding.plan_version !== request.plan.version ||
      binding.source_version !== request.plan.source_version ||
      binding.scenario_id !== request.scenario.scenario_id ||
      binding.scenario_version !== request.scenario.version ||
      quantity.model_version !== binding.quantity_model_version ||
      quantity.input_snapshot_hash !== binding.quantity_hash
    ) {
      return null;
    }
  }
  return quantity;
}

export function difference(a: string, b: string) {
  const [aw, af = ''] = a.split('.');
  const [bw, bf = ''] = b.split('.');
  const scale = Math.max(af.length, bf.length);
  const amount = BigInt(bw + bf.padEnd(scale, '0')) - BigInt(aw + af.padEnd(scale, '0'));
  const digits = (amount < 0n ? -amount : amount).toString().padStart(scale + 1, '0');
  const fraction = scale ? digits.slice(-scale).replace(/0+$/, '') : '';
  const whole = digits.slice(0, digits.length - scale);
  return `${amount < 0n ? '−' : amount > 0n ? '+' : ''}${whole}${fraction ? '.' + fraction : ''}`;
}

function matchesPlanQuantity(request: ReviewRequest, quantity: QuantityResult | null | undefined): quantity is QuantityResult {
  const parsed = quantityResultSchema.safeParse(quantity).data;
  if (!parsed) return false;
  return (
    parsed.site_id === request.plan.site_id &&
    parsed.plan_id === request.plan.plan_id &&
    parsed.plan_version === request.plan.version &&
    parsed.source_version === request.plan.source_version
  );
}

function samePlanBody(a: ReviewRequest['plan'], b: ReviewRequest['plan']) {
  const stripVer = (val: unknown) => JSON.stringify(val, (key, item) => (key === 'version' ? undefined : item));
  return (
    a.site_id === b.site_id &&
    a.plan_id === b.plan_id &&
    a.source_version === b.source_version &&
    stripVer(a) === stripVer(b)
  );
}

export function capturePlan(session: Session, request: ReviewRequest, quantity?: QuantityResult | null) {
  const { view } = session;
  const resolvedQuantity =
    quantity !== undefined
      ? matchesPlanQuantity(request, quantity)
        ? quantity
        : null
      : samePlanBody(request.plan, view.request.plan)
        ? quantityForPlan(session)
        : null;
  return {
    request,
    quantity: resolvedQuantity,
    snapshot: view.snapshot_id,
    site: view.mapping.site_id,
    siteVersion: view.mapping.site_version,
    mode: view.mode,
    sourceVersion: view.source.source_version,
  };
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

function isBaselinePlan(value: Session | BaselinePlan): value is BaselinePlan {
  return 'snapshot' in value && 'request' in value;
}

export function appliedPlanQuantities(
  baseline: Session | BaselinePlan | null,
  alternative: Session,
  pending: boolean,
) {
  const a = baseline ? (isBaselinePlan(baseline) ? baseline.quantity : quantityForPlan(baseline)) : null;
  const aRequest = baseline ? (isBaselinePlan(baseline) ? baseline.request : baseline.view.request) : null;
  const b = pending ? null : quantityForPlan(alternative);
  const sameContext = baseline
    ? isBaselinePlan(baseline)
      ? baseline.snapshot === alternative.view.snapshot_id &&
        baseline.site === alternative.view.mapping.site_id &&
        baseline.siteVersion === alternative.view.mapping.site_version &&
        baseline.mode === alternative.view.mode &&
        baseline.sourceVersion === alternative.view.source.source_version
      : sameSite(baseline, alternative)
    : false;
  const compatible = !!(
    a && b && aRequest && sameContext &&
    a.model_version === b.model_version &&
    compatiblePlans(aRequest, alternative.view.request)
  );
  const aContractTotal = !!aRequest?.p33_construction_total;
  const bContractTotal = !!alternative.view.request.p33_construction_total;

  return quantityRows.map(([key, label]) => {
    const left = decimal.safeParse(a?.values[key]).data ?? null;
    const right = decimal.safeParse(b?.values[key]).data ?? null;
    const aNotApplicable = key === 'construction_basis_area_m2' && aContractTotal;
    const bNotApplicable = key === 'construction_basis_area_m2' && bContractTotal;
    const incompatibleBasis =
      key === 'construction_basis_area_m2' &&
      !!aRequest &&
      (aRequest.plan.construction_basis !== alternative.view.request.plan.construction_basis ||
        aContractTotal !== bContractTotal);
    const sameBasis = !incompatibleBasis;
    return {
      key,
      label,
      a: left,
      b: right,
      aNotApplicable,
      bNotApplicable,
      incompatibleBasis: compatible && incompatibleBasis,
      delta: compatible && sameBasis && left !== null && right !== null ? difference(left, right) : null,
    };
  });
}
