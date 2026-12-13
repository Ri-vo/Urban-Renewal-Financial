import type { ReviewRequest } from '../../contracts';
import { displayEok, exactWon, groupedDecimal } from '../finance/money-format';

export interface AssumptionDiffRow {
  key: string;
  label: string;
  kind: 'input' | 'reference';
  baseline: string;
  alternative: string;
  delta: string;
  baselineTitle?: string;
  alternativeTitle?: string;
  deltaTitle?: string;
}

export type AssumptionDiffResult =
  | { state: 'unverified'; rows: [] }
  | { state: 'verified'; source: 'comparison' | 'preview'; rows: AssumptionDiffRow[] };

export interface QuantitySnapshot {
  total_gfa_m2?: number | string | null;
  construction_basis_area_m2?: number | string | null;
  building_footprint_m2?: number | string | null;
  general_sale_units?: number | string | null;
}

/** Format an integer KRW value in 억 원 for comparison tables/cards (never renders missing as 0). */
export function formatComparisonEok(value: number | null): string {
  if (value === null || !Number.isSafeInteger(value)) return '—';
  if (value === 0) return '0';
  return displayEok(value);
}

/** Format a signed KRW delta in 억 원 (0 stays 0, missing stays —). */
export function formatComparisonDelta(value: number | null): string {
  if (value === null || !Number.isSafeInteger(value)) return '—';
  if (value === 0) return '0';
  const formatted = displayEok(value);
  return value > 0 ? `+${formatted}` : formatted;
}

/** Exact KRW tooltip for a numeric value or delta. */
export function formatExactWonTooltip(value: number | null, signed = false): string | undefined {
  if (value === null || !Number.isSafeInteger(value)) return undefined;
  if (signed && value > 0) return `+${exactWon(value)}`;
  return exactWon(value);
}

