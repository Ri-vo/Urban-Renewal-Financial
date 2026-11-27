import { useEffect, useRef, useState } from 'react';
import { LatestRequest, type createApiClient } from '../../api';
import { CatalogCandidateDetails } from './CatalogCandidateDetails';
import type { CatalogQuery } from './catalog-contract';

type CatalogApi = Pick<ReturnType<typeof createApiClient>, 'catalog'>;
type Reply = Awaited<ReturnType<CatalogApi['catalog']>>;
type CatalogState = { status: 'loading' | 'error' } | { status: Reply['state']; reply: Reply };

const labels = [
  ['q', '사업명 또는 지역'], ['province', '시·도'], ['city', '시·군·구'],
  ['type', '사업 유형'], ['stage', '사업 단계'],
] as const;

const statusLabels = {
  loading: '전국 후보를 불러오는 중입니다.',
  ready: '전국 후보를 불러왔습니다.',
  empty: '검색 조건에 맞는 후보가 없습니다.',
  stale: '오래된 스냅샷입니다. 현재 사업 상태는 미확인입니다.',
  error: '전국 카탈로그를 불러오지 못했습니다.',
};

export function NationwideCatalog({ api }: { api: CatalogApi }) {
  const [request] = useState(() => new LatestRequest());
  const [draft, setDraft] = useState<CatalogQuery>({});
  const [query, setQuery] = useState<CatalogQuery>({ page: 1 });
  const [state, setState] = useState<CatalogState>({ status: 'loading' });

  const [selectedId, setSelectedId] = useState('');
  const [detailOpen, setDetailOpen] = useState(false);
  const selectedButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    void request.run(signal => api.catalog(query, signal), outcome => {
      if ('error' in outcome) {
        setState({ status: 'error' });
        return;
      }
      setState({ status: outcome.value.state, reply: outcome.value });
    });
    return () => request.invalidate();
  }, [api, query, request]);

  function load(next: CatalogQuery) {
    setDetailOpen(false);
    request.invalidate();
    setState({ status: 'loading' });
    setQuery(next);
  }

  function resetSearch() {
    setDraft({});
    load({ page: 1 });
  }

  const reply = 'reply' in state ? state.reply : null;
  const selected = reply?.records.find(record => record.catalog_id === selectedId);
  const pageCount = reply ? Math.ceil(reply.total / reply.page_size) : 0;
  const canReset = labels.some(([key]) => draft[key] || query[key]) || (query.page ?? 1) > 1;
  return <details className="peak-inset">
    <summary>전국 정비사업 카탈로그</summary>
    <p>전국 후보는 지도에 지적 자료가 설정되지 않은 환경에서도 조회할 수 있습니다. 지도와 기록 후보 검토는 각각의 자료를 사용합니다.</p>
    <p>과거 스냅샷에 수록된 후보입니다. 현재 사업 상태, 공식 필지 소속, 경제성은 미확인입니다.</p>
    <form aria-label="전국 카탈로그 검색" onSubmit={event => {
      event.preventDefault();
      load({ ...draft, page: 1 });
    }}>
      {labels.map(([key, label]) => <label key={key}>{label}
        <input type={key === 'q' ? 'search' : 'text'} value={draft[key] ?? ''} maxLength={100}
          onChange={event => setDraft({ ...draft, [key]: event.target.value })} />
      </label>)}
      <button type="submit">전국 검색</button>
      <button type="button" className="secondary" disabled={!canReset} onClick={resetSearch}>초기화</button>
    </form>
    <p role="status">{statusLabels[state.status]}</p>
    {state.status === 'error' && <button type="button" className="secondary"
      onClick={() => load({ ...query })}>다시 조회</button>}
    {reply && <>
      <p>전체 스냅샷 {reply.total_snapshot_records.toLocaleString('ko-KR')}건 · 검색 결과 {reply.total.toLocaleString('ko-KR')}건
        {' · '}기준일 {reply.source.reference_date}</p>
      {detailOpen && selected && <CatalogCandidateDetails key={selected.catalog_id} record={selected}
        onBack={() => {
          setDetailOpen(false);
          requestAnimationFrame(() => selectedButton.current?.focus());
        }} />}
      <div hidden={detailOpen && !!selected}>
      {reply.records.length > 0 ? <ul aria-label="전국 정비사업 후보" className="cv-atlas-list">
        {reply.records.map(record => <li key={record.catalog_id}>
          <button type="button" ref={record.catalog_id === selectedId ? selectedButton : undefined}
            aria-pressed={record.catalog_id === selectedId}
            onClick={() => { setSelectedId(record.catalog_id); setDetailOpen(true); }}>
            <strong>{record.raw_fields['구역명칭']}</strong>
            {' · '}{record.raw_fields['시도']} {record.raw_fields['시군구']}
            {record.catalog_id === selectedId && ' · 선택됨'}
          </button>
        </li>)}
      </ul> : reply.total > 0 && <p>현재 페이지에 표시할 후보가 없습니다.</p>}
      {pageCount > 0 && <nav aria-label="전국 카탈로그 페이지">
        <button type="button" className="secondary" disabled={reply.page <= 1}
          onClick={() => load({ ...query, page: reply.page - 1 })}>이전</button>
        <span> {reply.page} / {pageCount} 페이지 </span>
        <button type="button" className="secondary" disabled={reply.page >= pageCount}
          onClick={() => load({ ...query, page: reply.page + 1 })}>다음</button>
      </nav>}
      </div>
    </>}
  </details>;
}
