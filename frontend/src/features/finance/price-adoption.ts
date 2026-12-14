import { z } from 'zod';
import type { ReviewRequest } from '../../contracts';

// 행별 시장 가격 채택 근거. 행별 매핑을 먼저 보고, 없으면 최근 채택 단수 키가 그 행일 때만 쓴다(이전 저장본 호환).
export function priceAdoptionFor(request: ReviewRequest, rowId: string | undefined): unknown {
  if (rowId === undefined) return undefined;
  const byRow = request.p32_price_adoptions;
  if (byRow && typeof byRow === 'object' && !Array.isArray(byRow) && Object.hasOwn(byRow, rowId)) {
    return (byRow as Record<string, unknown>)[rowId];
  }
  const latest = request.p32_price_adoption;
  return latest && typeof latest === 'object' && (latest as { row_id?: unknown }).row_id === rowId ? latest : undefined;
}

const benchmarkRowSchema = z.looseObject({
  row_id: z.string(),
  resolved_price_krw: z.int().nonnegative(),
  source_classification: z.string().optional(),
  value_kind: z.enum(['observed', 'market_assumed', 'user_entered', 'unavailable']).optional(),
  eligibility_status: z.string().optional(),
  source_date: z.string().nullable().optional(),
  geographic_scope: z.looseObject({ region: z.string().nullable().optional() }).nullable().optional(),
  transaction_count: z.int().nonnegative().nullable().optional(),
  complex_count: z.int().nonnegative().nullable().optional(),
  supporting_distribution_krw: z.object({ q1: z.int().optional(), q3: z.int().optional() }).nullable().optional(),
  uniform_across_floors: z.boolean().optional(),
  stale: z.boolean().optional(),
});
export type SalePriceBenchmarkRow = z.infer<typeof benchmarkRowSchema>;

export function salePriceBenchmarkFor(request: ReviewRequest, rowId: string | undefined): SalePriceBenchmarkRow | null {
  if (rowId === undefined) return null;
  const rows = ((request as Record<string, unknown>).sale_price_benchmarks as { rows?: Record<string, unknown> } | undefined)?.rows;
  if (!rows || typeof rows !== 'object' || Array.isArray(rows) || !Object.hasOwn(rows, rowId)) return null;
  const parsed = benchmarkRowSchema.safeParse(rows[rowId]);
  return parsed.success ? parsed.data : null;
}

export function formatCompactSalePrice(priceKrw: number | null | undefined): string {
  if (typeof priceKrw !== 'number' || !Number.isFinite(priceKrw)) return '미확인';
  if (priceKrw >= 1e8) return `${(priceKrw / 1e8).toLocaleString('ko-KR', { maximumFractionDigits: 1 })}억`;
  if (priceKrw >= 1e4) return `${(priceKrw / 1e4).toLocaleString('ko-KR', { maximumFractionDigits: 0 })}만`;
  return `${priceKrw.toLocaleString('ko-KR')}원`;
}

const approvedAdoption = z.object({ row_id: z.string(), price_krw: z.int().nonnegative(), approval_ref: z.string().min(1) });
const observedAdoption = z.object({
  row_id: z.string(), price_krw: z.int().nonnegative(),
  method: z.literal('user_assumption_with_market_observation'),
  observation: z.object({ id: z.string(), date: z.string() }),
});

export type SalePriceProvenanceLabel = '공식 분양가' | '시장 기반 가정' | '직접 입력' | '가격 미확인';
export interface SalePriceRowProvenance {
  label: SalePriceProvenanceLabel;
  kind: 'official' | 'market_assumed' | 'explicit_adoption' | 'user_entered' | 'unresolved';
  detail: string | null;
  benchmark: SalePriceBenchmarkRow | null;
}

