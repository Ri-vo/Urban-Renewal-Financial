import { Fragment } from 'react';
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
function priceRow(name: string, raw: unknown, transactionKey = 'normalized_price_distribution_krw', complexKey = 'complex_balanced_distribution_krw') {
  const r = obj(raw);
  return <tr key={name}><th scope="row">{name}</th><td>{state(r.state)}</td><td>{value(r.transaction_count)} / {value(r.complex_count)}</td>
    <td>{quartiles(r[transactionKey])}</td><td>{quartiles(r[complexKey])}</td>
    <td>{typeof r.largest_complex_share === 'number' ? value(r.largest_complex_share * 100) + '%' : '—'}</td></tr>;
}

export function Housing({ market, housingType, setHousingType }: { market: Fields; housingType: string; setHousingType: (s: string) => void }) {
  const h = obj(market.exploratory_housing_prices);
  const modelMap = obj(h.models);
  const model = obj(modelMap[housingType]);
  const c = obj(model.comparisons);
  const d = obj(model.range_diagnostics);
  const recency = obj(d.recency_common_complexes);
  const floor = obj(d.floor);
  const age = obj(d.building_age_at_contract_years);
  const hypothetical = obj(market.hypothetical_housing_price);
  const sale = rows(obj(h.official_sale_comparison).rows).filter(r => r.house_type === housingType);
  const primary = obj(c.primary);
  const headers = ['비교 조건', '자료 상태', '거래 건수 / 단지 수', '거래 기준 가격 분포', '단지 기준 가격 분포', '최다 거래 단지 비중'];
  return <section className="p32-reading-section"><h3>주택형 가격</h3>
    <label>공식 주택형 <select value={housingType} onChange={event => setHousingType(event.target.value)}>
      <option value="">선택</option>{Object.keys(modelMap).map(k => <option key={k}>{k}</option>)}</select></label>
    {!housingType && <p>{Object.keys(modelMap).length ? '주택형을 선택하면 공고 분양가와 주변 실거래를 확인할 수 있습니다.' : state(h.state)}</p>}
    {!!hypothetical.target_exclusive_m2 && <details className="p32-evidence-detail"><summary>입력한 면적의 참고 가격</summary>
      <p>{value(hypothetical.target_exclusive_m2)}㎡ · {state(hypothetical.state)} · {quartiles(hypothetical.price_distribution_krw)}</p>
    </details>}
    {!!model.target_exclusive_m2 && <>
      <p>전용 {value(model.target_exclusive_m2)}㎡{typeof h.observation_end === 'string' && ` · 관측 기준일 ${h.observation_end}`}</p>
      <dl className="p32-value-list">
        <div><dt>공고 분양가 · 세대당 최고 기본가</dt><dd>{[...new Set(sale.map(row => obj(row.announced).max_krw).filter(price => typeof price === 'number').map(won))].join(' / ') || '미확인'}</dd></div>
        <div><dt>주변 실거래 · 세대당 환산 중앙값</dt><dd>{won(obj(primary.complex_balanced_distribution_krw).median)}</dd></div>
        <div><dt>기본 24개월 관측 표본</dt><dd>{typeof primary.transaction_count === 'number' ? `${value(primary.transaction_count)}건` : '미확인'}</dd></div>
      </dl>
      <p>주변 실거래 가격은 관측된 거래를 선택한 전용면적으로 환산한 값입니다.</p>
      <details className="p32-evidence-detail"><summary>표본별 가격 산정 근거</summary>
        <p>가격 분포는 하위 25% 지점, 중앙값, 상위 25% 지점 순서입니다. 단지 기준은 각 단지를 같은 비중으로 반영합니다.</p>
        {typeof obj(h.area_evidence).basis === 'string' && <p>면적 확인 근거 · {value(obj(h.area_evidence).basis)}</p>}
        {typeof obj(model.indicative).price_distribution_krw === 'object' && <p>지역 가격으로 환산한 참고값 · {quartiles(obj(model.indicative).price_distribution_krw)}</p>}
        <Table heads={headers}>{[
        ['기본 24개월', c.primary], ['완화 24개월', c.relaxed], ['최근 12개월', c.recent_12m], ['최근 6개월', c.recent_6m],
        ['면적 ±2㎡', c.narrow_area], ['면적 ±10㎡', c.wider_area], ['500m', c.nearer], ['1,500m', c.wider_radius], ['2010년 이후 준공', c.newer],
      ].map(([name, r]) => priceRow(String(name), r))}</Table></details>
      <details className="p32-evidence-detail"><summary>연식·층·특정 단지의 영향 보기</summary>
        <Table heads={headers}>{[
          ['준공 0–5년', age['0_5']], ['준공 6–10년', age['6_10']], ['준공 11–20년', age['11_20']], ['준공 21년 이상', age['21_plus']],
          ['최다 거래 단지 제외', d.without_largest_complexes], ['공통 단지 직전 6개월', recency.previous_6m], ['공통 단지 최근 6개월', recency.latest_6m],
        ].map(([name, r]) => priceRow(String(name), r, 'transaction_weighted_krw', 'complex_weighted_krw'))}</Table>
        <p>층 차이 · {state(floor.state)} · {value(floor.complex_count)}단지 · {value(floor.matched_strata)}쌍 ·
          {typeof floor.complex_balanced_median_difference_pct === 'number' ? value(floor.complex_balanced_median_difference_pct) + '%' : '—'}</p>
        <p>{value(floor.basis)}</p>
      </details>
      {!!sale.length && <details className="p32-evidence-detail"><summary>공고 분양가와 주변 실거래</summary>
        {sale.map((r, i) => {
            const a = obj(r.announced);
            return <div className="p32-offering" key={i}>
              <p><strong>{state(a.supply_kind)}</strong> · 공고일 {value(a.publication_date)} · 세대당 최고 기본가 {won(a.max_krw)}</p>
              <Table heads={['주변 거래 조건', '세대당 환산 중앙값', '실거래 중앙값 대비 공고가 차이']} numeric={[1, 2]}>
                {Object.entries({ primary_24m: '기본 24개월', primary_recent_6m: '최근 6개월', relaxed_24m: '완화 24개월', nearby_age_0_5_24m: '준공 0–5년' }).filter(([scope]) => obj(r.comparisons)[scope] != null).map(([scope, label]) => {
              const b = obj(obj(r.comparisons)[scope]);
              return <tr key={scope}><th scope="row">{label}</th><td>{won(obj(b.resale_normalized_krw).median)}</td>
                <td>{typeof b.announced_max_vs_resale_median_pct === 'number'
                  ? value(b.announced_max_vs_resale_median_pct) + '%' : state(b.state)}</td></tr>;
            })}</Table>
            <details><summary>공급 조건과 계약 기간 원문</summary>
              <p>{value(a.supply_conditions)}</p>
              {Object.entries(obj(r.comparisons)).map(([key, item]) => {
                const b = obj(item);
                return <p key={key}>{key} · {Array.isArray(b.contract_window) && b.contract_window.join('–')} · {state(b.notice_relative_to_window)} · {quartiles(b.resale_normalized_krw)}</p>;
              })}
            </details></div>;
        })}
      </details>}
    </>}
  </section>;
}

