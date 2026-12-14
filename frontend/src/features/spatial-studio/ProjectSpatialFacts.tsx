import { Fragment, useEffect, useState } from 'react';
import { z } from 'zod';
import type { ParcelAreaReference } from './SpatialAnalysisPanel';
import { evidenceUrl } from '../evidence/evidence-reader';

const projectSpatialSchema = z.object({
  catalog_id: z.string(),
  catalog_edition: z.string(),
  state: z.enum(['ready', 'unavailable', 'project_unavailable', 'location_unavailable']),
  location: z.object({ pnu: z.string().nullish() }).optional(),
  boundary_state: z.string().optional(),
  boundary: z.object({ area_m2: z.number(), source_id: z.string().optional(), boundary_id: z.string().optional(), source_version: z.string().optional() }).optional(),
  parcels: z.object({
    state: z.string(),
    coverage: z.string().optional(),
    observed_count: z.number().optional(),
    parcel_sources: z.array(z.object({ source_edition: z.string() })).optional(),
    intersection_area_sum_m2: z.number().optional(),
  }).optional(),
  zoning: z.object({
    state: z.string(),
    scope: z.enum(['reference_boundary', 'reference_parcel', 'reference_point']),
    classifications: z.array(z.string()).optional(),
    source_url: z.string().nullish(),
  }).optional(),
});

type ProjectAreas = { reference?: ParcelAreaReference; intersection?: ParcelAreaReference };

export function ProjectSpatialFacts({ catalogId, hasMarker, onAreas, hideLocationPnu = false, areaOnly = false }: { catalogId: string; hasMarker: boolean; onAreas?: (areas: ProjectAreas) => void; hideLocationPnu?: boolean; areaOnly?: boolean }) {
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

  useEffect(() => {
    if (!onAreas || result?.catalog_id !== catalogId || result.state !== 'ready') return;
    const { parcels, boundary } = result;
    const area = boundary?.area_m2;
    const intersection = parcels?.intersection_area_sum_m2;
    const referenceId = boundary?.boundary_id && boundary.source_version
      ? `${boundary.boundary_id}|${boundary.source_version}` : undefined;
    onAreas({
      reference: area != null && Number.isFinite(area) && area > 0
        ? { area, evidenceIds: referenceId ? [`reference-boundary-area|${referenceId}`] : [] } : undefined,
      intersection: parcels?.state === 'ok' && parcels.coverage === 'full' && intersection != null &&
        Number.isFinite(intersection) && intersection > 0 && referenceId && parcels.parcel_sources?.length
        ? { area: intersection, evidenceIds: parcels.parcel_sources.map(
          source => `parcel-intersection|${referenceId}|${source.source_edition}`,
        ) } : undefined,
    });
  }, [result, catalogId, onAreas]);

  if (failed || result?.state === 'unavailable' || result?.state === 'project_unavailable') {
    return <p role="status">참고 공간 정보를 조회할 수 없습니다.</p>;
  }
  if (!result) return <p role="status">참고 공간 정보 조회 중</p>;
  if (result.state === 'location_unavailable') return <p role="status">참고 공간 조회에 사용할 대표 위치가 없습니다.</p>;
  const { boundary, parcels, zoning } = result;
  const pnu = hideLocationPnu || hasMarker || onAreas ? null : result.location?.pnu;
  const scope = zoning?.scope === 'reference_parcel' ? '위치 기준 필지' : '대표 위치';
  const zoningLabels = zoning?.classifications?.join(' · ');
  const zoningSource = zoning && ['ok', 'no_result', 'partial'].includes(zoning.state);
  const zoningUrl = zoningSource ? evidenceUrl(zoning.source_url) : undefined;
  const sources = [
    boundary?.source_id === 'vworld-ned:targeted' ? 'VWorld NED' : null,
    parcels?.parcel_sources?.length ? '연속지적도' : null,
    zoningSource ? (zoningUrl ? <a href={zoningUrl} target="_blank" rel="noopener noreferrer">용도지역도</a> : '용도지역도') : null,
  ].filter(Boolean);
  const area = (value: number) => value.toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + ' ㎡';
  if (areaOnly) return <section className="pf-finance-reference-group" aria-label="참고 공간 자료">
    <div className="pf-finance-reference-head"><strong>참고 공간 자료</strong><span className="muted">{[boundary?.source_id === 'vworld-ned:targeted' ? 'VWorld NED' : null, parcels?.parcel_sources?.length ? '연속지적도' : null].filter(Boolean).join(' · ')}</span></div>
    <dl className="pf-finance-reference-grid">
      <div><dt>참고 구역 면적</dt><dd>{boundary ? area(boundary.area_m2) : '—'}</dd></div>
      {parcels?.observed_count != null && <div><dt>조회된 교차 필지</dt><dd>{parcels.observed_count.toLocaleString('ko-KR')}개</dd></div>}
      {parcels?.intersection_area_sum_m2 != null && <div><dt>필지 교차 면적 합계{parcels.state === 'partial' ? ' (참고)' : ''}</dt><dd>{area(parcels.intersection_area_sum_m2)}</dd></div>}
    </dl>
    {boundary && <p className="muted">공식 사업구역 미확인</p>}
  </section>;
  return <>
    {(pnu || boundary || zoningLabels || parcels?.intersection_area_sum_m2 != null) && <dl className="cv-project-facts atlas-detail-facts">
      {pnu && <div><dt>위치 기준 필지 (PNU)</dt><dd>{pnu}</dd></div>}
      {boundary && <div><dt>참고 구역 면적</dt><dd>{area(boundary.area_m2)}</dd></div>}
      {!onAreas && parcels?.observed_count != null && <div><dt>조회된 교차 필지</dt><dd>{parcels.observed_count.toLocaleString('ko-KR')}개</dd></div>}
      {parcels?.intersection_area_sum_m2 != null && <div><dt>필지 교차 면적 합계</dt><dd>{area(parcels.intersection_area_sum_m2)}</dd></div>}
      {zoningLabels && <div><dt>용도지역{!boundary && (' · ' + scope + ' 기준')}</dt><dd>{zoningLabels}</dd></div>}
    </dl>}
    {boundary && !onAreas && <p className="atlas-detail-muted">참고 경계 기준 · 공식 사업구역 미확인</p>}
    {result.boundary_state === 'no_observed_intersection' && !zoningLabels &&
      <p className="atlas-detail-muted">저장된 자료에서 참고 경계 교차가 관측되지 않았습니다.</p>}
    {result.boundary_state === 'ambiguous' && <p className="atlas-detail-muted">참고 경계 후보가 여러 개여서 {scope} 기준으로 조회했습니다.</p>}
    {['unavailable', 'invalid_boundary', 'boundary_limit'].includes(result.boundary_state ?? '') &&
      <p role="status">참고 경계를 확인할 수 없어 {scope} 기준으로 조회했습니다.</p>}
    {!onAreas && parcels && parcels.state !== 'ok' && <p role="status">{parcels.state === 'partial'
      ? '교차 필지 일부 집계 · 전체 범위 미확인'
      : '참고 경계의 교차 필지를 집계할 수 없습니다.'}</p>}
    {zoning?.state === 'partial' && <p role="status">용도지역 자료의 일부 범위가 확인되지 않았습니다.</p>}
    {sources.length > 0 && <p className="atlas-detail-muted">출처 {sources.map((source, index) =>
      <Fragment key={index}>{index > 0 && ' · '}{source}</Fragment>)}</p>}
    {zoning?.state === 'unavailable' && <p role="status">용도지역을 조회할 수 없습니다.</p>}
  </>;
}
