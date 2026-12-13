import { StageHelp } from './RedevelopmentStage';
import { observationLabel, plainText } from '../screening/evidence-copy';
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import { LatestRequest } from '../../api';
import { catalogDiscoveryStatus, catalogFacts, catalogSiteLinks, discoveryConnections, matchesDiscoveryFilter, matchesDiscoveryStatus, NationwideCatalog, projectIndex, type DiscoveryFilter, type DiscoveryRow, type ReviewEligibility } from './NationwideCatalog';
import { classifyAtlasSearchQuery } from './parcel-data';
import type { AtlasViewport } from './AtlasMapCanvas';
import type { Bounds } from './parcel-projection';
import { CatalogCandidateDetails } from './CatalogCandidateDetails';
import { useAtlasPopoverPosition } from './useAtlasPopoverPosition';
import { AtlasDisclosureSearch } from './AtlasDisclosureSearch';
import { atlasProjectsSchema, type AtlasProject, type AtlasProjects } from './catalog-contract';
import type { createApiClient } from '../../api';
import { selectable } from '../../contracts';
import type { SourceSelection } from '../../contracts';
import { evidenceProblem, sourceProblem } from './candidate-copy';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { candidateEvidenceContext, evidenceRightsRestricted, evidenceSourceIssue, evidenceUrl } from '../evidence/evidence-reader';
import type { MarketLocation } from '../market/geographic-contract';
import { ParcelMap } from './ParcelMap';
import type { SiteSource } from '../../contracts';
import { loadProject } from '../../api';
import { managementAtlasReference } from '../../shared/design/management-model';
import { displayLabel } from '../../shared/display-label';
import './atlas-workspace.css';

type Inspection = Awaited<ReturnType<ReturnType<typeof createApiClient>['source']>>;
export type Source = Inspection['response'];

const sourceStateLabels: Record<string, string> = {
  ready: '자료 조회 완료', partial: '일부 자료만 확인', missing_fields: '필수 자료 일부 미확인',
  empty: '정상 조회 0건', auth_error: '조회 인증 오류', timeout: '조회 시간 초과',
  source_failure: '원천 조회 실패', stale: '오래된 자료', version_changed: '원천 판본 변경',
  current: '조회 시점 최신', unknown: '미확인', fixture: '시험 자료',
};

export function sourceLabel(state: string) { return sourceStateLabels[state] ?? '상세 확인 필요'; }
const regionKeys = ['jurisdiction', 'district', 'sigungu'];
const projectTypeKeys = ['project_type', 'business_type'];
const candidateFactRows = [
  ['관할 지역', regionKeys],
  ['사업 유형', projectTypeKeys],
  ['추진 단계', ['project_stage', 'stage']],
] as const;

type Candidate = NonNullable<Source['records']>[number];

function candidateFact(site: Candidate, keys: readonly string[]) {
  const field = keys.map(key => site.fields[key]).find(item => item &&
    ((typeof item.value === 'string' && item.value.trim() !== '') || typeof item.value === 'number'));
  return field ? String(field.value) : undefined;
}

function candidateFacts(site: Candidate) {
  // Preserve supplied values; never infer a real stage from a review status or name.
  return candidateFactRows.map(([label, keys]) => ({ label, value: candidateFact(site, keys) ?? '미확인' }));
}

export function CandidateFacts({ site }: { site: NonNullable<Source['records']>[number] }) {
  // 이용 제한 필드의 값은 열지 않고 '이용 제한'으로 남긴다(미확인과 구분).
  return <dl className="d4-candidate-facts">{candidateFactRows.map(([label, keys]) => {
    const open = keys.filter(key => !evidenceRightsRestricted(site.fields[key]?.evidence.usage_rights));
    const value = displayLabel(candidateFact(site, open)) ?? (open.length < keys.length ? '이용 제한' : '미확인');
    return <div key={label}><dt>{label}</dt><dd>{value}</dd></div>;
  })}</dl>;
}

export function siteName(site: NonNullable<Source['records']>[number]) {
  const value = site.fields.site_name?.value;
  return typeof value === 'string' && value ? value : '이름 미확인 후보';
}

