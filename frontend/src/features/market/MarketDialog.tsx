import './market.css';
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { ApiError, type createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { Housing, obj, Sources, Supply, Table, value, won } from './MarketEvidenceSections';
import { MarketSummary } from './MarketSummary';
import type { MarketEvidence, PriceIntent, PricePreview } from './market-contract';

const references = {
  gocheok4: '고척4', cheolsan10_11: '철산10·11', choryang3: '초량3', gwacheon4: '과천4',
  daeyeon3: '대연3', lh_daejeon_daedong_2_1bl: 'LH 대전대동2 1BL', sindang10: '신당10', yeouido_sibeom: '여의도시범',
};
type Reference = keyof typeof references;
const defaultFilters = {
  scope: 'primary', months: '12', radius_m: '', area_min: '', area_max: '',
  age_min: '', age_max: '', property_type: 'apartment', area_m2: '',
};
type Filters = typeof defaultFilters;
type Override = 'include' | 'exclude';
type Props = {
  api: ReturnType<typeof createApiClient>; session: Session | null; entry: string; candidateLabel?: string;
  opener: HTMLElement; onClose: () => void; adoptionBlocked: boolean; inline?: boolean;
  onAdopted: (next: Session, previous: Session) => void; onAdoptionError: (previous: Session) => void;
};

function errorCopy(error: unknown) {
  const code = error instanceof ApiError ? error.code : undefined;
  const reasons: Record<string, string> = {
    market_site_binding_unverified: '현재 사업지에 확인된 공식 판본 연결이 없습니다. 참고 사업지를 별도로 열람할 수 있습니다.',
    market_scenario_changed: 'Scenario가 변경됐습니다. 새로 읽어 주세요.',
    market_evidence_changed: '시장 근거 판본이 변경됐습니다. 새로 읽기에서 최신 판본을 확인하세요.',
    market_snapshot_unavailable: '시장 근거 스냅샷을 사용할 수 없습니다.',
    invalid_market_query: '범위 및 면적·연령 입력을 확인하세요.',
    invalid_market_site_query: '범위 및 면적·연령 입력을 확인하세요.',
    approved_market_price_unavailable: '승인된 시장 가격 없음',
    verified_site_binding_required: '공식 사업지 판본 연결 필요',
    market_sample_required: '검증된 비교 표본 필요',
    housing_type_required: '공식 주택형과 면적 선택 필요',
  };
  return (code && reasons[code]) || (error instanceof Error && reasons[error.message]) || '시장 근거를 확인할 수 없습니다.';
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

function FilterForm({ draft, setDraft, submit, reset, loading }: {
  draft: Filters; setDraft: (next: Filters) => void; submit: (e: FormEvent) => void; reset: () => void; loading: boolean;
}) {
  return <form onSubmit={submit}><fieldset className="p32-filter" disabled={loading}>
    <label>공간 기준<select value={draft.scope} onChange={e => setDraft({ ...draft, scope: e.target.value, radius_m: '' })}>
      <option value="primary">기본 반경</option><option value="relaxed">완화 반경</option><option value="district">행정구</option>
    </select></label>
    <label>거래 기간<select value={draft.months} onChange={e => setDraft({ ...draft, months: e.target.value })}>
      <option value="6">6개월</option><option value="12">12개월</option><option value="24">24개월</option>
    </select></label>
    <label>주택 유형<select value={draft.property_type} onChange={e => setDraft({ ...draft, property_type: e.target.value })}>
      <option value="apartment">아파트</option><option value="officetel">오피스텔 · 미지원</option>
      <option value="other">기타 · 미지원</option>
    </select></label>
    {([
      ['radius_m', '반경 (m)', 1, 1],
      ['area_min', '최소 전용면적 (㎡)', 0.0001, 0.0001], ['area_max', '최대 전용면적 (㎡)', 0.0001, 0.0001],
      ['age_min', '최소 건축연령 (년)', 0, 1], ['age_max', '최대 건축연령 (년)', 0, 1],
      ['area_m2', '가정 전용면적 (㎡)', 10, 0.0001],
    ] as const).map(([key, label, min, step]) =>
      <label key={key}>{label}<input type="number" min={min} step={step} value={draft[key]}
        disabled={key === 'radius_m' && draft.scope === 'district'} max={key === 'area_m2' ? 500 : undefined}
        onChange={e => setDraft({ ...draft, [key]: e.target.value })} /></label>)}
    <button type="submit" data-testid="market-filter-submit" disabled={loading}>필터 적용</button>
    <button type="button" className="secondary" onClick={reset}>선택 초기화</button>
  </fieldset></form>;
}

export function MarketDialog(props: Props) {
  const { session, api, onClose, opener } = props;
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const title = useId();
  const [mode, setMode] = useState<'context' | 'reference'>('context');
  const [reference, setReference] = useState<Reference>('gocheok4');
  const [draft, setDraft] = useState<Filters>(defaultFilters);
  const [filters, setFilters] = useState<Filters>(defaultFilters);
  const [decisions, setDecisions] = useState<Record<string, Override>>({});
  const [reload, setReload] = useState(0);
  const [housingType, setHousingType] = useState('');
  const [sortBy, setSortBy] = useState<'distance' | 'amount' | 'trades'>('trades');
  const [packet, setPacket] = useState<{ signature: string; data?: MarketEvidence; error?: string }>();
  const [adoption, setAdoption] = useState<{ signature: string; intent: PriceIntent; reply: PricePreview }>();
  const [adoptionMessage, setAdoptionMessage] = useState('');
  const [adoptionRunning, setAdoptionRunning] = useState(false);
  const preview = useRef<AbortController | null>(null);
  const pinnedVersion = useRef<{ context: string; version: string } | undefined>(undefined);
  const context = mode === 'reference' ? reference : session
    ? `${session.session_id}:${session.view.request.scenario.scenario_id}:${session.event_version}:${session.view.snapshot_id}` : '';
  const query = filterQuery(filters, decisions).toString();
  const signature = [mode, context, query, reload].join('|');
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
  const candidateRow = picked?.reply.state === 'eligible' && picked.reply.candidate && Array.isArray(rows)
    ? rows.map(obj).filter(row => row.row_id === picked.reply.candidate?.row_id) : [];
  const currentPrice = candidateRow.length === 1 && typeof candidateRow[0].price_krw === 'number' ? candidateRow[0].price_krw : null;
  const targetArea = picked?.intent.exclusive_m2 ? Number(picked.intent.exclusive_m2) : NaN;
  const currentPerM2 = currentPrice !== null && Number.isFinite(targetArea) && targetArea > 0 ? currentPrice / targetArea : null;

  useEffect(() => {
    if (!props.inline) dialog.current?.showModal();
    heading.current?.focus();
    return () => { if (!props.inline && opener.isConnected) opener.focus(); };
  }, [opener, props.inline]);
  useEffect(() => {
    if (!context) return;
    const controller = new AbortController();
    const params = new URLSearchParams(query);
    if (mode === 'reference') params.set('site', reference);
    else if (session) {
      params.set('session_id', session.session_id);
      params.set('scenario_id', session.view.request.scenario.scenario_id);
      params.set('event_version', String(session.event_version));
    }
    if (pinnedVersion.current?.context === context) params.set('evidence_version', pinnedVersion.current.version);
    void api.marketEvidence(params, mode === 'context' ? session : null, controller.signal).then(data => {
      if (controller.signal.aborted || signatureRef.current !== signature) return;
      const version = data.analysis?.evidence_version;
      if (version) pinnedVersion.current = { context, version };
      setPacket({ signature, data });
    }, error => {
      if (!controller.signal.aborted && signatureRef.current === signature) setPacket({ signature, error: errorCopy(error) });
    });
    return () => controller.abort();
  }, [api, context, mode, query, reference, session, signature]);

  useEffect(() => {
    setAdoptionMessage('');
    setAdoptionRunning(false);
    return () => preview.current?.abort();
  }, [signature, housingType]);

  function switchContext(nextMode: typeof mode, nextReference = reference) {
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
    } catch (error) {
      if (signatureRef.current === signature) setAdoptionMessage(errorCopy(error));
      props.onAdoptionError(session);
    } finally {
      setAdoptionRunning(false);
      setAdoption(undefined);
    }
  }

  const inactive = mode === 'reference' || !session || !result?.binding || !analysis?.sample_version;
  const complexes = [...(analysis?.complexes ?? [])].sort((a, b) =>
    sortBy === 'distance' ? (a.distance_m ?? Infinity) - (b.distance_m ?? Infinity)
      : sortBy === 'amount' ? (b.median_krw_per_exclusive_m2 ?? -1) - (a.median_krw_per_exclusive_m2 ?? -1)
      : b.transactions - a.transactions || a.id.localeCompare(b.id));

  const body = <>
    <header><h2 ref={heading} tabIndex={-1} id={title}>시장 근거</h2>
      <button type="button" className="secondary" data-testid="market-return" onClick={onClose} disabled={adoptionRunning}>{props.inline ? '자료 상태로 돌아가기' : '검토 화면으로 돌아가기'}</button>
    </header>
    <p>{mode === 'reference' ? '참고 사업지' : '검토 중인 사업지'} · {mode === 'reference'
      ? references[reference]
      : props.candidateLabel ?? (session?.view.mode === 'mock' ? '가정으로 검토 중' : '사업지 이름 미확인')}</p>
    <div role="group" aria-label="시장 근거 연결">
      <button type="button" aria-pressed={mode === 'context'} disabled={adoptionRunning} onClick={() => switchContext('context')}>현재 검토 사업지</button>
      <button type="button" aria-pressed={mode === 'reference'} data-testid="market-reference-mode" disabled={adoptionRunning}
        onClick={() => switchContext('reference')}>참고 사업지</button>
    </div>
    {mode === 'reference' && <label>참고 사업지 <select aria-label="참고 사업지" data-testid="market-reference-site"
      value={reference} disabled={adoptionRunning} onChange={e => switchContext('reference', e.target.value as Reference)}>
      {Object.entries(references).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select>
      <span> · 현재 검토와 별도로 참고 자료를 살펴봅니다</span></label>}
    {!context && <p role="status">사업지를 선택하고 검토를 시작해 주세요. 참고 사업지는 지금 열람할 수 있습니다.</p>}
    {pending && <p role="status">시장 근거 조회 중</p>}
    {current?.error && <p role="alert">{current.error} <button type="button" className="secondary" onClick={() => {
      pinnedVersion.current = undefined; setDecisions({}); setReload(n => n + 1);
    }}>새로 읽기</button></p>}
    <div className="p32-design-overview">
      {result ? <MarketSummary result={result} currentPerM2={currentPerM2} /> : <section className="p32-design-summary"><h3>시장 요약</h3><p>현재 조건의 시장 자료를 확인할 수 없습니다.</p></section>}
      <section className="p32-adoption"><h3>사업수지 가격 채택</h3>
        <div className="p32-design-comparison"><div><span>현재 가정 · 원/세대</span><strong>{currentPrice === null ? '대상 확인 필요' : won(currentPrice)}</strong></div><div><span>제안 가격 · 원/세대</span><strong>{picked?.reply.state === 'eligible' && picked.reply.candidate ? won(picked.reply.candidate.price_krw) : '미확인'}</strong></div></div>
        <p className={inactive ? 'p32-adoption-why' : undefined}>{mode === 'reference' ? '참고 사업지는 현재 Finance 입력과 연결되지 않습니다.'
          : inactive ? '공식 사업지 자료, 사용 승인을 받은 가격, 확인된 비교 거래가 필요합니다.'
            : '확인된 단일 주택형의 승인 중앙값만 명시적으로 채택할 수 있습니다.'}</p>
        <button type="button" data-testid="market-adoption" disabled={inactive || !housingType || adoptionRunning || props.adoptionBlocked || pending || picked?.reply.state === 'eligible'} onClick={() => void previewPrice()}>가격 채택 자격 확인</button>
        {picked?.reply.state === 'ineligible' && <ul>{picked.reply.reasons.map(r => <li key={r}>{errorCopy(new Error(r))}</li>)}</ul>}
        {picked?.reply.state === 'eligible' && picked.reply.candidate && <div aria-label="가격 채택 확인">
          <p>{housingType} · 전용 {picked.intent.exclusive_m2}㎡ · {won(picked.reply.candidate.price_krw)} · 승인 근거 {picked.reply.candidate.approval_ref}</p>
          <button type="button" onClick={() => void applyPrice()} disabled={adoptionRunning || props.adoptionBlocked}>확인하여 채택</button>
          <button type="button" className="secondary" onClick={() => setAdoption(undefined)} disabled={adoptionRunning}>취소</button>
        </div>}
        {!!adoptionMessage && <p role="alert">{adoptionMessage}</p>}
      </section>
    </div>
    {context && <FilterForm draft={draft} setDraft={setDraft} loading={pending || adoptionRunning}
      submit={e => { e.preventDefault(); if (draft !== filters) setDecisions({}); setFilters(draft); }} reset={() => {
        setDraft(defaultFilters); setFilters(defaultFilters); setDecisions({});
      }} />}
    {result && <>
      <section><h3>비교 단지</h3><label>정렬 <select value={sortBy} onChange={e => setSortBy(e.target.value as typeof sortBy)}>
        <option value="trades">거래 많은 순</option><option value="distance">거리 가까운 순</option><option value="amount">중위가 높은 순</option></select></label>
        {!complexes.length && <p>선택할 수 있는 단지가 없습니다.</p>}
        {!!complexes.length && <Table heads={['단지', '거리', '거래', '원/전용㎡ 중위가', '표본 사용']}>{complexes.map(complex =>
          <tr key={complex.id}><th scope="row">{complex.name || complex.id}</th><td>{value(complex.distance_m)}m</td>
            <td>{value(complex.transactions)}</td><td>{won(complex.median_krw_per_exclusive_m2)}</td><td>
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
                </select></label></td></tr>)}</Table>}
      </section>
      <Housing market={market} housingType={housingType} setHousingType={value => { if (!adoptionRunning) setHousingType(value); }} />
      <Supply indicators={result.indicators} />
    </>}
    {result && <Sources evidence={result} />}
  </>;
  if (props.inline) return <section data-testid="market-panel" className="p32-market-inline" aria-labelledby={title}>{body}</section>;
  return <dialog data-testid="market-panel" className="product-evidence-reader p32-market-dialog" ref={dialog} aria-labelledby={title}
    onCancel={event => { event.preventDefault(); if (!adoptionRunning) onClose(); }}>{body}</dialog>;
}
