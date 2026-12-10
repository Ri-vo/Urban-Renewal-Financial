import { useEffect, useRef, useState } from 'react';
import type { createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { FilterForm, defaultFilters, type Filters } from './MarketFilters';
import { displayWon, exactWon } from '../finance/money-format';
import { obj, quartiles, Table, value, won } from './MarketEvidenceSections';
import type { GeographicMarketReply, GeographicPriceIntent, MarketLocation } from './geographic-contract';

type Props = {
  api: ReturnType<typeof createApiClient>; session: Session | null; location?: MarketLocation;
  adoptionBlocked: boolean; onBusy: (busy: boolean) => void;
  onAdopted: (next: Session, previous: Session) => void; onAdoptionError: (previous: Session) => void;
};

const states: Record<string, string> = {
  observed: '거래 관측', sparse: '비교 단지 표본 부족', partial: '부분 관측',
  empty: '조회 범위의 조건에 맞는 거래 없음', unsupported: '지원 범위 밖 또는 제공 자료 없음',
  unavailable: '자료 판본 조회 불가', outside_or_missing_parcels: '선택 필지 일부 또는 전체의 위치를 확인할 수 없음',
  no_matching_observations: '이 지역에 연결된 관측 없음',
};

function parameters(location: MarketLocation, filters: Filters, deal: string) {
  const query = new URLSearchParams(Object.entries(filters).filter(([key, val]) =>
    val && key !== 'area_m2' && !(key === 'radius_m' && filters.scope === 'district')));
  if (location.region) query.set('region', location.region);
  if (location.point) query.set('point', location.point.join(','));
  if (location.pnus?.length) query.set('pnus', location.pnus.join(','));
  query.set('deal', deal);
  return query;
}

/** 12/07 · 면적은 소수 둘째 자리까지만 표시(계산 값은 원문 유지). 숫자가 아니면 기존 표기 그대로. */
function area(raw: unknown) {
  const number = typeof raw === 'number' ? raw : typeof raw === 'string' && raw.trim() !== '' ? Number(raw) : NaN;
  return Number.isFinite(number) ? number.toFixed(2) : value(raw);
}

function Regional({ data, paginate, page, part }: {
  data: GeographicMarketReply; paginate: (key: string, page: number) => void; page: (key: string) => number; part: 'notices' | 'occupancy';
}) {
  const [selectedNotice, setSelectedNotice] = useState('');
  const noticeKey = (row: Record<string, unknown>) => String(row.house_manage_no) + ':' + String(row.pblanc_no);
  // 12/07 · 선택 전에도 상세가 비지 않도록 첫 공고를 기본 선택한다.
  const activeNotice = selectedNotice || (data.supply.rows[0] ? noticeKey(data.supply.rows[0]) : '');
  const row = data.supply.rows.find(item => noticeKey(item) === activeNotice);
  if (part === 'notices') return <>
    <section><h3>모집 공고 및 주택형</h3>
      <p>주소에 기록된 지역 기준 · {states[data.supply.state]} · {value(data.supply.count)}건</p>
      {!!data.supply.rows.length && <div className="p32-notices">
        <ul aria-label="모집 공고 목록">{data.supply.rows.map(item => <li key={noticeKey(item)}>
          <button type="button" className="secondary p32-notice-row" aria-pressed={activeNotice === noticeKey(item)}
            onClick={() => setSelectedNotice(noticeKey(item))}><strong>{value(item.name)}</strong><time>{value(item.date)}</time><span>{value(item.units)}세대</span></button>
        </li>)}</ul>
        {row && <section aria-label="선택 공고 상세"><h4>{value(row.name)} · {value(row.units)}세대</h4>
        <p>{value(row.address)}{typeof row.distance_m === 'number' && ` · 기록 주소 ${row.distance_m}m`} · {value(row.housing_category)} · 공고상 입주예정 {value(row.expected_move_month)}</p>
        {Array.isArray(row.models) && row.models.length > 0 && <Table heads={['주택형 코드', '전용㎡', '공급㎡', '일반 / 특별 세대', '공고 최고분양가']}>
          {row.models.map((item, i) => { const m = obj(item); return <tr key={i}>
            <td>{value(m.model)}</td><td>{area(m.exclusive_m2)}</td><td>{area(m.supply_m2)}</td>
            <td>{value(m.general_units)} / {value(m.special_units)}</td><td>{won(m.max_advertised_price_krw)}</td>
          </tr>; })}
        </Table>}
        {Array.isArray(row.competition) && row.competition.length > 0 && <Table heads={['주택형', '지역 구분', '신청', '공개 경쟁률']}>
          {row.competition.map((item, i) => { const c = obj(item); return <tr key={i}>
            <td>{value(c.house_type)}</td><td>{value(c.residence_name)}</td><td>{value(c.applications)}</td>
            <td>{value(obj(c.rate).raw)}</td>
          </tr>; })}
        </Table>}
      </section>}
      </div>}
      {paging('supply_page', data.supply.count, data.page_size, page, paginate)}
    </section>
  </>;
  return <>
    <section><h3>입주예정 관측</h3>
      <p>주소에 기록된 지역 기준 · {states[data.occupancy.state]} · {value(data.occupancy.count)}건</p>
      {!!data.occupancy.rows.length && <Table heads={['예정 월', '단지', '주소', '사업유형', '세대']}>
        {data.occupancy.rows.map(row => <tr key={String(row.source_row)}>
          <td>{value(row.planned_month)}</td><th scope="row">{value(row.name)}</th>
          <td>{value(row.address)}{typeof row.distance_m === 'number' && ` · 기록 주소 ${row.distance_m}m`}</td><td>{value(row.category)}</td><td>{value(row.units)}</td>
        </tr>)}
      </Table>}
      {paging('occupancy_page', data.occupancy.count, data.page_size, page, paginate)}
    </section>
  </>;
}

function paging(key: string, count: number | null | undefined, size: number, page: (key: string) => number,
  paginate: (key: string, page: number) => void) {
  if (!count || count <= size) return null;
  const current = page(key);
  return <div className="actions">
    <button type="button" disabled={current === 1} onClick={() => paginate(key, current - 1)}>이전</button>
    <span>{current} / {Math.ceil(count / size)}</span>
    <button type="button" disabled={current * size >= count} onClick={() => paginate(key, current + 1)}>다음</button>
  </div>;
}

export function GeographicMarket({ api, session, location, adoptionBlocked, onBusy, onAdopted, onAdoptionError }: Props) {
  const located = !!(location?.point || location?.pnus?.length);
  const initialFilters = { ...defaultFilters, scope: located ? 'primary' : 'district' };
  const [useLocation, setUseLocation] = useState(located);
  const [draft, setDraft] = useState<Filters>(initialFilters);
  const [region, setRegion] = useState(location?.region ?? '');
  const [deal, setDeal] = useState('brokered');
  const [dates, setDates] = useState({ announced_from: '', announced_to: '', move_from: '', move_to: '' });
  const [attempt, setAttempt] = useState(0);
  const [active, setActive] = useState(() => location && (located || location.region)
    ? parameters(location, initialFilters, 'brokered').toString() : '');
  const [packet, setPacket] = useState<{ request: string; reply?: GeographicMarketReply; error?: string }>();
  const [selected, setSelected] = useState('');
  const [rowId, setRowId] = useState('');
  const [price, setPrice] = useState('');
  const [preview, setPreview] = useState<{ intent: GeographicPriceIntent; token: string; previous: number | null }>();
  const [message, setMessage] = useState('');
  const [running, setRunning] = useState(false);
  // 12/10 · 시장 근거는 자료 종류별 글자형 탭으로 나누고, 실거래는 10행만 먼저 보인다.
  const [tab, setTab] = useState<'trades' | 'complexes' | 'notices' | 'occupancy'>('trades');
  const [allTrades, setAllTrades] = useState(false);
  const [allComplexes, setAllComplexes] = useState(false);
  const epoch = useRef(0);
  const current = packet?.request === active ? packet : undefined;
  const data = current?.reply;
  const market = data?.analysis;
  const pending = !!active && !current;
  const draftQuery = parameters({ ...(useLocation ? location : {}), region: region.trim() }, draft, deal);
  for (const [key, date] of Object.entries(dates)) if (date) draftQuery.set(key, date);
  const appliedQuery = new URLSearchParams(active);
  for (const key of ['page', 'supply_page', 'occupancy_page']) appliedQuery.delete(key);
  const observation = market?.observations.find(row => row.id === selected);
  const rows = Array.isArray(session?.view.request.scenario.price_rows)
    ? session.view.request.scenario.price_rows.map(obj) : [];
  const products = Array.isArray(session?.view.request.plan.products) ? session.view.request.plan.products.map(obj) : [];

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    void api.geographicMarket(new URLSearchParams(active), controller.signal).then(
      reply => { if (!controller.signal.aborted) setPacket({ request: active, reply }); },
      () => { if (!controller.signal.aborted) setPacket({ request: active, error: '시장 자료 조회에 실패했습니다. 다시 조회하세요.' }); },
    );
    return () => controller.abort();
  }, [api, active, attempt]);

  function start(query: URLSearchParams) {
    epoch.current++;
    setPacket(undefined); setSelected(''); setPrice(''); setPreview(undefined); setMessage(''); setAllTrades(false); setAllComplexes(false);
    setActive(query.toString());
    setAttempt(n => n + 1);
  }

  function paginate(key: string, number: number) {
    const query = new URLSearchParams(active); query.set(key, String(number)); start(query);
  }
  const page = (key: string) => Number(new URLSearchParams(active).get(key) ?? '1');

  async function confirmPrice() {
    if (!session || !observation || !market || !rowId || !/^[0-9]+$/.test(price) ||
        !Number.isSafeInteger(Number(price)) || Number(price) <= 0 || adoptionBlocked) return;
    setRunning(true); onBusy(true); setMessage('');
    const id = epoch.current;
    const intent = { market_query: active, observation_id: observation.id, sample_version: market.sample_version,
      row_id: rowId, price_krw: Number(price), scenario_id: session.view.request.scenario.scenario_id,
      event_version: session.event_version, revision: session.view.revision };
    try {
      const reply = await api.geographicPricePreview(session, intent);
      if (id === epoch.current) setPreview({ intent, token: reply.confirmation_token, previous: reply.candidate.previous_price_krw });
    } catch { setMessage('선택한 관측과 사업수지 입력을 다시 확인하세요.'); }
    finally { setRunning(false); onBusy(false); }
  }

  async function apply() {
    if (!session || !preview || preview.intent.event_version !== session.event_version || adoptionBlocked) return;
    setRunning(true); onBusy(true);
    try {
      const next = await api.applyGeographicPrice(session, preview.intent, preview.token, crypto.randomUUID());
      onAdopted(next, session);
    } catch {
      setPreview(undefined); onAdoptionError(session); setMessage('가격 가정을 적용하지 못했습니다. 현재 입력을 다시 확인하세요.');
    } finally { setRunning(false); onBusy(false); }
  }

  const executedParams = new URLSearchParams(active);
  const executedScope = executedParams.get('scope') ?? 'district';
  const executedRadius = executedParams.get('radius_m') || (executedScope === 'relaxed' ? '1500' : '1000');
  const executedBasisLabel = !active
    ? ''
    : executedScope === 'district'
      ? `행정구역 기준 (${data?.regions.join(' · ') || executedParams.get('region') || '미확인'})`
      : executedParams.has('pnus')
        ? `선택 필지 ${executedParams.get('pnus')!.split(',').length}건 · 반경 ${Number(executedRadius).toLocaleString('ko-KR')}m`
        : `지도 위치 기준 · 반경 ${Number(executedRadius).toLocaleString('ko-KR')}m`;

  return <>
    {location?.label && <p className="p32-target-banner"><strong>분석 대상</strong> · {location.label}</p>}
    {located && <label className="p32-scope-toggle"><input type="checkbox" checked={useLocation} disabled={running}
      onChange={e => { const enabled = e.target.checked; setUseLocation(enabled); setDraft({ ...draft, scope: enabled ? 'primary' : 'district' }); }} />
      <span>{location?.pnus?.length ? `선택 필지 ${location.pnus.length}개의 위치 기준` : '선택한 지도 위치 반경 기준'}</span></label>}
    <div className="p32-region-inputs">
      <label>분석 지역 (시·도 시군구)
        <input value={useLocation ? (data?.regions.join(' · ') || location?.region || '선택 좌표 기준 자동 판별') : region}
          maxLength={50} disabled={running || useLocation}
          onChange={e => setRegion(e.target.value)} placeholder="서울특별시 구로구" />
      </label>
      <label>거래 유형<select value={deal} disabled={running} onChange={e => setDeal(e.target.value)}>
        <option value="brokered">중개거래</option><option value="direct">직거래</option>
      </select></label>
    </div>
    <details><summary>상세 조회 조건{Object.values(dates).filter(Boolean).length > 0 && ` · 날짜 ${Object.values(dates).filter(Boolean).length}개 입력`}</summary>
      <div className="p32-region-inputs p32-dates">
      {([['announced_from','공고 시작일'],['announced_to','공고 종료일'],
        ['move_from','입주예정 시작일'],['move_to','입주예정 종료일']] as const).map(([key,label]) =>
        <label key={key}>{label}<input type="date" value={dates[key]} disabled={running}
          onChange={e => setDates({ ...dates, [key]: e.target.value })} /></label>)}
      </div>
    </details>
    <FilterForm draft={draft} setDraft={setDraft} loading={pending || running} districtOnly={!useLocation} geographic applied={data?.filters}
      appliedDistrict={data?.regions.join(' · ')} submitted={Object.fromEntries(appliedQuery)}
      changed={!!data && draftQuery.toString() !== appliedQuery.toString()}
      submit={e => {
        e.preventDefault();
        if (!useLocation && !region.trim()) { setMessage('시·도 또는 시군구를 입력하세요.'); return; }
        if (useLocation && (location?.pnus?.length ?? 0) > 50) { setMessage('시장 조회에는 한 번에 필지 50개까지 사용할 수 있습니다.'); return; }
        start(draftQuery);
      }} reset={() => { setDraft(initialFilters); setDeal('brokered'); setRegion(location?.region ?? ''); setUseLocation(located); setDates({ announced_from: '', announced_to: '', move_from: '', move_to: '' }); }} />
    {!active && <p className="p32-status">분석 지역과 조건을 입력한 뒤 조회하세요.</p>}
    {pending && <p className="p32-status" role="status">시장 자료 조회 중</p>}
    {current?.error && <p className="p32-status p32-status-error" role="alert">{current.error}</p>}
    {message && <p role="status">{message}</p>}
    {data && market && <>
      <div className="p32-text-tabs" role="tablist" aria-label="시장 자료 종류">
        {([['trades', '실거래', null], ['complexes', '비교 단지', market.complexes.length], ['notices', '모집 공고', data.supply.count], ['occupancy', '입주 예정', data.occupancy.count]] as const).map(([key, label, count]) =>
          <button key={key} type="button" role="tab" id={`market-tab-${key}`} aria-selected={tab === key} aria-controls="market-tab-panel"
            tabIndex={tab === key ? 0 : -1} onClick={() => setTab(key)}
            onKeyDown={event => {
              const keys = ['trades', 'complexes', 'notices', 'occupancy'] as const;
              const index = keys.indexOf(tab);
              const next = event.key === 'ArrowRight' ? keys[(index + 1) % 4] : event.key === 'ArrowLeft' ? keys[(index + 3) % 4] : event.key === 'Home' ? keys[0] : event.key === 'End' ? keys[3] : null;
              if (!next) return;
              event.preventDefault(); setTab(next); document.getElementById(`market-tab-${next}`)?.focus();
            }}>{label}{count !== null && <span className="p32-tab-count">{value(count)}</span>}</button>)}
      </div>
      <div id="market-tab-panel" role="tabpanel" aria-labelledby={`market-tab-${tab}`} className="p32-tab-panel">
      {tab === 'trades' && <>
      <section><h3>아파트 실거래 관측</h3>
        <p className="p32-executed-summary">{executedBasisLabel} · {data.regions.join(' · ') || '주소 지역 미확인'} · {market.period?.join(' ~ ') ?? '거래 기간 미확인'} · {executedParams.get('deal') === 'direct' ? '직거래' : '중개거래'} · <strong>{states[market.state]}</strong></p>
        {market.summary && <dl className="p32-value-list">
          <div><dt>거래</dt><dd>{value(market.summary.transaction_count)}건</dd></div>
          <div><dt>비교 단지</dt><dd>{value(market.summary.complex_count)}곳</dd></div>
          <div><dt>단지 가중 중앙값 · 원/전용㎡</dt><dd title={exactWon(obj(market.summary.complex_weighted_krw_per_exclusive_m2).median)}>{displayWon(obj(market.summary.complex_weighted_krw_per_exclusive_m2).median)}</dd></div>
        </dl>}
        {Object.keys(market.district_months ?? {}).length > 0 && <details><summary>시군구별 거래 자료 수집 범위</summary>
          <ul>{Object.entries(market.district_months ?? {}).map(([district, months]) =>
            <li key={district}>지역 코드 {district} · {months}개월 수집</li>)}</ul>
        </details>}
        {data.missing_pnus.length > 0 && <p className="p32-status p32-status-error">미조회 필지 {data.missing_pnus.length}개 · 일부 필지가 위치 조회에서 제외되었습니다.</p>}
        {market.missing_location != null && market.missing_location > 0 && <p className="cv-small">위치 연결 정보가 없는 주변 거래 {market.missing_location}건은 반경 집계에서 제외되었습니다.</p>}
        {!!market.observations.length && <>
          <Table heads={['계약일', '단지', '전용㎡', '실거래가', '㎡당 단가', ...(session ? ['가격 참고'] : [])]} numeric={[2, 3, 4]}>
            {(allTrades ? market.observations : market.observations.slice(0, 10)).map(row => <tr key={row.id} className={selected === row.id ? 'is-selected' : undefined}>
              <td className="p32-date-cell">{row.date}</td>
              <th scope="row">{row.name ?? '미확인'}</th>
              <td>{area(row.exclusive_m2)}</td>
              <td title={exactWon(row.price_krw)}>{displayWon(row.price_krw)}</td>
              <td title={exactWon(row.krw_per_exclusive_m2)}>{displayWon(row.krw_per_exclusive_m2)}</td>
              {session && <td className="p32-check-cell"><input type="checkbox" checked={selected === row.id} disabled={running || adoptionBlocked}
                aria-label={`${row.name ?? '미확인'} ${row.date} 거래를 가격 참고로 사용`}
                onChange={event => { setSelected(event.target.checked ? row.id : ''); setPrice(''); setPreview(undefined); }} /></td>}
            </tr>)}
          </Table>
          {market.observations.length > 10 && <div className="p32-more-row"><button type="button" className="secondary" onClick={() => setAllTrades(open => !open)}>
            {allTrades ? '10건만 보기' : `거래 ${market.observations.length - 10}건 더 보기`}</button></div>}
          <details className="p32-evidence-detail"><summary>거래별 정밀 금액·공간 매칭 근거 ({market.observations.length}건)</summary>
            <ul>{market.observations.map(row => <li key={row.id}>
              {row.date} · {row.name ?? '미확인'} ({area(row.exclusive_m2)}㎡) · {exactWon(row.price_krw)} ({exactWon(row.krw_per_exclusive_m2)}/㎡) · {row.distance_m != null ? `지번 대표점 ${row.distance_m}m` : '행정지역'}{row.reb_id ? ' · REB 단지 대조' : ''}
            </li>)}</ul>
          </details>
        </>}
        {(market.indistinguishable_rows || market.summary) && <details className="p32-evidence-detail">
          <summary>가격 분포 및 거래 집계 기준</summary>
          {!!market.indistinguishable_rows && <p>공개 속성이 동일해 가격 집계에서 제외한 거래 {market.indistinguishable_rows}행</p>}
          {market.summary && <>
            <p>거래 가중 원/전용㎡ 하단 / 중앙값 / 상단 · {quartiles(obj(market.summary.transaction_weighted_krw_per_exclusive_m2))}</p>
            <p>단지 가중 원/전용㎡ 하단 / 중앙값 / 상단 · {quartiles(obj(market.summary.complex_weighted_krw_per_exclusive_m2))}</p>
          </>}
        </details>}
        {paging('page', market.summary?.transaction_count, data.page_size, page, paginate)}
      </section>
      {observation && session && <section className="p32-price-assumption"><h3>사업수지 가격 가정</h3>
        <p>선택 관측 {observation.name} · {observation.date} · 전용 {area(observation.exclusive_m2)}㎡ · {won(observation.price_krw)}. 대상 주택형과 가정 가격을 직접 지정하세요.</p>
        <label>적용할 일반분양 행<select value={rowId} disabled={running}
          onChange={e => { setRowId(e.target.value); setPreview(undefined); }}>
          <option value="">선택</option>
          {rows.map(row => <option value={String(row.row_id)} key={String(row.row_id)}>
            {value(row.type_id)}{row.floor != null && ` · ${value(row.floor)} · ${value(row.units)}세대`} · 전용 {value(products.find(p => p.type_id === row.type_id)?.private_m2)}㎡ · 현재 {won(row.price_krw)}
          </option>)}
        </select></label>
        <label>가정 가격 (원/세대)<input inputMode="numeric" value={price} disabled={running}
          onChange={e => { setPrice(e.target.value); setPreview(undefined); }} /></label>
        <button type="button" disabled={running || adoptionBlocked || !rowId || !/^[1-9][0-9]*$/.test(price)}
          onClick={() => void confirmPrice()}>가정 반영 확인</button>
        {preview && preview.intent.event_version === session.event_version && <div role="group" aria-label="가격 가정 적용 확인">
          <p>현재 {won(preview.previous)} · 입력한 가정 {won(preview.intent.price_krw)}</p>
          <button type="button" disabled={running || adoptionBlocked} onClick={() => void apply()}>확인하여 가정에 반영</button>
          <button type="button" disabled={running} onClick={() => setPreview(undefined)}>취소</button>
        </div>}
      </section>}
      </>}
      {tab === 'complexes' && <section><h3>비교 단지 후보 {market.complexes.length}개</h3>
        {market.complexes.length ? <Table heads={['단지', '거리 (m)', '거래 (건)', '원/전용㎡ 중위가', '세대 / 동']} numeric={[1, 2, 3]}>
          {(allComplexes ? market.complexes : market.complexes.slice(0, 10)).map(row => <tr key={row.id}>
            <th scope="row">{row.name ?? row.id}</th><td>{value(row.distance_m)}</td><td>{row.transactions}</td>
            <td>{won(row.median_krw_per_exclusive_m2)}</td><td>{value(row.households)} / {value(row.building_count)}</td>
          </tr>)}
        </Table> : <p>비교할 단지가 없습니다.</p>}
        {market.complexes.length > 10 && <div className="p32-more-row"><button type="button" className="secondary" onClick={() => setAllComplexes(open => !open)}>
          {allComplexes ? '10곳만 보기' : `단지 ${market.complexes.length - 10}곳 더 보기`}</button></div>}
      </section>}
      {(tab === 'notices' || tab === 'occupancy') && <Regional data={data} paginate={paginate} page={page} part={tab} />}
      </div>
      <details><summary>조회 판본과 기간</summary><ul>
        {Object.entries(data.sources).map(([name, source]) => <li key={name}>{source.edition_id} · 기준 {value(source.reference_date)} · 수집 {value(source.acquired_at)}</li>)}
        {Object.entries(market.district_months).map(([code, months]) => <li key={code}>법정 시군구 {code} · 거래 수집 {months}개월</li>)}
      </ul></details>
    </>}
  </>;
}
