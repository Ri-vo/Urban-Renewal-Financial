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
  const headers = ['표본', '상태', '거래 / 단지', '거래 가중 Q1 / 중앙 / Q3', '단지 가중 Q1 / 중앙 / Q3', '최대 단지 비중'];
  return <section><h3>주택형 가격</h3>
    <label>공식 주택형 <select value={housingType} onChange={event => setHousingType(event.target.value)}>
      <option value="">선택</option>{Object.keys(modelMap).map(k => <option key={k}>{k}</option>)}</select></label>
    <p>가정 전용면적 환산 {hypothetical.target_exclusive_m2 ? <>{value(hypothetical.target_exclusive_m2)}㎡ · {state(hypothetical.state)} · {quartiles(hypothetical.price_distribution_krw)}</> : '상단 필터에서 면적을 입력하세요.'}</p>
    {!housingType && <p>{Object.keys(modelMap).length ? '주택형을 선택하면 관측과 민감도를 볼 수 있습니다.' : state(h.state)}</p>}
    {!!model.target_exclusive_m2 && <>
      <p>전용 {value(model.target_exclusive_m2)}㎡ · {value(obj(h.area_evidence).basis)} · {value(h.observation_end)}까지</p>
      <dl className="p32-value-list">
        <div><dt>공고 최고 기본가 · 원/세대</dt><dd>{[...new Set(sale.map(row => won(obj(row.announced).max_krw)))].join(' / ') || '미확인'}</dd></div>
        <div><dt>기본 24개월 관측 · 단지 가중 중앙값</dt><dd>{won(obj(obj(c.primary).complex_balanced_distribution_krw).median)} · {value(obj(c.primary).transaction_count)}건</dd></div>
        <div><dt>지표성 환산 · 원/세대</dt><dd>{quartiles(obj(model.indicative).price_distribution_krw)}</dd></div>
      </dl>
      <p>세부 표의 Q1–Q3는 관측 가격의 중간 50% 범위입니다.</p>
      <details><summary>표본별 가격 산정 근거</summary><Table heads={headers}>{[
        ['기본 24개월', c.primary], ['완화 24개월', c.relaxed], ['최근 12개월', c.recent_12m], ['최근 6개월', c.recent_6m],
        ['면적 ±2㎡', c.narrow_area], ['면적 ±10㎡', c.wider_area], ['500m', c.nearer], ['1,500m', c.wider_radius], ['2010년 이후 준공', c.newer],
      ].map(([name, r]) => priceRow(String(name), r))}</Table></details>
      <details><summary>건축연령·층·집중도</summary>
        <Table heads={headers}>{[
          ['준공 0–5년', age['0_5']], ['준공 6–10년', age['6_10']], ['준공 11–20년', age['11_20']], ['준공 21년 이상', age['21_plus']],
          ['최다 거래 단지 제외', d.without_largest_complexes], ['공통 단지 직전 6개월', recency.previous_6m], ['공통 단지 최근 6개월', recency.latest_6m],
        ].map(([name, r]) => priceRow(String(name), r, 'transaction_weighted_krw', 'complex_weighted_krw'))}</Table>
        <p>층 차이 · {state(floor.state)} · {value(floor.complex_count)}단지 · {value(floor.matched_strata)}쌍 ·
          {typeof floor.complex_balanced_median_difference_pct === 'number' ? value(floor.complex_balanced_median_difference_pct) + '%' : '—'}</p>
        <p>{value(floor.basis)}</p>
      </details>
      {!!sale.length && <details><summary>공고 분양가와 주변 실거래</summary>
        <Table heads={['공고일 / 회차', '공고 최고 기본가', '공급 조건', '계약 거래창', '실거래 중위가 대비']}>
          {sale.map((r, i) => {
            const a = obj(r.announced);
            return <Fragment key={i}>{Object.entries({ primary_24m: '기본 24개월', primary_recent_6m: '최근 6개월', relaxed_24m: '완화 24개월', nearby_age_0_5_24m: '준공 0–5년' }).filter(([scope]) => obj(r.comparisons)[scope] != null).map(([scope, label]) => {
              const b = obj(obj(r.comparisons)[scope]);
              return <tr key={scope}><td>{value(a.publication_date)} · {value(a.supply_kind)}</td><td>{won(a.max_krw)}</td>
                <td>{value(a.supply_conditions)}</td><td>{value(label)} · {Array.isArray(b.contract_window) && b.contract_window.join('–')} · {state(b.notice_relative_to_window)}</td>
                <td>{quartiles(b.resale_normalized_krw)} · {typeof b.announced_max_vs_resale_median_pct === 'number'
                  ? value(b.announced_max_vs_resale_median_pct) + '%' : state(b.state)}</td></tr>;
            })}</Fragment>;
          })}
        </Table>
      </details>}
    </>}
  </section>;
}

