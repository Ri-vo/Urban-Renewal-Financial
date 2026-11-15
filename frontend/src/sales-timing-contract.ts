import { z } from 'zod';

const month = z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/);
const day = z.iso.date();
const integer = z.int().nonnegative();
const amounts = z.record(month, integer);
const scenario = z.strictObject({
  contracts: amounts,
  catch_up: z.literal('contract_month').nullable(),
  deposit_second_month_offset: z.union([z.literal(0), z.literal(1)]),
  balance_month: month,
  delay: z.strictObject({
    installment: integer.min(1).max(6), share_bps: integer.max(10_000), months: integer.max(120),
  }).nullable(),
});
export const timingInputsSchema = z.strictObject({
  funding: z.strictObject({
    opening_cash: integer, construction_payments: amounts, annual_rate_bps: integer.max(10_000),
    loan: z.strictObject({ amount: integer.positive(), draw_month: month, repay_month: month }).nullable(),
  }),
  baseline: scenario, alternative: scenario,
});
const detail = z.strictObject({
  contracted_units: integer, remaining_units: integer, contracted_krw: integer,
  in_horizon_krw: integer, deferred_krw: integer, delay_beyond_horizon_krw: integer,
  deferred_by_month: amounts, first_shortfall_month: month.nullable(),
  installment_months: z.array(amounts).length(6),
  periods: z.array(z.strictObject({
    month, receipts: integer, payments: integer, debt_draw: integer, interest_paid: integer,
    closing_debt: integer, closing_cash: z.int(), cash_deficit: integer,
  })).length(40),
});
const metric = z.strictObject({ baseline: integer, alternative: integer, delta: z.int(), reason: z.null() });
export const timingReplySchema = z.strictObject({
  scope: z.literal('scenario_only'), session_id: z.string(), event_version: integer,
  source_snapshot: z.string(),
  source: z.strictObject({
    source_url: z.url(), notice_date: day, sha256: z.string().regex(/^[0-9a-f]{64}$/),
    pages: z.tuple([z.literal(6), z.literal(7)]),
    eligible_units: z.literal(576), nominal_krw: z.literal(584_993_500_000),
    installments: z.array(z.strictObject({ installment: integer, published_date: day, banking_date: day })).length(6),
    deposit_first: z.literal('contract_date'),
    deposit_second: z.literal('within_one_month_after_contract'),
    balance: z.literal('designated_occupancy_date'),
    banking_rule: z.literal('next_banking_day_if_weekend_or_public_holiday'),
    temporary_use_rule: z.literal('temporary_use_defers_10_percent_of_supply_price_until_final_inspection'),
    calendar_source: z.url(),
  }),
  inputs: timingInputsSchema,
  metrics: z.strictObject({
    maximum_cash_deficit: metric, peak_debt_before_repayment: metric, debt_draw: metric, interest_paid: metric,
  }),
  scenarios: z.strictObject({ baseline: detail, alternative: detail }),
  diligence: z.array(z.string()).length(6),
}).refine(data => Object.values(data.scenarios).every(item =>
  item.contracted_units + item.remaining_units === data.source.eligible_units &&
  item.contracted_krw === item.in_horizon_krw + item.deferred_krw &&
  item.in_horizon_krw === item.periods.reduce((sum, row) => sum + row.receipts, 0) &&
  item.deferred_krw === Object.values(item.deferred_by_month).reduce((sum, amount) => sum + amount, 0) &&
  item.delay_beyond_horizon_krw <= item.deferred_krw &&
  item.periods.every(row => row.cash_deficit === Math.max(0, -row.closing_cash)) &&
  item.first_shortfall_month === (item.periods.find(row => row.cash_deficit > 0)?.month ?? null)),
'Invalid sales timing ledger');

export type TimingInputs = z.infer<typeof timingInputsSchema>;
export type TimingReply = z.infer<typeof timingReplySchema>;
