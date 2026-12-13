import { observedStage, StageBadge, StagePosition } from './RedevelopmentStage';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { LatestRequest, type createApiClient } from '../../api';
import type { AtlasProject, AtlasProjects, CatalogQuery, CatalogRecord } from './catalog-contract';
import { locationLabels } from './catalog-contract';
import { displayLabel } from '../../shared/display-label';
import { classifyAtlasSearchQuery } from './parcel-data';
import { normalizeStageGroup, STAGE_GROUPS, stageGroupLabel, type StageGroupId } from './stage-normalization';
import { GeographicMarket } from '../market/GeographicMarket';
import type { AtlasViewport } from './AtlasMapCanvas';

type CatalogApi = Pick<ReturnType<typeof createApiClient>, 'catalog'>;
type Reply = Awaited<ReturnType<CatalogApi['catalog']>>;
type Location = 'located' | 'unlocated' | 'unknown';
export type ReviewEligibility = 'eligible' | 'catalog' | 'unavailable' | 'unknown';
type Facts = { name: string; region: string; province?: string; city?: string; type: string; stage: string };
export type RegisteredDiscovery = Facts & { siteId: string; eligibility: ReviewEligibility; referenceDate?: string };
export type DiscoveryRow = Facts & {
  id: string;
  record?: CatalogRecord;
  registered?: RegisteredDiscovery;
  marker?: AtlasProject;
  location: Location;
  eligibility: ReviewEligibility;
};

export type DiscoveryFilter = {
  q?: string;
  province?: string;
  city?: string;
  type?: string;
  stage?: string;
  stageGroups?: StageGroupId[];
  location?: Location;
  review?: ReviewEligibility;
  viewportOnly?: boolean;
};

const reviewLabels = { eligible: '검토 자료 연결', catalog: '카탈로그 기록으로 검토 가능', unavailable: '검토 입력 미연결', unknown: '검토 연결 미확인' };
const mapLabels = { located: '지도 위치 있음', unlocated: '확인 가능한 위치 없음', unknown: '지도 위치 미확인' };
const pageSize = 20;
export const MAX_CATALOG_ID_LIST = 100;
export const MAX_CATALOG_ID_CHARS = 9500;

export function boundIdList(ids: string[]): { value: string; overflow: boolean } {
  const unique = [...new Set(ids)].sort();
  if (unique.length > MAX_CATALOG_ID_LIST) return { value: '', overflow: true };
  const value = unique.join(',');
  if (value.length > MAX_CATALOG_ID_CHARS) return { value: '', overflow: true };
  return { value, overflow: false };
}

export function resolveCatalogLocation(
  record: Pick<CatalogRecord, 'location_state'>,
  hasMarker: boolean,
  usableLocation: boolean,
): Location {
  if (hasMarker) return 'located';
  return record.location_state ?? (usableLocation ? 'unlocated' : 'unknown');
}

export function catalogFacts(record: CatalogRecord): Facts {
  const raw = record.raw_fields;
  const province = raw['시도']?.trim() ?? '';
  const city = raw['시군구']?.trim() ?? '';
  return {
    name: raw['구역명칭']?.trim() || '이름 미제공',
    region: [province, city].filter(Boolean).join(' '),
    province,
    city,
    type: raw['사업유형']?.trim() ?? '',
    stage: raw['현 사업추진단계']?.trim() ?? '',
  };
}

export function matchesDiscoveryFilter(facts: Facts, filter: DiscoveryFilter): boolean {
  const text = filter.q?.trim().replace(/\s+/g, ' ').toLowerCase();
  if (text && ![facts.name, facts.region, facts.province, facts.city, facts.type].some(value => value?.toLowerCase().includes(text))) {
    return false;
  }
  const province = filter.province?.trim();
  if (province) {
    const matchedProvince = facts.province !== undefined
      ? facts.province.trim() === province
      : (facts.region ?? '').trim().split(/\s+/)[0] === province;
    if (!matchedProvince) return false;
  }
  const city = filter.city?.trim();
  if (city) {
    let matchedCity = false;
    if (facts.city !== undefined) {
      matchedCity = facts.city.trim() === city;
    } else {
      const tokens = (facts.region ?? '').trim().split(/\s+/);
      matchedCity = tokens.slice(1).join(' ') === city || (tokens.length === 1 && tokens[0] === city);
    }
    if (!matchedCity) return false;
  }
  if (filter.type && facts.type?.trim() !== filter.type.trim()) return false;
  if (filter.stage && facts.stage?.trim() !== filter.stage.trim()) return false;
  if (filter.stageGroups?.length && !filter.stageGroups.includes(normalizeStageGroup(facts.stage))) return false;
  return true;
}

