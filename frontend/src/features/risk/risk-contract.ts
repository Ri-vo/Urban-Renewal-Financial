import { z } from 'zod';
import { bindingSchema, comparisonBindingFields, mappingSchema, metricSchema } from '../../contracts';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import { salePriceReferenceFor, salePriceReferences, type SalePriceBenchmarkRow } from '../finance/price-adoption';
import { initialPriceRows } from '../finance/price-rows';

const hash = z.string().regex(/^[a-f0-9]{64}$/);
const id = z.string().min(1);
const month = z.string().regex(/^\d{4}-\d{2}$/);
const counter = z.int().nonnegative();
const axes = z.enum(['sale_price', 'construction_cost', 'interest_rate']);
const value = z.union([counter, z.string().min(1).max(32)]);
const goal = z.discriminatedUnion('metric', [
  z.strictObject({ metric: z.literal('scoped_margin_after_finance'), target: z.int() }),
  z.strictObject({ metric: z.literal('maximum_cash_deficit'), target: counter }),
]);
const operation = z.string().trim().min(1).max(128);
const rowId = z.string().trim().min(1).max(128);
export const riskRunRequest = z.strictObject({
  operation_id: operation, variable: axes, values: z.array(value).min(1).max(64), goal: goal.nullable(),
  // #299: the sale-price row to vary; omitted, the server keeps the first row.
  row_id: rowId.optional(),
  use_expanded_sale_references: z.boolean().optional(),
}).refine(request => request.variable === 'construction_cost' || request.values.every(value => typeof value === 'number'))
  .refine(request => request.row_id === undefined || request.variable === 'sale_price');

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
    borrower: id.nullish(), purpose: id.nullish(), interest_mode: id,
    coverage: z.enum(['partial', 'declared_complete']), semantic_scope: z.record(z.string(), z.unknown()).nullable(),
  }),
});
export const riskBaselineSchema = z.strictObject({
  session_id: id, event_version: counter, run_id: hash, run,
});
const shortfallStatus = z.enum(['shortfall', 'no_shortfall', 'not_calculated']);
export type ShortfallStatus = z.infer<typeof shortfallStatus>;
export const riskMetricsSchema = z.strictObject({
  scoped_margin_after_finance: metricSchema, maximum_cash_deficit: metricSchema,
  revenue: metricSchema.optional(), cost_before_finance: metricSchema.optional(),
  scoped_margin_before_finance: metricSchema.optional(),
  pre_financing_max_cash_shortfall: metricSchema.optional(),
  finance_cost: metricSchema.optional(),
  first_shortfall_month: z.strictObject({ baseline: month.nullable(), alternative: month.nullable() }),
  // #354: optional so responses from servers without it still parse.
  first_shortfall_status: z.strictObject({ baseline: shortfallStatus, alternative: shortfallStatus }).optional(),
});
const pointInput = {
  value, baseline_value: value.nullable(), unit: z.enum(['KRW/unit', 'KRW/m2', 'KRW', 'bps_per_year']),
};
const point = z.discriminatedUnion('state', [
  z.strictObject({
    ...pointInput, state: z.literal('calculated'), reason: z.null(), run_id: hash, run,
    metrics: riskMetricsSchema,
    monthly_deficits: z.array(z.strictObject({ month, cash_deficit: counter })),
  }),
  z.strictObject({
    ...pointInput, state: z.enum(['not_calculable', 'error']), reason: id,
    run_id: hash.nullable(), run: run.nullable(), metrics: z.null(), monthly_deficits: z.null(),
  }),
]);
const targetRow = z.strictObject({
  row_id: z.string().nullable(), type_id: z.string().nullable(), floor: z.string().nullable(),
  units: z.int().nullable(),
});
const riskReferenceAssumptionsSchema = z.strictObject({
  mode: z.literal('risk_expanded_sale_benchmark'),
  isolated_from_finance: z.literal(true),
  applied_rows: z.array(z.looseObject({
    row_id: z.string(),
    type_id: z.string().nullable().optional(),
    resolved_price_krw: counter,
  })).min(1),
});
const groupFields = {
  baseline: riskBaselineSchema, operation_id: operation, variable: axes,
  goal: goal.nullable(), scope: z.literal('scenario_only'),
  row_id: rowId.nullable(), target_row: targetRow.nullable(),
  reference_assumptions: riskReferenceAssumptionsSchema.optional(),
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

export const riskUnits = { sale_price: 'KRW/unit', construction_cost: 'KRW/m2', interest_rate: 'bps_per_year' } as const;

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
  finance: z.object({ loan: z.object({ borrower_id: id.nullish(), purpose: id.nullish(), interest_mode: id }) }),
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
    (basis.borrower ?? null) === (loan.borrower_id ?? null) &&
    (basis.purpose ?? null) === (loan.purpose ?? null) &&
    basis.interest_mode === loan.interest_mode;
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

/** #299: the reply must name the requested row (or, without one, the first row) as its target. */
export function riskTargetMatches(group: Pick<RiskGroup, 'row_id' | 'target_row'>, session: Session, request: RiskRequest) {
  if (group.row_id !== (request.row_id ?? null)) return false;
  if (request.variable !== 'sale_price') return group.target_row === null;
  if (group.target_row === null) return true;
  const rows = effectivePriceRows(session, Boolean(request.use_expanded_sale_references));
  const expected = request.row_id ?? rows?.[0]?.row_id;
  return expected !== undefined && group.target_row.row_id === expected;
}

function referenceAssumptionsMatch(
  assumptions: z.infer<typeof riskReferenceAssumptionsSchema> | undefined,
  session: Session,
  requested: boolean,
) {
  if (!requested) return assumptions === undefined;
  if (!assumptions) return true;
  return assumptions.applied_rows.every(applied => {
    const displayed = salePriceReferenceFor(session.view.request, applied.row_id);
    return !displayed || displayed.resolved_price_krw === applied.resolved_price_krw;
  });
}

type Sides<T> = { baseline: T; alternative: T };

/** #354: an optional status must agree with its month and with whether that series was calculated. */
export function shortfallStatusMatches(months: Sides<string | null>, status: Sides<ShortfallStatus> | undefined,
  calculated: Sides<boolean>) {
  return !status || (['baseline', 'alternative'] as const).every(side => status[side] ===
    (!calculated[side] ? 'not_calculated' : months[side] === null ? 'no_shortfall' : 'shortfall'));
}

export function matchesRiskGroup(group: RiskGroup, baseline: RiskBaseline, session: Session, request: RiskRequest) {
  const useExpanded = Boolean(request.use_expanded_sale_references);
  if (!matchesRiskBaseline(baseline, session) || !same(group.baseline, baseline) ||
      group.operation_id !== request.operation_id || group.variable !== request.variable || !same(group.goal, request.goal) ||
      !riskTargetMatches(group, session, request) ||
      !referenceAssumptionsMatch(group.reference_assumptions, session, useExpanded)) return false;
  if (group.state === 'calculating') return true;

  const result = (reviewState.currentResult(session) ?? reviewState.currentScopedResult(session))!;
  const original = baselineRiskValue(session, request.variable, request.row_id, { useExpandedSaleReferences: useExpanded });
  const hasRefAssumptions = Boolean(group.reference_assumptions);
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
    const { scoped_margin_after_finance, maximum_cash_deficit, first_shortfall_month, first_shortfall_status } = metrics;
    const analyticalFull = hasRefAssumptions ? monthly_deficits.length > 0 : result.periods !== null;
    const statusValid = shortfallStatusMatches(first_shortfall_month, first_shortfall_status,
      { baseline: analyticalFull, alternative: monthly_deficits.length > 0 });
    const profitValid = hasRefAssumptions
      ? scoped_margin_after_finance.reason === null && scoped_margin_after_finance.delta === scoped_margin_after_finance.alternative - scoped_margin_after_finance.baseline
      : validDelta(scoped_margin_after_finance, result.economics?.scoped_margin_after_finance ?? null);
    return point.baseline_value !== null && statusValid &&
      fixedBinding.every(key => run.binding[key] === baseline.run.binding[key]) &&
      same(run.mapping, baseline.run.mapping) && run.source_mode === baseline.run.source_mode &&
      run.source_snapshot === baseline.run.source_snapshot && same(run.comparison_basis, baseline.run.comparison_basis) &&
      (!analyticalFull ? monthly_deficits.length === 0 && maximum_cash_deficit.reason !== null &&
        ['revenue', 'cost_before_finance', 'scoped_margin_before_finance', 'finance_cost'].some(key => {
          const metric = metrics[key as keyof typeof metrics];
          if (!metric || !('reason' in metric) || metric.reason !== null) return false;
          if (hasRefAssumptions) return metric.delta === metric.alternative - metric.baseline;
          const scopedVal = (result.scoped_metrics as Record<string, unknown> | undefined)?.[key];
          return typeof scopedVal === 'number' && validDelta(metric, scopedVal);
        }) : profitValid && (hasRefAssumptions
          ? maximum_cash_deficit.reason === null && maximum_cash_deficit.delta === maximum_cash_deficit.alternative - maximum_cash_deficit.baseline
          : validDelta(maximum_cash_deficit, typeof result.maximum_cash_deficit === 'number' ? result.maximum_cash_deficit : null)) &&
      same(monthly_deficits.map(row => row.month), baseline.run.comparison_basis.periods) &&
      maximum_cash_deficit.alternative === Math.max(...monthly_deficits.map(row => row.cash_deficit)) &&
      (hasRefAssumptions || first_shortfall_month.baseline === (result.periods?.find(row => row.cash_deficit > 0)?.month ?? null)) &&
      first_shortfall_month.alternative === (monthly_deficits.find(row => row.cash_deficit > 0)?.month ?? null));
  });
}