function toFiniteNumber(raw: unknown): number | null {
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null;
  if (typeof raw === 'string' && raw.trim() !== '') {
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function formatNumericDelta(base: number | null, alt: number | null, unit: string, maxDecimals = 2): string {
  if (base === null || alt === null) return '—';
  const diff = alt - base;
  if (Math.abs(diff) < 1e-9) return `0${unit}`;
  const sign = diff > 0 ? '+' : '−';
  const formattedAbs = Math.abs(diff).toLocaleString('ko-KR', { maximumFractionDigits: maxDecimals });
  if (base > 0) {
    const pct = (diff / base) * 100;
    const pctSign = pct > 0 ? '+' : '−';
    return `${sign}${formattedAbs}${unit} (${pctSign}${Math.abs(pct).toFixed(1)}%)`;
  }
  return `${sign}${formattedAbs}${unit}`;
}

function formatWonAmountCell(value: number | null): { text: string; title?: string } {
  if (value === null) return { text: '미확인' };
  const intVal = Math.round(value);
  if (!Number.isSafeInteger(intVal)) return { text: `${groupedDecimal(value)}원` };
  if (intVal === 0) return { text: '0원', title: '0원' };
  if (Math.abs(intVal) >= 1e6) {
    return { text: `${displayEok(intVal)}억 원`, title: exactWon(intVal) };
  }
  return { text: exactWon(intVal), title: exactWon(intVal) };
}

function formatWonDeltaCell(base: number | null, alt: number | null): { text: string; title?: string } {
  if (base === null || alt === null) return { text: '—' };
  const diff = Math.round(alt - base);
  if (!Number.isSafeInteger(diff)) return { text: '—' };
  if (diff === 0) return { text: '0원', title: '0원' };
  const sign = diff > 0 ? '+' : '';
  const pct = base > 0 ? ` (${diff > 0 ? '+' : '−'}${Math.abs(((alt - base) / base) * 100).toFixed(1)}%)` : '';
  if (Math.abs(diff) >= 1e6) {
    return {
      text: `${sign}${displayEok(diff)}억 원${pct}`,
      title: `${diff > 0 ? '+' : ''}${exactWon(diff)}`,
    };
  }
  return {
    text: `${sign}${exactWon(diff)}${pct}`,
    title: `${diff > 0 ? '+' : ''}${exactWon(diff)}`,
  };
}

function formatArea(value: number | null): string {
  if (value === null) return '미확인';
  return `${value.toLocaleString('ko-KR', { maximumFractionDigits: 2 })}㎡`;
}

function basisLabel(basis: unknown): string {
  if (basis === 'total_gfa_m2') return '총연면적 기준';
  if (basis === 'explicit') return '별도 기준면적';
  return '미확인';
}

function vatBasisLabel(vat: unknown): string {
  if (vat === 'included') return '부가세 포함';
  if (vat === 'excluded') return '부가세 별도';
  return '미확인';
}

function includesFinanceLabel(value: unknown): string {
  if (value === true) return '금융비 포함';
  if (value === false) return '금융비 별도(미포함)';
  return '미확인';
}

function formatPeriodRange(periods: unknown): { text: string; count: number | null } {
  if (!Array.isArray(periods) || periods.length === 0) return { text: '미확인', count: null };
  const months = periods.filter((m): m is string => typeof m === 'string' && m.length > 0);
  if (!months.length) return { text: '미확인', count: null };
  const first = months[0];
  const last = months[months.length - 1];
  return {
    text: first === last ? `${first} (1개월)` : `${first} ~ ${last} (${months.length}개월)`,
    count: months.length,
  };
}

function monthDiff(start: string, end: string): number | null {
  const m1 = /^(\d{4})-(\d{2})$/.exec(start);
  const m2 = /^(\d{4})-(\d{2})$/.exec(end);
  if (!m1 || !m2) return null;
  const count = (Number(m2[1]) - Number(m1[1])) * 12 + (Number(m2[2]) - Number(m1[2])) + 1;
  return count > 0 ? count : null;
}

function formatConstructionPeriod(schedule: Record<string, unknown> | null): { text: string; count: number | null } {
  const start = typeof schedule?.construction_start === 'string' && schedule.construction_start ? schedule.construction_start : null;
  const end = typeof schedule?.construction_end === 'string' && schedule.construction_end ? schedule.construction_end : null;
  if (!start || !end) return { text: '미확인', count: null };
  const count = monthDiff(start, end);
  return {
    text: count ? `${start} ~ ${end} (${count}개월)` : `${start} ~ ${end}`,
    count,
  };
}

interface PriceRowItem {
  row_id?: string;
  type_id?: string;
  floor?: string;
  units?: number | null;
  price_krw?: number | null;
}

function extractPriceRows(req: ReviewRequest): PriceRowItem[] {
  const raw = (req.scenario as Record<string, unknown>).price_rows;
  if (!Array.isArray(raw)) return [];
  return raw.filter((item): item is PriceRowItem => !!item && typeof item === 'object');
}

function extractConstructionTotal(req: ReviewRequest): number | null {
  const record = asRecord((req as Record<string, unknown>).p33_construction_total);
  return record ? toFiniteNumber(record.value) : null;
}

function extractOpeningCash(req: ReviewRequest): number | null {
  const finOpening = asRecord(req.finance.opening_cash);
  const fromFin = finOpening ? toFiniteNumber(finOpening.value) : null;
  if (fromFin !== null) return fromFin;
  return toFiniteNumber((req.scenario as Record<string, unknown>).opening_cash_krw);
}

function extractFinanceCostAssumption(req: ReviewRequest): { text: string; numeric: number | null; title?: string } {
  const assumption = asRecord(req.finance.cost_assumption);
  const mode = typeof assumption?.mode === 'string' ? assumption.mode : null;
  if (mode === 'excluded') return { text: '검토 범위 제외', numeric: null };
  if (mode === 'unknown') return { text: '미확인', numeric: null };
  if (mode === 'total') {
    const total = toFiniteNumber(asRecord(assumption?.total)?.value);
    const cell = formatWonAmountCell(total);
    return { text: total !== null ? `총액 가정 ${cell.text}` : '총액 가정 (미확인)', numeric: total, title: cell.title };
  }
  if (mode === 'range') {
    const lower = toFiniteNumber(asRecord(assumption?.lower)?.value);
    const upper = toFiniteNumber(asRecord(assumption?.upper)?.value);
    const loCell = formatWonAmountCell(lower);
    const hiCell = formatWonAmountCell(upper);
    return { text: `범위 가정 (${loCell.text} ~ ${hiCell.text})`, numeric: null };
  }
  // Check explicit monthly schedule sum
  const schedule = req.finance.schedule;
  if (Array.isArray(schedule) && schedule.length > 0) {
    let total = 0;
    let hasAny = false;
    let allKnown = true;
    for (const item of schedule) {
      const row = asRecord(item);
      const interest = toFiniteNumber(asRecord(row?.interest_paid)?.value);
      const fees = toFiniteNumber(asRecord(row?.fees_paid)?.value);
      if (interest !== null || fees !== null) hasAny = true;
      if (interest === null || fees === null) {
        allKnown = false;
      } else {
        total += interest + fees;
      }
    }
    if (allKnown && hasAny) {
      const cell = formatWonAmountCell(total);
      return { text: `월별 일정 합계 ${cell.text}`, numeric: total, title: cell.title };
    }
    if (hasAny) return { text: '월별 명시 일정 (일부 입력)', numeric: null };
  }
  return { text: '미확인', numeric: null };
}

function extractReferenceRateBps(req: ReviewRequest): number | null {
  const loan = asRecord(req.finance.loan);
  const rateObj = asRecord(loan?.annual_rate_bps);
  const fromFin = rateObj ? toFiniteNumber(rateObj.value) : toFiniteNumber(loan?.annual_rate_bps);
  if (fromFin !== null) return fromFin;
  const scFin = asRecord((req.scenario as Record<string, unknown>).finance);
  const scLoan = asRecord(scFin?.loan);
  return toFiniteNumber(asRecord(scLoan?.annual_rate_bps)?.value ?? scLoan?.annual_rate_bps);
}

function extractLoanNoteSummary(req: ReviewRequest): string {
  const loan = asRecord(req.finance.loan);
  if (!loan) return '미확인';
  const parts = [loan.facility_id, loan.borrower_id, loan.purpose, loan.terms_note]
    .filter((v): v is string => typeof v === 'string' && v.trim() !== '');
  return parts.length ? parts.join(' · ') : '미확인';
}

const IGNORED_PATH_PREFIXES = [
  'plan.version',
  'scenario.version',
  'scenario.plan_version',
];

const REFERENCE_ONLY_PATHS = new Set([
  'finance.loan.annual_rate_bps',
  'scenario.finance.loan.annual_rate_bps',
  'finance.loan.facility_id',
  'finance.loan.borrower_id',
  'finance.loan.purpose',
  'finance.loan.terms_note',
  'budget.scope_note',
]);

function isCoveredPath(path: string, coveredPrefixes: Set<string>): boolean {
  if (IGNORED_PATH_PREFIXES.includes(path)) return true;
  for (const prefix of coveredPrefixes) {
    if (path === prefix || path.startsWith(prefix + '.') || path.startsWith(prefix + '[')) return true;
  }
  return false;
}

function fallbackGroupLabel(path: string): { key: string; label: string; kind: 'input' | 'reference' } {
  if (REFERENCE_ONLY_PATHS.has(path) || path.startsWith('finance.loan.annual_rate_bps') || path.startsWith('scenario.finance.loan.annual_rate_bps')) {
    return { key: 'ref_loan_meta', label: '참고 금융 메타정보', kind: 'reference' };
  }
  if (path.includes('.note') || path.includes('.as_of') || path.includes('.source_ref') || path.startsWith('budget.base_evidence.')) {
    if (path.endsWith('.vat_basis')) return { key: 'other_vat', label: '부가세 기준 가정', kind: 'input' };
    return { key: 'ref_evidence_meta', label: '근거 출처·기준일 메타정보', kind: 'reference' };
  }
  if (path.startsWith('plan.')) {
    return { key: 'other_plan', label: '기타 개발안 물량·면적 조건', kind: 'input' };
  }
  if (path.startsWith('finance.')) {
    return { key: 'other_finance', label: '기타 자금조달·금융 조건', kind: 'input' };
  }
  if (path.startsWith('budget.')) {
    return { key: 'other_budget', label: '기타 사업비·수입 항목', kind: 'input' };
  }
  return { key: 'other_scenario', label: '기타 시나리오 가정', kind: 'input' };
}

/**
 * Derive read-only changed assumptions between baseline and alternative.
 * Only differing assumptions are returned; missing values are never coerced to 0.
 */
export function buildAssumptionDiff({
  baselineRequest,
  alternativeRequest,
  baselineQuantity,
  alternativeQuantity,
  changedInputPaths,
}: {
  baselineRequest: ReviewRequest | null;
  alternativeRequest: ReviewRequest | null;
  baselineQuantity?: QuantitySnapshot | null;
  alternativeQuantity?: QuantitySnapshot | null;
  changedInputPaths?: readonly string[] | null;
}): AssumptionDiffResult {
  if (!baselineRequest || !alternativeRequest) {
    return { state: 'unverified', rows: [] };
  }

  const rows: AssumptionDiffRow[] = [];
  const coveredPrefixes = new Set<string>();

  // 1. Construction unit cost (원/㎡)
  const baseRate = toFiniteNumber((baselineRequest.scenario as Record<string, unknown>).construction_rate_krw_m2);
  const altRate = toFiniteNumber((alternativeRequest.scenario as Record<string, unknown>).construction_rate_krw_m2);
  if (baseRate !== altRate) {
    coveredPrefixes.add('scenario.construction_rate_krw_m2');
    rows.push({
      key: 'construction_rate',
      label: '공사비 단가',
      kind: 'input',
      baseline: baseRate !== null ? `${baseRate.toLocaleString('ko-KR')}원/㎡` : '미확인',
      alternative: altRate !== null ? `${altRate.toLocaleString('ko-KR')}원/㎡` : '미확인',
      delta: formatNumericDelta(baseRate, altRate, '원/㎡', 0),
    });
  }

  // 2. Direct construction total assumption (p33_construction_total)
  const baseConstTotal = extractConstructionTotal(baselineRequest);
  const altConstTotal = extractConstructionTotal(alternativeRequest);
  if (baseConstTotal !== altConstTotal) {
    coveredPrefixes.add('p33_construction_total');
    const bCell = formatWonAmountCell(baseConstTotal);
    const aCell = formatWonAmountCell(altConstTotal);
    const dCell = formatWonDeltaCell(baseConstTotal, altConstTotal);
    rows.push({
      key: 'construction_total',
      label: '직접공사비 총액 가정',
      kind: 'input',
      baseline: bCell.text,
      alternative: aCell.text,
      delta: dCell.text,
      baselineTitle: bCell.title,
      alternativeTitle: aCell.title,
      deltaTitle: dCell.title,
    });
  }

  // 3. Construction basis method
  const baseBasis = (baselineRequest.plan as Record<string, unknown>).construction_basis;
  const altBasis = (alternativeRequest.plan as Record<string, unknown>).construction_basis;
  if (baseBasis !== altBasis) {
    coveredPrefixes.add('plan.construction_basis');
    rows.push({
      key: 'construction_basis',
      label: '공사비 산정 기준',
      kind: 'input',
      baseline: basisLabel(baseBasis),
      alternative: basisLabel(altBasis),
      delta: '변경',
    });
  }

  // 4. Construction basis area (㎡)
  const baseBasisArea = toFiniteNumber(
    (baselineRequest.plan as Record<string, unknown>).construction_basis_area_m2 ?? baselineQuantity?.construction_basis_area_m2,
  );
  const altBasisArea = toFiniteNumber(
    (alternativeRequest.plan as Record<string, unknown>).construction_basis_area_m2 ?? alternativeQuantity?.construction_basis_area_m2,
  );
  if (baseBasisArea !== altBasisArea) {
    coveredPrefixes.add('plan.construction_basis_area_m2');
    rows.push({
      key: 'construction_basis_area',
      label: '공사비 기준면적',
      kind: 'input',
      baseline: formatArea(baseBasisArea),
      alternative: formatArea(altBasisArea),
      delta: formatNumericDelta(baseBasisArea, altBasisArea, '㎡', 2),
    });
  }

  // 5. Total GFA (㎡)
  const baseAreas = asRecord((baselineRequest.plan as Record<string, unknown>).areas);
  const altAreas = asRecord((alternativeRequest.plan as Record<string, unknown>).areas);
  const baseGfa = toFiniteNumber(baseAreas?.observed_total_gfa_m2 ?? baselineQuantity?.total_gfa_m2);
  const altGfa = toFiniteNumber(altAreas?.observed_total_gfa_m2 ?? alternativeQuantity?.total_gfa_m2);
  if (baseGfa !== altGfa) {
    coveredPrefixes.add('plan.areas.observed_total_gfa_m2');
    rows.push({
      key: 'total_gfa',
      label: '총연면적',
      kind: 'input',
      baseline: formatArea(baseGfa),
      alternative: formatArea(altGfa),
      delta: formatNumericDelta(baseGfa, altGfa, '㎡', 2),
    });
  }

  // 6. Building footprint (㎡)
  const baseFootprint = toFiniteNumber(baseAreas?.building_footprint_m2 ?? baselineQuantity?.building_footprint_m2);
  const altFootprint = toFiniteNumber(altAreas?.building_footprint_m2 ?? alternativeQuantity?.building_footprint_m2);
  if (baseFootprint !== altFootprint) {
    coveredPrefixes.add('plan.areas.building_footprint_m2');
    rows.push({
      key: 'building_footprint',
      label: '건축면적',
      kind: 'input',
      baseline: formatArea(baseFootprint),
      alternative: formatArea(altFootprint),
      delta: formatNumericDelta(baseFootprint, altFootprint, '㎡', 2),
    });
  }

  // 7. General-sale units (세대)
  const baseAlloc = asRecord((baselineRequest.plan as Record<string, unknown>).allocations);
  const altAlloc = asRecord((alternativeRequest.plan as Record<string, unknown>).allocations);
  const baseUnits = toFiniteNumber(baseAlloc?.general_sale ?? baselineQuantity?.general_sale_units);
  const altUnits = toFiniteNumber(altAlloc?.general_sale ?? alternativeQuantity?.general_sale_units);
  if (baseUnits !== altUnits) {
    coveredPrefixes.add('plan.allocations.general_sale');
    rows.push({
      key: 'general_sale_units',
      label: '일반분양 세대수',
      kind: 'input',
      baseline: baseUnits !== null ? `${baseUnits.toLocaleString('ko-KR')}세대` : '미확인',
      alternative: altUnits !== null ? `${altUnits.toLocaleString('ko-KR')}세대` : '미확인',
      delta: formatNumericDelta(baseUnits, altUnits, '세대', 0),
    });
  }

  // 8. General-sale prices (scenario.price_rows)
  const basePrices = extractPriceRows(baselineRequest);
  const altPrices = extractPriceRows(alternativeRequest);
  if (JSON.stringify(basePrices) !== JSON.stringify(altPrices)) {
    coveredPrefixes.add('scenario.price_rows');
    const rowIds = [...new Set([...basePrices, ...altPrices].map((r, i) => r.row_id ?? r.type_id ?? String(i)))];
    const changedPriceRows: Array<{ id: string; label: string; b: number | null; a: number | null }> = [];
    for (let i = 0; i < rowIds.length; i++) {
      const id = rowIds[i];
      const bRow = basePrices.find((r, idx) => (r.row_id ?? r.type_id ?? String(idx)) === id);
      const aRow = altPrices.find((r, idx) => (r.row_id ?? r.type_id ?? String(idx)) === id);
      const bPrice = toFiniteNumber(bRow?.price_krw);
      const aPrice = toFiniteNumber(aRow?.price_krw);
      if (bPrice !== aPrice) {
        const typeLabel = aRow?.type_id ?? bRow?.type_id;
        changedPriceRows.push({
          id,
          label: typeLabel ? `일반분양가 · ${typeLabel}` : '일반분양 가격',
          b: bPrice,
          a: aPrice,
        });
      }
    }
    if (changedPriceRows.length > 0 && changedPriceRows.length <= 3) {
      for (const item of changedPriceRows) {
        const bCell = formatWonAmountCell(item.b);
        const aCell = formatWonAmountCell(item.a);
        const dCell = formatWonDeltaCell(item.b, item.a);
        rows.push({
          key: `price_row:${item.id}`,
          label: item.label,
          kind: 'input',
          baseline: bCell.text,
          alternative: aCell.text,
          delta: dCell.text,
          baselineTitle: bCell.title,
          alternativeTitle: aCell.title,
          deltaTitle: dCell.title,
        });
      }
    } else if (changedPriceRows.length > 3) {
      const weightedAvg = (items: PriceRowItem[]) => {
        let sum = 0;
        let units = 0;
        for (const item of items) {
          const p = toFiniteNumber(item.price_krw);
          const u = toFiniteNumber(item.units);
          if (p === null || u === null || u <= 0) return null;
          sum += p * u;
          units += u;
        }
        return units > 0 ? Math.round(sum / units) : null;
      };
      const bAvg = weightedAvg(basePrices);
      const aAvg = weightedAvg(altPrices);
      const bCell = formatWonAmountCell(bAvg);
      const aCell = formatWonAmountCell(aAvg);
      const dCell = formatWonDeltaCell(bAvg, aAvg);
      rows.push({
        key: 'price_rows_avg',
        label: `일반분양 가중평균가 (${changedPriceRows.length}개 항목 변경)`,
        kind: 'input',
        baseline: bCell.text,
        alternative: aCell.text,
        delta: dCell.text,
        baselineTitle: bCell.title,
        alternativeTitle: aCell.title,
        deltaTitle: dCell.title,
      });
    } else {
      rows.push({
        key: 'price_rows_struct',
        label: '일반분양 주택형·물량 구성',
        kind: 'input',
        baseline: `${basePrices.length}개 행`,
        alternative: `${altPrices.length}개 행`,
        delta: '구성 변경',
      });
    }
  }

  // 9. Construction VAT & finance-inclusion semantics
  const baseConstEv = asRecord(asRecord(baselineRequest.budget.base_evidence)?.construction);
  const altConstEv = asRecord(asRecord(alternativeRequest.budget.base_evidence)?.construction);
  if (baseConstEv?.vat_basis !== altConstEv?.vat_basis) {
    coveredPrefixes.add('budget.base_evidence.construction.vat_basis');
    rows.push({
      key: 'construction_vat',
      label: '공사비 부가세 기준',
      kind: 'input',
      baseline: vatBasisLabel(baseConstEv?.vat_basis),
      alternative: vatBasisLabel(altConstEv?.vat_basis),
      delta: '변경',
    });
  }
  const baseCostFin = asRecord(asRecord(baselineRequest.semantic_scope?.cost_finance)?.construction);
  const altCostFin = asRecord(asRecord(alternativeRequest.semantic_scope?.cost_finance)?.construction);
  if (baseCostFin?.includes_finance !== altCostFin?.includes_finance) {
    coveredPrefixes.add('semantic_scope.cost_finance.construction.includes_finance');
    rows.push({
      key: 'construction_includes_finance',
      label: '공사비 금융비 포함 여부',
      kind: 'input',
      baseline: includesFinanceLabel(baseCostFin?.includes_finance),
      alternative: includesFinanceLabel(altCostFin?.includes_finance),
      delta: '변경',
    });
  }

  // 10. Project periods (scenario.periods)
  const basePeriodsRaw = (baselineRequest.scenario as Record<string, unknown>).periods;
  const altPeriodsRaw = (alternativeRequest.scenario as Record<string, unknown>).periods;
  if (JSON.stringify(basePeriodsRaw) !== JSON.stringify(altPeriodsRaw)) {
    coveredPrefixes.add('scenario.periods');
    const bP = formatPeriodRange(basePeriodsRaw);
    const aP = formatPeriodRange(altPeriodsRaw);
    const delta = bP.count !== null && aP.count !== null && bP.count !== aP.count
      ? formatNumericDelta(bP.count, aP.count, '개월', 0)
      : '기간 변경';
    rows.push({
      key: 'project_periods',
      label: '사업기간',
      kind: 'input',
      baseline: bP.text,
      alternative: aP.text,
      delta,
    });
  }

  // 11. Construction period (project_schedule)
  const baseSched = asRecord((baselineRequest as Record<string, unknown>).project_schedule);
  const altSched = asRecord((alternativeRequest as Record<string, unknown>).project_schedule);
  const bConstP = formatConstructionPeriod(baseSched);
  const aConstP = formatConstructionPeriod(altSched);
  if (bConstP.text !== aConstP.text) {
    coveredPrefixes.add('project_schedule.construction_start');
    coveredPrefixes.add('project_schedule.construction_end');
    const delta = bConstP.count !== null && aConstP.count !== null && bConstP.count !== aConstP.count
      ? formatNumericDelta(bConstP.count, aConstP.count, '개월', 0)
      : '기간 변경';
    rows.push({
      key: 'construction_period',
      label: '공사기간',
      kind: 'input',
      baseline: bConstP.text,
      alternative: aConstP.text,
      delta,
    });
  }

  // 12. Receipt & payment schedules
  const hasWeights = (raw: unknown) => Array.isArray(raw) && raw.some(v => v !== null && v !== undefined && String(v).trim() !== '');
  const baseReceipts = (baselineRequest.scenario as Record<string, unknown>).receipt_weights;
  const altReceipts = (alternativeRequest.scenario as Record<string, unknown>).receipt_weights;
  if (JSON.stringify(baseReceipts) !== JSON.stringify(altReceipts)) {
    coveredPrefixes.add('scenario.receipt_weights');
    rows.push({
      key: 'receipt_weights',
      label: '분양대금 수납 일정',
      kind: 'input',
      baseline: hasWeights(baseReceipts) ? '설정됨' : '미설정',
      alternative: hasWeights(altReceipts) ? '설정됨' : '미설정',
      delta: '일정 변경',
    });
  }
  const basePayments = (baselineRequest.scenario as Record<string, unknown>).payment_weights;
  const altPayments = (alternativeRequest.scenario as Record<string, unknown>).payment_weights;
  if (JSON.stringify(basePayments) !== JSON.stringify(altPayments)) {
    coveredPrefixes.add('scenario.payment_weights');
    rows.push({
      key: 'payment_weights',
      label: '공사비 지급 일정',
      kind: 'input',
      baseline: hasWeights(basePayments) ? '설정됨' : '미설정',
      alternative: hasWeights(altPayments) ? '설정됨' : '미설정',
      delta: '일정 변경',
    });
  }

  // 13. Financing cost assumption / schedule
  if (JSON.stringify(baselineRequest.finance.cost_assumption) !== JSON.stringify(alternativeRequest.finance.cost_assumption) ||
      JSON.stringify(baselineRequest.finance.schedule) !== JSON.stringify(alternativeRequest.finance.schedule)) {
    coveredPrefixes.add('finance.cost_assumption');
    coveredPrefixes.add('finance.schedule');
    const bFin = extractFinanceCostAssumption(baselineRequest);
    const aFin = extractFinanceCostAssumption(alternativeRequest);
    const dCell = bFin.numeric !== null && aFin.numeric !== null
      ? formatWonDeltaCell(bFin.numeric, aFin.numeric)
      : { text: '조건 변경', title: undefined };
    rows.push({
      key: 'finance_cost_assumption',
      label: '금융비용 가정',
      kind: 'input',
      baseline: bFin.text,
      alternative: aFin.text,
      delta: dCell.text,
      baselineTitle: bFin.title,
      alternativeTitle: aFin.title,
      deltaTitle: dCell.title,
    });
  }

  // 14. Opening cash
  const baseOpening = extractOpeningCash(baselineRequest);
  const altOpening = extractOpeningCash(alternativeRequest);
  if (baseOpening !== altOpening) {
    coveredPrefixes.add('finance.opening_cash');
    coveredPrefixes.add('scenario.opening_cash_krw');
    const bCell = formatWonAmountCell(baseOpening);
    const aCell = formatWonAmountCell(altOpening);
    const dCell = formatWonDeltaCell(baseOpening, altOpening);
    rows.push({
      key: 'opening_cash',
      label: '기초 현금',
      kind: 'input',
      baseline: bCell.text,
      alternative: aCell.text,
      delta: dCell.text,
      baselineTitle: bCell.title,
      alternativeTitle: aCell.title,
      deltaTitle: dCell.title,
    });
  }

  // 15. Reference-only loan rate (bps)
  const baseRefRate = extractReferenceRateBps(baselineRequest);
  const altRefRate = extractReferenceRateBps(alternativeRequest);
  if (baseRefRate !== altRefRate) {
    coveredPrefixes.add('finance.loan.annual_rate_bps');
    coveredPrefixes.add('scenario.finance.loan.annual_rate_bps');
    const fmtPct = (bps: number | null) => bps !== null ? `${(bps / 100).toFixed(2)}%` : '미확인';
    const delta = baseRefRate !== null && altRefRate !== null
      ? `${altRefRate - baseRefRate > 0 ? '+' : '−'}${(Math.abs(altRefRate - baseRefRate) / 100).toFixed(2)}%p`
      : '—';
    rows.push({
      key: 'ref_annual_rate',
      label: '참고 연 금리',
      kind: 'reference',
      baseline: fmtPct(baseRefRate),
      alternative: fmtPct(altRefRate),
      delta,
    });
  }

  // 16. Reference-only loan metadata
  const baseLoanNote = extractLoanNoteSummary(baselineRequest);
  const altLoanNote = extractLoanNoteSummary(alternativeRequest);
  if (baseLoanNote !== altLoanNote) {
    coveredPrefixes.add('finance.loan.facility_id');
    coveredPrefixes.add('finance.loan.borrower_id');
    coveredPrefixes.add('finance.loan.purpose');
    coveredPrefixes.add('finance.loan.terms_note');
    rows.push({
      key: 'ref_loan_terms',
      label: '참고 금융 약정 정보',
      kind: 'reference',
      baseline: baseLoanNote,
      alternative: altLoanNote,
      delta: '변경',
    });
  }

  // 17. Any remaining server-reported changed_input_paths not covered above
  if (changedInputPaths && changedInputPaths.length > 0) {
    const addedFallbacks = new Set<string>();
    for (const path of changedInputPaths) {
      if (isCoveredPath(path, coveredPrefixes)) continue;
      const group = fallbackGroupLabel(path);
      if (addedFallbacks.has(group.key)) continue;
      addedFallbacks.add(group.key);
      rows.push({
        key: `path:${group.key}`,
        label: group.label,
        kind: group.kind,
        baseline: '기준 조건',
        alternative: '변경 조건',
        delta: '변경',
      });
    }
  }

  return {
    state: 'verified',
    source: changedInputPaths ? 'comparison' : 'preview',
    rows,
  };
}
