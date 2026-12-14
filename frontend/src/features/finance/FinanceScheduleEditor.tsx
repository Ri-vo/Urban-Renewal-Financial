import { useDraftSnapshot, type DraftProps } from './editor-drafts';
import { GroupedNumberInput, numericValid } from './GroupedNumberInput';
import { useEffect, useRef, useState } from 'react';
import { z } from 'zod';
import type { ProjectReview, ReviewRequest, Session } from '../../contracts';
import { financeCostAssumptionSchema, type FinanceCostAllocationMethod, type FinanceCostAssumption } from '../../contracts';
import { displayEok, exactWon } from './money-format';
import {
  classificationLabels,
  formatBenchmarkWarning,
  type BenchmarkRecommendation,
} from './construction-benchmark-contract';
import { RegulationTooltip } from '../screening/RegulationTooltip';

const month = z.string().regex(/^(?!0000)\d{4}-(0[1-9]|1[0-2])$/);
const paymentKinds = ['deposit', 'installment', 'balance'] as const;
const paymentLabels = { deposit: '계약금', installment: '중도금', balance: '잔금' };
const milestones = [
  ['construction_start', '착공 월'], ['construction_end', '공사 완료 월'], ['sale_start', '일반분양 시작 월'],
] as const;
const projectSchedule = z.strictObject({
  construction_start: month.nullable(), construction_end: month.nullable(), sale_start: month.nullable(),
  payments: z.array(z.strictObject({
    kind: z.enum(paymentKinds), month: month.nullable(), bps: z.int().min(1).max(10000).nullable(),
  })).nullable(),
});
type ProjectSchedule = z.infer<typeof projectSchedule>;
type PaymentDraft = { kind: typeof paymentKinds[number]; month: string; bps: string };
const evidence = z.looseObject({ value: z.int().nonnegative().nullable(), status: z.string(), unit: z.literal('KRW'), as_of: z.string(), note: z.string().optional() });
const weights = z.array(z.string().nullable());
export const flowFields = [
  ['fees_paid', '금융 수수료'],
  ['interest_paid', '지급 이자'],
] as const;
export function flowFieldsFor(mode: 'opening_balance_rate' | 'explicit_schedule') {
  return mode === 'explicit_schedule' ? flowFields : ([['fees_paid', '금융 수수료']] as const);
}
const flow = z.looseObject({ month, fees_paid: evidence, interest_paid: evidence.nullable() });
const schema = z.looseObject({
  scenario: z.looseObject({ periods: z.array(month), receipt_weights: weights, payment_weights: weights }),
  finance: z.looseObject({ opening_cash: evidence,
    loan: z.looseObject({ interest_mode: z.enum(['opening_balance_rate', 'explicit_schedule']) }),
    schedule: z.array(flow), cost_assumption: financeCostAssumptionSchema.optional() }),
  semantic_scope: z.looseObject({ cost_finance: z.record(z.string(), z.looseObject({ periods: z.array(month) })) }),
  project_schedule: projectSchedule.optional(),
});
type Context = z.infer<typeof schema>;
export type SchedulePaymentPatternMeta = {
  pattern: ConstructionPaymentPattern;
  classification: 'simulation_assumption';
  constructionStart: string;
  constructionEnd: string;
  totalBps: number;
};
export type ScheduleDraft = {
  months: string[];
  values: Record<string, string>;
  payments?: PaymentDraft[];
  interestMode?: 'opening_balance_rate' | 'explicit_schedule';
  costMode?: FinanceCostAssumption['mode'];
  allocationMethod?: FinanceCostAllocationMethod;
  paymentPattern?: SchedulePaymentPatternMeta;
};
function allocationRows(c: Context) {
  return [
    { key: 'receipt', label: '월별 수납 배분', weights: c.scenario.receipt_weights },
    { key: 'payment', label: '직접공사비 지급', weights: c.scenario.payment_weights },
  ];
}
export function scheduleContext(request: ReviewRequest) {
  // Normalize absent collections for the form only; no values are written until confirmed.
  const candidate = structuredClone(request) as any;
  candidate.scenario.periods ??= [];
  candidate.scenario.receipt_weights ??= candidate.scenario.periods.map(() => null);
  candidate.scenario.payment_weights ??= candidate.scenario.periods.map(() => null);
  candidate.finance.schedule ??= [];
  candidate.semantic_scope ??= { cost_finance: {} };
  const parsed = schema.safeParse(candidate);
  if (!parsed.success) return null;
  const c = parsed.data;
  return (c.finance.cost_assumption?.mode !== 'monthly' && c.finance.cost_assumption !== undefined ||
    !c.finance.schedule.length || c.finance.schedule.map(r => r.month).join() === c.scenario.periods.join()) &&
    allocationRows(c).every(r => r.weights.length === c.scenario.periods.length) ? c : null;
}
function known(e: z.infer<typeof evidence> | null | undefined) { return !e || e.status === 'unknown' || e.value === null ? '' : String(e.value); }
export function scheduleDraft(c: Context): ScheduleDraft {
  const values: Record<string, string> = {
    opening_cash: known(c.finance.opening_cash),
  };
  for (const row of c.finance.schedule) for (const [field] of flowFieldsFor(c.finance.loan.interest_mode)) values[`${row.month}.${field}`] = known(row[field]);
  const costAssumption = c.finance.cost_assumption;
  if (costAssumption?.mode === 'total') {
    values.cost_total = known(costAssumption.total);
    values.cost_total_source = costAssumption.total?.note ?? '';
    for (const [m, weight] of Object.entries(costAssumption.allocation_weights ?? {})) values[`finance_allocation.${m}`] = weight;
  } else if (costAssumption?.mode === 'range') {
    values.cost_lower = known(costAssumption.lower);
    values.cost_upper = known(costAssumption.upper);
    values.cost_lower_source = costAssumption.lower?.note ?? '';
    values.cost_upper_source = costAssumption.upper?.note ?? '';
  }
  for (const row of allocationRows(c)) c.scenario.periods.forEach((m, i) => { values[`${row.key}.${m}`] = row.weights[i] ?? ''; });
  for (const [key] of milestones) values[key] = c.project_schedule?.[key] ?? '';
  const payments = c.project_schedule?.payments?.map(payment => ({
    kind: payment.kind, month: payment.month ?? '', bps: String(payment.bps ?? ''),
  }));
  const pa = (c as {
    construction_benchmark?: {
      payment_assumption?: {
        classification?: string; pattern?: string; construction_start?: string; construction_end?: string; total_bps?: number;
      };
    };
  }).construction_benchmark?.payment_assumption;
  const paymentPattern: SchedulePaymentPatternMeta | undefined =
    pa && pa.classification === 'simulation_assumption' &&
    (pa.pattern === 'uniform' || pa.pattern === 'mid_concentrated') &&
    typeof pa.construction_start === 'string' && typeof pa.construction_end === 'string' &&
    c.project_schedule?.construction_start === pa.construction_start &&
    c.project_schedule?.construction_end === pa.construction_end &&
    matchesStandardPaymentPattern(c.scenario.periods, c.scenario.payment_weights, pa.construction_start, pa.construction_end, pa.pattern)
      ? {
          pattern: pa.pattern,
          classification: 'simulation_assumption',
          constructionStart: pa.construction_start,
          constructionEnd: pa.construction_end,
          totalBps: pa.total_bps ?? 10000,
        }
      : undefined;
  return {
    months: [...c.scenario.periods],
    values,
    payments,
    interestMode: c.finance.loan.interest_mode,
    costMode: costAssumption?.mode,
    allocationMethod: costAssumption?.mode === 'total' ? costAssumption.allocation_method : undefined,
    paymentPattern,
  };
}
// Explicit user action only: never infer zero for an existing or unknown month.
export function fillNewMonthBlanks(context: Context, draft: ScheduleDraft, target: string) {
  if (context.scenario.periods.includes(target) || !draft.months.includes(target)) throw Error('새로 추가한 월만 일괄 입력할 수 있습니다.');
  const values = { ...draft.values }; let count = 0;
  const activeMode = draft.interestMode ?? context.finance.loan.interest_mode;
  const keys = [...flowFieldsFor(activeMode).map(([field]) => `${target}.${field}`), ...allocationRows(context).map(row => `${row.key}.${target}`)];
  for (const key of keys) if (values[key] === undefined || values[key] === '') { values[key] = '0'; count++; }
  return { draft: { ...draft, values }, count };
}
export function periodRange(start: string, end: string): string[] {
  if (!month.safeParse(start).success || !month.safeParse(end).success || start > end) throw Error('시작 월과 종료 월을 순서대로 입력하세요.');
  const [y, m] = start.split('-').map(Number); const [ey, em] = end.split('-').map(Number);
  const count = (ey - y) * 12 + em - m + 1;
  // Rendering guard only. The underlying model contract is unchanged.
  if (count > 120) throw Error('이 편집 화면은 최대 120개월을 지원합니다.');
  return Array.from({ length: count }, (_, i) => { const n = y * 12 + m - 1 + i; return `${String(Math.floor(n / 12)).padStart(4, '0')}-${String(n % 12 + 1).padStart(2, '0')}`; });
}
function optionalWon(raw: string | undefined, label: string): number | null {
  if (!raw || !raw.trim()) return null;
  if (!/^\d+$/.test(raw) || !Number.isSafeInteger(Number(raw))) throw Error(`${label}: 0 이상의 정수 금액을 원 단위로 입력하세요.`);
  return Number(raw);
}
function assumedOrUnknown(original: z.infer<typeof evidence>, value: number | null) {
  if (value === null) {
    if (original.status === 'unknown' && original.value === null) return original;
    const { source_ref: _source, ...rest } = original;
    return { ...rest, value: null, status: 'unknown', as_of: new Date().toISOString().slice(0, 10), note: '미입력 금융 항목(빈칸을 0으로 간주하지 않음).' };
  }
  if (original.status !== 'unknown' && original.value === value) return original;
  const { source_ref: _source, ...rest } = original;
  return { ...rest, value, status: 'assumed', as_of: new Date().toISOString().slice(0, 10), note: '사용자가 직접 입력한 미검증 금융 가정. 실제 금융약정 또는 확인된 자료가 아닙니다.' };
}
export function scheduleTerms({ values, months, payments }: ScheduleDraft): ProjectSchedule | undefined {
  const terms: ProjectSchedule = { construction_start: null, construction_end: null, sale_start: null, payments: null };
  for (const [key, label] of milestones) {
    if (!values[key]) continue;
    if (!months.includes(values[key])) throw Error(`${label}이 계산 기간 밖에 있습니다.`);
    terms[key] = values[key];
  }
  if (terms.construction_start && terms.construction_end && terms.construction_start > terms.construction_end)
    throw Error('착공 월과 공사 완료 월을 순서대로 입력하세요.');
  if (payments) {
    terms.payments = payments.map(payment => {
      if (payment.month && (!months.includes(payment.month) || (terms.sale_start && payment.month < terms.sale_start)))
        throw Error('납부 월은 분양 시작 월부터 계산 종료 월 사이여야 합니다.');
      const bps = payment.bps === '' ? null : Number(payment.bps);
      if (bps !== null && (!/^\d+$/.test(payment.bps) || bps < 1 || bps > 10000))
        throw Error('납부 비율을 1~10,000 bps 정수로 입력하세요.');
      return { kind: payment.kind, month: payment.month || null, bps };
    });
    if (terms.payments.reduce((sum, row) => sum + (row.bps ?? 0), 0) > 10000)
      throw Error('납부 비율의 합은 10,000 bps를 넘을 수 없습니다.');
    const seen = new Set<string>();
    let previousMonth = '';
    let previousKind = -1;
    for (const row of terms.payments) {
      const kind = paymentKinds.indexOf(row.kind);
      if (kind < previousKind || (row.month && row.month < previousMonth))
        throw Error('계약금, 중도금, 잔금을 납부 월 순서대로 입력하세요.');
      previousKind = kind;
      if (!row.month) continue;
      previousMonth = row.month;
      const key = `${row.month}:${row.kind}`;
      if (seen.has(key)) throw Error('같은 달의 같은 납부 항목을 한 줄로 합쳐 주세요.');
      seen.add(key);
    }
  }
  return payments || milestones.some(([key]) => terms[key]) ? terms : undefined;
}
export function applySchedule(request: ReviewRequest, draft: ScheduleDraft, confirmed: boolean): ReviewRequest {
  const c = scheduleContext(request);
  if (!c) throw Error('현재 입력 형식은 일정 편집을 지원하지 않습니다.');
  if (!confirmed) throw Error('분류·비용 포함범위 확인이 필요합니다.');
  const costMode = draft.costMode ?? c.finance.cost_assumption?.mode ?? 'monthly';
  if ((!draft.months.length && costMode === 'monthly') ||
      (draft.months.length && periodRange(draft.months[0], draft.months.at(-1)!).join() !== draft.months.join())) {
    throw Error('계산 월이 연속되어야 합니다.');
  }
  const terms = scheduleTerms(draft);
  const v = draft.values;
  const result = structuredClone(c);
  result.scenario.periods = [...draft.months];
  for (const row of allocationRows(c)) {
    const parts = draft.months.map(m => (v[`${row.key}.${m}`] ?? '').trim());
    if (parts.every(p => !p)) {
      const emptyWeights = draft.months.map(() => null);
      if (row.key === 'receipt') result.scenario.receipt_weights = emptyWeights;
      else result.scenario.payment_weights = emptyWeights;
      continue;
    }
    if (parts.some(p => !p || !/^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(p))) throw Error(`${row.label}: 월별 배분 비중을 0~1, 소수점 6자리 이내로 입력하세요.`);
    const units = parts.map(p => { const [whole, fraction = ''] = p.split('.'); return BigInt(whole) * 1000000n + BigInt(fraction.padEnd(6, '0')); });
    if (units.reduce((a,b) => a+b, 0n) !== 1000000n) throw Error(`${row.label}: 월별 배분 비중의 합은 1이어야 합니다.`);
    const w = parts as string[];
    if (row.key === 'receipt' && terms?.payments == null && terms?.sale_start &&
        w.some((part, index) => Number(part) > 0 && draft.months[index] < terms.sale_start!))
      throw Error('일반분양 시작보다 앞선 월별 수납 배분을 조정하세요.');
    if (row.key === 'receipt') result.scenario.receipt_weights = w;
    else result.scenario.payment_weights = w;
  }
  const prevOpening = c.finance.opening_cash;
  const keepZeroOpening = draft.months[0] === c.scenario.periods[0] &&
    prevOpening.status === 'assumed' && prevOpening.value === 0 && Boolean(prevOpening.note);
  result.finance.opening_cash = keepZeroOpening
    ? prevOpening
    : {
        value: 0,
        status: 'assumed',
        unit: 'KRW',
        as_of: new Date().toISOString().slice(0, 10),
        note: '사업단위 시뮬레이션 가정(기초 현금 0원 · 실제 계좌 잔액 아님).',
      };
  result.scenario.opening_cash_krw = 0;
  result.finance.opening_balance_date = draft.months.length ? `${draft.months[0]}-01` : null;
  const nextMode = draft.interestMode ?? c.finance.loan.interest_mode;
  if (nextMode === 'opening_balance_rate' && c.finance.loan.interest_mode !== 'opening_balance_rate') {
    throw Error('월초 잔액 기준 이자 방식은 더 이상 선택할 수 없습니다. 월별 명시 가정을 사용하세요.');
  }
  result.finance.loan.interest_mode = nextMode;
  function costEvidence(key: string, label: string, previous: { value: number; note: string; as_of: string } | null | undefined) {
    const value = optionalWon(v[key], label);
    const enteredSource = v[`${key}_source`]?.trim();
    const source = key === 'cost_total' && previous && previous.value !== value &&
      enteredSource === previous.note && previous.note.startsWith(`자동 예상 금융비용 ${previous.value}원 · `)
      ? '사용자 입력 금융비용' : enteredSource;
    if (value === null || !source) throw Error('금융비용 금액과 가정 출처를 입력하세요.');
    return { value, status: 'assumed' as const, unit: 'KRW' as const, note: source,
      as_of: previous?.value === value && previous.note === source ? previous.as_of : new Date().toISOString().slice(0, 10) };
  }
  const previous = c.finance.cost_assumption;
  if (costMode === 'total') {
    const allocMethod = draft.months.length
      ? (draft.allocationMethod ?? (previous?.mode === 'total' ? previous.allocation_method : undefined))
      : undefined;
    const manualWeights = allocMethod === 'manual'
      ? Object.fromEntries(draft.months.map(m => [m, (v[`finance_allocation.${m}`] ?? '').trim()]))
      : undefined;
    if (manualWeights) {
      const parts = Object.values(manualWeights);
      if (parts.some(p => !/^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(p)) ||
          parts.reduce((sum, p) => sum + Math.round(Number(p) * 1000000), 0) !== 1000000)
        throw Error('금융비용 월별 배분 비중의 합은 100%여야 합니다.');
    }
    result.finance.cost_assumption = {
      mode: costMode,
      total: costEvidence('cost_total', '금융비용 총액', previous?.mode === 'total' ? previous.total : null),
      ...(allocMethod ? { allocation_method: allocMethod } : {}),
      ...(manualWeights ? { allocation_weights: manualWeights } : {}),
    };
  } else if (costMode === 'range') {
    const lower = costEvidence('cost_lower', '금융비용 하한', previous?.mode === 'range' ? previous.lower : null);
    const upper = costEvidence('cost_upper', '금융비용 상한', previous?.mode === 'range' ? previous.upper : null);
    if (lower.value > upper.value) throw Error('금융비용 상한은 하한 이상이어야 합니다.');
    result.finance.cost_assumption = { mode: costMode, lower, upper };
  } else if (draft.costMode !== undefined || c.finance.cost_assumption !== undefined) {
    result.finance.cost_assumption = { mode: costMode };
  }
  const modeFields = flowFieldsFor(nextMode);
  const unknownBase = { value: null, status: 'unknown', unit: 'KRW', as_of: new Date().toISOString().slice(0,10) };
  if (costMode === 'monthly') result.finance.schedule = draft.months.map(m => {
    const original = c.finance.schedule.find(r => r.month === m);
    const row = { month: m, interest_paid: nextMode === 'opening_balance_rate' ? null : (original?.interest_paid ?? unknownBase), fees_paid: original?.fees_paid ?? unknownBase } as Context['finance']['schedule'][number];
    for (const [field, label] of modeFields) {
      const value = optionalWon(v[`${m}.${field}`], `${m} ${label}`);
      const baseEv = (original?.[field] ?? unknownBase) as z.infer<typeof evidence>;
      row[field] = assumedOrUnknown(baseEv, value);
    }
    return row;
  });
  for (const scope of Object.values(result.semantic_scope.cost_finance)) scope.periods = [...draft.months];
  const { project_schedule: _previous, construction_benchmark: prevBenchmark, ...rest } = request;
  const hasSavedPayments = result.scenario.payment_weights.some(w => w !== null);
  const pa = draft.paymentPattern;
  const patternValid = Boolean(
    hasSavedPayments &&
    pa &&
    pa.classification === 'simulation_assumption' &&
    terms?.construction_start === pa.constructionStart &&
    terms?.construction_end === pa.constructionEnd &&
    matchesStandardPaymentPattern(
      draft.months,
      result.scenario.payment_weights,
      pa.constructionStart,
      pa.constructionEnd,
      pa.pattern,
    ),
  );
  const { payment_assumption: _oldPa, ...keptBenchFields } = (prevBenchmark && typeof prevBenchmark === 'object' ? prevBenchmark : {}) as Record<string, any>;
  const nextBenchmark = patternValid
    ? {
        benchmark_version: keptBenchFields.benchmark_version ?? 'simulation-assumption-v1',
        ...keptBenchFields,
        payment_assumption: {
          classification: 'simulation_assumption',
          pattern: pa!.pattern,
          construction_start: pa!.constructionStart,
          construction_end: pa!.constructionEnd,
          total_bps: 10000,
        },
      }
    : (Object.keys(keptBenchFields).length > 0 ? keptBenchFields : undefined);
  const scenario = { ...request.scenario, ...result.scenario };
  // Empty arrays are the editor's representation of an unset horizon. The
  // C1 contract represents an unset horizon and its weights with null.
  const scenarioWithHorizon = draft.months.length ? scenario : {
    ...scenario, periods: null, receipt_weights: null, payment_weights: null,
  };
  return { ...rest, scenario: scenarioWithHorizon, finance: result.finance,
    ...(request.semantic_scope ? { semantic_scope: result.semantic_scope } : {}),
    ...(nextBenchmark ? { construction_benchmark: nextBenchmark as ReviewRequest['construction_benchmark'] } : {}),
    ...(terms ? { project_schedule: terms } : {}) };
}
export function addMonthsToYearMonth(ym: string, delta: number): string {
  const [y, m] = ym.split('-').map(Number);
  const total = y * 12 + (m - 1) + delta;
  return `${String(Math.floor(total / 12)).padStart(4, '0')}-${String(total % 12 + 1).padStart(2, '0')}`;
}
export type ConstructionPaymentPattern = 'uniform' | 'mid_concentrated';