export function CandidateEvidenceDetails({ site }: { site: Candidate }) {
  const rows = [
    ['사업지 이름', ['site_name']], ...candidateFactRows,
    ['기록 총세대', ['housing_total']], ['기록 주소', ['lot_address']],
  ] as const;
  return <dl className="d4-candidate-facts">{rows.map(([label, keys]) => {
    // 이용 제한 필드는 값·출처 링크·기준일을 열지 않는다(근거 열람과 같은 이용권 판정).
    const open = keys.filter(key => !evidenceRightsRestricted(site.fields[key]?.evidence.usage_rights));
    const field = open.map(key => site.fields[key]).find(item => item?.value != null);
    if (!field && open.length < keys.length) return <div key={label}>
      <dt>{label}</dt><dd>이용 제한으로 이 항목의 근거를 표시할 수 없습니다.</dd>
    </div>;
    const url = evidenceUrl(field?.evidence.source_url);
    return <div key={label}>
      <dt>{label}</dt>
      <dd>{candidateFact(site, open) ?? '미확인'}
        {url && <p><a href={url}>출처 열기</a></p>}
        {field && <p className="muted">{observationLabel(field.evidence.status)}
          {' · 자료 기준일 '}{field.evidence.reference_date ?? '미확인'}
          {field.evidence.source_id === 'OA-22856' && ' · 서울시 정비사업 목록'}
          {field.evidence.spatial_scope && <> · {plainText(field.evidence.spatial_scope, '범위는 원문에서 확인')}</>}
        </p>}
      </dd>
    </div>;
  })}</dl>;
}

/**
 * Atlas 등록 후보 상세의 사실 목록과 등록 기록 출처(#240 ③).
 * 근거 열람(projectCandidateEvidence)과 같은 순서로 원천 상태·stale, 원천·행 이용 제한을 본다.
 * 닫히면 값·출처 링크·기준일 대신 상태별 사유만 보인다. 필드 단위 제한은 각 컴포넌트가 거른다.
 */
export function registeredCandidateEvidence(source: SiteSource, site: Candidate): { facts: ReactNode; provenance: ReactNode } {
  const issue = evidenceSourceIssue(source.state, source.freshness);
  const restricted = evidenceRightsRestricted(source.usage_rights) || evidenceRightsRestricted(site.usage_rights);
  if (issue || restricted) {
    const notice = <p role="status">{evidenceProblem(issue ? 'source_unavailable' : 'rights_restricted', issue)}</p>;
    return { facts: notice, provenance: notice };
  }
  return { facts: <CandidateFacts site={site} />, provenance: <CandidateEvidenceDetails site={site} /> };
}


interface Props {
  onGeographicMarket?: (opener: HTMLElement, location: MarketLocation) => void;
  onParcelSelection?: (selection: string) => void;
  managementProjectId?: string | null;
  connectLock?: string;
  activeCandidate?: { id: string; version: string; snapshot: string };
  currentReview?: string;
  sessionControls?: ReactNode;
  sessionAlert?: boolean;
  onResume?: () => void;
  onOpenCandidate?: () => void;
  switchBlocked?: boolean;
  api: ReturnType<typeof createApiClient>;
  busy: boolean;
  active?: boolean;
  onMarket?: (opener: HTMLElement, siteId: string, siteVersion: string, snapshot: string, label: string) => void;
  onProjectMarket?: (opener: HTMLElement, source: Source, location?: MarketLocation) => void;
  onSource: (selection: SourceSelection, source: Source, original: Source) => void;
}