export function Supply({ indicators }: { indicators: MarketEvidence['indicators'] }) {
  const supply = obj(indicators.supply);
  const occupancy = obj(indicators.occupancy);
  const unsold = obj(indicators.regional_unsold);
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
    {announcements.some(n => typeof obj(n.competition).general === 'object' || typeof obj(n.competition).special === 'object') &&
      <details className="p32-evidence-detail"><summary>공고별 청약 경쟁률 보기</summary>
      {announcements.filter(n => typeof obj(n.competition).general === 'object' || typeof obj(n.competition).special === 'object').map((n, i) => {
        const competition = obj(n.competition);
        const general = obj(competition.general);
        const special = obj(competition.special);
        return <div className="p32-offering" key={i}>
          <p><strong>{value(n.name)}</strong> · {state(n.kind)} · {value(n.published_date)}</p>
          <p>일반공급 {state(general.state)} · 특별공급 {state(special.state)}</p>
            {rows(general.models).map((m, j) => <details key={j}><summary>{value(m.house_type)} 경쟁률</summary>
              {rows(m.rows).map((r, k) => <p key={k}>{value(r.region_label ?? r.residence_label ?? r.residence_scope)} · {value(obj(r.rate).raw)} · {value(r.applications)}건</p>)}</details>)}
        </div>;
      })}
    </details>}
    {(typeof supply.project_units === 'number' || typeof occupancy.state === 'string' || typeof unsold.state === 'string') &&
      <details className="p32-evidence-detail"><summary>전체 사업 규모와 지역 공급 참고자료</summary>
    {typeof supply.project_units === 'number' && <p>사업 전체 {value(supply.project_units)}세대</p>}
    {typeof occupancy.state === 'string' && <p>입주예정 · {state(occupancy.state)}</p>}
    {rows(occupancy.candidates).map((r, i) => <p key={i}>{value(r.name)} · {value(r.expected_month)} · {value(r.estimated_units)}세대</p>)}
    {typeof unsold.state === 'string' && <p>지역 미분양 · {state(unsold.state)}
      {typeof unsold.unsold_units === 'number' && <> · {value(unsold.province)} {value(unsold.district)} · {value(unsold.reference_month)} · {value(unsold.unsold_units)}세대</>}</p>}
    </details>}
  </section>;
}

