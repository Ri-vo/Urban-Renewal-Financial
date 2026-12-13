import { GroupedNumberInput } from './GroupedNumberInput';
import { useEffect, useState } from 'react';
import { z } from 'zod';
import type { ProjectReview, ReviewRequest, Session } from '../../contracts';
import { financeCostAssumptionSchema, type FinanceCostAssumption } from '../../contracts';
import {
  classificationLabels,
  formatBenchmarkWarning,
  type BenchmarkRecommendation,
} from './construction-benchmark-contract';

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
  return { months: [...c.scenario.periods], values, payments, interestMode: c.finance.loan.interest_mode, costMode: costAssumption?.mode, paymentPattern };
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
function scheduleTerms({ values, months, payments }: ScheduleDraft): ProjectSchedule | undefined {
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
  const openingEvidence = (e: z.infer<typeof evidence>) => draft.months[0] === c.scenario.periods[0] ? e : { ...e, value: null, status: 'unknown' };
  result.finance.opening_cash = assumedOrUnknown(openingEvidence(c.finance.opening_cash), optionalWon(v.opening_cash, '시작 현금'));
  result.scenario.opening_cash_krw = result.finance.opening_cash.value;
  result.finance.opening_balance_date = draft.months.length ? `${draft.months[0]}-01` : null;
  const nextMode = draft.interestMode ?? c.finance.loan.interest_mode;
  if (nextMode === 'opening_balance_rate' && c.finance.loan.interest_mode !== 'opening_balance_rate') {
    throw Error('월초 잔액 기준 이자 방식은 더 이상 선택할 수 없습니다. 월별 명시 가정을 사용하세요.');
  }
  result.finance.loan.interest_mode = nextMode;
  function costEvidence(key: string, label: string, previous: { value: number; note: string; as_of: string } | null | undefined) {
    const value = optionalWon(v[key], label);
    const source = v[`${key}_source`]?.trim();
    if (value === null || !source) throw Error('금융비용 금액과 가정 출처를 입력하세요.');
    return { value, status: 'assumed' as const, unit: 'KRW' as const, note: source,
      as_of: previous?.value === value && previous.note === source ? previous.as_of : new Date().toISOString().slice(0, 10) };
  }
  const previous = c.finance.cost_assumption;
  if (costMode === 'total') {
    result.finance.cost_assumption = { mode: costMode, total: costEvidence('cost_total', '금융비용 총액', previous?.mode === 'total' ? previous.total : null) };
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
export function FinanceScheduleEditor({ session, busy, onEdit, onDirtyChange, project, benchmark, onApplyDurationBenchmark }: {
  session: Session; busy: boolean; onEdit: (r: ReviewRequest) => void; onDirtyChange?: (dirty: boolean) => void; project?: ProjectReview;
  benchmark?: BenchmarkRecommendation | null;
  onApplyDurationBenchmark?: (params: {
    construction_start: string; duration_source: 'p50' | 'p75' | 'recent_p50' | 'recent_p75';
  }) => void;
}) {
  const context = scheduleContext(session.view.request);
  return <div id="finance-schedule-editor" className="pf-schedule-editor">
    {context ? <ScheduleForm key={`${session.session_id}:${session.event_version}`} context={context} request={session.view.request} busy={busy} onEdit={onEdit} onDirtyChange={onDirtyChange} project={project} benchmark={benchmark} onApplyDurationBenchmark={onApplyDurationBenchmark} /> :
      <p>현재 입력 형식은 이 편집 화면에서 지원하지 않습니다. 기존 입력과 미확인 값을 그대로 유지합니다.</p>}
  </div>;
}
function ScheduleForm({ context, request, busy, onEdit, onDirtyChange, project, benchmark, onApplyDurationBenchmark }: {
  context: Context; request: ReviewRequest; busy: boolean; onEdit: (r: ReviewRequest) => void; onDirtyChange?: (dirty: boolean) => void; project?: ProjectReview;
  benchmark?: BenchmarkRecommendation | null;
  onApplyDurationBenchmark?: (params: {
    construction_start: string; duration_source: 'p50' | 'p75' | 'recent_p50' | 'recent_p75';
  }) => void;
}) {
  const [initialDraft] = useState(() => scheduleDraft(context));
  const [draft, setDraft] = useState(initialDraft);
  const [start, setStart] = useState(draft.months[0] ?? ''); const [end, setEnd] = useState(draft.months.at(-1) ?? '');
  const [error, setError] = useState(''); const [confirmed, setConfirmed] = useState(false);
  const [notice, setNotice] = useState('');
  const [durationSource, setDurationSource] = useState<'p50' | 'p75' | 'recent_p50' | 'recent_p75'>('p50');
  const [paymentPattern, setPaymentPattern] = useState<ConstructionPaymentPattern>('uniform');
  const [patternApproved, setPatternApproved] = useState(false);
  const appliedDurationMeta = (request.construction_benchmark as { duration?: { adopted_months?: number; classification?: string; source_ref?: string } } | null | undefined)?.duration;
  const publishedSaleSchedule = project?.published_sale_schedule;
  const activeMode = draft.interestMode ?? context.finance.loan.interest_mode;
  const costMode = draft.costMode ?? (context.finance.schedule.length ? 'monthly' : 'unknown');
  const dirty = start !== (initialDraft.months[0] ?? '') || end !== (initialDraft.months.at(-1) ?? '') ||
    draft.costMode !== initialDraft.costMode ||
    activeMode !== (initialDraft.interestMode ?? context.finance.loan.interest_mode) ||
    draft.months.join() !== initialDraft.months.join() ||
    JSON.stringify(draft.payments) !== JSON.stringify(initialDraft.payments) ||
    Object.entries(draft.values).some(([key, value]) => {
      const rowMonth = /\.(\d{4}-\d{2})$/.exec(key)?.[1];
      return (!rowMonth || draft.months.includes(rowMonth)) && value !== (initialDraft.values[key] ?? '');
    });
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);
  useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);
  const change = (key: string, value: string) => {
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
  const changeHorizon = (nextStart: string, nextEnd: string) => {
    setStart(nextStart); setEnd(nextEnd); setError('');
    if (!month.safeParse(nextStart).success || !month.safeParse(nextEnd).success || nextStart > nextEnd) return;
    try {
      const nextMonths = periodRange(nextStart, nextEnd);
      setDraft(d => ({ ...d, months: nextMonths,
        paymentPattern: d.months.join() === nextMonths.join() ? d.paymentPattern : undefined }));
    } catch (err) { setError(err instanceof Error ? err.message : '기간을 확인하세요.'); }
  };
  return <form noValidate onSubmit={e => { e.preventDefault(); try {
    if (start !== (draft.months[0] ?? '') || end !== (draft.months.at(-1) ?? '')) throw Error('사업 시작 월과 종료 월을 확인하세요.');
    const edited = applySchedule(request, costMode === 'monthly' ? draft : { ...draft, costMode }, confirmed); setError(''); onEdit(edited);
  } catch (err) { setError(err instanceof Error ? err.message : '입력을 확인하세요.'); } }}>
    <fieldset disabled={busy} className="pf-schedule-fields">
      <section className="pf-schedule-part"><h4>01 <span>사업 일정</span></h4>
      <p className="muted">검토용 일정입니다. 빈칸은 미확인으로 유지하며 기간 밖의 월은 적용 시 제외됩니다.</p>
      <div className="fields"><label>사업 시작 월<input type="month" required value={start} onChange={e => changeHorizon(e.target.value, end)} /></label>
        <label>사업 종료 월<input type="month" required value={end} onChange={e => changeHorizon(start, e.target.value)} /></label>
        {milestones.map(([key, label]) => <label key={key}>{label}<input type="month" value={draft.values[key] ?? ''} onChange={e => change(key, e.target.value)} /></label>)}</div>
      {retainedDurations(project).map(item => <p key={item.id}>
        공시 공사기간 참조 · {item.issuer} · {item.projectName} ({item.relationship})
        {item.startMonth && item.endMonth && <> · {item.startMonth} ~ {item.endMonth} <button type="button" className="secondary" onClick={() => {
          setDraft(d => ({ ...d, values: { ...d.values, construction_start: item.startMonth!, construction_end: item.endMonth! }, paymentPattern: undefined }));
          setError('');
          setNotice(`공시 착공·완료 월(${item.startMonth} ~ ${item.endMonth})을 가정 초안에 채웠습니다. 적용 버튼을 눌러야 반영됩니다.`);
        }}>공시 착공·완료 월 채우기</button></>}
        {item.durationMonths !== null && <> · 상대 기간 {item.durationMonths}개월 <button type="button" className="secondary" onClick={() => {
          const cs = draft.values.construction_start ?? '';
          if (!month.safeParse(cs).success) { setError('상대 공사기간을 적용하려면 먼저 착공 월(YYYY-MM)을 입력하세요.'); return; }
          const ce = addMonthsToYearMonth(cs, item.durationMonths! - 1);
          setDraft(d => ({ ...d, values: { ...d.values, construction_end: ce }, paymentPattern: undefined }));
          setError('');
          setNotice(`착공 월(${cs}) 기준 ${item.durationMonths}개월(포함 월 기준)로 공사 완료 월(${ce})을 채웠습니다. 적용 버튼을 눌러야 반영됩니다.`);
        }}>공시 {item.durationMonths}개월로 완료 월 채우기</button></>}
      </p>)}
      {appliedDurationMeta?.adopted_months != null && <p>
        적용된 초기 공사기간 · <strong>{appliedDurationMeta.adopted_months}개월</strong> ({classificationLabels[(appliedDurationMeta.classification as keyof typeof classificationLabels) ?? 'supported_benchmark'] ?? appliedDurationMeta.classification ?? '초기 연결'})
        {' '}<button type="button" className="secondary" onClick={() => {
          const cs = draft.values.construction_start ?? '';
          if (!month.safeParse(cs).success) { setError('공사 완료 월을 계산하려면 먼저 착공 월(YYYY-MM)을 입력하세요.'); return; }
          const ce = addMonthsToYearMonth(cs, appliedDurationMeta.adopted_months! - 1);
          const nextStart = !start || start > cs ? cs : start;
          const nextEnd = !end || end < ce ? ce : end;
          const nextMonths = periodRange(nextStart, nextEnd);
          setStart(nextStart);
          setEnd(nextEnd);
          setDraft(d => ({ ...d, months: nextMonths, values: { ...d.values, construction_end: ce }, paymentPattern: undefined }));
          setError('');
          setNotice(`착공 월(${cs}) 기준 ${appliedDurationMeta.adopted_months}개월로 공사 완료 월(${ce})과 시뮬레이션 기간(${nextStart}~${nextEnd})을 채웠습니다.`);
        }}>기간 채우기 ↗</button>
      </p>}
      {benchmark?.duration && <section className="pf-duration-card" aria-label="참고 공사기간">
        <div className="pf-duration-head"><strong>참고 공사기간</strong><small>{classificationLabels[benchmark.duration.classification]}</small></div>
        {benchmark.duration.classification === 'direct_contract_evidence' && <p>검증된 직접 도급계약 약정 공사기간이 존재하므로 벤치마크보다 우선 적용됩니다.</p>}
        {benchmark.duration.classification === 'insufficient_data' && <p className="bad">공사기간 벤치마크 적용 차단: {benchmark.duration.reason ?? '지원하지 않는 사업유형 또는 입력 미비'}</p>}
        {(benchmark.duration.classification === 'supported_benchmark' || benchmark.duration.classification === 'reference_only') && <>
          <div className="pf-duration-value">{benchmark.duration.base_months_rounded ?? '—'}<small>개월</small></div>
          <div className="pf-duration-percentiles">{[['25%',benchmark.duration.p25_months],['50%',benchmark.duration.base_months_p50],['75%',benchmark.duration.p75_months]].map(([label,value])=><div key={label}><small>{label}</small><strong>{value ?? '—'}개월</strong></div>)}</div>
          <p className="muted">표본 {benchmark.duration.sample_n ?? '—'}건 · 착공~사용승인 (이주·철거 제외)</p>
          <details><summary>상세 근거</summary><p>규칙: {benchmark.duration.rule_id} ({benchmark.duration.cell_key}) · 90% {benchmark.duration.p90_months ?? '—'}개월</p>
          {benchmark.duration.recent_2020_2026_p50_months != null && <p>최근 코호트(2020–2026, n={benchmark.duration.recent_2020_2026_n ?? '—'}) 민감도: P50 {benchmark.duration.recent_2020_2026_p50_months}개월 · P75 {benchmark.duration.recent_2020_2026_p75_months ?? '—'}개월</p>}</details>
          {onApplyDurationBenchmark && <div className="fields">
            <label>적용 기준 분위 <select value={durationSource} onChange={e => setDurationSource(e.target.value as typeof durationSource)}>
              <option value="p50">50% ({benchmark.duration.base_months_rounded ?? '—'}개월)</option>
              {benchmark.duration.p75_months != null && <option value="p75">75% ({Math.round(benchmark.duration.p75_months)}개월)</option>}
              {benchmark.duration.recent_2020_2026_p50_months != null && <option value="recent_p50">최근 표본 50% ({Math.round(benchmark.duration.recent_2020_2026_p50_months)}개월)</option>}
              {benchmark.duration.recent_2020_2026_p75_months != null && <option value="recent_p75">최근 표본 75% ({Math.round(benchmark.duration.recent_2020_2026_p75_months)}개월)</option>}
            </select></label>
            <button type="button" className="secondary" disabled={busy || dirty} onClick={() => {
              const cs = draft.values.construction_start ?? '';
              if (!month.safeParse(cs).success) { setError('벤치마크 공사기간을 적용하려면 먼저 착공 월(YYYY-MM)을 입력하세요.'); return; }
              const refWarn = benchmark.duration.classification === 'reference_only' ? ' [참고용: 표본/지역 제한 경고 확인 필수]' : '';
              if (!window.confirm(`착공 월(${cs}) 기준으로 선택한 R2–R3 공사기간 벤치마크를 적용할까요? 기존 지급 비중과 추가된 월의 미입력 상태는 그대로 유지됩니다.${refWarn}`)) return;
              setError('');
              onApplyDurationBenchmark({ construction_start: cs, duration_source: durationSource });
            }}>선택 근거 적용 ↗</button>
          </div>}
        </>}
        {benchmark.duration.warnings.length > 0 && <ul>{benchmark.duration.warnings.map(w => <li className={benchmark.duration.classification === 'reference_only' || benchmark.duration.classification === 'insufficient_data' ? 'bad' : 'muted'} key={w}>{formatBenchmarkWarning(w)}</li>)}</ul>}
      </section>}
      </section>
      <details className="pf-schedule-part pf-schedule-fold" open={draft.payments !== undefined || !!publishedSaleSchedule || undefined}><summary>02 <span>수납·지급 일정</span></summary>
      <details open={draft.payments !== undefined || !!publishedSaleSchedule || undefined}><summary>일반분양 납부 조건</summary>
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
        <label>일반분양 수납 배분 방식<select value={draft.payments === undefined ? 'monthly' : 'installments'} onChange={e => {
          const installments = e.target.value === 'installments';
          setDraft(d => ({ ...d, payments: installments ? (initialDraft.payments ?? []) : undefined }));
          setError('');
        }}><option value="monthly">일반분양·상가 공통 월별 비중</option><option value="installments">일반분양 계약금·중도금·잔금</option></select></label>
        {draft.payments !== undefined && <>
          <p>납부 월과 일반분양 예정 매출의 비율을 입력하세요. 1,000 bps는 10%입니다. 시작 월과 합계 10,000 bps를 갖추기 전에는 월별 현금흐름이 미산정 상태입니다. 상가 수납은 아래 월별 배분을 따릅니다.</p>
          {draft.payments.map((payment, index) => <div className="fields" key={index}>
            <label>납부 항목<select value={payment.kind} onChange={e => changePayment(index, { kind: paymentKinds[e.target.selectedIndex] })}>
              {paymentKinds.map(kind => <option key={kind} value={kind}>{paymentLabels[kind]}</option>)}</select></label>
            <label>납부 월<input type="month" value={payment.month} onChange={e => changePayment(index, { month: e.target.value })} /></label>
            <label>비율 (bps)<GroupedNumberInput value={payment.bps} onRawChange={value => changePayment(index, { bps:value })} /></label>
            <button type="button" onClick={() => setDraft(d => ({ ...d, payments: d.payments?.filter((_, i) => i !== index) }))}>납부 항목 삭제</button>
          </div>)}
          <button type="button" onClick={() => setDraft(d => ({ ...d, payments: [...(d.payments ?? []), { kind: 'deposit', month: '', bps: '' }] }))}>납부 항목 추가</button>
        </>}
      </details>
      {draft.months.some(m => !context.scenario.periods.includes(m)) && <section aria-label="새 월 빠른 입력">
        <p>추가한 월에 자금 거래와 수납·지급 배분이 없다면 빈칸을 한 번에 0으로 입력할 수 있습니다. 이미 입력한 값과 기존 월은 유지합니다. 입력 후 아래 적용 버튼을 눌러야 계산 조건에 반영됩니다.</p>
        <div className="actions">{draft.months.filter(m => !context.scenario.periods.includes(m)).map(m =>
          <button type="button" className="secondary" key={m} onClick={() => {
            const filled = fillNewMonthBlanks(context, draft, m); setDraft(filled.draft); setError('');
            setNotice(`${m}의 빈칸 ${filled.count}개에 0을 입력했습니다. 기존 입력은 유지했습니다. 아직 적용하지 않았습니다.`);
          }}>{m} 빈칸 모두 0 입력</button>)}</div>
      </section>}
      <details><summary>월별 수납·지급 배분</summary>
        <p>각 항목의 비중 합계를 1로 입력하세요. 0.5는 해당 총액의 50%입니다. 총액·VAT·비용 분류는 변경하지 않습니다. 금액 입력과 달리 아래 값은 원 단위가 아닙니다.</p>
        <section aria-label="공사비 표준 지급 시뮬레이션 패턴">
          <p><strong>직접공사비 표준 지급 패턴 (시뮬레이션 가정 · 실측 기성·도급계약 일정 아님)</strong></p>
          {initialDraft.paymentPattern && (() => {
            const pa = initialDraft.paymentPattern;
            return <p role="status">현재 적용된 공사비 지급 배분 분류: <strong>시뮬레이션 가정 (Simulation Assumption)</strong> · {pa.pattern === 'uniform' ? '월별 균등 배분' : '중반 집중 S-커브'} ({pa.constructionStart}~{pa.constructionEnd}, 합계 10,000 bps · 실제 기성 조건 아님)</p>;
          })()}
          <p className="muted">착공 월과 공사 완료 월 기준으로 합계 10,000 bps(1.0000)의 지급 비중을 생성합니다. 기존 입력된 지급 비중은 자동 덮어쓰기하지 않습니다.</p>
          <div className="fields">
            <label>표준 지급 패턴
              <select aria-label="공사비 표준 지급 패턴" value={paymentPattern} onChange={e => setPaymentPattern(e.target.value as ConstructionPaymentPattern)}>
                <option value="uniform">월별 균등 배분 (Uniform)</option>
                <option value="mid_concentrated">공사 중반 집중 S-커브 (Mid-construction concentrated)</option>
              </select>
            </label>
            <label><input type="checkbox" checked={patternApproved} onChange={e => setPatternApproved(e.target.checked)} /> 위 패턴이 계약상 기성 조건이 아닌 시뮬레이션 가정임을 확인하고 지급 비중에 채웁니다.</label>
            <button type="button" className="secondary" disabled={!patternApproved} onClick={() => {
              try {
                const hasExisting = hasExistingPaymentWeights(context, draft);
                const allowOverwrite = hasExisting
                  ? window.confirm('이미 입력되거나 저장된 공사비 지급 비중이 있습니다. 선택한 시뮬레이션 가정 패턴으로 대체할까요?')
                  : false;
                if (hasExisting && !allowOverwrite) return;
                const nextDraft = applyStandardConstructionPaymentPattern(context, draft, paymentPattern, {
                  approved: patternApproved,
                  allowOverwrite,
                });
                setDraft(nextDraft);
                setError('');
                setNotice(`${paymentPattern === 'uniform' ? '월별 균등' : '중반 집중 S-커브'} 시뮬레이션 가정(합계 10,000 bps)을 지급 비중 초안에 채웠습니다. 하단 적용 버튼을 눌러야 계산에 반영됩니다.`);
              } catch (err) {
                setError(err instanceof Error ? err.message : '시뮬레이션 지급 패턴을 생성할 수 없습니다.');
              }
            }}>시뮬레이션 지급 패턴 적용</button>
          </div>
        </section>
        {allocationRows(context).map(row => <fieldset key={row.key}><legend>{row.label} · 배분 비중</legend><div className="fields">{draft.months.map(m => <label key={m}>{m}{input(`${row.key}.${m}`,`${row.label} ${m} 배분 비중`,'number','0.000001',false)}</label>)}</div></fieldset>)}
      </details>
      </details>
      <details className="pf-schedule-part pf-schedule-fold" open={costMode !== 'unknown' && costMode !== 'excluded' || undefined}><summary>03 <span>금융비용</span></summary>
      <div className="fields">
        <label>기초 현금 (원, 선택){input('opening_cash','기초 현금 (원)','number','1',false)}</label>
        <label>금융비용 입력 방식
          <select value={costMode} onChange={e => {
            const costMode = e.target.value as FinanceCostAssumption['mode'];
            setDraft(d => ({ ...d, costMode }));
            setConfirmed(false);
          }}>
            <option value="unknown">미확인</option>
            <option value="excluded">검토 범위에서 제외</option>
            <option value="total">기간 전체 총액 가정</option>
            <option value="range">하한·상한 가정</option>
            <option value="monthly">월별 명시 일정</option>
          </select>
        </label>
        {costMode === 'total' && <>
          <label>금융비용 총액 (원){input('cost_total', '금융비용 총액 (원)')}</label>
          <label>총액 가정 출처{input('cost_total_source', '총액 가정 출처', 'text')}</label>
        </>}
        {costMode === 'range' && <>
          <label>금융비용 하한 (원){input('cost_lower', '금융비용 하한 (원)')}</label>
          <label>하한 가정 출처{input('cost_lower_source', '하한 가정 출처', 'text')}</label>
          <label>금융비용 상한 (원){input('cost_upper', '금융비용 상한 (원)')}</label>
          <label>상한 가정 출처{input('cost_upper_source', '상한 가정 출처', 'text')}</label>
        </>}
        {costMode === 'monthly' && <label>이자 산정 방식
          <select aria-label="이자 산정 방식" value={activeMode} onChange={e => {
            const nextMode = e.target.value as 'opening_balance_rate' | 'explicit_schedule';
            if (nextMode === 'opening_balance_rate') return;
            setDraft(d => ({ ...d, interestMode: nextMode }));
            setError('');
          }}>
            <option value="explicit_schedule">월별 명시 가정 (지급 이자 직접 입력)</option>
            <option value="opening_balance_rate" disabled>월초 잔액 기준 (차입 일정 제거로 이자 미산정)</option>
          </select>
        </label>}
      </div>
      {(costMode === 'total' || costMode === 'range') && <p>검토 기간 전체의 지급 이자와 금융 수수료를 합한 원 단위 가정입니다. 원금은 제외합니다. 금융비용이 없다고 가정할 때는 0원을 입력하세요. 금융비용을 반영한 월별 자금수지는 월별 명시 일정이 필요합니다.</p>}
      {(costMode === 'unknown' || costMode === 'excluded') && <p>일반분양 수입과 직접공사비가 확보되면 금융비용 전 부분 수지를 산정합니다.</p>}
      {costMode === 'monthly' && <><p>{activeMode === 'opening_balance_rate'
        ? '월초 차입잔액 기준 이자 모드는 제거된 차입·상환 일정에 의존하므로 이자와 차입 후 현금흐름을 산정하지 않습니다. 이자·수수료를 반영하려면 위에서 월별 명시 가정으로 전환해 월별 금액을 입력하세요.'
        : '명시된 월별 이자·수수료와 보유 현금 기준으로 현금흐름을 계산합니다.'}</p>
      <div className="finance-schedule-table" tabIndex={0} role="region" aria-label="월별 금융비용 일정 가정 입력"><table><caption>월별 금융비용 일정 · 모든 금액은 원 (선택)</caption>
        <thead><tr><th scope="col">계산 월</th>{activeFlowFields.map(([key,label]) => <th scope="col" key={key}>{label} (원)</th>)}</tr></thead>
        <tbody>{draft.months.map(m => <tr key={m}><th scope="row">{m}</th>{activeFlowFields.map(([key,label]) => <td key={key}>{input(`${m}.${key}`,`${m} ${label} (원)`,'number','1',false)}</td>)}</tr>)}</tbody></table></div></>}
      </details>
      {notice && <p className="pf-schedule-notice" role="status" aria-live="polite" aria-atomic="true">{notice}</p>}
      <div className="pf-schedule-footer">
      <label><input type="checkbox" required checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />기존 수입 분류·금융비 포함 범위·VAT 가정을 유지합니다. 실제 약정 확인은 아닙니다.</label>
      <button type="submit" className="pf-primary">조건 적용</button>
      {error && <p role="alert" className="bad">{error}</p>}
      </div>
    </fieldset>
  </form>;
}
