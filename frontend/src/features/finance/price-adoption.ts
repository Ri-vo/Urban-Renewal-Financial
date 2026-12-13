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

const distributionSchema = z.object({
  q1: z.int().nonnegative().optional(),
  median: z.int().nonnegative().optional(),
  q3: z.int().nonnegative().optional(),
});

const salePriceBenchmarkRowSchema = z.looseObject({
  row_id: z.string(),
  type_id: z.string(),
  private_m2: z.string().nullable().optional(),
  resolved_price_krw: z.int().nonnegative(),
  resolution_method: z.string().nullable().optional(),
  source_classification: z.string().optional(),
  value_kind: z.enum(['observed', 'market_assumed', 'user_entered', 'unavailable']).optional(),
  source_date: z.string().nullable().optional(),
  source_edition: z.string().nullable().optional(),
  geographic_scope: z.looseObject({ region: z.string().nullable().optional() }).nullable().optional(),
  transaction_count: z.int().nonnegative().nullable().optional(),
  complex_count: z.int().nonnegative().nullable().optional(),
  supporting_distribution_krw: distributionSchema.nullable().optional(),
  uniform_across_floors: z.boolean().optional(),
  stale: z.boolean().optional(),
});

export type SalePriceBenchmarkRow = z.infer<typeof salePriceBenchmarkRowSchema>;

export function salePriceBenchmarkFor(request: ReviewRequest, rowId: string | undefined): SalePriceBenchmarkRow | null {
  if (rowId === undefined) return null;
  const container = (request as Record<string, unknown>).sale_price_benchmarks;
  if (!container || typeof container !== 'object' || Array.isArray(container)) return null;
  const rows = (container as { rows?: unknown }).rows;
  if (!rows || typeof rows !== 'object' || Array.isArray(rows) || !Object.hasOwn(rows, rowId)) return null;
  const parsed = salePriceBenchmarkRowSchema.safeParse((rows as Record<string, unknown>)[rowId]);
  return parsed.success ? parsed.data : null;
}

export function formatCompactSalePrice(priceKrw: number | null | undefined): string {
  if (typeof priceKrw !== 'number' || !Number.isFinite(priceKrw)) return '미확인';
  if (priceKrw >= 1e8) {
    return `${(priceKrw / 1e8).toLocaleString('ko-KR', { maximumFractionDigits: 1 })}억`;
  }
  if (priceKrw >= 1e4) {
    return `${(priceKrw / 1e4).toLocaleString('ko-KR', { maximumFractionDigits: 0 })}만`;
  }
  return `${priceKrw.toLocaleString('ko-KR')}원`;
}

const approvedAdoption = z.object({ row_id: z.string(), price_krw: z.int().nonnegative(), approval_ref: z.string().min(1) });
const observedAdoption = z.object({ row_id: z.string(), price_krw: z.int().nonnegative(),
  method: z.literal('user_assumption_with_market_observation'),
  observation: z.object({ id: z.string(), date: z.string() }) });

export type SalePriceProvenanceLabel = '공식 분양가' | '시장 기반 가정' | '직접 입력' | '가격 미확인';

export interface SalePriceRowProvenance {
  label: SalePriceProvenanceLabel;
  kind: 'official' | 'market_assumed' | 'explicit_adoption' | 'user_entered' | 'unresolved';
  detail: string | null;
  stale: boolean;
  uniformAcrossFloors: boolean;
  benchmark: SalePriceBenchmarkRow | null;
}

function benchmarkDetail(record: SalePriceBenchmarkRow): string {
  const parts: string[] = [];
  if (record.value_kind === 'observed') {
    parts.push('해당 사업지 공식 분양공고');
    if (record.source_date) parts.push(`기준일 ${record.source_date}`);
  } else {
    const region = record.geographic_scope?.region;
    if (region) parts.push(region);
    if (record.source_classification === 'comparable_new_apartment_transactions') {
      const counts = [
        record.transaction_count != null ? `거래 ${record.transaction_count}건` : null,
        record.complex_count != null ? `${record.complex_count}개 단지` : null,
      ].filter(Boolean).join(' · ');
      parts.push(`신축(0–5년) 중위가${counts ? ` (${counts})` : ''}`);
    } else if (record.source_classification === 'comparable_initial_sale_notices') {
      parts.push(`유사 최초 분양공고${record.complex_count != null ? ` (${record.complex_count}개 단지)` : ''}`);
    } else {
      parts.push('공유 시장 기준가');
    }
    const dist = record.supporting_distribution_krw;
    if (dist?.q1 != null && dist?.q3 != null) {
      parts.push(`IQR ${formatCompactSalePrice(dist.q1)}~${formatCompactSalePrice(dist.q3)}`);
    }
    if (record.source_date) parts.push(`기준 ${record.source_date}`);
  }
  if (record.uniform_across_floors) parts.push('동일 주택형 층별 균일 가정');
  if (record.stale) parts.push('원천 판본 갱신 필요');
  return parts.join(' · ');
}

