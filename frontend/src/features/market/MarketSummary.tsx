import { obj, state, value, won } from './MarketEvidenceSections';
import type { MarketEvidence } from './market-contract';

/** Displays only values returned by the current analysis, never preview figures. */
export function MarketSummary({ result, currentPerM2 }: { result: MarketEvidence; currentPerM2: number | null }) {
  const analysis = result.analysis;
  const summary = obj(analysis?.summary);
  const distribution = obj(summary.complex_weighted_krw_per_exclusive_m2);
  const range = typeof distribution.q1 === 'number' && typeof distribution.q3 === 'number'
    ? `${won(distribution.q1)}–${won(distribution.q3)}` : '미확인';
  const count = typeof summary.complex_count === 'number' && typeof summary.transaction_count === 'number'
    ? `${value(summary.complex_count)}곳 · ${value(summary.transaction_count)}건` : '미확인';
  const metrics = [
    ['비교 단지 · 거래', count, '현재 선택 표본'],
    ['중앙값 · 원/전용㎡', won(distribution.median), '단지 가중'],
    ['중간 50% 범위', range, '단지 가중 · 원/전용㎡'],
    ['현재 가정 환산', currentPerM2 === null ? '미확인' : won(currentPerM2), '원/전용㎡ · 대상 확인 후'],
  ];
  return <section className="p32-design-summary" data-testid="market-summary">
    <h3>시장 요약</h3>
    <p>{result.site.names.join(' / ')} · {state(analysis?.state ?? result.indicators.resale_market.state)}</p>
    <div className="p32-design-metrics">{metrics.map(([label, number, basis]) =>
      <div key={label}><span>{label}</span><strong>{number}</strong><small>{basis}</small></div>)}</div>
    <p>수집 범위 {state(analysis?.coverage_state ?? summary.coverage_state ?? analysis?.state)} · 근거 판본 {value(analysis?.evidence_version)}</p>
  </section>;
}
