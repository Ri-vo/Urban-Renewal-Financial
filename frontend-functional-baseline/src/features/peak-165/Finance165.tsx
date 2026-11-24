import { useState, type ReactNode } from 'react';

/** #165 Finance result layout. The X1 controller supplies verified semantics. */
export interface FinanceStat165 { label: string; value: string; }
export interface CashPeriod165 {
  month: string;
  receipts: number; payments: number; debtDraw: number;
  interestPaid: number; closingCash: number; cashDeficit: number;
}
const formatter = new Intl.NumberFormat('ko-KR');
const columns: { key: keyof CashPeriod165; title: string }[] = [
  { key:'month',title:'월' },{key:'receipts',title:'수납'},{key:'payments',title:'지급'},
  {key:'debtDraw',title:'신규 차입'},{key:'interestPaid',title:'이자'},
  {key:'closingCash',title:'월말 현금'},{key:'cashDeficit',title:'월말 부족액'},
];

export function Finance165Result({
  profitability, financing, periods, safety, details,
}: {
  profitability: readonly FinanceStat165[];
  financing: readonly FinanceStat165[];
  periods: readonly CashPeriod165[];
  safety?: ReactNode;
  details?: ReactNode;
}) {
  const [allPeriods, setAllPeriods] = useState(false);
  const shown = allPeriods ? periods : periods.slice(0, 4);
  const max = Math.max(1, ...periods.flatMap(period => [period.closingCash,period.cashDeficit]));
  return <div className="v165-finance-result" role="region" aria-label="현재 가정 경제성 요약">
    {safety}
    <section className="v165-finance-summary" aria-labelledby="v165-finance-result-title">
      <h2 id="v165-finance-result-title">결과 요약</h2>
      <div className="v165-finance-summary-grid">
        <article className="v165-surface v165-finance-stat-card"><h3>사업수지</h3>
          <dl>{profitability.map(item => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl>
          <p>현재 계산 범위에 따른 가정값이며 전체 사업의 확정 수익률이 아닙니다</p>
        </article>
        <article className="v165-surface v165-finance-stat-card"><h3>자금</h3>
          <dl>{financing.map(item => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl>
          <p>PF 적격·약정 한도·분배 가능 여부는 별도 검증 대상입니다</p>
        </article>
      </div>
    </section>
    <div className="v165-finance-scenario">
      <span>기본 조건과 스트레스 조건을 별도로 계산하고 결과를 비교합니다</span>
      <a href="#scenario-comparison-heading" className="v165-button secondary">조건 비교 보기</a>
    </div>
    <section className="v165-surface v165-finance-chart" aria-labelledby="v165-finance-cash-title">
      <h2 id="v165-finance-cash-title">월별 현금·부족 추이</h2>
      <p>현재 계산의 월말 현금·월말 자금 부족액입니다. 누적 순사업 현금흐름과 동일한 지표가 아닙니다.</p>
      <div className="v165-finance-plot" role="img" aria-label="월말 현금과 부족액을 별도로 나타낸 막대그래프">
        {periods.map(item => <div className="v165-finance-month" key={item.month}
          title={item.month + ': 월말 현금 ' + formatter.format(item.closingCash) + '원, 부족액 ' + formatter.format(item.cashDeficit) + '원'}>
          <div className="v165-finance-positive"><span style={{ height: Math.max(0,Math.min(100,item.closingCash/max*100)) + '%' }} /></div>
          <div className="v165-finance-axis" />
          <div className="v165-finance-negative"><span style={{ height: Math.max(0,Math.min(100,item.cashDeficit/max*100)) + '%' }} /></div>
          <small>{item.month.slice(5)}</small>
        </div>)}
      </div>
      <div className="v165-finance-legend"><span>■ 월말 현금</span><span>■ 월말 부족액</span><span>단위 원</span></div>
    </section>
    <section className="v165-finance-ledger">
      <header><div><h2>월별 원장</h2><p>단위 원 · 현재 가정 범위의 월말 수지</p></div>
        <button className="v165-button secondary" type="button" disabled={periods.length <= 4}
          onClick={() => setAllPeriods(value => !value)}>{allPeriods ? '첫 4개월만 보기' : '전체 기간 보기'}</button>
      </header>
      <div className="v165-surface v165-finance-table">
        <table aria-label="월별 원장 (원)"><thead><tr>{columns.map(col => <th key={col.key}>{col.title}</th>)}</tr></thead>
          <tbody>{shown.map(row => <tr key={row.month}>{columns.map(col => <td key={col.key}>
            {col.key === 'month' ? row.month : formatter.format(row[col.key] as number)}
          </td>)}</tr>)}</tbody></table>
      </div>
      {details && <details className="v165-finance-advanced"><summary>전체 항목 및 입력 근거 확인</summary>{details}</details>}
    </section>
  </div>;
}