export function inViewportBounds([lon, lat]: [number, number], viewport?: AtlasViewport | null): boolean {
  if (!viewport) return true;
  const [west, south, east, north] = viewport.bounds;
  return lon >= west && lon <= east && lat >= south && lat <= north;
}

// 식별 조회(bindings)가 비어도 같은 판본에서 서버가 검증한 지도 marker의 site_id↔catalog_id(일대일)는 같은 관계다.
// 조회에 있는 사업지·카탈로그 행과 겹치면 쓰지 않아 동일 사업지가 두 행으로 나오거나 비교가 갈리지 않게 한다(#328).
export function catalogSiteLinks(bindings: Record<string, string>, bindingCounts: Map<string, number>,
    bySite: Map<string, AtlasProject>, replyEditions: string[]) {
  return new Map<string, string>([
    ...Object.entries(bindings).filter(([, id]) =>
      bindingCounts.get(id) === 1 && replyEditions.some(ed => id.startsWith(ed + ':'))).map(([site, id]) => [id, site] as [string, string]),
    ...[...bySite].filter(([site, marker]) => !(site in bindings) && !bindingCounts.has(marker.record.catalog_id))
      .map(([site, marker]) => [marker.record.catalog_id, site] as [string, string]),
  ]);
}

export function discoveryConnections(bindings: Record<string, string>, registered: RegisteredDiscovery[], review?: ReviewEligibility) {
  const bindingCounts = new Map<string, number>();
  Object.values(bindings).forEach(id => bindingCounts.set(id, (bindingCounts.get(id) ?? 0) + 1));
  const registeredById = new Map(registered.map(site => [site.siteId, site]));
  const eligibleIds = boundIdList(review === 'eligible' || review === 'catalog'
    ? Object.entries(bindings)
      .filter(([siteId, id]) => bindingCounts.get(id) === 1 && registeredById.get(siteId)?.eligibility === 'eligible')
      .map(([, id]) => id)
    : []);
  return { bindingCounts, registeredById, eligibleIds, effectiveReview: eligibleIds.overflow ? undefined : review };
}

export function catalogDiscoveryStatus(
  catalogId: string, byCatalogSite: Map<string, string>, registeredById: Map<string, RegisteredDiscovery>,
) {
  const siteId = byCatalogSite.get(catalogId);
  const registered = siteId ? registeredById.get(siteId) : undefined;
  const eligibility: ReviewEligibility = registered?.eligibility === 'eligible' ? 'eligible' : 'catalog';
  return { registered, eligibility };
}

