import type { ReviewRequest } from '../../contracts';
import { displayEok, exactWon } from '../finance/money-format';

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
  | { state: 'preview'; rows: AssumptionDiffRow[] }
  | { state: 'verified'; rows: AssumptionDiffRow[] };

export function formatComparisonEok(value: number | null): string {
  if (value === null || !Number.isSafeInteger(value)) return '—';
  return value === 0 ? '0' : displayEok(value);
}

export function formatComparisonDelta(value: number | null): string {
  if (value === null || !Number.isSafeInteger(value)) return '—';
  if (value === 0) return '0';
  return (value > 0 ? '+' : '') + displayEok(value);
}

export function formatExactWonTooltip(value: number | null, signed = false): string | undefined {
  if (value === null || !Number.isSafeInteger(value)) return undefined;
  return (signed && value > 0 ? '+' : '') + exactWon(value);
}

function getPath(obj: unknown, path: string): unknown {
  let cur: unknown = obj;
  for (const seg of path.split('.')) {
    if (!cur || typeof cur !== 'object' || Array.isArray(cur)) return undefined;
    cur = (cur as Record<string, unknown>)[seg];
  }
  return cur;
}

function firstValue(obj: unknown, paths: readonly string[]): unknown {
  for (const path of paths) {
    const val = getPath(obj, path);
    if (val !== null && val !== undefined && val !== '') return val;
  }
  return null;
}

