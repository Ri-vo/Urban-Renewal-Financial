import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, type createApiClient } from '../../api';
import type { MarketLocation } from '../market/geographic-contract';
import type { ProjectReview, SourceSelection } from '../../contracts';
import type { Source } from './CandidateSelection';
import type { ReviewEligibility } from './NationwideCatalog';
import { locationLabels, type AtlasProject, type AtlasProjects, type CatalogRecord } from './catalog-contract';
import { loadCatalogMembership } from './parcel-data';
import { evidenceUrl } from '../evidence/evidence-reader';
import { displayLabel } from '../../shared/display-label';
import type { PfEvidenceApi } from '../finance/PfEvidenceSearch';

type Membership = Awaited<ReturnType<typeof loadCatalogMembership>>;

const evidenceLabels: Record<string, string> = {
  catalog: '사업 기본 정보', identity: '공식 사업지 연결', spatial: '공간 정보', planning: '개발 계획',
  approval: '인허가', legal: '법적 검토 자료', construction: '공사비·도급', finance: '금융', pf: 'PF 공시', market: '시장',
};

function sourceLink(url: unknown, label: string) {
  const href = evidenceUrl(typeof url === 'string' ? url : undefined);
  return href ? <a href={href} target="_blank" rel="noopener noreferrer">{label}</a> : <>{label}</>;
}

// Presentation only: keep meaningful document names and hide known technical identifiers.
function readableSourceName(value?: string) {
  const label = value?.trim();
  if (!label || /^(?:gocheok-control:|seoul:OA-|kind:|molit:)/i.test(label) ||
      /^S\d+$/i.test(label) || /^\d{8,}(?:[A-Z]\d*)?$/i.test(label) ||
      /^[a-f0-9]{32,}$/i.test(label) || label.length > 100) return null;
  return label;
}

function RegionalSummary({ project }: { project: ProjectReview }) {
  const evidence = project.regional_evidence;
  if (!evidence) return null;
  const labels: Record<string, string> = { area_m2: '면적', bcr_percent: '건폐율', far_percent: '용적률', households: '공급 세대수' };
  const semantics: Record<string, string> = {
    redevelopment_zone_area: '정비구역 면적', zone_or_site_area_unspecified: '구역·대지 범위 미확인',
    source_area_definition_unverified: '면적 정의 미확인', reference_far: '기준 용적률',
    new_build_far: '신축 용적률', project_implementation_households: '사업시행 세대수',
    planned_supply_total: '건립 계획 총합', planned_supply: '공급계획',
    source_households_definition_unverified: '세대수 정의 미확인',
  };
  const fields = Object.entries(evidence.fields).filter(([key, field]) =>
    labels[key] && field.value != null && ['observed', 'explicit_zero', 'ambiguous'].includes(field.status));
  if (!fields.length) return null;
  return <details><summary>지역 사업 자료</summary>
    <dl className="cv-project-facts">{fields.map(([key, field]) => <div key={key}>
      <dt>{labels[key]}</dt><dd>{field.value} {field.unit === 'm2' ? '㎡' : field.unit === 'percent' ? '%' : field.unit === 'households' ? '세대' : ''}
        {field.semantic && <> · {semantics[field.semantic] ?? '정의 미확인'}</>}
        {field.status !== 'observed' && <> · 의미 확인 필요</>}</dd>
    </div>)}</dl>
    <p>{sourceLink(evidence.source.source_url, '원천 자료')}{evidence.source.reference_date && <> · 기준 {evidence.source.reference_date}</>}</p>
  </details>;
}

