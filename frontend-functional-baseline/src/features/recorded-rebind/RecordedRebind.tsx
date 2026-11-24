import { useLayoutEffect, useRef, useState } from 'react';
import { ApiError, type createApiClient } from '../../api';
import { selectable, type Session, type SiteSource } from '../../contracts';
import { carriedAssumptions, rebindIntent, publishRebound, type RebindIntent } from './rebind-contract';

type Api = ReturnType<typeof createApiClient>;
type Inspection = Awaited<ReturnType<Api['source']>>['response'];
const names = ['일반분양 단가 (원/세대)', '직접공사비 단가 (원/㎡)', '연 금리 (bps)', '건축면적 (㎡)'];
function siteName(site: NonNullable<SiteSource['records']>[number]) {
  const name = site.fields.site_name?.value;
  return typeof name === 'string' ? name : site.site_id;
}

export function RecordedRebind({ api, origin, blocked, onOpen, onRecover }: {
  api: Api; origin: Session; blocked: boolean; onOpen: (target: Session) => boolean; onRecover: () => void;
}) {
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [visible, setVisible] = useState(false);
  const [choice, setChoice] = useState<{ site: string; fallback: boolean } | null>(null);
  const [preview, setPreview] = useState<RebindIntent | null>(null);
  const [retry, setRetry] = useState<RebindIntent | null>(null);
  const [originMissing, setOriginMissing] = useState(false);
  const inFlight = useRef(false);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const generation = useRef(0);
  const current = useRef({ origin, blocked, onOpen });
  useLayoutEffect(() => { current.current = { origin, blocked, onOpen }; }, [origin, blocked, onOpen]);
  useLayoutEffect(() => () => { generation.current++; }, []);

  function clear() {
    generation.current++;
    setInspection(null);
    setChoice(null);
    setPreview(null);
    setRetry(null);
    inFlight.current = false;
    setPending(false);
    setOriginMissing(false);
    setVisible(false);
    setMessage('');
  }

  async function inspect() {
    const token = ++generation.current;
    setVisible(true);
    setPending(true);
    setMessage('');
    try {
      const reply = await api.source('recorded');
      if (token === generation.current) setInspection(reply.response);
    } catch {
      if (token === generation.current) setMessage('기록 사업지 조회 실패 · 다시 조회하세요.');
    } finally {
      if (token === generation.current) setPending(false);
    }
  }

  function isCurrent(intent: RebindIntent) {
    return !current.current.blocked &&
      current.current.origin.session_id === intent.rebinding.origin_session_id &&
      current.current.origin.event_version === intent.rebinding.origin_event_version;
  }

  function confirm(intent: RebindIntent) {
    if (!isCurrent(intent)) {
      clear();
      setMessage('기존 검토 조건이 바뀌었습니다. 현재 조건을 적용하고 사업지를 다시 선택하세요.');
      return;
    }
    if (inFlight.current) return;
    inFlight.current = true;
    const token = ++generation.current;
    setPending(true);
    setRetry(null);
    setMessage('');
    void (async () => {
      try {
        // Keep listening after cancellation so a known committed destination can be released.
        const target = await api.rebind(intent);
        if (publishRebound(target, token === generation.current && isCurrent(intent),
          current.current.onOpen, value => {
            void api.delete(value).catch(() => { /* Bounded server store owns cleanup after transport loss. */ });
          })) return;
        if (token === generation.current) {
          setPreview(null);
          setInspection(null);
          setChoice(null);
          setMessage('새 검토를 열 수 없습니다. 기존 검토를 유지했습니다. 사업지를 다시 조회하세요.');
        }
      } catch (error) {
        if (token !== generation.current) return;
        const uncertain = error instanceof ApiError && (
          ['network', 'timeout', 'invalid_response'].includes(error.kind) ||
          (error.kind === 'http' && (error.status ?? 0) >= 500));
        if (uncertain && isCurrent(intent)) {
          setRetry(intent);
          setMessage('연결 결과를 확인하지 못했습니다. 같은 요청을 다시 확인할 수 있습니다.');
        } else {
          setPreview(null);
          setInspection(null);
          setChoice(null);
          setOriginMissing(error instanceof ApiError && error.status === 404);
          const body = error instanceof ApiError && error.status === 404
            ? '기존 검토 세션을 찾을 수 없습니다. 저장한 조건을 확인한 뒤 검토를 다시 구성하세요.'
            : error instanceof ApiError && error.status === 422
            ? '현재 가정의 범위 또는 계산을 확인하세요. 기존 검토를 유지했습니다.'
            : '사업지·자료 판본 또는 응답을 확인할 수 없습니다. 다시 조회하세요.';
          setMessage(body);
        }
      } finally {
        if (token === generation.current) {
          inFlight.current = false;
          setPending(false);
        }
      }
    })();
  }

  const values = carriedAssumptions(origin.view.request);
  const sources = inspection ? [
    { source: inspection, fallback: false },
    ...(inspection.fallback ? [{ source: inspection.fallback, fallback: true }] : []),
  ] : [];
  const chosenSource = sources.find(item => item.fallback === choice?.fallback)?.source;
  const selectedSite = chosenSource?.records?.find(site => site.site_id === choice?.site);
  return <section className="card" aria-label="기록 사업지 연결">
    <h2>기록 사업지 연결</h2>
    {message && <p role="status">{message}</p>}
    {!visible && <button type="button" disabled={blocked || !values} onClick={() => void inspect()}>기록 사업지 선택</button>}
    {originMissing && <button type="button" disabled={blocked} onClick={onRecover}>기존 검토 다시 구성</button>}
    {blocked && <p>기존 가정을 먼저 적용하거나 현재 세션을 확인하세요.</p>}
    {visible && <>
      {!inspection && <button type="button" disabled={pending || blocked} onClick={() => void inspect()}>기록 사업지 다시 조회</button>}
      {sources.map(({ source, fallback }) => <fieldset key={String(fallback)} disabled={pending || !!preview || blocked}>
        <legend>{fallback ? '기록 대체 자료' : '기본 자료'} · {source.state}</legend>
        {source.mode === 'recorded' && selectable(source) ? source.records?.map(site => <label key={site.site_id}>
          <input type="radio" checked={choice?.site === site.site_id && choice?.fallback === fallback}
            onChange={() => setChoice({ site: site.site_id, fallback })} />{siteName(site)}
        </label>) : <p>선택 가능한 기록 사업지가 없습니다.</p>}
      </fieldset>)}
      {selectedSite && chosenSource && <dl>
        <div><dt>선택 사업지</dt><dd>{siteName(selectedSite)} · {selectedSite.site_id}</dd></div>
        <div><dt>자료 버전</dt><dd>{chosenSource.source_version} · {selectedSite.version}</dd></div>
        <div><dt>원천 스냅샷</dt><dd>{chosenSource.snapshot_id}</dd></div>
        <div><dt>자료 기준</dt><dd>{chosenSource.mode} · {chosenSource.freshness.retrieval} / {chosenSource.freshness.reference}</dd></div>
      </dl>}
      {!preview && inspection && choice && <button type="button" disabled={blocked || pending}
        onClick={() => setPreview(rebindIntent(origin, 'recorded', inspection, choice.site, choice.fallback, crypto.randomUUID()))}>
        연결할 가정 확인
      </button>}
      {preview && <section aria-label="사업지 연결 확인">
        <p>공식 사업지·실제 수지·PF 적격 미확인. 아래 네 값은 새 사업지 검토에 가정으로 적용합니다.</p>
        <dl>{preview.carried.map((value, index) => <div key={names[index]}><dt>{names[index]}</dt><dd>{value.toLocaleString('ko-KR')}</dd></div>)}</dl>
        {retry ? <button type="button" disabled={pending || blocked} onClick={() => confirm(retry)}>같은 연결 요청 다시 확인</button> :
          <button type="button" disabled={pending || blocked} onClick={() => confirm(preview)}>가정 확인 · 새 사업지 검토 열기</button>}
      </section>}
      <button type="button" className="secondary" onClick={clear}>취소</button>
    </>}
  </section>;
}