export function Supply({ indicators }: { indicators: MarketEvidence['indicators'] }) {
  const supply = obj(indicators.supply);
  const occupancy = obj(indicators.occupancy);
  const unsold = obj(indicators.regional_unsold);
  const announcements = rows(supply.announcements);
  return <section><h3>공급·청약</h3>
    <p>{state(supply.state)} · 최초 공급 {value(supply.new_supply_units)}세대 · 사업 전체 {value(supply.project_units)}세대</p>
    {!!announcements.length && <Table heads={['공고', '공고일', '회차', '세대', '접수', '경쟁률 근거']}>
      {announcements.map((n, i) => {
        const competition = obj(n.competition);
        const general = obj(competition.general);
        const special = obj(competition.special);
        return <tr key={i}><th scope="row">{value(n.name)} {Array.isArray(n.key) && <details><summary>공고 식별 정보</summary>{n.key.join(' / ')}</details>}</th>
          <td>{value(n.published_date)}</td><td>{value(n.kind)}</td><td>{value(n.notice_supply_units)}</td>
          <td>{value(n.subscription_start)}–{value(n.subscription_end)}</td>
          <td>일반 {state(general.state)} · 특별 {state(special.state)}
            {rows(general.models).map((m, j) => <details key={j}><summary>{value(m.house_type)} 경쟁률</summary>
              {rows(m.rows).map((r, k) => <p key={k}>{value(r.region_label ?? r.residence_label ?? r.residence_scope)} · {value(obj(r.rate).raw)} · {value(r.applications)}건</p>)}</details>)}
          </td></tr>;
      })}
    </Table>}
    <h4>입주예정 · {state(occupancy.state)}</h4>
    {rows(occupancy.candidates).map((r, i) => <p key={i}>{value(r.name)} · {value(r.expected_month)} · {value(r.estimated_units)}세대</p>)}
    <h4>지역 미분양 · {state(unsold.state)}</h4><p>{value(unsold.province)} {value(unsold.district)} · {value(unsold.reference_month)} · {value(unsold.unsold_units)}세대</p>
    <h4>경쟁 사업</h4><p>판본과 관계가 확인된 경쟁 사업 자료 없음</p>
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
  return <section><h3>출처 및 제한사항</h3>
    <ul>{evidence.site.sources.filter(u => /^https?:\/\//i.test(u)).map((u, i) => <li key={u}><a href={u} target="_blank" rel="noreferrer">사업지 원문 열람 {i + 1}</a></li>)}</ul>
    <p>실거래 관측 {value(m.observed_date)} · {value(h.spatial_scope)} · 원/전용㎡와 원/세대를 구별합니다.</p>
    <SourceFields record={m.source} /><SourceFields record={m.district_scope_provenance} />
    <SourceFields record={h.area_evidence} />
    <SourceFields record={obj(evidence.indicators.occupancy).reference} />
    <SourceFields record={obj(evidence.indicators.regional_unsold).provenance} />
    {Array.isArray(h.limitations) && h.limitations.length > 0 && <>
      <ul>{h.limitations.map((item, i) => <li key={i}>{limitationCopy[value(item)] ?? value(item)}</li>)}</ul>
      <details><summary>활용 제한 원문</summary><ul>{h.limitations.map((item, i) => <li key={i}>{value(item)}</li>)}</ul></details>
    </>}
  </section>;
}