export function matchesDiscoveryStatus(
  row: Pick<DiscoveryRow, 'location' | 'eligibility'>, location?: Location, review?: ReviewEligibility,
) {
  return (!location || location === row.location) && (!review || review === row.eligibility);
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

export function NationwideCatalog({ api, active, projects, projectFailed, registered, bindings, selected, selectedLabel, mapViewport, filter, onFilterChange, onUnifiedSearch, searchAccessory, filterAccessory, onFilterOpen, marketApi, onSelect, onCatalogEdition }: {
  api: CatalogApi; active: boolean; projects?: AtlasProjects; projectFailed: boolean;
  registered: RegisteredDiscovery[]; bindings: Record<string, string>; selected?: string; selectedLabel?: string;
  mapViewport?: AtlasViewport | null;
  filter?: DiscoveryFilter;
  onFilterChange?: (next: DiscoveryFilter) => void;
  onUnifiedSearch?: (rawQuery: string) => void;
  searchAccessory?: ReactNode;
  filterAccessory?: ReactNode;
  onFilterOpen?: () => void;
  marketApi?: ReturnType<typeof createApiClient>;
  onSelect: (row: DiscoveryRow, opener: HTMLElement) => void;
  onCatalogEdition: (edition: string) => void;
}) {
  const cache = useRef(new Map<string, { first: Reply; rows: CatalogRecord[] }>());
  const lastEdition = useRef<string>(undefined);
  const [request] = useState(() => new LatestRequest());
  const [internalFilter, setInternalFilter] = useState<DiscoveryFilter>({});
  const query = filter ?? internalFilter;
  const setQuery = (next: DiscoveryFilter) => {
    if (onFilterChange) onFilterChange(next);
    else setInternalFilter(next);
  };
  const [searchText, setSearchText] = useState(query.q ?? '');
  const prevQueryQ = useRef(query.q);
  const [draft, setDraft] = useState<DiscoveryFilter>(query);
  const [filterOpen, setFilterOpen] = useState(false);
  const [popoverStyle, setPopoverStyle] = useState<{ top: number; left: number }>();
  const filterButtonRef = useRef<HTMLButtonElement>(null);
  const filterPopoverRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const [pagination, setPagination] = useState<{ page: number; pinnedEdition?: string }>({ page: 1 });
  const { page, pinnedEdition } = pagination;
  const setPage = (next: number) => setPagination(current => ({ ...current, page: next }));
  const [reply, setReply] = useState<Reply>();
  const [options, setOptions] = useState<Reply['filter_options']>();
  const [records, setRecords] = useState<CatalogRecord[]>();
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [retry, setRetry] = useState(0);
  const [comparison, setComparison] = useState<DiscoveryRow[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  useEffect(() => { if (comparison.length < 2) setCompareOpen(false); }, [comparison.length]);
  const [marketOpen, setMarketOpen] = useState(false);

  useEffect(() => {
    if (query.q !== prevQueryQ.current) {
      prevQueryQ.current = query.q;
      if (query.q !== undefined) {
        setSearchText(query.q);
      } else {
        const kind = classifyAtlasSearchQuery(searchText);
        if (kind !== 'pnu' && kind !== 'address') setSearchText('');
      }
    }
  }, [query.q, searchText]);

  useEffect(() => {
    if (!filterOpen) return;
    function onPointerDown(event: PointerEvent) {
      const target = event.target;
      if (target instanceof Node && !filterPopoverRef.current?.contains(target) && !filterButtonRef.current?.contains(target)) {
        setFilterOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return;
      setFilterOpen(false);
      filterButtonRef.current?.focus({ preventScroll: true });
    }
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [filterOpen]);

  useLayoutEffect(() => {
    if (!filterOpen) {
      setPopoverStyle(undefined);
      return;
    }
    function updatePopoverPosition() {
      const button = filterButtonRef.current;
      const popover = filterPopoverRef.current;
      if (!button || !popover || typeof button.getBoundingClientRect !== 'function' || typeof popover.getBoundingClientRect !== 'function') {
        return;
      }
      if (typeof window === 'undefined' || typeof window.innerWidth !== 'number' || typeof window.innerHeight !== 'number') {
        return;
      }
      const margin = 12;
      const gap = 8;
      const btnRect = button.getBoundingClientRect();
      const popRect = popover.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const popWidth = popRect.width || Math.min(460, vw - margin * 2);
      const popHeight = popRect.height || 0;
      const rightSpace = vw - margin - (btnRect.right + gap);

      let left: number;
      let top: number;
      if (rightSpace >= popWidth) {
        left = btnRect.right + gap;
        top = Math.max(margin, Math.min(btnRect.top, vh - popHeight - margin));
      } else {
        left = Math.max(margin, Math.min(btnRect.left, vw - popWidth - margin));
        const belowTop = btnRect.bottom + gap;
        const aboveTop = btnRect.top - gap - popHeight;
        if (belowTop + popHeight <= vh - margin || aboveTop < margin) {
          top = Math.max(margin, Math.min(belowTop, vh - popHeight - margin));
        } else {
          top = aboveTop;
        }
      }
      setPopoverStyle(current =>
        current && current.top === top && current.left === left ? current : { top, left },
      );
    }
    updatePopoverPosition();
    function onScroll(event: Event) {
      if (event.target === filterPopoverRef.current) return;
      updatePopoverPosition();
    }
    if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
      window.addEventListener('resize', updatePopoverPosition);
      window.addEventListener('scroll', onScroll, true);
      return () => {
        window.removeEventListener('resize', updatePopoverPosition);
        window.removeEventListener('scroll', onScroll, true);
      };
    }
  }, [filterOpen]);

  const { review, location } = query;
  const { bindingCounts, registeredById, eligibleIds, effectiveReview } = useMemo(
    () => discoveryConnections(bindings, registered, review), [bindings, registered, review],
  );
  const checkIds = boundIdList(Object.values(bindings).filter(id => bindingCounts.get(id) === 1));
  const checkIdsKey = checkIds.value;
  const eligibleIdsKey = eligibleIds.value;

  const viewportMode = !!query.viewportOnly;
  const requestedPage = viewportMode ? 1 : page;
  const requestedEdition = viewportMode ? undefined : pinnedEdition;
  const catalogQuery: CatalogQuery = useMemo(() => ({
    location_priority: viewportMode || query.location ? undefined : 1,
    q: query.q?.trim() || undefined,
    province: query.province || undefined,
    city: query.city || undefined,
    type: query.type || undefined,
    stage_groups: query.stageGroups?.length ? query.stageGroups.join(',') : undefined,
    location: viewportMode ? undefined : query.location,
    review: effectiveReview || undefined,
    eligible_ids: eligibleIdsKey || undefined,
  }), [effectiveReview, eligibleIdsKey, query.q, query.province, query.city, query.type, query.stageGroups, query.location, viewportMode]);

  useEffect(() => {
    if (!active) return;
    if (viewportMode && options) return;
    setState('loading');
    void request.run(async signal => {
      const cacheKey = JSON.stringify([catalogQuery, requestedEdition ?? '', requestedPage, checkIdsKey]);
      const cached = cache.current.get(cacheKey);
      if (cached) return cached;
      const first = await api.catalog({
        ...catalogQuery,
        edition: requestedEdition,
        page: requestedPage,
        page_size: pageSize,
        include_filters: 1,
        ...(checkIdsKey ? { check_ids: checkIdsKey } : {}),
      }, signal);
      const value = { first, rows: first.records };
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
  }, [active, api, catalogQuery, checkIdsKey, onCatalogEdition, options, requestedPage, requestedEdition, request, retry, viewportMode]);

  const edition = reply
    ? (reply.editions ?? [reply.source.edition_id ?? 'molit:15160169:' + reply.source.sha256]).join(',')
    : undefined;
  const { projects: byId, registered: bySite } = useMemo(() => projectIndex(projects, edition), [projects, edition]);
  const viewportReady = !!mapViewport && !projectFailed && !!projects?.catalog_edition &&
    projects.state !== 'unavailable' && (!edition || projects.catalog_edition === edition);
  const hasCompleteLocations = !projectFailed && projects?.state === 'ok' && !!edition && projects.catalog_edition === edition &&
    (!projects.coverage || projects.coverage.located_rows === projects.coverage.displayed_rows);
  const identityEdition = edition ?? projects?.catalog_edition;
  const byCatalogSite = useMemo(() =>
    catalogSiteLinks(bindings, bindingCounts, bySite, identityEdition?.split(',') ?? []),
  [bindings, bindingCounts, bySite, identityEdition]);
  const catalogRow = useCallback((record: CatalogRecord, marker = byId.get(record.catalog_id)): DiscoveryRow => ({
    ...catalogFacts(record), id: record.catalog_id, record, marker,
    ...catalogDiscoveryStatus(record.catalog_id, byCatalogSite, registeredById),
    location: resolveCatalogLocation(record, !!marker, hasCompleteLocations),
  }), [byId, byCatalogSite, registeredById, hasCompleteLocations]);
  const matchesLocal = (facts: Facts) => matchesDiscoveryFilter(facts, query);
  const matchesStatus = (row: DiscoveryRow) => matchesDiscoveryStatus(row, location, effectiveReview);

  const { q, province, city, type, stage, stageGroups } = query;
  const viewportFiltered = useMemo(() => {
    if (!viewportMode) return null;
    if (!viewportReady || !mapViewport) return [];
    const [west, south, east, north] = mapViewport.bounds;
    const lon = (west + east) / 2;
    const lat = (south + north) / 2;
    // Local equirectangular distance squared. The order is the same as distance.
    const longitudeScale = Math.cos(lat * Math.PI / 180);
    return [...byId.values()]
      .filter(marker => inViewportBounds(marker.position, mapViewport) &&
        matchesDiscoveryFilter(catalogFacts(marker.record), { q, province, city, type, stage, stageGroups }))
      .flatMap(marker => {
        const row = catalogRow(marker.record, marker);
        const [markerLon, markerLat] = marker.position;
        const distance = ((markerLon - lon) * longitudeScale) ** 2 + (markerLat - lat) ** 2;
        return matchesDiscoveryStatus(row, location, effectiveReview) ? [{ row, distance }] : [];
      })
      .sort((a, b) => a.distance - b.distance || (a.row.id < b.row.id ? -1 : Number(a.row.id > b.row.id)))
      .map(({ row }) => row);
  }, [viewportMode, viewportReady, mapViewport, byId, catalogRow, q, province, city, type, stage, stageGroups, location, effectiveReview]);

  const count = viewportFiltered ? viewportFiltered.length : (reply?.total ?? 0);
  const pageCount = viewportFiltered || state === 'ready' ? Math.ceil(count / pageSize) : 0;
  const effectivePage = pageCount > 0 ? Math.min(page, pageCount) : 1;
  useEffect(() => {
    if (viewportFiltered && page !== effectivePage) {
      setPage(effectivePage);
    }
  }, [viewportFiltered, page, effectivePage]);

  const catalogRows = viewportFiltered
    ? viewportFiltered.slice((effectivePage - 1) * pageSize, effectivePage * pageSize)
    : state === 'ready' ? (records ?? []).map(record => catalogRow(record))
    : state === 'error' ? [...byId.values()].map(marker => catalogRow(marker.record, marker)).filter(row => matchesLocal(row) && matchesStatus(row)) : [];

  const catalogSiteIds = new Set(catalogRows.flatMap(row => row.registered ? [row.registered.siteId] : []));
  const matchedCheckIds = new Set(reply?.matched_check_ids ?? []);
  const membershipIncomplete = checkIds.overflow;
  const registeredRows = viewportFiltered ? [] : registered.filter(site => {
    const binding = bindings[site.siteId];
    const includedInCatalog = state === 'ready' && !membershipIncomplete && !!binding && matchedCheckIds.has(binding);
    return !includedInCatalog && !catalogSiteIds.has(site.siteId) && matchesLocal(site);
  })
    .map<DiscoveryRow>(site => {
      const marker = bySite.get(site.siteId);
      return marker ? catalogRow(marker.record) : { ...site, registered: site, id: site.siteId, location: 'unknown' };
    }).filter(matchesStatus);
  const rows = [...(effectivePage === 1 ? registeredRows : []), ...catalogRows];

  useEffect(() => {
    if (!selected || !listRef.current) return;
    const match = listRef.current.querySelector<HTMLElement>(`[data-project-id="${CSS.escape(selected)}"]`);
    match?.scrollIntoView({ block: 'nearest' });
  }, [selected, rows.length, effectivePage]);

  function changeScope(viewportOnly: boolean) {
    if (viewportMode === viewportOnly) return;
    resetPage();
    setQuery({ ...query, viewportOnly: viewportOnly || undefined });
  }

  function goToPage(next: number) {
    setPagination({ page: next, pinnedEdition: edition });
  }

  function resetPage() {
    setPagination({ page: 1, pinnedEdition: undefined });
  }

  const allowedShas = new Set((reply?.sources ?? (reply ? [reply.source] : [])).map(s => s.sha256));
  const comparedRows = comparison.map(row => {
    if (row.record) return allowedShas.has(row.record.source_snapshot.sha256) ? catalogRow(row.record) : row;
    const current = row.registered && registeredById.get(row.registered.siteId);
    return current ? { ...row, ...current, registered: current } : row;
  });

  // 같은 등록 사업지는 식별 관계가 확인되기 전(siteId)과 후(catalog_id)의 행 id가 달라도 한 항목으로 본다.
  const sameCompared = (a: DiscoveryRow, b: DiscoveryRow) =>
    a.id === b.id || (!!a.registered && !!b.registered && a.registered.siteId === b.registered.siteId);

  function toggleCompare(row: DiscoveryRow) {
    setComparison(current => current.some(item => sameCompared(item, row))
      ? current.filter(item => !sameCompared(item, row)) : [...current, row]);
  }

  const stageChoices = options?.stage_groups?.length
    ? options.stage_groups
    : STAGE_GROUPS.map(g => ({ id: g.id, label: g.label }));

  const activeFilterCount =
    Number(!!query.province) +
    Number(!!query.city) +
    Number(!!query.type) +
    (query.stageGroups?.length ?? 0) +
    Number(!!query.location) + Number(!!query.review);

  function applyDraftFilters() {
    resetPage();
    const trimmed = searchText.trim();
    const nextQ = onUnifiedSearch && classifyAtlasSearchQuery(trimmed) !== 'project_or_region'
      ? undefined
      : trimmed || undefined;
    setQuery({ ...draft, q: nextQ });
    setFilterOpen(false);
  }

  function clearAllFilters() {
    resetPage();
    setSearchText('');
    const scope = { viewportOnly: query.viewportOnly };
    setDraft(scope);
    setQuery(scope);
    onUnifiedSearch?.('');
    setFilterOpen(false);
  }

  const cityChoices = [...new Set(options?.cities
    .filter(city => !draft.province || city.province === draft.province)
    .map(city => city.name) ?? [])];

  const resultCount = !viewportMode && state === 'error' ? rows.length : count;
  const selectedInVisibleRows = !selected || rows.some(r => r.id === selected);

  return <div className="atlas-discovery">
    <form aria-label="사업지·주소·PNU 통합 검색" className="atlas-discovery-form" onSubmit={event => {
      event.preventDefault();
      resetPage();
      if (onUnifiedSearch) {
        onUnifiedSearch(searchText);
      } else {
        setQuery({ ...query, q: searchText });
      }
    }}>
      <div className="atlas-search-line">
        <input type="search" aria-label="사업명, 지역, 주소 또는 PNU 검색"
          placeholder="사업명·주소"
          value={searchText} maxLength={120}
          onChange={event => setSearchText(event.target.value)} />
        <button type="submit" className="primary">검색</button>
      </div>
    </form>
    {searchAccessory}
    <div className="atlas-filter-bar">
      <div className="atlas-filter-trigger-wrap atlas-filter-actions">
        <button ref={filterButtonRef} type="button" className="secondary atlas-filter-trigger"
          aria-expanded={filterOpen} aria-controls="atlas-filter-popover"
          onClick={() => { if (!filterOpen) onFilterOpen?.(); setDraft(query); setFilterOpen(open => !open); }}>
          필터{activeFilterCount > 0 ? ` (${activeFilterCount})` : ''}
        </button>
        {filterOpen && <div id="atlas-filter-popover" ref={filterPopoverRef} className="atlas-filter-popover"
          style={popoverStyle ? { top: `${popoverStyle.top}px`, left: `${popoverStyle.left}px` } : undefined}
          role="region" aria-label="상세 필터">
          <div className="atlas-filter-popover-grid">
            <label>시·도
              <select disabled={!options} value={draft.province ?? ''} onChange={event => {
                const province = event.target.value;
                setDraft(current => ({ ...current, province: province || undefined, city: undefined }));
              }}>
                <option value="">전체</option>
                {(options?.provinces ?? []).map(value => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label>시·군·구
              <select disabled={!options} value={draft.city ?? ''} onChange={event => {
                const city = event.target.value;
                setDraft(current => ({ ...current, city: city || undefined }));
              }}>
                <option value="">전체</option>
                {cityChoices.map(value => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label className="atlas-filter-span">사업 유형
              <select disabled={!options} value={draft.type ?? ''} onChange={event => {
                const type = event.target.value;
                setDraft(current => ({ ...current, type: type || undefined }));
              }}>
                <option value="">전체</option>
                {(options?.types ?? []).map(value => <option key={value} value={value}>{displayLabel(value) ?? value}</option>)}
              </select>
            </label>
          </div>
          <fieldset className="atlas-stage-fieldset">
            <legend>추진 단계 (복수 선택)</legend>
            <div className="atlas-stage-grid">
              {stageChoices.map(stage => {
                const checked = draft.stageGroups?.includes(stage.id as StageGroupId) ?? false;
                return <label key={stage.id} className="atlas-stage-option">
                  <input type="checkbox" checked={checked} onChange={event => {
                    const isChecked = event.currentTarget.checked;
                    setDraft(current => {
                      const prev = current.stageGroups ?? [];
                      const next = isChecked
                        ? [...prev, stage.id as StageGroupId]
                        : prev.filter(id => id !== stage.id);
                      return { ...current, stageGroups: next.length ? next : undefined };
                    });
                  }} />
                  <span>{stage.label}</span>
                </label>;
              })}
            </div>
          </fieldset>
          <div className="atlas-filter-popover-grid">
            <label>지도 위치
              <select value={draft.location ?? ''} onChange={event => {
                const location = event.currentTarget.value as Location | '';
                setDraft(current => ({ ...current, location: location || undefined }));
              }}>
                <option value="">전체</option>
                {Object.entries(mapLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label>검토 연결
              <select value={draft.review ?? ''} onChange={event => {
                const review = event.currentTarget.value as ReviewEligibility | '';
                setDraft(current => ({ ...current, review: review || undefined }));
              }}>
                <option value="">전체</option>
                {Object.entries(reviewLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
          </div>
          <div className="atlas-filter-popover-actions">
            <button type="button" className="cv-link-button" onClick={clearAllFilters}>초기화</button>
            <button type="button" className="primary" onClick={applyDraftFilters}>조건 적용</button>
          </div>
        </div>}
        {filterAccessory}
      </div>
      <div className="atlas-segment" role="group" aria-label="탐색 범위">
        <button type="button" aria-pressed={!viewportMode} onClick={() => changeScope(false)}>전국</button>
        <button type="button" aria-pressed={viewportMode} onClick={() => changeScope(true)}>지도 범위</button>
      </div>
      <span className="cv-small atlas-result-count">
        {state === 'loading' && !viewportFiltered ? '조회 중' : `${resultCount.toLocaleString('ko-KR')}건`}
      </span>
    </div>
    {activeFilterCount > 0 && <div className="atlas-active-chips" aria-label="적용된 필터">
      {query.province && <button type="button" className="atlas-chip" onClick={() => {
        resetPage(); setQuery({ ...query, province: undefined, city: undefined });
      }}>{query.province} ×</button>}
      {query.city && <button type="button" className="atlas-chip" onClick={() => {
        resetPage(); setQuery({ ...query, city: undefined });
      }}>{query.city} ×</button>}
      {query.type && <button type="button" className="atlas-chip" onClick={() => {
        resetPage(); setQuery({ ...query, type: undefined });
      }}>{displayLabel(query.type) ?? query.type} ×</button>}
      {(query.stageGroups ?? []).map(groupId => <button key={groupId} type="button" className="atlas-chip" onClick={() => {
        resetPage();
        const next = (query.stageGroups ?? []).filter(id => id !== groupId);
        setQuery({ ...query, stageGroups: next.length ? next : undefined });
      }}>{stageGroupLabel(groupId)} ×</button>)}
      {query.location && <button type="button" className="atlas-chip" onClick={() => {
        resetPage(); setQuery({ ...query, location: undefined });
      }}>{mapLabels[query.location]} ×</button>}
      {query.review && <button type="button" className="atlas-chip" onClick={() => {
        resetPage(); setQuery({ ...query, review: undefined });
      }}>{reviewLabels[query.review]} ×</button>}
      <button type="button" className="cv-link-button" onClick={clearAllFilters}>전체 해제</button>
    </div>}
    <div className="atlas-results-scroll">
      {state === 'error' && !viewportFiltered && <p className="cv-note-sand" role="status">사업지 카탈로그를 불러오지 못했습니다. 등록 후보와 현재 확인 가능한 지도 사업지를 표시합니다.{' '}
        <button type="button" className="cv-link-button" onClick={() => { cache.current.clear(); resetPage(); setRetry(value => value + 1); }}>다시 조회</button></p>}
      {reply?.state === 'stale' && <p className="cv-note-sand" role="status">기준일이 지난 카탈로그 기록입니다 · 최신 사업 상태는 별도 확인이 필요합니다.</p>}
      {membershipIncomplete && <p className="cv-small" role="status">등록 사업지 수가 조회 한도({MAX_CATALOG_ID_LIST}건)를 초과하여 일부 등록·카탈로그 중복 여부를 완전히 판별하지 못했습니다.</p>}
      {eligibleIds.overflow && <p className="cv-note-sand" role="status">검토 자료 연결 사업지가 조회 한도({MAX_CATALOG_ID_LIST}건)를 초과하여 검토 연결 필터를 적용하지 못했습니다.</p>}
      {comparison.length > 0 && <div className="atlas-compare-bar">
        <span className="atlas-compare-count">{comparison.length}개 선택</span>
        <button type="button" className="cv-link-button atlas-compare-clear" aria-label="선택 전체 해제" title="선택 전체 해제" onClick={() => { setComparison([]); setCompareOpen(false); }}>×</button>
        <button type="button" className="secondary atlas-compare-action" disabled={comparison.length < 2} aria-expanded={compareOpen && comparison.length >= 2} onClick={() => setCompareOpen(value => !value)}>{compareOpen && comparison.length >= 2 ? '비교 닫기' : '비교하기'}</button>
      </div>}
      {compareOpen && comparison.length >= 2 && <div className="atlas-table-scroll">
        <table className="cv-catalog-table" aria-label="선택 사업지 비교">
          <thead><tr><th scope="col">항목</th>{comparedRows.map(row => <th scope="col" key={row.id}>{row.name}<br />
            <button type="button" className="cv-link-button" aria-label={row.name + ' 비교 제거'} onClick={() => toggleCompare(row)}>제거</button></th>)}</tr></thead>
          <tbody>{([
            ['지역', (row: DiscoveryRow) => row.region],
            ['사업 유형', (row: DiscoveryRow) => displayLabel(row.type)],
            ['추진 단계', (row: DiscoveryRow) => displayLabel(row.stage)],
            ['세대수', (row: DiscoveryRow) => row.record?.households === 0 ? '원천 0 · 의미 미확인' : row.record?.households != null ? `${row.record.households.toLocaleString('ko-KR')}세대` : undefined],
            ['지도 위치', (row: DiscoveryRow) => row.marker ? locationLabels[row.marker.location.kind] : mapLabels[row.location]],
            ['검토 연결', (row: DiscoveryRow) => reviewLabels[row.eligibility]],
            ['자료 기준일', (row: DiscoveryRow) => row.record?.source_snapshot.reference_date ?? row.registered?.referenceDate],
          ] as const).map(([label, value]) => <tr key={label}><th scope="row">{label}</th>
            {comparedRows.map(row => <td key={row.id}>{value(row) || '미확인'}</td>)}</tr>)}</tbody>
        </table>
      </div>}
      {compareOpen && comparedRows.length >= 2 && marketApi && <>
        <button type="button" className="secondary" aria-expanded={marketOpen}
          onClick={() => setMarketOpen(open => !open)}>시장 분석</button>
        {marketOpen && <section className="p32-market-inline" aria-label="비교 사업지 시장 분석">
          <GeographicMarket api={marketApi} session={null} lockLocation adoptionBlocked
            onBusy={() => {}} onAdopted={() => {}} onAdoptionError={() => {}}
            comparisonTargets={comparedRows.map(row => ({
              id: row.id,
              location: {
                label: row.name,
                region: [row.province, row.city].filter(Boolean).join(' ') || undefined,
                point: row.marker?.position,
                pnus: row.marker ? [row.marker.location.pnu] : undefined,
              },
            }))}
          />
        </section>}
      </>}
      {!selectedInVisibleRows && selectedLabel && <p className="atlas-pinned-selection" role="status">
        선택 사업지: <strong>{selectedLabel}</strong>
      </p>}
      {!rows.length && (state === 'ready' || !!viewportFiltered) && <p className="cv-small" role="status">
        {viewportMode && !viewportReady ? '현재 지도 범위의 사업지 정보를 사용할 수 없습니다.'
          : viewportMode ? '현재 지도 범위 내 조건에 맞는 사업지가 없습니다.' : '현재 검색 조건에 표시할 사업지가 없습니다.'}
      </p>}
      <ul ref={listRef} className="atlas-results" aria-label="사업지 검색 결과">{rows.map(row => {
        const isSelected = selected === row.id;
        const isCompared = comparison.some(item => sameCompared(item, row));
        const stage = observedStage(row.stage);
        return <li key={row.id} data-project-id={row.id} data-selected={isSelected || undefined} data-compared={isCompared || undefined}>
          <button type="button" className="atlas-result" aria-pressed={isSelected} onClick={event => onSelect(row, event.currentTarget)}>
            <strong>{row.name}</strong>
            <span>{[row.region, displayLabel(row.type),
              row.location === 'unlocated' ? '지도 위치 없음' : row.location === 'unknown' ? '지도 위치 미확인' : undefined,
            ].filter(Boolean).join(' · ')}</span>
            <StagePosition raw={row.stage} stage={stage} />
          </button>
          <span className="atlas-result-controls">
            {stage && <StageBadge stage={stage} />}
            <CompareChoice row={row} checked={isCompared} onChange={toggleCompare} />
          </span>
        </li>;
      })}</ul>
    </div>
    {pageCount > 1 && <nav aria-label="사업지 카탈로그 페이지" className="cv-catalog-pages">
      <button type="button" className="secondary" disabled={effectivePage <= 1} onClick={() => goToPage(effectivePage - 1)}>이전</button>
      <span className="cv-small">{effectivePage} / {pageCount} 페이지</span>
      <button type="button" className="secondary" disabled={effectivePage >= pageCount} onClick={() => goToPage(effectivePage + 1)}>다음</button>
    </nav>}
  </div>;
}

function CompareChoice({ row, checked, onChange }: { row: DiscoveryRow; checked: boolean; onChange: (row: DiscoveryRow) => void }) {
  return <label className="atlas-compare-choice"><input type="checkbox" aria-label={row.name + ' 비교 선택'} checked={checked} onChange={() => onChange(row)} /></label>;
}
