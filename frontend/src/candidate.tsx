import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { LatestRequest } from './api';
import type { createApiClient } from './api';
import { syntheticPoint } from './atlas-geometry';
import { atlasPosition } from './atlas-candidate';
import { exampleCase, selectable, sourceCase } from './contracts';
import type { ExampleCase, Session, SourceCase, SourceSelection } from './contracts';
import { reviewState } from './state';
import { claimGuidance, sourceProblem } from './candidate-copy';
import { candidateEvidenceContext } from './evidence-reader';
import { EvidenceReader } from './evidence-reader-view';
import { StatusBadge } from './d13/components';
import { SourceMatrix } from './source-matrix-view';
import './d4-product.css';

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

const axisNames = {
  catalog: '후보 목록',
  official_identity: '공식 사업 식별',
  spatial: '공간 범위',
  administrative_edition: '적용 인가판본',
  legal_applicability: '법적 적용성',
  finance_input: '금융 입력',
  scenario: '가정 시나리오',
} as const;


const axisQuestions: Record<keyof typeof axisNames, string> = {
  catalog: '목록 출처와 기준일을 확인하세요.',
  official_identity: '공식 사업 식별 근거를 확인하세요.',
  spatial: '사업지 위치·경계·필지 근거를 확인하세요.',
  administrative_edition: '적용할 인가·변경판본을 확인하세요.',
  legal_applicability: '법정 대지·적용 조례·예외와 독립 검토가 필요합니다.',
  finance_input: '현재 입력의 가정과 지원 범위를 확인하세요.',
  scenario: '현재 입력으로 계산한 결과인지 확인하세요.',
};

const sourceStateLabels: Record<string, string> = {
  ready: '자료 조회 완료', partial: '일부 자료만 확인', missing_fields: '필수 자료 일부 미확인',
  empty: '정상 조회 0건', auth_error: '조회 인증 오류', timeout: '조회 시간 초과',
  source_failure: '원천 조회 실패', stale: '오래된 자료', version_changed: '원천 판본 변경',
  current: '조회 시점 최신', unknown: '미확인', fixture: '시험 자료',
};

function sourceLabel(state: string) { return sourceStateLabels[state] ?? '상세 확인 필요'; }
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

