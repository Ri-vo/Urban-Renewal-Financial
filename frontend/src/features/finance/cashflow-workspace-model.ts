import type { ReviewRequest, Session } from '../../contracts';
import { reviewState } from '../../state';
import { liquiditySummary, signedBalance } from './CashFlowChart';
import { scheduleContext, scheduleDraft, type ScheduleDraft } from './FinanceScheduleEditor';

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
  clippedStart: boolean;
  clippedEnd: boolean;
}

export interface ScheduleMilestone {
  month: string;
  idx: number;
}

export interface ScheduleTimelineModel {
  projectDuration: ScheduleInterval | null;
  constructionDuration: ScheduleInterval | null;
  saleStart: ScheduleMilestone | null;
}

export interface CashFlowSummaryMetric {
  key: 'revenue' | 'payments' | 'finance_cost' | 'max_shortfall';
  label: string;
  value: number | null;
  sublabel: string;
  isDeficit?: boolean;
}

export interface MonetaryCashFlowPoint {
  month: string;
  receipts: number;
  constructionPayments: number;
  interestPaid: number | null;
  feesPaid: number | null;
  financingOutflow: number;
  hasFinancingCost: boolean;
  cumulativeBalance: number;
  cashDeficit: number;
  isMaxShortfall: boolean;
}

export interface AllocationPreviewPoint {
  month: string;
  receiptPct: number | null;
  paymentPct: number | null;
  receiptSource: 'weights' | 'installments';
  interestInput: number | null;
  feesInput: number | null;
}

export interface CashFlowReadiness {
  contextSupported: boolean;
  scheduleReady: boolean;
  financeReady: boolean;
  failed: boolean;
}

export interface CashFlowWorkspaceModel {
  state: CashFlowWorkspaceState;
  isStale: boolean;
  staleReason: string | null;
  hasHistoricalResult: boolean;
  months: string[];
  schedule: ScheduleTimelineModel;
  summaryMetrics: CashFlowSummaryMetric[];
  monetarySeries: MonetaryCashFlowPoint[];
  allocationSeries: AllocationPreviewPoint[];
  allocationMeta: {
    receiptSource: 'weights' | 'installments';
    receiptTotalPct: number | null;
    paymentTotalPct: number | null;
    hasMissingReceipt: boolean;
    hasMissingPayment: boolean;
  } | null;
  maxShortfallMonth: string | null;
  maxShortfallAmount: number;
  limitations: string[];
  readiness: CashFlowReadiness;
}

const YM_RE = /^(?!0000)\d{4}-(0[1-9]|1[0-2])$/;

export function isValidYearMonth(value: string | null | undefined): value is string {
  return typeof value === 'string' && YM_RE.test(value);
}

export function monthDiffInclusive(start: string, end: string): number {
  const [sy, sm] = start.split('-').map(Number);
  const [ey, em] = end.split('-').map(Number);
  return (ey - sy) * 12 + (em - sm) + 1;
}

/** Shared horizontal coordinate system for both the schedule timeline and cash flow chart. */
export function monthBandGeometry(index: number, count: number, left: number, right: number, width: number) {
  const plotWidth = Math.max(1, width - left - right);
  const safeCount = Math.max(1, count);
  const slotWidth = plotWidth / safeCount;
  const x0 = left + slotWidth * index;
  const x1 = left + slotWidth * (index + 1);
  const center = (x0 + x1) / 2;
  const barWidth = Math.max(2, Math.min(28, slotWidth * 0.62));
  return { x0, x1, center, slotWidth, barWidth };
}

/** Reduce axis-label density for long project periods without removing underlying monthly observations. */
export function selectAxisLabelIndices(count: number, maxLabels = 8): number[] {
  if (count <= 0) return [];
  if (count === 1) return [0];
  if (count <= maxLabels) return Array.from({ length: count }, (_, i) => i);
  const step = Math.ceil((count - 1) / (maxLabels - 1));
  const indices: number[] = [];
  for (let i = 0; i < count; i += step) indices.push(i);
  const last = count - 1;
  if (indices[indices.length - 1] !== last) {
    if (last - indices[indices.length - 1] < Math.max(1, Math.floor(step * 0.55))) {
      indices[indices.length - 1] = last;
    } else {
      indices.push(last);
    }
  }
  return indices;
}

