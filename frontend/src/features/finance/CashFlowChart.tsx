import { useId } from 'react';
import type { reviewState } from '../../state';
type Periods = NonNullable<ReturnType<typeof reviewState.currentResult>>['periods'];
// Presentation only. Values come exclusively from the current API CalculationRun.
export function CashFlowChart({
  periods
}: {
  periods: Periods;
}) {
  const id = useId();
  if (!periods.length) return <p className="muted">월별 잔액 표시 보류 · 계산 기간 없음</p>;
  const maximum = Math.max(1, ...periods.flatMap(row => [row.closing_cash, row.cash_deficit]));
  const minimum = Math.min(0, ...periods.map(row => row.closing_cash));
  const x = (index: number) => 48 + (periods.length === 1 ? 420 : index / (periods.length - 1) * 840);
  const y = (value: number) => 232 - (value - minimum) / (maximum - minimum) * 196;
  const path = (key: 'closing_cash' | 'cash_deficit') => periods.map((row, index) => `${index ? 'L' : 'M'}${x(index)},${y(row[key])}`).join(' ');
  return <figure className="peak-cashflow-chart">
    <figcaption>월별 누적 잔액</figcaption><p className="muted">원 · 조달·상환을 반영한 월말 현금과 미충당 부족액입니다. 누적 순사업 CF와 구분합니다.</p>
    <svg viewBox="0 0 936 272" role="img" aria-labelledby={`${id}-title ${id}-desc`}>
      <title id={`${id}-title`}>현재 계산의 월말 현금·부족액 추이</title><desc id={`${id}-desc`}>{periods[0].month}부터 {periods.at(-1)?.month}까지 {periods.length}개 월의 계산값입니다. 정확한 금액은 아래 월별 원장에서 확인하세요.</desc>
      <line x1="48" x2="888" y1={y(0)} y2={y(0)} stroke="var(--control-line)" />
      <text x="48" y="20" fill="var(--muted)" fontSize="13">{maximum.toLocaleString('ko-KR')}원</text>
      <path d={path('closing_cash')} stroke="var(--accent)" strokeWidth="2.5" fill="none" />
      <path d={path('cash_deficit')} stroke="var(--orange-strong)" strokeWidth="2.5" strokeDasharray="6 4" fill="none" />
      {periods.length === 1 && <><circle cx={x(0)} cy={y(periods[0].closing_cash)} r="4" fill="var(--accent)" /><circle cx={x(0)} cy={y(periods[0].cash_deficit)} r="4" fill="var(--orange-strong)" /></>}
    </svg>
    <div className="peak-chart-labels"><span>{periods[0].month}</span><span>실선 · 월말 현금　점선 · 부족액</span><span>{periods.at(-1)?.month}</span></div>
  </figure>;
}
