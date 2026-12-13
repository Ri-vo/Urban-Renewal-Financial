import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import { liquiditySummary, signedBalance } from './CashFlowChart';
import { scheduleContext, scheduleDraft, scheduleTerms, type ScheduleDraft } from './FinanceScheduleEditor';

export type CashFlowWorkspaceState =
  | 'no_horizon'
  | 'schedule_only'
  | 'allocation_preview'
  | 'partial_monetary'
  | 'calculated_monetary';

export interface ScheduleInterval {
  start: string;
  end: string;
  startIdx: number;
  endIdx: number;
  monthsCount: number;
}

export interface ScheduleTimelineModel {
  projectDuration: ScheduleInterval | null;
  constructionDuration: ScheduleInterval | null;
  saleStart: { month: string; idx: number } | null;
}

export interface CashFlowSummaryMetric {
  key: 'revenue' | 'payments' | 'finance_cost' | 'max_shortfall';
  label: string;
  value: number | null;
  sublabel: string;
  isDeficit?: boolean;
}

/** Shared point structure for both monetary (KRW) and allocation preview (%) series. */
export interface CashFlowPoint {
  month: string;
  positive: number | null;
  negative: number | null;
  financingCost?: number | null;
  interestPaid?: number | null;
  feesPaid?: number | null;
  cumulativeBalance?: number;
  cashDeficit?: number;
  isMaxShortfall?: boolean;
  interestInput?: number | null;
  feesInput?: number | null;
}

export interface CashFlowWorkspaceModel {
  state: CashFlowWorkspaceState;
  isStale: boolean;
  staleReason: string | null;
  failed: boolean;
  months: string[];
  schedule: ScheduleTimelineModel;
  summaryMetrics: CashFlowSummaryMetric[];
  series: CashFlowPoint[];
  allocationMeta: {
    receiptSource: 'weights' | 'installments';
    receiptTotalPct: number | null;
    paymentTotalPct: number | null;
    expenditureDenominator: 'construction_only' | 'total_expenditure';
    financingIncluded: boolean;
    deficitAllocationUnavailable?: boolean;
  } | null;
  limitations: string[];
}

const YM_RE = /^(?!0000)\d{4}-(0[1-9]|1[0-2])$/;
const isYm = (v: unknown): v is string => typeof v === 'string' && YM_RE.test(v);

function monthDiffInclusive(start: string, end: string): number {
  const [sy, sm] = start.split('-').map(Number);
  const [ey, em] = end.split('-').map(Number);
  return (ey - sy) * 12 + (em - sm) + 1;
}

/** Shared horizontal coordinate system for both the schedule timeline and cash flow chart. */
export function monthBandGeometry(index: number, count: number, left: number, right: number, width: number) {
  const slotWidth = Math.max(1, width - left - right) / Math.max(1, count);
  const x0 = left + slotWidth * index;
  const x1 = x0 + slotWidth;
  return {
    x0,
    x1,
    center: (x0 + x1) / 2,
    slotWidth,
    barWidth: Math.max(2, Math.min(28, slotWidth * 0.62)),
  };
}

/** Reduce axis-label density for long project periods without removing underlying monthly observations. */
export function selectAxisLabelIndices(count: number, maxLabels = 8): number[] {
  if (count <= 0) return [];
  if (count <= maxLabels) return Array.from({ length: count }, (_, i) => i);
  const step = Math.ceil((count - 1) / (maxLabels - 1));
  const indices: number[] = [];
  for (let i = 0; i < count; i += step) indices.push(i);
  const last = count - 1;
  if (indices[indices.length - 1] !== last) {
    if (last - indices[indices.length - 1] < Math.max(1, Math.floor(step * 0.55))) indices[indices.length - 1] = last;
    else indices.push(last);
  }
  return indices;
}

export const formatMonthAxisLabel = (ym: string, compact: boolean) =>
  compact && ym.length === 7 ? `${ym.slice(2, 4)}.${ym.slice(5, 7)}` : ym;

const parseWeightPct = (raw: string | null | undefined): number | null => {
  const s = raw?.trim() ?? '';
  return /^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(s) ? Number((Number(s) * 100).toFixed(4)) : null;
};

const parseIntInput = (raw: string | null | undefined): number | null => {
  const s = raw?.trim() ?? '';
  if (!/^\d+$/.test(s)) return null;
  const n = Number(s);
  return Number.isSafeInteger(n) ? n : null;
};

