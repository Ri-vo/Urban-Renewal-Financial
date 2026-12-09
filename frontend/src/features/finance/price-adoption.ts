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

const approvedAdoption = z.object({ row_id: z.string(), price_krw: z.int().nonnegative(), approval_ref: z.string().min(1) });
const observedAdoption = z.object({ row_id: z.string(), price_krw: z.int().nonnegative(),
  method: z.literal('user_assumption_with_market_observation'),
  observation: z.object({ id: z.string(), date: z.string() }) });

// 가격 행 하나의 채택 출처 문구. 그 행의 채택 기록이 있고 현재 단가가 채택 단가와 같을 때만 돌려준다
// (단가를 직접 바꿨으면 새 가정이므로 출처를 붙이지 않는다). 다른 행의 기록은 이 행에 붙이지 않는다.
export function priceAdoptionNote(request: ReviewRequest, rowId: string, priceKrw: number | null): string | null {
  const adoption = priceAdoptionFor(request, rowId);
  const approved = approvedAdoption.safeParse(adoption).data;
  if (approved && approved.row_id === rowId && approved.price_krw === priceKrw) return `채택한 시장 근거 ${approved.approval_ref}`;
  const observed = observedAdoption.safeParse(adoption).data;
  if (observed && observed.row_id === rowId && observed.price_krw === priceKrw) {
    return `사용자 가정 · 참고 거래 ${observed.observation.date} (${observed.observation.id})`;
  }
  return null;
}
