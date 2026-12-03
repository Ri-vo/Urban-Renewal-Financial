import { observationLabel, plainText } from '../screening/evidence-copy';
import { useEffect, useRef, useState } from 'react';
import { ApiError, LatestRequest } from '../../api';
import { NationwideCatalog } from './NationwideCatalog';
import { CatalogCandidateDetails } from './CatalogCandidateDetails';
import { PfEvidenceSearch } from '../finance/PfEvidenceSearch';
import { RetainedConstructionEvidence } from '../finance/RetainedConstructionEvidence';
import { atlasProjectsSchema, type AtlasProject, type AtlasProjects } from './catalog-contract';
import type { createApiClient } from '../../api';
import { selectable } from '../../contracts';
import type { SourceSelection } from '../../contracts';
import { sourceProblem } from './candidate-copy';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { candidateEvidenceContext, evidenceUrl } from '../evidence/evidence-reader';
import type { MarketLocation } from '../market/geographic-contract';
import { ParcelMap } from './ParcelMap';
import { SiteSourceMatrix } from './SiteSourceMatrix';
import { loadProject } from '../../api';
import { managementAtlasReference } from '../../shared/design/management-model';

type Inspection = Awaited<ReturnType<ReturnType<typeof createApiClient>['source']>>;
export type Source = Inspection['response'];

const sourceStateLabels: Record<string, string> = {
  ready: '자료 조회 완료', partial: '일부 자료만 확인', missing_fields: '필수 자료 일부 미확인',
  empty: '정상 조회 0건', auth_error: '조회 인증 오류', timeout: '조회 시간 초과',
  source_failure: '원천 조회 실패', stale: '오래된 자료', version_changed: '원천 판본 변경',
  current: '조회 시점 최신', unknown: '미확인', fixture: '시험 자료',
};

export function sourceLabel(state: string) { return sourceStateLabels[state] ?? '상세 확인 필요'; }
function sourceModeLabel(mode: string) {
  return ({ mock: '합성 예시', recorded: '기록 자료', live: '실시간 자료' } as Record<string, string>)[mode] ?? '자료 모드 미확인';
}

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

function matchesSearch(site: Candidate, query: string) {
  if (!query) return true;
  const searchableFields = [
    site.fields.site_name?.value,
    candidateFact(site, regionKeys),
    candidateFact(site, projectTypeKeys),
  ];
  return searchableFields.some(value => typeof value === 'string' && value.toLowerCase().includes(query));
}

function referenceDates(sites: Candidate[]) {
  return Array.from(new Set(sites.flatMap(site =>
    Object.values(site.fields).map(field => field.evidence.reference_date).filter(Boolean),
  ))).join(', ') || '미확인';
}

