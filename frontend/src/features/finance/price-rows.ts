import { z } from 'zod';
import type { ReviewRequest } from '../../contracts';

export const priceRowSchema = z.looseObject({ row_id: z.string(), type_id: z.string(),
  units: z.int().nonnegative().nullable(), price_krw: z.int().nonnegative().nullable() });
export type PriceRowValue = z.infer<typeof priceRowSchema>;

export type PriceRowsState =
  | { kind: 'rows'; rows: PriceRowValue[] }
  | { kind: 'empty'; canCreate: boolean }
  | { kind: 'invalid'; problems: string[] };

type Product = Record<string, unknown>;

// Studio와 같은 규칙: 주택형 순번으로 만든 행 ID가 이미 쓰였으면 `-new`를 붙인다.
export function newPriceRowId(index: number, occupied: Set<string>) {
  let rowId = `studio-${index}`;
  while (occupied.has(rowId)) rowId += '-new';
  return rowId;
}

// 일반분양 주택형(세대수 양의 정수)마다 가격만 비어 있는 행. 가격·근거는 만들어 내지 않는다.
export function initialPriceRows(request: ReviewRequest) {
  const products = Array.isArray(request.plan.products) ? request.plan.products as Product[] : [];
  const occupied = new Set<string>();
  return products.flatMap((product, index) => {
    const { type_id: typeId, units, allocation } = product;
    if (allocation !== 'general_sale' || typeof typeId !== 'string' || typeof units !== 'number' ||
        !Number.isInteger(units) || units <= 0) return [];
    const rowId = newPriceRowId(index, occupied);
    occupied.add(rowId);
    return [{ row_id: rowId, type_id: typeId, units, price_krw: null as number | null, floor: '미지정' }];
  });
}

const fieldCause: Record<string, string> = {
  row_id: '문자열이어야 합니다',
  type_id: '문자열이어야 합니다',
  units: '0 이상의 정수이거나 미확정(null)이어야 합니다',
  price_krw: '0 이상의 정수이거나 미입력(null)이어야 합니다',
};

// 정상 미입력(null·빈 배열)과 형식 오류를 구분한다. 형식 오류는 값을 걸러 내지 않고 원인만 돌려준다.
export function priceRowsState(request: ReviewRequest): PriceRowsState {
  const raw = request.scenario.price_rows;
  if (raw == null) return { kind: 'empty', canCreate: initialPriceRows(request).length > 0 };
  if (!Array.isArray(raw)) return { kind: 'invalid', problems: ['price_rows — 배열이 아니라 다른 형식입니다'] };
  if (raw.length === 0) return { kind: 'empty', canCreate: initialPriceRows(request).length > 0 };
  const rows: PriceRowValue[] = [];
  const problems: string[] = [];
  raw.forEach((item, index) => {
    const parsed = priceRowSchema.safeParse(item);
    if (parsed.success) { rows.push(parsed.data); return; }
    const id = item && typeof item === 'object' && typeof (item as Product).row_id === 'string'
      ? (item as Product).row_id : '없음';
    const label = `행 #${index + 1}(row_id=${id})`;
    if (!item || typeof item !== 'object' || Array.isArray(item)) { problems.push(`${label}: 행 — 객체가 아닙니다`); return; }
    for (const issue of parsed.error.issues) {
      const field = String(issue.path[0] ?? '행');
      problems.push(`${label}: ${field} — ${fieldCause[field] ?? '형식이 맞지 않습니다'}`);
    }
  });
  if (!problems.length) return { kind: 'rows', rows };
  return { kind: 'invalid', problems };
}

export type PriceSummary =
  | { kind: 'none' }
  | { kind: 'invalid' }
  | { kind: 'single'; price: number | null }
  | { kind: 'weighted'; price: number; rows: number; units: number }
  | { kind: 'multiple'; rows: number; min: number | null; max: number | null };

/**
 * 요약 화면용 분양가(#294). 한 행이면 그 행 가격, 여러 행이고 모든 행에 가격·세대수가 있으면
 * 세대수 가중 평균 Σ(가격×세대수)/Σ세대수, 그렇지 않으면 평균을 만들지 않고 행 수·최저~최고만 준다.
 * 가중 평균은 BigInt로 정확히 나눈 뒤 원 단위로 반올림한다(0.5원 이상 올림, 값은 모두 0 이상).
 */
export function priceSummary(request: ReviewRequest): PriceSummary {
  const state = priceRowsState(request);
  if (state.kind === 'empty') return { kind: 'none' };
  if (state.kind === 'invalid') return { kind: 'invalid' };
  const { rows } = state;
  if (rows.length === 1) return { kind: 'single', price: rows[0].price_krw };
  const prices = rows.flatMap(row => row.price_krw == null ? [] : [row.price_krw]);
  const units = rows.reduce((sum, row) => sum + BigInt(row.units ?? 0), 0n);
  if (prices.length === rows.length && rows.every(row => row.units != null) && units > 0n) {
    const total = rows.reduce((sum, row) => sum + BigInt(row.price_krw!) * BigInt(row.units!), 0n);
    return { kind: 'weighted', price: Number((total * 2n + units) / (units * 2n)), rows: rows.length, units: Number(units) };
  }
  return { kind: 'multiple', rows: rows.length,
    min: prices.length ? Math.min(...prices) : null, max: prices.length ? Math.max(...prices) : null };
}