const priceRowInput = z.object({
  row_id: z.string().optional(), type_id: z.string().nullish(), floor: z.string().nullish(),
  units: z.int().nullish(), price_krw: counter.nullish(),
});
const priceSchedule = z.object({ price_rows: z.array(z.unknown()) });

function priceRows(session: Session) {
  const parsed = priceSchedule.safeParse(session.view.request.scenario);
  return parsed.success ? parsed.data.price_rows.map(row => priceRowInput.safeParse(row).data ?? null) : null;
}

function effectivePriceRows(session: Session, useExpandedSaleReferences = false) {
  const rows = priceRows(session);
  if (rows && rows.length > 0) return rows;
  if (!useExpandedSaleReferences || !session.view.request.plan) return rows;
  const generated = initialPriceRows(session.view.request);
  return generated.length > 0 ? generated : rows;
}

function rowText(row: { type_id?: string | null; floor?: string | null }) {
  return [row.type_id, row.floor].filter(Boolean).join(' · ');
}

/** #299: rows a sale-price Risk run can target, labelled by type, floor and units. */
export function priceRowOptions(
  session: Session,
  { useExpandedSaleReferences = false }: { useExpandedSaleReferences?: boolean } = {},
) {
  return (effectivePriceRows(session, useExpandedSaleReferences) ?? []).flatMap(row => row?.row_id ? [{
    row_id: row.row_id, label: [rowText(row), row.units == null ? '세대수 미확정' : `${row.units}세대`].filter(Boolean).join(' · '),
  }] : []);
}

