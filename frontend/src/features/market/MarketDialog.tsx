import { displayWon, exactWon } from '../finance/money-format';
import './market.css';
import { useEffect, useId, useRef, useState } from 'react';
import { FilterForm, defaultFilters, type Filters } from './MarketFilters';
import { GeographicMarket } from './GeographicMarket';
import type { MarketLocation } from './geographic-contract';
import { ApiError, type createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { Housing, obj, quartiles, Sources, Supply, Table, value, won } from './MarketEvidenceSections';
import { MarketSummary } from './MarketSummary';
import type { MarketEvidence, PriceIntent, PricePreview } from './market-contract';

import { currentAssumptionRow } from './current-assumption-row';

const references = {
  gocheok4: '고척4', cheolsan10_11: '철산10·11', choryang3: '초량3', gwacheon4: '과천4',
  daeyeon3: '대연3', lh_daejeon_daedong_2_1bl: 'LH 대전대동2 1BL', sindang10: '신당10', yeouido_sibeom: '여의도시범',
};
export type MarketReference = keyof typeof references;
type Reference = MarketReference;
export function marketReference(key: string | undefined): Reference | undefined {
  return key && Object.hasOwn(references, key) ? key as Reference : undefined;
}
type Override = 'include' | 'exclude';
type Props = {
  api: ReturnType<typeof createApiClient>; session: Session | null; entry: string; candidateLabel?: string; projectReference?: Reference; projectOfficialId?: string; location?: MarketLocation; currentProjectLocation?: MarketLocation;
  opener: HTMLElement; onClose: () => void; adoptionBlocked: boolean; inline?: boolean;
  onAdopted: (next: Session, previous: Session) => void; onAdoptionError: (previous: Session) => void;
};

function errorCopy(error: unknown) {
  const code = error instanceof ApiError ? error.code : undefined;
  const reasons: Record<string, string> = {
    market_site_binding_unverified: '현재 사업지에 확인된 공식 판본 연결이 없습니다. 참고 사업지를 별도로 열람할 수 있습니다.',
    market_scenario_changed: '검토 조건이 바뀌었습니다. 현재 조건으로 시장 자료를 다시 조회하세요.',
    market_evidence_changed: '시장 자료가 갱신됐습니다. 다시 조회해 최신 자료를 확인하세요.',
    market_snapshot_unavailable: '시장 자료를 불러올 수 없습니다. 현재 조건의 거래 건수와 가격을 확인할 수 없습니다. 잠시 후 다시 조회하세요.',
    invalid_market_query: '공간 범위와 면적·건축연령의 최솟값 및 최댓값을 확인하세요.',
    invalid_market_site_query: '공간 범위와 면적·건축연령의 최솟값 및 최댓값을 확인하세요.',
    session_not_found: '검토 세션이 만료되었거나 서버에 없습니다. 검토 사업지를 다시 열어 주세요.',
    unknown_market_site: '이 참고 사업지의 자료가 제공되지 않습니다. 다른 참고 사업지를 선택하세요.',
    market_comparable_selection_out_of_scope: '현재 범위에서 사용할 수 없는 비교 단지가 있습니다. 선택을 초기화하고 다시 조회하세요.',
    approved_market_price_unavailable: '승인된 시장 가격 없음',
    verified_site_binding_required: '공식 사업지 판본 연결 필요',
    market_sample_required: '검증된 비교 표본 필요',
    housing_type_required: '공식 주택형과 면적 선택 필요',
  };
  return (code && reasons[code]) || (error instanceof Error && reasons[error.message]) || '시장 자료 조회를 완료하지 못했습니다. 다시 조회하세요.';
}

function filterQuery(filters: Filters, decisions: Record<string, Override>) {
  const result = new URLSearchParams(Object.entries(filters).filter(([key, val]) =>
    val && !(key === 'radius_m' && filters.scope === 'district')));
  for (const op of ['include', 'exclude'] as const) {
    const ids = Object.keys(decisions).filter(id => decisions[id] === op).sort();
    if (ids.length) result.set(op, ids.join(','));
  }
  return result;
}

export function MarketDialog(props: Props) {
  const { session, api, onClose, opener } = props;
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const title = useId();
  const [mode, setMode] = useState<'context' | 'reference' | 'geographic'>(props.location ? 'geographic' : props.projectReference ? 'reference' : session || props.candidateLabel ? 'context' : 'reference');
  // Retained P32 evidence is an explicit secondary path, not a substitute for geographic analysis.
  const activeProject = session?.view.source?.project_review;
  const retainedAvailable = !!session && !activeProject?.identity_conflict &&
    (!!marketReference(activeProject?.key) || !!session.view.claim_boundary?.verified_site_identity);
  const retainedKey = session ? JSON.stringify([session.session_id, session.view.mapping.site_id, session.view.mapping.site_version, session.view.snapshot_id]) : '';
  const [retainedSelection, setRetainedSelection] = useState('');
  const retainedSelected = retainedAvailable && retainedSelection === retainedKey;
  const currentGeographic = mode === 'context' && !!session && !!props.currentProjectLocation && !retainedSelected;
  const geographicMode = mode === 'geographic' || currentGeographic;
  const geographicLocation = currentGeographic ? props.currentProjectLocation : props.location;
  const geographicKey = JSON.stringify([mode, geographicLocation, currentGeographic ? session?.view.mapping.site_id : null, currentGeographic ? session?.view.mapping.site_version : null, currentGeographic ? session?.view.snapshot_id : null]);
  const [reference, setReference] = useState<Reference | ''>(props.projectReference ?? '');
  const [draft, setDraft] = useState<Filters>(defaultFilters);
  const [filters, setFilters] = useState<Filters>(defaultFilters);
  const [decisions, setDecisions] = useState<Record<string, Override>>({});
  const [reload, setReload] = useState(0);
  const [housingType, setHousingType] = useState('');
  const [sortBy, setSortBy] = useState<'distance' | 'amount' | 'trades'>('trades');
  const [packet, setPacket] = useState<{ signature: string; data?: MarketEvidence; error?: string; code?: string }>();
  const [adoption, setAdoption] = useState<{ signature: string; intent: PriceIntent; reply: PricePreview }>();
  const [adoptionMessage, setAdoptionMessage] = useState('');
  const [adoptionRunning, setAdoptionRunning] = useState(false);
  const preview = useRef<AbortController | null>(null);
  const pinnedVersion = useRef<{ context: string; version: string } | undefined>(undefined);
  // The request binding: everything the evidence reply is checked against, not the Session object identity.
  const context = mode === 'reference' ? reference : session
    ? `${session.session_id}:${session.view.request.scenario.scenario_id}:${session.event_version}:${session.view.snapshot_id}:${session.view.mapping.site_id}:${session.view.mapping.site_version}` : '';
  const sessionRef = useRef(session);
  sessionRef.current = session;
  const query = filterQuery(filters, decisions).toString();
  const signature = [mode, geographicMode, context, query, reload].join('|');
  const signatureRef = useRef(signature);
  signatureRef.current = signature;
  const current = packet?.signature === signature ? packet : null;
  const result = current?.data;
  const analysis = result?.analysis;
  const market = obj(result?.indicators.resale_market);
  const housing = obj(market.exploratory_housing_prices);
  const pending = Boolean(context) && !current;
  const picked = adoption?.signature === signature + ':' + housingType ? adoption : null;
  const rows = session?.view.request.scenario.price_rows;
  const area = obj(obj(housing.models)[housingType]).target_exclusive_m2;
  const targetArea = mode === 'context' && typeof area === 'string' && /^\d+(?:\.\d+)?$/.test(area) ? Number(area) : NaN;
  const priceRows = Array.isArray(rows) ? rows.map(obj) : [];
  const fallback = mode === 'context' ? currentAssumptionRow(session?.view.request.plan.products, rows, area, housingType) : null;
  const candidateRow = mode === 'context' && picked?.reply.state === 'eligible' && picked.reply.candidate
    ? priceRows.filter(row => row.row_id === picked.reply.candidate?.row_id) : fallback ? [fallback] : [];
  const currentPrice = candidateRow.length === 1 && typeof candidateRow[0].price_krw === 'number' &&
    Number.isSafeInteger(candidateRow[0].price_krw) ? candidateRow[0].price_krw : null;
  const offeredPrice = picked?.reply.state === 'eligible' ? picked.reply.candidate?.price_krw ?? null : null;
  const priceDifference = currentPrice !== null && offeredPrice !== null && Number.isSafeInteger(currentPrice) && Number.isSafeInteger(offeredPrice) && Number.isSafeInteger(offeredPrice - currentPrice) ? offeredPrice - currentPrice : null;
  const priceChangePercent = priceDifference !== null && currentPrice !== null && currentPrice > 0 ? 100 * priceDifference / currentPrice : null;
  const currentPerM2 = currentPrice !== null && Number.isFinite(targetArea) && targetArea > 0 ? currentPrice / targetArea : null;

  useEffect(() => {
    if (!props.inline) {
      dialog.current?.showModal();
      heading.current?.focus();
    }
    return () => { if (!props.inline && opener.isConnected) opener.focus(); };
  }, [opener, props.inline]);
  useEffect(() => {
    if (!context || geographicMode) return;
    const controller = new AbortController();
    const params = new URLSearchParams(query);
    const session = mode === 'context' ? sessionRef.current : null;
    if (mode === 'reference') params.set('site', reference);
    else if (session) {
      params.set('session_id', session.session_id);
      params.set('scenario_id', session.view.request.scenario.scenario_id);
      params.set('event_version', String(session.event_version));
    }
    if (pinnedVersion.current?.context === context) params.set('evidence_version', pinnedVersion.current.version);
    void api.marketEvidence(params, session, controller.signal).then(data => {
      if (controller.signal.aborted || signatureRef.current !== signature) return;
      if (mode === 'reference' && reference === props.projectReference && props.projectOfficialId) {
        const official = data.site.official_ref;
        if (!Array.isArray(official) || official[0] !== 'seoul_cleanup' || official[1] !== props.projectOfficialId) {
          setPacket({ signature, code: 'market_site_binding_unverified', error: '이 사업지와 일치하는 시장 자료 판본을 확인할 수 없습니다.' });
          return;
        }
      }
      const version = data.analysis?.evidence_version;
      if (version) pinnedVersion.current = { context, version };
      setPacket({ signature, data });
    }, error => {
      if (!controller.signal.aborted && signatureRef.current === signature) setPacket({ signature, error: errorCopy(error), code: error instanceof ApiError ? error.code : undefined });
    });
    return () => controller.abort();
  }, [api, context, mode, geographicMode, props.projectOfficialId, props.projectReference, query, reference, signature]);

  useEffect(() => {
    setAdoptionMessage('');
    setAdoptionRunning(false);
    return () => preview.current?.abort();
  }, [signature, housingType]);

  function switchContext(nextMode: typeof mode, nextReference = reference) {
    if (nextMode === mode && nextReference === reference && !retainedSelected) return;
    setRetainedSelection('');
    setComplexSearch(''); setComplexPage(1); setShowSampleControls(false);
    setMode(nextMode); setReference(nextReference); setDecisions({}); setHousingType('');
    pinnedVersion.current = undefined;
    setReload(n => n + 1);
  }

  async function previewPrice() {
    const area = obj(obj(housing.models)[housingType]).target_exclusive_m2;
    if (!result || !session || mode !== 'context' || !analysis || typeof area !== 'string' || props.adoptionBlocked) return;
    const intent: PriceIntent = {
      site: result.site.key, revision: session.view.revision, event_version: session.event_version,
      scenario_id: session.view.request.scenario.scenario_id, evidence_version: analysis.evidence_version,
      sample_version: analysis.sample_version ?? null, house_type: housingType, exclusive_m2: area,
      filters: Object.fromEntries([...new URLSearchParams(query)].filter(([key]) => key !== 'area_m2')),
    };
    const controller = new AbortController();
    preview.current?.abort();
    preview.current = controller;
    setAdoptionRunning(true);
    try {
      const reply = await api.marketPricePreview(session, intent, controller.signal);
      if (!controller.signal.aborted) setAdoption({ signature: signature + ':' + housingType, intent, reply });
    } catch (error) {
      if (!controller.signal.aborted) setAdoptionMessage(errorCopy(error));
    } finally {
      if (!controller.signal.aborted) setAdoptionRunning(false);
    }
  }

  async function applyPrice() {
    if (!session || !picked || picked.reply.state !== 'eligible' || !picked.reply.confirmation_token || props.adoptionBlocked) return;
    setAdoptionRunning(true);
    try {
      const next = await api.applyMarketPrice(session, picked.intent, picked.reply.confirmation_token, globalThis.crypto.randomUUID());
      if (signatureRef.current === signature) props.onAdopted(next, session);
      // The server changed but this dialog no longer owns the reply: the review must re-read it.
      else props.onAdoptionError(session);
    } catch (error) {
      if (signatureRef.current === signature) setAdoptionMessage(errorCopy(error));
      props.onAdoptionError(session);
    } finally {
      setAdoptionRunning(false);
      setAdoption(undefined);
    }
  }

  const inactive = mode === 'reference' || !session || !result?.binding ||
    result.binding.scope === 'reviewed_project_reference' || !analysis?.sample_version;
  const filtersUnavailable = current?.code === 'market_snapshot_unavailable' ||
    current?.code === 'market_site_binding_unverified' || current?.code === 'unknown_market_site';
  const complexes = [...(analysis?.complexes ?? [])].sort((a, b) =>
    sortBy === 'distance' ? (a.distance_m ?? Infinity) - (b.distance_m ?? Infinity)
      : sortBy === 'amount' ? (b.median_krw_per_exclusive_m2 ?? -1) - (a.median_krw_per_exclusive_m2 ?? -1)
      : b.transactions - a.transactions || a.id.localeCompare(b.id));

  const [complexSearch, setComplexSearch] = useState('');
  const [showSampleControls, setShowSampleControls] = useState(false);
  const [complexPage, setComplexPage] = useState(1);
  const matching = complexes.filter(row => (row.name || row.id).toLocaleLowerCase().includes(complexSearch.trim().toLocaleLowerCase()));
  const pageSize = 10;
  const totalPages = Math.max(1, Math.ceil(matching.length / pageSize));
  const visiblePage = Math.min(complexPage, totalPages);
  const firstRow = (visiblePage - 1) * pageSize;

  const body = <>
    {!props.inline && <header className="p32-header"><h2 ref={heading} tabIndex={-1} id={title}>시장 근거</h2>
      <button type="button" className="secondary" data-testid="market-return" aria-label="검토 화면으로 돌아가기" onClick={onClose} disabled={adoptionRunning}>×</button>
    </header>}
    <div className="p32-context">
    {currentGeographic ? <p className="p32-target-banner p32-active-context"><strong>현재 검토 사업지</strong> · {props.currentProjectLocation?.label ?? '사업지 주변 시장'}</p> : mode === 'geographic' ? <p className="p32-target-banner p32-active-context">
      <strong>분석 대상</strong> · {props.location?.label || '지정 위치 또는 행정구역 기준'}{session && props.candidateLabel && <span className="p32-context-note"> (활성 검토 사업지 ‘{props.candidateLabel}’와 별도 조회)</span>}
    </p> : !props.inline && <p className="p32-active-context">
      {mode === 'reference'
        ? <><strong>참고 사업지</strong> · {reference ? references[reference] : '참고 사업지를 선택하세요'}{props.projectReference && reference === props.projectReference && ' (현재 사업지 기록)'}</>
        : <><strong>현재 검토 사업지</strong> · {props.candidateLabel ?? '연결된 사업지 없음'}</>}
    </p>}
    <div className="p32-context-mode" role="group" aria-label="시장 근거 연결">
      <button type="button" aria-pressed={mode === 'geographic'} disabled={adoptionRunning}
        onClick={() => switchContext('geographic')}>위치·지역 분석</button>
      <button type="button" aria-pressed={mode === 'context'} disabled={adoptionRunning || !session} onClick={() => switchContext('context')}>현재 검토 사업지</button>
      <button type="button" aria-pressed={mode === 'reference'} data-testid="market-reference-mode" disabled={adoptionRunning}
        onClick={() => switchContext('reference')}>참고 사업지</button>
    </div>
    {mode === 'context' && props.currentProjectLocation && retainedAvailable && (
      <button type="button" className="secondary" disabled={adoptionRunning} onClick={() => {
        setRetainedSelection(retainedSelected ? '' : retainedKey);
        setDecisions({}); setHousingType(''); pinnedVersion.current = undefined;
        setReload(n => n + 1);
      }}>{retainedSelected ? '사업지 주변 시장 분석' : '사업지별 보존 가격 자료'}</button>
    )}
    {geographicMode ? null : mode === 'reference' ? <label>조회할 참고 사업지 <select aria-label="참고 사업지" data-testid="market-reference-site"
      value={reference} disabled={adoptionRunning} onChange={e => switchContext('reference', e.target.value as Reference | '')}>
      <option value="">참고 사업지 선택</option>
      {Object.entries(references).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>
      : !props.inline && <strong>{props.candidateLabel ?? '사업지 미연결'}</strong>}
    </div>
    {geographicMode ? <GeographicMarket key={geographicKey} api={api} session={session} location={geographicLocation} hideTargetBanner lockLocation={currentGeographic}
      adoptionBlocked={props.adoptionBlocked} onAdopted={props.onAdopted} onAdoptionError={props.onAdoptionError}
      onBusy={setAdoptionRunning} /> : <>
    {!context && <p className="p32-status" role="status">참고 사업지를 선택하면 거래와 공급 자료를 볼 수 있습니다.</p>}
    {pending && !result && <p className="p32-status" role="status">시장 근거를 조회하는 중입니다.</p>}
    {current?.error && <div className="p32-status p32-status-error" role="alert"><span>{current.error}</span>
      <button type="button" className="secondary" onClick={() => {
        pinnedVersion.current = undefined; setDecisions({}); setReload(n => n + 1);
      }}>다시 조회</button>
      {mode === 'context' && filtersUnavailable && <button type="button" onClick={() => switchContext(props.currentProjectLocation ? 'context' : 'geographic')}>지역 자료로 분석하기</button>}
    </div>}
    {context && (mode === 'context' || result) && <div className={mode === 'reference' ? 'p32-reference-overview' : 'p32-design-overview p32-design-overview-single'}>
      {result && <MarketSummary result={result} currentPerM2={mode === 'reference' ? undefined : currentPerM2} showCurrentRange={mode === 'context'} />}
    {mode === 'reference' ? <div className="p32-reference-use">
      <p>이 자료는 비교 검토에 활용할 수 있으며 현재 사업수지에는 반영되지 않습니다.</p>
    </div> : <section className="p32-adoption"><h3>사업성 분석에 이 가격을 사용할 수 있나요?</h3>
      {(currentPrice !== null || offeredPrice !== null) && <div className="p32-design-comparison">
        {currentPrice !== null && <div><span>현재 가정 · 원/세대</span><strong title={exactWon(currentPrice)}>{displayWon(currentPrice)}</strong></div>}
        {offeredPrice !== null && <div><span>제안 가격 · 원/세대</span><strong title={exactWon(offeredPrice)}>{displayWon(offeredPrice)}</strong></div>}
      </div>}
      {!inactive && priceDifference !== null && <p title={exactWon(priceDifference)}>동일 주택형 · 제안 − 현재 {priceDifference > 0 ? '+' : ''}{displayWon(priceDifference)}{priceChangePercent !== null && <> ({priceChangePercent > 0 ? '+' : ''}{Math.abs(priceChangePercent) > 0 && Math.abs(priceChangePercent) < 0.01 ? (priceChangePercent < 0 ? '−0.01% 초과(음수)' : '0.01% 미만') : new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 2 }).format(priceChangePercent) + '%'})</>}</p>}
      {(currentPrice !== null || offeredPrice !== null) && <details><summary>가격 및 단위 확인</summary>
        {currentPrice !== null && <p>현재 {exactWon(currentPrice)}</p>}
        {offeredPrice !== null && <p>제안 {exactWon(offeredPrice)}</p>}
        {!inactive && priceDifference !== null && <p>차이 {exactWon(priceDifference)}</p>}
      </details>}
      <p className={inactive ? 'p32-adoption-why' : undefined}>{inactive ? '보존된 승인 가격의 채택 조건을 확인할 수 없습니다. 위치·지역 분석에서 거래를 골라 가격 가정을 입력할 수 있습니다.'
          : housingType ? '승인된 주택형의 가격은 자격 확인을 거쳐 채택할 수 있습니다.'
          : '아래에서 공식 주택형을 선택하면 가격 채택 가능 여부를 확인할 수 있습니다.'}</p>
      <button type="button" data-testid="market-adoption" disabled={inactive || !housingType || adoptionRunning || props.adoptionBlocked || pending || picked?.reply.state === 'eligible'}
        onClick={() => void previewPrice()}>가격 채택 자격 확인</button>
      {picked?.reply.state === 'ineligible' && <ul>{picked.reply.reasons.map(r => <li key={r}>{errorCopy(new Error(r))}</li>)}</ul>}
      {picked?.reply.state === 'eligible' && picked.reply.candidate && <div role="group" aria-label="가격 채택 확인">
        <p>{housingType} · 전용 {picked.intent.exclusive_m2}㎡ · {won(picked.reply.candidate.price_krw)} · 승인 근거 {picked.reply.candidate.approval_ref}</p>
        <button type="button" onClick={() => void applyPrice()} disabled={adoptionRunning || props.adoptionBlocked}>확인하여 채택</button>
        <button type="button" className="secondary" onClick={() => setAdoption(undefined)} disabled={adoptionRunning}>취소</button>
      </div>}
      {!!adoptionMessage && <p role="alert">{adoptionMessage}</p>}
    </section>}
    </div>}
    {result && <details><summary>거래 및 단지 가중 가격 분포</summary>
      <p>거래 가중 원/전용㎡ Q1 / 중앙 / Q3 · {quartiles(obj(analysis?.summary).transaction_weighted_krw_per_exclusive_m2)}</p>
      <p>단지 가중 원/전용㎡ Q1 / 중앙 / Q3 · {quartiles(obj(analysis?.summary).complex_weighted_krw_per_exclusive_m2)}</p>
    </details>}
    {context && !filtersUnavailable && <FilterForm draft={draft} setDraft={setDraft} loading={pending || adoptionRunning}
      applied={analysis?.filters} submitted={filters} changed={!!result && !pending && filterQuery(draft, {}).toString() !== filterQuery(filters, {}).toString()}
      submit={e => { e.preventDefault(); if (draft !== filters) setDecisions({}); setFilters(draft); }} reset={() => {
        setDraft(defaultFilters); setFilters(defaultFilters); setDecisions({});
      }} />}

    {result && <>

      <section className="p32-reading-section"><h3>비교 단지</h3>
        {!!complexes.length && <div className="p32-list-controls">
          <label>단지명 검색 <input type="search" value={complexSearch} onChange={e => { setComplexSearch(e.target.value); setComplexPage(1); }} /></label>
          <label>정렬 <select value={sortBy} onChange={e => { setSortBy(e.target.value as typeof sortBy); setComplexPage(1); }}>
            <option value="trades">거래 많은 순</option><option value="distance">거리 가까운 순</option><option value="amount">중위가 높은 순</option></select></label>
          <button type="button" className="secondary" aria-pressed={showSampleControls}
            onClick={() => setShowSampleControls(open => !open)}>가격 집계에 포함할 단지 설정</button>
        </div>}
        {showSampleControls && !!complexes.length && <p>포함할 단지를 바꾸면 위 시장 요약의 거래 건수와 가격이 다시 계산됩니다.</p>}
        {!complexes.length && <p>선택할 수 있는 단지가 없습니다.</p>}
        {!!complexes.length && !matching.length && <p role="status">검색어와 일치하는 단지가 없습니다.</p>}
        {!!matching.length && <><Table heads={['단지', '거리 (m)', '거래 (건)', '거래 중앙값 (원/전용㎡)', ...(showSampleControls ? ['가격 집계'] : [])]} numeric={[1, 2, 3]}>{matching.slice(firstRow, firstRow + pageSize).map(complex =>
          <tr key={complex.id}><th scope="row">{complex.name || complex.id}</th><td>{value(complex.distance_m)}</td>
            <td>{value(complex.transactions)}</td><td>{won(complex.median_krw_per_exclusive_m2)}</td>{showSampleControls && <td>
              <label><span className="peak-sr-only">{complex.name || complex.id} 사용</span>
                <select data-testid="market-comparable-toggle" disabled={adoptionRunning} value={decisions[complex.id] ?? 'auto'}
                  onChange={e => {
                    const v = e.target.value;
                    setDecisions(items => {
                      const next = { ...items };
                      if (v === 'auto') delete next[complex.id];
                      else if (v === 'include' || v === 'exclude') next[complex.id] = v;
                      return next;
                    });
                  }}>
                  <option value="auto">자동 · {complex.selected ? '포함' : '제외'}</option>
                  <option value="include">수동 포함</option><option value="exclude">수동 제외</option>
                </select></label></td>}</tr>)}</Table>
          <div className="p32-list-controls">
            <span role="status">전체 {value(complexes.length)}곳 · 검색 결과 {value(matching.length)}곳 중 {firstRow + 1}–{Math.min(firstRow + pageSize, matching.length)}</span>
            {totalPages > 1 && <>
              <button type="button" className="secondary" disabled={visiblePage === 1} onClick={() => setComplexPage(visiblePage - 1)}>이전 단지</button>
              <button type="button" className="secondary" disabled={visiblePage === totalPages} onClick={() => setComplexPage(visiblePage + 1)}>다음 단지</button>
            </>}
          </div></>}
      </section>
      <Housing market={market} housingType={housingType} setHousingType={value => { if (!adoptionRunning) setHousingType(value); }} />
      <Supply indicators={result.indicators} />
    </>}

    {result && <Sources evidence={result} />}
    </>}
  </>;
  if (props.inline) return <section data-testid="market-panel" className="p32-market-inline" aria-label="시장 근거">{body}</section>;
  return <dialog data-testid="market-panel" className="product-evidence-reader p32-market-dialog" ref={dialog} aria-labelledby={title}
    onCancel={event => { event.preventDefault(); if (!adoptionRunning) onClose(); }}>{body}</dialog>;
}