function buildScheduleTimeline(
  months: string[],
  values: Record<string, string> | null,
  reqSched?: { construction_start?: string | null; construction_end?: string | null; sale_start?: string | null },
): ScheduleTimelineModel {
  if (!months.length) return { projectDuration: null, constructionDuration: null, saleStart: null };
  const first = months[0];
  const last = months[months.length - 1];
  const cStart = values ? values.construction_start : reqSched?.construction_start;
  const cEnd = values ? values.construction_end : reqSched?.construction_end;
  let constructionDuration: ScheduleInterval | null = null;
  if (isYm(cStart) && isYm(cEnd) && cStart <= cEnd && cEnd >= first && cStart <= last) {
    const startIdx = cStart < first ? 0 : months.indexOf(cStart);
    const endIdx = cEnd > last ? months.length - 1 : months.indexOf(cEnd);
    if (startIdx >= 0 && endIdx >= startIdx) {
      constructionDuration = { start: cStart, end: cEnd, startIdx, endIdx, monthsCount: monthDiffInclusive(cStart, cEnd) };
    }
  }
  const sale = values ? values.sale_start : reqSched?.sale_start;
  const saleIdx = isYm(sale) ? months.indexOf(sale) : -1;
  return {
    projectDuration: { start: first, end: last, startIdx: 0, endIdx: months.length - 1, monthsCount: months.length },
    constructionDuration,
    saleStart: saleIdx >= 0 ? { month: sale!, idx: saleIdx } : null,
  };
}