function targetIndex(session: Session, rowId?: string | null, useExpandedSaleReferences = false) {
  const rows = effectivePriceRows(session, useExpandedSaleReferences);
  if (!rows?.length) return -1;
  return rowId == null ? 0 : rows.findIndex(row => row?.row_id === rowId);
}

export function salePriceScope(
  session: Session,
  rowId?: string | null,
  { useExpandedSaleReferences = false }: { useExpandedSaleReferences?: boolean } = {},
): string {
  const rows = effectivePriceRows(session, useExpandedSaleReferences);
  const index = targetIndex(session, rowId, useExpandedSaleReferences);
  const row = rows?.[index];
  const which = index === 0 || rowId == null ? '첫 번째 가격 행' : '선택한 가격 행';
  if (!rows || !row || row.units == null || row.units <= 0) {
    // 행을 지정한 요청만 서버가 세대수를 검사해 거절한다. 지정하지 않은 첫 행 요청은 이전처럼 계산된다(#299).
    return rowId == null
      ? `${which}에만 적용됩니다. 대상 행의 세대수가 확정되지 않아 변경되는 세대 범위를 표시할 수 없습니다. 전체 가격표를 일괄 변경하는 기능은 지원하지 않습니다.`
      : `${which}에만 적용됩니다. 대상 행의 세대수가 확정되지 않으면 계산하지 않습니다. 전체 가격표를 일괄 변경하는 기능은 지원하지 않습니다.`;
  }
  const label = [row.row_id, rowText(row)].filter(Boolean).join(' · ');
  return `${which}${label ? ` (${label})` : ''} · ${row.units}세대만 변경합니다. 나머지 ${rows.length - 1}개 가격 행은 유지됩니다(같은 유형의 다른 층 포함). 전체 가격표 일괄 변경은 미지원입니다.`;
}