export function CandidateFacts({ site }: { site: NonNullable<Source['records']>[number] }) {
  return <dl className="d4-candidate-facts">{candidateFacts(site).map(({ label, value }) =>
    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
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
    const field = keys.map(key => site.fields[key]).find(item => item?.value != null);
    const url = evidenceUrl(field?.evidence.source_url);
    return <div key={label}>
      <dt>{label}</dt>
      <dd>{candidateFact(site, keys) ?? '미확인'}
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


interface Props {
  onGeographicMarket?: (opener: HTMLElement, location: MarketLocation) => void;
  onParcelSelection?: (selection: string) => void;
  managementProjectId?: string | null;
  connectLock?: string;
  activeCandidate?: { id: string; version: string; snapshot: string };
  currentReview?: string;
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

export function CandidateSelection({ api, busy, active = false, managementProjectId, connectLock, activeCandidate, currentReview, onResume, onOpenCandidate, switchBlocked, onSource, onMarket, onProjectMarket, onGeographicMarket, onParcelSelection }: Props) {
  const [addressSlot, setAddressSlot] = useState<HTMLDivElement | null>(null);
  const [layerSlot, setLayerSlot] = useState<HTMLDivElement | null>(null);
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [siteId, setSiteId] = useState('');
  const [mapProject, setMapProject] = useState<AtlasProject>();
  const [projectFocus, setProjectFocus] = useState<AtlasProject>();
  const [projectReply, setProjectReply] = useState<AtlasProjects>();
  const [projectFailed, setProjectFailed] = useState(false);
  const [catalogEdition, setCatalogEdition] = useState<string>();
  useEffect(() => {
    if (!active || managementProjectId) return;
    const controller = new AbortController();
    setProjectFailed(false);
    void fetch('/api/atlas/projects', { cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]) })
      .then(response => {
        if (!response.ok) throw Error('atlas_projects_unavailable');
        return response.json();
      })
      .then(payload => { if (!controller.signal.aborted) setProjectReply(atlasProjectsSchema.parse(payload)); })
      .catch(() => { if (!controller.signal.aborted) setProjectFailed(true); });
    return () => controller.abort();
  }, [active, managementProjectId, catalogEdition]);
  const [confirmed, setConfirmed] = useState(false);
  const [searchDraft, setSearchDraft] = useState('');
  const [query, setQuery] = useState('');
  const matrixOpener = useRef<HTMLButtonElement | null>(null);
  const inspectorHeading = useRef<HTMLHeadingElement>(null);
  const candidateHeading = useRef<HTMLHeadingElement>(null);
  const [readerOpenerContainer, setReaderOpenerContainer] = useState<HTMLDivElement | null>(null);
  const [matrixReturn, setMatrixReturn] = useState(false);
  const [status, setStatus] = useState('등록 후보를 불러오는 중입니다.');
  const [retryInspection, setRetryInspection] = useState(false);
  const [request] = useState(() => new LatestRequest());
  const [reference, setReference] = useState<ReturnType<typeof managementAtlasReference>>(null);
  useEffect(() => () => request.invalidate(), [request]);

  const source = inspection?.response;
  useEffect(() => { matrixOpener.current = null; setMatrixReturn(false); }, [source?.snapshot_id]);
  const choices = source && selectable(source) ? (source.records ?? []).filter(row => !managementProjectId ||
    (!!reference && source.mode === 'recorded' && source.source_version === reference.sourceVersion &&
     source.snapshot_id === reference.snapshot && row.site_id === reference.siteId && row.version === reference.siteVersion)) : [];
  const matches = choices.filter(site => matchesSearch(site, query));
  const matchingIds = new Set(matches.map(site => site.site_id));
  const selectedSite = matches.find(site => site.site_id === siteId);
  const selectedId = selectedSite?.site_id;
  const selectedVersion = selectedSite?.version;
  const [projectLookup, setProjectLookup] = useState<{
    siteId: string; version: string; source?: Source; error?: 'unsupported' | 'failed';
  }>();
  const [projectRetry, setProjectRetry] = useState(0);
  useEffect(() => {
    setProjectLookup(undefined);
    if (!active || managementProjectId || !selectedId || !selectedVersion) return;
    const request = new AbortController();
    const binding = { siteId: selectedId, version: selectedVersion };
    void api.projectSource({ siteId: selectedId }, request.signal).then(
      ({ response }) => {
        if (!request.signal.aborted) setProjectLookup(response.records?.[0]?.version === selectedVersion
          ? { ...binding, source: response } : { ...binding, error: 'failed' });
      },
      error => {
        if (!request.signal.aborted) setProjectLookup({ ...binding,
          error: error instanceof ApiError && error.status === 404 ? 'unsupported' : 'failed' });
      },
    );
    return () => request.abort();
  }, [active, api, managementProjectId, selectedId, selectedVersion, projectRetry]);

  const lookup = projectLookup?.siteId === selectedId && projectLookup?.version === selectedVersion
    ? projectLookup : undefined;
  const reviewSource = lookup?.source;
  const project = reviewSource?.project_review;
  const connected = !!project && activeCandidate?.snapshot === reviewSource?.snapshot_id;
  const referenceOnly = !!managementProjectId || !!connectLock;

  function locateProject(project: AtlasProject) {
    setProjectFocus(project);
    requestAnimationFrame(() => document.getElementById('parcel-map-title')?.focus());
  }

  function chooseSite(nextSiteId: string) {
    if (busy || !matchingIds.has(nextSiteId)) return;
    setProjectFocus(undefined);
    setSiteId(nextSiteId);
    setConfirmed(false);
  }

  function clearSelection() {
    matrixOpener.current = null;
    setMatrixReturn(false);
    setSiteId('');
    setConfirmed(false);
  }

  function resetSearch() {
    setSearchDraft('');
    setQuery('');
  }

  function applySearch() {
    const nextQuery = searchDraft.trim().toLowerCase();
    setQuery(nextQuery);
    if (selectedSite && !matchesSearch(selectedSite, nextQuery)) clearSelection();
  }

  function clear() {
    clearSelection();
    resetSearch();
    request.invalidate();
    setInspection(null);
  }

  function inspect() {
    clear();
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
      if (bound) { setSiteId(bound.siteId); setStatus('등록 당시 원천 확인 · 현재 지적 자료는 참고용입니다.'); return; }
      if (selectable(response)) setSiteId(response.records?.[0]?.site_id ?? '');
      setStatus('');
    });
  }

  useEffect(() => {
    if (active && !inspection) inspect();
  }, [active]);

  return <>
    {!managementProjectId && <section className="cv-review-context" aria-label="현재 검토 대상">
      <div><span>현재 검토 대상</span><strong>{currentReview ?? '연결된 사업지 없음'}</strong></div>
      {activeCandidate ? <button type="button" className="secondary" onClick={onResume}>현재 검토 계속</button>
        : <p>등록 후보와 전국 카탈로그에서 기록 자료가 연결된 사업지를 검토할 수 있습니다.</p>}
      <PfEvidenceSearch key={siteId ?? 'independent'} siteId={siteId ?? undefined} api={api} readOnly disabled={false} />
      <RetainedConstructionEvidence search={api.retainedContracts} project={project} />
    </section>}
    {status && <p role="status" className="cv-atlas-source-status">{status}{!inspection && retryInspection &&
      <button type="button" className="secondary" disabled={busy} onClick={inspect}>등록 후보 다시 조회</button>}</p>}
    {source && !selectable(source) && <p role="status" className="peak-notice">{sourceProblem(source.state)}
      {['timeout', 'source_failure', 'stale', 'version_changed'].includes(source.state) &&
        <button type="button" className="secondary" disabled={busy} onClick={inspect}>등록 후보 다시 조회</button>}
    </p>}
    <div className="cv-atlas">
      <section aria-labelledby="atlas-candidates" className="cv-stack d4-candidate-list">
        <div ref={setAddressSlot} />
        {source && choices.length > 0 && <>
        <h3 id="atlas-candidates" className="cv-h2" ref={candidateHeading} tabIndex={-1}>등록 후보</h3>
        <form className="cv-atlas-search" onSubmit={event => { event.preventDefault(); applySearch(); }}>
          <label className="cv-input" style={{ flex: 1 }}><span className="peak-sr-only">후보명 · 지역 · 사업 유형 검색</span>
            <input type="search" placeholder="후보 이름 또는 사업지" value={searchDraft} disabled={busy} onChange={event => setSearchDraft(event.target.value)} /></label>
          <button type="submit" disabled={busy}>검색</button>
          <button type="button" className="secondary" disabled={busy || (!searchDraft && !query)} onClick={resetSearch}>초기화</button>
        </form>
        <p role="status" className="cv-sub">불러온 후보 {choices.length}건{query && ` · 검색 일치 후보 ${matches.length}건`}</p>
        {matches.length === 0 ? <p>검색 조건에 맞는 후보가 없습니다. 검색어를 바꾸거나 초기화하세요.</p> :
          <ul aria-label="등록 후보 찾아보기" className="cv-surface cv-atlas-list">{matches.map(site => <li key={site.site_id}>
            <button type="button" disabled={busy} aria-pressed={site.site_id === siteId} onClick={() => chooseSite(site.site_id)}>
              <span className="cv-atlas-row"><strong>{siteName(site)}</strong><span className={`cv-badge ${site.site_id === siteId ? 'cv-b-brown' : 'cv-b-neutral'}`}>{site.site_id === siteId && connected ? '검토 연결됨' : site.site_id === siteId ? '상세 열람 중' : '기록 후보'}</span></span>
              <span className="cv-sub">{candidateFacts(site).map(({ label, value }) => `${label} ${value}`).join(' · ')}</span>
              <span className="cv-small">자료 기준일 {referenceDates([site])} · {sourceModeLabel(source.mode)}{typeof site.fields.site_name?.evidence.source_id === 'string' && ` · ${site.fields.site_name.evidence.source_id === 'OA-22856' ? '서울시 정비사업 목록' : '자료 상세에서 출처 확인'}`}</span>
            </button>
          </li>)}</ul>}
        {selectedSite && <aside className="cv-surface cv-atlas-detail d4-inspector" aria-label="열람 중인 사업지 상세">
          <span className="cv-small">{connected ? '현재 검토 대상' : project && !referenceOnly ? '부분 자료로 검토 가능' : '참고 열람'}</span><h3 ref={inspectorHeading} tabIndex={-1}>{siteName(selectedSite)}</h3>
          {matrixReturn && <button type="button" className="secondary" onClick={() => {
            if (matrixOpener.current?.isConnected) { matrixOpener.current.focus(); matrixOpener.current.scrollIntoView({ block: 'center' }); }
          }}>비교표로 돌아가기</button>}
          <CandidateFacts site={selectedSite} />
          <div className="cv-atlas-connection">
            {connected ? <><p>이미 이 사업지를 검토 중입니다. 입력과 계산 결과를 이어서 볼 수 있습니다.</p>
              <button className="primary" type="button" onClick={onResume}>자료 확인 계속</button></>
            : referenceOnly ? <p>{connectLock ?? '등록 당시 사업지 자료를 참고용으로 열었습니다.'}</p>
            : lookup?.error === 'unsupported' ? <p>참고 열람만 가능합니다. 검토에 사용할 기록 입력이 연결되지 않았습니다.</p>
            : lookup?.error === 'failed' ? <div role="status"><p>사업지 검토 자료를 불러오지 못했습니다.</p>
              <button type="button" className="secondary" disabled={busy} onClick={() => {
                setProjectLookup(undefined); setProjectRetry(value => value + 1);
              }}>검토 자료 다시 조회</button></div>
            : !project || !reviewSource ? <p role="status">검토에 연결할 수 있는 기록 자료를 확인하는 중입니다.</p>
            : onOpenCandidate ? <><p>독립 가정 분석을 보존하면서 별도의 사업지 검토를 열 수 있습니다.</p>
              <button className="primary" disabled={switchBlocked} type="button" onClick={onOpenCandidate}>사업지 검토 열기</button>
              {switchBlocked && !busy && <p>사업수지에서 편집 중인 값을 적용하거나 되돌린 뒤 다시 시도하세요.</p>}</>
            : <>{currentReview && <p>연결하면 현재 검토 대상이 바뀌며 기존 입력과 결과는 새 사업지에 이어지지 않습니다.</p>}
              <label className="cv-atlas-confirm"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e => setConfirmed(e.target.checked)} />
                <span>기록된 사업지와 검토 자료의 범위를 확인했습니다. 미확인 항목은 미입력으로 시작합니다.</span></label>
              <button className="primary" disabled={busy || !confirmed} type="button" onClick={() => onSource({
                source_case: 'recorded', catalog_id: project.catalog_id, source_snapshot: reviewSource.snapshot_id,
                site_id: selectedSite.site_id, use_fallback: false, confirm_assumptions: true,
              }, reviewSource, reviewSource)}>{currentReview ? '이 사업지로 검토 변경' : '이 사업지 검토 시작'}</button></>}
          </div>
          {project && reviewSource && onProjectMarket ? <button type="button" onClick={event =>
            onProjectMarket(event.currentTarget, reviewSource)}>시장 근거</button>
          : onMarket && <button type="button" onClick={event =>
            onMarket(event.currentTarget, selectedSite.site_id, selectedSite.version, source.snapshot_id, siteName(selectedSite))}>시장 근거</button>}
          <div ref={setReaderOpenerContainer} />
          <details><summary>자료의 출처와 기준일 보기</summary><CandidateEvidenceDetails site={selectedSite} /></details>
        </aside>}
        </>}
        {active && !managementProjectId && mapProject &&
          <CatalogCandidateDetails key={mapProject.record.catalog_id} api={api} record={mapProject.record} busy={busy}
            atlasProjects={projectReply} onLocate={locateProject} onGeographicMarket={onGeographicMarket}
            onBack={() => setMapProject(undefined)} connectLock={connectLock ?? (onOpenCandidate ? '독립 분석을 유지하려면 사업지 검토 작업 공간에서 연결하세요.' : undefined)}
            currentReview={currentReview} activeSnapshot={activeCandidate?.snapshot} onSource={onSource}
            onResume={onResume} onProjectMarket={onProjectMarket} />}
        <div ref={setLayerSlot} className="cv-layer-slot" />
      </section>
      <ParcelMap key={source?.snapshot_id} onGeographicMarket={onGeographicMarket} projectReply={projectReply} projectFailed={projectFailed} projectFocus={projectFocus} active={active} addressSlot={addressSlot} layerSlot={layerSlot}
        onSelection={onParcelSelection}
        anchorSiteId={selectedSite?.site_id}
        sourceVersion={source?.source_version ?? ''} siteIds={Array.from(matchingIds)} onSite={chooseSite}
        onProject={managementProjectId ? undefined : project => {
          if (project.site_id && matchingIds.has(project.site_id)) {
            setMapProject(undefined);
            chooseSite(project.site_id);
            requestAnimationFrame(() => inspectorHeading.current?.focus());
          } else {
            setMapProject(project);
          }
          setProjectFocus(project);
        }}
        referenceSiteId={managementProjectId ? reference?.siteId : undefined} busy={busy} />
    </div>{source && choices.length > 0 && <details className="peak-inset"><summary>사업지별 출처 비교</summary>
      <SiteSourceMatrix key={`${source.mode}:${source.source_version}:${source.snapshot_id}`} source={source} busy={busy || !!managementProjectId} inspectableIds={matchingIds}
        onInspect={(id, opener) => {
          matrixOpener.current = opener; setMatrixReturn(true); chooseSite(id);
          requestAnimationFrame(() => { inspectorHeading.current?.focus(); inspectorHeading.current?.scrollIntoView({ block: 'center' }); });
        }} />
    </details>}
    {active && !managementProjectId && <NationwideCatalog api={api} onCatalogEdition={setCatalogEdition} busy={busy} atlasProjects={projectReply} onLocate={locateProject} onGeographicMarket={onGeographicMarket} connectLock={connectLock ?? (onOpenCandidate ? '독립 분석을 유지하려면 사업지 검토 작업 공간에서 연결하세요.' : undefined)}
      currentReview={currentReview} activeSnapshot={activeCandidate?.snapshot} onSource={onSource} onResume={onResume} onProjectMarket={onProjectMarket} />}
    <EvidenceReader entry="inspector" source={source ?? undefined}
      candidate={source && selectedSite ? candidateEvidenceContext(source, selectedSite) : null}
      openerContainer={readerOpenerContainer}
      focusFallback={() => inspectorHeading.current ?? candidateHeading.current} />
  </>;
}
