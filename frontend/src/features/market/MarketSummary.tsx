import { displayWon, exactWon } from '../finance/money-format';
import { obj, state, value } from './MarketEvidenceSections';
import type { MarketEvidence } from './market-contract';

/** Displays only values returned by the current analysis, never preview figures. */
export function MarketSummary({ result, currentPerM2 }: { result: MarketEvidence; currentPerM2?: number | null }) {
  const analysis = result.analysis;
  const summary = obj(analysis?.summary);
  const distribution = obj(summary.complex_weighted_krw_per_exclusive_m2);
  const range = typeof distribution.q1 === 'number' && typeof distribution.q3 === 'number'
    ? `${displayWon(distribution.q1)}–${displayWon(distribution.q3)}` : '미확인';
  const count = typeof summary.complex_count === 'number' && typeof summary.transaction_count === 'number'
    ? `${value(summary.complex_count)}곳 · ${value(summary.transaction_count)}건` : '미확인';
  const metrics = [
    ['중앙값 · 원/전용㎡', displayWon(distribution.median, '미확인'), '단지 가중', exactWon(distribution.median)],
    ['중간 50% 범위', range, '단지 가중 · 원/전용㎡', exactWon(distribution.q1) + '–' + exactWon(distribution.q3)],
    ['비교 단지 · 거래', count, '현재 선택 표본'],
  ];
  if (currentPerM2 !== undefined) {
    metrics.push(['현재 가정 환산', displayWon(currentPerM2, '미확인'), '원/전용㎡ · 대상 확인 후', exactWon(currentPerM2)]);
  }
  return <section className="p32-design-summary" data-testid="market-summary">
    <h3>시장 요약</h3>
    <p>{result.site.names.join(' / ')} · {state(analysis?.state ?? result.indicators.resale_market.state)}</p>
    {analysis?.state === 'empty' && <p className="p32-status">자료 조회를 완료했습니다. 현재 조건에 맞는 거래가 없습니다. 기간이나 범위를 바꿔 다시 조회하세요.</p>}
    {analysis?.state === 'unavailable' && <p className="p32-status">이 범위의 비교 거래 자료가 제공되지 않습니다. 공간 기준을 바꾸거나 다른 참고 사업지를 확인하세요.</p>}
    {analysis?.state !== 'empty' && analysis?.state !== 'unavailable' && <><div className="p32-design-metrics">{metrics.map(([label, number, basis, exact]) =>
      <div key={label}><span>{label}</span><strong title={exact}>{number}</strong><small>{basis}</small></div>)}</div>
    <details><summary>정확한 금액 보기</summary><dl>{metrics.filter(([, , , exact]) => exact).map(([label, , , exact]) => <div key={label}><dt>{label}</dt><dd>{exact}</dd></div>)}</dl></details></>}
    <p>수집 범위 {state(analysis?.coverage_state ?? summary.coverage_state ?? analysis?.state)}</p>
  </section>;
}