/** Disclosure for a finished group, from the target the server resolved rather than the live selection. */
export function riskTargetScope(group: Pick<RiskGroup, 'row_id' | 'target_row'>): string {
  const which = group.row_id === null ? '첫 번째 가격 행' : '선택한 가격 행';
  const row = group.target_row;
  if (!row) return `${which}을 확인할 수 없어 계산하지 않았습니다.`;
  const label = [row.row_id, rowText(row)].filter(Boolean).join(' · ');
  return `${which}${label ? ` (${label})` : ''}${row.units === null ? '' : ` · ${row.units}세대`}만 변경했습니다. 다른 가격 행은 유지됩니다.`;
}
const costInput = z.object({ construction_rate_krw_m2: value });
const rateInput = z.object({ loan: z.object({ annual_rate_bps: z.object({ value: counter }) }) });

export function baselineRiskValue(
  session: Session,
  variable: RiskVariable,
  rowId?: string | null,
  { useExpandedSaleReferences = false }: { useExpandedSaleReferences?: boolean } = {},
) {
  const { scenario, finance } = session.view.request;
  switch (variable) {
    case 'sale_price': {
      const rows = effectivePriceRows(session, useExpandedSaleReferences);
      const row = rows?.[targetIndex(session, rowId, useExpandedSaleReferences)];
      if (row?.price_krw != null) return row.price_krw;
      if (useExpandedSaleReferences && row?.row_id) {
        return salePriceReferenceFor(session.view.request, row.row_id)?.resolved_price_krw ?? null;
      }
      return null;
    }
    case 'construction_cost': return riskUnit(session, variable) === 'KRW'
      ? constructionTotal.safeParse(session.view.request).data?.p33_construction_total.value ?? null
      : costInput.safeParse(scenario).data?.construction_rate_krw_m2 ?? null;
    case 'interest_rate': return rateInput.safeParse(finance).data?.loan.annual_rate_bps.value ?? null;
  }
}

export const GRID_MAX_AXIS_POINTS = 9;
export const GRID_MAX_CELLS = 49;
export const GRID_STEP_OPTIONS = [2.5, 5, 10] as const;

