import { ProjectEvidenceStatus } from './ProjectReviewEvidence';
import { RegionalEvidence } from '../evidence/RegionalEvidence';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, type createApiClient } from '../../api';
import type { MarketLocation } from '../market/geographic-contract';
import type { SourceSelection } from '../../contracts';
import type { Source } from './CandidateSelection';
import type { ReviewEligibility } from './NationwideCatalog';
import { locationLabels, type AtlasProject, type AtlasProjects, type CatalogRecord } from './catalog-contract';
import { loadCatalogMembership } from './parcel-data';
import { evidenceUrl } from '../evidence/evidence-reader';
import { ConstructionObservation, RetainedConstructionEvidence } from '../finance/RetainedConstructionEvidence';
import { displayLabel } from '../../shared/display-label';
import { PfEvidenceSearch, type PfEvidenceApi } from '../finance/PfEvidenceSearch';

const verificationLabels = {
  confirmed_identity_only: '사업지 식별만 확인',
  ambiguous: '사업지 식별 충돌',
  unverified: '미확인',
};

type Membership = Awaited<ReturnType<typeof loadCatalogMembership>>;

function linkedObservation(item: Record<string, unknown>) {
  const obj = (value: unknown): Record<string, unknown> => value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : {};
  const observation = obj(item.observation), provenance = obj(item.provenance), study = obj(provenance.case);
  const parts = [typeof study.name === 'string' ? `사례명: ${study.name}` : '',
    typeof observation.source_site === 'string' ? `원천 사업장: ${observation.source_site}` : '',
    typeof observation.borrower === 'string' ? `원천 차주: ${observation.borrower}` : ''];
  if (Array.isArray(item.official_identifiers)) for (const value of item.official_identifiers) {
    const id = obj(value);
    if (typeof id.authority === 'string' && typeof id.value === 'string') parts.push(`기록 식별자 ${id.authority}: ${id.value}`);
  }
  return parts.filter(Boolean).join(' · ');
}

