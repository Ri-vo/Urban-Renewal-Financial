import { z } from 'zod';
import { bindingSchema, comparisonBindingFields, mappingSchema, metricSchema } from '../../contracts';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';

const hash = z.string().regex(/^[a-f0-9]{64}$/);
const id = z.string().min(1);
const month = z.string().regex(/^\d{4}-\d{2}$/);
const counter = z.int().nonnegative();
const axes = z.enum(['sale_price', 'construction_cost', 'interest_rate', 'loan_limit']);
const value = z.union([counter, z.string().min(1).max(32)]);
const goal = z.discriminatedUnion('metric', [
  z.strictObject({ metric: z.literal('project_profit'), target: z.int() }),
  z.strictObject({ metric: z.literal('maximum_cash_deficit'), target: counter }),
]);
const operation = z.string().trim().min(1).max(128);
export const riskRunRequest = z.strictObject({
  operation_id: operation, variable: axes, values: z.array(value).min(1).max(64), goal: goal.nullable(),
}).refine(request => request.variable === 'construction_cost' || request.values.every(value => typeof value === 'number'));

const run = z.strictObject({
  binding: bindingSchema, mapping: mappingSchema, revision: counter, request_sequence: counter,
  source_snapshot: hash, source_mode: z.enum(['mock', 'recorded', 'live']),
  comparison_basis: z.looseObject({
    currency: z.literal('KRW'), periods: z.array(month).nullable(), plan_id: id, scenario_id: id,
    reference_date: id, model: id, contract: id, scope_note: z.string(),
    quantity_definition: z.record(z.string(), z.unknown()),
    base_definitions: z.record(id, z.tuple([id, id])),
    stream_definitions: z.object({
      revenues: z.record(id, z.tuple([id, id, id, id])),
      costs: z.record(id, z.tuple([id, id, id, id])),
    }),
    borrower: id, purpose: id, interest_mode: id,
    coverage: z.enum(['partial', 'declared_complete']), semantic_scope: z.record(z.string(), z.unknown()).nullable(),
  }),
});
export const riskBaselineSchema = z.strictObject({
  session_id: id, event_version: counter, run_id: hash, run,
});
const pointInput = {
  value, baseline_value: value.nullable(), unit: z.enum(['KRW/unit', 'KRW/m2', 'bps_per_year', 'KRW']),
};
const point = z.discriminatedUnion('state', [
  z.strictObject({
    ...pointInput, state: z.literal('calculated'), reason: z.null(), run_id: hash, run,
    metrics: z.strictObject({
      project_profit: metricSchema, maximum_cash_deficit: metricSchema,
      revenue: metricSchema.optional(), cost_before_finance: metricSchema.optional(),
      finance_cost: metricSchema.optional(), peak_debt_before_repayment: metricSchema.optional(),
      first_shortfall_month: z.strictObject({ baseline: month.nullable(), alternative: month.nullable() }),
    }),
    monthly_deficits: z.array(z.strictObject({ month, cash_deficit: counter })),
  }),
  z.strictObject({
    ...pointInput, state: z.enum(['not_calculable', 'error']), reason: id,
    run_id: hash.nullable(), run: run.nullable(), metrics: z.null(), monthly_deficits: z.null(),
  }),
]);
const groupFields = {
  baseline: riskBaselineSchema, operation_id: operation, variable: axes,
  goal: goal.nullable(), scope: z.literal('scenario_only'),
};
export const riskGroupSchema = z.discriminatedUnion('state', [
  z.strictObject({ ...groupFields, state: z.literal('calculating'), points: z.null(), boundary_candidate: z.null() }),
  z.strictObject({
    ...groupFields, state: z.literal('finished'), points: z.array(point).min(1).max(64),
    boundary_candidate: z.strictObject({ left_run_id: hash, right_run_id: hash }).nullable(),
  }),
]);

export type RiskBaseline = z.infer<typeof riskBaselineSchema>;
export type RiskRequest = z.infer<typeof riskRunRequest>;
export type RiskGroup = z.infer<typeof riskGroupSchema>;
export type RiskVariable = z.infer<typeof axes>;

export const riskUnits = { sale_price: 'KRW/unit', construction_cost: 'KRW/m2', interest_rate: 'bps_per_year', loan_limit: 'KRW' } as const;

