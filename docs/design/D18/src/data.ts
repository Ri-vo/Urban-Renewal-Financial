// Fixture. Site-bound 수치는 팀 Notion DEV1 가정 시나리오 결과(억원)를 옮긴 값.
// 월별 모양(curve)은 시안용 예시이며 엔진 출력이 아니다.
export type ScnKey = "base" | "rate" | "cost" | "delay" | "all";
export interface Scn { key: ScnKey; name: string; max: number; interest: number; cost: number; rate: number; delay: number; peak: string }
export const SCN: Record<ScnKey, Scn> = {
  base: { key: "base", name: "A 기준 가정", max: 105.595, interest: 0.779, cost: 3175.69, rate: 5, delay: 0, peak: "2026.12" },
  rate: { key: "rate", name: "금리 +2%p", max: 105.731, interest: 1.092, cost: 3175.69, rate: 7, delay: 0, peak: "2026.12" },
  cost: { key: "cost", name: "공사비 +10%", max: 121.915, interest: 0.881, cost: 3493.26, rate: 5, delay: 0, peak: "2026.12" },
  delay: { key: "delay", name: "B 수납 3개월 지연", max: 352.947, interest: 6.051, cost: 3175.69, rate: 5, delay: 3, peak: "2027.03" },
  all: { key: "all", name: "세 조건 동시", max: 395.509, interest: 11.935, cost: 3493.26, rate: 7, delay: 3, peak: "2027.03" },
};
export const REVENUE = 5849.9; // 일반분양 576세대 최초 공급가 합계 (Derived)
export const MONTHS = Array.from({ length: 40 }, (_, i) => {
  const y = 2025 + Math.floor((4 + i) / 12), m = ((4 + i) % 12) + 1;
  return `${y}.${String(m).padStart(2, "0")}`;
});
export interface Flow { bal: number[]; pay: number[]; rec: number[]; first: number }
export function siteFlow(s: Scn): Flow {
  const n = 40, d = s.delay / 12, bal: number[] = [];
  for (let i = 0; i < n; i++) {
    const t = i / (n - 1), x = Math.max(0, Math.min(1, (t - 0.18 - d * 0.6) / (0.62 + d * 0.7)));
    bal.push(Math.sin(Math.PI * x) ** 1.4);
  }
  const mx = Math.max(...bal);
  const b = bal.map((v) => (v / mx) * s.max);
  const pay: number[] = [], rec: number[] = [];
  let first = -1;
  for (let i = 0; i < n; i++) {
    const p = (i < 39 ? s.cost / 39 : 0) + (b[i] * s.rate) / 1200;
    pay.push(p); rec.push(Math.max(0, p - (b[i] - (i ? b[i - 1] : 0))));
    if (first < 0 && b[i] > 0.5) first = i;
  }
  return { bal: b, pay, rec, first };
}
// Direct Assumed Finance: 시안용 합성 계산(synthetic). DEV7 엔진이 아니다.
export interface Direct { price: number; unitCost: number; rate: number; area: number }
export const DIRECT0: Direct = { price: 1400, unitCost: 520, rate: 5.0, area: 60000 };
export const SALE_RATIO = 0.6, TERM = 36;
export interface DirectOut { revenue: number; cost: number; flow: Flow; max: number; interest: number; firstLabel: string | null; ok: boolean }
export function directCalc(d: Direct): DirectOut {
  const ok = d.price > 0 && d.unitCost > 0 && d.area > 0 && d.rate >= 0;
  const revenue = (d.price * d.area * SALE_RATIO) / 10000, cost = (d.unitCost * d.area) / 10000;
  const n = TERM + 1, pay: number[] = [], rec: number[] = [], bal: number[] = [];
  let b = 0, interest = 0, first = -1;
  for (let i = 0; i < n; i++) {
    let r = 0;
    if (i >= 3 && i <= 8) r += (revenue * 0.1) / 6;
    if (i >= 9 && i <= 30) r += (revenue * 0.6) / 22;
    if (i >= 31 && i <= TERM) r += (revenue * 0.3) / 6;
    const it = (b * d.rate) / 1200, p = (i < TERM ? cost / TERM : 0) + it;
    interest += it; b = Math.max(0, b + p - r);
    pay.push(p); rec.push(r); bal.push(b);
    if (first < 0 && b > 0.5) first = i;
  }
  const max = Math.max(...bal);
  return { revenue, cost, flow: { bal, pay, rec, first }, max, interest, firstLabel: first >= 0 ? `${first + 1}개월차` : null, ok };
}
// Drop(사업 중단) 시 비용: 선택한 월까지의 월별 흐름을 더한 값 + 사용자가 넣는 가정.
// 계약서가 있어야 알 수 있는 항목은 0으로 채우지 않고 null(Unknown)로 둔다.
export interface DropIn { month: number; penaltyRate: number; contractRatio: number; builder: number | null; site: number | null }
export interface DropOut { paid: number; constr: number; interest: number; recv: number; bal: number; remain: number; penalty: number; known: number; unknown: number }
export function dropCalc(s: Scn, d: DropIn): DropOut {
  const f = siteFlow(s), m = Math.max(0, Math.min(f.bal.length - 1, d.month));
  let paid = 0, recv = 0;
  for (let i = 0; i <= m; i++) { paid += f.pay[i]; recv += f.rec[i]; }
  const constr = (Math.min(m + 1, 39) * s.cost) / 39, bal = f.bal[m];
  const penalty = recv > 0 ? (REVENUE * d.contractRatio * d.penaltyRate) / 10000 : 0;
  const known = recv + bal + penalty + (d.builder ?? 0) + (d.site ?? 0);
  return { paid, constr, interest: paid - constr, recv, bal, remain: s.cost - constr, penalty, known, unknown: (d.builder === null ? 1 : 0) + (d.site === null ? 1 : 0) };
}
export const fmt = (v: number, d = 1) => v.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