export function CandidateSelection({ api, busy, active = false, managementProjectId, connectLock, activeCandidate,
  currentReview, sessionControls, sessionAlert, onResume, onOpenCandidate, switchBlocked, onSource, onMarket, onProjectMarket,
  onGeographicMarket, onParcelSelection }: Props) {
  const [addressSlot, setAddressSlot] = useState<HTMLDivElement | null>(null);
  const [parcelSlot, setParcelSlot] = useState<HTMLDivElement | null>(null);
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [siteId, setSiteId] = useState('');
  const [catalogSelection, setCatalogSelection] = useState<DiscoveryRow>();
  const [detail, setDetail] = useState<'project' | 'parcel'>();
  const [parcelCount, setParcelCount] = useState(0);
  const [discoveryFilter, setDiscoveryFilter] = useState<DiscoveryFilter>({ viewportOnly: true });
  const [mapViewport, setMapViewport] = useState<AtlasViewport | null>(null);
  const [externalAddressSearch, setExternalAddressSearch] = useState<{ id: number; query: string } | null>(null);
  const [clearAddressTrigger, setClearAddressTrigger] = useState(0);
  const [addressPromptQuery, setAddressPromptQuery] = useState('');
  const [discoveryCollapsed, setDiscoveryCollapsed] = useState(false);
  const [disclosureOpen, setDisclosureOpen] = useState(false);
  const disclosureAnchor = useRef<HTMLDivElement>(null);
  const disclosureTrigger = useRef<HTMLButtonElement>(null);
  const disclosurePopover = useRef<HTMLDivElement>(null);
  const disclosurePosition = useAtlasPopoverPosition(disclosureOpen, disclosureTrigger, disclosurePopover);
  const closeDisclosure = useCallback(() => {
    setDisclosureOpen(false);
    disclosureTrigger.current?.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    if (!disclosureOpen) return;
    function outside(event: PointerEvent) {
      if (event.target instanceof Node && !disclosureAnchor.current?.contains(event.target)) {
        setDisclosureOpen(false);
      }
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !event.defaultPrevented) closeDisclosure();
    }
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape);
    };
  }, [closeDisclosure, disclosureOpen]);
  const [projectFocus, setProjectFocus] = useState<AtlasProject>();
  const [projectFocusRequest, setProjectFocusRequest] = useState(0);
  const [projectReply, setProjectReply] = useState<AtlasProjects>();
  const [projectFailed, setProjectFailed] = useState(false);
  const [catalogEdition, setCatalogEdition] = useState<string>();
  const [locationRetry, setLocationRetry] = useState(0);
  const [bindings, setBindings] = useState<Record<string, string>>({});
  const [eligibilities, setEligibilities] = useState<Record<string, ReviewEligibility>>({});
  const projectLoad = useRef<{ edition?: string; controller: AbortController; promise: Promise<AtlasProjects> } | undefined>(undefined);
  // The request belongs to the active workspace and explicit retry generation,
  // not to the initial discovery of the catalog edition.
  useEffect(() => () => {
    projectLoad.current?.controller.abort();
    projectLoad.current = undefined;
  }, [active, managementProjectId, locationRetry]);
  useEffect(() => {
    if (!active || managementProjectId) return;
    let subscribed = true;
    function load(edition?: string) {
      projectLoad.current?.controller.abort();
      const controller = new AbortController();
      setProjectFailed(false);
      setProjectReply(undefined);
      setProjectFocus(undefined);
      const url = edition ? '/api/atlas/projects?edition=' + encodeURIComponent(edition) : '/api/atlas/projects';
      const promise = fetch(url, { cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]) })
        .then(response => {
          if (!response.ok) throw Error('atlas_projects_unavailable');
          return response.json();
        })
        .then(payload => atlasProjectsSchema.parse(payload));
      const entry = { edition, controller, promise };
      projectLoad.current = entry;
      return entry;
    }
    async function resolve() {
      let entry = projectLoad.current;
      if (!entry || (entry.edition && entry.edition !== catalogEdition)) entry = load(catalogEdition);
      let reply = await entry.promise.catch(() => undefined);
      if (!subscribed || entry.controller.signal.aborted) return;
      // Reuse the unpinned request even if it was still in flight when the
      // catalog edition arrived. Only a mismatch or failure needs a pinned request.
      if (catalogEdition && !entry.edition && reply?.catalog_edition !== catalogEdition) {
        entry = load(catalogEdition);
        reply = await entry.promise.catch(() => undefined);
      }
      if (!subscribed || entry.controller.signal.aborted) return;
      if (reply) {
        setProjectReply(reply);
        setProjectFailed(false);
      } else {
        setProjectFailed(true);
      }
    }
    void resolve();
    return () => { subscribed = false; };
  }, [active, managementProjectId, catalogEdition, locationRetry]);

  const detailOpener = useRef<HTMLElement | null>(null);
  const discoveryHeading = useRef<HTMLHeadingElement>(null);
  const inspector = useRef<HTMLElement>(null);
  const sessionPopover = useRef<HTMLDetailsElement>(null);
  const [readerOpenerContainer, setReaderOpenerContainer] = useState<HTMLDivElement | null>(null);
  const [status, setStatus] = useState('등록 후보를 불러오는 중입니다.');
  const [retryInspection, setRetryInspection] = useState(false);
  const [request] = useState(() => new LatestRequest());
  const [reference, setReference] = useState<ReturnType<typeof managementAtlasReference>>(null);
  useEffect(() => () => request.invalidate(), [request]);
  useEffect(() => { setEligibilities({}); }, [inspection?.response.snapshot_id]);

  const source = inspection?.response;
  const choices = useMemo(() => source && selectable(source) ? (source.records ?? []).filter(row => !managementProjectId ||
    (!!reference && source.mode === 'recorded' && source.source_version === reference.sourceVersion &&
      source.snapshot_id === reference.snapshot && row.site_id === reference.siteId && row.version === reference.siteVersion)) : [], [source, managementProjectId, reference]);
  useEffect(() => {
    if (!active || managementProjectId || !source || !selectable(source)) return;
    const controller = new AbortController();
    const rows = source.records ?? [];
    setBindings({});
    void (async () => {
      for (const row of rows) {
        if (controller.signal.aborted) return;
        try {
          const { response } = await api.projectSource({ siteId: row.site_id }, controller.signal);
          if (response.records?.some(item => item.site_id === row.site_id && item.version === row.version) && response.project_review?.catalog_id) {
            if (controller.signal.aborted) return;
            setBindings(current => ({ ...current, [row.site_id]: response.project_review!.catalog_id }));
            setEligibilities(current => ({ ...current, [row.site_id]: response.project_review!.status === 'catalog_only' ? 'catalog' : 'eligible' }));
          }
        } catch { /* Unresolved bindings stay independent. */ }
      }
    })();
    return () => controller.abort();
  }, [active, api, managementProjectId, source]);
  const siteIds = choices.map(site => site.site_id);
  const matchingIds = new Set(siteIds);
  const selectedSite = choices.find(site => site.site_id === siteId);
  const { projects: byId, registered: bySite } = useMemo(() => projectIndex(projectReply, catalogEdition), [projectReply, catalogEdition]);
  const registered = useMemo(() => choices.map(site => {
    const [region, type, stage] = candidateFacts(site).map(fact => fact.value);
    return { siteId: site.site_id, name: siteName(site), region, type, stage, referenceDate: site.fields.site_name?.evidence.reference_date ?? undefined,
      eligibility: eligibilities[site.site_id] ?? 'unknown' as const };
  }), [choices, eligibilities]);
  const updateEligibility = useCallback((state: ReviewEligibility) => {
    if (siteId) setEligibilities(current => current[siteId] === state ? current : { ...current, [siteId]: state });
  }, [siteId]);
  const revealParcels = useCallback(() => setDetail('parcel'), []);
  const visibleProjects = projectReply && (!catalogEdition || projectReply.catalog_edition === catalogEdition) ? projectReply : undefined;
  const { q, province, city, type, stage, stageGroups, location, review } = discoveryFilter;
  const { bindingCounts, registeredById, effectiveReview } = useMemo(
    () => discoveryConnections(bindings, registered, review), [bindings, registered, review],
  );
  const identityEdition = catalogEdition ?? visibleProjects?.catalog_edition;
  const byCatalogSite = useMemo(() =>
    catalogSiteLinks(bindings, bindingCounts, bySite, identityEdition?.split(',') ?? []),
  [bindings, bindingCounts, bySite, identityEdition]);
  const filteredProjectsReply = useMemo<AtlasProjects | undefined>(() => {
    if (!visibleProjects) return undefined;
    return {
      ...visibleProjects,
      projects: [...byId.values()].filter(marker => {
        const record = marker.record;
        const { eligibility } = catalogDiscoveryStatus(record.catalog_id, byCatalogSite, registeredById);
        return matchesDiscoveryStatus({ location: 'located', eligibility }, location, effectiveReview) &&
          matchesDiscoveryFilter(catalogFacts(record), { q, province, city, type, stage, stageGroups });
      }),
    };
  }, [visibleProjects, byId, byCatalogSite, registeredById, location, effectiveReview, q, province, city, type, stage, stageGroups]);
  const filterFocus = useMemo<Bounds | null>(() => {
    const hasGeoFilter = !!(q?.trim() || province || city);
    if (!hasGeoFilter || !filteredProjectsReply?.projects.length) return null;
    let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity;
    for (const marker of filteredProjectsReply.projects) {
      const [lon, lat] = marker.position;
      if (lon < west) west = lon;
      if (lat < south) south = lat;
      if (lon > east) east = lon;
      if (lat > north) north = lat;
    }
    if (!Number.isFinite(west)) return null;
    const padLon = Math.max(0.004, (east - west) * 0.12);
    const padLat = Math.max(0.003, (north - south) * 0.12);
    return [west - padLon, south - padLat, east + padLon, north + padLat];
  }, [filteredProjectsReply, q, province, city]);
  const detailVisible = (detail === 'project' && !!(catalogSelection?.record || selectedSite)) || (detail === 'parcel' && parcelCount > 0);
  const selectedProjectId = detail === 'project' ? (catalogSelection?.id ?? siteId) : undefined;
  const selectedLabel = catalogSelection?.name ?? (selectedSite ? siteName(selectedSite) : undefined);

  function handleUnifiedSearch(raw: string) {
    const trimmed = raw.trim();
    const kind = classifyAtlasSearchQuery(trimmed);
    if (kind === 'empty') {
      setAddressPromptQuery('');
      setClearAddressTrigger(value => value + 1);
      setDiscoveryFilter(current => current.q ? { ...current, q: undefined } : current);
      return;
    }
    if (kind === 'pnu' || kind === 'address') {
      setAddressPromptQuery('');
      setProjectFocus(undefined);
      setDiscoveryFilter(current => current.q ? { ...current, q: undefined } : current);
      setExternalAddressSearch(prev => ({ id: (prev?.id ?? 0) + 1, query: trimmed }));
      return;
    }
    setClearAddressTrigger(value => value + 1);
    setAddressPromptQuery(trimmed);
    setProjectFocus(undefined);
    setDiscoveryFilter(current => ({ ...current, q: trimmed, viewportOnly: false }));
  }

  function requestProjectFocus(project?: AtlasProject) {
    setProjectFocus(project);
    if (project) setProjectFocusRequest(current => current + 1);
  }

  function locateProject(project: AtlasProject) {
    requestProjectFocus(project);
    requestAnimationFrame(() => document.getElementById('parcel-map-title')?.focus({ preventScroll: true }));
  }

  function chooseSite(id: string, opener?: HTMLElement) {
    if (busy || !matchingIds.has(id)) return;
    const marker = bySite.get(id);
    detailOpener.current = opener ?? null;
    setCatalogSelection(marker ? { ...catalogFacts(marker.record), record: marker.record, marker, id: marker.record.catalog_id,
      eligibility: 'catalog', location: 'located' } : undefined);
    setSiteId(id);
    requestProjectFocus(marker);
    setDetail('project');
  }

  function chooseProject(row: DiscoveryRow, opener?: HTMLElement) {
    if (busy) return;
    if (!row.record && row.registered) {
      chooseSite(row.registered.siteId, opener);
      return;
    }
    detailOpener.current = opener ?? null;
    setCatalogSelection(row);
    setSiteId(row.registered?.siteId ?? '');
    requestProjectFocus(row.marker);
    setDetail('project');
  }

  function closeDetail() {
    setDetail(undefined);
    requestAnimationFrame(() => {
      const opener = detailOpener.current;
      if (opener?.isConnected && opener.getClientRects().length) opener.focus({ preventScroll: true });
      else discoveryHeading.current?.focus({ preventScroll: true });
    });
  }

  function inspect() {
    setSiteId('');
    setCatalogSelection(undefined);
    setInspection(null);
    request.invalidate();
    setRetryInspection(false);
    setStatus('등록 후보를 불러오는 중입니다.');
    void request.run(async signal => {
      const bound = managementProjectId
        ? managementAtlasReference(await loadProject(managementProjectId, signal), managementProjectId) : null;
      if (managementProjectId && !bound) throw Error('management_atlas_unbound');
      if (bound) {
        try {
          const data = await api.projectSource({ siteId: bound.siteId }, signal);
          const response = data.response;
          if (response.snapshot_id === bound.snapshot && response.source_version === bound.sourceVersion &&
              response.records?.some(row => row.site_id === bound.siteId && row.version === bound.siteVersion)) {
            return { data, bound };
          }
        } catch (error) {
          if (signal.aborted) throw error;
        }
      }
      return { data: await api.source('recorded', signal), bound };
    }, outcome => {
      if ('error' in outcome) {
        setRetryInspection(true);
        setStatus('자료 응답을 확인할 수 없습니다. 다시 조회하세요. 후보 건수는 확인할 수 없습니다.');
        return;
      }
      setInspection(outcome.value.data);
      setReference(outcome.value.bound);
      const response = outcome.value.data.response;
      const bound = outcome.value.bound;
      if (bound && (response.mode !== 'recorded' || response.snapshot_id !== bound.snapshot ||
          response.source_version !== bound.sourceVersion || !response.records?.some(row =>
            row.site_id === bound.siteId && row.version === bound.siteVersion))) {
        setStatus('등록 사업지·원천 판본을 현재 기록 자료에서 확인할 수 없습니다.');
        return;
      }
      if (bound) { setSiteId(bound.siteId); setDetail('project'); setStatus('등록 당시 원천 확인 · 현재 지적 자료는 참고용입니다.'); return; }
      setStatus('');
    });
  }

  useEffect(() => {
    if (active && !inspection) inspect();
  }, [active]);

  const registeredEvidence = source && selectedSite ? registeredCandidateEvidence(source, selectedSite) : undefined;
  // 검토 세션 메뉴는 바깥을 누르면 닫는다 (상세 버튼을 가리지 않도록)
  function closeSessionOutside(event: ReactPointerEvent) {
    const popover = sessionPopover.current;
    if (popover?.open && !popover.contains(event.target as Node)) popover.open = false;
  }
  return <section className="atlas-workspace" aria-label="Atlas" onPointerDown={closeSessionOutside}>
    <div className="atlas-layout" data-detail={detailVisible ? 'open' : undefined}>
      <section className="atlas-results-pane" aria-labelledby="atlas-candidates" data-collapsed={discoveryCollapsed || undefined}>
        <div className="atlas-discovery-heading">
          <div className="atlas-results-heading">
            <h1 id="atlas-candidates" ref={discoveryHeading} tabIndex={-1}>후보 목록</h1>
            {!discoveryCollapsed && !managementProjectId && <StageHelp />}
          </div>
          <button type="button" className="cv-link-button atlas-discovery-toggle" aria-expanded={!discoveryCollapsed}
            aria-label={discoveryCollapsed ? '펼치기' : '접기'} title={discoveryCollapsed ? '펼치기' : '접기'}
            aria-controls="atlas-discovery-body" onClick={() => {
              if (!discoveryCollapsed && sessionPopover.current) sessionPopover.current.open = false;
              setDisclosureOpen(false);
              setDiscoveryCollapsed(value => !value);
            }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
                <rect x="3" y="4" width="18" height="16" rx="2" />
                <path d="M9 4v16" />
                <path d={discoveryCollapsed ? 'm13 9 3 3-3 3' : 'm16 9-3 3 3 3'} />
              </svg>
            </button>
        </div>
        <div id="atlas-discovery-body" hidden={discoveryCollapsed}>
          <div className="atlas-workspace-toolbar">
            {(!managementProjectId || sessionControls) && <details className="atlas-session" ref={sessionPopover}>
              <summary>검토 세션 <strong>{currentReview ?? (sessionControls ? '저장된 입력' : '연결된 사업지 없음')}</strong>{sessionAlert && <span className="cv-badge cv-b-sand">확인 필요</span>}</summary>
              <div>{currentReview && <button type="button" className="secondary" onClick={onResume}>현재 검토 계속</button>}
                {sessionControls}
              </div>
            </details>}
          </div>
          <div className="atlas-discovery-content">
            {status && <p role="status" className="cv-atlas-source-status">{status}{!inspection && retryInspection &&
              <button type="button" className="cv-link-button" disabled={busy} onClick={inspect}>등록 후보 다시 조회</button>}</p>}
            {source && !selectable(source) && <p role="status" className="peak-notice">{sourceProblem(source.state)}
              {['timeout', 'source_failure', 'stale', 'version_changed'].includes(source.state) &&
                <button type="button" className="cv-link-button" disabled={busy} onClick={inspect}>등록 후보 다시 조회</button>}
            </p>}
            {managementProjectId ? <>
              <div ref={setAddressSlot} />
              {choices.map(site => <button type="button" className="atlas-result" key={site.site_id}
                aria-pressed={siteId === site.site_id && detail === 'project'}
                onClick={event => chooseSite(site.site_id, event.currentTarget)}>{siteName(site)}</button>)}
            </> : <NationwideCatalog api={api} active={active} projects={visibleProjects}
              projectFailed={projectFailed || (!!projectReply && !visibleProjects)} registered={registered} bindings={bindings}
              selected={selectedProjectId} selectedLabel={selectedLabel} mapViewport={mapViewport}
              filter={discoveryFilter}
              onFilterChange={next => {
                if (next.q !== q || next.province !== province || next.city !== city || next.type !== type || next.stageGroups !== stageGroups) {
                  setProjectFocus(undefined);
                }
                setDiscoveryFilter(next);
                if (!next.q) setAddressPromptQuery('');
              }}
              onUnifiedSearch={handleUnifiedSearch}
              filterAccessory={<div ref={disclosureAnchor} className="atlas-evidence-anchor">
                <button ref={disclosureTrigger} type="button" className="secondary atlas-filter-trigger"
                  aria-expanded={disclosureOpen} aria-controls={disclosureOpen ? 'atlas-disclosure-search' : undefined}
                  onClick={() => setDisclosureOpen(open => !open)}>공시 검색</button>
                {disclosureOpen && <div ref={disclosurePopover} id="atlas-disclosure-search" className="atlas-evidence-search"
                    style={disclosurePosition}>
                  <AtlasDisclosureSearch api={api} onClose={closeDisclosure} />
                </div>}
              </div>}
              searchAccessory={<>
                {addressPromptQuery && <div className="atlas-address-hint">
                  <button type="button" className="cv-link-button" onClick={() => {
                    const target = addressPromptQuery;
                    setAddressPromptQuery('');
                    setDiscoveryFilter(current => current.q ? { ...current, q: undefined } : current);
                    setExternalAddressSearch(prev => ({ id: (prev?.id ?? 0) + 1, query: target }));
                  }}>‘{addressPromptQuery}’ 주소·필지로 찾기</button>
                </div>}
                <div ref={setAddressSlot} />
              </>}
              onSelect={chooseProject} onCatalogEdition={setCatalogEdition} />}
          </div>
        </div>
      </section>
      <div className="atlas-map-pane">
        <ParcelMap onGeographicMarket={onGeographicMarket} projectReply={filteredProjectsReply}
          projectFailed={projectFailed || (!!projectReply && !visibleProjects)} onProjectRetry={() => setLocationRetry(value => value + 1)}
          panelPadding={{ left: discoveryCollapsed ? 36 : 392, right: detailVisible ? 432 : 36 }}
          projectFocus={projectFocus} projectFocusRequest={projectFocusRequest} selectedProjectId={selectedProjectId} filterFocus={filterFocus}
          externalSearch={externalAddressSearch} clearAddressTrigger={clearAddressTrigger}
          hideAddressForm={!managementProjectId} onViewportSettle={setMapViewport}
          active={active} addressSlot={addressSlot} parcelSlot={parcelSlot}
          onParcelInspect={revealParcels} onParcelCount={setParcelCount} onSelection={onParcelSelection}
          anchorSiteId={selectedSite?.site_id} sourceVersion={source?.source_version ?? ''} siteIds={siteIds} onSite={chooseSite}
          onProject={managementProjectId ? undefined : marker => {
            chooseProject({ ...catalogFacts(marker.record), record: marker.record, marker: byId.get(marker.record.catalog_id),
              id: marker.record.catalog_id, location: 'located',
              ...catalogDiscoveryStatus(marker.record.catalog_id, byCatalogSite, registeredById) });
          }}
          referenceSiteId={managementProjectId ? reference?.siteId : undefined} busy={busy} />
      </div>
      <aside ref={inspector} className="atlas-inspector-pane" aria-label="선택 상세"
        hidden={!detailVisible}>
        {detailVisible && parcelCount > 0 && (catalogSelection?.record || selectedSite) &&
          <div className="atlas-segment atlas-inspector-mode" role="group" aria-label="상세 대상">
            <button type="button" aria-pressed={detail === 'project'} onClick={() => setDetail('project')}>사업지</button>
            <button type="button" aria-pressed={detail === 'parcel'} onClick={revealParcels}>필지 {parcelCount}</button>
          </div>}
        <div ref={setParcelSlot} hidden={detail !== 'parcel'} />
        {detail === 'parcel' && <button type="button" className="cv-link-button atlas-close-parcels" onClick={closeDetail}>상세 닫기</button>}
        {detail === 'project' && (catalogSelection?.record || selectedSite) &&
          <CatalogCandidateDetails key={catalogSelection?.id ?? selectedSite?.site_id} api={api}
            record={catalogSelection?.record} busy={busy} atlasProjects={visibleProjects} onLocate={locateProject}
            registered={source && selectedSite ? {
              siteId: selectedSite.site_id, version: selectedSite.version, name: siteName(selectedSite),
              facts: catalogSelection?.record ? undefined : registeredEvidence?.facts,
              provenance: registeredEvidence?.provenance,
              market: onMarket ? opener => onMarket(opener, selectedSite.site_id, selectedSite.version, source.snapshot_id, siteName(selectedSite)) : undefined,
              onEligibility: catalogSelection?.record ? undefined : updateEligibility,
            } : undefined}
            onGeographicMarket={onGeographicMarket} onProjectMarket={onProjectMarket} onBack={closeDetail}
            connectLock={connectLock ?? (managementProjectId ? '등록 당시 사업지 자료를 참고용으로 열었습니다.' : undefined)}
            onOpenCandidate={onOpenCandidate} switchBlocked={switchBlocked} currentReview={currentReview}
            activeSnapshot={activeCandidate?.snapshot} activeSiteId={activeCandidate?.id} onSource={onSource} onResume={onResume}>
            <div ref={setReaderOpenerContainer} />
          </CatalogCandidateDetails>}
      </aside>
      {parcelCount > 0 && !detailVisible && <button type="button" className="peak-button atlas-reopen-parcels"
        onClick={revealParcels}>선택 필지 {parcelCount}건 보기</button>}
    </div>
    <EvidenceReader entry="inspector" source={source ?? undefined}
      candidate={source && selectedSite && detail === 'project' ? candidateEvidenceContext(source, selectedSite) : null}
      openerContainer={readerOpenerContainer}
      focusFallback={() => inspector.current?.querySelector('h3') ?? discoveryHeading.current} />
  </section>;
}