function benchmarkDetail(rec: SalePriceBenchmarkRow): string {
  if (rec.eligibility_status === 'unverified_restored') return '저장본 복원 · 미확인 시장 가정 (새로고침 가능)';
  const parts: string[] = [];
  if (rec.value_kind === 'observed') {
    parts.push('해당 사업지 공식 분양공고');
    if (rec.source_date) parts.push(`기준일 ${rec.source_date}`);
  } else {
    if (rec.geographic_scope?.region) parts.push(rec.geographic_scope.region);
    const counts = [rec.transaction_count != null ? `거래 ${rec.transaction_count}건` : null,
                    rec.complex_count != null ? `${rec.complex_count}개 단지` : null].filter(Boolean).join(' · ');
    parts.push(rec.source_classification === 'comparable_initial_sale_notices'
      ? `유사 최초 분양공고${rec.complex_count != null ? ` (${rec.complex_count}개 단지)` : ''}`
      : `신축(0–5년) 중위가${counts ? ` (${counts})` : ''}`);
    const dist = rec.supporting_distribution_krw;
    if (dist?.q1 != null && dist?.q3 != null) parts.push(`IQR ${formatCompactSalePrice(dist.q1)}~${formatCompactSalePrice(dist.q3)}`);
    if (rec.source_date) parts.push(`기준 ${rec.source_date}`);
  }
  if (rec.uniform_across_floors) parts.push('동일 주택형 층별 균일 가정');
  if (rec.stale || rec.eligibility_status === 'stale_assumption') parts.push('원천 판본 갱신 필요');
  return parts.join(' · ');
}

export function salePriceRowProvenance(request: ReviewRequest, rowId: string, priceKrw: number | null): SalePriceRowProvenance {
  if (priceKrw == null) return { label: '가격 미확인', kind: 'unresolved', detail: null, benchmark: null };
  const adoption = priceAdoptionFor(request, rowId);
  const approved = approvedAdoption.safeParse(adoption).data;
  if (approved && approved.row_id === rowId && approved.price_krw === priceKrw) {
    return { label: '시장 기반 가정', kind: 'explicit_adoption', detail: `채택한 시장 근거 ${approved.approval_ref}`, benchmark: null };
  }
  const observed = observedAdoption.safeParse(adoption).data;
  if (observed && observed.row_id === rowId && observed.price_krw === priceKrw) {
    return { label: '시장 기반 가정', kind: 'explicit_adoption', detail: `사용자 가정 · 참고 거래 ${observed.observation.date} (${observed.observation.id})`, benchmark: null };
  }
  const bench = salePriceBenchmarkFor(request, rowId);
  if (bench && bench.row_id === rowId && bench.resolved_price_krw === priceKrw) {
    const isOfficial = bench.value_kind === 'observed' && !bench.stale && bench.eligibility_status !== 'stale_assumption' && bench.eligibility_status !== 'unverified_restored';
    return { label: isOfficial ? '공식 분양가' : '시장 기반 가정', kind: isOfficial ? 'official' : 'market_assumed', detail: benchmarkDetail(bench), benchmark: bench };
  }
  const gs = (request.budget?.base_evidence as Record<string, Record<string, unknown> | undefined> | undefined)?.general_sale;
  if (gs?.status === 'observed') {
    return { label: '공식 분양가', kind: 'official', detail: typeof gs.as_of === 'string' && gs.as_of ? `공식 공고 · ${gs.as_of}` : '공식 분양가', benchmark: null };
  }
  return { label: '직접 입력', kind: 'user_entered', detail: null, benchmark: null };
}

export function priceAdoptionNote(request: ReviewRequest, rowId: string, priceKrw: number | null): string | null {
  const prov = salePriceRowProvenance(request, rowId, priceKrw);
  return prov.kind === 'explicit_adoption' || prov.kind === 'market_assumed' || (prov.kind === 'official' && prov.benchmark) ? prov.detail : null;
}

export function salePriceTypeReference(request: ReviewRequest, typeId: string): { priceText: string; label: SalePriceProvenanceLabel } {
  const rawRows = Array.isArray(request.scenario?.price_rows) ? request.scenario.price_rows as Record<string, unknown>[] : [];
  const priced = rawRows.filter(r => r && typeof r === 'object' && r.type_id === typeId && typeof r.price_krw === 'number' && Number.isFinite(r.price_krw));
  if (!priced.length) return { priceText: '미확인', label: '가격 미확인' };
  const distinct = new Set(priced.map(r => r.price_krw as number));
  const first = priced[0];
  const priceText = distinct.size === 1
    ? formatCompactSalePrice(first.price_krw as number)
    : `${formatCompactSalePrice(Math.min(...distinct))}~${formatCompactSalePrice(Math.max(...distinct))}`;
  return { priceText, label: salePriceRowProvenance(request, String(first.row_id ?? ''), first.price_krw as number).label };
}
