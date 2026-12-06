import { useEffect, useMemo, useRef, useState } from 'react';
import { LatestRequest, type createApiClient } from '../../api';
import type { AtlasProject, AtlasProjects, CatalogQuery, CatalogRecord } from './catalog-contract';
import { locationLabels } from './catalog-contract';

type CatalogApi = Pick<ReturnType<typeof createApiClient>, 'catalog'>;
type Reply = Awaited<ReturnType<CatalogApi['catalog']>>;
type Location = 'located' | 'unlocated' | 'unknown';
export type ReviewEligibility = 'eligible' | 'catalog' | 'unavailable' | 'unknown';
type Facts = { name: string; region: string; type: string; stage: string };
export type RegisteredDiscovery = Facts & { siteId: string; eligibility: ReviewEligibility; referenceDate?: string };
export type DiscoveryRow = Facts & {
  id: string;
  record?: CatalogRecord;
  registered?: RegisteredDiscovery;
  marker?: AtlasProject;
  location: Location;
  eligibility: ReviewEligibility;
};

const filters = [['province', '시·도'], ['city', '시·군·구'], ['type', '사업 유형'], ['stage', '사업 단계']] as const;
const reviewLabels = { eligible: '검토 자료 연결', catalog: '카탈로그 기록으로 검토 가능', unavailable: '검토 입력 미연결', unknown: '검토 연결 미확인' };
const mapLabels = { located: '지도 위치 있음', unlocated: '확인 가능한 위치 없음', unknown: '지도 위치 미확인' };
const pageSize = 20;

export function catalogFacts(record: CatalogRecord): Facts {
  const raw = record.raw_fields;
  return {
    name: raw['구역명칭'] || '이름 미제공',
    region: [raw['시도'], raw['시군구']].filter(Boolean).join(' '),
    type: raw['사업유형'],
    stage: raw['현 사업추진단계'],
  };
}

function matchesCatalog(record: CatalogRecord, query: CatalogQuery) {
  const raw = record.raw_fields;
  const text = query.q?.trim().toLowerCase();
  const values = { province: raw['시도'], city: raw['시군구'], type: raw['사업유형'], stage: raw['현 사업추진단계'] };
  return (!text || [raw['시도'], raw['시군구'], raw['구역명칭']].some(value => value?.toLowerCase().includes(text))) &&
    filters.every(([key]) => !query[key] || values[key]?.trim() === query[key]);
}

export function projectIndex(reply?: AtlasProjects, edition?: string) {
  const projects = new Map<string, AtlasProject>();
  const registered = new Map<string, AtlasProject>();
  const replyEditions = reply?.catalog_editions ?? (reply?.catalog_edition ? reply.catalog_edition.split(',') : []);
  const requestedEditions = edition ? edition.split(',') : [];
  if (!reply?.catalog_edition || reply.state === 'unavailable' ||
      (edition && (replyEditions.length !== requestedEditions.length || replyEditions.some((ed, i) => ed !== requestedEditions[i])))) {
    return { projects, registered };
  }
  const idCounts = new Map<string, number>();
  const siteCounts = new Map<string, number>();
  for (const marker of reply.projects) {
    const id = marker.record.catalog_id;
    idCounts.set(id, (idCounts.get(id) ?? 0) + 1);
    if (marker.site_id) siteCounts.set(marker.site_id, (siteCounts.get(marker.site_id) ?? 0) + 1);
  }
  for (const marker of reply.projects) {
    const id = marker.record.catalog_id;
    if (idCounts.get(id) !== 1 || !replyEditions.some(ed => id.startsWith(ed + ':'))) continue;
    projects.set(id, marker);
    if (marker.site_id && siteCounts.get(marker.site_id) === 1 && marker.record.verification !== 'ambiguous') {
      registered.set(marker.site_id, marker);
    }
  }
  return { projects, registered };
}

