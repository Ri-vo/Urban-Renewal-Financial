import { useId } from 'react';
import type { reviewState } from '../../state';
type Periods = NonNullable<ReturnType<typeof reviewState.currentResult>>['periods'];

/** Presentation of two distinct API-supported cash metrics, never an invented cumulative CF. */
export function CashFlowChart({ periods }: { periods: Periods }) {
  const id = useId();
  if (!periods.length) return <p className="muted">월별 잔액 표시 보류 · 계산 기간 없음</p>;
  const maximum = Math.max(1, ...periods.flatMap(row => [row.closing_cash, row.cash_deficit]));
  const peakDebt = Math.max(0, ...periods.flatMap(row => typeof row.opening_debt === 'number' ? [row.opening_debt + row.debt_draw] : []));
  return <figure className="peak-cashflow-chart peak-finance-bars">
    <figcaption>월별 현금·부족 추이</figcaption>
    <p className="muted">현재 계산에서 확인된 월말 현금과 월말 자금 부족액을 각각 표시합니다 · 누적 순사업 CF나 PF 약정 초과액으로 해석하지 않습니다</p>
    <div role="img" className="peak-finance-bars-plot" aria-labelledby={id + '-title ' + id + '-desc'}>
      <span id={id + '-title'} className="peak-sr-only">월별 현금과 미충당 부족액 막대그래프</span>
      <span id={id + '-desc'} className="peak-sr-only">{periods[0].month}부터 {periods.at(-1)?.month}까지 {periods.length}개 월</span>
      {periods.map(row => {
        const cashHeight = Math.max(0, Math.min(100, row.closing_cash / maximum * 100));
        const deficitHeight = Math.max(0, Math.min(100, row.cash_deficit / maximum * 100));
        const isPeak = peakDebt > 0 && typeof row.opening_debt === 'number' && row.opening_debt + row.debt_draw === peakDebt;
        return <div className="peak-finance-bar-month" key={row.month} title={row.month + ' · 월말 현금 ' + row.closing_cash.toLocaleString('ko-KR') + '원 · 부족액 ' + row.cash_deficit.toLocaleString('ko-KR') + '원'}>
          <div className="peak-finance-bar-positive">
            <span className="cash" style={{ height: cashHeight + '%' }} />
          </div>
          <div className="peak-finance-bar-axis" />
          <div className="peak-finance-bar-negative">
            <span className="deficit" style={{ height: deficitHeight + '%' }} />
          </div>
          <small>{row.month.slice(5)}</small>
          {isPeak && <span className="peak-finance-peak">최대 차입</span>}
        </div>;
      })}
    </div>
    <div className="peak-finance-bars-legend"><span>■ 월말 현금</span><span>■ 월말 자금 부족</span><span>단위 원 · 정확한 금액은 월별 원장 참조</span></div>
  </figure>;
}