/** Allocate exactly 10,000 bps by largest remainder, preserving zero outside the active interval. */
export function allocateBps(raw: number[]): number[] {
  const total = raw.reduce((a, b) => a + b, 0);
  if (!Number.isFinite(total) || total <= 0 || raw.some(v => !Number.isFinite(v) || v < 0)) throw Error('배분 조건을 확인하세요.');
  const exact = raw.map(v => v / total * 10000);
  const result = exact.map(Math.floor);
  const order = exact.map((v, i) => ({ i, remainder: v - result[i] })).sort((a, b) => b.remainder - a.remainder || a.i - b.i);
  const remaining = 10000 - result.reduce((a, b) => a + b, 0);
  for (let i = 0; i < remaining; i++) result[order[i].i]++;
  return result;
}

export function betaPaymentWeights(periods: string[], start: string, end: string, peak: number, concentration: number): string[] {
  const active = periodRange(start, end);
  if (!active.every(m => periods.includes(m))) throw Error('공사기간 전체가 사업기간에 포함되어야 합니다.');
  if (!Number.isFinite(peak) || peak < 0 || peak > 1 || !Number.isFinite(concentration) || concentration < 0 || concentration > 12) throw Error('지급 집중 조건을 확인하세요.');
  // Midpoint discretization of Beta(1 + peak*k, 1 + (1-peak)*k).
  const bps = allocateBps(active.map((_, i) => {
    const x = (i + 0.5) / active.length;
    return x ** (peak * concentration) * (1 - x) ** ((1 - peak) * concentration);
  }));
  return periods.map(m => String((bps[active.indexOf(m)] ?? 0) / 10000));
}

