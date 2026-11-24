export type Plan = { id: 'A' | 'B'; site: string; version: number; source: string; scope: 'general_sale_notice' | 'unsupported'; areaBasis: 'gross_floor' | 'other'; footprint: number | null; units: number | null; unitArea: number | null };
export type Assumptions = { price: number | null; costRate: number | null; interest: number | null; footprint: number | null };
export const baseline: Plan = { id: 'A', site: 'site-demo', version: 3, source: 'synthetic-v1', scope: 'general_sale_notice', areaBasis: 'gross_floor', footprint: 8400, units: 120, unitArea: 84 };
export const alternative: Plan = { ...baseline, id: 'B', version: 1, footprint: 9000, units: 138 };
export const assumptions: Assumptions = { price: 6400, costRate: 660, interest: 5.8, footprint: 8400 };
export function compare(a: Plan, b: Plan): { ok: true; units: number; footprint: number } | { ok: false; reason: string } {
  if (a.site !== b.site) return { ok: false, reason: '서로 다른 Site: 물량 Δ를 표시할 수 없습니다.' };
  if (a.source !== b.source || a.areaBasis !== b.areaBasis) return { ok: false, reason: '출처 판본 또는 면적 정의가 달라 비교할 수 없습니다.' };
  if (a.scope !== 'general_sale_notice' || b.scope !== 'general_sale_notice') return { ok: false, reason: 'C1 지원 범위 밖: 물량 Δ를 계산하지 않습니다.' };
  if (a.units == null || b.units == null || a.footprint == null || b.footprint == null) return { ok: false, reason: '물량 입력이 없어 Δ를 표시하지 않습니다.' };
  if (![a.units,b.units,a.footprint,b.footprint].every(Number.isFinite) || [a.units,b.units,a.footprint,b.footprint].some(v=>v<0)) return { ok: false, reason: '유효하지 않은 수치: Δ를 표시하지 않습니다.' };
  return { ok: true, units: b.units-a.units, footprint: b.footprint-a.footprint };
}
export function validPlan(p: Plan) { return p.units != null && p.footprint != null && p.unitArea != null && Number.isInteger(p.units) && p.units>=0 && Number.isFinite(p.footprint) && p.footprint>0 && Number.isFinite(p.unitArea) && p.unitArea>0; }
export function validAssumptions(p: Assumptions) { return Object.values(p).every(v=>v!=null && Number.isFinite(v) && v>=0) && p.footprint!>0; }