export const RISK_REASON_LABELS: Record<string, string> = {
  partial_coverage: '부분 비용 범위',
  pf_evidence_changed_or_unavailable: '공시 근거가 변경되었거나 현재 확인할 수 없습니다. Finance에서 다시 확인하세요.',
  financing_cost_requires_debt_schedule: '월초 잔액 기준 금리는 제거된 차입 일정에 의존해 계산에 반영되지 않습니다.',
  interest_rate_not_used_by_current_mode: '이자를 직접 입력한 일정에는 금리 변화를 적용할 수 없습니다.',
  duplicate_point: '같은 절대값의 앞선 조건을 확인하세요.',
  risk_target_row_unavailable: '대상 가격 행이 없거나 세대수가 확정되지 않았습니다. 가격 행을 다시 선택하세요.',
  invalid_or_missing_point_input: '입력 단위와 허용 범위를 확인하세요.',
  sale_price_baseline_unavailable: '기준 분양가가 없어 이 조합을 계산할 수 없습니다.',
  construction_cost_baseline_unavailable: '기준 공사비가 없어 이 조합을 계산할 수 없습니다.',
  rate_precision_unrepresentable: '공사비 단가의 허용 정밀도를 초과해 계산하지 않았습니다.',
  missing_financial_inputs: '이 조합에 필요한 기본 입력이 부족합니다.',
  calculation_timeout: '계산 시간이 초과되었습니다. 새 계산으로 다시 시도하세요.',
  calculation_failed: '계산 중 오류가 발생했습니다. 다시 시도하세요.',
  invalid_run_binding: '이 조건을 기준 계산에 연결할 수 없습니다.',
  risk_baseline_changed: '기준 조건이 바뀌었습니다. 상단에서 현재 조건을 재산정한 뒤 다시 실행하세요.',
  risk_baseline_not_calculable: '기준 산정 결과에 유효한 수입 또는 직접공사비 입력이 없거나 VAT·금융비 범위가 미확인입니다. 상세 조건에서 확인 후 재산정하세요.',
  binding_mismatch: '기준 또는 결과의 연결이 최신 상태와 다릅니다. 상단에서 현재 조건을 다시 계산하세요.',
  session_not_found: '세션을 사용할 수 없습니다. 검토 대상 또는 직접 조건 입력을 다시 선택하세요.',
  risk_operation_not_found: '이 계산을 조회할 수 없습니다. 새 계산으로 다시 시도하세요.',
  missing_or_invalid_numeric_value: '기초 현금 또는 금융·수납 일정이 없어 이 범위에서 미산정',
  timeout: '응답 시간이 초과되었습니다. 동일 작업을 다시 요청할 수 있습니다.',
  network: '연결을 확인한 뒤 다시 시도하세요.',
  expanded_benchmark_reference_changed: '표시된 참고 분양가가 최신 시장 근거와 다릅니다. Finance에서 시장 기준가를 새로고침한 뒤 다시 시도하세요.',
  market_snapshot_unavailable: '시장 거래 스냅샷을 확인할 수 없어 참고 분양가를 검증할 수 없습니다.',
};

const pctString = z.string().regex(/^-?\d+(?:\.\d{1,2})?$/);
const pctInput = z.union([z.number().finite().min(-90).max(200), pctString]);

export const riskGridRunRequest = z.strictObject({
  operation_id: operation,
  sale_price_pcts: z.array(pctInput).min(1).max(GRID_MAX_AXIS_POINTS),
  construction_cost_pcts: z.array(pctInput).min(1).max(GRID_MAX_AXIS_POINTS),
  use_expanded_sale_references: z.boolean().optional(),
}).refine(req => req.sale_price_pcts.length * req.construction_cost_pcts.length <= GRID_MAX_CELLS);

const gridAxesSchema = z.strictObject({
  sale_price: z.strictObject({
    total_rows: counter,
    eligible_rows: counter,
    unavailable_rows: counter,
    eligible_units: counter,
    available: z.boolean(),
  }),
  construction_cost: z.strictObject({
    mode: z.enum(['rate', 'total']),
    unit: z.enum(['KRW/m2', 'KRW']),
    baseline_value: value.nullable(),
    available: z.boolean(),
  }),
});

const gridCellBase = {
  sale_price_pct: pctString,
  construction_cost_pct: pctString,
  applied_construction_value: value.nullable(),
  applied_construction_unit: z.enum(['KRW/m2', 'KRW']),
  is_baseline: z.boolean(),
  reused_baseline: z.boolean(),
  run_id: hash.nullable(),
};

export const riskGridCellSchema = z.discriminatedUnion('state', [
  z.strictObject({
    ...gridCellBase,
    state: z.literal('calculated'),
    reason: z.null(),
    run,
    metrics: riskMetricsSchema,
  }),
  z.strictObject({
    ...gridCellBase,
    state: z.enum(['not_calculable', 'error']),
    reason: id,
    run: run.nullable(),
    metrics: z.null(),
  }),
]);