export function NationwideCatalog({ api, active, full, projects, projectFailed, registered, bindings, selected, onSelect, onCatalogEdition }: {
  api: CatalogApi; active: boolean; full: boolean; projects?: AtlasProjects; projectFailed: boolean;
  registered: RegisteredDiscovery[]; bindings: Record<string, string>; selected?: string; onSelect: (row: DiscoveryRow, opener: HTMLElement) => void;
  onCatalogEdition: (edition: string) => void;
}) {
  const cache = useRef(new Map<string, { first: Reply; rows: CatalogRecord[] }>());
  const lastEdition = useRef<string>(undefined);
  const [request] = useState(() => new LatestRequest());
  const [draft, setDraft] = useState<CatalogQuery>({});
  const [query, setQuery] = useState<CatalogQuery>({});
  const [page, setPage] = useState(1);
  const [pinnedEdition, setPinnedEdition] = useState<string>();
  const [location, setLocation] = useState<Location | ''>('');
  const [review, setReview] = useState<ReviewEligibility | ''>('');
  const [reply, setReply] = useState<Reply>();
  const [options, setOptions] = useState<Reply['filter_options']>();
  const [records, setRecords] = useState<CatalogRecord[]>();
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [retry, setRetry] = useState(0);
  const [comparison, setComparison] = useState<DiscoveryRow[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);

  const requestedEdition = pinnedEdition;
  const scansCatalog = (!!location || !!review) && review !== 'unavailable' && review !== 'unknown';
  const serverPage = scansCatalog ? 1 : page;

  useEffect(() => {
    if (!active) return;
    setState('loading');
    void request.run(async signal => {
      const cacheKey = JSON.stringify([query, requestedEdition ?? '', serverPage, scansCatalog]);
      const cached = cache.current.get(cacheKey);
      if (cached) return cached;
      const first = await api.catalog({ ...query, edition: requestedEdition, page: serverPage,
        page_size: scansCatalog ? 100 : pageSize, include_filters: 1 }, signal);
      if (!scansCatalog || first.total <= first.page_size) {
        const value = { first, rows: first.records };
        cache.current.set(cacheKey, value);
        return value;
      }
      const edition = (first.editions ?? [first.source.edition_id ?? 'molit:15160169:' + first.source.sha256]).join(',');
      const rows = [...first.records];
      const lastPage = Math.ceil(first.total / first.page_size);
      for (let next = 2; next <= lastPage; next += 2) {
        const pages = await Promise.all(Array.from({ length: Math.min(2, lastPage - next + 1) }, (_, offset) =>
          api.catalog({ ...query, edition, page: next + offset, page_size: first.page_size }, signal)));
        for (const result of pages) rows.push(...result.records);
      }
      const value = { first, rows };
      cache.current.set(cacheKey, value);
      return value;
    }, result => {
      if ('error' in result) {
        setReply(undefined);
        setRecords(undefined);
        setState('error');
        return;
      }
      const { first, rows } = result.value;
      const nextEdition = (first.editions ?? [first.source.edition_id ?? 'molit:15160169:' + first.source.sha256]).join(',');
      if (lastEdition.current && lastEdition.current !== nextEdition) cache.current.clear();
      lastEdition.current = nextEdition;
      setReply(first);
      setOptions(first.filter_options);
      setRecords(rows);
      setState('ready');
      onCatalogEdition(nextEdition);
    });
    return () => request.invalidate();
  }, [active, api, onCatalogEdition, requestedEdition, query, retry, request, scansCatalog, serverPage]);

  const replyEditions = reply ? (reply.editions ?? [reply.source.edition_id ?? 'molit:15160169:' + reply.source.sha256]) : [];
  const edition = reply ? replyEditions.join(',') : undefined;
  const { projects: byId, registered: bySite } = useMemo(() => projectIndex(projects, edition), [projects, edition]);
  const usableLocation = !projectFailed && projects?.state === 'ok' && !!edition && projects.catalog_edition === edition
    && (!projects.coverage || projects.coverage.located_rows === projects.coverage.displayed_rows);
  const bindingCounts = new Map<string, number>();
  Object.values(bindings).forEach(id => bindingCounts.set(id, (bindingCounts.get(id) ?? 0) + 1));
  const byCatalogSite = new Map(Object.entries(bindings).filter(([, id]) =>
    bindingCounts.get(id) === 1 && replyEditions.some(ed => id.startsWith(ed + ':'))).map(([site, id]) => [id, site]));
  const registeredById = new Map(registered.map(site => [site.siteId, site]));
  const text = query.q?.trim().toLowerCase();
  const matchesLocal = (facts: Facts) => (!text || [facts.name, facts.region, facts.type].some(value => value?.toLowerCase().includes(text))) &&
    (!query.province || facts.region?.includes(query.province)) && (!query.city || facts.region?.includes(query.city)) &&
    (!query.type || facts.type?.trim() === query.type) && (!query.stage || facts.stage?.trim() === query.stage);
  const catalogRow = (record: CatalogRecord): DiscoveryRow => {
    const marker = byId.get(record.catalog_id);
    const siteId = byCatalogSite.get(record.catalog_id);
    return { ...catalogFacts(record), id: record.catalog_id, record, marker,
      registered: siteId ? registeredById.get(siteId) : undefined,
      location: marker ? 'located' : usableLocation ? 'unlocated' : 'unknown', eligibility: siteId && registeredById.get(siteId)?.eligibility === 'eligible' ? 'eligible' : 'catalog' };
  };
  const matchesAttributes = (row: DiscoveryRow) => (!location || location === row.location) && (!review || review === row.eligibility);
  const catalogRows = state === 'ready' ? (records ?? []).map(catalogRow).filter(matchesAttributes)
    : state === 'error' ? [...byId.values()].map(marker => catalogRow(marker.record)).filter(row => matchesLocal(row) && matchesAttributes(row)) : [];
  const catalogSiteIds = new Set(catalogRows.flatMap(row => row.registered ? [row.registered.siteId] : []));
  const hasCatalogQuery = !!(query.q?.trim() || query.province || query.city || query.type || query.stage);
  const allCatalogMatchedKnown = !!reply && reply.total <= reply.page_size;
  const registeredRows = registered.filter(site => {
    const marker = bySite.get(site.siteId);
    const binding = bindings[site.siteId];
    const includedInCatalog = marker && state === 'ready' && !!edition &&
      projects?.catalog_edition === edition && matchesCatalog(marker.record, query);
    const onCurrentPage = !!binding && catalogRows.some(row => row.id === binding);
    const boundInUnfilteredCatalog = !!binding && byCatalogSite.get(binding) === site.siteId &&
      state === 'ready' && !hasCatalogQuery && !location && !review;
    const boundInCompleteResult = !!binding && byCatalogSite.get(binding) === site.siteId &&
      state === 'ready' && allCatalogMatchedKnown && onCurrentPage;
    return !onCurrentPage && !boundInUnfilteredCatalog && !boundInCompleteResult &&
      !includedInCatalog && !catalogSiteIds.has(site.siteId) && matchesLocal(site);
  })
    .map<DiscoveryRow>(site => {
      const marker = bySite.get(site.siteId);
      return marker ? catalogRow(marker.record) : { ...site, registered: site, id: site.siteId, location: 'unknown' };
    }).filter(matchesAttributes);
  const count = location || review ? catalogRows.length : reply?.total ?? 0;
  const pageCount = state === 'ready' ? Math.ceil(count / pageSize) : 0;
  const rows = [...(page === 1 ? registeredRows : []),
    ...((location || review) && state === 'ready' ? catalogRows.slice((page - 1) * pageSize, page * pageSize) : catalogRows)];

  function goToPage(next: number) {
    if (!scansCatalog) setPinnedEdition(edition);
    setPage(next);
  }

  function resetPage() {
    setPage(1);
    setPinnedEdition(undefined);
  }

  const allowedShas = new Set((reply?.sources ?? (reply ? [reply.source] : [])).map(s => s.sha256));
  const comparedRows = comparison.map(row => {
    if (row.record) return allowedShas.has(row.record.source_snapshot.sha256) ? catalogRow(row.record) : row;
    const current = row.registered && registeredById.get(row.registered.siteId);
    return current ? { ...row, ...current, registered: current } : row;
  });

  function toggleCompare(row: DiscoveryRow) {
    setComparison(current => current.some(item => item.id === row.id)
      ? current.filter(item => item.id !== row.id) : [...current, row]);
  }

  return <div className="atlas-discovery">
    <form aria-label="사업지 검색" className="atlas-discovery-form" onSubmit={event => {
      event.preventDefault(); resetPage(); setQuery({ ...draft });
    }}>
      <div className="atlas-search-line">
        <input type="search" aria-label="사업명 또는 지역" placeholder="사업명 또는 지역" value={draft.q ?? ''} maxLength={100}
          onChange={event => setDraft({ ...draft, q: event.target.value })} />
        <button type="submit" className="primary">검색</button>
      </div>
      <details className="atlas-search-filters">
        <summary>지역·유형·추진 단계</summary>
        <div className="atlas-filter-grid">{filters.map(([key, label]) => {
          const values = key === 'city' ? [...new Set(options?.cities.filter(city => !draft.province || city.province === draft.province)
            .map(city => city.name))] : options?.[{ province: 'provinces', type: 'types', stage: 'stages' }[key] as 'provinces' | 'types' | 'stages'] ?? [];
          return <label key={key}>{label}<select disabled={!options} value={draft[key] ?? ''} onChange={event => {
            const value = event.target.value;
            setDraft(current => key === 'province' ? { ...current, province: value, city: '' } : { ...current, [key]: value });
          }}><option value="">전체</option>{values.map(value => <option key={value}>{value}</option>)}</select></label>;
        })}</div>
        <button type="submit" className="secondary">조건 적용</button>
        <button type="button" className="cv-link-button" onClick={() => {
          setDraft({}); setQuery({}); setLocation(''); setReview(''); resetPage();
        }}>초기화</button>
      </details>
    </form>
    <div className="atlas-filter-grid">
      <label>지도 위치<select aria-label="지도 위치" value={location} onChange={event => { setLocation(event.target.value as Location | ''); resetPage(); }}>
        <option value="">전체</option>{Object.entries(mapLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>검토 연결<select aria-label="검토 연결" value={review} onChange={event => { setReview(event.target.value as ReviewEligibility | ''); resetPage(); }}>
        <option value="">전체</option>{Object.entries(reviewLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
    </div>
    {state === 'loading' && <p className="cv-small" role="status">사업 기록 조회 중</p>}
    {state === 'error' && <p className="cv-note-sand" role="status">사업지 카탈로그 조회 실패 · 확인된 등록·지도 기록만 표시합니다.{' '}
      <button type="button" className="cv-link-button" onClick={() => { cache.current.clear(); resetPage(); setRetry(value => value + 1); }}>다시 조회</button></p>}
    {reply?.state === 'stale' && <p className="cv-note-sand" role="status">과거 카탈로그 기록 · 현재 사업 상태는 별도 확인이 필요합니다.</p>}
    {comparison.length > 0 && <div className="atlas-compare-bar">
      <button type="button" className="secondary" aria-expanded={compareOpen} onClick={() => setCompareOpen(value => !value)}>사업지 비교 ({comparison.length})</button>
      <button type="button" className="cv-link-button" onClick={() => { setComparison([]); setCompareOpen(false); }}>비교 해제</button>
    </div>}
    {compareOpen && comparison.length > 0 && <div className="atlas-table-scroll">
      <table className="cv-catalog-table" aria-label="선택 사업지 비교">
        <thead><tr><th scope="col">항목</th>{comparedRows.map(row => <th scope="col" key={row.id}>{row.name}<br />
          <button type="button" className="cv-link-button" aria-label={row.name + ' 비교 제거'} onClick={() => toggleCompare(row)}>제거</button></th>)}</tr></thead>
        <tbody>{([
          ['지역', (row: DiscoveryRow) => row.region], ['사업 유형', (row: DiscoveryRow) => row.type], ['추진 단계', (row: DiscoveryRow) => row.stage],
          ['지도 위치', (row: DiscoveryRow) => row.marker ? locationLabels[row.marker.location.kind] : mapLabels[row.location]],
          ['검토 연결', (row: DiscoveryRow) => reviewLabels[row.eligibility]],
          ['자료 기준일', (row: DiscoveryRow) => row.record?.source_snapshot.reference_date ?? row.registered?.referenceDate],
        ] as const).map(([label, value]) => <tr key={label}><th scope="row">{label}</th>
          {comparedRows.map(row => <td key={row.id}>{value(row) || '미확인'}</td>)}</tr>)}</tbody>
      </table>
    </div>}
    {!rows.length && state === 'ready' && <p className="cv-small" role="status">현재 검색 조건에 표시할 사업지가 없습니다.</p>}
    {full ? <div className="atlas-table-scroll"><table className="cv-catalog-table" aria-label="사업지 카탈로그">
      <thead><tr><th scope="col">사업지</th><th scope="col">지역</th><th scope="col">사업 유형 · 추진 단계</th><th scope="col">지도 위치</th><th scope="col">검토 연결</th><th scope="col">비교</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.id} className={selected === row.id ? 'is-selected' : undefined}>
        <th scope="row"><button type="button" className="cv-link-button" onClick={event => onSelect(row, event.currentTarget)}>{row.name}</button></th>
        <td>{row.region || '미확인'}</td><td>{[row.type, row.stage].filter(Boolean).join(' · ') || '미확인'}</td>
        <td>{mapLabels[row.location]}</td><td>{reviewLabels[row.eligibility]}</td>
        <td><CompareChoice row={row} checked={comparison.some(item => item.id === row.id)} onChange={toggleCompare} /></td>
      </tr>)}</tbody>
    </table></div> : <ul className="atlas-results" aria-label="사업지 검색 결과">{rows.map(row => <li key={row.id}>
      <button type="button" className="atlas-result" aria-pressed={selected === row.id} onClick={event => onSelect(row, event.currentTarget)}>
        <strong>{row.name}</strong><span>{[row.region, row.type, row.stage].filter(Boolean).join(' · ') || '기본 정보 미확인'}</span>
        <span className="atlas-result-tags"><span className="cv-badge cv-b-neutral">{mapLabels[row.location]}</span>
          <span className="cv-badge cv-b-neutral">{reviewLabels[row.eligibility]}</span></span>
      </button>
      <CompareChoice row={row} checked={comparison.some(item => item.id === row.id)} onChange={toggleCompare} />
    </li>)}</ul>}
    {pageCount > 1 && <nav aria-label="사업지 카탈로그 페이지" className="cv-catalog-pages">
      <button type="button" className="secondary" disabled={page <= 1} onClick={() => goToPage(page - 1)}>이전</button>
      <span className="cv-small">{page} / {pageCount} 페이지</span>
      <button type="button" className="secondary" disabled={page >= pageCount} onClick={() => goToPage(page + 1)}>다음</button>
    </nav>}
  </div>;
}

function CompareChoice({ row, checked, onChange }: { row: DiscoveryRow; checked: boolean; onChange: (row: DiscoveryRow) => void }) {
  return <label className="atlas-compare-choice"><input type="checkbox" aria-label={row.name + ' 비교 선택'} checked={checked} onChange={() => onChange(row)} /> 비교</label>;
}
