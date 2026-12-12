import { z } from 'zod';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, type createApiClient } from '../../api';
import type { MarketLocation } from '../market/geographic-contract';
import type { ProjectReview, SourceSelection } from '../../contracts';
import type { Source } from './CandidateSelection';
import type { ReviewEligibility } from './NationwideCatalog';
import { locationLabels, type AtlasProject, type AtlasProjects, type CatalogRecord } from './catalog-contract';
import { loadCatalogMembership } from './parcel-data';
import { evidenceUrl } from '../evidence/evidence-reader';
import { atlasDocuments, atlasNumber, atlasQuantities, atlasSourceUrl, isCatalogSupplySource, readableAtlasSource, relationshipLabel } from './atlas-detail-evidence';
import { displayLabel } from '../../shared/display-label';
import { CvModal } from '../../shared/ui/CvModal';
import type { PfEvidenceApi } from '../finance/PfEvidenceSearch';

type Membership = Awaited<ReturnType<typeof loadCatalogMembership>>;

const evidenceLabels: Record<string, string> = {
  catalog: '사업 기본 정보', identity: '공식 사업지 연결', spatial: '공간 정보', planning: '개발 계획',
  approval: '인허가', legal: '법적 검토 자료', construction: '공사비·도급', finance: '금융', pf: 'PF 공시', market: '시장',
};

function sourceLink(url: unknown, label: string, name?: string) {
  const href = evidenceUrl(typeof url === 'string' ? url : undefined);
  return href ? <a href={href} target="_blank" rel="noopener noreferrer" aria-label={name}>{label}</a> : <>{label}</>;
}

function AtlasObservedDetails({ rows }: { rows: ReturnType<typeof atlasQuantities> }) {
  if (rows.length === 0) return null;
  const groups = [
    { key: 'supply', label: '개발 계획 및 공급 구성' },
    { key: 'area', label: '면적 및 공간 자료' },
  ] as const;
  return <section className="atlas-detail-content" aria-label="사업 상세 정보">
    <h4>사업 상세 정보</h4>
    {groups.map(({ key, label }) => {
      const group = rows.filter(row => row.group === key);
      return group.length > 0 && <section key={key} aria-label={label}>
        <h5>{label}</h5>
        <dl className="atlas-detail-facts atlas-observed-facts">
          {group.map((row, idx) => <div key={idx}>
            <dt>{row.label}</dt>
            <dd>
              <strong>{row.unit === '세대' && Number(row.value) === 0 && row.note !== '인가 계획' && row.note !== '공고 계획'
                ? '원천 0 · 의미 미확인' : `${atlasNumber(row.value)} ${row.unit}`}</strong>
              {row.url && <> · {sourceLink(row.url, '출처 ↗', row.label + ' 출처')}</>}
              <small>{[row.note, row.history, row.date].filter(Boolean).join(' · ')}</small>
            </dd>
          </div>)}
        </dl>
      </section>;
    })}
  </section>;
}

function AtlasRelatedDocuments({ rows }: { rows: ReturnType<typeof atlasDocuments> }) {
  if (rows.length === 0) return null;
  const groups = [
    { key: 'approval', label: '인허가·고시' },
    { key: 'construction', label: '시공·도급' },
    { key: 'finance', label: '금융·PF' },
  ] as const;
  return <section className="atlas-detail-content atlas-detail-related" aria-label="관련 문서">
    <h4>관련 문서</h4>
    {groups.map(({ key, label }) => {
      const group = rows.filter(row => row.group === key);
      return group.length > 0 && <details key={key} className="atlas-related-item">
        <summary>{label} <span>{group.length.toLocaleString('ko-KR')}건</span></summary>
        <ul className="atlas-document-list">{group.map((row, idx) => <li key={idx}>
          <strong>{row.title}</strong>
          <div>{row.date && <time dateTime={row.date}>{row.date}</time>}
            {row.url && <>{row.date && ' · '}{sourceLink(row.url, '원문 ↗')}</>}
            {row.links?.map((link, index) => <span key={link}> · {sourceLink(link, '추가 출처 ' + (index + 1) + ' ↗')}</span>)}
          </div>
          <small>{row.notes.filter(Boolean).join(' · ')}</small>
        </li>)}</ul>
      </details>;
    })}
  </section>;
}

