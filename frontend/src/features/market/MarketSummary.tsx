import { displayWon, exactWon } from '../finance/money-format';
import { obj, state, value } from './MarketEvidenceSections';
import type { MarketEvidence } from './market-contract';

const isPrice = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value) && value >= 0;

function PriceRange({ lower, median, upper }: { lower: number; median: number; upper: number }) {
  const position = (median - lower) / (upper - lower) * 100;
  return <figure className="p32-price-range" aria-label="단지 가중 실거래가격의 중간 50% 범위">
    <figcaption>중간 50% 범위 · 전용㎡당</figcaption>
    <div className="p32-price-plot">
      <div className="p32-price-track" aria-hidden="true">
        <span className="p32-price-point" style={{ left: 0 }} />
        <span className="p32-price-point" style={{ left: '100%' }} />
        <span className="p32-price-point p32-price-point-median" style={{ left: position + '%' }} />
      </div>
      <dl>{[['하단', lower], ['참고가격', median], ['상단', upper]].map(([label, amount]) =>
        <div key={label}><dt>{label}</dt><dd title={exactWon(amount)}>{displayWon(amount)}</dd></div>)}</dl>
    </div>
  </figure>;
}

function appliedConditions(filters: Record<string, unknown>) {
  const { months, scope, radius_m: radius, area_min: minArea, area_max: maxArea, age_min: minAge, age_max: maxAge } = filters;
  return [
    typeof months === 'number' && `최근 ${months}개월`,
    scope === 'district' ? '행정구' : typeof radius === 'number' && `반경 ${value(radius)}m`,
    typeof minArea === 'string' && typeof maxArea === 'string' && `전용 ${minArea}~${maxArea}㎡`,
    typeof minAge === 'number' && typeof maxAge === 'number' ? `건축연령 ${minAge}~${maxAge}년`
      : typeof minAge === 'number' ? `건축연령 ${minAge}년 이상`
      : typeof maxAge === 'number' && `건축연령 ${maxAge}년 이하`,
  ].filter(Boolean).join(' · ');
}

/** Displays only values returned by the current analysis, never preview figures. */
export function MarketSummary({ result, currentPerM2, showCurrentRange = false }: { result: MarketEvidence; currentPerM2?: number | null; showCurrentRange?: boolean }) {
  const analysis = result.analysis;
  const summary = obj(analysis?.summary);
  const evidenceState = analysis?.state ?? result.indicators.resale_market.state;
  const coverageState = analysis?.coverage_state ?? summary.coverage_state;
  const distribution = obj(summary.complex_weighted_krw_per_exclusive_m2);
  const range = isPrice(distribution.q1) && isPrice(distribution.q3) && distribution.q1 <= distribution.q3
    ? `${displayWon(distribution.q1)}–${displayWon(distribution.q3)}` : '미확인';
  const count = typeof summary.complex_count === 'number' && typeof summary.transaction_count === 'number'
    ? `${value(summary.complex_count)}곳 · ${value(summary.transaction_count)}건` : '미확인';
  const metrics = [
    ['중앙값 · 원/전용㎡', displayWon(distribution.median, '미확인'), '단지 가중', exactWon(distribution.median)],
    ['중간 50% 범위', range, '단지 가중 · 원/전용㎡', exactWon(distribution.q1) + '–' + exactWon(distribution.q3)],
    ['비교 단지 · 거래', count, '현재 선택 표본'],
  ];
  const conditions = showCurrentRange && appliedConditions(obj(analysis?.filters));
  const { q1: lower, median, q3: upper } = distribution;
  const rangeChart = showCurrentRange && isPrice(lower) && isPrice(median) && isPrice(upper) &&
    lower < upper && lower <= median && median <= upper
    ? <PriceRange lower={lower} median={median} upper={upper} /> : null;
  if (currentPerM2 !== undefined && (!showCurrentRange || currentPerM2 !== null)) {
    metrics.push(['현재 가정 환산', displayWon(currentPerM2, '미확인'), '원/전용㎡ · 대상 확인 후', exactWon(currentPerM2)]);
  }
  return <section className="p32-design-summary" data-testid="market-summary">
    <h3>{showCurrentRange ? '주변 아파트는 얼마에 거래되고 있나요?' : '시장 요약'}</h3>
    <p>{result.site.names.join(' / ')} · {state(evidenceState)}</p>
    {analysis?.state === 'empty' && <p className="p32-status">자료 조회를 완료했습니다. 현재 조건에 맞는 거래가 없습니다. 기간이나 범위를 바꿔 다시 조회하세요.</p>}
    {analysis?.state === 'unavailable' && <p className="p32-status">이 범위의 비교 거래 자료가 제공되지 않습니다. 공간 기준을 바꾸거나 다른 참고 사업지를 확인하세요.</p>}
    {analysis?.state !== 'empty' && analysis?.state !== 'unavailable' && <><div className={rangeChart ? 'p32-current-prices' : undefined}>
      <div className="p32-design-metrics">{(rangeChart ? metrics.filter((_, index) => index !== 1) : metrics).map(([label, number, basis, exact]) =>
      <div key={label}><span>{label}</span><strong title={exact}>{number}</strong><small>{basis}</small></div>)}</div>
      {rangeChart}
    </div>
    <details><summary>정확한 금액 보기</summary><dl>{metrics.filter(([, , , exact]) => exact).map(([label, , , exact]) => <div key={label}><dt>{label}</dt><dd>{exact}</dd></div>)}</dl></details></>}
    {conditions && <p className="p32-applied-conditions"><strong>적용된 조사 조건</strong> · {conditions}</p>}
    {typeof coverageState === 'string' && coverageState !== evidenceState && <p>수집 범위 {state(coverageState)}</p>}
  </section>;
}