const gridFields = {
  baseline: riskBaselineSchema,
  operation_id: operation,
  scope: z.literal('scenario_only'),
  sale_price_pcts: z.array(pctString).min(1).max(GRID_MAX_AXIS_POINTS),
  construction_cost_pcts: z.array(pctString).min(1).max(GRID_MAX_AXIS_POINTS),
  axes: gridAxesSchema,
  reference_assumptions: riskReferenceAssumptionsSchema.optional(),
};

export const riskGridSchema = z.discriminatedUnion('state', [
  z.strictObject({ ...gridFields, state: z.literal('calculating'), cells: z.null(), elapsed_ms: z.null() }),
  z.strictObject({
    ...gridFields,
    state: z.literal('finished'),
    cells: z.array(riskGridCellSchema).min(1).max(GRID_MAX_CELLS),
    elapsed_ms: counter.nullable(),
  }),
]);

export type RiskGridRequest = z.infer<typeof riskGridRunRequest>;
export type RiskGridCell = z.infer<typeof riskGridCellSchema>;
export type RiskGrid = z.infer<typeof riskGridSchema>;
export type FinishedRiskGrid = Extract<RiskGrid, { state: 'finished' }>;
export type GridMetricKey =
  | 'scoped_margin_before_finance'
  | 'scoped_margin_after_finance'
  | 'maximum_cash_deficit'
  | 'revenue'
  | 'cost_before_finance';

export function canonicalPctText(value: number | string): string {
  const num = Number(value);
  if (!Number.isFinite(num) || num === 0) return '0';
  return String(Math.round(num * 100) / 100);
}

const MAX_AXIS_STEPS = Math.floor((GRID_MAX_AXIS_POINTS - 1) / 2);
const MAX_RANGE_PCT = 30;

function maxStepsForCapacity(otherPoints: number, step: number): number {
  const byCells = Math.floor((Math.min(GRID_MAX_AXIS_POINTS, Math.floor(GRID_MAX_CELLS / otherPoints)) - 1) / 2);
  const byRange = Math.floor(MAX_RANGE_PCT / step);
  return Math.max(1, Math.min(MAX_AXIS_STEPS, byCells, byRange));
}

function buildSymmetricAxis(steps: number, step: number, descending: boolean): number[] {
  const values: number[] = [];
  for (let i = -steps; i <= steps; i += 1) {
    values.push(Math.round(i * step * 100) / 100);
  }
  return descending ? values.reverse() : values;
}

/**
 * Authoritative 2D grid range rule:
 * - Both axes are symmetric around 0% in multiples of `step`.
 * - Each axis is bounded by <= 9 points, <= 30% range, and remaining capacity (<= 49 cells)
 *   given the other axis, so adjusting one axis never silently shrinks the other.
 */
export function resolveGridAxes(saleRangeInput: number, costRangeInput: number, stepInput: number) {
  const step = Math.max(0.5, stepInput);
  const absMaxSteps = Math.max(1, Math.min(MAX_AXIS_STEPS, Math.floor(MAX_RANGE_PCT / step)));
  let sSteps = Math.min(absMaxSteps, Math.max(1, Math.round(saleRangeInput / step)));
  let cSteps = Math.min(absMaxSteps, Math.max(1, Math.round(costRangeInput / step)));
  while ((2 * sSteps + 1) * (2 * cSteps + 1) > GRID_MAX_CELLS) {
    if (sSteps >= cSteps && sSteps > 1) sSteps -= 1;
    else if (cSteps > 1) cSteps -= 1;
    else break;
  }
  const salePcts = buildSymmetricAxis(sSteps, step, true);
  const costPcts = buildSymmetricAxis(cSteps, step, false);
  const roundPct = (steps: number) => Math.round(steps * step * 100) / 100;
  return {
    step,
    saleRange: roundPct(sSteps),
    costRange: roundPct(cSteps),
    saleMaxRange: roundPct(maxStepsForCapacity(costPcts.length, step)),
    costMaxRange: roundPct(maxStepsForCapacity(salePcts.length, step)),
    salePcts,
    costPcts,
    salePctStrings: salePcts.map(canonicalPctText),
    costPctStrings: costPcts.map(canonicalPctText),
    count: salePcts.length * costPcts.length,
  };
}