const constructionTotal = z.object({ p33_construction_total: z.object({ value: counter }) });
/** Construction cost varies the baseline's own pricing basis: an explicit KRW total or the KRW/m2 rate. */
export function riskUnit(session: Session, variable: RiskVariable) {
  return variable === 'construction_cost' && session.view.request.p33_construction_total != null ? 'KRW' : riskUnits[variable];
}

function same(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (!a || !b || typeof a !== 'object' || typeof b !== 'object' || Array.isArray(a) !== Array.isArray(b)) return false;
  const left = Object.entries(a);
  const right = b as Record<string, unknown>;
  return left.length === Object.keys(right).length &&
    left.every(([key, item]) => Object.hasOwn(right, key) && same(item, right[key]));
}

const accountingRequest = z.object({
  budget: z.object({
    base_evidence: z.record(id, z.object({ as_of: id, vat_basis: id })),
    revenues: z.record(id, streamInput()),
    costs: z.record(id, streamInput()),
  }),
  finance: z.object({ loan: z.object({ borrower_id: id, purpose: id, interest_mode: id }) }),
});
function streamInput() {
  return z.object({
    basis_note: id, vat_basis: id, economic_total: z.object({ as_of: id }), cash_total: z.object({ as_of: id }),
  });
}

function matchesAccounting(basis: RiskBaseline['run']['comparison_basis'], request: Session['view']['request']) {
  const context = accountingRequest.safeParse(request);
  if (!context.success) return false;
  const { budget, finance: { loan } } = context.data;
  const quantity = Object.fromEntries(['scope', 'area_unit', 'area_partition', 'construction_basis', 'source_version']
    .map(key => [key, request.plan[key]]));
  const bases = Object.fromEntries(Object.entries(budget.base_evidence).map(([key, item]) => [key, [item.as_of, item.vat_basis]]));
  const streams = (items: typeof budget.revenues) => Object.fromEntries(Object.entries(items)
    .map(([key, item]) => [key, [item.basis_note, item.vat_basis, item.economic_total.as_of, item.cash_total.as_of]]));
  return same(basis.quantity_definition, quantity) && same(basis.base_definitions, bases) &&
    same(basis.stream_definitions, { revenues: streams(budget.revenues), costs: streams(budget.costs) }) &&
    basis.borrower === loan.borrower_id && basis.purpose === loan.purpose && basis.interest_mode === loan.interest_mode;
}

export function matchesRiskBaseline(baseline: RiskBaseline, session: Session) {
  const { view } = session;
  const result = reviewState.currentResult(session) ?? reviewState.currentScopedResult(session);
  const basis = baseline.run.comparison_basis;
  return !!result && baseline.session_id === session.session_id && baseline.event_version === session.event_version &&
    baseline.run.revision === view.revision && baseline.run.request_sequence === view.request_sequence &&
    baseline.run.source_snapshot === view.snapshot_id && baseline.run.source_mode === view.mode &&
    same(baseline.run.mapping, view.mapping) && same(baseline.run.binding, result.binding) &&
    basis.currency === result.currency && same(basis.periods, result.periods?.map(row => row.month) ?? view.request.scenario.periods) &&
    basis.plan_id === view.request.plan.plan_id && basis.scenario_id === view.request.scenario.scenario_id &&
    basis.reference_date === view.request.plan.reference_date && basis.model === view.request.model_version &&
    basis.contract === view.request.contract_version && basis.scope_note === view.request.budget.scope_note &&
    basis.coverage === view.request.budget.coverage && same(basis.semantic_scope, view.request.semantic_scope ?? null) &&
    matchesAccounting(basis, view.request);
}

function validDelta(metric: z.infer<typeof metricSchema>, baseline: number | null) {
  return metric.reason === null && metric.baseline === baseline && metric.delta === metric.alternative - metric.baseline;
}