function AtlasEvidenceSummary({ project, hasCatalogSource, hasMarketAction, hasConstruction, hasApprovals, record, sourceUrl }: {
  project: ProjectReview; hasCatalogSource: boolean; hasMarketAction: boolean; hasConstruction: boolean; hasApprovals: boolean;
  record?: CatalogRecord; sourceUrl: string | null;
}) {
  const entries = Object.entries(project.assessment ?? {});
  const missing = entries.filter(([, row]) => row.status === 'missing').map(([key]) => evidenceLabels[key] ?? '기타 자료');
  const unavailable = entries.filter(([, row]) => row.status === 'unavailable').map(([key]) => evidenceLabels[key] ?? '기타 자료');
  const available = entries.filter(([key, row]) => !['missing', 'unavailable', 'queryable'].includes(row.status) &&
    row.sources.length > 0 && !(key === 'catalog' && hasCatalogSource) && !(key === 'market' && hasMarketAction) &&
    !(key === 'construction' && hasConstruction) && !(key === 'approval' && hasApprovals))
    .map(([key, row]) => ({ key, row, sources: row.sources.filter(item => {
      const snapshot = record?.source_snapshot;
      // Only hide the exact catalog supply evidence already rendered above.
      const sameEdition = !!snapshot && (item.source_version === snapshot.edition_id && !!snapshot.edition_id ||
        item.source_sha256 === snapshot.sha256 || item.source_version === `molit:15160169:${snapshot.sha256}`);
      return !(key === 'planning' && record?.households != null && sourceUrl &&
        item.source_record_id === '공급 예정 세대수' && evidenceUrl(item.source_url) === sourceUrl &&
        sameEdition && item.reference_date === snapshot?.reference_date &&
        (!item.relationship || item.relationship === 'observed'));
    }) })).filter(entry => entry.sources.length > 0);
  return <>
    {available.map(({ key, row, sources }) => {
      const label = evidenceLabels[key] ?? '기타 자료';
      const relationshipLabel = (relationship?: string) => relationship === 'candidate' ? '연결 후보'
        : relationship === 'ambiguous' ? '복수 후보' : relationship === 'conflicting' ? '연결 충돌'
        : relationship === 'verified' ? '확인된 기록' : relationship === 'supported' ? '근거 연결'
        : '참고 기록';
      const visible = sources.filter(source => evidenceUrl(source.source_url) || readableSourceName(source.source_record_id));
      const withoutLink = sources.filter(source => !evidenceUrl(source.source_url) && !readableSourceName(source.source_record_id));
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
          {sourceLink(source.source_url, readableSourceName(source.source_record_id) ?? `${label} 원문`)}
          {source.reference_date && <> · {source.reference_date}</>}
          {source.relationship === 'candidate' && <> · 연결 후보</>}
          {source.relationship === 'ambiguous' && <> · 복수 후보</>}
          {source.relationship === 'conflicting' && <> · 연결 충돌</>}
          {!evidenceUrl(source.source_url) && <> · 원문 링크 없음</>}
        </li>)}</ul>}
        {counts.size > 0 && <p className="atlas-detail-muted">원문 링크 없는 근거 기록: {Array.from(counts, ([status, count]) => `${status} ${count.toLocaleString('ko-KR')}건`).join(' · ')}</p>}
      </details>;
    })}
    {missing.length > 0 && <details><summary>추가 확인이 필요한 자료</summary>
      <p>{[...new Set(missing)].join(' · ')} — 현재 연결된 자료 없음</p>
    </details>}
    {unavailable.length > 0 && <p role="status">{[...new Set(unavailable)].join(' · ')} 자료 조회 불가</p>}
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
  const sourceName = record?.regional_source ? '지역 정비사업 자료' : '국토교통부';
  const sourceUrl = evidenceUrl(typeof record?.regional_source?.source_url === 'string' ? record.regional_source.source_url : source?.url);
  const locationSource = evidenceUrl(marker?.location.source_url);
  const project = lookup.source?.project_review;
  const contracts = project?.external_evidence?.contracts ?? [];
  const contractObservations = project?.observations?.filter(item => ['construction_contract', 'construction_cost_amendment'].includes(item.field)) ?? [];
  const notices = project?.notices ?? [];
  const approvals = project?.external_evidence?.approvals ?? [];
  const hasMarketAction = !!((record && onGeographicMarket) || (lookup.source && onProjectMarket) || registered?.market);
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
  const reviewButton = project && (isActive
    ? <button type="button" className="primary" onClick={onResume}>자료 확인 계속</button>
    : connectLock ? null
    : onOpenCandidate ? <button type="button" className="primary" disabled={busy || switchBlocked} onClick={onOpenCandidate}>사업지 검토</button>
    : <button type="button" className="primary" disabled={busy || !confirmed} onClick={connect}>
        {currentReview ? '이 사업지로 검토 변경' : '이 사업지 검토 시작'}
      </button>);
  return <section className="cv-surface cv-atlas-detail atlas-project-detail" aria-label="사업지 상세">
    <header className="atlas-detail-header">
      <div className="cv-head-row"><h3 ref={heading} tabIndex={-1}>{record?.raw_fields['구역명칭'] || registered?.name || '이름 미확인 후보'}</h3>
        <button type="button" className="secondary atlas-detail-close" aria-label="상세 닫기" onClick={onBack}>×</button></div>
      {record && <>
        <p className="atlas-detail-region">{marketLocation.region || '지역 미확인'}</p>
        <div className="atlas-detail-tags">
          <span>{displayLabel(record.raw_fields['사업유형']) || '유형 미확인'}</span>
          <span title={record.raw_fields['현 사업추진단계'] || undefined}>{displayLabel(record.raw_fields['현 사업추진단계']) || '단계 미확인'}</span>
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
        {project.status === 'catalog_only' && <p>미확인 자료는 검토 단계에서 별도 입력</p>}
        {!isActive && connectLock && <p>{connectLock}</p>}
        {!isActive && !connectLock && onOpenCandidate && switchBlocked && !busy && <p>사업수지에서 편집 중인 값을 적용하거나 되돌린 뒤 다시 시도하세요.</p>}
        {!isActive && !connectLock && !onOpenCandidate && <>
          <label className="cv-atlas-confirm"><input type="checkbox" checked={confirmed} disabled={busy}
            onChange={event => setConfirmed(event.target.checked)} /> 기록된 사업지와 검토 자료의 범위를 확인했습니다.</label>
          {project.regional_evidence?.assumptions.total_units && <label className="cv-atlas-confirm">
            <input type="checkbox" checked={adoptSupply} disabled={busy}
              onChange={event => setAdoptSupply(event.target.checked)} /> 공급 {project.regional_evidence.assumptions.total_units.value.toLocaleString('ko-KR')}세대를 분석 가정으로 사용
          </label>}
        </>}
      </> : connectLock && !catalogId ? <p>{connectLock}</p> : <p role="status">{lookup.error === 'unavailable' ? '검토 입력 미연결 · 카탈로그 기록과 필지 근거를 열람할 수 있습니다.'
        : lookup.error === 'failed' ? '사업지 검토 자료를 불러오지 못했습니다.' : '검토에 연결할 수 있는 자료를 확인하는 중입니다.'}</p>}
      {lookup.error === 'failed' && <button type="button" onClick={() => { setLookup({}); setRetry(count => count + 1); }}>검토 자료 다시 조회</button>}
    </div>
    {registered && <div className="atlas-registered-facts">{registered.facts}{children}
      <details><summary>등록 기록 출처와 기준일</summary>{registered.provenance}</details></div>}
    {record && source && <section className="atlas-detail-overview" aria-label="사업 개요">
      <h4>사업 개요</h4>
      <div className="atlas-detail-supply">
        <span className="atlas-detail-muted">공급 예정 세대수</span>
        <div className="atlas-detail-supply-line">
          <div>{record.households == null ? <span className="atlas-detail-muted">미확인</span> : <><strong>{record.households.toLocaleString('ko-KR')}</strong><span> 세대</span></>}</div>
          {record.households != null && sourceUrl && sourceLink(sourceUrl, '출처 ↗')}
        </div>
      </div>
      <dl className="cv-project-facts atlas-detail-facts">
      <div><dt>사업시행자</dt><dd>{displayLabel(project?.basic_information?.fields['사업시행자']) ?? '미확인'}</dd></div>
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
      <div><dt>법적 사업지 면적</dt><dd>{record.legal_site_area ?? '미확인'}</dd></div>
      </dl>
      <p className="atlas-detail-source">{sourceLink(sourceUrl, sourceName + (sourceUrl ? ' ↗' : ''))}{source.reference_date && <> · {source.reference_date.replace(/-/g, '.')} 기준</>}</p>
    </section>}
    <section className="atlas-project-evidence atlas-detail-related" aria-label="사업지 참고 자료">
    {project?.identity_conflict && <p role="status">공식 사업지 식별 자료가 일치하지 않습니다.</p>}
    {project && <RegionalSummary project={project} />}
    {extraRegional.loading && <p role="status">연결된 추가 지역 근거를 불러오는 중입니다.</p>}
    {extraRegional.items.map(item => <RegionalSummary key={item.regional_evidence?.catalog_id ?? item.catalog_id} project={item} />)}
    {extraRegional.failedCount > 0 && <p role="status" className="cv-note-sand">
      연결된 지역 근거 {extraRegional.failedCount}건을 불러오지 못했습니다.{' '}
      <button type="button" className="cv-link-button" onClick={() => setRetry(count => count + 1)}>다시 조회</button>
    </p>}
    {contracts.length > 0 && <details><summary>관련 시공·도급 공시 ({contracts.length}건)</summary>
      <ul>{contracts.map(item => <li key={item.edition + ':' + item.record_id}>
        {sourceLink(item.observation.source_url ?? item.observation.public_disclosure_url, item.project_name ?? '도급 공시')}
        {item.issuer && <> · {item.issuer}</>}{item.publication_date && <> · {item.publication_date}</>}
        {item.status === 'derived_report_only' ? ' · 공시 요약' : ' · 참고 기록'}
        {item.observation.scope === 'issuer_reported_order_book_not_full_project_budget' && <> · 시공사 수주상황 범위</>}
      </li>)}</ul>
    </details>}
    {contractObservations.length > 0 && <details><summary>도급 계약·변경 기록 ({contractObservations.length}건)</summary>
      <ul>{contractObservations.map((item, index) => <li key={item.document_id + ':' + index}>
        {item.label} {String(item.value)} {item.unit}
        {item.vat_basis && <> · VAT {item.vat_basis === 'included' ? '포함' : item.vat_basis === 'excluded' ? '별도' : '미확인'}</>}
        {item.participation_pct != null && <> · 시공사 지분 {item.participation_pct}%</>}
        {item.is_latest_valid === false || ['prior', 'termination', 'superseded'].includes(item.classification ?? '') ? ' · 과거·종료 기록' : ''}
        {item.reference_date && <> · {item.reference_date}</>} · {sourceLink(item.source_url, '원문')}
        {item.limitation_detail && <p>{item.limitation_detail}</p>}
      </li>)}</ul>
    </details>}
    {(notices.length > 0 || approvals.length > 0) && <details><summary>인허가 자료 ({notices.length + approvals.length}건)</summary>
      <ul>{notices.map(item => <li key={item.document_id + item.edition}>
        {sourceLink(item.source_url, item.document_id)} · {item.authority} · {item.published_on ?? item.reference_date}
        {item.status !== 'original_obtained' && <> · 내용 미확인</>}
      </li>)}
      {approvals.map((item, index) => <li key={item.document_id + ':' + index}>
        {sourceLink(item.source_url, item.document_id)}{item.authority && <> · {item.authority}</>}
        {(item.publication_date ?? item.reference_date) && <> · {item.publication_date ?? item.reference_date}</>}
        {' · 참고 자료 · 공식 인가 내용 별도 확인'}
        {item.source_refs?.filter(ref => ref.method === 'GET' && ref.source_url !== item.source_url && evidenceUrl(ref.source_url))
          .map(ref => <span key={ref.source_event}> · {sourceLink(ref.source_url, '추가 출처')}</span>)}
      </li>)}</ul>
    </details>}
    {project?.identification?.state === 'unavailable' && <p role="status">사업지 연결 자료 조회 불가</p>}
    {project?.identification?.relationships.some(item => item.status === 'ambiguous' || item.status === 'conflicting') &&
      <p role="status">일부 사업지 연결 근거에 추가 확인이 필요합니다.</p>}
    {project && <AtlasEvidenceSummary project={project} hasCatalogSource={!!(record && sourceUrl)}
      hasMarketAction={hasMarketAction} hasConstruction={contracts.length > 0 || contractObservations.length > 0}
      hasApprovals={notices.length > 0 || approvals.length > 0} record={record} sourceUrl={sourceUrl} />}
    {project?.external_evidence?.contract_state === 'unavailable' && project.assessment?.construction?.status !== 'unavailable' &&
      <p role="status">도급 공시 조회 불가</p>}
    {project?.external_evidence?.approval_state === 'unavailable' && project.assessment?.approval?.status !== 'unavailable' &&
      <p role="status">인허가 자료 조회 불가</p>}
    </section>
    {catalogId && <details className="atlas-detail-spatial"><summary>공간 정보{membership && !failed && official.length === 0 ? ' · 공식 필지 소속 미확인' : ''}</summary>
      <p role="status">{failed ? '필지 자료 조회 실패' : !membership ? '필지 자료 확인 중'
        : referenceCount > 0 ? `참고 경계와 교차한 필지 ${referenceCount}건 · 공식 소속과 별개` : '확인된 참고 경계 교차 자료 없음'}</p>
      {failed && <button type="button" className="cv-link-button" onClick={() => {
        setFailed(false); setMembershipRetry(value => value + 1);
      }}>다시 조회</button>}
      <p>{official.length > 0 ? `공식 소속 확인 필지 ${official.length}건` : '공식 사업지·필지 소속 미확인'}</p>
      {official.length > 0 && <ul>{official.map(row => <li key={`${row.pnu}:${row.source_version}`}>{row.pnu}</li>)}</ul>}
    </details>}
  </section>;
}
