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
    {analysis?.state === 'empty' && <p className="p32-status">자료 조회를 완료했습니다. 현재 조건에 맞는 거래가 없습니다. 기간이나 범위를 바꿔 다시 조회하세요.</p>}
    {analysis?.state === 'unavailable' && <p className="p32-status">이 범위의 비교 거래 자료가 제공되지 않습니다. 공간 기준을 바꾸거나 다른 참고 사업지를 확인하세요.</p>}
    <div className="p32-design-metrics">{metrics.map(([label, number, basis]) =>
      <div key={label}><span>{label}</span><strong>{number}</strong><small>{basis}</small></div>)}</div>
    <p>수집 범위 {state(analysis?.coverage_state ?? summary.coverage_state ?? analysis?.state)}</p>
  </section>;
}
