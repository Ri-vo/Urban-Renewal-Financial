import { observationLabel, plainText } from '../screening/evidence-copy';
import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { LatestRequest } from '../../api';
import { NationwideCatalog } from './NationwideCatalog';
import type { createApiClient } from '../../api';
import { syntheticPoint } from './atlas-geometry';
import { atlasPosition } from './atlas-candidate';
import { exampleCase, selectable, sourceCase } from '../../contracts';
import type { ExampleCase, Session, SourceCase, SourceSelection } from '../../contracts';
import { sourceProblem } from './candidate-copy';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { candidateEvidenceContext } from '../evidence/evidence-reader';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { ParcelMap } from './ParcelMap';
import { SiteSourceMatrix } from './SiteSourceMatrix';
import { loadProject } from '../../api';
import { managementAtlasReference } from '../../shared/design/management-model';

type Inspection = Awaited<ReturnType<ReturnType<typeof createApiClient>['source']>>;
export type Source = Inspection['response'];

const AtlasMap = lazy(() => import('./atlas-map').catch(() => ({
  default: () => <p role="status">지도를 사용할 수 없습니다. 후보 목록에서 선택하세요.</p>,
})));

const GuroReferenceMap = lazy(() => import('./atlas-map').then(module => ({
  default: module.GuroDistrictReferenceMap,
})).catch(() => ({
  default: () => <p role="status">참고 지도 모듈을 사용할 수 없습니다. 후보 목록을 사용하세요.</p>,
})));

const sourceLabels: Record<SourceCase, string> = {
  mock: '합성 후보 · 검토 예시',
  recorded: '기록 자료 · 저장된 관찰',
  empty: '정상 0건 · 상태 시험',
  auth_error: '인증 오류 · 상태 시험',
  timeout: '시간 초과 · 상태 시험',
  source_failure: '원천 실패 · 상태 시험',
  stale: '오래된 원천 · 상태 시험',
  version_changed: '버전 변경 · 상태 시험',
};

export const exampleLabels = {
  synthetic: '합성 사업지 · 산술 검토',
  gocheok_hold: '고척4 법규 미판정 + 합성 금융',
  missing_area: '법정 면적 결측',
} satisfies Partial<Record<ExampleCase, string>>;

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

export function Evidence({ site }: { site: NonNullable<Source['records']>[number] }) {
  return <>{Object.entries(site.fields).map(([key, { value, evidence }]) =>
    <p className="muted" key={key}>
      {key}: {value == null ? 'Unknown' : JSON.stringify(value)} · {evidence.status}
      {' · 기준 '}{evidence.reference_date ?? '미확인'}{' · 조회 '}{evidence.retrieved_at ?? '미확인'}
      {' · 범위 '}{evidence.spatial_scope ?? '미확인'}{' · 단위 '}{evidence.unit ?? '미확인'}
    </p>)}</>;
}

