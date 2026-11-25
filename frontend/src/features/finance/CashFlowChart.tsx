import type { reviewState } from '../../state';
type Periods = NonNullable<ReturnType<typeof reviewState.currentResult>>['periods'];

/** 월별 누적 잔액 막대 · 캔버스 v0.4. 값은 현재 API 계산(월말 현금·부족액·차입잔액)에서만 온다. */
export function CashFlowChart({ periods }: { periods: Periods }) {
  if (!periods.length) return <p className="muted">월별 잔액 표시 보류 · 계산 기간 없음</p>;
  const values = periods.map(row => row.cash_deficit > 0 ? -row.cash_deficit : row.closing_cash);
  const top = Math.max(1, ...values);
  const bottom = Math.max(1, ...values.map(value => -value));
  const scale = 220 / (top + bottom);
  const peak = periods.reduce((best, row, index) => row.closing_debt > periods[best].closing_debt ? index : best, 0);
  const label = `${periods[0].month}부터 ${periods.at(-1)?.month}까지 ${periods.length}개 월의 월말 현금과 부족액입니다. 정확한 금액은 아래 월별 원장에서 확인하세요.`;
  return <figure className="cv-surface cv-chart peak-cashflow-chart">
    <div className="cv-chart-head"><figcaption className="cv-h2">월별 누적 잔액</figcaption>
      <div className="cv-chart-legend"><span><i style={{ background: '#D9D7CF' }} />잔액</span><span><i style={{ background: '#D0794A' }} />부족</span><span><i style={{ background: '#543E35' }} />최대 차입 월</span></div></div>
    <div role="img" aria-label={label} className="cv-chart-body">
      <div className="cv-chart-pos" style={{ height: Math.round(top * scale) }}>{values.map((value, index) => <span key={periods[index].month} style={{ height: Math.max(0, Math.round(value * scale)), background: index === peak && value > 0 ? '#543E35' : '#D9D7CF' }} />)}</div>
      <div className="cv-chart-axis" />
      <div className="cv-chart-neg" style={{ height: Math.round(bottom * scale) }}>{values.map((value, index) => <span key={periods[index].month} style={{ height: Math.max(0, Math.round(-value * scale)), background: index === peak ? '#543E35' : '#D0794A' }} />)}</div>
    </div>
    <div className="cv-chart-foot"><span>{periods[0].month}</span><span>{periods.at(-1)?.month}</span></div>
    <p className="cv-tech">원 · 조달·상환을 반영한 월말 현금과 미충당 부족액입니다. 누적 순사업 CF와 구분합니다.</p>
  </figure>;
}