function buildAllocationSeries(
  months: string[],
  draft: ScheduleDraft | null,
  totals: { revenue: number | null; construction: number | null; financing: number | null },
) {
  const installments = draft?.payments !== undefined;
  const bpsByMonth = new Map<string, number>();
  if (installments && draft?.payments) {
    for (const row of draft.payments) {
      const bps = parseIntInput(row.bps);
      if (isYm(row.month) && months.includes(row.month) && bps != null && bps > 0 && bps <= 10000) {
        bpsByMonth.set(row.month, (bpsByMonth.get(row.month) ?? 0) + bps);
      }
    }
  }
  let hasAny = false;
  let rSum = 0, rCount = 0, pSum = 0, pCount = 0;
  const rawPos: Array<number | null> = [];
  const rawNeg: Array<number | null> = [];
  const interestInputs: Array<number | null> = [];
  const feesInputs: Array<number | null> = [];

  for (const m of months) {
    const pos = installments
      ? (bpsByMonth.has(m) ? Number((bpsByMonth.get(m)! / 100).toFixed(4)) : null)
      : parseWeightPct(draft?.values[`receipt.${m}`]);
    const neg = parseWeightPct(draft?.values[`payment.${m}`]);
    if (pos !== null) { hasAny = true; rSum += pos; rCount++; }
    if (neg !== null) { hasAny = true; pSum += neg; pCount++; }
    rawPos.push(pos);
    rawNeg.push(neg);
    interestInputs.push(parseIntInput(draft?.values[`${m}.interest_paid`]));
    feesInputs.push(parseIntInput(draft?.values[`${m}.fees_paid`]));
  }

  const method = draft?.costMode === 'monthly'
    ? 'manual'
    : draft?.costMode === 'total'
      ? (draft.allocationMethod ?? 'cumulative_deficit')
      : null;

  const completeWeights = (values: Array<number | null>) =>
    values.every(v => v != null) && values.reduce<number>((sum, v) => sum + Math.round((v ?? 0) * 10000), 0) === 1000000;
  let validReceipts = false;
  if (draft) {
    try {
      const terms = scheduleTerms(draft);
      validReceipts = installments
        ? !!terms?.sale_start && !!terms.payments?.length &&
          terms.payments.every(row => row.month != null && row.bps != null) &&
          terms.payments.reduce((sum, row) => sum + (row.bps ?? 0), 0) === 10000
        : completeWeights(rawPos) && (!terms?.sale_start || rawPos.every((v, i) => !v || months[i] >= terms.sale_start!));
    } catch { /* Invalid draft is not eligible for a financing preview. */ }
  }
  const completePayments = completeWeights(rawNeg);
  let finAmounts: number[] | null = null;
  let deficitAllocationUnavailable = false;
  const totalFin = totals.financing;
  const totalCon = totals.construction;
  const totalRev = totals.revenue;

  if (method === 'uniform' && totalFin != null && months.length > 0) {
    finAmounts = totalFin === 0 ? months.map(() => 0) : months.map(() => totalFin / months.length);
  } else if (method === 'cumulative_deficit' && totalFin != null && months.length > 0) {
    if (totalFin === 0) {
      finAmounts = months.map(() => 0);
    } else if (totalRev != null && totalCon != null && completePayments && validReceipts) {
      const weights: number[] = [];
      let cumNetOutflow = 0;
      for (let i = 0; i < months.length; i++) {
        weights.push(Math.max(0, cumNetOutflow));
        const r = ((rawPos[i] ?? 0) / 100) * totalRev;
        const c = ((rawNeg[i] ?? 0) / 100) * totalCon;
        cumNetOutflow += c - r;
      }
      const denom = weights.reduce((a, b) => a + b, 0);
      if (denom <= 0) {
        deficitAllocationUnavailable = true;
      } else {
        finAmounts = weights.map(w => (totalFin * w) / denom);
      }
    }
  } else if (method === 'manual' && draft?.costMode === 'total' && totalFin != null) {
    const manual = months.map(m => parseWeightPct(draft.values[`finance_allocation.${m}`]));
    if (completeWeights(manual)) finAmounts = manual.map(v => totalFin * (v ?? 0) / 100);
  } else if (method === 'manual' && draft?.interestMode === 'explicit_schedule' && months.length > 0 && months.every((_, i) => interestInputs[i] != null && feesInputs[i] != null)) {
    finAmounts = months.map((_, i) => interestInputs[i]! + feesInputs[i]!);
  }

  const totalFinResolved = finAmounts ? finAmounts.reduce((a, b) => a + b, 0) : null;
  const useCommonDenominator = Boolean(
    finAmounts && completePayments && totalCon != null && totalCon >= 0 && totalFinResolved != null && (totalCon + totalFinResolved) > 0,
  );
  const totalExpenditure = useCommonDenominator ? (totalCon! + totalFinResolved!) : 0;

  const series: CashFlowPoint[] = months.map((m, i) => ({
    month: m,
    positive: rawPos[i],
    negative: useCommonDenominator
      ? (rawNeg[i] != null ? Number((((rawNeg[i]! / 100) * totalCon!) / totalExpenditure * 100).toFixed(4)) : null)
      : rawNeg[i],
    financingCost: useCommonDenominator ? Number(((finAmounts![i] / totalExpenditure) * 100).toFixed(4)) : null,
    interestInput: interestInputs[i],
    feesInput: feesInputs[i],
  }));

  return {
    hasAny: hasAny || useCommonDenominator,
    series,
    meta: {
      receiptSource: (installments ? 'installments' : 'weights') as 'weights' | 'installments',
      receiptTotalPct: rCount > 0 ? Number(rSum.toFixed(2)) : null,
      paymentTotalPct: pCount > 0 ? Number(pSum.toFixed(2)) : null,
      expenditureDenominator: (useCommonDenominator ? 'total_expenditure' : 'construction_only') as 'construction_only' | 'total_expenditure',
      financingIncluded: useCommonDenominator,
      deficitAllocationUnavailable,
    },
  };
}

function buildSummaryMetrics(
  revenue: number | null,
  payments: number | null,
  financeCost: number | null,
  maxShortfall: number | null,
  peakMonth: string | null,
  partial: boolean,
  financeSublabel?: string,
): CashFlowSummaryMetric[] {
  const suffix = partial ? ' · 금융 전' : '';
  return [
    { key: 'revenue', label: '총 수납액', value: revenue, sublabel: '일반분양 수입 기준' },
    { key: 'payments', label: '총 지급액', value: payments, sublabel: '직접공사비 기준' },
    { key: 'finance_cost', label: '금융비용', value: financeCost, sublabel: financeSublabel ?? (partial ? (financeCost != null ? '총액 가정' : '금융 전 산정 · 미반영') : '이자·수수료 합계') },
    {
      key: 'max_shortfall',
      label: '최대 자금 부족액',
      value: maxShortfall,
      sublabel: maxShortfall == null ? `미확인${suffix}`
        : maxShortfall === 0 ? `부족 없음${suffix}`
        : peakMonth ? `${peakMonth} 발생${suffix}` : `발생월 미확인${suffix}`,
      isDeficit: (maxShortfall ?? 0) > 0,
    },
  ];
}