const sourceFields = [
  ['source', '출처'], ['source_name', '출처명'], ['provider', '제공기관'],
  ['name', '자료명'], ['basis', '근거'], ['reference_date', '기준일'],
  ['reference_month', '기준월'], ['observed_date', '관측일'],
  ['publication_date', '공고일'], ['notice_number', '고시번호'],
  ['project_number', '공식 사업번호'], ['url', '원문'], ['source_url', '원문'],
] as const;
function SourceFields({ record }: { record: unknown }) {
  const data = obj(record);
  return <dl>{sourceFields.map(([key, label]) => {
    const v = data[key];
    if ((typeof v !== 'string' || !v) && typeof v !== 'number') return null;
    return <Fragment key={key}><dt>{label}</dt><dd>{typeof v === 'string' && /^https?:\/\//i.test(v)
      ? <a href={v} target="_blank" rel="noreferrer">원문 열기</a> : value(v)}</dd></Fragment>;
  })}</dl>;
}

const limitationCopy: Record<string, string> = {
  'Existing-apartment resale evidence; no new-build premium or announced sale price.': '기존 아파트 실거래를 관측했습니다. 신축 프리미엄과 공고 분양가는 관측 가격에 포함되지 않습니다.',
  'Quartiles describe sample dispersion, not prediction intervals.': '사분위수는 관측 표본의 가격 분포를 보여줍니다.',
  'Full Site boundary and independent underlying contracts unverified.': '사업지 전체 경계와 개별 계약 원문은 확인되지 않았습니다.',
  'Geocoding selection and district-month gaps can influence the sample.': '거래 위치 연결 여부와 시군구별 수집 기간의 공백이 표본에 영향을 줄 수 있습니다.',
};

export function Sources({ evidence }: { evidence: MarketEvidence }) {
  const m = evidence.indicators.resale_market;
  const h = obj(m.exploratory_housing_prices);
  const links = [...new Set(evidence.site.sources.filter(u => /^https?:\/\//i.test(u)))];
  const limitations = Array.isArray(h.limitations) ? h.limitations : [];
  return <section className="p32-reading-section"><h3>출처 및 제한사항</h3>
    <p>기존 아파트 실거래 자료{typeof m.observed_date === 'string' && ` · 관측 기준일 ${m.observed_date}`}</p>
    <p>주변 가격 비교에 참고할 수 있습니다. 신축 프리미엄과 공고 분양가는 실거래 관측 가격에 포함되지 않습니다.</p>
    {!!links.length && <ul className="p32-source-links">{links.map((u, i) => <li key={u}><a href={u} target="_blank" rel="noreferrer">사업지 자료 원문{links.length > 1 && ` ${i + 1}`}</a></li>)}</ul>}
    <details className="p32-evidence-detail"><summary>자료별 출처와 활용 한계 보기</summary>
    {typeof h.spatial_scope === 'string' && <p>관측 범위 근거 · {h.spatial_scope}</p>}
    <SourceFields record={m.source} /><SourceFields record={m.district_scope_provenance} />
    <SourceFields record={h.area_evidence} />
    <SourceFields record={obj(evidence.indicators.occupancy).reference} />
    <SourceFields record={obj(evidence.indicators.regional_unsold).provenance} />
    {limitations.length > 0 && <>
      <ul>{limitations.filter(item => item !== 'Existing-apartment resale evidence; no new-build premium or announced sale price.').map((item, i) => <li key={i}>{limitationCopy[value(item)] ?? value(item)}</li>)}</ul>
      <details><summary>활용 제한 원문</summary><ul>{limitations.map((item, i) => <li key={i}>{value(item)}</li>)}</ul></details>
    </>}
    </details>
  </section>;
}
