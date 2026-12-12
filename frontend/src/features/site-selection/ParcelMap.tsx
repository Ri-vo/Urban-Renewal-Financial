import { createPortal } from 'react-dom';
import type { MarketLocation } from '../market/geographic-contract';
import { SpatialAnalysisPanel } from '../spatial-studio/SpatialAnalysisPanel';
import { AtlasMapCanvas, type AtlasViewport } from './AtlasMapCanvas';
import { changedSelections, mergeParcels, officialParcelIds, recordSelectionConflicts, selectedMapArea, useSelectedParcelIds, ViewportRequests, viewportOverlaps, viewportStatus } from './atlas-viewport';
import { viewportContains } from './atlas-spatial-cache';
import { ParcelDetailRequests } from './parcel-details-requests';
import { drawableParcels, parcelBounds } from './atlas-map-geometry';
import { useAtlasLayers, useAtlasReferenceTiles } from './atlas-layers';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { LatestRequest } from '../../api';
import { isExactAddress, loadCandidateParcels, parcelFailure, resolvePnu, searchParcels, type AddressCandidate, type AddressPagination, type ParcelDetails, type ParcelFeature } from './parcel-data';
import { StateBlock, type StateTone } from '../../shared/ui/StateBlock';
import type { AtlasProject, AtlasProjects } from './catalog-contract';
import type { Bounds } from './parcel-projection';


// Initial discovery and default reset: approximately 500 m around the original Yongsan center.
// The peninsula extent in AtlasMapCanvas only controls the minimum zoom.
const defaultFocus: Bounds = [126.972, 37.53275, 126.978, 37.53725];

const format = (value: number | null | undefined) => value == null ? '미확인' : value.toLocaleString('ko-KR');