export function formatMonthAxisLabel(ym: string, compact: boolean): string {
  if (!compact || ym.length !== 7) return ym;
  return `${ym.slice(2, 4)}.${ym.slice(5, 7)}`;
}

function parseWeightPct(raw: string | null | undefined): number | null {
  if (raw == null) return null;
  const trimmed = String(raw).trim();
  if (!trimmed || trimmed.startsWith('invalid:')) return null;
  if (!/^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(trimmed)) return null;
  return Number((Number(trimmed) * 100).toFixed(4));
}

function parseOptionalInt(raw: string | null | undefined): number | null {
  if (raw == null) return null;
  const trimmed = String(raw).trim();
  if (!trimmed || !/^\d+$/.test(trimmed)) return null;
  const n = Number(trimmed);
  return Number.isSafeInteger(n) ? n : null;
}

function buildScheduleTimeline(
  months: string[],
  values: Record<string, string> | null,
  requestSchedule?: { construction_start?: string | null; construction_end?: string | null; sale_start?: string | null },
): ScheduleTimelineModel {
  if (months.length === 0) {
    return { projectDuration: null, constructionDuration: null, saleStart: null };
  }
  const first = months[0];
  const last = months[months.length - 1];
  const projectDuration: ScheduleInterval = {
    start: first,
    end: last,
    startIdx: 0,
    endIdx: months.length - 1,
    monthsCount: months.length,
    clippedStart: false,
    clippedEnd: false,
  };

  const cStart = values ? values.construction_start : (requestSchedule?.construction_start ?? '');
  const cEnd = values ? values.construction_end : (requestSchedule?.construction_end ?? '');
  let constructionDuration: ScheduleInterval | null = null;
  if (isValidYearMonth(cStart) && isValidYearMonth(cEnd) && cStart <= cEnd) {
    if (cEnd >= first && cStart <= last) {
      const clippedStart = cStart < first;
      const clippedEnd = cEnd > last;
      const startIdx = clippedStart ? 0 : months.indexOf(cStart);
      const endIdx = clippedEnd ? months.length - 1 : months.indexOf(cEnd);
      if (startIdx >= 0 && endIdx >= startIdx) {
        constructionDuration = {
          start: cStart,
          end: cEnd,
          startIdx,
          endIdx,
          monthsCount: monthDiffInclusive(cStart, cEnd),
          clippedStart,
          clippedEnd,
        };
      }
    }
  }

  const saleMonth = values ? values.sale_start : (requestSchedule?.sale_start ?? '');
  let saleStart: ScheduleMilestone | null = null;
  if (isValidYearMonth(saleMonth)) {
    const idx = months.indexOf(saleMonth);
    if (idx >= 0) saleStart = { month: saleMonth, idx };
  }

  return { projectDuration, constructionDuration, saleStart };
}

