import type { Comparison } from './contracts';
import type { ReactNode } from 'react';

export type ComparisonView = Comparison['comparison'];

const labels = {
  revenue: '수입', cost_before_finance: '금융 전 비용', finance_cost: '금융비용',
  project_profit: '범위 내 이익', closing_cash: '최종 현금', maximum_cash_deficit: '최대 부족금액',
  peak_debt_before_repayment: '상환 전 최대 차입',
};

const monthly = [
  ['closing_cash', '현금 차이'], ['closing_debt', '차입잔액 차이'],
  ['principal_repayment', '상환 차이'], ['interest_paid', '이자 차이'],
] as const;

export function comparisonAmount(value: number | null) {
  return value === null ? '미산정' : value.toLocaleString('ko-KR');
}

export function ScenarioComparison({ comparison, ready, onCompare, timing }: {
  comparison: ComparisonView | null;
  ready: boolean;
  onCompare: () => void;
  timing?: ReactNode;
}) {
  return <section className="card">
    <p className="eyebrow">03 / SCENARIO COMPARISON</p><h2>기준 A와 대안 B</h2>
    <p>차이 = 대안 − 기준 · 동일 사업지 / 기준일 / 단위 / 회계 범위만 비교</p>
    <button disabled={!ready} onClick={onCompare}>현재 대안으로 A/B 비교</button>
    {comparison?.state === 'comparable' ? <>
      <p>scenario_only · {comparison.legal_status}</p>
      <table><caption>A/B 비교 (원)</caption>
        <thead><tr>{['지표', '기준 A', '대안 B', '차이 B−A'].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{Object.entries(labels).map(([key, label]) => {
          const metric = comparison.metrics[key as keyof typeof labels];
          return <tr key={key}><th scope="row">{label}</th><td>{comparisonAmount(metric.baseline)}</td>
            <td>{comparisonAmount(metric.alternative)}</td>
            <td>{metric.reason ? `미산정 · ${metric.reason}` : comparisonAmount(metric.delta)}</td></tr>;
        })}</tbody>
      </table>
      <table><caption>월별 차이 (원)</caption>
        <thead><tr><th scope="col">월</th>{monthly.map(([key, label]) => <th scope="col" key={key}>{label}</th>)}</tr></thead>
        <tbody>{comparison.periods.map(period => <tr key={period.month}><th scope="row">{period.month}</th>
          {monthly.map(([key]) => <td key={key}>{comparisonAmount(period.metrics[key].delta)}</td>)}</tr>)}</tbody>
      </table>
      <p className="muted">변경 입력 · {comparison.changed_input_paths.join(', ')}</p>
    </> : <p className="bad">비교 불가 · {comparison?.reason ?? '유효한 현재 A/B 계산이 필요합니다.'}</p>}
    {timing}
  </section>;
}
