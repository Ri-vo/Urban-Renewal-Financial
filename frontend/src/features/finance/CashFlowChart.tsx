import type { reviewState } from '../../state';
import { compactWon, fullWon } from './money-format';
type Periods = NonNullable<ReturnType<typeof reviewState.currentResult>>['periods'];

const W = 960, H = 280, PAD_L = 64, PAD_R = 16, PAD_T = 16, PAD_B = 36;

function ticks(min: number, max: number) {
  const span = max - min || 1;
  const raw = span / 4;
  const pow = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * pow).find(s => s >= raw) ?? raw;
  const out: number[] = [];
  const end = Math.ceil(max / step) * step;
  for (let v = Math.floor(min / step) * step; v <= end + 1e-9; v += step) out.push(Math.round(v / step) * step);
  if (!out.includes(0) && min <= 0 && max >= 0) out.push(0);
  return out.sort((a, b) => a - b);
}

/** 월별 누적 잔액 막대 · 값은 현재 API 계산(월말 현금·부족액·차입잔액)에서만 온다. */
export function CashFlowChart({ periods, selectedMonth, onSelect }: { periods: Periods; selectedMonth?: string | null; onSelect?: (month: string) => void }) {
  if (!periods.length) return <p className="muted">월별 잔액 표시 보류 · 계산 기간 없음</p>;
  const values = periods.map(row => row.cash_deficit > 0 ? -row.cash_deficit : row.closing_cash);
  const max = Math.max(0, ...values), min = Math.min(0, ...values);
  const grid = ticks(min, max === min ? 1 : max);
  const lo = Math.min(min, grid[0]), hi = Math.max(max, grid.at(-1) ?? 1);
  const y = (v: number) => PAD_T + (hi - v) / (hi - lo || 1) * (H - PAD_T - PAD_B);
  const slot = (W - PAD_L - PAD_R) / periods.length;
  const barW = Math.max(0.5, Math.min(36, slot * 0.62));
  let peak = -1;
  let peakDebt = -Infinity;
  for (let i = 0; i < periods.length; i++) {
    const row = periods[i];
    const value = typeof row.opening_debt === 'number' ? row.opening_debt + row.debt_draw : NaN;
    if (!Number.isSafeInteger(value)) { peak = -1; break; }
    if (value > peakDebt) { peak = i; peakDebt = value; }
  }
  const every = Math.max(1, Math.ceil(periods.length / 12));
  const label = `${periods[0].month}부터 ${periods.at(-1)?.month}까지 ${periods.length}개 월의 월말 현금과 부족액 막대그래프입니다. 정확한 금액은 아래 월별 원장에서 확인하세요.`;
  return <figure className="cv-surface cv-chart peak-cashflow-chart">
    <div className="cv-chart-head"><figcaption className="cv-h2">월별 누적 잔액</figcaption>
      <div className="cv-chart-legend"><span><i style={{ background: '#D9D7CF' }} />월말 현금</span><span><i style={{ background: '#D0794A' }} />부족액</span><span><i style={{ background: '#543E35' }} />상환 전 최대 차입 월</span></div></div>
    <svg className="cv-bar-chart" viewBox={`0 0 ${W} ${H}`} role={onSelect ? "group" : "img"} aria-label={label}>
      {grid.map(v => <g key={v}>
        <line x1={PAD_L} x2={W - PAD_R} y1={y(v)} y2={y(v)} stroke={v === 0 ? '#26251E' : '#E6E5E0'} strokeWidth={v === 0 ? 1.2 : 1} vectorEffect="non-scaling-stroke" />
        <text x={PAD_L - 10} y={y(v) + 4} textAnchor="end" className="cv-bar-tick">{v === 0 ? '0' : compactWon(v)}</text>
      </g>)}
      {values.map((v, i) => {
        const x = PAD_L + slot * i + (slot - barW) / 2;
        const top = y(Math.max(0, v)), bottom = y(Math.min(0, v));
        const fill = i === peak ? '#543E35' : v < 0 ? '#D0794A' : '#D9D7CF';
        return <g key={periods[i].month} role={onSelect ? "button" : undefined} tabIndex={onSelect ? 0 : undefined} aria-label={periods[i].month} aria-pressed={onSelect ? selectedMonth === periods[i].month : undefined} onClick={() => onSelect?.(periods[i].month)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect?.(periods[i].month); } }}>
          {onSelect && <rect x={PAD_L + slot * i} y={PAD_T} width={slot} height={H-PAD_T-PAD_B} fill={selectedMonth === periods[i].month ? '#e2e8f0' : 'transparent'} /> }
          <rect x={x} y={top} width={barW} height={Math.max(v === 0 ? 0 : 1.5, bottom - top)} rx={Math.min(4, barW / 4)} fill={fill}><title>{`${periods[i].month} · ${v < 0 ? `부족 ${fullWon(-v)}` : `월말 현금 ${fullWon(v)}`}`}</title></rect>
          {i % every === 0 && <text x={x + barW / 2} y={H - 12} textAnchor="middle" className="cv-bar-tick">{periods[i].month}</text>}
        </g>;
      })}
    </svg>
    <p className="cv-tech">원 · 조달·상환을 반영한 월말 현금과 미충당 부족액입니다. 누적 순사업 CF와 구분합니다.</p>
  </figure>;
}