function buildAllocationSeries(months: string[], draft: ScheduleDraft | null): {
  points: AllocationPreviewPoint[];
  hasAnyInput: boolean;
  meta: NonNullable<CashFlowWorkspaceModel['allocationMeta']>;
} {
  const usingInstallments = draft?.payments !== undefined;
  const receiptSource: 'weights' | 'installments' = usingInstallments ? 'installments' : 'weights';

  const installmentByMonth = new Map<string, number>();
  if (usingInstallments && draft?.payments) {
    for (const row of draft.payments) {
      if (!isValidYearMonth(row.month) || !months.includes(row.month)) continue;
      const bps = parseOptionalInt(row.bps);
      if (bps == null || bps <= 0 || bps > 10000) continue;
      installmentByMonth.set(row.month, (installmentByMonth.get(row.month) ?? 0) + bps);
    }
  }

  let hasAnyInput = false;
  let receiptSum = 0;
  let receiptCount = 0;
  let paymentSum = 0;
  let paymentCount = 0;
  let hasMissingReceipt = false;
  let hasMissingPayment = false;

  const points: AllocationPreviewPoint[] = months.map(m => {
    let receiptPct: number | null = null;
    if (usingInstallments) {
      const bps = installmentByMonth.get(m);
      if (bps !== undefined) {
        receiptPct = Number((bps / 100).toFixed(4));
      }
    } else {
      receiptPct = parseWeightPct(draft?.values[`receipt.${m}`]);
    }
    const paymentPct = parseWeightPct(draft?.values[`payment.${m}`]);
    const interestInput = parseOptionalInt(draft?.values[`${m}.interest_paid`]);
    const feesInput = parseOptionalInt(draft?.values[`${m}.fees_paid`]);

    if (receiptPct !== null) {
      hasAnyInput = true;
      receiptSum += receiptPct;
      receiptCount += 1;
    } else if (!usingInstallments) {
      hasMissingReceipt = true;
    }

    if (paymentPct !== null) {
      hasAnyInput = true;
      paymentSum += paymentPct;
      paymentCount += 1;
    } else {
      hasMissingPayment = true;
    }

    return {
      month: m,
      receiptPct,
      paymentPct,
      receiptSource,
      interestInput,
      feesInput,
    };
  });

  if (usingInstallments && installmentByMonth.size === 0) {
    hasMissingReceipt = true;
  }

  return {
    points,
    hasAnyInput,
    meta: {
      receiptSource,
      receiptTotalPct: receiptCount > 0 ? Number(receiptSum.toFixed(2)) : null,
      paymentTotalPct: paymentCount > 0 ? Number(paymentSum.toFixed(2)) : null,
      hasMissingReceipt,
      hasMissingPayment,
    },
  };
}