export function matchesRiskGroup(group: RiskGroup, baseline: RiskBaseline, session: Session, request: RiskRequest) {
  if (!matchesRiskBaseline(baseline, session) || !same(group.baseline, baseline) ||
      group.operation_id !== request.operation_id || group.variable !== request.variable || !same(group.goal, request.goal)) return false;
  if (group.state === 'calculating') return true;

  const result = (reviewState.currentResult(session) ?? reviewState.currentScopedResult(session))!;
  const original = baselineRiskValue(session, request.variable);
  const runIds = new Set([baseline.run_id]);
  const fixedBinding = comparisonBindingFields.filter(key => !['quantity_hash', 'scenario_hash', 'input_hash'].includes(key));
  return group.points.length === request.values.length && group.points.every((point, index) => {
    if (point.value !== request.values[index] || point.unit !== riskUnit(session, request.variable) ||
        (point.baseline_value !== null && point.baseline_value !== original)) return false;
    if (point.run_id !== null) {
      if (runIds.has(point.run_id)) return false;
      runIds.add(point.run_id);
    }
    if (point.state !== 'calculated') return true;
    const { run, metrics, monthly_deficits } = point;
    const { project_profit, maximum_cash_deficit, first_shortfall_month } = metrics;
    const partial = baseline.run.comparison_basis.coverage === 'partial';
    const profitValid = partial ? project_profit.reason === 'partial_coverage' :
      validDelta(project_profit, result.economics?.project_profit ?? null);
    return point.baseline_value !== null &&
      fixedBinding.every(key => run.binding[key] === baseline.run.binding[key]) &&
      same(run.mapping, baseline.run.mapping) && run.source_mode === baseline.run.source_mode &&
      run.source_snapshot === baseline.run.source_snapshot && same(run.comparison_basis, baseline.run.comparison_basis) &&
      (result.periods === null ? monthly_deficits.length === 0 && maximum_cash_deficit.reason !== null &&
        ['revenue', 'cost_before_finance', 'finance_cost', 'peak_debt_before_repayment'].some(key => {
          const metric = metrics[key as keyof typeof metrics];
          return metric && 'reason' in metric && typeof result.scoped_metrics?.[key] === 'number' && validDelta(metric, result.scoped_metrics[key] as number);
        }) : profitValid && validDelta(maximum_cash_deficit, result.maximum_cash_deficit) &&
      same(monthly_deficits.map(row => row.month), baseline.run.comparison_basis.periods) &&
      maximum_cash_deficit.alternative === Math.max(...monthly_deficits.map(row => row.cash_deficit)) &&
      first_shortfall_month.baseline === (result.periods.find(row => row.cash_deficit > 0)?.month ?? null) &&
      first_shortfall_month.alternative === (monthly_deficits.find(row => row.cash_deficit > 0)?.month ?? null));
  });
}

const saleInput = z.object({ price_rows: z.tuple([z.object({ price_krw: counter })], z.unknown()) });
const priceSchedule = z.object({
  price_rows: z.array(z.object({
    row_id: z.string().optional(),
    units: z.int().positive(),
    price_krw: counter,
  })).min(1),
});

export function salePriceScope(session: Session): string {
  const parsed = priceSchedule.safeParse(session.view.request.scenario);
  if (!parsed.success) {
    return '첫 번째 가격 행에만 적용됩니다. 전체 가격표를 일괄 변경하는 기능은 지원하지 않습니다.';
  }
  const rows = parsed.data.price_rows;
  const first = rows[0];
  const label = first.row_id ? ` (${first.row_id})` : '';
  return `첫 번째 가격 행${label} · ${first.units}세대만 변경합니다. 나머지 ${rows.length - 1}개 가격 행은 유지됩니다. 전체 가격표 일괄 변경은 미지원입니다.`;
}
const costInput = z.object({ construction_rate_krw_m2: value });
const rateInput = z.object({ loan: z.object({ annual_rate_bps: z.object({ value: counter }) }) });

export function baselineRiskValue(session: Session, variable: RiskVariable) {
  const { scenario, finance } = session.view.request;
  switch (variable) {
    case 'sale_price': return saleInput.safeParse(scenario).data?.price_rows[0].price_krw ?? null;
    case 'construction_cost': return riskUnit(session, variable) === 'KRW'
      ? constructionTotal.safeParse(session.view.request).data?.p33_construction_total.value ?? null
      : costInput.safeParse(scenario).data?.construction_rate_krw_m2 ?? null;
    case 'interest_rate': return rateInput.safeParse(finance).data?.loan.annual_rate_bps.value ?? null;
    case 'loan_limit': return z.object({loan:z.object({limit:z.object({value:counter})})}).safeParse(finance).data?.loan.limit.value ?? null;
  }
}