function toNum(raw: unknown): number | null {
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null;
  if (typeof raw === 'string' && raw.trim() !== '') {
    const n = Number(raw);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

function fmtNumDelta(a: number | null, b: number | null, unit: string, decimals = 2): string {
  if (a === null || b === null) return '—';
  const diff = b - a;
  if (Math.abs(diff) < 1e-9) return `0${unit}`;
  const sign = diff > 0 ? '+' : '−';
  const abs = Math.abs(diff).toLocaleString('ko-KR', { maximumFractionDigits: decimals });
  const pct = a > 0 ? ` (${diff > 0 ? '+' : '−'}${Math.abs((diff / a) * 100).toFixed(1)}%)` : '';
  return `${sign}${abs}${unit}${pct}`;
}

function fmtWon(n: number, signed = false): string {
  if (n === 0) return '0원';
  const sign = signed && n > 0 ? '+' : '';
  return Math.abs(n) >= 1e6 ? `${sign}${displayEok(n)}억 원` : `${sign}${exactWon(n)}`;
}

function wonCell(value: number | null): { text: string; title?: string } {
  if (value === null) return { text: '미확인' };
  const n = Math.round(value);
  return Number.isSafeInteger(n) ? { text: fmtWon(n), title: exactWon(n) } : { text: '미확인' };
}

function wonDeltaCell(a: number | null, b: number | null): { text: string; title?: string } {
  if (a === null || b === null) return { text: '—' };
  const diff = Math.round(b - a);
  if (!Number.isSafeInteger(diff)) return { text: '—' };
  const pct = diff !== 0 && a > 0 ? ` (${diff > 0 ? '+' : '−'}${Math.abs(((b - a) / a) * 100).toFixed(1)}%)` : '';
  return { text: fmtWon(diff, true) + pct, title: formatExactWonTooltip(diff, true) };
}

type FieldSpec =
  | { kind: 'num'; key: string; label: string; paths: readonly string[]; unit: string; decimals?: number }
  | { kind: 'won'; key: string; label: string; paths: readonly string[]; cover: readonly string[] }
  | { kind: 'enum'; key: string; label: string; path: string; map: Record<string, string> };

const FIELD_SPECS: readonly FieldSpec[] = [
  { kind: 'num', key: 'construction_rate', label: '공사비 단가', paths: ['scenario.construction_rate_krw_m2'], unit: '원/㎡', decimals: 0 },
  { kind: 'won', key: 'construction_total', label: '직접공사비 총액 가정', paths: ['p33_construction_total.value'], cover: ['p33_construction_total'] },
  { kind: 'enum', key: 'construction_basis', label: '공사비 산정 기준', path: 'plan.construction_basis', map: { total_gfa_m2: '총연면적 기준', explicit: '별도 기준면적' } },
  { kind: 'num', key: 'construction_basis_area', label: '공사비 기준면적', paths: ['plan.construction_basis_area_m2'], unit: '㎡' },
  { kind: 'num', key: 'total_gfa', label: '총연면적', paths: ['plan.areas.observed_total_gfa_m2', 'plan.areas.assumed_total_gfa_m2'], unit: '㎡' },
  { kind: 'num', key: 'building_footprint', label: '건축면적', paths: ['plan.areas.building_footprint_m2'], unit: '㎡' },
  { kind: 'num', key: 'general_sale_units', label: '일반분양 세대수', paths: ['plan.allocations.general_sale'], unit: '세대', decimals: 0 },
  { kind: 'enum', key: 'construction_vat', label: '공사비 부가세 기준', path: 'budget.base_evidence.construction.vat_basis', map: { included: '부가세 포함', excluded: '부가세 별도' } },
  { kind: 'enum', key: 'construction_includes_finance', label: '공사비 금융비 포함 여부', path: 'semantic_scope.cost_finance.construction.includes_finance', map: { true: '금융비 포함', false: '금융비 별도(미포함)' } },
  { kind: 'won', key: 'opening_cash', label: '기초 현금', paths: ['finance.opening_cash.value', 'scenario.opening_cash_krw'], cover: ['finance.opening_cash', 'scenario.opening_cash_krw'] },
];

function fmtRange(months: readonly string[]): { text: string; count: number | null } {
  if (!months.length) return { text: '미확인', count: null };
  const first = months[0], last = months[months.length - 1];
  return { text: first === last ? `${first} (1개월)` : `${first} ~ ${last} (${months.length}개월)`, count: months.length };
}

function fmtConstructionRange(req: ReviewRequest): { text: string; count: number | null } {
  const s = getPath(req, 'project_schedule.construction_start');
  const e = getPath(req, 'project_schedule.construction_end');
  if (typeof s !== 'string' || !s || typeof e !== 'string' || !e) return { text: '미확인', count: null };
  const m1 = /^(\d{4})-(\d{2})$/.exec(s), m2 = /^(\d{4})-(\d{2})$/.exec(e);
  const count = m1 && m2 ? (Number(m2[1]) - Number(m1[1])) * 12 + (Number(m2[2]) - Number(m1[2])) + 1 : null;
  return { text: count && count > 0 ? `${s} ~ ${e} (${count}개월)` : `${s} ~ ${e}`, count: count && count > 0 ? count : null };
}

function fmtCostAssumption(req: ReviewRequest): { text: string; numeric: number | null; title?: string } {
  const mode = getPath(req, 'finance.cost_assumption.mode');
  if (mode === 'excluded') return { text: '검토 범위 제외', numeric: null };
  if (mode === 'monthly') return { text: '월별 명시 일정', numeric: null };
  if (mode === 'total') {
    const n = toNum(getPath(req, 'finance.cost_assumption.total.value'));
    const c = wonCell(n);
    return { text: n !== null ? `총액 가정 ${c.text}` : '총액 가정 (미확인)', numeric: n, title: c.title };
  }
  if (mode === 'range') {
    const lo = wonCell(toNum(getPath(req, 'finance.cost_assumption.lower.value')));
    const hi = wonCell(toNum(getPath(req, 'finance.cost_assumption.upper.value')));
    return { text: `범위 가정 (${lo.text} ~ ${hi.text})`, numeric: null };
  }
  return { text: '미확인', numeric: null };
}

type PriceRow = { row_id?: string; type_id?: string; price_krw?: number | null };

function diffPriceRows(aReq: ReviewRequest, bReq: ReviewRequest): AssumptionDiffRow[] {
  const aRaw = getPath(aReq, 'scenario.price_rows'), bRaw = getPath(bReq, 'scenario.price_rows');
  const aRows = Array.isArray(aRaw) ? (aRaw as PriceRow[]) : [];
  const bRows = Array.isArray(bRaw) ? (bRaw as PriceRow[]) : [];
  if (JSON.stringify(aRows) === JSON.stringify(bRows)) return [];
  const ids = [...new Set([...aRows, ...bRows].map((r, i) => r.row_id ?? r.type_id ?? String(i)))];
  const changed = ids.flatMap((id, idx) => {
    const a = aRows.find((r, i) => (r.row_id ?? r.type_id ?? String(i)) === id);
    const b = bRows.find((r, i) => (r.row_id ?? r.type_id ?? String(i)) === id);
    const av = toNum(a?.price_krw), bv = toNum(b?.price_krw);
    return av === bv ? [] : [{ id: `${id}:${idx}`, label: (b?.type_id ?? a?.type_id) ? `일반분양가 · ${b?.type_id ?? a?.type_id}` : '일반분양 가격', av, bv }];
  });
  if (changed.length > 0 && changed.length <= 3) {
    return changed.map(({ id, label, av, bv }) => {
      const ac = wonCell(av), bc = wonCell(bv), dc = wonDeltaCell(av, bv);
      return { key: `price:${id}`, label, kind: 'input', baseline: ac.text, alternative: bc.text, delta: dc.text, baselineTitle: ac.title, alternativeTitle: bc.title, deltaTitle: dc.title };
    });
  }
  return [{
    key: 'price_rows',
    label: changed.length > 3 ? `일반분양 가격 (${changed.length}개 항목 변경)` : '일반분양 주택형·물량 구성',
    kind: 'input',
    baseline: `${aRows.length}개 행`,
    alternative: `${bRows.length}개 행`,
    delta: changed.length > 3 ? '단가 변경' : '구성 변경',
  }];
}

const IGNORED_PATHS = new Set(['plan.version', 'scenario.version', 'scenario.plan_version']);
const REFERENCE_LOAN_PATHS = new Set(['finance.loan.facility_id', 'finance.loan.borrower_id', 'finance.loan.purpose', 'finance.loan.terms_note']);

function fallbackGroup(path: string): { key: string; label: string; kind: 'input' | 'reference' } {
  if (REFERENCE_LOAN_PATHS.has(path) || path.includes('annual_rate_bps') || path === 'budget.scope_note') {
    return { key: 'ref_loan', label: '참고 금융 메타정보', kind: 'reference' };
  }
  if (path.endsWith('.note') || path.endsWith('.as_of') || path.endsWith('.source_ref')) {
    return { key: 'ref_meta', label: '근거 출처·기준일 메타정보', kind: 'reference' };
  }
  if (path.startsWith('plan.')) return { key: 'other_plan', label: '기타 개발안 물량·면적 조건', kind: 'input' };
  if (path.startsWith('finance.')) return { key: 'other_finance', label: '기타 자금조달·금융 조건', kind: 'input' };
  if (path.startsWith('budget.')) return { key: 'other_budget', label: '기타 사업비·수입 항목', kind: 'input' };
  return { key: 'other_scenario', label: '기타 시나리오 가정', kind: 'input' };
}

/**
 * Derive read-only changed assumptions between baseline and alternative.
 * Returns 'preview' before server comparison and 'verified' once changedInputPaths is supplied.
 */
export function buildAssumptionDiff({ baselineRequest, alternativeRequest, changedInputPaths }: {
  baselineRequest: ReviewRequest | null;
  alternativeRequest: ReviewRequest | null;
  changedInputPaths?: readonly string[] | null;
}): AssumptionDiffResult {
  if (!baselineRequest || !alternativeRequest) return { state: 'unverified', rows: [] };

  const rows: AssumptionDiffRow[] = [];
  const covered = new Set<string>();

  for (const spec of FIELD_SPECS) {
    if (spec.kind === 'num') {
      const a = toNum(firstValue(baselineRequest, spec.paths));
      const b = toNum(firstValue(alternativeRequest, spec.paths));
      if (a === b) continue;
      spec.paths.forEach(p => covered.add(p));
      const d = spec.decimals ?? 2;
      rows.push({
        key: spec.key, label: spec.label, kind: 'input',
        baseline: a !== null ? `${a.toLocaleString('ko-KR', { maximumFractionDigits: d })}${spec.unit}` : '미확인',
        alternative: b !== null ? `${b.toLocaleString('ko-KR', { maximumFractionDigits: d })}${spec.unit}` : '미확인',
        delta: fmtNumDelta(a, b, spec.unit, d),
      });
    } else if (spec.kind === 'won') {
      const a = toNum(firstValue(baselineRequest, spec.paths));
      const b = toNum(firstValue(alternativeRequest, spec.paths));
      if (a === b) continue;
      spec.cover.forEach(p => covered.add(p));
      const ac = wonCell(a), bc = wonCell(b), dc = wonDeltaCell(a, b);
      rows.push({
        key: spec.key, label: spec.label, kind: 'input',
        baseline: ac.text, alternative: bc.text, delta: dc.text,
        baselineTitle: ac.title, alternativeTitle: bc.title, deltaTitle: dc.title,
      });
    } else {
      const a = getPath(baselineRequest, spec.path), b = getPath(alternativeRequest, spec.path);
      if (a === b) continue;
      covered.add(spec.path);
      const aText = spec.map[String(a)] ?? '미확인', bText = spec.map[String(b)] ?? '미확인';
      if (aText === bText) continue;
      rows.push({
        key: spec.key, label: spec.label, kind: 'input',
        baseline: aText, alternative: bText, delta: '변경',
      });
    }
  }

  // Housing price rows
  const priceDiff = diffPriceRows(baselineRequest, alternativeRequest);
  if (priceDiff.length) { covered.add('scenario.price_rows'); rows.push(...priceDiff); }

  // Project & construction periods
  const pushRange = (key: string, label: string, aR: { text: string; count: number | null }, bR: { text: string; count: number | null }) => {
    rows.push({
      key, label, kind: 'input', baseline: aR.text, alternative: bR.text,
      delta: aR.count !== null && bR.count !== null && aR.count !== bR.count ? fmtNumDelta(aR.count, bR.count, '개월', 0) : '기간 변경',
    });
  };
  const aPer = getPath(baselineRequest, 'scenario.periods'), bPer = getPath(alternativeRequest, 'scenario.periods');
  if (JSON.stringify(aPer) !== JSON.stringify(bPer)) {
    covered.add('scenario.periods');
    const aR = fmtRange(Array.isArray(aPer) ? aPer.filter((v): v is string => typeof v === 'string') : []);
    const bR = fmtRange(Array.isArray(bPer) ? bPer.filter((v): v is string => typeof v === 'string') : []);
    if (aR.text !== bR.text) pushRange('project_periods', '사업기간', aR, bR);
  }
  const aCon = fmtConstructionRange(baselineRequest), bCon = fmtConstructionRange(alternativeRequest);
  if (aCon.text !== bCon.text) {
    covered.add('project_schedule.construction_start');
    covered.add('project_schedule.construction_end');
    pushRange('construction_period', '공사기간', aCon, bCon);
  }

  // Schedules & financing assumptions (separated per C3)
  const hasWeights = (raw: unknown) => Array.isArray(raw) && raw.some(v => v !== null && v !== undefined && String(v).trim() !== '');
  for (const [key, label, path] of [
    ['receipt_weights', '분양대금 수납 일정', 'scenario.receipt_weights'],
    ['payment_weights', '공사비 지급 일정', 'scenario.payment_weights'],
  ] as const) {
    const a = getPath(baselineRequest, path), b = getPath(alternativeRequest, path);
    if (JSON.stringify(a) !== JSON.stringify(b)) {
      covered.add(path);
      const aHas = hasWeights(a), bHas = hasWeights(b);
      if (!aHas && !bHas) continue;
      rows.push({ key, label, kind: 'input', baseline: aHas ? '설정됨' : '미설정', alternative: bHas ? '설정됨' : '미설정', delta: '일정 변경' });
    }
  }
  if (JSON.stringify(baselineRequest.finance.cost_assumption) !== JSON.stringify(alternativeRequest.finance.cost_assumption)) {
    covered.add('finance.cost_assumption');
    const a = fmtCostAssumption(baselineRequest), b = fmtCostAssumption(alternativeRequest);
    if (a.text !== b.text || a.numeric !== b.numeric) {
      const d = a.numeric !== null && b.numeric !== null ? wonDeltaCell(a.numeric, b.numeric) : { text: '조건 변경', title: undefined };
      rows.push({ key: 'finance_cost_assumption', label: '금융비용 가정', kind: 'input', baseline: a.text, alternative: b.text, delta: d.text, baselineTitle: a.title, alternativeTitle: b.title, deltaTitle: d.title });
    }
  }
  const hasFinanceSchedule = (raw: unknown) => Array.isArray(raw) && raw.some(row =>
    !!row && typeof row === 'object' && (
      toNum(getPath(row, 'interest_paid.value')) !== null ||
      toNum(getPath(row, 'fees_paid.value')) !== null
    ));
  if (JSON.stringify(baselineRequest.finance.schedule) !== JSON.stringify(alternativeRequest.finance.schedule)) {
    covered.add('finance.schedule');
    const aHas = hasFinanceSchedule(baselineRequest.finance.schedule);
    const bHas = hasFinanceSchedule(alternativeRequest.finance.schedule);
    if (aHas || bHas) {
      rows.push({ key: 'finance_schedule', label: '월별 이자·수수료 일정', kind: 'input', baseline: aHas ? '기준 일정' : '미설정', alternative: bHas ? '변경 일정' : '미설정', delta: '일정 변경' });
    }
  }

  // Reference-only loan metadata
  const ratePaths = ['finance.loan.annual_rate_bps.value', 'finance.loan.annual_rate_bps', 'scenario.finance.loan.annual_rate_bps.value', 'scenario.finance.loan.annual_rate_bps'];
  const aRate = toNum(firstValue(baselineRequest, ratePaths)), bRate = toNum(firstValue(alternativeRequest, ratePaths));
  if (aRate !== bRate) {
    covered.add('finance.loan.annual_rate_bps');
    covered.add('scenario.finance.loan.annual_rate_bps');
    const fmt = (bps: number | null) => bps !== null ? `${(bps / 100).toFixed(2)}%` : '미확인';
    rows.push({
      key: 'ref_annual_rate', label: '참고 연 금리', kind: 'reference',
      baseline: fmt(aRate), alternative: fmt(bRate),
      delta: aRate !== null && bRate !== null ? `${bRate - aRate > 0 ? '+' : '−'}${(Math.abs(bRate - aRate) / 100).toFixed(2)}%p` : '—',
    });
  }
  const loanSummary = (req: ReviewRequest) =>
    ['facility_id', 'borrower_id', 'purpose', 'terms_note']
      .map(k => getPath(req, `finance.loan.${k}`))
      .filter((v): v is string => typeof v === 'string' && v.trim() !== '')
      .join(' · ') || '미확인';
  const aLoan = loanSummary(baselineRequest), bLoan = loanSummary(alternativeRequest);
  if (aLoan !== bLoan) {
    REFERENCE_LOAN_PATHS.forEach(p => covered.add(p));
    rows.push({ key: 'ref_loan_terms', label: '참고 금융 약정 정보', kind: 'reference', baseline: aLoan, alternative: bLoan, delta: '변경' });
  }

  if (!changedInputPaths) return { state: 'preview', rows };

  // Append concise grouped labels for any remaining server-reported changed paths.
  const added = new Set<string>();
  for (const path of changedInputPaths) {
    if (IGNORED_PATHS.has(path) || [...covered].some(p => path === p || path.startsWith(p + '.') || path.startsWith(p + '['))) continue;
    const g = fallbackGroup(path);
    if (added.has(g.key)) continue;
    added.add(g.key);
    rows.push({ key: `path:${g.key}`, label: g.label, kind: g.kind, baseline: '기준 조건', alternative: '변경 조건', delta: '변경' });
  }
  return { state: 'verified', rows };
}