export function ParcelMap({ active, sourceVersion, siteIds, onSite, onProject, projectReply, projectFocus, projectFocusRequest, selectedProjectId, filterFocus, externalSearch, clearAddressTrigger, hideAddressForm = false, onViewportSettle, onGeographicMarket, busy, anchorSiteId, referenceSiteId, addressSlot, parcelSlot, onSelection, onParcelCount, onParcelInspect, panelPadding }: {
  active: boolean; sourceVersion: string; siteIds: readonly string[]; onSite: (id: string) => void; busy: boolean;
  anchorSiteId?: string; referenceSiteId?: string; addressSlot?: HTMLElement | null; parcelSlot?: HTMLElement | null;
  onParcelCount?: (count: number) => void; onParcelInspect?: () => void; onProjectRetry?: () => void;
  onSelection?: (selection: string) => void;
  onGeographicMarket?: (opener: HTMLElement, location: MarketLocation) => void;
  onProject?: (project: AtlasProject) => void;
  projectReply?: AtlasProjects; projectFailed: boolean; projectFocus?: AtlasProject; projectFocusRequest?: number;
  selectedProjectId?: string;
  panelPadding?: { left: number; right: number };
  filterFocus?: Bounds | null;
  externalSearch?: { id: number; query: string } | null;
  clearAddressTrigger?: number;
  hideAddressForm?: boolean;
  onViewportSettle?: (viewport: AtlasViewport) => void;
}) {
  const [displayed, setDisplayed] = useState<{
    viewport: AtlasViewport; features: ParcelFeature[]; full: boolean;
  } | null>(null);
  const [viewportConfirmed, setViewportConfirmed] = useState(false);
  const [viewportMessage, setViewportMessage] = useState('');
  const viewportRequest = useRef(new ViewportRequests());
  const lastViewport = useRef<AtlasViewport | null>(null);
  const [layerViewport, setLayerViewport] = useState<AtlasViewport | null>(null);
  const projectsEnabled = !!onProject;
  const detailRequests = useRef(new ParcelDetailRequests());
  const detailControllers = useRef(new Map<string, AbortController>());
  const [candidateRequest] = useState(() => new LatestRequest());
  const [referenceParcels, setReferenceParcels] = useState<ParcelFeature[]>([]);
  const [searchParcelsAt, setSearchParcelsAt] = useState<ParcelFeature[]>([]);
  const [selected, setSelected] = useState<Record<string, ParcelFeature>>({});
  const [details, setDetails] = useState<Record<string, ParcelDetails>>({});
  const [stale, setStale] = useState<Set<string>>(new Set());
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const staleRef = useRef(stale);
  staleRef.current = stale;
  const [query, setQuery] = useState('');
  const [mapFull, setMapFull] = useState(false);
  const [layersOpen, setLayersOpen] = useState(false);
  const layerPanel = useRef<HTMLDivElement>(null);
  const layerTrigger = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (!active || mapFull) setLayersOpen(false); }, [active, mapFull]);
  useEffect(() => {
    if (!layersOpen) return;
    function closeOutside(event: PointerEvent) {
      const target = event.target;
      if (target instanceof Node && !layerPanel.current?.contains(target) && !layerTrigger.current?.contains(target)) {
        setLayersOpen(false);
      }
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return;
      setLayersOpen(false);
      layerTrigger.current?.focus({ preventScroll: true });
    }
    document.addEventListener('pointerdown', closeOutside);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('pointerdown', closeOutside);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [layersOpen]);
  const dialog = useRef<HTMLDialogElement>(null);
  const expandButton = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const wasExpanded = useRef(false);
  useEffect(() => { if (!active) setMapFull(false); }, [active]);
  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (mapFull && active) {
      if (!element.open) {
        element.showModal();
        wasExpanded.current = true;
        closeButton.current?.focus({ preventScroll: true });
      }
    } else {
      if (element.open) element.close();
      if (wasExpanded.current && active) expandButton.current?.focus({ preventScroll: true });
      wasExpanded.current = false;
    }
  }, [active, mapFull]);
  useEffect(() => { setQuery(''); }, [anchorSiteId, referenceSiteId]);
  const [candidates, setCandidates] = useState<AddressCandidate[]>([]);
  const [pagination, setPagination] = useState<AddressPagination>();
  const [searching, setSearching] = useState(false);
  const [message, setMessage] = useState('');
  const [revision, setRevision] = useState(0);
  const [request] = useState(() => new LatestRequest());
  const merged = useMemo(() => mergeParcels(displayed?.features ?? [], Object.values(selected), searchParcelsAt, referenceParcels),
    [displayed?.features, selected, searchParcelsAt, referenceParcels]);
  const parcels = useMemo(() => drawableParcels(merged.features), [merged]);
  const loadedBounds = viewportConfirmed && displayed?.full && layerViewport && viewportContains(displayed.viewport, layerViewport) ? displayed.viewport.bounds : null;
  const referenceIds = useMemo(() => new Set(referenceParcels.filter(feature => {
    return !merged.conflicts.has(feature.properties.pnu);
  }).map(feature => feature.properties.pnu)), [referenceParcels, merged]);
  const officialIds = useMemo(() => officialParcelIds(referenceParcels, referenceSiteId ?? anchorSiteId, sourceVersion, referenceIds),
    [referenceParcels, sourceVersion, referenceSiteId, anchorSiteId, referenceIds]);
  const candidateBounds = useMemo(() => parcelBounds(drawableParcels(referenceParcels)), [referenceParcels]);
  const searchIds = useMemo(() => new Set(searchParcelsAt.map(feature => feature.properties.pnu)), [searchParcelsAt]);
  const searchBounds = useMemo(() => parcelBounds(drawableParcels(searchParcelsAt)), [searchParcelsAt]);
  const projectBounds = useMemo<Bounds | null>(() => {
    if (!projectFocus) return null;
    const [lon, lat] = projectFocus.position;
    return [lon - .0015, lat - .0012, lon + .0015, lat + .0012];
  }, [projectFocus]);
  const focus = searchBounds ?? projectBounds ?? candidateBounds ?? filterFocus ?? (active ? defaultFocus : null);
  useEffect(() => {
    if (projectFocus) setSearchParcelsAt([]);
  }, [projectFocus, projectFocusRequest]);
  const referenceTiles = useAtlasReferenceTiles(active);
  const visibleByPnu = useMemo(() => new Map(parcels.map(parcel => [parcel.properties.pnu, parcel])), [parcels]);
  const selectedIds = useSelectedParcelIds(selected, merged, stale);
  const layers = useAtlasLayers(
    active,
    layerViewport,
    referenceSiteId ?? anchorSiteId,
    sourceVersion,
    projectsEnabled,
    {
      hasProjects: !!projectReply?.projects.length,
      hasOfficial: officialIds.size > 0,
      hasReference: referenceIds.size > 0,
      hasSearch: searchIds.size > 0,
      hasSelected: selectedIds.size > 0,
    },
    projectReply?.projects.find(project => project.record.catalog_id === selectedProjectId)?.position,
  );
  const selectionKey = [...selectedIds].sort().join(',');
  const omitted = merged.features.length - parcels.length;
  const staleSelected = Object.keys(selected).filter(pnu => stale.has(pnu) || merged.conflicts.has(pnu));
  const analysisSelection = staleSelected.length ? '' : selectionKey;
  useEffect(() => { onSelection?.(analysisSelection); }, [analysisSelection, onSelection]);
  useEffect(() => () => onSelection?.(''), [onSelection]);
  const retained = !!displayed?.features.length && (!viewportConfirmed || !layerViewport || !viewportContains(displayed.viewport, layerViewport));
  const status = [viewportMessage, retained ? '이전 범위 필지 표시 중' : '', staleSelected.length ? `선택 필지 정보 변경 ${staleSelected.length}건 · 다시 선택 필요` : '', merged.conflicts.size ? `필지 판본 불일치 ${merged.conflicts.size}건 제외` : '', omitted ? `잘못된 도형 ${omitted}건 제외` : ''].filter(Boolean).join(' · ');
  const chosen = Object.values(selected).map(feature => {
    const { pnu, address, source_edition, reference_date } = feature.properties;
    const editionValid = !stale.has(pnu) && !merged.conflicts.has(pnu);
    const detail = editionValid && details[pnu]?.source_edition === source_edition ? details[pnu] : undefined;
    const membership = detail?.membership;
    const related = membership?.mode === 'recorded' && (membership.state === 'available' || membership.state === 'incomplete')
      ? membership.relationships.filter(row => row.pnu === pnu && row.source_version === sourceVersion &&
        row.pnu_identity.status === 'success' && row.official_membership.status === 'success' && siteIds.includes(row.site_id))
      : [];
    const relation = related.length === 1 ? related[0] : undefined;
    const overlap = membership?.mode === 'recorded' && membership.relationships.some(row =>
      row.pnu === pnu && row.site_id === (referenceSiteId ?? anchorSiteId) && row.reference_overlap?.status === 'success');
    return { id: pnu, pnu, addr: address ?? pnu, mapArea: editionValid ? selectedMapArea(feature, stale) ?? detail?.map_area_m2 : null, officialArea: detail?.official_area?.value_m2 ?? null,
      zone: [detail?.designations.groups.zone.items.map(item => item.name).filter(Boolean).join(' · ') || '미확인',
        detail?.planning.some(layer => layer.partial_reasons.includes('unresolved_geometry')) ? '지구단위계획 범위 일부 불완전 가능' : '',
        detail?.planning.some(layer => layer.matches.some(match => match.geometry_quality === 'repaired_reference')) ? '일부 참고 도형 보정됨' : '',
        detail?.designations.limitation].filter(Boolean).join(' · '),
      source: detail?.official_area?.source ?? '지적 자료',
      cross: overlap ? '참고 경계 교차 기록 · 공식 소속 별도 확인' : '미확인',
      version: detail?.reference_date ?? reference_date ?? '기준일 미제공',
      notice: detail?.notices.map(notice => notice.label).join(' · ') || '미확인',
      site: relation?.site_name ?? null, siteId: relation?.site_id, warn: !relation || !editionValid, stale: !editionValid };
  });
  useEffect(() => { onParcelCount?.(chosen.length); }, [chosen.length, onParcelCount]);
  const area = chosen.length && chosen.every(parcel => parcel.mapArea != null)
    ? chosen.reduce((sum, parcel) => sum + (parcel.mapArea ?? 0), 0) : null;
  const unmapped = chosen.filter(parcel => !parcel.site).length;
  // 지도 영역이 비었을 때 이유를 조회 중 · 0건 · 미지원 · 실패로 나눠 보여준다
  const emptyTone: StateTone = omitted ? 'error' : /조회 중/.test(message) ? 'loading'
    : /미설정|연결되지 않아|사용 불가|사용할 수 없|인증 실패|지원 범위 밖/.test(message) ? 'unsupported'
    : /실패|제한|초과/.test(message) ? 'error' : 'empty';
  const emptyTitle = { loading: '필지를 불러오는 중입니다', empty: '표시할 필지가 없습니다', unsupported: '지도에서 필지를 확인할 수 없습니다', error: '필지를 불러오지 못했습니다' }[emptyTone];
  const summaryItems: [string, string][] = [['선택 필지', `${chosen.length}필지`], ['지도 산출 면적 합계', area === null ? '–' : `${format(area)} m²`]];

  useEffect(() => {
    if (!active) return;
    setCandidates([]);
    setPagination(undefined);
    setReferenceParcels([]);
    setSearchParcelsAt([]);
    setSelected({});
    setDetails({});
    for (const controller of detailControllers.current.values()) controller.abort();
    detailControllers.current.clear();
    detailRequests.current.clear();
    setStale(new Set());
    setDisplayed(null);
    setViewportConfirmed(false);
    setViewportMessage('');
    viewportRequest.current.invalidate();
    lastViewport.current = null;
    setLayerViewport(null);
    request.invalidate();
    setSearching(false);
    setMessage(referenceSiteId || anchorSiteId ? '후보 참고 필지 조회 중' : '');
    const site = referenceSiteId ?? anchorSiteId;
    if (!site) {
      if (!hideAddressForm) setMessage('주소 또는 PNU로 위치를 검색하세요');
      return;
    }
    void candidateRequest.run(async signal => {
      const anchors = await loadCandidateParcels(site, signal);
      return { anchors };
    }, reply => {
      if ('error' in reply) {
        setMessage(parcelFailure(reply.error));
        return;
      }
      setReferenceParcels(reply.value.anchors);
      setMessage(reply.value.anchors.length ? '후보 참고 필지 · 공식 소속 별도 확인' : '표시할 후보 참고 필지가 없습니다');
    });
    return () => {
      candidateRequest.invalidate();
      request.invalidate();
      viewportRequest.current.invalidate();
    };
  }, [active, anchorSiteId, referenceSiteId, sourceVersion, request, candidateRequest, revision]);

  useEffect(() => {
    const conflicts = new Set([...merged.conflicts, ...changedSelections(selectedRef.current, merged.features)]);
    if (!conflicts.size) return;
    for (const id of conflicts) {
      if (!selectedRef.current[id]) continue;
      detailRequests.current.invalidate(id);
      detailControllers.current.get(id)?.abort();
      detailControllers.current.delete(id);
    }
    const selectedSnapshot = selectedRef.current;
    setStale(previous => {
      const next = recordSelectionConflicts(previous, selectedSnapshot, merged.features, merged.conflicts);
      return next.size === previous.size && [...next].every(id => previous.has(id)) ? previous : next;
    });
  }, [merged]);

  const onViewportChange = useCallback((view: AtlasViewport) => {
    const previous = lastViewport.current;
    const requested = previous && previous.zoom === view.zoom &&
      previous.bounds.every((value, index) => value === view.bounds[index]) ? previous : view;
    lastViewport.current = requested;
    setLayerViewport(requested);
    onViewportSettle?.(requested);
    if (view.zoom < 14 || !layers.showParcels) {
      viewportRequest.current.invalidate();
      setDisplayed(null);
      setViewportMessage('');
      return;
    }
    void viewportRequest.current.request(requested, (reply, acquired) => {
      const incoming = reply && (reply.state === 'ok' || reply.state === 'partial') ? reply.features : [];
      const selectedSnapshot = selectedRef.current;
      const invalid = [...new Set([...changedSelections(selectedSnapshot, incoming), ...(reply?.conflicting_pnus ?? [])])];
      if (invalid.length) {
        setStale(previous => recordSelectionConflicts(previous, selectedSnapshot, incoming, new Set(invalid)));
        for (const id of invalid) {
          detailRequests.current.invalidate(id);
          detailControllers.current.get(id)?.abort();
          detailControllers.current.delete(id);
        }
      }
      const usable = reply?.state === 'ok' || reply?.state === 'partial';
      setViewportConfirmed(usable);
      if (usable) {
        setDisplayed({ viewport: acquired ?? requested, features: incoming, full: reply.state === 'ok' && reply.coverage === 'full' });
      } else if (reply?.state === 'zoom_in_required') {
        setDisplayed(null);
      }
      setViewportMessage(viewportStatus(reply));
    }, () => {
      setDisplayed(previous =>
        previous &&
        (previous.viewport.zoom >= 15 || requested.zoom < 15) &&
        viewportOverlaps(previous.viewport, requested)
          ? previous
          : null,
      );
      setViewportConfirmed(false);
      // Keep a failure message mounted during retry so map resize cannot toggle it repeatedly.
      setViewportMessage(previous => /실패|불러올 수 없습니다/.test(previous) ? previous : '');
    });
  }, [layers.showParcels, onViewportSettle]);

  useEffect(() => {
    if (lastViewport.current) onViewportChange(lastViewport.current);
  }, [onViewportChange]);

  useEffect(() => {
    const controllers = detailControllers.current;
    for (const [id, controller] of controllers) {
      if (!active || !selected[id] || stale.has(id)) {
        controller.abort();
        controllers.delete(id);
      }
    }
    if (!active) return;
    for (const feature of Object.values(selected)) {
      const id = feature.properties.pnu;
      if (stale.has(id) || controllers.has(id) || details[id]?.source_edition === feature.properties.source_edition) continue;
      const controller = new AbortController();
      controllers.set(id, controller);
      void detailRequests.current.get(feature, controller.signal).then(detail => {
        if (detail && !controller.signal.aborted && !staleRef.current.has(id)) {
          setDetails(value => ({ ...value, [id]: detail }));
        }
      }).catch(() => { /* Unavailable fields stay unset. */ }).finally(() => {
        if (controllers.get(id) === controller) controllers.delete(id);
      });
    }
  }, [active, selected, stale, details]);

  useEffect(() => () => {
    for (const controller of detailControllers.current.values()) controller.abort();
    detailControllers.current.clear();
    detailRequests.current.clear();
  }, []);

  function toggle(id: string) {
    const feature = visibleByPnu.get(id);
    if (busy || !feature) return;
    const selectableByReference = Boolean(selected[id] || searchIds.has(id) || referenceIds.has(id) || officialIds.has(id));
    if (!selectableByReference && (!displayed || displayed.viewport.zoom < 15 || !layerViewport || layerViewport.zoom < 15)) return;
    onParcelInspect?.();
    if (stale.has(id)) {
      detailControllers.current.get(id)?.abort();
      detailControllers.current.delete(id);
      detailRequests.current.invalidate(id, feature.properties.source_edition);
      setStale(value => { const next = new Set(value); next.delete(id); return next; });
      setDetails(value => { const next = { ...value }; delete next[id]; return next; });
      setSelected(value => ({ ...value, [id]: feature }));
      return;
    }
    setSelected(value => {
      const next = { ...value };
      if (next[id]) delete next[id];
      else next[id] = feature;
      return next;
    });
  }

  function cancelSearch(message = '') {
    request.invalidate();
    setCandidates([]);
    setPagination(undefined);
    setSearching(false);
    setSearchParcelsAt([]);
    setMessage(message);
  }

  function find(candidate?: AddressCandidate, explicitQuery?: string, page?: number) {
    const value = (explicitQuery ?? query).trim();
    if (!value) return;
    if (explicitQuery !== undefined) setQuery(explicitQuery);
    if (candidate && (!candidate.pnu || !isExactAddress(candidate, value) || !candidates.includes(candidate))) return;
    setSearchParcelsAt([]);
    if (!candidate && page === undefined) {
      setCandidates([]);
      setPagination(undefined);
    }
    setSearching(true);
    setMessage('주소·PNU 조회 중');
    void request.run<{ features: ParcelFeature[]; message: string; candidates?: AddressCandidate[]; pagination?: AddressPagination; selected?: ParcelFeature[]; limit?: boolean }>(async signal => {
      const search = candidate ? await resolvePnu(candidate.pnu!, signal) : await searchParcels(value, signal, page);
      if (search.state === 'candidates') return { features: [], candidates: search.candidates, pagination: search.pagination,
        message: search.candidates.some(row => isExactAddress(row, value) && row.pnu)
          ? '정확한 주소 후보를 선택하세요 · 선택 전에는 필지를 확정하지 않습니다'
          : search.pagination?.has_next
            ? '이 페이지에 선택 가능한 주소가 없습니다 · 다음 주소 후보를 확인하세요'
            : '선택 가능한 정확 후보가 없습니다 · 지번 또는 전체 도로명주소로 다시 검색하세요' };
      if (search.state === 'address_page_exhausted') return { features: [], candidates: [], pagination: search.pagination,
        message: '이 페이지에 남은 주소 후보가 없습니다' };
      if (search.state === 'address_search_limit') return { features: [], limit: true,
        message: '도로명 주소 조회 범위를 초과했습니다 · 시·군·구를 포함해 검색하세요' };
      if (search.reason === 'rate_limited') return { features: [], message: '도로명 주소 호출 제한 · 잠시 후 다시 시도하세요' };
      if (search.reason === 'access_denied') return { features: [], message: '도로명 주소 서비스 인증 실패 · 지번 또는 PNU로 조회하세요' };
      if (search.reason === 'missing_credentials') return { features: [], message: '도로명 주소 인증 키 미설정 · 지번 또는 PNU로 조회하세요' };
      if (search.state === 'address_service_unavailable') return { features: [], message: '도로명 주소 서비스 사용 불가 · 지번 또는 PNU로 조회하세요' };
      if (search.state === 'address_retryable') return { features: [], message: '도로명 주소 조회 실패 · 재시도하거나 지번으로 조회하세요' };
      if (search.state === 'unmatched' && search.pagination) return { features: [], pagination: search.pagination,
        message: '일치하는 도로명 주소 후보가 없습니다 · 0건' };
      if (!search.features.length) return { features: [], message: '일치하는 주소·PNU 필지가 없습니다' };
      // Validate identity and current edition before publishing a selected search result.
      for (const feature of search.features) {
        if (!feature.properties.source_edition) throw Error('atlas_edition_missing');
        await detailRequests.current.get(feature, signal);
      }

      const [first] = search.features;
      const label = search.features.length === 1 ? first.properties.address ?? first.properties.pnu
        : `검색 필지 ${search.features.length}건`;
      return { features: search.features, selected: search.features, message: [`필지 조회 완료 · ${label}`,
        search.state === 'partial' ? '일부 필지만 조회됨' : ''].filter(Boolean).join(' · ') };
    }, reply => {
      setSearching(false);
      if ('error' in reply) { setMessage(parcelFailure(reply.error)); return; }
      if ((!candidate && page === undefined) || reply.value.pagination || reply.value.selected?.length) {
        setCandidates(reply.value.candidates ?? []);
        setPagination(reply.value.pagination);
      } else if (reply.value.limit && pagination && page !== undefined && page > pagination.page) {
        setPagination({ ...pagination, has_next: false });
      }
      const matchedParcels = reply.value.selected ?? [];
      for (const feature of matchedParcels) {
        const id = feature.properties.pnu;
        const previous = selectedRef.current[id];
        if (previous && previous.properties.source_edition !== feature.properties.source_edition) {
          detailControllers.current.get(id)?.abort();
          detailControllers.current.delete(id);
          detailRequests.current.invalidate(id, feature.properties.source_edition);
          setDetails(value => { const next = { ...value }; delete next[id]; return next; });
        }
      }
      if (matchedParcels.length) onParcelInspect?.();
      setSearchParcelsAt(matchedParcels);
      setStale(value => { const next = new Set(value); for (const feature of matchedParcels) next.delete(feature.properties.pnu); return next; });
      setSelected(value => ({ ...value, ...Object.fromEntries(matchedParcels.map(feature => [feature.properties.pnu, feature])) }));
      setMessage(reply.value.message);
    });
  }

  const lastExternalId = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!externalSearch || externalSearch.id === lastExternalId.current) return;
    lastExternalId.current = externalSearch.id;
    find(undefined, externalSearch.query);
  }, [externalSearch]);

  useEffect(() => {
    if (clearAddressTrigger) cancelSearch('');
  }, [clearAddressTrigger]);

  const showAddressBlock = !hideAddressForm || searching || !!candidates.length || !!message;
  const addressSearch = showAddressBlock ? <section className="cv-surface cv-atlas-address-search" aria-label="주소·PNU 필지 검색">
      {!hideAddressForm && <form className="cv-parcel-search" onSubmit={event => { event.preventDefault(); find(); }}>
        <span className="cv-input" style={{ flex: 1 }}><input value={query} aria-label="지번, 도로명주소 또는 PNU" placeholder="주소 또는 PNU" title="지번, 도로명주소 또는 PNU로 검색" onChange={event => { cancelSearch(''); setQuery(event.target.value); }} /></span>
        <button type="submit" className="peak-button">주소 검색</button>
      </form>}
      {message && <p role="status" className="cv-small">{message}</p>}
      {pagination && <p className="cv-small cv-address-count">
        주소 후보 전체 {format(pagination.total_count)}건 · {pagination.page}페이지
        {candidates.length > 0 && ` · ${format((pagination.page - 1) * pagination.page_size + 1)}–${format((pagination.page - 1) * pagination.page_size + candidates.length)}번째`}
      </p>}
      {!!candidates.length && <ul aria-label="도로명 주소 후보" className="cv-address-list">
        {candidates.map((candidate, index) => {
          const exact = isExactAddress(candidate, query);
          return <li key={index}><button type="button" className="cv-address-choice"
            disabled={busy || !exact || !candidate.pnu} onClick={() => find(candidate)}>
            <strong>{candidate.road_address}</strong><span>지번 · {candidate.lot_address || '미제공'}</span>
            <span className="cv-small">{!exact ? '다른 도로 또는 부정확한 주소 · 선택 불가' : !candidate.pnu ? '유효 PNU 없음 · 선택 불가' : '정확한 주소 · 선택 가능'}</span>
          </button>{candidate.pnu && <details><summary>필지 식별 정보</summary><span className="cv-small">PNU {candidate.pnu}</span></details>}</li>;
        })}
      </ul>}
      {pagination && (pagination.page > 1 || pagination.total_count > pagination.page_size) && <div className="cv-parcel-actions" aria-label="주소 후보 페이지">
        <button type="button" className="cv-link-button" disabled={busy || searching || pagination.page === 1}
          onClick={() => find(undefined, undefined, pagination.page - 1)}>이전 주소 후보</button>
        {<button type="button" className="cv-link-button" disabled={busy || searching || !pagination.has_next}
          onClick={() => find(undefined, undefined, pagination.page + 1)}>다음 주소 후보</button>}
      </div>}
      {(searching || !!candidates.length || !!pagination) && <button type="button" className="cv-link-button" onClick={() => cancelSearch()}>주소 검색 닫기</button>}
    </section> : null;
  const mapMarket = onGeographicMarket && <button type="button" className="secondary" disabled={busy || !layerViewport}
    onClick={event => {
      if (!layerViewport) return;
      const [west, south, east, north] = layerViewport.bounds;
      onGeographicMarket(event.currentTarget, { point: [(west + east) / 2, (south + north) / 2], label: '현재 지도 중심 주변 시장' });
    }}>지도 중심 시장 분석</button>;
  const parcelDetails = chosen.length > 0 && <section aria-labelledby="atlas-parcel-selection-title" className="atlas-parcel-details">
    <h3 id="atlas-parcel-selection-title">선택 필지</h3>
    <div className="cv-panel cv-parcel-summary">
      <div>{summaryItems.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
      <div className="cv-parcel-actions"><button type="button" className="peak-button" onClick={() => {
        setSelected({}); setStale(new Set()); setDetails({});
      }}>선택 해제</button></div>
    </div>
    {unmapped > 0 && <p className="cv-note-sand">공식 소속 미확인 필지 {unmapped}건</p>}
    <div className="cv-stack" style={{ gap: 8 }}>{chosen.map(parcel => <details key={parcel.id} className="cv-surface cv-parcel">
      <summary><span><strong>{parcel.addr}</strong><span className="cv-sub">지도 산출 {format(parcel.mapArea)} m² · 공식 지적 {parcel.officialArea === null ? '미확인' : format(parcel.officialArea)} m²</span></span>
        <span className="cv-parcel-badges"><span className={`cv-badge ${parcel.site ? 'cv-b-brown' : 'cv-b-sand'}`}>{parcel.site ? `${parcel.site} 매핑` : '미매핑'}</span>{parcel.warn && <span className="cv-badge cv-b-sand">{parcel.stale ? '필지 정보 변경 · 다시 선택 필요' : '소속 사업지 미확인'}</span>}</span></summary>
      <dl>{[['PNU', parcel.pnu], ['계획 공간 참고', parcel.zone], ['출처', parcel.source], ['교차', parcel.cross], ['기준일', parcel.version], ['고시', parcel.notice]].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      <button type="button" className="cv-link-button" onClick={() => {
        setSelected(value => {
          const next = { ...value };
          delete next[parcel.id];
          return next;
        });
      }}>이 필지 선택 해제</button>
      {parcel.siteId && <button type="button" className="peak-button" disabled={busy || !!referenceSiteId}
        onClick={() => onSite(parcel.siteId!)}>등록 후보 보기</button>}
    </details>)}</div>
    <SpatialAnalysisPanel key={analysisSelection} selection={analysisSelection} />
    <p className="cv-tech">면적은 확인한 범위에서만 표시하며 금융 입력에는 자동 반영하지 않습니다.</p>
    {onGeographicMarket && <details><summary>기타 분석</summary>
      <button type="button" className="cv-link-button" disabled={busy || !analysisSelection}
        onClick={event => onGeographicMarket(event.currentTarget, {
          pnus: analysisSelection.split(','), label: '선택 필지 주변 시장',
        })}>선택 필지 시장 분석</button>
    </details>}
  </section>;
  return <section aria-labelledby="parcel-map-title" className="atlas-map-workspace">
    {addressSlot ? createPortal(addressSearch, addressSlot) : !panelPadding && addressSearch}
    <div className="atlas-map-toolbar">
      <h2 id="parcel-map-title" tabIndex={-1} className="peak-sr-only">지도</h2>
      <div className="cv-layer-tools">
        {layers.primaryControls}
        <button className="peak-button" ref={layerTrigger} type="button" aria-expanded={layersOpen}
          aria-controls="atlas-layer-settings" onClick={() => setLayersOpen(value => !value)}>
          <span className="cv-layer-icon" aria-hidden="true" /> 레이어 <span aria-hidden="true">{layersOpen ? '▴' : '▾'}</span>
        </button>
        <div id="atlas-layer-settings" className="cv-layer-popover" ref={layerPanel} hidden={!layersOpen}>{layers.controls}</div>
      </div>
      <div className="atlas-map-toolbar-actions">
        {mapMarket}
        <button ref={expandButton} type="button" className="peak-button" aria-label="지도 전체 화면"
          hidden={mapFull} disabled={!focus} onClick={() => setMapFull(true)}>전체 화면</button>
      </div>
    </div>
    <div className="cv-surface cv-parcel-map">
      {status && <p className="cv-parcel-message" role="status">{status}
        {/실패|불러올 수 없습니다/.test(viewportMessage) && lastViewport.current && <button type="button" className="peak-button"
          onClick={() => { viewportRequest.current.invalidate(); if (lastViewport.current) onViewportChange(lastViewport.current); }}>현재 범위 재조회</button>}</p>}
      <div ref={layers.frame} className="cv-atlas-map-frame">
        <dialog ref={dialog} className="cv-atlas-map-dialog"
          role={mapFull ? 'dialog' : 'region'} aria-label={mapFull ? '지도 전체 화면' : '필지 지도'}
          onClose={() => setMapFull(false)}>
          {mapFull && <div className="cv-atlas-map-head">
            <h3>지도 전체 화면</h3>
            {chosen.length > 0 && <p>선택 {chosen.length}필지{area !== null ? ` · 지도 산출 면적 ${format(area)} m²` : ''}</p>}
            <button ref={closeButton} type="button" className="peak-button" onClick={() => setMapFull(false)}>닫기</button>
          </div>}
          <div className="cv-parcel-canvas cv-atlas-map-canvas">
            <AtlasMapCanvas active={active} panelPadding={mapFull ? undefined : panelPadding} focus={focus} focusRequest={projectBounds && !searchBounds ? projectFocusRequest : undefined}
              resetFocus={projectBounds ?? candidateBounds ?? filterFocus ?? defaultFocus} loadedBounds={loadedBounds} candidateBounds={projectBounds ?? candidateBounds}
              parcels={parcels} selected={selectedIds} reference={referenceIds} official={officialIds} search={searchIds} busy={busy} onParcel={toggle} onViewportChange={onViewportChange}
              buildings={layers.buildings} planning={layers.planning} administrative={layers.administrative} redevelopment={layers.redevelopment}
              administrativeLabels={layers.administrativeLabels} referenceTiles={referenceTiles}
              projects={projectsEnabled && layers.showProjects ? projectReply?.projects : undefined}
              selectedProjectId={selectedProjectId}
              onProject={project => { setMapFull(false); onProject?.(project); }}
              empty={!parcels.length && (emptyTone === 'error' || emptyTone === 'unsupported') && <StateBlock tone={emptyTone} title={emptyTitle} compact
                action={emptyTone === 'error' ? <button type="button" className="peak-button" onClick={() => setRevision(value => value + 1)}>다시 조회</button> : undefined}>
                {status || '지번·도로명주소·PNU로 조회하거나 등록 후보를 고르세요'}
                <p>등록 후보 목록과 상세를 열 수 있습니다.</p>
              </StateBlock>} />
            {layers.legend}
          </div>
        </dialog>
      </div>
    </div>
    {parcelSlot ? createPortal(parcelDetails, parcelSlot) : !panelPadding && parcelDetails}
  </section>;
}