export function CandidateEvidenceDetails({ site }: { site: Candidate }) {
  const rows = [['사업지 이름', ['site_name']], ...candidateFactRows] as const;
  return <dl className="d4-candidate-facts">{rows.map(([label, keys]) => {
    const field = keys.map(key => site.fields[key]).find(item => item?.value != null);
    return <div key={label}>
      <dt>{label}</dt>
      <dd>{candidateFact(site, keys) ?? '미확인'}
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
  managementProjectId?: string | null;
  connectLock?: string;
  activeCandidate?: { id: string; version: string; snapshot: string };
  currentReview?: string;
  onResume?: () => void;
  onOpenCandidate?: () => void;
  switchBlocked?: boolean;
  api: ReturnType<typeof createApiClient>;
  busy: boolean;
  activeExample?: keyof typeof exampleLabels;
  active?: boolean;
  onExample: (example: keyof typeof exampleLabels) => void;
  onMarket?: (opener: HTMLElement, siteId: string, siteVersion: string, snapshot: string, label: string) => void;
  onProjectMarket?: (opener: HTMLElement, source: Source) => void;
  onSource: (selection: SourceSelection, source: Source, original: Source) => void;
}

export function CandidateSelection({ api, busy, activeExample = 'synthetic', active = false, managementProjectId, connectLock, activeCandidate, currentReview, onResume, onOpenCandidate, switchBlocked, onExample, onSource, onMarket, onProjectMarket }: Props) {
  const [caseName, setCaseName] = useState(activeExample);
  const [fixture, setFixture] = useState<SourceCase>('recorded');
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [fallback, setFallback] = useState(false);
  const [siteId, setSiteId] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [searchDraft, setSearchDraft] = useState('');
  const [query, setQuery] = useState('');
  const [referenceOpen, setReferenceOpen] = useState(false);
  const matrixOpener = useRef<HTMLButtonElement | null>(null);
  const inspectorHeading = useRef<HTMLHeadingElement>(null);
  const sourceHeading = useRef<HTMLElement>(null);
  const [readerOpenerContainer, setReaderOpenerContainer] = useState<HTMLDivElement | null>(null);
  const [matrixReturn, setMatrixReturn] = useState(false);
  const [status, setStatus] = useState('등록 후보를 불러오는 중입니다.');
  const [request] = useState(() => new LatestRequest());
  const [reference, setReference] = useState<ReturnType<typeof managementAtlasReference>>(null);
  useEffect(() => () => request.invalidate(), [request]);
  useEffect(() => setCaseName(activeExample), [activeExample]);

  const original = inspection?.response;
  const source = fallback ? original?.fallback : original;
  useEffect(() => { matrixOpener.current = null; setMatrixReturn(false); }, [source?.snapshot_id, fallback]);
  const choices = source && selectable(source) ? (source.records ?? []).filter(row => !managementProjectId ||
    (!!reference && source.mode === 'recorded' && source.source_version === reference.sourceVersion &&
     source.snapshot_id === reference.snapshot && row.site_id === reference.siteId && row.version === reference.siteVersion)) : [];
  const matches = choices.filter(site => matchesSearch(site, query));
  const matchingIds = new Set(matches.map(site => site.site_id));
  const selectedSite = matches.find(site => site.site_id === siteId);
  const isConnected = (site: NonNullable<typeof selectedSite>) => activeCandidate?.id === site.site_id &&
    activeCandidate.version === site.version && activeCandidate.snapshot === source?.snapshot_id;
  const connected = !!selectedSite && isConnected(selectedSite);
  const referenceOnly = !!managementProjectId || !!connectLock;
  const markers = source && !fallback && inspection?.fixture_case === 'mock'
    ? matches.flatMap(site => {
      const point = syntheticPoint(source, site);
      return point ? [{ ...point, siteId: site.site_id, name: siteName(site) }] : [];
    })
    : [];

  function chooseSite(nextSiteId: string) {
    if (busy || !matchingIds.has(nextSiteId)) return;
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
    setFallback(false);
  }

  function inspect() {
    clear();
    setStatus('등록 후보를 불러오는 중입니다.');
    void request.run(async signal => {
      const bound = managementProjectId
        ? managementAtlasReference(await loadProject(managementProjectId, signal), managementProjectId) : null;
      if (managementProjectId && !bound) throw Error('management_atlas_unbound');
      return { data: await api.source(managementProjectId ? 'recorded' : fixture, signal), bound };
    }, outcome => {
      if ('error' in outcome) {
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
      setStatus(selectable(response) ? '' : '현재 자료에서 연결할 후보를 확인할 수 없습니다. 다른 자료를 열거나 다시 조회하세요.');
    });
  }

  useEffect(() => {
    if (active && !inspection) inspect();
  }, [active]);

  return <>
    {!managementProjectId && <section className="cv-review-context" aria-label="현재 검토 대상">
      <div><span>현재 검토 대상</span><strong>{currentReview ?? '연결된 사업지 없음'}</strong></div>
      {activeCandidate ? <button type="button" className="secondary" onClick={onResume}>현재 검토 계속</button>
        : <p>등록 후보는 검토에 연결할 수 있습니다. 전국 카탈로그는 참고 열람용입니다.</p>}
    </section>}
    {status && <p role="status" className="cv-atlas-source-status">{status}{!inspection && !status.includes('중입니다') &&
      <button type="button" className="secondary" disabled={busy} onClick={inspect}>등록 후보 다시 조회</button>}</p>}
    {source && !selectable(source) && <p className="peak-notice">{sourceProblem(source.state)}</p>}
    {inspection && original && source && choices.length > 0 && <><div className="cv-atlas">
      <section aria-labelledby="atlas-candidates" className="cv-stack d4-candidate-list">
        <h3 id="atlas-candidates" className="cv-h2">등록 후보</h3>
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
              <span className="cv-atlas-row"><strong>{siteName(site)}</strong><span className={`cv-badge ${site.site_id === siteId ? 'cv-b-brown' : 'cv-b-neutral'}`}>{isConnected(site) ? '검토 연결됨' : referenceOnly ? '참고 열람' : site.site_id === siteId ? '상세 열람 중' : '검토 연결 가능'}</span></span>
              <span className="cv-sub">{candidateFacts(site).map(({ label, value }) => `${label} ${value}`).join(' · ')}</span>
              <span className="cv-small">자료 기준일 {referenceDates([site])} · {sourceModeLabel(source.mode)}{typeof site.fields.site_name?.evidence.source_id === 'string' && ` · ${site.fields.site_name.evidence.source_id === 'OA-22856' ? '서울시 정비사업 목록' : '자료 상세에서 출처 확인'}`}</span>
            </button>
          </li>)}</ul>}
        {selectedSite && <aside className="cv-surface cv-atlas-detail d4-inspector" aria-label="열람 중인 사업지 상세">
          <span className="cv-small">{connected ? '현재 검토 대상' : referenceOnly ? '참고 열람' : '검토 연결 가능'}</span><h3 ref={inspectorHeading} tabIndex={-1}>{siteName(selectedSite)}</h3>
          {matrixReturn && <button type="button" className="secondary" onClick={() => {
            if (matrixOpener.current?.isConnected) { matrixOpener.current.focus(); matrixOpener.current.scrollIntoView({ block: 'center' }); }
          }}>비교표로 돌아가기</button>}
          <CandidateFacts site={selectedSite} />
          <div className="cv-atlas-connection">
            {connected ? <><p>이미 이 사업지를 검토 중입니다. 입력과 계산 결과를 이어서 볼 수 있습니다.</p>
              <button className="primary" type="button" onClick={onResume}>자료 확인 계속</button></>
            : referenceOnly ? <p>{connectLock ?? '등록 당시 사업지 자료를 참고용으로 열었습니다.'}</p>
            : onOpenCandidate ? <><p>독립 가정 분석을 보존하면서 별도의 사업지 검토를 열 수 있습니다.</p>
              <button className="primary" disabled={switchBlocked} type="button" onClick={onOpenCandidate}>사업지 검토 열기</button>
              {switchBlocked && !busy && <p>사업수지에서 편집 중인 값을 적용하거나 되돌린 뒤 다시 시도하세요.</p>}</>
            : <>{currentReview && <p>연결하면 현재 검토 대상이 바뀌며 기존 입력과 결과는 새 사업지에 이어지지 않습니다.</p>}
              <label className="cv-atlas-confirm"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e => setConfirmed(e.target.checked)} />
                <span>사업지 기록으로 대상을 확인합니다. 계획 물량과 금융 입력은 검토용 가정으로 시작합니다.</span></label>
              <button className="primary" disabled={busy || !confirmed} type="button" onClick={() => onSource({
                source_case: inspection.fixture_case, source_snapshot: source.snapshot_id,
                site_id: selectedSite.site_id, use_fallback: fallback, confirm_assumptions: true,
              }, source, original)}>{currentReview ? '이 사업지로 검토 변경' : '이 사업지 검토 시작'}</button></>}
          </div>
          {onMarket && <button type="button" onClick={event =>
            onMarket(event.currentTarget, selectedSite.site_id, selectedSite.version, source.snapshot_id, siteName(selectedSite))}>시장 근거</button>}
          <p className="cv-tech">현재 확인 범위 · {atlasPosition(source, selectedSite).description}</p>
          <div ref={setReaderOpenerContainer} />
          <details><summary>자료의 출처와 기준일 보기</summary><CandidateEvidenceDetails site={selectedSite} /></details>
          <details><summary>문의용 자료 번호</summary><p className="muted">사업지 식별번호 {selectedSite.site_id} · 자료 버전 {selectedSite.version} · {sourceModeLabel(source.mode)} · {sourceLabel(source.state)} · 조회 기록 번호 {source.snapshot_id}</p></details>
          {markers.length === 0 && <p className="cv-tech">검증된 사업지 핀이 없습니다 · 행정구 참고 지도는 이 후보의 실제 위치나 공식 정비구역 경계를 나타내지 않습니다</p>}
          {markers.length > 0 && <Suspense fallback={<p role="status">지도를 불러오는 중입니다. 후보 목록에서 계속 선택할 수 있습니다.</p>}>
            <AtlasMap key={source.snapshot_id} markers={markers} selectedSiteId={siteId} disabled={busy} onSelect={chooseSite} />
          </Suspense>}
        </aside>}
        <div id="atlas-layer-slot" className="cv-layer-slot" />
      </section>
      <ParcelMap key={`${source.snapshot_id}:${selectedSite?.site_id ?? ''}`} active={active}
        anchorSiteId={source.mode === 'recorded' || source.mode === 'live' ? selectedSite?.site_id : undefined}
        sourceVersion={source.source_version} siteIds={Array.from(matchingIds)} onSite={chooseSite}
        referenceSiteId={managementProjectId ? reference?.siteId : undefined} busy={busy} />
    </div><details className="peak-inset"><summary>사업지별 출처 비교</summary>
      <SiteSourceMatrix key={`${source.mode}:${source.source_version}:${source.snapshot_id}:${fallback}`} source={source} busy={busy || !!managementProjectId} inspectableIds={matchingIds}
        onInspect={(id, opener) => {
          matrixOpener.current = opener; setMatrixReturn(true); chooseSite(id);
          requestAnimationFrame(() => { inspectorHeading.current?.focus(); inspectorHeading.current?.scrollIntoView({ block: 'center' }); });
        }} />
    </details></>}
    {active && !managementProjectId && <NationwideCatalog api={api} busy={busy} connectLock={connectLock ?? (onOpenCandidate ? '독립 분석을 유지하려면 사업지 검토 작업 공간에서 연결하세요.' : undefined)}
      currentReview={currentReview} activeSnapshot={activeCandidate?.snapshot} onSource={onSource} onResume={onResume} onProjectMarket={onProjectMarket} />}
    <EvidenceReader entry="inspector" source={source ?? undefined}
      candidate={source && selectedSite ? candidateEvidenceContext(source, selectedSite) : null}
      openerContainer={readerOpenerContainer}
      focusFallback={() => inspectorHeading.current ?? sourceHeading.current} />
    <details className="peak-inset"><summary>행정구 참고 지도</summary>
      <p className="eyebrow">보조 자료 · 행정구 경계</p>
      <h2>구로구 주변 행정구 참고 지도</h2>
      <p className="muted">선택 사업지와 연결되지 않는 독립 시군구 경계 미리보기입니다. 외부 데이터는 지도 열기 시에만 요청합니다. 실사업 위치, 구역 Polygon, 법적 판정에는 사용하지 않습니다.</p>
      <button type="button" className="secondary"
        onClick={() => setReferenceOpen(open => !open)}
        aria-expanded={referenceOpen}>
        {referenceOpen ? '참고 지도 닫기' : '참고 지도 열기 (내부 실험)'}
      </button>
      {referenceOpen && <Suspense fallback={<p role="status">참고 지도 모듈 로딩 중</p>}>
        <GuroReferenceMap />
      </Suspense>}
    </details>
    <details className="peak-inset"><summary>합성 예시 및 상태 시험</summary>
      <label>계약 Fixture<select value={caseName} disabled={busy || !!managementProjectId} onChange={e => {
        const value = exampleCase.parse(e.target.value);
        if (value in exampleLabels) setCaseName(value as keyof typeof exampleLabels);
      }}>{Object.entries(exampleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <button disabled={busy || !!managementProjectId || !!connectLock} onClick={() => onExample(caseName)}>선택 / 새 검토</button>
      <p className="muted">공식 경계·필지 소속 미검증 · Live 수집 비활성</p>
    </details>
    <details className="peak-inset d4-source-layout"><summary ref={element => { sourceHeading.current = element; }} tabIndex={0}>자료 조회 및 원천 설정</summary>
      <div className="fields">
        <label>원천 조회 모드<select value={fixture} disabled={busy || !!managementProjectId} onChange={e => {
          clear();
          setFixture(sourceCase.parse(e.target.value));
          setStatus('원천 조회를 실행하세요.');
        }}>{sourceCase.options.map(key => <option key={key} value={key}>{sourceLabels[key]}</option>)}</select></label>
        <div><button disabled={busy} onClick={inspect}>자료 조회 / 다시 조회</button>
          {original?.fallback && !fallback && <button disabled={busy} className="secondary" onClick={() => {
            setFallback(true);
            resetSearch();
            clearSelection();
            setSiteId(original.fallback?.records?.[0]?.site_id ?? '');
          }}>기록자료를 명시적으로 열기</button>}</div>
      </div>
      {source && original && <>
        <p>{inspection?.simulated ? '상태 시험 / 외부 조회 없음' : sourceModeLabel(original.mode)} · 처음 조회한 자료 {sourceModeLabel(original.mode)} · {sourceLabel(original.state)}</p>
        {fallback && <p className="bad">명시적으로 선택한 기록 후보 · 원 조회 {original.state} 유지</p>}
        <p>{sourceLabel(source.state)} · 조회 시점 {sourceLabel(source.freshness.retrieval)} · 자료 기준일 {sourceLabel(source.freshness.reference)}</p>
        <p className="muted">자료 출처 {sourceModeLabel(source.mode)} · 자료 기준일 {referenceDates(choices)} · 전체 제공 범위 미검증</p>
        {source.state === 'empty' && source.records?.length === 0
          ? <p>{sourceProblem('empty')}</p>
          : !selectable(source) && <p className="bad">{sourceProblem(source.state)}</p>}
        {choices.length > 0 && <details><summary>조회된 원천 행·근거 전체 ({choices.length})</summary>
          {choices.map(site => <div key={site.site_id}>
            <h3>{siteName(site)}</h3><CandidateEvidenceDetails site={site} />
          </div>)}
        </details>}
        <details><summary>문의용 조회 기록</summary><pre>{JSON.stringify({
          contract: source.contract_version, source_version: source.source_version,
          snapshot: source.snapshot_id, limitations: source.limitations,
        }, null, 2)}</pre></details>
      </>}
      <p className="muted">상태 시험은 외부 API를 호출하지 않습니다. 관측 세대수·면적·시세는 금융 가정에 자동 대입하지 않습니다.</p>
    </details>
  </>;
}