export function matchesRiskGrid(
  grid: RiskGrid,
  baseline: RiskBaseline,
  session: Session,
  request: RiskGridRequest,
): boolean {
  if (!matchesRiskBaseline(baseline, session) || !same(grid.baseline, baseline) ||
      grid.operation_id !== request.operation_id ||
      !referenceAssumptionsMatch(grid.reference_assumptions, session, Boolean(request.use_expanded_sale_references))) return false;
  const expectedSale = request.sale_price_pcts.map(canonicalPctText);
  const expectedCost = request.construction_cost_pcts.map(canonicalPctText);
  if (!same(grid.sale_price_pcts, expectedSale) || !same(grid.construction_cost_pcts, expectedCost)) return false;
  if (grid.state === 'calculating') return true;

  const expectedCount = expectedSale.length * expectedCost.length;
  if (grid.cells.length !== expectedCount) return false;
  const fixedBinding = comparisonBindingFields.filter(key => !['quantity_hash', 'scenario_hash', 'input_hash'].includes(key));
  const runIds = new Set([baseline.run_id]);
  let idx = 0;
  for (const salePct of expectedSale) {
    for (const costPct of expectedCost) {
      const cell = grid.cells[idx++];
      if (cell.sale_price_pct !== salePct || cell.construction_cost_pct !== costPct) return false;
      if (cell.run_id !== null) {
        if (runIds.has(cell.run_id)) return false;
        runIds.add(cell.run_id);
      }
      if (cell.state === 'calculated') {
        if (!fixedBinding.every(key => cell.run.binding[key] === baseline.run.binding[key]) ||
            !same(cell.run.mapping, baseline.run.mapping) ||
            cell.run.source_mode !== baseline.run.source_mode ||
            cell.run.source_snapshot !== baseline.run.source_snapshot ||
            !same(cell.run.comparison_basis, baseline.run.comparison_basis)) {
          return false;
        }
      }
    }
  }
  return true;
}

export type RiskAvailabilityState = 'ready' | 'partial' | 'baseline_required' | 'recalculation_required';
export type RiskSupportedMode = '2d' | 'construction_only' | 'sale_only' | 'unavailable';

export interface RiskCapabilities {
  state: RiskAvailabilityState;
  supportedMode: RiskSupportedMode;
  badge: '기준값 필요' | '부분 분석 가능' | '재산정 필요' | null;
  canRun2D: boolean;
  canRun1D: boolean;
  hasResult: boolean;
  isFullResult: boolean;
  salePrice: {
    available: boolean;
    totalRows: number;
    eligibleRows: number;
    unavailableRows: number;
    eligibleUnits: number;
  };
  constructionCost: {
    available: boolean;
    mode: 'rate' | 'total';
    unit: 'KRW/m2' | 'KRW';
    baselineValue: number | string | null;
  };
  expandedReferences: SalePriceBenchmarkRow[];
  usingExpandedReferences: boolean;
  blockers: { label: string; actionLabel: string; place: string }[];
}