function AtlasEvidenceSummary({ project, hasCatalogSource, hasMarketAction, record, sourceUrl, documentRows, observedRows }: {
  project: ProjectReview; hasCatalogSource: boolean; hasMarketAction: boolean;
  record?: CatalogRecord; sourceUrl: string | null;
  documentRows: ReturnType<typeof atlasDocuments>; observedRows: ReturnType<typeof atlasQuantities>;
}) {
  const entries = Object.entries(project.assessment ?? {});
  const unavailable = entries.filter(([, row]) => row.status === 'unavailable').map(([key]) => evidenceLabels[key] ?? '기타 자료');
  const available = entries.filter(([key, row]) => !['missing', 'unavailable', 'queryable'].includes(row.status) &&
    row.sources.length > 0 && !(key === 'catalog' && hasCatalogSource) && !(key === 'market' && hasMarketAction))
    .map(([key, row]) => ({ key, row, sources: row.sources.filter(item => {
      const href = atlasSourceUrl(item.source_url);
      if (href && documentRows.some(doc => doc.id === item.source_record_id && doc.edition === item.source_version &&
        doc.date === item.reference_date && atlasSourceUrl(doc.url) === href &&
        (doc.hash ?? null) === (item.source_sha256 ?? null))) return false;
      if (href && item.source_record_id !== '공급 예정 세대수' && (key === 'spatial' || key === 'planning') && observedRows.some(observation =>
        observation.label === item.source_record_id && observation.edition === item.source_version &&
        observation.date === item.reference_date && atlasSourceUrl(observation.url) === href &&
        observation.hash === (item.source_sha256 ?? null))) return false;
      if (key === 'identity' && row.status === 'verified' && href &&
        href === atlasSourceUrl(project.registry_identity?.source_url ?? project.identity_url)) return false;
      return !(key === 'planning' && record?.households != null && sourceUrl &&
        isCatalogSupplySource(item, record.source_snapshot, sourceUrl));
    }) })).filter(entry => entry.sources.length > 0);
  return <>
    {available.length > 0 && <details className="atlas-related-item"><summary>자료 유형별 출처</summary>
    {available.map(({ key, row, sources }) => {
      const label = evidenceLabels[key] ?? '기타 자료';
      const seen = new Set<string>();
      const unique = sources.filter(source => {
        if (!source.source_record_id || !source.source_version) return true;
        const identity = JSON.stringify([source.source_record_id, source.source_version, source.source_sha256,
          source.reference_date, atlasSourceUrl(source.source_url), source.relationship, source.source_id, source.parcel_edition]);
        if (seen.has(identity)) return false;
        seen.add(identity);
        return true;
      });
      const visible = unique.filter(source => evidenceUrl(source.source_url) || readableAtlasSource(source.source_record_id));
      const withoutLink = unique.filter(source => !evidenceUrl(source.source_url) && !readableAtlasSource(source.source_record_id));
      const counts = new Map<string, number>();
      for (const source of withoutLink) {
        const status = relationshipLabel(source.relationship);
        counts.set(status, (counts.get(status) ?? 0) + 1);
      }
      return <details key={key} className="atlas-related-item">
        <summary>{label}{key === 'spatial' ? ' 출처' : ''}
          {row.status === 'reference' && <span> · 참고 자료</span>}
          {row.status === 'observed' && <span> · 기록 자료</span>}
        </summary>
        {visible.length > 0 && <ul>{visible.map((source, index) => <li key={index}>
          {sourceLink(source.source_url, readableAtlasSource(source.source_record_id) ?? `${label} 원문`)}
          {source.reference_date && <> · {source.reference_date}</>}
          {source.relationship === 'candidate' && <> · 연결 후보</>}
          {source.relationship === 'ambiguous' && <> · 복수 후보</>}
          {source.relationship === 'conflicting' && <> · 연결 충돌</>}
        </li>)}</ul>}
        {counts.size > 0 && <p className="atlas-detail-muted">원문 링크 없는 근거 기록: {Array.from(counts, ([status, count]) => `${status} ${count.toLocaleString('ko-KR')}건`).join(' · ')}</p>}
      </details>;
    })}
    </details>}
    {unavailable.length > 0 && <p role="status">{[...new Set(unavailable)].join(' · ')} 자료 조회 불가</p>}
  </>;
}

