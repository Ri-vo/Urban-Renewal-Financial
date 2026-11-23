import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { LatestRequest } from '../../api';
import type { createApiClient } from '../../api';
import { syntheticPoint } from './atlas-geometry';
import { atlasPosition } from './atlas-candidate';
import { exampleCase, selectable, sourceCase } from '../../contracts';
import type { ExampleCase, Session, SourceCase, SourceSelection } from '../../contracts';
import { sourceProblem } from './candidate-copy';
import { EvidenceReader } from '../evidence/EvidenceReader';
import { candidateEvidenceContext } from '../evidence/evidence-reader';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { SiteSourceMatrix } from './SiteSourceMatrix';
import { NationwideCatalog } from './NationwideCatalog';

type Inspection = Awaited<ReturnType<ReturnType<typeof createApiClient>['source']>>;
export type Source = Inspection['response'];

const AtlasMap = lazy(() => import('./atlas-map').catch(() => ({
  default: () => <p role="status">지도를 사용할 수 없습니다. 후보 목록에서 선택하세요.</p>,
})));

const AtlasParcelMap = lazy(() => import('./atlas-parcel-map').catch(() => ({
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

/** Four display bars count provided fields, not verified legal suitability. */
function candidateFieldCoverage(site: Candidate) {
  return candidateFacts(site).filter(({ value }) => value !== '미확인').length +
    (referenceDates([site]) === '미확인' ? 0 : 1);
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

interface Props {
  api: ReturnType<typeof createApiClient>;
  busy: boolean;
  activeExample?: keyof typeof exampleLabels;
  active?: boolean;
  onExample: (example: keyof typeof exampleLabels) => void;
  onSource: (selection: SourceSelection, source: Source, original: Source) => void;
}

export function CandidateSelection({ api, busy, activeExample = 'synthetic', active = false, onExample, onSource }: Props) {
  const [mapOpened, setMapOpened] = useState(active);
  useEffect(() => { if (active) setMapOpened(true); }, [active]);
  const [caseName, setCaseName] = useState(activeExample);
  const [fixture, setFixture] = useState<SourceCase>('recorded');
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [fallback, setFallback] = useState(false);
  const [siteId, setSiteId] = useState('');
  const [catalogId, setCatalogId] = useState('');
  const [referenceLinks, setReferenceLinks] = useState<string[]>([]);
  const onReferenceLinks = useCallback((ids: string[]) => setReferenceLinks(ids), []);
  const [confirmed, setConfirmed] = useState(false);
  const [searchDraft, setSearchDraft] = useState('');
  const [query, setQuery] = useState('');
  const [referenceOpen, setReferenceOpen] = useState(false);
  const matrixOpener = useRef<HTMLButtonElement | null>(null);
  const inspectorHeading = useRef<HTMLHeadingElement>(null);
  const sourceHeading = useRef<HTMLElement>(null);
  const [readerOpenerContainer, setReaderOpenerContainer] = useState<HTMLDivElement | null>(null);
  const [matrixReturn, setMatrixReturn] = useState(false);
  const [status, setStatus] = useState('자료를 조회하면 기준일·조회일·결측과 오류를 구분합니다.');
  const [request] = useState(() => new LatestRequest());
  useEffect(() => () => request.invalidate(), [request]);
  useEffect(() => setCaseName(activeExample), [activeExample]);

  const original = inspection?.response;
  const source = fallback ? original?.fallback : original;
  useEffect(() => { matrixOpener.current = null; setMatrixReturn(false); }, [source?.snapshot_id, fallback]);
  const choices = source && selectable(source) ? source.records ?? [] : [];
  const matches = choices.filter(site => matchesSearch(site, query));
  const matchingIds = new Set(matches.map(site => site.site_id));
  const selectedSite = matches.find(site => site.site_id === siteId);
  const markers = source && !fallback && inspection?.fixture_case === 'mock'
    ? matches.flatMap(site => {
      const point = syntheticPoint(source, site);
      return point ? [{ ...point, siteId: site.site_id, name: siteName(site) }] : [];
    })
    : [];

  function chooseSite(nextSiteId: string) {
    if (busy || !matchingIds.has(nextSiteId)) return;
    setCatalogId('');
    setSiteId(nextSiteId);
    setConfirmed(false);
  }

  function clearSelection() {
    setCatalogId('');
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
    setStatus('조회 중 · 이전 후보 숨김');
    void request.run(signal => api.source(fixture, signal), outcome => {
      if ('error' in outcome) {
        setStatus('자료 응답을 확인할 수 없습니다. 다시 조회하세요. 후보 건수는 확인할 수 없습니다.');
        return;
      }
      setInspection(outcome.value);
      const response = outcome.value.response;
      if (selectable(response)) setSiteId(response.records?.[0]?.site_id ?? '');
      setStatus('원천 상태 확인 완료. 금융 시나리오에는 자동 대입하지 않았습니다.');
    });
  }

  useEffect(() => {
    if (active && !inspection) inspect();
  }, [active]);

  return <>
    {source && !selectable(source) && <p className="peak-notice">{sourceProblem(source.state)}</p>}
    <div className="peak-atlas-grid">
      <div className="peak-stack">
    {inspection && original && source && choices.length > 0 && <><section className="d4-atlas-layout">
      <div className="d4-candidate-list">
        <h3>등록 후보</h3>
        <form className="d4-candidate-search" onSubmit={event => { event.preventDefault(); applySearch(); }}>
          <label className="peak-atlas-search-label"><span className="peak-sr-only">후보 이름 또는 사업지</span><input type="search" placeholder="후보 이름 또는 사업지" value={searchDraft} disabled={busy} onChange={event => setSearchDraft(event.target.value)} /></label>
          <button type="submit" disabled={busy}>검색</button>
          <button type="button" className="secondary" disabled={busy || (!searchDraft && !query)} onClick={resetSearch}>초기화</button>
        </form>
        <p role="status" className="muted">불러온 후보 {choices.length}건{query && ` · 검색 일치 후보 ${matches.length}건`}</p>
        {matches.length === 0 ? <p>검색 조건에 맞는 후보가 없습니다. 검색어를 바꾸거나 초기화하세요.</p> : <>
          <ul aria-label="검토할 사업지">{matches.map(site => <li key={site.site_id}>
            <button type="button" disabled={busy} aria-pressed={site.site_id === siteId} onClick={() => chooseSite(site.site_id)}>
              <span className="peak-atlas-candidate-title"><strong>{siteName(site)}</strong><span className="peak-candidate-map-badge">{referenceLinks.includes(site.site_id) ? '참고 경계 연결' : '지도 매핑 미확인'}</span></span>
              <span className="peak-atlas-candidate-desc">{candidateFact(site, projectTypeKeys) ?? '사업 유형 미확인'} · 자료 기준일 {referenceDates([site])}</span>
            </button>
          </li>)}</ul>

        </>}
      </div>
      {selectedSite && <aside className="d4-inspector" aria-label="선택한 사업지 상세">
        <p className="muted">선택한 사업지 상세</p><h3 ref={inspectorHeading} tabIndex={-1}>{siteName(selectedSite)}</h3>
        {matrixReturn && <button type="button" className="secondary" onClick={() => {
          if (matrixOpener.current?.isConnected) { matrixOpener.current.focus(); matrixOpener.current.scrollIntoView({ block: 'center' }); }
        }}>비교표로 돌아가기</button>}
        <div className="d4-inspector-limit"><p className="d4-section-label">현재 확인 범위</p><p className="d4-key-unknown">{atlasPosition(source, selectedSite).description}</p></div>
        <p className="d4-section-label">제공된 후보 정보 · 공식 확인 여부는 근거 참조</p><CandidateFacts site={selectedSite} />
        <div className="peak-atlas-completeness" aria-label="기초정보 제공 현황">
          <div><strong>기초정보 제공</strong><span>{candidateFieldCoverage(selectedSite)} / 4 항목</span></div>
          <div className="peak-atlas-completeness-bars" aria-hidden="true">
            {[0, 1, 2, 3].map(index => <span key={index} className={index < candidateFieldCoverage(selectedSite) ? 'available' : ''} />)}
          </div>
          <p className="muted">자료 제공 여부이며 법적·금융 적격 점수가 아닙니다</p>
        </div>
        <details><summary>자료 식별자·원천 판본 상세</summary><p className="muted">사업지 ID {selectedSite.site_id} · 판본 {selectedSite.version} · 원천 {source.mode}/{source.state} · Snapshot {source.snapshot_id}</p></details>
        <p className="muted">행정구 참고 지도는 이 후보의 실제 위치나 공식 정비구역 경계를 나타내지 않습니다.</p>
        <div ref={setReaderOpenerContainer} />
        <details><summary>선택 후보 근거·기준일 자세히 보기</summary>
          <Evidence site={selectedSite} />
        </details>
        {markers.length === 0 && <div className="peak-map-empty"><img src="/design/peak-v03/unknown-position.svg" alt="사업지 핀이 없는 행정구 참고 지도" /><div><strong>검증된 사업지 핀이 없습니다</strong><p>행정구 참고 지도는 이 후보의 실제 위치나 공식 정비구역 경계를 나타내지 않습니다.</p></div></div>}
        <div className="peak-atlas-connect">
      <label><input type="checkbox" checked={confirmed} disabled={busy || !selectedSite} onChange={e => setConfirmed(e.target.checked)} />
        원천은 사업지 식별과 근거로만 씁니다. 면적·세대수·가격·금융 입력은 검증되지 않은 가정임을 확인합니다.</label>
      <p className="muted">자료의 수치를 수지 입력에 자동 반영하지 않습니다.</p>
      <button className="primary" disabled={busy || !confirmed || !selectedSite}
        onClick={() => onSource({
          source_case: inspection.fixture_case, source_snapshot: source.snapshot_id,
          site_id: siteId, use_fallback: fallback, confirm_assumptions: true,
        }, source, original)}>이 사업지로 Plan·Finance 연결</button>

        </div>
      </aside>}
      {source.mode !== 'recorded' && markers.length > 0
        ? <details className="peak-inset"><summary>합성 위치 참고 지도</summary><Suspense fallback={<p role="status">지도를 불러오는 중입니다. 후보 목록에서 계속 선택할 수 있습니다.</p>}>
          <AtlasMap key={source.snapshot_id} markers={markers} selectedSiteId={siteId} disabled={busy} onSelect={chooseSite} />
        </Suspense></details>
        : null}
    </section><details className="peak-inset"><summary>사업지별 출처 비교</summary>
      <SiteSourceMatrix key={`${source.mode}:${source.source_version}:${source.snapshot_id}:${fallback}`} source={source} busy={busy} inspectableIds={matchingIds}
        onInspect={(id, opener) => {
          matrixOpener.current = opener; setMatrixReturn(true); chooseSite(id);
          requestAnimationFrame(() => { inspectorHeading.current?.focus(); inspectorHeading.current?.scrollIntoView({ block: 'center' }); });
        }} />
    </details></>}
    {(!source || choices.length === 0) && <section className="card" aria-label="등록 후보">
      <h3>등록 후보</h3>
      <p className="muted">{source?.state === 'empty' ? '조회된 후보가 없습니다' : '자료를 확인할 때까지 후보를 표시하지 않습니다'}</p>
      <button type="button" disabled={busy} onClick={inspect}>후보 다시 조회</button>
    </section>}
      </div>
      <section className="card peak-atlas-parcels" aria-label="지도에서 필지 찾기" hidden={!active}>{mapOpened && <Suspense fallback={<p role="status">지도를 불러오는 중입니다.</p>}>
      <AtlasParcelMap siteIds={matchingIds} selectedSiteId={siteId} referenceSiteId={catalogId || siteId} onReferenceLinks={onReferenceLinks} disabled={busy} onSelect={id => {
        if (busy || !choices.some(choice => choice.site_id === id)) return;
        if (!matchingIds.has(id)) resetSearch();
        setCatalogId('');
        setSiteId(id);
        setConfirmed(false);
        requestAnimationFrame(() => inspectorHeading.current?.focus());
      }} />
    </Suspense>}</section>
    </div>
    <p role="status" className="peak-status peak-atlas-status">{status}</p>
    <details className="peak-inset peak-atlas-tools">
      <summary>추가 자료 조회 · 원천 설정 · 개발 검증 도구</summary>
    <NationwideCatalog api={api} selected={catalogId} linked={referenceLinks.includes(catalogId)} onSelect={id => { setCatalogId(id); if (id) setConfirmed(false); }} />
    <details className="peak-inset d4-source-layout"><summary ref={element => { sourceHeading.current = element; }} tabIndex={0}>자료 조회 및 원천 설정</summary>
      <div className="fields">
        <label>원천 조회 모드<select value={fixture} disabled={busy} onChange={e => {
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
        <p>{inspection?.simulated ? '상태 시험 / 외부 조회 없음' : '저장·합성 자료'} · 원 조회 {original.mode}/{original.state}</p>
        {fallback && <p className="bad">명시적으로 선택한 기록 후보 · 원 조회 {original.state} 유지</p>}
        <p>{sourceLabel(source.state)} · 조회 시점 {sourceLabel(source.freshness.retrieval)} · 자료 기준일 {sourceLabel(source.freshness.reference)}</p>
        <p className="muted">자료 출처 {sourceModeLabel(source.mode)} · 자료 기준일 {referenceDates(choices)} · 전체 제공 범위 미검증</p>
        {source.state === 'empty' && source.records?.length === 0
          ? <p>{sourceProblem('empty')}</p>
          : !selectable(source) && <p className="bad">{sourceProblem(source.state)}</p>}
        {choices.length > 0 && <details><summary>조회된 원천 행·근거 전체 ({choices.length})</summary>
          {choices.map(site => <div key={site.site_id}>
            <h3>{siteName(site)}</h3><p>{site.site_id} · {site.version}</p><Evidence site={site} />
          </div>)}
        </details>}
        <details><summary>원천 판본·기술 정보·제약</summary><pre>{JSON.stringify({
          contract: source.contract_version, source_version: source.source_version,
          snapshot: source.snapshot_id, limitations: source.limitations,
        }, null, 2)}</pre></details>
      </>}
      <p className="muted">상태 시험은 외부 API를 호출하지 않습니다. 관측 세대수·면적·시세는 금융 가정에 자동 대입하지 않습니다.</p>
    </details>

    </details>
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
      <label>계약 Fixture<select value={caseName} disabled={busy} onChange={e => {
        const value = exampleCase.parse(e.target.value);
        if (value in exampleLabels) setCaseName(value as keyof typeof exampleLabels);
      }}>{Object.entries(exampleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <button disabled={busy} onClick={() => onExample(caseName)}>선택 / 새 검토</button>
      <p className="muted">공식 경계·필지 소속 미검증 · Live 수집 비활성</p>
    </details>
  </>;
}