export function riskCapabilities(
  session: Session | null,
  { busy = false, needsRefresh = false, draftBlocked = false, useExpandedSaleReferences = false }: {
    busy?: boolean; needsRefresh?: boolean; draftBlocked?: boolean; useExpandedSaleReferences?: boolean;
  } = {},
): RiskCapabilities {
  const candidateRows = session ? (effectivePriceRows(session, true) ?? []) : [];
  const expandedReferences = session ? salePriceReferences(session.view.request).filter(ref => {
    const match = candidateRows.find(row => row?.row_id === ref.row_id);
    return Boolean(match && match.price_krw == null && typeof match.units === 'number' && match.units > 0);
  }) : [];
  const refByRowId = new Map(expandedReferences.map(ref => [ref.row_id, ref]));
  const usingExpandedReferences = useExpandedSaleReferences && expandedReferences.length > 0;
  const rows = session ? (effectivePriceRows(session, usingExpandedReferences) ?? []) : [];
  const eligible = rows.filter(
    (row): row is NonNullable<typeof row> & { units: number } =>
      !!row && typeof row.units === 'number' && row.units > 0
      && ((typeof row.price_krw === 'number' && row.price_krw >= 0)
        || (usingExpandedReferences && typeof row.row_id === 'string' && refByRowId.has(row.row_id))),
  );
  const salePrice = {
    available: eligible.length > 0,
    totalRows: rows.length,
    eligibleRows: eligible.length,
    unavailableRows: rows.length - eligible.length,
    eligibleUnits: eligible.reduce((sum, row) => sum + row.units, 0),
  };

  const costUnit = session ? (riskUnit(session, 'construction_cost') as 'KRW/m2' | 'KRW') : 'KRW/m2';
  const costVal = session ? baselineRiskValue(session, 'construction_cost') : null;
  const constructionCost = {
    available: costVal !== null,
    mode: costUnit === 'KRW' ? 'total' as const : 'rate' as const,
    unit: costUnit,
    baselineValue: costVal,
  };

  const full = session ? reviewState.currentResult(session) : null;
  const scoped = full || !session ? null : reviewState.currentScopedResult(session);
  const active = full ?? scoped;
  const hasResult = !!active;
  const isFullResult = !!full;
  const recalcNeeded = Boolean(
    session && (draftBlocked || needsRefresh || session.view.calculation_status === 'recalculation_required'),
  );

  const blockers: { label: string; actionLabel: string; place: string }[] = [];
  if (!session) {
    blockers.push({ label: '검토할 사업지를 선택하거나 직접 조건을 입력한 뒤 산정하세요.', actionLabel: '사업성 분석으로 이동', place: '__summary__' });
  } else if (recalcNeeded) {
    blockers.push({ label: '입력이 변경되었거나 재산정이 필요합니다. 상단에서 재산정한 뒤 분석을 실행하세요.', actionLabel: '사업성 분석으로 이동', place: '__summary__' });
  } else {
    if (!hasResult) {
      blockers.push({ label: '먼저 기준 사업수지를 산정해야 민감도 분석을 실행할 수 있습니다.', actionLabel: '사업성 분석으로 이동', place: '__summary__' });
    }
    if (!salePrice.available) {
      blockers.push({ label: '일반분양 주택형별 분양가와 세대수가 필요합니다.', actionLabel: '분양가 입력 확인', place: '일반분양 주택형별 가격' });
    }
    if (!constructionCost.available) {
      blockers.push({ label: '직접 공사비 기준(단가 또는 총액)이 필요합니다.', actionLabel: '공사비 입력 확인', place: '공사비 산정 기준' });
    }
  }

  const canRun2D = !busy && !recalcNeeded && hasResult && salePrice.available && constructionCost.available;
  const canRun1D = !busy && !recalcNeeded && hasResult && (salePrice.available || constructionCost.available);
  const supportedMode: RiskSupportedMode = !hasResult || recalcNeeded
    ? 'unavailable'
    : salePrice.available && constructionCost.available
      ? '2d'
      : constructionCost.available
        ? 'construction_only'
        : salePrice.available
          ? 'sale_only'
          : 'unavailable';

  let state: RiskAvailabilityState;
  let badge: RiskCapabilities['badge'];
  if (recalcNeeded) {
    state = 'recalculation_required';
    badge = '재산정 필요';
  } else if (!hasResult || (!salePrice.available && !constructionCost.available)) {
    state = 'baseline_required';
    badge = '기준값 필요';
  } else if (!salePrice.available || !constructionCost.available || !isFullResult) {
    state = 'partial';
    badge = '부분 분석 가능';
  } else {
    state = 'ready';
    badge = null;
  }

  return {
    state, supportedMode, badge, canRun2D, canRun1D, hasResult, isFullResult,
    salePrice, constructionCost, expandedReferences, usingExpandedReferences, blockers,
  };
}
