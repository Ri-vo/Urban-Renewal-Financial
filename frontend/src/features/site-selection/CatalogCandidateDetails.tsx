import { useEffect, useRef, useState } from 'react';
import { ApiError, type createApiClient } from '../../api';
import type { MarketLocation } from '../market/geographic-contract';
import type { SourceSelection } from '../../contracts';
import type { Source } from './CandidateSelection';
import { locationLabels, type AtlasProject, type AtlasProjects, type CatalogRecord } from './catalog-contract';
import { loadCatalogMembership } from './parcel-data';
import { evidenceUrl } from '../evidence/evidence-reader';
import { ConstructionObservation, RetainedConstructionEvidence } from '../finance/RetainedConstructionEvidence';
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
  busy: boolean; connectLock?: string; activeSnapshot?: string; currentReview?: string;
  onSource: (selection: SourceSelection, source: Source, original: Source) => void;
  onResume?: () => void;
  atlasProjects?: AtlasProjects;
  onLocate?: (project: AtlasProject) => void;
  onGeographicMarket?: (opener: HTMLElement, location: MarketLocation) => void;
  onProjectMarket?: (opener: HTMLElement, source: Source) => void;
};
export type ProjectApi = Pick<ReturnType<typeof createApiClient>, 'projectSource'> & PfEvidenceApi;
export function CatalogCandidateDetails({ record, onBack, api, busy, connectLock, activeSnapshot, currentReview,
  onSource, onResume, onProjectMarket, atlasProjects, onLocate, onGeographicMarket }: ProjectActions & { record: CatalogRecord; onBack: () => void; api: ProjectApi }) {
  const heading = useRef<HTMLHeadingElement>(null);
  const [membership, setMembership] = useState<Membership>();
  const [failed, setFailed] = useState(false);
  const [lookup, setLookup] = useState<{ source?: Source; error?: 'unavailable' | 'failed' }>({});
  const [confirmed, setConfirmed] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const request = new AbortController();
    void api.projectSource(record.catalog_id, request.signal).then(
      reply => { if (!request.signal.aborted) setLookup({ source: reply.response }); },
      error => { if (!request.signal.aborted) setLookup({ error: error instanceof ApiError && error.status === 404
        ? 'unavailable' : 'failed' }); },
    );
    return () => request.abort();
  }, [api, record.catalog_id, retry]);
  useEffect(() => {
    heading.current?.focus();
    const request = new AbortController();
    void loadCatalogMembership(record.catalog_id, request.signal).then(
      reply => { if (!request.signal.aborted) setMembership(reply); },
      () => { if (!request.signal.aborted) setFailed(true); },
    );
    return () => request.abort();
  }, [record.catalog_id]);

  const relationships = membership?.mode === 'recorded' ? membership.relationships : [];
  const referenceCount = new Set(relationships.filter(row =>
    row.pnu_identity.status === 'success' && row.reference_overlap?.status === 'success').map(row => row.pnu)).size;
  const official = relationships.filter(row =>
    row.pnu_identity.status === 'success' && row.official_membership.status === 'success');
  const marker = atlasProjects?.projects.find(item => item.record.catalog_id === record.catalog_id);
  const boundaries = atlasProjects?.boundaries.filter(item => item.catalog_id === record.catalog_id) ?? [];
  const source = record.source_snapshot;
  const locationSource = evidenceUrl(marker?.location.source_url);
  const project = lookup.source?.project_review;
  const isActive = activeSnapshot !== undefined && activeSnapshot === lookup.source?.snapshot_id;
  function connect() {
    const selected = lookup.source;
    const site = selected?.records?.[0];
    if (!selected || !site || !project || !confirmed) return;
    onSource({ source_case: 'recorded', catalog_id: project.catalog_id, source_snapshot: selected.snapshot_id,
      site_id: site.site_id, use_fallback: false, confirm_assumptions: true }, selected, selected);
  }
  return <section className="cv-surface cv-atlas-detail" aria-label="전국 카탈로그 후보 상세">
    <div className="cv-head-row"><h3 ref={heading} tabIndex={-1}>{record.raw_fields['구역명칭']}</h3>
      <button type="button" className="secondary" onClick={onBack}>목록으로 돌아가기</button></div>
    <div className="cv-atlas-connection">
      {project ? <>
        <strong>{project.status === 'partial' ? '부분 자료로 검토 가능' : '카탈로그 정보로 검토 가능'}</strong>
        <p>{project.status === 'partial' ? '정비사업 검토에서 연결된 근거를 확인할 수 있습니다.'
          : '상세 근거가 등록되지 않았습니다. 개발안과 사업수지 항목은 미입력으로 시작합니다.'}</p>
        {isActive ? <button type="button" className="primary" onClick={onResume}>자료 확인 계속</button>
          : connectLock ? <p>{connectLock}</p> : <>
            <label className="cv-atlas-confirm"><input type="checkbox" checked={confirmed} disabled={busy}
              onChange={event => setConfirmed(event.target.checked)} /> 기록된 사업지와 검토 자료의 범위를 확인했습니다.</label>
            <button type="button" className="primary" disabled={busy || !confirmed} onClick={connect}>
              {currentReview ? '이 사업지로 검토 변경' : '이 사업지 검토 시작'}
            </button>
          </>}
        {lookup.source && onProjectMarket && <button type="button" onClick={event => {
          if (lookup.source) onProjectMarket(event.currentTarget, lookup.source);
        }}>이 사업지 시장 근거</button>}
      </> : <p role="status">{lookup.error === 'unavailable' ? '검토 입력 미연결 · 카탈로그 기록과 필지 근거를 열람할 수 있습니다.'
        : lookup.error === 'failed' ? '사업지 검토 자료를 불러오지 못했습니다.' : '검토에 연결할 수 있는 자료를 확인하는 중입니다.'}</p>}
      {lookup.error === 'failed' && <button type="button" onClick={() => { setLookup({}); setRetry(count => count + 1); }}>검토 자료 다시 조회</button>}
    </div>
    {onGeographicMarket && <button type="button" disabled={busy} onClick={event => onGeographicMarket(event.currentTarget, {
      label: [record.raw_fields['구역명칭'], marker && locationLabels[marker.location.kind]].filter(Boolean).join(' · '),
      point: marker?.position,
      region: [record.raw_fields['시도'], record.raw_fields['시군구']].join(' ').trim(),
    })}>위치·지역 시장 분석</button>}
    <dl className="cv-project-facts">
      <div><dt>지역</dt><dd>{record.raw_fields['시도']} {record.raw_fields['시군구']}</dd></div>
      <div><dt>사업 유형</dt><dd>{record.raw_fields['사업유형']?.trim() || '미확인'}</dd></div>
      <div><dt>원천 기록의 사업 단계</dt><dd>{record.raw_fields['현 사업추진단계']?.trim() || '미확인'}</dd></div>
      <div><dt>원천</dt><dd>{evidenceUrl(source.url) ? <a href={evidenceUrl(source.url)!} target="_blank" rel="noopener noreferrer">국토교통부 전국 도시정비사업 CSV</a> : '국토교통부 전국 도시정비사업 CSV'}</dd></div>
      <div><dt>자료 기준일</dt><dd>{source.reference_date}</dd></div>
      <div><dt>카탈로그 검토 상태</dt><dd>{project?.official_project_id ? (evidenceUrl(project.identity_url) ? <a href={evidenceUrl(project.identity_url)!} target="_blank" rel="noopener noreferrer">공식 사업지 기록 연결</a> : '공식 사업지 기록 연결') : verificationLabels[record.verification]}</dd></div>
      <div><dt>검토 근거</dt><dd>{record.review_basis ?? '별도 검토 근거 없음'}</dd></div>
      <div><dt>공급 예정 세대수</dt><dd>{record.households === null ? '미확인' : `${record.households.toLocaleString('ko-KR')}세대`}</dd></div>
      <div><dt>사업시행자</dt><dd>{project?.basic_information?.fields['사업시행자'] ?? '미확인'}</dd></div>
      <div><dt>지도 위치</dt><dd>{marker ? <>
        {locationLabels[marker.location.kind]} · {marker.location.address ?? marker.location.pnu}
        {marker.location.reference_date && <> · {marker.location.reference_date}</>}
        {locationSource && <> · <a href={locationSource} target="_blank" rel="noopener noreferrer">위치 출처</a></>}
        <p className="cv-small">위치 근거 {marker.location.source_edition} · 필지 판본 {marker.location.parcel_edition}</p>
        {onLocate && <button type="button" disabled={busy} onClick={() => onLocate(marker)}>지도에서 주변 보기</button>}
      </> : atlasProjects?.state === 'ok' ? '확인 가능한 위치 없음' : '위치 자료 미조회'}</dd></div>
      {boundaries.length > 0 && <div><dt>참조 경계 기록</dt><dd>{boundaries.map(item =>
        <p key={item.source_edition + item.source_record}>{item.source_edition} · {item.source_record} · 공식 경계 미확인</p>)}
      </dd></div>}
      <div><dt>법적 사업지 면적</dt><dd>{record.legal_site_area ?? '미확인'}</dd></div>
    </dl>

    {project?.identification && <details><summary>연결된 자료 확인 · {project.identification.state === 'ready'
      ? `${project.identification.relationships.length}건` : '조회 불가'}</summary>
      <p>사업지 연결 근거입니다. 후보·참고 자료는 공식 경계나 금융 약정의 확인이 아닙니다.</p>
      {project.data_availability && <p>기본 정보: 사용 가능 · 공간: {project.data_availability.spatial === 'available' ? '자료 있음' : project.data_availability.spatial === 'reference' ? '참고 자료' : '미확인'} · 계획: {project.data_availability.planning === 'available' ? '자료 있음' : '미확인'} · 금융 근거: {project.data_availability.financial_evidence === 'available' ? '자료 있음' : project.data_availability.financial_evidence === 'reference' ? '참고 자료' : '미확인'}</p>}
      <ul>{project.identification.relationships.map((item, i) => <li key={`${item.dataset}:${item.edition}:${item.record_id}:${i}`}>
        {item.dataset} · {({ verified: '공식 확인', supported: '근거 연결', candidate: '후보', ambiguous: '복수 후보',
          conflicting: '충돌', missing: '미연결' } as const)[item.status]} · {item.source_status ?? '상태 미확인'} · {item.edition}
        {linkedObservation(item) && <span> · {linkedObservation(item)}</span>}
      </li>)}</ul></details>}
    {project && <RetainedConstructionEvidence project={project} />}
    <PfEvidenceSearch key={record.catalog_id} api={api} siteId={record.catalog_id} readOnly disabled={false} />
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
    <p role="status">{failed ? '필지 근거를 조회하지 못했습니다.'
      : !membership ? '필지 근거를 확인하는 중입니다.'
      : referenceCount > 0 ? `참고 경계와 교차한 필지 ${referenceCount}건`
      : '검증된 참고 경계 교차 근거를 확인할 수 없습니다.'}</p>
    <p>{official.length > 0 ? '공식 소속이 확인된 필지' : project?.official_project_id ? '공식 필지 소속 미확인' : '공식 사업지·필지 소속 미확인'}</p>
    {official.length > 0 && <ul>{official.map(row => <li key={`${row.pnu}:${row.source_version}`}>
      필지번호 {row.pnu} · 근거 판본 {row.source_version}
    </li>)}</ul>}
    <p>현재 사업 상태와 경제성은 미확인입니다.</p>
  </section>;
}
