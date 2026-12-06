import { z } from 'zod';
import { bindingSchema } from '../../contracts';
import { riskBaselineSchema } from '../risk/risk-contract';

const money = z.string().regex(/^-?(0|[1-9]\d*)$/);
const month = z.string().regex(/^\d{4}-\d{2}$/);
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const streams = z.array(z.enum(['general_sale'])).max(1);
const ratio = z.object({ numerator: z.int(), denominator: z.int() }).nullable();
export const stressModes = ['cost_only', 'delay_only', 'combined'] as const;
export type StressMode = typeof stressModes[number];
const legacyTermsSchema = z.strictObject({
  version: z.literal('fixed-stress-1'),
  sales_start: z.record(z.string(), month),
  streams,
  other_revenues_unaffected: z.literal(true).optional(),
  financing_fixed: z.boolean(),
});
const generalTermsSchema = z.strictObject({
  version: z.literal('fixed-stress-1'),
  mode: z.enum(stressModes),
  construction_increase_percent: z.number().min(0).max(200).refine(
    value => Number.isFinite(value) && /^\d+(?:\.\d{1,2})?$/.test(String(value)),
    'At most two decimal places allowed',
  ),
  receipt_delay_months: z.number().int().min(0).max(60),
  sales_start: z.record(z.string(), month),
  streams,
  other_revenues_unaffected: z.literal(true).optional(),
  financing_fixed: z.boolean(),
}).refine(terms => {
  if (terms.mode === 'cost_only') return terms.construction_increase_percent > 0 && terms.receipt_delay_months === 0;
  if (terms.mode === 'delay_only') return terms.construction_increase_percent === 0 && terms.receipt_delay_months >= 1 && terms.streams.length === 1;
  return terms.construction_increase_percent > 0 && terms.receipt_delay_months >= 1 && terms.streams.length === 1;
}, 'Invalid stress mode parameters');
export const termsSchema = z.union([generalTermsSchema, legacyTermsSchema]);
const metricFields = {
  revenue: money.nullable(), direct_construction: money.nullable(), cost_before_finance: money.nullable(),
  scoped_margin_before_finance: money.nullable(), scoped_margin_after_finance: money.nullable(),
  construction_cost_coverage_ratio: ratio,
  construction_and_financing_cost_coverage_ratio: ratio,
  additional_funding_required: money.nullable(), remaining_funds: money.nullable(),
  finance_cost: money.nullable(), interest_paid: money.nullable(),
  first_shortfall_month: month.nullable(), first_shortfall_amount: money.nullable(),
  maximum_cash_deficit: money.nullable(), peak_debt_before_repayment: money.nullable(),
  closing_cash: money.nullable(), closing_debt: money.nullable(), maturity_unpaid_months: z.array(month).nullable(),
};
const metrics = z.strictObject(metricFields);
const delta = z.strictObject({
  revenue: money.nullable(), direct_construction: money.nullable(), cost_before_finance: money.nullable(),
  scoped_margin_before_finance: money.nullable(), scoped_margin_after_finance: money.nullable(),
  construction_cost_coverage_ratio: z.null(),
  construction_and_financing_cost_coverage_ratio: z.null(),
  additional_funding_required: money.nullable(), remaining_funds: money.nullable(),
  finance_cost: money.nullable(), interest_paid: money.nullable(),
  first_shortfall_month: z.null(), first_shortfall_amount: money.nullable(),
  maximum_cash_deficit: money.nullable(), peak_debt_before_repayment: money.nullable(),
  closing_cash: money.nullable(), closing_debt: money.nullable(), maturity_unpaid_months: z.null(),
});
const row = z.strictObject({
  month, opening_cash: money.nullable(), opening_debt: money.nullable(), receipts: money.nullable(), payments: money.nullable(),
  project_cf: money.nullable(), financing_cf: money.nullable(), equity_cf: money.nullable(), investor_cf: money.nullable(),
  closing_cash: money.nullable(), closing_debt: money.nullable(), cash_deficit: money.nullable(), interest_paid: money.nullable(),
  fees_paid: money.nullable(), debt_draw: money.nullable(), principal_repayment: money.nullable(), equity_injection: money.nullable(),
  maturity_unpaid: z.boolean().nullable(),
});
const line = z.strictObject({
  side: z.enum(['revenue', 'cost']), economic_total: money.nullable(), cash_total: money.nullable(), allocations: z.array(money).nullable(),
});
const overflow = z.array(z.strictObject({ stream: z.string(), month, amount: money }));
const calculated = z.strictObject({
  state: z.literal('calculated'), reason: z.null(), overflow,
  baseline: metrics, stress: metrics, delta,
  monthly: z.strictObject({ baseline: z.array(row), stress: z.array(row) }),
  streams: z.strictObject({ baseline: z.record(z.string(), line), stress: z.record(z.string(), line) }),
  metric_reasons: z.record(z.string(), z.string().nullable()),
  assumption_provenance: z.strictObject({
    version: z.literal('fixed-stress-1'), status: z.literal('assumed'), source: z.literal('user_confirmation'), actor: z.literal('session_user'), created_at: z.iso.datetime({ offset: true }),
    baseline_input_hash: hash, shifted_sales_start: z.record(z.string(), month),
    mode: z.enum(stressModes).optional(),
    construction_increase_percent: z.string().optional(),
    receipt_delay_months: z.number().int().min(0).max(60).optional(),
  }),
  binding: bindingSchema, terms: termsSchema, run_id: hash, limitations: z.array(z.string()),
  unsupported: z.record(z.string(), z.strictObject({ value: z.null(), reason: z.literal('unsupported') })),
});
const unavailable = z.strictObject({
  state: z.enum(['not_applicable', 'not_calculable', 'error']), reason: z.string(),
  overflow, recovery: z.string(),
});
export const replySchema = z.strictObject({
  contract: z.literal('fixed-stress-1'), baseline: riskBaselineSchema,
  operation_id: z.string().min(1), result: z.union([
    calculated, unavailable, z.strictObject({ state: z.literal('calculating'), reason: z.null() }),
  ]),
});
export type StressTerms = z.infer<typeof termsSchema>;
export type StressReply = z.infer<typeof replySchema>;
export type CalculatedStress = z.infer<typeof calculated>;