export function buildCashFlowWorkspaceModel({
  session,
  historicalSession = null,
  draftPreview = null,
  scheduleDirty = false,
}: {
  session: Session | null;
  historicalSession?: Session | null;
  draftPreview?: ScheduleDraft | null;
  scheduleDirty?: boolean;
}): CashFlowWorkspaceModel {
  const request = session?.view.request ?? null;
  const context = request ? scheduleContext(request) : null;
  const activeDraft = draftPreview ?? (context ? scheduleDraft(context) : null);
  const reqSched = (request as { project_schedule?: { construction_start?: string | null; construction_end?: string | null; sale_start?: string | null } } | null)?.project_schedule;

  const fullResult = reviewState.currentResult(session);
  const scopedResult = fullResult ? null : reviewState.currentScopedResult(session);
  const failed = !!session?.view.calculation_error || session?.view.calculation_status === 'calculation_failed';
  const isStale = scheduleDirty ||
    session?.view.calculation_state === 'stale' ||
    session?.view.calculation_status === 'recalculation_required' ||
    (!fullResult && !scopedResult && !!(historicalSession && reviewState.currentResult(historicalSession)));
  const staleReason = scheduleDirty
    ? '적용되지 않은 일정·배분 변경이 있습니다. 조건 적용 후 자금수지를 재산정하세요.'
    : isStale
      ? '입력이 변경되어 재산정이 필요합니다. 현재 조건으로 자금수지를 다시 산정하세요.'
      : null;

  const base = (state: CashFlowWorkspaceState, months: string[]): CashFlowWorkspaceModel => ({
    state,
    isStale,
    staleReason,
    failed,
    months,
    schedule: buildScheduleTimeline(months, activeDraft?.values ?? null, reqSched),
    summaryMetrics: [],
    series: [],
    allocationMeta: null,
    limitations: [],
  });

  if (fullResult && !isStale) {
    const months = fullResult.periods.map(p => p.month);
    const shortage = liquiditySummary(fullResult.periods);
    const out = base('calculated_monetary', months);
    const { revenue, cost_before_finance, finance_cost } = fullResult.economics;
    const allocMethod = fullResult.finance_cost_assumption?.mode === 'total'
      ? fullResult.finance_cost_assumption.allocation_method
      : undefined;
    const finSublabel = allocMethod === 'cumulative_deficit'
      ? '누적 부족액 연동 배분'
      : allocMethod === 'uniform'
        ? '총액 균등 배분'
        : allocMethod === 'manual' ? '총액 직접 배분' : '이자·수수료 합계';
    out.summaryMetrics = buildSummaryMetrics(revenue, cost_before_finance, finance_cost, fullResult.maximum_cash_deficit, shortage.peak, false, finSublabel);
    out.series = fullResult.periods.map(p => {
      const rawFees = (p as Record<string, unknown>).fees_paid;
      const rawFinCost = (p as Record<string, unknown>).financing_cost;
      const rawFinCf = (p as Record<string, unknown>).financing_cf;
      const interestPaid = typeof p.interest_paid === 'number' && Number.isSafeInteger(p.interest_paid) ? p.interest_paid : null;
      const feesPaid = typeof rawFees === 'number' && Number.isSafeInteger(rawFees) ? rawFees : null;
      const financingCost = typeof rawFinCost === 'number' && Number.isSafeInteger(rawFinCost)
        ? rawFinCost
        : typeof rawFinCf === 'number' && Number.isSafeInteger(rawFinCf)
          ? Math.max(0, -rawFinCf)
          : (interestPaid != null || feesPaid != null ? (interestPaid ?? 0) + (feesPaid ?? 0) : null);
      return {
        month: p.month,
        positive: p.receipts,
        negative: p.payments,
        financingCost,
        interestPaid,
        feesPaid,
        cumulativeBalance: signedBalance(p),
        cashDeficit: p.cash_deficit,
        isMaxShortfall: shortage.maximum > 0 && shortage.peak === p.month,
      };
    });
    if (context?.finance.opening_cash.value !== 0 || context?.finance.opening_cash.status !== 'assumed')
      out.limitations = ['기존 산정 결과에는 기존 기초 현금 조건이 반영되어 있습니다. 0원 가정은 조건 적용 후 재산정하세요.'];
    return out;
  }

  const preFlow = scopedResult?.project_cash_flow ?? [];
  if (scopedResult && preFlow.length > 0 && !isStale) {
    const months = preFlow.map(r => r.month);
    const maxShort = scopedResult.pre_financing_summary?.maximum_cash_shortfall ??
      Math.max(0, ...preFlow.map(r => r.cash_shortfall ?? Math.max(0, -r.cumulative_project_cf)));
    const peakMonth = scopedResult.pre_financing_summary?.max_shortfall_month ??
      (maxShort > 0 ? preFlow.find(r => (r.cash_shortfall ?? Math.max(0, -r.cumulative_project_cf)) === maxShort)?.month ?? null : null);
    const m = scopedResult.scoped_metrics ?? {};
    const num = (v: unknown) => (typeof v === 'number' ? v : null);
    const out = base('partial_monetary', months);
    out.summaryMetrics = buildSummaryMetrics(num(m.revenue), num(m.cost_before_finance), num(m.finance_cost), scopedResult.pre_financing_summary?.maximum_cash_shortfall ?? null, peakMonth, true);
    out.series = preFlow.map(row => {
      const deficit = row.cash_shortfall ?? Math.max(0, -row.cumulative_project_cf);
      return {
        month: row.month,
        positive: row.receipts,
        negative: row.payments,
        financingCost: null,
        interestPaid: null,
        feesPaid: null,
        cumulativeBalance: row.cumulative_project_cf,
        cashDeficit: deficit,
        isMaxShortfall: maxShort > 0 && peakMonth === row.month,
      };
    });
    const deficitBlocked = scopedResult.unavailable_metrics?.periods?.reason === 'finance_deficit_allocation_unavailable';
    out.limitations = deficitBlocked
      ? ['누적 자금 부족액이 0원이므로 부족액 연동 배분을 적용할 수 없습니다. 균등 배분 또는 직접 입력을 선택하세요.']
      : ['금융비용 전 자금수지입니다. 월별 금융비용 배분은 반영되지 않았습니다.'];
    return out;
  }

  const months = activeDraft?.months ?? [];
  if (!months.length) return base('no_horizon', []);

  // A current bound result can supply amounts for local schedule-only edits. Never use stale or historical amounts.
  const refResult = fullResult ?? scopedResult;
  const previewRevenue = refResult?.status === 'calculated'
    ? refResult.economics.revenue
    : (typeof refResult?.scoped_metrics?.revenue === 'number' ? refResult.scoped_metrics.revenue : null);
  const previewConstruction = refResult?.status === 'calculated'
    ? refResult.economics.cost_before_finance
    : (typeof refResult?.scoped_metrics?.cost_before_finance === 'number' ? refResult.scoped_metrics.cost_before_finance : null);
  const previewFinancing = activeDraft?.costMode === 'total'
    ? parseIntInput(activeDraft.values.cost_total)
    : null;
  const alloc = buildAllocationSeries(months, activeDraft, {
    revenue: previewRevenue,
    construction: previewConstruction,
    financing: previewFinancing,
  });
  if (alloc.hasAny) {
    const out = base('allocation_preview', months);
    out.series = alloc.series;
    out.allocationMeta = alloc.meta;
    const notes: string[] = [];
    if (alloc.meta.deficitAllocationUnavailable) {
      notes.push('누적 자금 부족액이 0원이므로 부족액 연동 배분을 적용할 수 없습니다. 균등 배분 또는 직접 입력을 선택하세요.');
    }
    if (alloc.meta.financingIncluded) {
      notes.push('지출 합계(직접공사비+금융비용) 기준 배분 비중(%) 미리보기입니다. 확정 산정 결과가 아니며, 조건 적용 및 산정 후 금액 단위 자금수지가 반영됩니다.');
    } else {
      notes.push(
        alloc.meta.receiptSource === 'installments'
          ? '일반분양 납부 비중(%) 미리보기입니다. 상가 수납은 별도 월별 배분 가정을 따르며, 금액 단위 자금수지는 조건 적용 및 산정 후 표시됩니다.'
          : '월별 수납·지급 배분 비중(%) 미리보기입니다. 금액 단위 자금수지는 조건 적용 및 산정 후 표시됩니다.',
      );
      if (!alloc.meta.deficitAllocationUnavailable && (activeDraft?.costMode === 'total' || activeDraft?.costMode === 'monthly')) {
        notes.push('공사비·수입 또는 금융비용 총액이 확인되지 않아 금융비용 미리보기는 포함하지 않았습니다.');
      }
    }
    out.limitations = notes;
    return out;
  }

  return base('schedule_only', months);
}