function CandidateFacts({ site }: { site: NonNullable<Source['records']>[number] }) {
  return <dl className="d4-candidate-facts">{candidateFacts(site).map(({ label, value }) =>
    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

function siteName(site: NonNullable<Source['records']>[number]) {
  const value = site.fields.site_name?.value;
  return typeof value === 'string' && value ? value : '이름 미확인 후보';
}

function Evidence({ site }: { site: NonNullable<Source['records']>[number] }) {
  return <>{Object.entries(site.fields).map(([key, { value, evidence }]) =>
    <p className="muted" key={key}>
      {key}: {value == null ? 'Unknown' : JSON.stringify(value)} · {evidence.status}
      {' · 기준 '}{evidence.reference_date ?? '미확인'}{' · 조회 '}{evidence.retrieved_at ?? '미확인'}
      {' · 범위 '}{evidence.spatial_scope ?? '미확인'}{' · 단위 '}{evidence.unit ?? '미확인'}
    </p>)}</>;
}

export function ClaimBoundary({ session, readerEntry = 'screening' }: { session: Session | null; readerEntry?: 'screening' | 'brief' }) {
  const claim = reviewState.claim(session);
  if (!claim) return <p className="bad">{readerEntry === 'screening' ? '연결된 사업지 근거가 없습니다. 후보 자료를 선택해 주세요. 법적 적용 여부 미확인.' : '사업지 근거 미연결 · 공식 관계와 법적 적격 미판정'}</p>;
  return <div className={`d4-judgment ${readerEntry === 'screening' ? 'd4-screening-layout' : ''}`}>
    <div className="claim-warning">
      <strong><span aria-hidden="true">∅ </span>{readerEntry === 'screening' ? '법적 적용 여부 미확인 · 전문가 검토 필요' : '법적 적용 미판정 · 전문가 검토 필요'}</strong>
      <p>{readerEntry === 'screening' ? '표시된 문서값은 법적 허용값이 아닙니다. 자동 법적 판정은 제공하지 않습니다.' : '자동 법적 판정 꺼짐 · 법적 상한 미확인'}</p>
      {readerEntry !== 'screening' && <p>다음 확인: 법정 대지, 유효 인가·변경판본, 적용 조례·예외 및 독립 검토 근거</p>}
    </div>
    <div className="d4-next-action">
      {readerEntry === 'screening' ? <>
        <h4>다음에 확인할 자료</h4>
      </> : <p><strong>먼저 근거·판본을 확인하세요.</strong> 자료가 부족하면 추가 실사 또는 보류를 검토하세요. 금융 분석은 별도 가정입니다.</p>}
      {session && <EvidenceReader session={session} entry={readerEntry} />}
      {readerEntry === 'screening' && <><ol className="d4-due-diligence" aria-label="추가 실사 자료">
        <li><strong>사업지·대지 범위</strong><span>공식 사업 식별·법정 대지·필지 연결 근거</span></li>
        <li><strong>인가·변경 고시와 효력일</strong><span>유효 인가·변경 고시·효력일과 변경 계보</span></li>
        <li><strong>적용 조례·예외 조건</strong><span>적용 조례·예외 조건과 전문가의 독립 검토</span></li>
      </ol>
      <p className="d4-action-note">자료 부족은 사업 부적합 판정이 아닙니다. 금융 분석은 별도 가정입니다.</p></>}
    </div>
    <h4>항목별 확인 상태</h4>
    <dl className="claim-overview">
      {(Object.keys(axisNames) as (keyof typeof axisNames)[]).map(key => {
        const axis = claim.axes[key];
        const guidance = readerEntry === 'screening' ? claimGuidance(key, axis.state, axis.reason) : null;
        return <div key={key}><dt>{axisNames[key]}</dt>
          <dd><StatusBadge label={key === 'legal_applicability' ? '전문가 검토 필요' :
            ({ eligible: '근거 확인', limited: '범위 제한', blocked: '미산정', unknown: '미확인', not_tested: '미확인' } as const)[axis.state]} />
            {guidance && <p className="d4-axis-guidance">{guidance}</p>}
            <details><summary>{axisNames[key]} 사유·기준일·범위</summary>
              <p>{axisQuestions[key]}</p>
              <p>자료 기준일 · {axis.as_of.join(', ') || '미확인'}</p>
              <details><summary>상태 원문·기술 정보</summary>
                <p>{axis.reason} · {axis.scope}</p><p>{axis.next_action}</p>
              </details>
            </details></dd></div>;
      })}
    </dl>
    <details className="d4-technical"><summary>주장별 출처·조회일·범위 원문</summary><p>Claim {claim.version} · {claim.mode} · 사용권 {claim.usage_rights}</p><pre>{JSON.stringify(claim, null, 2)}</pre></details>
  </div>;
}

export function CandidateSummary({ session }: { session: Session | null }) {
  if (!session) return <ClaimBoundary session={null} />;
  const { view, source_selection: selection } = session;
  const selected = view.source.records?.find(site => site.site_id === view.mapping.site_id && site.version === view.mapping.site_version);
  return <>
    <h3>{selected ? siteName(selected) : '선택 사업지 근거 미확인'}</h3>
    {selected && <CandidateFacts site={selected} />}
    <p>확인된 자료와 미확인 항목을 구분해 다음 실사를 결정하세요.</p>
    <p className="muted">자료 확인 시점 · {sourceLabel(view.freshness.retrieval)} / 기준일 {sourceLabel(view.freshness.reference)}</p>
    {selection && <p className="d4-assumption-note">직접 선택한 후보 · {sourceLabel(selection.original_state)}
      {selection.use_fallback ? ' · 기록 후보 사용' : ''} · 금융 입력은 별도 미검증 가정</p>}
    <details><summary>선택 사업지 관측값·출처</summary>
      {selected && <Evidence key={selected.site_id} site={selected} />}
    </details>
    <details><summary>원천·매핑·버전 상세</summary><pre>{JSON.stringify({
      mapping: view.mapping, screening_mapping: view.screening_mapping, snapshot: view.snapshot_id,
      contract: view.contract_version, plan: view.request.plan.plan_id, plan_version: view.request.plan.version,
      source_version: view.source.source_version,
    }, null, 2)}</pre></details>
    <ClaimBoundary session={session} />
    <EvidenceReader session={session} entry="inspector" />
  </>;
}

interface Props {
  api: ReturnType<typeof createApiClient>;
  busy: boolean;
  activeExample?: keyof typeof exampleLabels;
  onExample: (example: keyof typeof exampleLabels) => void;
  onSource: (selection: SourceSelection, source: Source, original: Source) => void;
}

export function CandidateSelection({ api, busy, activeExample = 'synthetic', onExample, onSource }: Props) {
  const [caseName, setCaseName] = useState(activeExample);
  const [fixture, setFixture] = useState<SourceCase>('mock');
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [fallback, setFallback] = useState(false);
  const [siteId, setSiteId] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [searchDraft, setSearchDraft] = useState('');
  const [query, setQuery] = useState('');
  const [referenceOpen, setReferenceOpen] = useState(false);
  const matrixOpener = useRef<HTMLButtonElement | null>(null);
  const inspectorHeading = useRef<HTMLHeadingElement>(null);
  const sourceHeading = useRef<HTMLHeadingElement>(null);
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

  return <>
    <section className="card d4-source-layout">
      <p className="eyebrow">후보 자료 조회</p>
      <h2 ref={sourceHeading} tabIndex={-1}>자료의 상태부터 확인하세요</h2>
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
      <p role="status">{status}</p>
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
    </section>
    {inspection && original && source && choices.length > 0 && <><section className="card d4-atlas-layout">
      <div className="d4-atlas-title"><p className="eyebrow">후보 탐색 · 근거 검토</p><h2>어떤 사업지를 더 확인할까요</h2><p className="muted">목록에서 선택하면 오른쪽에 확인된 사실과 주요 미확인이 표시됩니다.</p></div>
      <div className="d4-candidate-list">
        <h3>검토 후보</h3>
        <form className="d4-candidate-search" onSubmit={event => { event.preventDefault(); applySearch(); }}>
          <label>후보명 · 지역 · 사업 유형 검색
            <input type="search" value={searchDraft} disabled={busy} onChange={event => setSearchDraft(event.target.value)} />
          </label>
          <button type="submit" disabled={busy}>검색</button>
          <button type="button" className="secondary" disabled={busy || (!searchDraft && !query)} onClick={resetSearch}>초기화</button>
        </form>
        <p role="status" className="muted">불러온 후보 {choices.length}건{query && ` · 검색 일치 후보 ${matches.length}건`}</p>
        {matches.length === 0 ? <p>검색 조건에 맞는 후보가 없습니다. 검색어를 바꾸거나 초기화하세요.</p> : <>
          <ul aria-label="검토할 사업지">{matches.map(site => <li key={site.site_id}>
            <button type="button" disabled={busy} aria-pressed={site.site_id === siteId} onClick={() => chooseSite(site.site_id)}>
              <strong>{siteName(site)}</strong>
              <span className="d4-list-facts">{candidateFacts(site).map(({ label, value }) => <span key={label}>
                <span className="d4-fact-label">{label}</span><span className="d4-fact-value">{value}</span>
              </span>)}</span>
              <span className="d4-source-caption">자료 기준일 {referenceDates([site])} · {sourceModeLabel(source.mode)}
                {typeof site.fields.site_name?.evidence.source_id === 'string' && ` · 출처 ${site.fields.site_name.evidence.source_id}`}
              </span>
              <span>{site.site_id === siteId ? '선택됨 · 상세 표시 중' : '상세 확인 →'}</span>
            </button>
          </li>)}</ul>
          <p className="muted d4-selection-help">후보를 선택한 뒤 아래에서 가정 분리를 확인하고 연결하세요.</p>
        </>}
      </div>
      {selectedSite && <aside className="d4-inspector" aria-label="선택한 사업지 상세">
        <h3 ref={inspectorHeading} tabIndex={-1}>{siteName(selectedSite)} · 선택한 사업지 상세</h3>
        {matrixReturn && <button type="button" className="secondary" onClick={() => {
          if (matrixOpener.current?.isConnected) { matrixOpener.current.focus(); matrixOpener.current.scrollIntoView({ block: 'center' }); }
        }}>비교표로 돌아가기</button>}
        <div className="d4-inspector-limit"><p className="d4-section-label">현재 확인 범위</p><p className="d4-key-unknown">{atlasPosition(source, selectedSite).description}</p></div>
        <p className="d4-section-label">제공된 후보 정보 · 공식 확인 여부는 근거 참조</p><CandidateFacts site={selectedSite} />
        <details><summary>자료 식별자·원천 판본 상세</summary><p className="muted">사업지 ID {selectedSite.site_id} · 판본 {selectedSite.version} · 원천 {source.mode}/{source.state} · Snapshot {source.snapshot_id}</p></details>
        <p className="muted">행정구 참고 지도는 이 후보의 실제 위치나 공식 정비구역 경계를 나타내지 않습니다.</p>
        <div ref={setReaderOpenerContainer} />
        <details><summary>선택 후보 근거·기준일 자세히 보기</summary>
          <Evidence site={selectedSite} />
        </details>
      </aside>}
      {markers.length > 0
        ? <Suspense fallback={<p role="status">지도를 불러오는 중입니다. 후보 목록에서 계속 선택할 수 있습니다.</p>}>
          <AtlasMap key={source.snapshot_id} markers={markers} selectedSiteId={siteId} disabled={busy} onSelect={chooseSite} />
        </Suspense>
        : matches.length > 0 && <p className="muted">지도에 표시할 위치가 없습니다. 목록에서 후보를 선택하세요.</p>}
      <label><input type="checkbox" checked={confirmed} disabled={busy || !selectedSite} onChange={e => setConfirmed(e.target.checked)} />
        이 자료는 사업지와 근거 확인에 사용하며, 수지 검토의 면적·세대수·가격 등은 별도 가정임을 확인합니다.</label>
      <p className="muted">자료의 수치를 수지 입력에 자동 반영하지 않습니다.</p>
      <button disabled={busy || !confirmed || !selectedSite}
        onClick={() => onSource({
          source_case: inspection.fixture_case, source_snapshot: source.snapshot_id,
          site_id: siteId, use_fallback: fallback, confirm_assumptions: true,
        }, source, original)}>이 사업지로 계획·수지 검토 시작</button>
    </section><section className="card">
      <SourceMatrix key={`${source.mode}:${source.source_version}:${source.snapshot_id}:${fallback}`} source={source} busy={busy} inspectableIds={matchingIds}
        onInspect={(id, opener) => {
          matrixOpener.current = opener; setMatrixReturn(true); chooseSite(id);
          requestAnimationFrame(() => { inspectorHeading.current?.focus(); inspectorHeading.current?.scrollIntoView({ block: 'center' }); });
        }} />
    </section></>}
    <EvidenceReader entry="inspector" source={source ?? undefined}
      candidate={source && selectedSite ? candidateEvidenceContext(source, selectedSite) : null}
      openerContainer={readerOpenerContainer}
      focusFallback={() => inspectorHeading.current ?? sourceHeading.current} />
    <section className="card">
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
    </section>
    <section className="card">
      <p className="eyebrow">01 / ATLAS</p><h2>후보 · 원천</h2>
      <label>계약 Fixture<select value={caseName} disabled={busy} onChange={e => {
        const value = exampleCase.parse(e.target.value);
        if (value in exampleLabels) setCaseName(value as keyof typeof exampleLabels);
      }}>{Object.entries(exampleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <button disabled={busy} onClick={() => onExample(caseName)}>선택 / 새 검토</button>
      <p className="muted">공식 경계·필지 소속 미검증 · Live 수집 비활성</p>
    </section>
  </>;
}