function computeReadiness(request: ReviewRequest | null, draft: ScheduleDraft | null, failed: boolean): CashFlowReadiness {
  const context = request ? scheduleContext(request) : null;
  const activeDraft = draft ?? (context ? scheduleDraft(context) : null);
  const months = activeDraft?.months ?? [];
  const weightsValid = (key: 'receipt' | 'payment') => {
    if (months.length === 0 || !activeDraft) return false;
    let sum = 0;
    for (const m of months) {
      const raw = (activeDraft.values[`${key}.${m}`] ?? '').trim();
      if (!raw || !/^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(raw)) return false;
      sum += Number(raw);
    }
    return Math.abs(sum - 1) < 0.0000001;
  };
  const payments = activeDraft?.payments;
  const saleReady = payments !== undefined
    ? payments.length > 0 &&
      payments.every(row => months.includes(row.month) && /^\d+$/.test(row.bps) && Number(row.bps) > 0) &&
      payments.reduce((acc, row) => acc + Number(row.bps), 0) === 10000
    : weightsValid('receipt');
  const scheduleReady = !!context && saleReady && weightsValid('payment');
  const financeReady = !!activeDraft && months.length > 0 &&
    activeDraft.interestMode === 'explicit_schedule' &&
    (activeDraft.costMode === 'monthly' || activeDraft.costMode === undefined) &&
    (activeDraft.values.opening_cash ?? '').trim() !== '' &&
    months.every(m => (activeDraft.values[`${m}.fees_paid`] ?? '').trim() !== '' &&
      (activeDraft.values[`${m}.interest_paid`] ?? '').trim() !== '');
  return { contextSupported: !!context, scheduleReady, financeReady, failed };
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
  const requestSchedule = (request as { project_schedule?: { construction_start?: string | null; construction_end?: string | null; sale_start?: string | null } } | null)?.project_schedule;

  const fullResult = reviewState.currentResult(session);
  const scopedResult = fullResult ? null : reviewState.currentScopedResult(session);
  const historicalResult = historicalSession ? reviewState.currentResult(historicalSession) : null;
  const failed = !!session?.view.calculation_error || session?.view.calculation_status === 'calculation_failed';

  const isStale = scheduleDirty ||
    session?.view.calculation_state === 'stale' ||
    session?.view.calculation_status === 'recalculation_required' ||
    (!fullResult && !scopedResult && !!historicalResult);

  const staleReason = scheduleDirty
    ? '적용되지 않은 일정·배분 변경이 있습니다. 조건 적용 후 자금수지를 재산정하세요.'
    : isStale
      ? '입력이 변경되어 재산정이 필요합니다. 현재 조건으로 자금수지를 다시 산정하세요.'
      : null;

  const readiness = computeReadiness(request, activeDraft, failed);

  // 1. Completed monetary calculation (only when current and not stale)
  if (fullResult && !isStale) {
    const months = fullResult.periods.map(p => p.month);
    const shortage = liquiditySummary(fullResult.periods);
    const monetarySeries: MonetaryCashFlowPoint[] = fullResult.periods.map(p => {
      const rawFees = (p as Record<string, unknown>).fees_paid;
      const feesPaid = typeof rawFees === 'number' && Number.isSafeInteger(rawFees) ? rawFees : null;
      const interestPaid = Number.isSafeInteger(p.interest_paid) ? p.interest_paid : null;
      const hasFinancingCost = interestPaid !== null || feesPaid !== null;
      const financingOutflow = (interestPaid ?? 0) + (feesPaid ?? 0);
      return {
        month: p.month,
        receipts: p.receipts,
        constructionPayments: p.payments,
        interestPaid,
        feesPaid,
        financingOutflow,
        hasFinancingCost,
        cumulativeBalance: signedBalance(p),
        cashDeficit: p.cash_deficit,
        isMaxShortfall: shortage.maximum > 0 && shortage.peak === p.month,
      };
    });

    const summaryMetrics: CashFlowSummaryMetric[] = [
      { key: 'revenue', label: '총 수납액', value: fullResult.economics.revenue, sublabel: '일반분양 수입 기준' },
      { key: 'payments', label: '총 지급액', value: fullResult.economics.cost_before_finance, sublabel: '직접공사비 기준' },
      { key: 'finance_cost', label: '금융비용', value: fullResult.economics.finance_cost, sublabel: '이자·수수료 합계' },
      {
        key: 'max_shortfall',
        label: '최대 자금 부족액',
        value: fullResult.maximum_cash_deficit,
        sublabel: shortage.maximum > 0 && shortage.peak ? `${shortage.peak} 발생` : '부족 없음',
        isDeficit: fullResult.maximum_cash_deficit > 0,
      },
    ];

    return {
      state: 'calculated_monetary',
      isStale: false,
      staleReason: null,
      hasHistoricalResult: !!historicalResult,
      months,
      schedule: buildScheduleTimeline(months, activeDraft?.values ?? null, requestSchedule),
      summaryMetrics,
      monetarySeries,
      allocationSeries: [],
      allocationMeta: null,
      maxShortfallMonth: shortage.peak,
      maxShortfallAmount: shortage.maximum,
      limitations: [],
      readiness,
    };
  }

  // 2. Partial pre-financing calculation (only when current and not stale)
  const preFlow = scopedResult?.project_cash_flow ?? [];
  if (scopedResult && preFlow.length > 0 && !isStale) {
    const months = preFlow.map(row => row.month);
    const maxShortfall = scopedResult.pre_financing_summary?.maximum_cash_shortfall ??
      Math.max(0, ...preFlow.map(r => r.cash_shortfall ?? Math.max(0, -r.cumulative_project_cf)));
    const maxShortfallMonth = scopedResult.pre_financing_summary?.max_shortfall_month ??
      (maxShortfall > 0
        ? (preFlow.find(r => (r.cash_shortfall ?? Math.max(0, -r.cumulative_project_cf)) === maxShortfall)?.month ?? null)
        : null);

    const monetarySeries: MonetaryCashFlowPoint[] = preFlow.map(row => {
      const deficit = row.cash_shortfall ?? Math.max(0, -row.cumulative_project_cf);
      return {
        month: row.month,
        receipts: row.receipts,
        constructionPayments: row.payments,
        interestPaid: null,
        feesPaid: null,
        financingOutflow: 0,
        hasFinancingCost: false,
        cumulativeBalance: row.cumulative_project_cf,
        cashDeficit: deficit,
        isMaxShortfall: maxShortfall > 0 && maxShortfallMonth === row.month,
      };
    });

    const metrics = scopedResult.scoped_metrics ?? {};
    const rev = typeof metrics.revenue === 'number' ? metrics.revenue : null;
    const cost = typeof metrics.cost_before_finance === 'number' ? metrics.cost_before_finance : null;
    const fin = typeof metrics.finance_cost === 'number' ? metrics.finance_cost : null;

    const summaryMetrics: CashFlowSummaryMetric[] = [
      { key: 'revenue', label: '총 수납액', value: rev, sublabel: '일반분양 수입 기준' },
      { key: 'payments', label: '총 지급액', value: cost, sublabel: '직접공사비 기준' },
      { key: 'finance_cost', label: '금융비용', value: fin, sublabel: fin == null ? '금융 전 산정 · 미반영' : '가정 범위' },
      {
        key: 'max_shortfall',
        label: '최대 자금 부족액',
        value: scopedResult.pre_financing_summary?.maximum_cash_shortfall ?? null,
        sublabel: maxShortfall > 0 && maxShortfallMonth ? `${maxShortfallMonth} 발생 · 금융 전` : '부족 없음 · 금융 전',
        isDeficit: maxShortfall > 0,
      },
    ];

    return {
      state: 'partial_monetary',
      isStale: false,
      staleReason: null,
      hasHistoricalResult: !!historicalResult,
      months,
      schedule: buildScheduleTimeline(months, activeDraft?.values ?? null, requestSchedule),
      summaryMetrics,
      monetarySeries,
      allocationSeries: [],
      allocationMeta: null,
      maxShortfallMonth,
      maxShortfallAmount: maxShortfall,
      limitations: [
        '금융비용 전 자금수지입니다. 기초 현금과 월별 이자·수수료는 반영되지 않았습니다.',
      ],
      readiness,
    };
  }

  // 3. Pre-calculation or stale input states: use live draft / applied months
  const months = activeDraft?.months ?? [];
  if (months.length === 0) {
    return {
      state: 'no_horizon',
      isStale,
      staleReason,
      hasHistoricalResult: !!historicalResult,
      months: [],
      schedule: { projectDuration: null, constructionDuration: null, saleStart: null },
      summaryMetrics: [],
      monetarySeries: [],
      allocationSeries: [],
      allocationMeta: null,
      maxShortfallMonth: null,
      maxShortfallAmount: 0,
      limitations: [],
      readiness,
    };
  }

  const schedule = buildScheduleTimeline(months, activeDraft?.values ?? null, requestSchedule);
  const allocation = buildAllocationSeries(months, activeDraft);

  if (allocation.hasAnyInput) {
    return {
      state: 'allocation_preview',
      isStale,
      staleReason,
      hasHistoricalResult: !!historicalResult,
      months,
      schedule,
      summaryMetrics: [],
      monetarySeries: [],
      allocationSeries: allocation.points,
      allocationMeta: allocation.meta,
      maxShortfallMonth: null,
      maxShortfallAmount: 0,
      limitations: [
        '월별 수납·지급 배분 비중(%) 미리보기입니다. 금액 단위 자금수지는 조건 적용 및 산정 후 표시됩니다.',
      ],
      readiness,
    };
  }

  return {
    state: 'schedule_only',
    isStale,
    staleReason,
    hasHistoricalResult: !!historicalResult,
    months,
    schedule,
    summaryMetrics: [],
    monetarySeries: [],
    allocationSeries: [],
    allocationMeta: null,
    maxShortfallMonth: null,
    maxShortfallAmount: 0,
    limitations: [],
    readiness,
  };
}
