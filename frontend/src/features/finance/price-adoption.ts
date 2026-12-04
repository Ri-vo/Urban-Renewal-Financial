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