export type ProjectActions = {
  busy: boolean; connectLock?: string; activeSnapshot?: string; activeSiteId?: string; currentReview?: string;
  onSource: (selection: SourceSelection, source: Source, original: Source) => void;
  onResume?: () => void;
  atlasProjects?: AtlasProjects;
  onLocate?: (project: AtlasProject) => void;
  onGeographicMarket?: (opener: HTMLElement, location: MarketLocation) => void;
  onProjectMarket?: (opener: HTMLElement, source: Source, location?: MarketLocation) => void;
};
export type ProjectApi = Pick<ReturnType<typeof createApiClient>, 'projectSource'> & PfEvidenceApi;
type RegisteredProject = {
  siteId: string; version: string; name: string; facts: ReactNode; provenance: ReactNode;
  market?: (opener: HTMLElement) => void;
  onEligibility?: (state: ReviewEligibility) => void;
};
export function CatalogCandidateDetails({ record, registered, onBack, api, busy, connectLock, activeSnapshot, activeSiteId, currentReview,
  onSource, onResume, onProjectMarket, atlasProjects, onLocate, onGeographicMarket, onOpenCandidate, switchBlocked,
  children }: ProjectActions & {
  record?: CatalogRecord; registered?: RegisteredProject; onBack: () => void; api: ProjectApi;
  onOpenCandidate?: () => void; switchBlocked?: boolean; children?: ReactNode;
}) {
  const catalogId = record?.catalog_id;
  const siteId = registered?.siteId;
  const siteVersion = registered?.version;
  const heading = useRef<HTMLHeadingElement>(null);
  const [membership, setMembership] = useState<Membership>();
  const [failed, setFailed] = useState(false);
  const [lookup, setLookup] = useState<{ source?: Source; error?: 'unavailable' | 'failed' }>({});
  const [extraRegional, setExtraRegional] = useState<{
    items: NonNullable<Source['project_review']>[];
    failedCount: number;
    loading: boolean;
  }>({ items: [], failedCount: 0, loading: false });
  const [adoptSupply, setAdoptSupply] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [retry, setRetry] = useState(0);
  const evidenceCatalogIds = record?.regional_catalog_ids?.length
    ? record.regional_catalog_ids
    : record?.regional_catalog_id ? [record.regional_catalog_id] : [];
  const evidenceCatalogId = evidenceCatalogIds[0] ?? catalogId;
  const [membershipRetry, setMembershipRetry] = useState(0);
  useEffect(() => {
    const request = new AbortController();
    setExtraRegional({ items: [], failedCount: 0, loading: false });
    if (!catalogId && (!siteId || connectLock)) return;
    void api.projectSource(evidenceCatalogId ?? { siteId: siteId! }, request.signal).then(
      reply => {
        if (request.signal.aborted) return;
        const project = reply.response.project_review;
        const linked = project?.regional_evidence?.catalog_id === catalogId &&
          project?.regional_evidence?.identity_relationship.catalog_id === project?.catalog_id;
        const matched = catalogId
          ? project?.catalog_id === catalogId || linked
          : reply.response.records?.some(row => row.site_id === siteId && row.version === siteVersion);
        setLookup(matched ? { source: reply.response } : { error: 'failed' });
        if (matched && evidenceCatalogIds.length > 1) {
          setExtraRegional({ items: [], failedCount: 0, loading: true });
          void Promise.allSettled(evidenceCatalogIds.slice(1).map(async id => {
            const res = await api.projectSource(id, request.signal);
            const item = res.response.project_review;
            if (!item || item.catalog_id !== catalogId ||
                item.regional_evidence?.catalog_id !== id ||
                item.regional_evidence?.identity_relationship.catalog_id !== catalogId) {
              throw new Error('regional_evidence_mismatch');
            }
            return item;
          })).then(results => {
            if (request.signal.aborted) return;
            const items: NonNullable<Source['project_review']>[] = [];
            let failedCount = 0;
            for (const result of results) {
              if (result.status === 'fulfilled') items.push(result.value);
              else failedCount += 1;
            }
            setExtraRegional({ items, failedCount, loading: false });
          });
        }
      },
      error => { if (!request.signal.aborted) setLookup({ error: error instanceof ApiError && error.status === 404
        ? 'unavailable' : 'failed' }); },
    );
    return () => request.abort();
  }, [api, catalogId, evidenceCatalogId, evidenceCatalogIds.join(','), siteId, siteVersion, connectLock, retry]);
  useEffect(() => {
    heading.current?.focus();
    if (!catalogId) return;
    const request = new AbortController();
    void loadCatalogMembership(catalogId, request.signal).then(
      reply => { if (!request.signal.aborted) setMembership(reply); },
      () => { if (!request.signal.aborted) setFailed(true); },
    );
    return () => request.abort();
  }, [catalogId, membershipRetry]);

  const relationships = membership?.mode === 'recorded' ? membership.relationships : [];
  const referenceCount = new Set(relationships.filter(row =>
    row.pnu_identity.status === 'success' && row.reference_overlap?.status === 'success').map(row => row.pnu)).size;
  const official = relationships.filter(row =>
    row.pnu_identity.status === 'success' && row.official_membership.status === 'success');
  const marker = atlasProjects?.projects.find(item => item.record.catalog_id === catalogId);
  const boundaries = atlasProjects?.boundaries.filter(item => item.catalog_id === catalogId) ?? [];
  const source = record?.source_snapshot;
  const sourceName = record?.regional_source ? '지역 정비사업 자료' : '국토교통부 전국 도시정비사업 CSV';
  const sourceUrl = evidenceUrl(typeof record?.regional_source?.source_url === 'string' ? record.regional_source.source_url : source?.url);
  const locationSource = evidenceUrl(marker?.location.source_url);
  const project = lookup.source?.project_review;
  const marketLocation = {
    label: [record?.raw_fields['구역명칭'], marker && locationLabels[marker.location.kind]].filter(Boolean).join(' · '),
    point: marker?.position,
    pnus: marker ? [marker.location.pnu] : undefined,
    region: [record?.raw_fields['시도'], record?.raw_fields['시군구']].filter(Boolean).join(' ').trim(),
  };
  const onEligibility = registered?.onEligibility;
  useEffect(() => {
    if (project) onEligibility?.(project.status === 'catalog_only' ? 'catalog' : 'eligible');
    else if (lookup.error === 'unavailable') onEligibility?.('unavailable');
  }, [lookup.error, onEligibility, project]);
  const isActive = activeSnapshot !== undefined && activeSnapshot === lookup.source?.snapshot_id && activeSiteId === lookup.source?.records?.[0]?.site_id;
  function connect() {
    const selected = lookup.source;
    const site = selected?.records?.[0];
    if (!selected || !site || !project || !confirmed) return;
    onSource({ source_case: 'recorded', catalog_id: project.catalog_id, source_snapshot: selected.snapshot_id,
      site_id: site.site_id, use_fallback: false, confirm_assumptions: true,
      ...(adoptSupply ? { regional_assumptions: ['total_units'] as ['total_units'] } : {}) }, selected, selected);
  }
  return <section className="cv-surface cv-atlas-detail" aria-label="사업지 상세">
    <div className="cv-head-row"><h3 ref={heading} tabIndex={-1}>{record?.raw_fields['구역명칭'] || registered?.name || '이름 미확인 후보'}</h3>
      <button type="button" className="secondary" onClick={onBack}>상세 닫기</button></div>
    <div className="cv-atlas-connection">
      {project ? <>
        <strong>기준일 {project.catalog_date} 사업지 기록으로 검토 가능</strong>
        {project.status === 'catalog_only' && <p className="cv-note-sand">카탈로그 행에서 검토를 시작합니다. 연결된 자료와 초기 입력 범위는 아래에서 확인할 수 있습니다.</p>}
        {isActive ? <button type="button" className="primary" onClick={onResume}>자료 확인 계속</button>
          : connectLock ? <p>{connectLock}</p>
          : onOpenCandidate ? <><button type="button" className="primary" disabled={busy || switchBlocked} onClick={onOpenCandidate}>사업지 검토 열기</button>
            {switchBlocked && !busy && <p>사업수지에서 편집 중인 값을 적용하거나 되돌린 뒤 다시 시도하세요.</p>}</> : <>
            <label className="cv-atlas-confirm"><input type="checkbox" checked={confirmed} disabled={busy}
              onChange={event => setConfirmed(event.target.checked)} /> 기록된 사업지와 검토 자료의 범위를 확인했습니다.</label>
            {project.regional_evidence?.assumptions.total_units && <label className="cv-atlas-confirm">
              <input type="checkbox" checked={adoptSupply} disabled={busy}
                onChange={event => setAdoptSupply(event.target.checked)} /> 공급 {project.regional_evidence.assumptions.total_units.value.toLocaleString('ko-KR')}세대를 분석 가정으로 사용
            </label>}
            <button type="button" className="primary" disabled={busy || !confirmed} onClick={connect}>
              {currentReview ? '이 사업지로 검토 변경' : '이 사업지 검토 시작'}
            </button>
          </>}
      </> : connectLock && !catalogId ? <p>{connectLock}</p> : <p role="status">{lookup.error === 'unavailable' ? '검토 입력 미연결 · 카탈로그 기록과 필지 근거를 열람할 수 있습니다.'
        : lookup.error === 'failed' ? '사업지 검토 자료를 불러오지 못했습니다.' : '검토에 연결할 수 있는 자료를 확인하는 중입니다.'}</p>}
      {lookup.error === 'failed' && <button type="button" onClick={() => { setLookup({}); setRetry(count => count + 1); }}>검토 자료 다시 조회</button>}
    </div>
    {((record && onGeographicMarket) || (lookup.source && onProjectMarket) || registered?.market) && <button type="button" disabled={busy} onClick={event => {
      if (lookup.source?.project_review && onProjectMarket) onProjectMarket(event.currentTarget, lookup.source, record ? marketLocation : undefined);
      else if (record) onGeographicMarket?.(event.currentTarget, marketLocation);
      else registered?.market?.(event.currentTarget);
    }}>이 사업지 시장 근거</button>}
    {registered && <div className="atlas-registered-facts">{registered.facts}{children}
      <details><summary>등록 기록 출처와 기준일</summary>{registered.provenance}</details></div>}
    {record && source && <dl className="cv-project-facts">
      <div><dt>지역</dt><dd>{record?.raw_fields['시도']} {record?.raw_fields['시군구']}</dd></div>
      <div><dt>사업 유형</dt><dd>{displayLabel(record?.raw_fields['사업유형']) || '미확인'}</dd></div>
      <div><dt>원천 기록의 사업 단계</dt><dd>{displayLabel(record.raw_fields['현 사업추진단계']) || '미확인'}</dd></div>
      <div><dt>공급 예정 세대수</dt><dd>{record.households === null ? '미확인' : `${record.households.toLocaleString('ko-KR')}세대`}</dd></div>
      <div><dt>사업시행자</dt><dd>{displayLabel(project?.basic_information?.fields['사업시행자']) ?? '미확인'}</dd></div>
      <div><dt>지도 위치</dt><dd>{marker ? <>
        {locationLabels[marker.location.kind]} · {marker.location.address ?? marker.location.pnu}

        {onLocate && <button type="button" disabled={busy} onClick={() => onLocate(marker)}>지도에서 주변 보기</button>}
      </> : record?.location_state === 'located'
        ? '지도 위치 있음 · 좌표 미조회'
        : record?.location_state === 'unlocated'
          ? '확인 가능한 위치 없음'
          : record?.location_state === 'unknown'
            ? '위치 자료 미조회'
            : atlasProjects?.state === 'ok' && (!atlasProjects.coverage || atlasProjects.coverage.located_rows === atlasProjects.coverage.displayed_rows)
              ? '확인 가능한 위치 없음' : '위치 자료 미조회'}</dd></div>
      {boundaries.length > 0 && <div><dt>참조 경계 기록</dt><dd>{boundaries.map(item =>
        <p key={item.source_edition + item.source_record}>{item.source_edition} · {item.source_record} · 공식 경계 미확인</p>)}
      </dd></div>}
      <div><dt>법적 사업지 면적</dt><dd>{record.legal_site_area ?? '미확인'}</dd></div>
    </dl>}
    {record && source && <details><summary>카탈로그·위치 자료 출처와 판본</summary>
      <dl className="cv-project-facts">
      <div><dt>원천 기록의 사업 단계</dt><dd>{record?.raw_fields['현 사업추진단계']?.trim() || '미확인'}</dd></div>
      <div><dt>원천</dt><dd>{sourceUrl ? <a href={sourceUrl} target="_blank" rel="noopener noreferrer">{sourceName}</a> : sourceName}</dd></div>
      <div><dt>자료 기준일</dt><dd>{source.reference_date}</dd></div>
      <div><dt>카탈로그 검토 상태</dt><dd>{project?.identity_conflict ? '공식 사업 식별 자료 충돌'
        : project?.assessment?.identity?.status === 'verified' ? '공식 기관 사업 기록 연결'
        : verificationLabels[record.verification]}</dd></div>
      <div><dt>검토 근거</dt><dd>{record.review_basis ?? '별도 검토 근거 없음'}</dd></div>
        <div><dt>수집 시각 · 판본</dt><dd>{source.retrieved_at} · {source.sha256}</dd></div>
        {marker && <div><dt>위치 근거</dt><dd>{marker.location.reference_date ?? '기준일 미제공'} · {marker.location.source_edition} · {marker.location.source_record} · 필지 {marker.location.parcel_edition}
          {locationSource && <> · <a href={locationSource} target="_blank" rel="noopener noreferrer">위치 출처</a></>}</dd></div>}
      </dl>
    </details>}
    <section className="atlas-project-evidence" aria-label="사업지 연결 근거"><h4>사업지 연결 근거</h4>
    {project?.assessment && <details><summary>연결 자료 현황 · {Object.values(project.assessment).filter(item =>
      item.status === 'missing' || item.status === 'unavailable').length}개 항목 확인 필요</summary>
      <ProjectEvidenceStatus project={project} compactSources /></details>}
    {project && <RegionalEvidence project={project} />}
    {extraRegional.loading && <p role="status">연결된 추가 지역 근거를 불러오는 중입니다.</p>}
    {extraRegional.items.map(item => <RegionalEvidence key={item.regional_evidence?.catalog_id ?? item.catalog_id} project={item} />)}
    {extraRegional.failedCount > 0 && <p role="status" className="cv-note-sand">
      연결된 지역 근거 {extraRegional.failedCount}건을 불러오지 못했습니다.{' '}
      <button type="button" className="cv-link-button" onClick={() => setRetry(count => count + 1)}>다시 조회</button>
    </p>}
    {project?.identification && <details><summary>연결된 자료 확인 · {project.identification.state === 'ready'
      ? `${project.identification.relationships.length}건` : '조회 불가'}</summary>
      <p>사업지 연결 근거입니다. 후보·참고 자료는 공식 경계나 금융 약정의 확인이 아닙니다.</p>
      <ul>{project.identification.relationships.map((item, i) => <li key={`${item.dataset}:${item.edition}:${item.record_id}:${i}`}>
        {item.dataset} · {({ verified: '공식 확인', supported: '근거 연결', candidate: '후보', ambiguous: '복수 후보',
          conflicting: '충돌', missing: '미연결' } as const)[item.status]} · {item.source_status ?? '상태 미확인'} · {item.edition}
        {linkedObservation(item) && <span> · {linkedObservation(item)}</span>}
      </li>)}</ul></details>}
    {project && <RetainedConstructionEvidence project={project} />}
    {(catalogId || siteId) && <PfEvidenceSearch key={catalogId ?? siteId} api={api} siteId={catalogId ?? siteId} readOnly />}
    {project?.observations?.some(item => ['construction_contract', 'construction_cost_amendment'].includes(item.field)) &&
      <details><summary>검토된 도급 계약·변경 기록</summary>
        {project.observations.filter(item => ['construction_contract', 'construction_cost_amendment'].includes(item.field))
          .map((item, index) => <ConstructionObservation key={item.document_id + ':' + index} item={item} />)}
      </details>}
    {project && <details><summary>인가·고시 관측</summary>
      {project.external_evidence?.approval_state === 'unavailable' && <p>인가·고시 자료를 조회할 수 없습니다.</p>}
      {!project.notices?.length && !project.external_evidence?.approvals.length &&
        project.external_evidence?.approval_state !== 'unavailable' && <p>이 사업지에 연결된 인가·고시 자료가 없습니다.</p>}
      <ul>
        {project.notices?.map(item => <li key={item.document_id + item.edition}>
          <a href={item.source_url} target="_blank" rel="noreferrer">{item.document_id}</a>
          {' · '}{item.authority} · 기록일 {item.reference_date}
          {item.published_on && <> · 공고일 {item.published_on}</>}
          {' · '}{item.status === 'original_obtained' ? '원문 보존' : '내용 미확인'} · {item.edition}
        </li>)}
        {project.external_evidence?.approvals.map((item, index) => <li key={item.document_id + ':' + index}>
          {item.source_url ? <a href={item.source_url} target="_blank" rel="noreferrer">{item.document_id}</a> : item.document_id}
          {' · '}{item.event_type ?? '고시 참조'} · 기록일 {item.reference_date ?? '미확인'} · 공고일 {item.publication_date ?? '미확인'}
          {item.authority && <> · {item.authority}</>}{item.official_project_id && <> · {item.official_project_id}</>}
          {' · '}{item.status} · {item.edition} · {item.limitation}
          {item.source_refs?.filter(ref => ref.method === 'GET' && ref.source_url !== item.source_url && evidenceUrl(ref.source_url))
            .map(ref => <a key={ref.source_event} href={ref.source_url} target="_blank" rel="noreferrer"> 출처 {ref.source_event}</a>)}
        </li>)}
      </ul>
    </details>}
    </section>
    {catalogId && <><p role="status">{failed ? '필지 근거를 조회하지 못했습니다.'
      : !membership ? '필지 근거를 확인하는 중입니다.'
      : referenceCount > 0 ? `참고 경계와 교차한 필지 ${referenceCount}건`
      : '검증된 참고 경계 교차 근거를 확인할 수 없습니다.'}</p>
    {failed && <button type="button" className="cv-link-button" onClick={() => {
      setFailed(false); setMembershipRetry(value => value + 1);
    }}>필지 근거 다시 조회</button>}
    <p>{official.length > 0 ? '공식 소속이 확인된 필지' : project?.official_project_id ? '공식 필지 소속 미확인' : '공식 사업지·필지 소속 미확인'}</p>
    {official.length > 0 && <ul>{official.map(row => <li key={`${row.pnu}:${row.source_version}`}>
      필지번호 {row.pnu} · 근거 판본 {row.source_version}
    </li>)}</ul>}</>}
  </section>;
}
