import { useEffect, useRef, useState } from 'react';
import { LatestRequest, type createApiClient } from '../../api';
import { CatalogCandidateDetails, type ProjectActions } from './CatalogCandidateDetails';
import type { CatalogQuery } from './catalog-contract';

type CatalogApi = Pick<ReturnType<typeof createApiClient>, 'catalog' | 'projectSource'>;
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
  stale: '과거 기록을 표시합니다. 현재 사업 상태는 별도로 확인해야 합니다.',
  error: '전국 후보를 불러오지 못했습니다. 다시 조회하거나 위 등록 후보에서 검토를 시작하세요.',
};

export function NationwideCatalog({ api, ...actions }: { api: CatalogApi } & ProjectActions) {
  const [request] = useState(() => new LatestRequest());
  const [draft, setDraft] = useState<CatalogQuery>({});
  const [query, setQuery] = useState<CatalogQuery>({ page: 1, page_size: 20 });
  const [state, setState] = useState<CatalogState>({ status: 'loading' });

  const [filterOptions, setFilterOptions] = useState<Reply['filter_options']>();
  const [selectedId, setSelectedId] = useState('');
  const [detailOpen, setDetailOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const selectedButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    void request.run(signal => api.catalog({ ...query, include_filters: 1 }, signal), outcome => {
      if ('error' in outcome) {
        setFilterOptions(undefined);
        setState({ status: 'error' });
        return;
      }
      setFilterOptions(outcome.value.filter_options);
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
    load({ page: 1, page_size: 20 });
  }

  const reply = 'reply' in state ? state.reply : null;
  const selected = reply?.records.find(record => record.catalog_id === selectedId);
  const pageCount = reply ? Math.ceil(reply.total / reply.page_size) : 0;
  const visibleRecords = expanded ? reply?.records : reply?.records.slice(0, 5);
  const canReset = labels.some(([key]) => draft[key] || query[key]) || (query.page ?? 1) > 1;
  const choices = {
    province: filterOptions?.provinces ?? [],
    city: [...new Set(filterOptions?.cities
      .filter(city => !draft.province || city.province === draft.province)
      .map(city => city.name))],
    type: filterOptions?.types ?? [],
    stage: filterOptions?.stages ?? [],
  };
  return <section className="cv-surface cv-catalog" aria-labelledby="catalog-title">
    <div className="cv-catalog-head"><h3 id="catalog-title" className="cv-h2">전국 정비사업 카탈로그</h3>
      {reply && <span className="cv-small">전체 기록 {reply.total_snapshot_records.toLocaleString('ko-KR')}건 · 검색 결과 {reply.total.toLocaleString('ko-KR')}건 · 기준일 {reply.source.reference_date}</span>}</div>
    <form aria-label="전국 카탈로그 검색" className="cv-catalog-form" onSubmit={event => {
      event.preventDefault();
      load({ ...draft, page: 1, page_size: 20 });
    }}>
      {labels.map(([key, label]) => <label key={key}>{label}
        {key === 'q' ? <input type="search" value={draft.q ?? ''} maxLength={100}
          onChange={event => setDraft({ ...draft, q: event.target.value })} /> :
          <select disabled={!filterOptions} value={draft[key] ?? ''} onChange={event => {
            const value = event.target.value;
            setDraft(current => key === 'province'
              ? { ...current, province: value, city: '' }
              : { ...current, [key]: value });
          }}>
            <option value="">전체</option>
            {choices[key].map(value => <option key={value} value={value}>{value}</option>)}
          </select>}
      </label>)}
      <button type="submit" className="primary">전국 검색</button>
      <button type="button" className="secondary" disabled={!canReset} onClick={resetSearch}>초기화</button>
    </form>
    <p role="status" className={state.status === 'ready' ? 'peak-sr-only' : `cv-catalog-status is-${state.status}`}>{state.status === 'loading' && <span className="cv-state-spinner" aria-hidden="true" />}{statusLabels[state.status]}</p>
    {state.status === 'error' && <button type="button" className="secondary"
      onClick={() => load({ ...query })}>다시 조회</button>}
    {reply && <>
      {detailOpen && selected && <CatalogCandidateDetails key={selected.catalog_id} record={selected} api={api} {...actions}
        onBack={() => {
          setDetailOpen(false);
          requestAnimationFrame(() => selectedButton.current?.focus());
        }} />}
      <div id="catalog-results" hidden={detailOpen && !!selected}>
      {visibleRecords?.length ? <table className="cv-catalog-table" aria-label="전국 정비사업 후보">
        <thead><tr><th scope="col">사업명</th><th scope="col">시·도 · 시·군·구</th><th scope="col">사업 유형</th><th scope="col">사업 단계</th><th scope="col"><span className="peak-sr-only">상세</span></th></tr></thead>
        <tbody>{visibleRecords.map(record => <tr key={record.catalog_id} className={record.catalog_id === selectedId ? 'is-selected' : undefined}>
          <th scope="row">{record.raw_fields['구역명칭'] || '이름 미제공'}</th>
          <td>{[record.raw_fields['시도'], record.raw_fields['시군구']].filter(Boolean).join(' ') || '미확인'}</td>
          <td>{record.raw_fields['사업유형'] || '미확인'}</td><td>{record.raw_fields['현 사업추진단계'] || '미확인'}</td>
          <td><button type="button" className="cv-link-button" ref={record.catalog_id === selectedId ? selectedButton : undefined}
            aria-pressed={record.catalog_id === selectedId} aria-label={`${record.raw_fields['구역명칭'] || '후보'} 상세`}
            onClick={() => { setSelectedId(record.catalog_id); setDetailOpen(true); }}>상세</button></td>
        </tr>)}</tbody>
      </table> : reply.total > 0 && <p>현재 페이지에 표시할 후보가 없습니다.</p>}
      {expanded && pageCount > 0 && <nav aria-label="전국 카탈로그 페이지" className="cv-catalog-pages">
        <button type="button" className="secondary" disabled={reply.page <= 1}
          onClick={() => load({ ...query, page: reply.page - 1 })}>이전</button>
        <span className="cv-small">{((reply.page - 1) * reply.page_size + 1).toLocaleString('ko-KR')}–{Math.min(reply.page * reply.page_size, reply.total).toLocaleString('ko-KR')} / {reply.total.toLocaleString('ko-KR')} · {reply.page} / {pageCount} 페이지</span>
        <button type="button" className="secondary" disabled={reply.page >= pageCount}
          onClick={() => load({ ...query, page: reply.page + 1 })}>다음</button>
      </nav>}
      {(reply.total > 5 || expanded) && <div className="cv-catalog-more">
        <button type="button" className="cv-link-button" aria-expanded={expanded} aria-controls="catalog-results"
          onClick={() => setExpanded(value => !value)}>{expanded ? '목록 접기' : '전체 목록 보기'}</button>
      </div>}
      </div>
    </>}
  </section>;
}