export function automaticSalePayments(periods: string[], sale: string, balance: string, depositPct: number, installmentPct: number, balancePct: number, count: number): PaymentDraft[] {
  const span = periodRange(sale, balance);
  if (!span.every(m => periods.includes(m))) throw Error('분양 시작월부터 잔금월까지 사업기간에 포함되어야 합니다.');
  const shares = [depositPct, installmentPct, balancePct].map(v => v * 100);
  if (shares.some(v => !Number.isSafeInteger(v) || v < 1) || shares.reduce((a, b) => a + b, 0) !== 10000) throw Error('계약금·중도금·잔금 비율은 양수이며 합계 100%여야 합니다.');
  if (!Number.isInteger(count) || count < 1 || count > span.length - 2 || count > shares[1]) throw Error('중도금 횟수에 필요한 서로 다른 납부월을 확보하세요.');
  const installments = Array.from({ length: count }, (_, i) => Math.floor(shares[1] / count) + (i < shares[1] % count ? 1 : 0));
  return [
    { kind: 'deposit', month: sale, bps: String(shares[0]) },
    ...installments.map((bps, i): PaymentDraft => ({ kind: 'installment', month: span[Math.floor((i + 1) * (span.length - 1) / (count + 1))], bps: String(bps) })),
    { kind: 'balance', month: balance, bps: String(shares[2]) },
  ];
}
export function buildStandardConstructionPaymentWeights(
  periods: string[],
  constructionStart: string,
  constructionEnd: string,
  pattern: ConstructionPaymentPattern,
): { weights: string[]; bps: number[]; totalBps: number } {
  if (!month.safeParse(constructionStart).success || !month.safeParse(constructionEnd).success || constructionStart > constructionEnd) {
    throw Error('시뮬레이션 지급 패턴을 생성하려면 착공 월과 공사 완료 월을 순서대로 입력하세요.');
  }
  const activeIndices: number[] = [];
  for (let i = 0; i < periods.length; i++) {
    if (periods[i] >= constructionStart && periods[i] <= constructionEnd) activeIndices.push(i);
  }
  const k = activeIndices.length;
  if (k === 0) throw Error('착공 월과 공사 완료 월이 계산 기간과 겹치지 않습니다.');
  const expectedStart = addMonthsToYearMonth(constructionStart, 0);
  const [sy, sm] = expectedStart.split('-').map(Number);
  const [ey, em] = constructionEnd.split('-').map(Number);
  if (k !== (ey - sy) * 12 + em - sm + 1) {
    throw Error('착공 월~공사 완료 월 전체가 계산 기간에 포함되어야 합니다.');
  }
  const activeBps = Array<number>(k).fill(0);
  if (pattern === 'uniform') {
    const base = Math.floor(10000 / k);
    const rem = 10000 - base * k;
    const offset = Math.floor((k - rem) / 2);
    for (let j = 0; j < k; j++) {
      activeBps[j] = base + (j >= offset && j < offset + rem ? 1 : 0);
    }
  } else if (k === 1) {
    activeBps[0] = 10000;
  } else if (k === 2) {
    activeBps[0] = 5000;
    activeBps[1] = 5000;
  } else {
    const center = (k - 1) / 2;
    const half = (k + 1) / 2;
    const raw = Array.from({ length: k }, (_, j) => {
      const normalized = (j - center) / half;
      return 0.25 + 0.75 * Math.cos(normalized * (Math.PI / 2)) ** 2;
    });
    const sumRaw = raw.reduce((acc, v) => acc + v, 0);
    const exact = raw.map(v => (10000 * v) / sumRaw);
    const floors = exact.map(v => Math.floor(v));
    let rem = 10000 - floors.reduce((acc, v) => acc + v, 0);
    const order = Array.from({ length: k }, (_, j) => j).sort((a, b) => {
      const fracDiff = (exact[b] - floors[b]) - (exact[a] - floors[a]);
      if (Math.abs(fracDiff) > 1e-12) return fracDiff;
      const distDiff = Math.abs(a - center) - Math.abs(b - center);
      if (Math.abs(distDiff) > 1e-12) return distDiff;
      return a - b;
    });
    for (let idx = 0; idx < k; idx++) activeBps[idx] = floors[idx];
    for (let idx = 0; idx < rem; idx++) activeBps[order[idx]] += 1;
  }
  const bps = Array<number>(periods.length).fill(0);
  activeIndices.forEach((periodIdx, j) => { bps[periodIdx] = activeBps[j]; });
  const weights = bps.map(val => `${Math.floor(val / 10000)}.${String(val % 10000).padStart(4, '0')}`);
  const totalBps = bps.reduce((acc, val) => acc + val, 0);
  return { weights, bps, totalBps };
}
export function matchesStandardPaymentPattern(
  periods: string[],
  weights: Array<string | number | null | undefined>,
  constructionStart: string | null | undefined,
  constructionEnd: string | null | undefined,
  pattern: ConstructionPaymentPattern,
): boolean {
  if (!constructionStart || !constructionEnd || periods.length === 0 || weights.length !== periods.length) {
    return false;
  }
  try {
    const expectedBps = buildStandardConstructionPaymentWeights(periods, constructionStart, constructionEnd, pattern).bps;
    return weights.every((raw, idx) => {
      if (raw === null || raw === undefined) return false;
      const str = String(raw).trim();
      if (!/^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(str)) return false;
      const [whole, fraction = ''] = str.split('.');
      const micro = BigInt(whole) * 1000000n + BigInt(fraction.padEnd(6, '0'));
      return micro === BigInt(expectedBps[idx]) * 100n;
    });
  } catch {
    return false;
  }
}
export function hasExistingPaymentWeights(context: Context, draft: ScheduleDraft): boolean {
  const fromDraft = draft.months.some(m => {
    const raw = (draft.values[`payment.${m}`] ?? '').trim();
    return raw !== '' && Number(raw) > 0;
  });
  const fromContext = context.scenario.payment_weights.some(w => w !== null && w !== '' && Number(w) > 0);
  return fromDraft || fromContext;
}
export function applyStandardConstructionPaymentPattern(
  context: Context,
  draft: ScheduleDraft,
  pattern: ConstructionPaymentPattern,
  { approved, allowOverwrite = false }: { approved: boolean; allowOverwrite?: boolean },
): ScheduleDraft {
  if (!approved) throw Error('시뮬레이션 지급 패턴을 적용하려면 명시적 사용자 승인이 필요합니다.');
  if (hasExistingPaymentWeights(context, draft) && !allowOverwrite) {
    throw Error('이미 입력되거나 검증된 공사비 지급 비중이 있습니다. 덮어쓰기 허용 없이 대체할 수 없습니다.');
  }
  const cs = draft.values.construction_start ?? '';
  const ce = draft.values.construction_end ?? '';
  const { weights, totalBps } = buildStandardConstructionPaymentWeights(draft.months, cs, ce, pattern);
  if (totalBps !== 10000) throw Error('지급 비중 합계가 10,000 bps와 일치하지 않습니다.');
  const values = { ...draft.values };
  draft.months.forEach((m, i) => { values[`payment.${m}`] = weights[i]; });
  return {
    ...draft,
    values,
    paymentPattern: {
      pattern,
      classification: 'simulation_assumption',
      constructionStart: cs,
      constructionEnd: ce,
      totalBps: 10000,
    },
  };
}
export function retainedDurations(project: ProjectReview | undefined) {
  return (project?.external_evidence?.contracts ?? []).flatMap(contract => {
    const row = contract.observation;
    if (row.is_latest_valid === false || row.classification === 'termination') return [];
    const start = typeof row.contract_start_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(row.contract_start_date)
      ? row.contract_start_date.slice(0, 7) : null;
    const end = typeof row.contract_end_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(row.contract_end_date)
      ? row.contract_end_date.slice(0, 7) : null;
    const months = typeof row.construction_duration_months === 'number' && Number.isInteger(row.construction_duration_months) && row.construction_duration_months > 0
      ? row.construction_duration_months : null;
    if (!start && !end && months === null) return [];
    return [{
      id: `${contract.edition}:${contract.record_id}`,
      issuer: contract.issuer ?? '제출자 미확인',
      projectName: contract.project_name ?? '사업명 미확인',
      relationship: contract.relationship ?? '참조 관측',
      startMonth: start,
      endMonth: end,
      durationMonths: months,
    }];
  });
}
export function FinanceScheduleEditor({ savedDraft, onDraftState, session, busy, applyBlocked = false, draftKey, onEdit, onDirtyChange, project, benchmark, onOpenCashflow, onOpenProfitFinanceCost, view = 'all', selectedMonth = null, onSelectMonth, onDraftPreview }: DraftProps<'schedule'> & {
  session: Session; busy: boolean; applyBlocked?: boolean; draftKey?: string; onEdit: (r: ReviewRequest) => void | Promise<void>; onDirtyChange?: (dirty: boolean) => void; project?: ProjectReview;
  benchmark?: BenchmarkRecommendation | null;
  view?: 'all' | 'profit' | 'cashflow'; onOpenCashflow?: () => void; onOpenProfitFinanceCost?: () => void;
  selectedMonth?: string | null;
  onSelectMonth?: (month: string | null) => void;
  onDraftPreview?: (draft: ScheduleDraft | null) => void;
  onApplyDurationBenchmark?: (params: {
    construction_start: string; duration_source: 'p50' | 'p75' | 'recent_p50' | 'recent_p75';
  }) => void;
}) {
  const context = scheduleContext(session.view.request);
  return <div id={view === 'profit' ? 'finance-cost-editor' : 'finance-schedule-editor'} className="pf-schedule-editor">
    {context ? <ScheduleForm savedDraft={savedDraft} onDraftState={onDraftState} key={draftKey ?? `${session.session_id}:${session.event_version}`} context={context} request={session.view.request} busy={busy} applyBlocked={applyBlocked} onEdit={onEdit} onDirtyChange={onDirtyChange} project={project} benchmark={benchmark} view={view} onOpenCashflow={onOpenCashflow} onOpenProfitFinanceCost={onOpenProfitFinanceCost} selectedMonth={selectedMonth} onSelectMonth={onSelectMonth} onDraftPreview={onDraftPreview} /> :
      <p>현재 입력 형식은 이 편집 화면에서 지원하지 않습니다. 기존 입력과 미확인 값을 그대로 유지합니다.</p>}
  </div>;
}
function ScheduleForm({ savedDraft, onDraftState, context, request, busy, applyBlocked, onEdit, onDirtyChange, project, benchmark, view, onOpenCashflow, onOpenProfitFinanceCost, selectedMonth = null, onSelectMonth, onDraftPreview }: DraftProps<'schedule'> & {
  context: Context; request: ReviewRequest; busy: boolean; applyBlocked: boolean; onEdit: (r: ReviewRequest) => void | Promise<void>; onDirtyChange?: (dirty: boolean) => void; project?: ProjectReview;
  benchmark?: BenchmarkRecommendation | null;
  view: 'all' | 'profit' | 'cashflow'; onOpenCashflow?: () => void; onOpenProfitFinanceCost?: () => void;
  selectedMonth?: string | null;
  onSelectMonth?: (month: string | null) => void;
  onDraftPreview?: (draft: ScheduleDraft | null) => void;
  onApplyDurationBenchmark?: (params: {
    construction_start: string; duration_source: 'p50' | 'p75' | 'recent_p50' | 'recent_p75';
  }) => void;
}) {
  const [appliedDraft] = useState(() => scheduleDraft(context));
  const sourceDraft = savedDraft?.initialDraft ?? appliedDraft;
  const [initialDraft] = useState(() => {
    const initial = sourceDraft;
    if (view === 'profit') return initial;
    const values = { ...initial.values };
    const first = initial.months[0] ?? '';
    const last = initial.months.at(-1) ?? '';
    if (month.safeParse(last).success && !values.sale_start &&
        !initial.payments?.some(p => p.month && p.month < last)) values.sale_start = last;
    const constructionStart = values.construction_start ?? '';
    const constructionEnd = values.construction_end ?? '';
    if (first && !initial.paymentPattern && initial.months.every(m => !values[`payment.${m}`]) &&
        initial.months.includes(constructionStart) && initial.months.includes(constructionEnd) &&
        constructionStart <= constructionEnd) {
      const weights = betaPaymentWeights(initial.months, constructionStart, constructionEnd, 0.5, 4);
      initial.months.forEach((m, i) => { values[`payment.${m}`] = weights[i]; });
    }
    return { ...initial, values, allocationMethod: initial.costMode === 'total'
      ? initial.allocationMethod ?? 'cumulative_deficit' : initial.allocationMethod };
  });
  const [draft, setDraft] = useState<ScheduleDraft>(savedDraft?.draft ?? initialDraft);
  const [start, setStart] = useState(savedDraft?.start ?? draft.months[0] ?? ''); const [end, setEnd] = useState(savedDraft?.end ?? draft.months.at(-1) ?? '');
  const [error, setError] = useState(''); const [confirmed, setConfirmed] = useState(savedDraft?.confirmed ?? false);
  const [notice, setNotice] = useState('');
  const [betaMode, setBetaMode] = useState(savedDraft?.betaMode ?? (!sourceDraft.paymentPattern && !sourceDraft.months.some(m => (sourceDraft.values[`payment.${m}`] ?? '') !== '')));
  const [showAllocationTable, setShowAllocationTable] = useState(false);
  const [peak, setPeak] = useState(savedDraft?.peak ?? 50);
  const [concentration, setConcentration] = useState(savedDraft?.concentration ?? 4);
  const [saleShares, setSaleShares] = useState(savedDraft?.saleShares ?? ['10', '60', '30']);
  const [installmentCount, setInstallmentCount] = useState(savedDraft?.installmentCount ?? '6');
  const [balanceMonth, setBalanceMonth] = useState(savedDraft?.balanceMonth ?? '');
  const [separateHorizon, setSeparateHorizon] = useState(() => savedDraft?.separateHorizon ?? Boolean((initialDraft.months[0] || initialDraft.months.at(-1)) && (initialDraft.months[0] !== initialDraft.values.construction_start || initialDraft.months.at(-1) !== initialDraft.values.construction_end)));
  const restoredEnd = useRef(!!savedDraft);
  const restoredBeta = useRef(!!savedDraft);
  const previousEnd = useRef(end);
  useEffect(() => {
    if (restoredEnd.current) { restoredEnd.current = false; return; }
    const oldEnd = previousEnd.current;
    previousEnd.current = end;
    if (view === 'profit' || !month.safeParse(end).success) return;
    setDraft(d => {
      const current = d.values.sale_start ?? '';
      if (current && current !== oldEnd) return d;
      if (current === end || d.payments?.some(p => p.month && p.month < end)) return d;
      return { ...d, values: { ...d.values, sale_start: end } };
    });
  }, [end, view]);
  const allocationTableRef = useRef<HTMLDivElement>(null);
  const financeTableRef = useRef<HTMLDivElement>(null);

  const appliedDurationMeta = (request.construction_benchmark as { duration?: { adopted_months?: number; classification?: string; source_ref?: string } } | null | undefined)?.duration;
  const publishedSaleSchedule = project?.published_sale_schedule;
  const activeMode = draft.interestMode ?? context.finance.loan.interest_mode;
  const costMode = draft.costMode ?? (context.finance.schedule.length ? 'monthly' : 'unknown');
  const openingNeedsApply = view !== 'profit' && (context.finance.opening_cash.value !== 0 ||
    context.finance.opening_cash.status !== 'assumed' || context.scenario.opening_cash_krw !== 0);
  const defaultsNeedApply = view !== 'profit' && (
    initialDraft.allocationMethod !== appliedDraft.allocationMethod ||
    initialDraft.values.sale_start !== appliedDraft.values.sale_start ||
    initialDraft.months.some(m => initialDraft.values[`payment.${m}`] !== appliedDraft.values[`payment.${m}`])
  );
  const dirty = start !== (initialDraft.months[0] ?? '') || end !== (initialDraft.months.at(-1) ?? '') ||
    draft.costMode !== initialDraft.costMode ||
    draft.allocationMethod !== initialDraft.allocationMethod ||
    JSON.stringify(draft.paymentPattern) !== JSON.stringify(initialDraft.paymentPattern) ||
    activeMode !== (initialDraft.interestMode ?? context.finance.loan.interest_mode) ||
    draft.months.join() !== initialDraft.months.join() ||
    JSON.stringify(draft.payments) !== JSON.stringify(initialDraft.payments) ||
    Object.entries(draft.values).some(([key, value]) => {
      const rowMonth = /\.(\d{4}-\d{2})$/.exec(key)?.[1];
      return (!rowMonth || draft.months.includes(rowMonth)) && value !== (initialDraft.values[key] ?? '');
    });
  useDraftSnapshot({ initialDraft, draft, start, end, confirmed, betaMode, peak, concentration, saleShares,
    installmentCount, balanceMonth, separateHorizon }, dirty, onDraftState);
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);
  useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);
  useEffect(() => {
    if (view === 'cashflow') onDraftPreview?.(draft);
  }, [view, draft, onDraftPreview]);
  useEffect(() => () => { if (view === 'cashflow') onDraftPreview?.(null); }, [view, onDraftPreview]);
  useEffect(() => {
    if (!selectedMonth) return;
    for (const ref of [allocationTableRef, financeTableRef]) {
      const box = ref.current;
      const row = box?.querySelector<HTMLElement>(`tr[data-month-row="${selectedMonth}"]`);
      if (!box || !row) continue;
      const boxRect = box.getBoundingClientRect();
      const rowRect = row.getBoundingClientRect();
      if (rowRect.top < boxRect.top + 28 || rowRect.bottom > boxRect.bottom - 8) {
        box.scrollTop += rowRect.top - boxRect.top - 40;
      }
    }
  }, [selectedMonth, showAllocationTable]);
  const change = (key: string, value: string) => {
    if (key.startsWith('payment.')) setBetaMode(false);
    setDraft(d => ({
      ...d,
      values: { ...d.values, [key]: value },
      ...(key.startsWith('payment.') || key === 'construction_start' || key === 'construction_end'
        ? { paymentPattern: undefined } : {}),
    }));
    setError('');
  };
  const changePayment = (index: number, update: Partial<PaymentDraft>) => {
    setDraft(d => ({ ...d, payments: d.payments?.map((row, i) => i === index ? { ...row, ...update } : row) }));
    setError('');
  };
  const input = (key: string, label: string, type = 'number', step = '1', required = true) => type==='number' ? <GroupedNumberInput aria-label={label} decimals={step.includes('.')?step.split('.')[1].length:0} required={required} value={draft.values[key] ?? ''} onRawChange={value=>change(key,value)}/> : <input aria-label={label} type={type} required={required} value={draft.values[key] ?? ''} onChange={e=>change(key,e.target.value)}/>;
  const activeFlowFields = flowFieldsFor(activeMode);
  const setCostMode = (mode: FinanceCostAssumption['mode']) => {
    setDraft(d => ({ ...d, costMode: mode, ...(mode === 'monthly' ? { interestMode: 'explicit_schedule' as const, allocationMethod: undefined } : {}) }));
    setConfirmed(false); setError('');
  };
  const savedCostAssumption = context.finance.cost_assumption;
  const hasSavedTotalCost = savedCostAssumption?.mode === 'total' && savedCostAssumption.total !== null;
  const allocationChoice: 'cumulative_deficit' | 'uniform' | 'manual' =
    costMode === 'monthly'
      ? 'manual'
      : (draft.allocationMethod ?? 'cumulative_deficit');
  const changeAllocationChoice = (choice: 'cumulative_deficit' | 'uniform' | 'manual') => {
    if (choice === 'manual' && !hasSavedTotalCost) {
      setDraft(d => ({ ...d, costMode: 'monthly', interestMode: 'explicit_schedule', allocationMethod: undefined }));
    } else if (hasSavedTotalCost) {
      setDraft(d => ({ ...d, costMode: 'total', allocationMethod: choice }));
    } else {
      setDraft(d => ({ ...d, costMode: initialDraft.costMode, allocationMethod: choice }));
    }
    setError('');
  };
  const savedTotalAmount = savedCostAssumption?.mode === 'total' ? savedCostAssumption.total?.value ?? null : null;
  const totalCostSummary = savedCostAssumption?.mode === 'total' && savedTotalAmount != null
    ? `${displayEok(savedTotalAmount)}억원`
    : savedCostAssumption?.mode === 'range' && savedCostAssumption.lower && savedCostAssumption.upper
      ? `${displayEok(savedCostAssumption.lower.value)}~${displayEok(savedCostAssumption.upper.value)}억원 (범위)`
      : savedCostAssumption?.mode === 'excluded'
        ? '검토 제외'
        : costMode === 'monthly'
          ? '직접 입력'
          : '미확인';
  const automaticTotal = costMode === 'total' && (draft.values.cost_total_source ?? '').startsWith(`자동 예상 금융비용 ${Number(draft.values.cost_total)}원 · `);
  const automaticSelected = costMode === 'unknown' || automaticTotal;
  const appliedAutoNote = savedCostAssumption?.mode === 'total' && savedCostAssumption.total?.note.startsWith(`자동 예상 금융비용 ${savedTotalAmount}원 · `)
    ? savedCostAssumption.total.note : null;
  const appliedRate = appliedAutoNote?.match(/연 ([\d.]+)%/)?.[1];
  const changePattern = (pattern: string) => {
    if (pattern === 'beta') {
      if (!betaMode && draft.months.some(m => (draft.values[`payment.${m}`] ?? '') !== '') &&
          !window.confirm('기존 공사비 지급 비중을 베타분포 가정으로 대체할까요?')) return;
      setBetaMode(true); setShowAllocationTable(false); setError(''); return;
    }
    if (pattern !== 'uniform' && pattern !== 'mid_concentrated') { setBetaMode(false); setShowAllocationTable(true); setDraft(d => ({ ...d, paymentPattern: undefined })); return; }
    try {
      const existing = hasExistingPaymentWeights(context, draft);
      if (!window.confirm(existing ? '기존 지급 비중을 검토용 가정으로 대체할까요?' : '선택한 검토용 지급 가정을 월별 비중에 반영할까요?')) return;
      setDraft(applyStandardConstructionPaymentPattern(context, draft, pattern, { approved: true, allowOverwrite: existing }));
      setBetaMode(false); setShowAllocationTable(false);
      setError(''); setNotice('지급 비중 초안을 채웠습니다. 조건 적용 후 반영됩니다.');
    } catch (err) { setError(err instanceof Error ? err.message : '지급 조건을 확인하세요.'); }
  };
  const betaMonths = draft.months.join(',');
  const betaStart = draft.values.construction_start ?? '';
  const betaEnd = draft.values.construction_end ?? '';
  const betaReady = !!betaMonths && start === draft.months[0] && end === draft.months.at(-1) &&
    month.safeParse(betaStart).success && month.safeParse(betaEnd).success &&
    betaStart <= betaEnd && draft.months.includes(betaStart) && draft.months.includes(betaEnd);
  useEffect(() => {
    if (restoredBeta.current) { restoredBeta.current = false; return; }
    if (view === 'profit' || !betaMode || !betaReady) return;
    const months = betaMonths.split(',');
    const weights = betaPaymentWeights(months, betaStart, betaEnd, peak / 100, concentration);
    setDraft(d => {
      if (!d.paymentPattern && months.every((m, i) => d.values[`payment.${m}`] === weights[i])) return d;
      const values = { ...d.values };
      months.forEach((m, i) => { values[`payment.${m}`] = weights[i]; });
      return { ...d, values, paymentPattern: undefined };
    });
  }, [view, betaMode, betaReady, betaMonths, betaStart, betaEnd, peak, concentration]);
  const generateSale = () => {
    try {
      const payments = automaticSalePayments(draft.months, draft.values.sale_start ?? '', balanceMonth || end, Number(saleShares[0]), Number(saleShares[1]), Number(saleShares[2]), Number(installmentCount));
      if (!window.confirm('검토용 일반분양 납부 일정을 생성할까요? 기존 일반분양 납부 일정은 대체됩니다. 상가 배분은 유지됩니다.')) return;
      setDraft(d => ({ ...d, payments }));
      setError(''); setNotice('일반분양 납부 일정 초안을 생성했습니다. 상가 수납 배분은 별도로 확인하세요.');
    } catch (err) { setError(err instanceof Error ? err.message : '수납 조건을 확인하세요.'); }
  };
  const allocationTotal = (key: string) => {
    const raw = draft.months.map(m => draft.values[`${key}.${m}`] ?? '');
    if (raw.some(v => !/^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(v))) return '미완료';
    return (raw.reduce((sum, v) => sum + Math.round(Number(v) * 1000000), 0) / 10000).toFixed(4).replace(/\.?0+$/, '') + '%';
  };
  const percentInput = (key: string, label: string) => {
    const raw = draft.values[key] ?? '';
    const display = raw === '' ? '' : /^\d+(\.\d+)?$/.test(raw) ? String(Number((Number(raw)*100).toFixed(4))) : raw.replace(/^invalid:/, '');
    return <GroupedNumberInput aria-label={label} decimals={4} max={100} value={display} onRawChange={value => change(key, value === '' ? '' : numericValid(value, {decimals:4,max:100}) ? String(Number((Number(value)/100).toFixed(6))) : 'invalid:' + value)} />;
  };
  const changeHorizon = (nextStart: string, nextEnd: string) => {
    setStart(nextStart); setEnd(nextEnd); setError('');
    if (!nextStart && !nextEnd) { setDraft(d => ({ ...d, months: [], paymentPattern: undefined })); return; }
    if (!month.safeParse(nextStart).success || !month.safeParse(nextEnd).success || nextStart > nextEnd) return;
    try {
      const nextMonths = periodRange(nextStart, nextEnd);
      setDraft(d => ({ ...d, months: nextMonths,
        paymentPattern: d.months.join() === nextMonths.join() ? d.paymentPattern : undefined }));
    } catch (err) { setError(err instanceof Error ? err.message : '기간을 확인하세요.'); }
  };
  return <form noValidate onSubmit={async e => { e.preventDefault(); if (busy || applyBlocked) return; try {
    if (start !== (draft.months[0] ?? '') || end !== (draft.months.at(-1) ?? '')) throw Error('사업 시작 월과 종료 월을 확인하세요.');
    if (view === 'profit') {
      if (!confirmed) throw Error('분류·비용 포함범위 확인이 필요합니다.');
      const mode = costMode;
      const previous = context.finance.cost_assumption;
      const amount = (key: string, label: string, old?: {value:number;note:string;as_of:string} | null) => {
        const value = optionalWon(draft.values[key], label), enteredNote = draft.values[key + '_source']?.trim();
        const note = key === 'cost_total' && old && old.value !== value &&
          enteredNote === old.note && old.note.startsWith(`자동 예상 금융비용 ${old.value}원 · `)
          ? '사용자 입력 금융비용' : enteredNote;
        if (value === null || !note) throw Error('금융비용 금액과 가정 출처를 입력하세요.');
        return {value, note, unit:'KRW' as const, status:'assumed' as const, as_of:old?.value === value && old.note === note ? old.as_of : new Date().toISOString().slice(0,10)};
      };
      let assumption: FinanceCostAssumption;
      if (mode === 'total') assumption = {
        mode,
        total: amount('cost_total','금융비용 총액',previous?.mode === 'total' ? previous.total : null),
        ...(previous?.mode === 'total' && previous.allocation_method ? { allocation_method: previous.allocation_method } : {}),
        ...(previous?.mode === 'total' && previous.allocation_method === 'manual' ? { allocation_weights: previous.allocation_weights } : {}),
      };
      else if (mode === 'range') {
        const lower = amount('cost_lower','금융비용 하한',previous?.mode === 'range' ? previous.lower : null), upper = amount('cost_upper','금융비용 상한',previous?.mode === 'range' ? previous.upper : null);
        if (lower.value > upper.value) throw Error('금융비용 상한은 하한 이상이어야 합니다.');
        assumption = {mode,lower,upper};
      } else assumption = {mode};
      setError(''); await onEdit({...request,finance:{...request.finance,cost_assumption:assumption}});
      if (mode === 'monthly') onOpenCashflow?.();
      return;
    }
    if (betaMode && draft.months.length && !betaReady) throw Error('베타분포 배분에 필요한 공사기간을 확인하세요.');
    const edited = applySchedule(request, { ...draft, costMode: !draft.months.length && costMode === 'monthly' ? 'unknown' : costMode }, confirmed); setError(''); onEdit(edited);
  } catch (err) { setError(err instanceof Error ? err.message : '입력을 확인하세요.'); } }}>
    <fieldset disabled={busy} className="pf-schedule-fields">
      {view !== 'profit' && <><section className="pf-schedule-part">
      <div className="pf-period-field">
        <div className="pf-period-label"><strong>사업기간</strong><span>{start && end && start === draft.months[0] && end === draft.months.at(-1) && <span className="muted">{draft.months.length}개월 · </span>}<RegulationTooltip label="안내" description="검토용 일정입니다. 빈칸은 미확인으로 유지하며 기간 밖의 월은 적용 시 제외됩니다." footnote={null} /></span></div>
        <div className="pf-period-range">
          <input type="month" aria-label="사업 시작 월" value={start} onChange={e => {
            const value = e.target.value; changeHorizon(value, end);
            if (!separateHorizon) change('construction_start', value);
          }} />
          <span aria-hidden="true">~</span>
          <input type="month" aria-label="사업 종료 월" value={end} onChange={e => {
            const value = e.target.value; changeHorizon(start, value);
            if (!separateHorizon) change('construction_end', value);
          }} />
        </div>
      </div>
      {benchmark?.duration && (() => {
        const d = benchmark.duration;
        const median = d.base_months_p50 ?? d.base_months_rounded;
        const duration = d.base_months_rounded;
        const canFillEnd = d.classification === 'supported_benchmark' && duration != null && Number.isInteger(duration) && duration > 0 && duration <= 120 && month.safeParse(start).success && !end && !separateHorizon;
        const low = d.p25_months;
        const high = d.p75_months;
        const rangePosition = low != null && median != null && high != null && high > low && median >= low && median <= high
          ? (100 * (median - low)) / (high - low)
          : null;
        const sourceParts = [
          d.rule_id ? `규칙 ${d.rule_id}${d.cell_key ? ` (${d.cell_key})` : ''}` : null,
          d.p90_months != null ? `90% ${d.p90_months}개월` : null,
          d.recent_2020_2026_p50_months != null
            ? `최근(2020–2026, n=${d.recent_2020_2026_n ?? '—'}) P50 ${d.recent_2020_2026_p50_months}개월${d.recent_2020_2026_p75_months != null ? ` · P75 ${d.recent_2020_2026_p75_months}개월` : ''}`
            : null,
        ].filter(Boolean).join(' · ');
        return <section className="pf-duration-card pf-cost-reference" aria-label="참고 공사기간">
          <div className="pf-cost-reference-head">
            <strong>참고 공사기간</strong>
            <small>표본 {d.sample_n ?? '—'}건</small>
          </div>
          {d.classification !== 'supported_benchmark' && <p className="pf-cost-meta">{classificationLabels[d.classification]}</p>}
          {d.classification === 'direct_contract_evidence' && <p>검증된 직접 도급계약 약정 공사기간이 존재하므로 벤치마크보다 우선 적용됩니다.</p>}
          {d.classification === 'insufficient_data' && <p className="bad">공사기간 벤치마크 적용 차단: {d.reason ?? '지원하지 않는 사업유형 또는 입력 미비'}</p>}
          {(d.classification === 'supported_benchmark' || d.classification === 'reference_only') && <>
            <div className="pf-field-with-help"><div className="pf-cost-hero">{median == null ? '—' : Number(median.toFixed(1))} <span>개월</span></div>
              {d.classification === 'supported_benchmark' && <button type="button" className="pf-inline-action" disabled={!canFillEnd} title="시작월과 참고 공사기간으로 종료월을 채웁니다. 이주·철거 기간은 별도 검토가 필요합니다." onClick={() => {
                if (!canFillEnd || duration == null) return;
                const nextEnd = addMonthsToYearMonth(start, duration - 1);
                if (!month.safeParse(nextEnd).success) { setError('종료 월을 확인하세요.'); return; }
                changeHorizon(start, nextEnd);
                change('construction_start', start);
                change('construction_end', nextEnd);
                setNotice(`참고 공사기간 ${duration}개월을 일정 초안에 반영했습니다.`);
              }}>종료월 채우기 ↗</button>}
            </div>
            {appliedDurationMeta?.adopted_months != null && appliedDurationMeta.adopted_months !== median && <p className="pf-cost-meta">기존 채택 공사기간 {appliedDurationMeta.adopted_months}개월</p>}
            {rangePosition !== null && <div className="pf-cost-range" aria-hidden="true"><span style={{ left: `${rangePosition}%` }} /></div>}
            <div className="pf-duration-quartiles">
              <div><small>25%</small><strong>{low != null ? `${low}개월` : '—'}</strong></div>
              <div><small>75%</small><strong>{high != null ? `${high}개월` : '—'}</strong></div>
            </div>
            <p className="pf-cost-meta">
              착공~사용승인 (이주·철거 제외)
              {sourceParts && <> · <RegulationTooltip label="기준 정보" description={sourceParts} footnote={null} /></>}
            </p>
          </>}
          {d.warnings.length > 0 && <ul>{d.warnings.map(w => <li className={d.classification === 'reference_only' || d.classification === 'insufficient_data' ? 'bad' : 'muted'} key={w}>{formatBenchmarkWarning(w)}</li>)}</ul>}
        </section>;
      })()}
      {!benchmark?.duration && appliedDurationMeta?.adopted_months != null && <section className="pf-duration-card pf-cost-reference"><strong>참고 공사기간</strong><div className="pf-cost-hero">{appliedDurationMeta.adopted_months} <span>개월</span></div></section>}
      <div className="pf-period-field">
        <div className="pf-period-options">
          <label><input type="checkbox" checked={separateHorizon} onChange={e => {
            const separate = e.target.checked; setSeparateHorizon(separate);
            if (!separate) setDraft(d => ({ ...d, values: { ...d.values, construction_start: start, construction_end: end }, paymentPattern: undefined }));
          }} /> 공사기간 별도 설정</label>
          {(start || end) && <button type="button" className="pf-inline-action" onClick={() => {
            if (draft.months.length && !window.confirm('사업기간을 비우면 적용 시 월별 일정이 제외됩니다. 계속할까요?')) return;
            changeHorizon('', '');
            setDraft(d => ({ ...d, values: { ...d.values, construction_start: '', construction_end: '', sale_start: '' }, payments: undefined, paymentPattern: undefined }));
          }}>기간 지우기</button>}
        </div>
      </div>
      {separateHorizon && <div className="pf-period-field"><strong>공사기간</strong><div className="pf-period-range">
        <input type="month" aria-label="착공 월" value={draft.values.construction_start ?? ''} onChange={e => change('construction_start', e.target.value)} /><span aria-hidden="true">~</span>
        <input type="month" aria-label="공사 완료 월" value={draft.values.construction_end ?? ''} onChange={e => change('construction_end', e.target.value)} />
      </div></div>}
      <div className="fields"><label>분양 시작월<input type="month" value={draft.values.sale_start ?? ''} onChange={e => change('sale_start', e.target.value)} /></label></div>
      {retainedDurations(project).map(item => <p key={item.id}>
        공시 공사기간 참조 · {item.issuer} · {item.projectName} ({item.relationship})
        {item.startMonth && item.endMonth && <> · {item.startMonth} ~ {item.endMonth} <button type="button" className="secondary" onClick={() => {
          setDraft(d => ({ ...d, values: { ...d.values, construction_start: item.startMonth!, construction_end: item.endMonth! }, paymentPattern: undefined }));
          if (!separateHorizon) changeHorizon(item.startMonth!, item.endMonth!);
          setError('');
          setNotice(`공시 착공·완료 월(${item.startMonth} ~ ${item.endMonth})을 가정 초안에 채웠습니다. 적용 버튼을 눌러야 반영됩니다.`);
        }}>공시 착공·완료 월 채우기</button></>}
        {item.durationMonths !== null && <> · 상대 기간 {item.durationMonths}개월 <button type="button" className="secondary" onClick={() => {
          const cs = draft.values.construction_start ?? '';
          if (!month.safeParse(cs).success) { setError('상대 공사기간을 적용하려면 먼저 착공 월(YYYY-MM)을 입력하세요.'); return; }
          const ce = addMonthsToYearMonth(cs, item.durationMonths! - 1);
          setDraft(d => ({ ...d, values: { ...d.values, construction_end: ce }, paymentPattern: undefined }));
          if (!separateHorizon) changeHorizon(cs, ce);
          setError('');
          setNotice(`착공 월(${cs}) 기준 ${item.durationMonths}개월(포함 월 기준)로 공사 완료 월(${ce})을 채웠습니다. 적용 버튼을 눌러야 반영됩니다.`);
        }}>공시 {item.durationMonths}개월로 완료 월 채우기</button></>}
      </p>)}
      </section>
      <section className="pf-schedule-part"><h4 className="pf-section-heading"><span>수납·지급 조건</span></h4>
      <div>
        {publishedSaleSchedule && <section aria-label="공고상 일반분양 납부 일정">
          <p><strong>공고상 일반분양 예정 납부 일정</strong> (입주자모집공고 {publishedSaleSchedule.reference_date ?? ''} · 실제 계약일·수납 실적 아님)</p>
          {publishedSaleSchedule.note && <p className="muted">{publishedSaleSchedule.note}</p>}
          <ul>{publishedSaleSchedule.entries.map((entry, idx) => <li key={idx}>
            {entry.label ?? paymentLabels[entry.kind]} · {entry.bps != null ? `${(entry.bps / 100).toFixed(entry.bps % 100 === 0 ? 0 : 2)}% (${entry.bps.toLocaleString('ko-KR')} bps)` : '비율 미확인'} · {entry.scheduled_date ?? entry.month ?? (entry.reference_month ? `미확정 (입주예정 ${entry.reference_month})` : '일정 미확정')}
          </li>)}</ul>
          <button type="button" className="secondary" onClick={() => {
            const loaded: PaymentDraft[] = publishedSaleSchedule.entries.map(entry => ({
              kind: entry.kind,
              month: entry.month ?? '',
              bps: entry.bps != null ? String(entry.bps) : '',
            }));
            setDraft(d => ({ ...d, payments: loaded }));
            setError('');
            setNotice('공고상 중도금 납부 일정과 미확정(계약금·잔금) 항목을 초안에 불러왔습니다. 계약일·잔금 월과 시뮬레이션 기간을 확인한 뒤 적용하세요.');
          }}>공고 납부 일정 초안 불러오기</button>
        </section>}
        <label>분양대금 수납 방식<select value={draft.payments === undefined ? 'monthly' : 'installments'} onChange={e => {
          const installments = e.target.value === 'installments';
          setDraft(d => ({ ...d, payments: installments ? (initialDraft.payments ?? []) : undefined }));
          setError('');
        }}><option value="monthly">주택·상가 공통 배분</option><option value="installments">일반분양 계약금·중도금·잔금</option></select></label>
        {draft.payments !== undefined && <>
          <p className="muted">검토용 자동 일정 · 상가 수납은 아래 별도 배분</p>
          <div className="fields">{(['계약금', '중도금', '잔금'] as const).map((label, i) =>
            <label key={label}>{label} (%)<input type="number" min="0.01" max="100" step="0.01" value={saleShares[i]} onChange={e => setSaleShares(old => old.map((v, j) => j === i ? e.target.value : v))} /></label>)}
            <label>중도금 횟수<input type="number" min="1" step="1" value={installmentCount} onChange={e => setInstallmentCount(e.target.value)} /></label>
            <label>잔금 납부월<input type="month" value={balanceMonth || end} onChange={e => setBalanceMonth(e.target.value)} /></label>
          </div>
          <button type="button" className="secondary" onClick={generateSale}>납부 일정 생성</button>
          <RegulationTooltip label="안내" description="분양 시작월 계약금, 잔금월까지 중도금 균등 간격·비중을 생성합니다. 실제 계약 조건이 아니며 상가 배분은 별도로 입력합니다. 아래 1,000 bps는 10%입니다." footnote={null} />
          {draft.payments.map((payment, index) => <div className="fields" key={index}>
            <label>납부 항목<select value={payment.kind} onChange={e => changePayment(index, { kind: paymentKinds[e.target.selectedIndex] })}>
              {paymentKinds.map(kind => <option key={kind} value={kind}>{paymentLabels[kind]}</option>)}</select></label>
            <label>납부 월<input type="month" value={payment.month} onChange={e => changePayment(index, { month: e.target.value })} /></label>
            <label>비율 (bps)<GroupedNumberInput value={payment.bps} onRawChange={value => changePayment(index, { bps:value })} /></label>
            <button type="button" onClick={() => setDraft(d => ({ ...d, payments: d.payments?.filter((_, i) => i !== index) }))}>납부 항목 삭제</button>
          </div>)}
          <button type="button" onClick={() => setDraft(d => ({ ...d, payments: [...(d.payments ?? []), { kind: 'deposit', month: '', bps: '' }] }))}>납부 항목 추가</button>
        </>}
      </div>
      <div className="pf-monthly-allocation">
        <div className="pf-field-with-help">
          <label htmlFor="pf-payment-pattern-select">공사비 지급 방식</label>
          <RegulationTooltip label="안내" description="검토용 지급 가정입니다. 실제 계약상 기성 조건과 다를 수 있습니다." footnote={null} />
        </div>
        <select id="pf-payment-pattern-select" aria-label="공사비 지급 방식" value={betaMode ? 'beta' : draft.paymentPattern?.pattern ?? 'manual'} onChange={e => changePattern(e.target.value)}>
          <option value="manual">직접 입력</option><option value="uniform">균등 배분</option><option value="mid_concentrated">중반 집중 배분</option><option value="beta">베타분포 기반 배분</option>
        </select>
        {betaMode && <div className="pf-allocation-controls">
          <p className="muted">검토용 분포 가정 · 실제 공정률·계약 지급조건 아님</p>
          <label>지급 집중 시점 · {peak}%<input type="range" min="0" max="100" step="5" value={peak} onChange={e => setPeak(Number(e.target.value))} /></label>
          <label>지급 집중도 · {concentration}<input type="range" min="0" max="12" step="1" value={concentration} onChange={e => setConcentration(Number(e.target.value))} /></label>
          {!betaReady && <p className="muted">사업기간과 공사기간을 설정하면 자동 배분됩니다.</p>}
        </div>}
        <div className="pf-field-with-help">
          <h4>월별 수납·지급 배분</h4>
          <button type="button" className="pf-inline-action" aria-expanded={showAllocationTable} onClick={() => setShowAllocationTable(v => !v)}>{showAllocationTable ? '직접 입력 닫기' : '직접 입력 ↗'}</button>
        </div>
        {!showAllocationTable && (['receipt', 'payment'] as const).map(key => {
          const total = draft.months.length ? allocationTotal(key) : '미확인';
          if (total === '100%') return null;
          const label = key === 'payment' ? '공사비 배분' : draft.payments === undefined ? '수납 배분' : '상가 수납 배분';
          return <p key={key} className="pf-allocation-warning">{label} {total === '미완료' || total === '미확인' ? '미완료' : '확인 필요'}</p>;
        })}
        {showAllocationTable && <>
        {!draft.months.length ? <p className="muted">사업기간 입력 필요</p> : <div ref={allocationTableRef} className="finance-schedule-table pf-allocation-table" tabIndex={0} role="region" aria-label="월별 수납 지급 배분"><table><thead><tr><th>월</th>{allocationRows(context).map(row => <th key={row.key} scope="col">{row.key === 'receipt' ? (draft.payments === undefined ? '분양대금 수납' : '상가 수납') : '공사비 지급'} (%)</th>)}</tr></thead><tbody>{draft.months.map(m => <tr key={m} data-month-row={m} className={m === selectedMonth ? 'pf-selected' : undefined}><th scope="row" onClick={() => onSelectMonth?.(m)}>{m}</th>{allocationRows(context).map(row => <td key={row.key}>{percentInput(row.key+'.'+m,m+' '+row.label+' (%)')}</td>)}</tr>)}</tbody><tfoot><tr><th scope="row">합계</th>{allocationRows(context).map(row => <td key={row.key}>{allocationTotal(row.key)}</td>)}</tr></tfoot></table></div>}</>}
      </div>
      </section></>}
      <section className="pf-schedule-part"><h4 className="pf-section-heading"><span>금융비용</span></h4>
      {view === 'profit' ? <>
      <div className="pf-fin-summary">
        <div className="pf-fin-summary-row"><span>{appliedAutoNote || automaticSelected ? '예상 금융비용' : '적용 금융비용'}</span><strong title={savedTotalAmount != null ? exactWon(savedTotalAmount) : undefined}>{totalCostSummary}</strong></div>
        {appliedAutoNote && appliedRate && <div className="pf-fin-summary-row"><span>적용 금리 (가정)</span><strong>연 {appliedRate}%</strong></div>}
        {automaticSelected && !appliedAutoNote && <p className="muted">적격 사업의 계산에 필요한 조건이 확보되면 산정 시 자동으로 반영합니다.</p>}
        {dirty && <small className="muted">변경 조건 적용 후 재산정하세요.</small>}
      </div>
      <details>
        <summary style={{cursor:'pointer'}}>세부 조건 · {automaticSelected ? '자동 산정' : '직접 설정'}</summary>
        {appliedAutoNote && <p className="muted">{appliedAutoNote.split(' · ').slice(1).map(part => ({existing_rate:'기존 입력 금리',eligible_project_pf_rate:'해당 사업 PF 금리',ecos_cd91_plus_standard_spread:'CD91일 + 3.50%p',standard_scenario:'표준 금리 가정',pre_financing_cash_shortfall:'예상 자금 부족액 기준',standard_draw_to_half_construction_cost:'공사비 기준 표준 인출 가정'} as Record<string,string>)[part] ?? part).join(' · ')}</p>}
      <div className="fields">
        <label>금융비용 입력 방식
          <select value={automaticSelected ? 'unknown' : costMode} onChange={e => {
            const next = e.target.value as FinanceCostAssumption['mode'];
            setCostMode(next);
            if (next === 'total' && (draft.values.cost_total_source ?? '').startsWith('자동 예상 금융비용 ')) setDraft(d => ({...d, values:{...d.values, cost_total_source:'사용자 입력 금융비용'}}));
          }}>
            <option value="unknown">자동 산정</option>
            <option value="excluded">검토 범위에서 제외</option>
            <option value="total">기간 전체 총액 가정</option>
            <option value="range">하한·상한 가정</option>
            <option value="monthly">월별 명시 일정</option>
          </select>
        </label>
        {costMode === 'total' && !automaticTotal && <>
          <label>금융비용 총액 (원){input('cost_total', '금융비용 총액 (원)')}</label>
          <label>총액 가정 출처{input('cost_total_source', '총액 가정 출처', 'text')}</label>
        </>}
        {costMode === 'range' && <>
          <label>금융비용 하한 (원){input('cost_lower', '금융비용 하한 (원)')}</label>
          <label>하한 가정 출처{input('cost_lower_source', '하한 가정 출처', 'text')}</label>
          <label>금융비용 상한 (원){input('cost_upper', '금융비용 상한 (원)')}</label>
          <label>상한 가정 출처{input('cost_upper_source', '상한 가정 출처', 'text')}</label>
        </>}
      </div>
      {((costMode === 'total' && !automaticTotal) || costMode === 'range') && <p>검토 기간 전체 지급 이자와 수수료의 가정입니다. 원금은 제외합니다.</p>}
      {costMode === 'excluded' && <p>금융비용 전 부분 수지를 산정합니다.</p>}
      {costMode === 'monthly' && (dirty ? <p className="muted">조건 적용 후 자금수지에서 월별 일정을 설정합니다.</p> : <button type="button" className="pf-inline-action" onClick={onOpenCashflow}>자금수지에서 월별 일정 설정 ↗</button>)}
      </details>
      </> : <>
      <div className="pf-fin-summary">
        <div className="pf-fin-summary-row">
          <span>금융비용 총액</span>
          <strong title={savedTotalAmount != null ? exactWon(savedTotalAmount) : undefined}>{totalCostSummary}</strong>
        </div>
        {onOpenProfitFinanceCost && <button type="button" className="pf-inline-action" onClick={onOpenProfitFinanceCost}>사업성 분석에서 설정 ↗</button>}
      </div>
      <div className="pf-fin-allocation-choice">
        <details>
          <summary><span>배분 방식</span><span className="pf-fin-change">변경</span></summary>
          <label className="pf-fin-select"><select aria-label="금융비용 배분 방식" value={allocationChoice} onChange={e => changeAllocationChoice(e.target.value as 'cumulative_deficit' | 'uniform' | 'manual')}>
            <option value="cumulative_deficit">누적 자금 부족액 연동</option>
            <option value="uniform">균등 배분</option>
            <option value="manual">직접 입력</option>
          </select></label>
        </details>
        <strong>{allocationChoice === 'manual' ? '직접 입력' : allocationChoice === 'uniform' ? '균등 배분' : '누적 자금 부족액 연동'}</strong>
        <p className="muted">{allocationChoice === 'manual' ? '월별 금융비용을 직접 설정합니다.' : '금융비용 총액을 월별로 배분합니다.'}</p>
      </div>
      {allocationChoice !== 'manual' && !hasSavedTotalCost && <p className="muted">
        {savedCostAssumption?.mode === 'range'
          ? '범위 가정은 단일 총액으로 자동 배분하지 않습니다. 사업성 분석에서 총액을 설정하거나 직접 입력을 선택하세요.'
          : savedCostAssumption?.mode === 'excluded'
            ? '금융비용이 검토 범위에서 제외되어 있습니다. 사업성 분석에서 총액을 설정하거나 직접 입력을 선택하세요.'
            : '금융비용 총액 설정 필요'}
      </p>}
      <div className="pf-field-with-help">
        <RegulationTooltip label="금융비용 산정 가정" description={(openingNeedsApply ? '조건 적용 시 기초 현금 0원 가정을 반영합니다.' : '기초 현금 0원 가정.') + ' 실제 대출 약정·이자 산정과 다릅니다.'} footnote={null} />
      </div>
      {allocationChoice === 'manual' && hasSavedTotalCost && (draft.months.length ? <>
        <div ref={financeTableRef} className="finance-schedule-table" tabIndex={0} role="region" aria-label="월별 금융비용 배분 입력">
          <table><thead><tr><th scope="col">월</th><th scope="col">금융비용 비중 (%)</th></tr></thead>
          <tbody>{draft.months.map(m => <tr key={m} data-month-row={m} className={m === selectedMonth ? 'pf-selected' : undefined}><th scope="row" onClick={() => onSelectMonth?.(m)}>{m}</th><td>{percentInput('finance_allocation.' + m, m + ' 금융비용 비중 (%)')}</td></tr>)}</tbody>
          <tfoot><tr><th scope="row">합계</th><td>{allocationTotal('finance_allocation')}</td></tr></tfoot></table>
        </div><p className="muted">총액은 유지하고 월별 비중만 설정합니다.</p>
      </> : <p className="muted">사업기간 입력 필요</p>)}
      {allocationChoice === 'manual' && !hasSavedTotalCost && (draft.months.length ? <div ref={financeTableRef} className="finance-schedule-table" tabIndex={0} role="region" aria-label="월별 금융비용 일정 가정 입력"><table><caption>월별 금융비용 일정 · 모든 금액은 원 (선택)</caption>
        <thead><tr><th scope="col">계산 월</th>{activeFlowFields.map(([key,label]) => <th scope="col" key={key}>{label} (원)</th>)}</tr></thead>
        <tbody>{draft.months.map(m => <tr key={m} data-month-row={m} className={m === selectedMonth ? 'pf-selected' : undefined}><th scope="row" onClick={() => onSelectMonth?.(m)}>{m}</th>{activeFlowFields.map(([key,label]) => <td key={key}>{input(`${m}.${key}`,`${m} ${label} (원)`,'number','1',false)}</td>)}</tr>)}</tbody></table></div> : <p className="muted">사업기간 입력 필요</p>)}
      </>}
      </section>
      {notice && <p className="pf-schedule-notice" role="status" aria-live="polite" aria-atomic="true">{notice}</p>}
      <div className="pf-schedule-footer" style={view === 'profit' && !dirty && !error ? {display:'none'} : undefined}>
      <label><input type="checkbox" required checked={confirmed} onChange={e => setConfirmed(e.target.checked)} /><span>기존 수입 분류·금융비 포함 범위·VAT 가정 유지 <span className="muted">(실제 약정 확인 아님)</span></span></label>
      <button type="submit" className="pf-primary" disabled={busy || applyBlocked || !(dirty || openingNeedsApply || defaultsNeedApply)}>{view === 'profit' && costMode === 'monthly' ? '조건 적용 및 일정 설정' : '조건 적용'}</button>
      {error && <p role="alert" className="bad">{error}</p>}
      </div>
    </fieldset>
  </form>;
}