export function formatMoney(value: string | null): string {
  if (value === null) return '미산정';
  const negative = value.startsWith('-');
  const digits = negative ? value.slice(1) : value;
  return (negative ? '-' : '') + digits.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '원';
}

export const reasonText: Record<string, string> = {
  receipt_horizon_overflow: '지연된 수납이 분석기간을 벗어납니다. 수납과 자금 일정을 포함한 기준 기간을 직접 확정한 뒤 재계산하세요.',
  sale_start_horizon_overflow: '지연된 분양 시작이 분석기간을 벗어납니다. 기준 기간을 확인하세요.',
  shared_weights_cannot_isolate_stream: '일반분양과 상가 중 일부만 지연하는 일정은 현재 지원하지 않습니다.',
  shared_weight_tail_not_zero: '현재 수납 가중치로는 금액을 보존하며 이동할 수 없습니다. 수납 일정을 확인하세요.',
  rate_precision_unrepresentable: '공사비 단가의 증가율을 현재 정밀도로 표현할 수 없습니다. 공사비 기준을 확인하세요.',
  no_eligible_sales_cash: '지연할 판매 수납이 없습니다.',
  stress_confirmation_required: '대상 수납과 시작월을 확인하세요.',
  stress_dependencies_unconfirmed: '다른 수입과 자금 일정에 대한 확인이 필요합니다.',
  sale_start_or_link_unverified: '판매 시작월과 대상 수납을 확인하세요.',
  receipts_before_sales_start: '시작월보다 앞선 수납이 있습니다. 시작월과 수납 일정을 확인하세요.',
  calendar_overflow: '지연된 날짜를 계산할 수 없습니다. 기간을 확인하세요.',
  invalid_stress_input: '금융 입력을 확인하고 현재 기준으로 다시 계산하세요.',
  blocked_missing_inputs: '필요한 금융 입력이 누락되었습니다.',
  calculation_failed: '계산에 실패했습니다. 현재 기준을 확인한 뒤 다시 시도하세요.',
  stale: '기준 입력이 변경되었습니다. 현재 기준으로 다시 계산하세요.',
  network: '연결을 확인한 뒤 진행 중인 요청을 다시 확인하세요.',
  timeout: '응답이 지연되었습니다. 진행 중인 요청을 다시 확인하세요.',
  http: '서버 요청에 실패했습니다. 현재 기준과 연결을 확인하세요.',
  risk_baseline_changed: '기준 입력이 변경되었습니다. 현재 조건을 다시 계산하세요.',
  risk_baseline_not_calculable: '기준 금융 입력이 유효한지(오류·위반·의미 확인 누락 여부) 확인하고 다시 계산하세요.',
  missing_construction_cost: '직접 공사비가 입력되지 않아 공사비 스트레스를 계산할 수 없습니다.',
  missing_sales_revenue: '일반분양 매출이 입력되지 않아 수납 지연 스트레스를 계산할 수 없습니다.',
  missing_receipt_schedule: '일반분양 수납 일정이 완전하지 않아 수납 지연 스트레스를 계산할 수 없습니다.',
  combined_cost_shock_unavailable: '복합 스트레스에는 직접 공사비가 필요합니다. 직접 공사비가 없어 공사비 충격을 적용할 수 없습니다.',
  combined_delay_shock_unavailable: '복합 스트레스에는 일반분양 매출과 수납 일정이 필요합니다. 수납 지연 충격을 적용할 수 없습니다.',
  missing_combined_stress_inputs: '복합 스트레스에 필요한 직접 공사비와 일반분양 수납 일정이 모두 확인되지 않았습니다.',
  operation_id_conflict: '요청 조건이 충돌했습니다. 현재 기준과 가정을 다시 확인하세요.',
  invalid_response: '계산 응답을 확인할 수 없습니다. 현재 기준으로 다시 시도하세요.',
};

export const metricReasonText: Record<string, string> = {
  missing_general_sale_revenue: '일반분양 매출 미입력으로 미산정',
  missing_construction_cost: '직접 공사비 미입력으로 미산정',
  missing_revenue_and_construction_cost: '일반분양 매출 및 직접 공사비 미입력으로 미산정',
  zero_construction_cost: '직접 공사비가 0원이어서 비율 미산정',
  missing_debt_schedule_or_opening_debt: '기초 차입잔액 또는 차입·상환 일정 미입력으로 미산정',
  missing_financing_terms_or_schedule: '대출 조건(금리·기간·수수료) 또는 차입 일정 미입력으로 미산정',
  missing_monthly_cash_flow_ledger: '월별 전체 자금수지 원장 입력(기초 현금·일정) 누락으로 미산정',
  missing_revenue_cost_or_financing: '일반분양 매출, 공사비 또는 금융 조건 미입력으로 미산정',
  nonpositive_cost_and_finance_denominator: '공사비 및 금융비용 합계가 0 이하여서 비율 미산정',
  missing_cash_flow_ledger_inputs: '기초 현금, 수납·지급 일정 또는 월별 자금조달 일정 누락으로 미산정',
  partial_coverage: '부분 회계 범위로 전체 사업이익 미산정',
};
