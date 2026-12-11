import type { ReactNode } from 'react';
import type { MarketEvidence } from './market-contract';

export type Fields = Record<string, unknown>;
export function obj(value: unknown): Fields {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Fields : {};
}
export function rows(value: unknown): Fields[] { return Array.isArray(value) ? value.map(obj) : []; }
export function value(raw: unknown): string {
  if (typeof raw === 'number') return new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 4 }).format(raw);
  return typeof raw === 'string' && raw ? raw : '—';
}
export function won(raw: unknown): string { return typeof raw === 'number' ? value(raw) + '원' : '—'; }
export function quartiles(raw: unknown): string {
  const r = obj(raw);
  return typeof r.median === 'number' ? [r.q1, r.median, r.q3].map(won).join(' / ') : '—';
}
export function state(v: unknown) {
  const labels: Record<string, string> = {
    available: '자료 있음', observed: '관측', observed_association: '관측상 차이', partial_coverage: '일부 범위',
    housing_type_estimate: '탐색 추정', indicative_basis: '행정구 지표 근거', indicative_conversion: '지표성 환산',
    hypothetical_scenario: '가정 시나리오', insufficient_sample: '표본 부족', unavailable: '자료 없음',
    spatial_unavailable: '공간 자료 없음', empty: '정상 조회 0건', unsupported: '미지원',
    out_of_coverage: '자료 기간 밖', exploratory: '탐색 근거', target_area_unavailable: '공식 주택형 미확정',
    candidate: '연결 후보', ambiguous: '복수 후보 · 확인 필요', verified_match: '연결 확인',
    notice_before_window: '공고일이 거래창 이전', notice_after_window: '공고일이 거래창 이후', notice_within_window: '공고일이 거래창 안',
    initial: '최초 공급', remaining: '잔여 세대',
  };
  return labels[String(v)] ?? value(v);
}
export function Table({ heads, children, numeric = [] }: { heads: string[]; children: ReactNode; numeric?: number[] }) {
  return <div className="p32-table"><table><colgroup>{heads.map((head, index) =>
    <col key={head} className={numeric.includes(index) ? 'p32-number-column' : undefined} />)}</colgroup><thead><tr>{heads.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
    <tbody>{children}</tbody></table></div>;
}
export function Housing({ market, housingType, setHousingType }: { market: Fields; housingType: string; setHousingType: (s: string) => void }) {
  const h = obj(market.exploratory_housing_prices);
  const modelMap = obj(h.models);
  const model = obj(modelMap[housingType]);
  const c = obj(model.comparisons);
  const sale = rows(obj(h.official_sale_comparison).rows).filter(r => r.house_type === housingType);
  const primary = obj(c.primary);
  return <section className="p32-reading-section"><h3>주택형 가격</h3>
    <label>공식 주택형 <select value={housingType} onChange={event => setHousingType(event.target.value)}>
      <option value="">선택</option>{Object.keys(modelMap).map(k => <option key={k}>{k}</option>)}</select></label>
    {!housingType && <p>{Object.keys(modelMap).length ? '주택형을 선택하면 공고 분양가와 주변 실거래를 확인할 수 있습니다.' : state(h.state)}</p>}
    {!!model.target_exclusive_m2 && <>
      <p>전용 {value(model.target_exclusive_m2)}㎡{typeof h.observation_end === 'string' && ` · 관측 기준일 ${h.observation_end}`}</p>
      <dl className="p32-value-list">
        <div><dt>공고 분양가 · 세대당 최고 기본가</dt><dd>{[...new Set(sale.map(row => obj(row.announced).max_krw).filter(price => typeof price === 'number').map(won))].join(' / ') || '미확인'}</dd></div>
        <div><dt>주변 실거래 · 세대당 환산 중앙값</dt><dd>{won(obj(primary.complex_balanced_distribution_krw).median)}</dd></div>
        <div><dt>기본 24개월 관측 표본</dt><dd>{typeof primary.transaction_count === 'number' ? `${value(primary.transaction_count)}건` : '미확인'}</dd></div>
      </dl>
      <p>주변 실거래 가격은 관측된 거래를 선택한 전용면적으로 환산한 값입니다.</p>
    </>}
  </section>;
}

export function Supply({ indicators }: { indicators: MarketEvidence['indicators'] }) {
  const supply = obj(indicators.supply);
  const announcements = rows(supply.announcements);
  return <section className="p32-reading-section"><h3>공급·청약</h3>
    {typeof supply.new_supply_units === 'number' && <p>최초 공급 <strong>{value(supply.new_supply_units)}세대</strong></p>}
    {!!announcements.length ? <Table heads={['공고', '공고일', '공급 (세대)', '청약 접수 기간']} numeric={[2]}>
      {announcements.map((n, i) => <tr key={i}><th scope="row">{value(n.name)}{typeof n.kind === 'string' && <small className="p32-table-note">{state(n.kind)}</small>}</th>
        <td>{value(n.published_date)}</td><td>{value(n.notice_supply_units)}</td>
        <td>{typeof n.subscription_start === 'string' || typeof n.subscription_end === 'string'
          ? [n.subscription_start, n.subscription_end].filter((date, index, dates) => typeof date === 'string' && dates.indexOf(date) === index).map(value).join(' ~ ')
          : '미확인'}</td></tr>)}
    </Table> : <p>확인된 모집 공고가 없습니다.</p>}
  </section>;
}

export function Sources({ evidence }: { evidence: MarketEvidence }) {
  const m = evidence.indicators.resale_market;
  const links = [...new Set(evidence.site.sources.filter(u => /^https?:\/\//i.test(u)))];
  return <section className="p32-reading-section"><h3>출처 및 제한사항</h3>
    <p>기존 아파트 실거래 자료{typeof m.observed_date === 'string' && ` · 관측 기준일 ${m.observed_date}`}</p>
    <p>주변 가격 비교에 참고할 수 있습니다. 신축 프리미엄과 공고 분양가는 실거래 관측 가격에 포함되지 않습니다.</p>
    {!!links.length && <ul className="p32-source-links">{links.map((u, i) => <li key={u}><a href={u} target="_blank" rel="noreferrer">사업지 자료 원문{links.length > 1 && ` ${i + 1}`}</a></li>)}</ul>}
  </section>;
}