const projectSpatialSchema = z.object({
  catalog_id: z.string(),
  catalog_edition: z.string(),
  state: z.enum(['ready', 'unavailable', 'project_unavailable', 'location_unavailable']),
  location: z.object({ pnu: z.string().nullish() }).optional(),
  boundary_state: z.string().optional(),
  boundary: z.object({ area_m2: z.number() }).optional(),
  parcels: z.object({
    state: z.string(),
    observed_count: z.number().optional(),
    intersection_area_sum_m2: z.number().optional(),
  }).optional(),
  zoning: z.object({
    state: z.string(),
    scope: z.enum(['reference_boundary', 'reference_parcel', 'reference_point']),
    classifications: z.array(z.string()).optional(),
  }).optional(),
});

function ProjectSpatialFacts({ catalogId, hasMarker }: { catalogId: string; hasMarker: boolean }) {
  const [result, setResult] = useState<z.infer<typeof projectSpatialSchema>>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const request = new AbortController();
    const query = new URLSearchParams({ catalog_id: catalogId });
    void fetch('/api/atlas/project-spatial-evidence?' + query, { signal: request.signal }).then(async response => {
      if (!response.ok) throw new Error('project_spatial_unavailable');
      const evidence = projectSpatialSchema.parse(await response.json());
      if (evidence.catalog_id !== catalogId || evidence.catalog_edition !== catalogId.slice(0, catalogId.lastIndexOf(':'))) {
        throw new Error('project_spatial_mismatch');
      }
      if (!request.signal.aborted) setResult(evidence);
    }).catch(() => { if (!request.signal.aborted) setFailed(true); });
    return () => request.abort();
  }, [catalogId]);

  if (failed || result?.state === 'unavailable' || result?.state === 'project_unavailable') {
    return <p role="status">참고 공간 정보를 조회할 수 없습니다.</p>;
  }
  if (!result) return <p role="status">참고 공간 정보 조회 중</p>;
  if (result.state === 'location_unavailable') return <p role="status">참고 공간 조회에 사용할 대표 위치가 없습니다.</p>;
  const { boundary, parcels, zoning } = result;
  const pnu = hasMarker ? null : result.location?.pnu;
  const scope = zoning?.scope === 'reference_parcel' ? '위치 기준 필지' : '대표 위치';
  const zoningLabels = zoning?.classifications?.join(' · ');
  const area = (value: number) => value.toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + ' ㎡';
  return <>
    {(pnu || boundary || zoningLabels) && <dl className="cv-project-facts atlas-detail-facts">
      {pnu && <div><dt>위치 기준 필지 (PNU)</dt><dd>{pnu}</dd></div>}
      {boundary && <div><dt>참고 구역 면적</dt><dd>{area(boundary.area_m2)}</dd></div>}
      {parcels?.observed_count != null && <div><dt>조회된 교차 필지</dt><dd>{parcels.observed_count.toLocaleString('ko-KR')}개</dd></div>}
      {parcels?.intersection_area_sum_m2 != null && <div><dt>필지 교차 면적 합계</dt><dd>{area(parcels.intersection_area_sum_m2)}</dd></div>}
      {zoningLabels && <div><dt>용도지역{!boundary && (' · ' + scope + ' 기준')}</dt><dd>{zoningLabels}</dd></div>}
    </dl>}
    {boundary && <p className="atlas-detail-muted">참고 경계 기준 · 공식 사업구역 미확인</p>}
    {result.boundary_state === 'no_observed_intersection' && !zoningLabels &&
      <p className="atlas-detail-muted">저장된 자료에서 참고 경계 교차가 관측되지 않았습니다.</p>}
    {result.boundary_state === 'ambiguous' && <p className="atlas-detail-muted">참고 경계 후보가 여러 개여서 {scope} 기준으로 조회했습니다.</p>}
    {['unavailable', 'invalid_boundary', 'boundary_limit'].includes(result.boundary_state ?? '') &&
      <p role="status">참고 경계를 확인할 수 없어 {scope} 기준으로 조회했습니다.</p>}
    {parcels && parcels.state !== 'ok' && <p role="status">{parcels.state === 'partial'
      ? '교차 필지 집계는 조회된 자료 기준이며 전체 범위는 확인되지 않았습니다.'
      : '참고 경계의 교차 필지를 집계할 수 없습니다.'}</p>}
    {zoning?.state === 'partial' && <p role="status">용도지역 자료의 일부 범위가 확인되지 않았습니다.</p>}
    {zoning?.state === 'unavailable' && <p role="status">용도지역을 조회할 수 없습니다.</p>}
  </>;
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
  const [spatialCatalogId, setSpatialCatalogId] = useState<string>();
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
  const [confirmOpen, setConfirmOpen] = useState(false);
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
  const sourceName = record?.regional_source ? '지역 정비사업 자료' : '국토교통부';
  const sourceUrl = evidenceUrl(typeof record?.regional_source?.source_url === 'string' ? record.regional_source.source_url : source?.url);
  const locationSource = evidenceUrl(marker?.location.source_url);
  const project = lookup.source?.project_review;
  const plannedSupply = record?.households != null && record.households > 0 ? record.households : undefined;
  const stageLabel = displayLabel(record?.raw_fields['현 사업추진단계']);
  const implementer = displayLabel(project?.basic_information?.fields['사업시행자']);
  const documentRows = project ? atlasDocuments(project) : [];
  const observedRows = project ? atlasQuantities(project, extraRegional.items, !record || plannedSupply === undefined ? undefined : {
    value: plannedSupply, date: source?.reference_date, url: atlasSourceUrl(sourceUrl),
    edition: source?.edition_id, hash: source?.sha256, catalogId: record.catalog_id,
    regionalRecordId: record.regional_record_id,
  }) : [];
  const hasMarketAction = !!((record && onGeographicMarket) || (lookup.source && onProjectMarket) || registered?.market);
  const marketLocation = {
    label: record?.raw_fields['구역명칭'] ?? '',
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
    if (!selected || !site || !project) return;
    setConfirmOpen(false);
    onSource({ source_case: 'recorded', catalog_id: project.catalog_id, source_snapshot: selected.snapshot_id,
      site_id: site.site_id, use_fallback: false, confirm_assumptions: true,
      ...(adoptSupply ? { regional_assumptions: ['total_units'] as ['total_units'] } : {}) }, selected, selected);
  }
  const reviewButton = project && (isActive
    ? <button type="button" className="primary" onClick={onResume}>자료 확인 계속</button>
    : connectLock ? null
    : onOpenCandidate ? <button type="button" className="primary" disabled={busy || switchBlocked} onClick={onOpenCandidate}>사업지 검토</button>
    : <button type="button" className="primary" disabled={busy} onClick={() => setConfirmOpen(true)}>
        {currentReview ? '이 사업지로 검토 변경' : '이 사업지 검토 시작'}
      </button>);
  return <section className="cv-surface cv-atlas-detail atlas-project-detail" aria-label="사업지 상세">
    <header className="atlas-detail-header">
      <div className="cv-head-row"><h3 ref={heading} tabIndex={-1}>{record?.raw_fields['구역명칭'] || registered?.name || '이름 미확인 후보'}</h3>
        <button type="button" className="secondary atlas-detail-close" aria-label="상세 닫기" onClick={onBack}>×</button></div>
      {record && <>
        <p className="atlas-detail-region">{marketLocation.region || '지역 미확인'}</p>
        <div className="atlas-detail-tags">
          {displayLabel(record.raw_fields['사업유형']) && <span>{displayLabel(record.raw_fields['사업유형'])}</span>}
          {stageLabel && <span>{stageLabel}</span>}
        </div>
      </>}
    </header>
    <div className="atlas-detail-actions">
      {reviewButton}
      {hasMarketAction && <button type="button" className="secondary" disabled={busy} onClick={event => {
        if (lookup.source?.project_review && onProjectMarket) onProjectMarket(event.currentTarget, lookup.source, record ? marketLocation : undefined);
        else if (record) onGeographicMarket?.(event.currentTarget, marketLocation);
        else registered?.market?.(event.currentTarget);
      }}>시장 분석</button>}
    </div>
    <div className="atlas-detail-feedback">
      {project ? <>
        {!isActive && connectLock && <p>{connectLock}</p>}
        {!isActive && !connectLock && onOpenCandidate && switchBlocked && !busy && <p>사업수지에서 편집 중인 값을 적용하거나 되돌린 뒤 다시 시도하세요.</p>}
        {!isActive && !connectLock && !onOpenCandidate && <CvModal open={confirmOpen} onClose={() => setConfirmOpen(false)}
          title={currentReview ? '이 사업지로 검토를 바꿀까요?' : '이 사업지로 검토를 시작할까요?'} className="atlas-start-confirm">
          <p>검토는 기록된 사업지 자료와 카탈로그에 있는 범위 안에서 진행합니다. 자료에 없는 값은 자료 확인·물량 편집 단계에서 직접 입력하며, 입력한 값은 가정으로 표시됩니다.</p>
          {currentReview && <p className="cv-tech">현재 검토({currentReview})는 이 사업지 검토로 바뀝니다. 보관하지 않은 검토는 이 탭에만 남습니다.</p>}
          {project.regional_evidence?.assumptions.total_units && <label className="cv-atlas-confirm">
            <input type="checkbox" checked={adoptSupply} disabled={busy}
              onChange={event => setAdoptSupply(event.target.checked)} /> 공급 {project.regional_evidence.assumptions.total_units.value.toLocaleString('ko-KR')}세대를 분석 가정으로 사용
          </label>}
          <div className="cv-review-actions">
            <button type="button" className="secondary" onClick={() => setConfirmOpen(false)}>취소</button>
            <button type="button" className="primary" disabled={busy} onClick={connect}>확인하고 검토 시작</button>
          </div>
        </CvModal>}
      </> : connectLock && !catalogId ? <p>{connectLock}</p> : lookup.error !== 'unavailable' && <p role="status">{lookup.error === 'failed'
        ? '사업지 검토 자료를 불러오지 못했습니다.' : '검토에 연결할 수 있는 자료를 확인하는 중입니다.'}</p>}
      {lookup.error === 'failed' && <button type="button" onClick={() => { setLookup({}); setRetry(count => count + 1); }}>검토 자료 다시 조회</button>}
    </div>
    {registered?.facts && <div className="atlas-registered-facts">{registered.facts}</div>}
    {record && source && <section className="atlas-detail-overview" aria-label="사업 개요">
      <h4>사업 개요</h4>
      {plannedSupply !== undefined && <div className="atlas-detail-supply">
        <span className="atlas-detail-muted">공급 예정 세대수</span>
        <div className="atlas-detail-supply-line">
          <div><strong>{plannedSupply.toLocaleString('ko-KR')}</strong><span> 세대</span></div>
          {sourceUrl && sourceLink(sourceUrl, '출처 ↗')}
        </div>
      </div>}
      <dl className="cv-project-facts atlas-detail-facts">
      {implementer && <div><dt>사업시행자</dt><dd>{implementer}</dd></div>}
      <div><dt>지도 위치</dt><dd>{marker ? <>
        {locationLabels[marker.location.kind]}
        {marker.location.address && !/^\d{19}$/.test(marker.location.address.trim()) && <> · {marker.location.address}</>}
        {locationSource && <> · {sourceLink(locationSource, '출처')}</>}

        {onLocate && <button type="button" disabled={busy} onClick={() => onLocate(marker)}>지도 보기</button>}
      </> : record?.location_state === 'located'
        ? '지도 위치 있음 · 좌표 미조회'
        : record?.location_state === 'unlocated'
          ? '확인 가능한 위치 없음'
          : record?.location_state === 'unknown'
            ? '위치 자료 미조회'
            : atlasProjects?.state === 'ok' && (!atlasProjects.coverage || atlasProjects.coverage.located_rows === atlasProjects.coverage.displayed_rows)
              ? '확인 가능한 위치 없음' : '위치 자료 미조회'}</dd></div>
      {boundaries.length > 0 && <div><dt>참고 경계</dt><dd>참고 경계 {boundaries.length}건 · 공식 경계 미확인</dd></div>}
      {record.legal_site_area != null && <div><dt>법적 사업지 면적</dt><dd>{record.legal_site_area}</dd></div>}
      </dl>
      <p className="atlas-detail-source">{sourceLink(sourceUrl, sourceName + (sourceUrl ? ' ↗' : ''))}{source.reference_date && <> · {source.reference_date.replace(/-/g, '.')} 기준</>}</p>
    </section>}
    <AtlasObservedDetails rows={observedRows} />
    <AtlasRelatedDocuments rows={documentRows} />
    {(project || registered || record?.households === 0 || lookup.error === 'unavailable') &&
      <details className="atlas-related-item atlas-detail-support"><summary>출처 및 상세 근거</summary>
    {record?.households === 0 && <p>카탈로그의 공급 예정 세대수 원천값은 0이며 실제 공급량은 확인되지 않았습니다.</p>}
    {lookup.error === 'unavailable' && <p>검토에 연결된 자료를 조회할 수 없습니다.</p>}
    {project && <p role={project.identity_conflict ? 'status' : undefined}>
      {project.identity_conflict ? '공식 사업지 식별 자료가 일치하지 않습니다.'
        : project.registry_identity || (project.official_project_id && project.assessment?.identity?.status === 'verified')
          ? '공식 사업지 연결 확인' : '공식 사업지 연결 미확인'}
      {!project.identity_conflict && evidenceUrl(project.registry_identity?.source_url ?? project.identity_url) &&
        <> · {sourceLink(project.registry_identity?.source_url ?? project.identity_url, '공식 연결 출처 ↗')}</>}
    </p>}
    {extraRegional.loading && <p role="status">연결된 추가 지역 근거를 불러오는 중입니다.</p>}
    {extraRegional.failedCount > 0 && <p role="status" className="cv-note-sand">
      연결된 지역 근거 {extraRegional.failedCount}건을 불러오지 못했습니다.{' '}
      <button type="button" className="cv-link-button" onClick={() => setRetry(count => count + 1)}>다시 조회</button>
    </p>}
    {project?.identification?.state === 'unavailable' && <p role="status">사업지 연결 자료 조회 불가</p>}
    {project?.identification?.relationships.some(item => item.status === 'ambiguous' || item.status === 'conflicting') &&
      <p role="status">일부 사업지 연결 근거에 추가 확인이 필요합니다.</p>}
    {project && <AtlasEvidenceSummary project={project} hasCatalogSource={!!(record && sourceUrl)}
      hasMarketAction={hasMarketAction} record={record} sourceUrl={sourceUrl} documentRows={documentRows} observedRows={observedRows} />}
    {project?.external_evidence?.contract_state === 'unavailable' && project.assessment?.construction?.status !== 'unavailable' &&
      <p role="status">도급 공시 조회 불가</p>}
    {project?.external_evidence?.approval_state === 'unavailable' && project.assessment?.approval?.status !== 'unavailable' &&
      <p role="status">인허가 자료 조회 불가</p>}
    {registered && (registered.provenance || children) && <details className="atlas-related-item">
      <summary>등록 자료 출처 및 상세 근거</summary>
      {registered.provenance}
      {children}
    </details>}
    </details>}
    {catalogId && <details className="atlas-detail-spatial" onToggle={event => {
      if (event.currentTarget.open) setSpatialCatalogId(catalogId);
    }}><summary>공간 정보</summary>
      {spatialCatalogId === catalogId && <ProjectSpatialFacts key={catalogId} catalogId={catalogId} hasMarker={!!marker} />}
      {marker && <dl className="cv-project-facts atlas-detail-facts">
        <div><dt>위치 기준 필지 (PNU)</dt><dd>{marker.location.pnu}</dd></div>
      </dl>}
      {marker && <p className="atlas-detail-muted">지도 위치를 찾는 데 사용한 필지이며, 전체 사업구역을 의미하지 않습니다.</p>}
      <p role="status">{failed ? '기록된 사업지·필지 관계 조회 실패' : !membership ? '기록된 사업지·필지 관계 확인 중'
        : referenceCount > 0 ? `기록된 참고 경계 교차 필지 ${referenceCount}건 · 공식 소속과 별개` : '기록된 참고 경계 교차 관계 없음'}</p>
      {failed && <button type="button" className="cv-link-button" onClick={() => {
        setFailed(false); setMembershipRetry(value => value + 1);
      }}>다시 조회</button>}
      {!failed && membership && <p>{official.length > 0 ? `공식 소속 확인 필지 ${official.length}건` : '공식 사업지·필지 소속 미확인'}</p>}
      {official.length > 0 && <ul>{official.map(row => <li key={`${row.pnu}:${row.source_version}`}>{row.pnu}</li>)}</ul>}
    </details>}
  </section>;
}
