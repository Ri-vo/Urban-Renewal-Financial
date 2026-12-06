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
  other_revenues_unaffected: z.literal(true),
  financing_fixed: z.literal(true),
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
  other_revenues_unaffected: z.literal(true),
  financing_fixed: z.literal(true),
}).refine(terms => {
  if (terms.mode === 'cost_only') return terms.construction_increase_percent > 0 && terms.receipt_delay_months === 0;
  if (terms.mode === 'delay_only') return terms.construction_increase_percent === 0 && terms.receipt_delay_months >= 1 && terms.streams.length === 1;
  return terms.construction_increase_percent > 0 && terms.receipt_delay_months >= 1 && terms.streams.length === 1;
}, 'Invalid stress mode parameters');
export const termsSchema = z.union([generalTermsSchema, legacyTermsSchema]);
const metricFields = {
  revenue: money, direct_construction: money, cost_before_finance: money,
  scoped_margin_before_finance: money, scoped_margin_after_finance: money,
  construction_cost_coverage_ratio: ratio,
  construction_and_financing_cost_coverage_ratio: ratio,
  additional_funding_required: money, remaining_funds: money,
  finance_cost: money, interest_paid: money,
  first_shortfall_month: month.nullable(), first_shortfall_amount: money,
  maximum_cash_deficit: money, peak_debt_before_repayment: money,
  closing_cash: money, closing_debt: money, maturity_unpaid_months: z.array(month),
};
const metrics = z.strictObject(metricFields);
const delta = z.strictObject({
  revenue: money, direct_construction: money, cost_before_finance: money,
  scoped_margin_before_finance: money, scoped_margin_after_finance: money,
  construction_cost_coverage_ratio: z.null(),
  construction_and_financing_cost_coverage_ratio: z.null(),
  additional_funding_required: money, remaining_funds: money,
  finance_cost: money, interest_paid: money,
  first_shortfall_month: z.null(), first_shortfall_amount: money,
  maximum_cash_deficit: money, peak_debt_before_repayment: money,
  closing_cash: money, closing_debt: money, maturity_unpaid_months: z.null(),
});
const row = z.strictObject({
  month, opening_cash: money, opening_debt: money, receipts: money, payments: money,
  project_cf: money, financing_cf: money, equity_cf: money, investor_cf: money,
  closing_cash: money, closing_debt: money, cash_deficit: money, interest_paid: money,
  fees_paid: money, debt_draw: money, principal_repayment: money, equity_injection: money,
  maturity_unpaid: z.boolean(),
});
const line = z.strictObject({
  side: z.enum(['revenue', 'cost']), economic_total: money, cash_total: money, allocations: z.array(money),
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
  risk_baseline_not_calculable: '기준 금융 입력이 완전한지 확인하고 다시 계산하세요.',
  operation_id_conflict: '요청 조건이 충돌했습니다. 현재 기준과 가정을 다시 확인하세요.',
  invalid_response: '계산 응답을 확인할 수 없습니다. 현재 기준으로 다시 시도하세요.',
};