export function salePriceRowProvenance(
  request: ReviewRequest,
  rowId: string,
  priceKrw: number | null,
): SalePriceRowProvenance {
  if (priceKrw == null) {
    return { label: '가격 미확인', kind: 'unresolved', detail: null, stale: false, uniformAcrossFloors: false, benchmark: null };
  }
  const adoption = priceAdoptionFor(request, rowId);
  const approved = approvedAdoption.safeParse(adoption).data;
  if (approved && approved.row_id === rowId && approved.price_krw === priceKrw) {
    return {
      label: '시장 기반 가정',
      kind: 'explicit_adoption',
      detail: `채택한 시장 근거 ${approved.approval_ref}`,
      stale: false,
      uniformAcrossFloors: false,
      benchmark: null,
    };
  }
  const observed = observedAdoption.safeParse(adoption).data;
  if (observed && observed.row_id === rowId && observed.price_krw === priceKrw) {
    return {
      label: '시장 기반 가정',
      kind: 'explicit_adoption',
      detail: `사용자 가정 · 참고 거래 ${observed.observation.date} (${observed.observation.id})`,
      stale: false,
      uniformAcrossFloors: false,
      benchmark: null,
    };
  }
  const benchmark = salePriceBenchmarkFor(request, rowId);
  if (benchmark && benchmark.row_id === rowId && benchmark.resolved_price_krw === priceKrw) {
    const isOfficial = benchmark.value_kind === 'observed';
    return {
      label: isOfficial ? '공식 분양가' : '시장 기반 가정',
      kind: isOfficial ? 'official' : 'market_assumed',
      detail: benchmarkDetail(benchmark),
      stale: Boolean(benchmark.stale),
      uniformAcrossFloors: Boolean(benchmark.uniform_across_floors),
      benchmark,
    };
  }
  const generalSale = (request.budget?.base_evidence as Record<string, Record<string, unknown> | undefined> | undefined)?.general_sale;
  if (generalSale?.status === 'observed') {
    return {
      label: '공식 분양가',
      kind: 'official',
      detail: typeof generalSale.as_of === 'string' && generalSale.as_of ? `공식 공고 · ${generalSale.as_of}` : '공식 분양가',
      stale: false,
      uniformAcrossFloors: false,
      benchmark: null,
    };
  }
  return { label: '직접 입력', kind: 'user_entered', detail: null, stale: false, uniformAcrossFloors: false, benchmark: null };
}

// 가격 행 하나의 채택 출처 문구. 그 행의 채택 기록이 있고 현재 단가가 채택 단가와 같을 때만 돌려준다
// (단가를 직접 바꿨으면 새 가정이므로 출처를 붙이지 않는다). 다른 행의 기록은 이 행에 붙이지 않는다.
export function priceAdoptionNote(request: ReviewRequest, rowId: string, priceKrw: number | null): string | null {
  const provenance = salePriceRowProvenance(request, rowId, priceKrw);
  if (provenance.kind === 'explicit_adoption' || provenance.kind === 'market_assumed' || (provenance.kind === 'official' && provenance.benchmark)) {
    return provenance.detail;
  }
  return null;
}

export function salePriceTypeReference(
  request: ReviewRequest,
  typeId: string,
): { priceText: string; label: SalePriceProvenanceLabel } {
  const rawRows = Array.isArray(request.scenario?.price_rows) ? request.scenario.price_rows as Record<string, unknown>[] : [];
  const matching = rawRows.filter(row => row && typeof row === 'object' && row.type_id === typeId);
  const priced = matching.filter(row => typeof row.price_krw === 'number' && Number.isFinite(row.price_krw));
  if (priced.length === 0) {
    return { priceText: '미확인', label: '가격 미확인' };
  }
  const first = priced[0];
  const distinctPrices = new Set(priced.map(row => row.price_krw as number));
  const priceText = distinctPrices.size === 1
    ? formatCompactSalePrice(first.price_krw as number)
    : `${formatCompactSalePrice(Math.min(...distinctPrices))}~${formatCompactSalePrice(Math.max(...distinctPrices))}`;
  const prov = salePriceRowProvenance(request, String(first.row_id ?? ''), first.price_krw as number);
  return { priceText, label: prov.label };
}
