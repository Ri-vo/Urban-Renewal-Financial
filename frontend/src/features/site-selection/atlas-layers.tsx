import type { ReactNode } from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { z } from 'zod';
import type { Position } from './parcel-projection';
import type { AtlasViewport } from './AtlasMapCanvas';
import { viewportOverlaps } from './atlas-viewport';
import { boundedDisplay, bufferedViewport, geometryWeight, SpatialCache } from './atlas-spatial-cache';
import { polygonFeature, validMapRing, type AtlasPolygons } from './atlas-map-geometry';

const planningLayers = {
  LT_C_UQ111: '도시지역',
  LT_C_UQ121: '경관지구',
  LT_C_UQ123: '고도지구',
  LT_C_UPISUQ161: '지구단위계획',
};

const zoningColors: Record<string, string> = {
  '제1종일반주거지역': '#e4ca73', '제2종일반주거지역': '#ddba59', '제3종일반주거지역': '#cda84a',
  '제1종전용주거지역': '#efdc9c', '제2종전용주거지역': '#e9d283', '준주거지역': '#d6b653',
  '중심상업지역': '#b86b69', '일반상업지역': '#c87c77', '근린상업지역': '#d6948b', '유통상업지역': '#b97973',
  '전용공업지역': '#806394', '일반공업지역': '#9875a7', '준공업지역': '#ad91b7',
  '보전녹지지역': '#779a79', '생산녹지지역': '#8da981', '자연녹지지역': '#a1b996',
};
export function zoningColor(label: unknown): string {
  return typeof label === 'string' ? zoningColors[label.trim()] ?? '#a4a7a5' : '#a4a7a5';
}

type PlanningLayer = keyof typeof planningLayers;
type Layer = 'buildings' | PlanningLayer;
type Viewport = AtlasViewport;

export function layerEligible(layer: Layer | 'administrative', zoom: number) {
  if (layer === 'administrative') return zoom >= 7 && zoom < 19;
  if (layer === 'buildings') return zoom >= 17;
  if (layer === 'LT_C_UQ111') return zoom >= 7;
  return zoom >= 13;
}

export function planningScale(zoom: number) {
  if (zoom < 11) return 7;
  if (zoom < 13) return 11;
  if (zoom < 15) return 13;
  return zoom < 17 ? 15 : 17;
}

const point = z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]);
const ring = z.array(point).refine(validMapRing);
const polygon = z.array(ring).min(1);
const polygonGeometry = z.object({ type: z.enum(['Polygon', 'MultiPolygon']), coordinates: z.array(z.unknown()).min(1) });
const rawFeature = z.object({
  type: z.literal('Feature'),
  geometry: z.union([polygonGeometry, z.object({ type: z.literal('GeometryCollection'), geometries: z.array(polygonGeometry).min(1) })]),
  properties: z.object({
    building_id: z.string().optional(), provider_id: z.string().optional(),
    label: z.string().nullish(), code: z.string().nullish(), dataset_edition: z.string().optional(),
    geometry_quality: z.enum(['original_valid', 'repaired_reference']).optional(),
  }),
});
const collection = z.object({
  type: z.literal('FeatureCollection'), features: z.array(z.unknown()), coverage: z.string(),
});
const buildings = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in_required', 'unavailable', 'query_failed']),
  source_editions: z.array(z.string()), dataset_editions: z.array(z.string()).optional(), partial_reasons: z.array(z.string()),
});
const planning = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in', 'outside', 'no_result', 'unavailable', 'auth_failed', 'provider_failed', 'feature_limit', 'incomplete', 'invalid_response']),
  layer: z.string(), extent: z.tuple([z.number(), z.number(), z.number(), z.number()]),
  source: z.string(), observed_at: z.string().nullable(), reference_date: z.string().nullable(),
  omitted_features: z.number().int().nonnegative().default(0),
  partial_reasons: z.array(z.string()).default([]),
  dataset_edition: z.string().optional(),
  visualization_only: z.boolean().optional(),
});

export function renderLayerFeatures(rows: unknown[]) {
  const partsById = new Map<string, Map<string, Position[][]>>();
  const attributes = new Map<string, { label?: string | null; code?: string | null }>();
  let omitted = 0;
  let partial = 0;
  let duplicates = 0;
  for (const row of rows) {
    const feature = rawFeature.safeParse(row);
    if (!feature.success) {
      omitted++;
      continue;
    }
    const { geometry, properties } = feature.data;
    const members = geometry.type === 'GeometryCollection' ? geometry.geometries : [geometry];
    const parts = members.flatMap(member => member.type === 'Polygon' ? [member.coordinates] : member.coordinates);
    const valid = parts.flatMap(part => {
      const parsed = polygon.safeParse(part);
      return parsed.success ? [parsed.data] : [];
    });
    if (!valid.length) {
      omitted++;
      continue;
    }
    const id = properties.building_id ?? properties.provider_id ?? JSON.stringify([properties.label, valid]);
    const existing = partsById.get(id);
    const rendered = existing ?? new Map<string, Position[][]>();
    const previousSize = rendered.size;
    for (const part of valid) rendered.set(JSON.stringify(part), part);
    if (existing) duplicates++;
    if (rendered.size > previousSize && valid.length !== parts.length) partial++;
    if (!existing) { partsById.set(id, rendered); attributes.set(id, properties); }
  }
  const geometry: AtlasPolygons = { type: 'FeatureCollection',
    features: Array.from(partsById, ([id, parts]) => ({ ...polygonFeature(id, Array.from(parts.values())), properties: attributes.get(id) ?? {} })),
  };
  return { geometry, omitted, partial, duplicates };
}

const states = {
  ok: '조회 완료', partial: '부분 결과', zoom_in_required: '축척 또는 범위 제한',
  zoom_in: '조회 범위 초과', outside: '제공 범위 밖', no_result: '조회 결과 0건',
  auth_failed: '제공처 인증 실패', provider_failed: '제공처 응답 실패', feature_limit: '조회 건수 상한 초과',
  incomplete: '불완전한 제공처 응답', invalid_response: '잘못된 제공처 응답',
  unavailable: '미설정 또는 제공처 응답 불가', query_failed: '건물 인덱스 조회 실패',
};

export async function loadLayer(layer: Layer, viewport: Viewport, signal: AbortSignal) {
  const bbox = viewport.bounds;
  const params = new URLSearchParams({ bbox: bbox.join(','), view: 'map' });
  const isBuilding = layer === 'buildings';
  params.set('zoom', String(isBuilding ? viewport.zoom : planningScale(viewport.zoom)));
  if (!isBuilding) params.set('layer', layer);
  const response = await fetch('/api/atlas/' + (isBuilding ? 'buildings' : 'planning') + '?' + params, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(isBuilding ? 15_000 : 55_000)]), cache: 'no-store',
  });
  if (!response.ok) throw Error('atlas_layer_http_' + response.status);
  const payload: unknown = await response.json();
  const reply = isBuilding ? buildings.parse(payload) : planning.parse(payload);
  if ('layer' in reply && (reply.layer !== layer || reply.extent.some((value, i) => value !== bbox[i]))) {
    throw Error('atlas_layer_extent_mismatch');
  }
  const drawable = reply.state === 'ok' || reply.state === 'partial';
  const shapes = renderLayerFeatures(drawable ? reply.features : []);
  const source = 'source_editions' in reply
    ? ['AL_D010', ...reply.source_editions].join(' · ')
    : [reply.source, reply.reference_date ?? '기준일 미제공', reply.observed_at && '조회 ' + reply.observed_at].filter(Boolean).join(' · ');
  const omittedByServer = 'omitted_features' in reply ? reply.omitted_features : 0;
  const reasonLabels: Record<string, string> = {
    feature_limit: '조회 건수 상한',
    invalid_geometries_skipped: '원천 또는 인덱스의 잘못된 도형 제외',
    index_incomplete: '부분 인덱스',
    index_unavailable: '인덱스 이용 불가',
    unresolved_geometry: '이 범위에 미해결 원천 도형이 있어 결과가 불완전할 수 있음',
    outside_dataset_footprint: '자료 수집 범위 밖을 포함',
  };
  const reasons = 'partial_reasons' in reply ? reply.partial_reasons.map(reason => reasonLabels[reason] ?? reason) : [];
  if (!isBuilding) {
    const repaired = shapes.geometry.features.filter(feature => feature.properties?.geometry_quality === 'repaired_reference').length;
    if (repaired) reasons.push(`기술 복구 참조 도형 ${repaired}건`);
  }
  if ('visualization_only' in reply && reply.visualization_only && viewport.zoom < 17) {
    reasons.push('축척에 맞춰 단순화한 도형');
  }
  const status = 'visualization_only' in reply && reply.visualization_only && reply.state === 'no_result'
    ? '표시할 도형 없음' : reply.state === 'ok' && !reply.features.length ? '조회 결과 0건' : states[reply.state];
  return { ...shapes, state: reply.state, source, omittedByServer, reasons, status, provided: reply.features.length,
    datasetEdition: 'dataset_edition' in reply ? reply.dataset_edition : undefined,
    edition: 'source_editions' in reply
      ? [...(reply.dataset_editions ?? reply.source_editions)].sort().join('|') || undefined
      : 'dataset_edition' in reply ? reply.dataset_edition : undefined,
    // Coverage warnings describe the acquired window and remain conservative within it.
    exhaustive: !shapes.omitted && !shapes.partial && !omittedByServer &&
      (reply.state === 'ok' || reply.state === 'no_result' ||
        (reply.state === 'partial' && reply.partial_reasons.length > 0 && (!isBuilding || reply.features.length > 0) &&
          reply.partial_reasons.every(reason => isBuilding ? reason === 'invalid_geometries_skipped' :
            reason === 'outside_dataset_footprint' || reason === 'unresolved_geometry'))),
    clipped: issuesNeedExactBounds(reply.state, isBuilding ? reply.partial_reasons :
      reply.partial_reasons.filter(reason => reason !== 'outside_dataset_footprint' && reason !== 'unresolved_geometry')),
    coverage: reply.coverage === 'unknown' ? '미확인' : reply.coverage === 'partial' ? '부분' : reply.coverage };
}

function issuesNeedExactBounds(state: string, reasons: string[]) {
  return ['zoom_in', 'zoom_in_required', 'feature_limit'].includes(state) ||
    reasons.some(reason => ['feature_limit', 'outside_dataset_footprint', 'unresolved_geometry'].includes(reason));
}

type SpatialReply = { geometry: AtlasPolygons; edition?: string; exhaustive: boolean; clipped: boolean; state: string };
const failedStates = new Set(['unavailable', 'query_failed', 'auth_failed', 'provider_failed', 'incomplete', 'invalid_response']);

function canRetain(data: SpatialReply | null | undefined) {
  return data == null || failedStates.has(data.state);
}
type SpatialPolicy<T> = {
  load: (view: Viewport, signal: AbortSignal) => Promise<T>;
  scale: (zoom: number) => number;
  supported?: (view: Viewport) => boolean;
  retainAcrossScales?: boolean;
};

function useSpatial<T extends SpatialReply>(policy: SpatialPolicy<T> | null, viewport: Viewport | null, version: string) {
  const [cache] = useState(() => new SpatialCache<T>());
  const [revision, setRevision] = useState(0);
  type Result = { view: Viewport; acquired: Viewport; data: T | null; policy: SpatialPolicy<T>; version: string };
  const [result, setResult] = useState<Result>();
  const [lastUsable, setLastUsable] = useState<Result>();
  function publish(next: Result) {
    setResult(next);
    if (!canRetain(next.data)) setLastUsable(next);
    else if (next.data?.edition) {
      setLastUsable(previous => previous?.data?.edition === next.data?.edition ? previous : undefined);
    }
  }
  useEffect(() => { cache.clear(); }, [cache, policy, version]);
  useEffect(() => {
    if (!policy || !viewport) { setResult(undefined); setLastUsable(undefined); return; }
    const hit = cache.get(viewport, policy.scale);
    if (hit) {
      publish({ view: viewport, acquired: hit.view, data: hit.data, policy, version });
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      let acquired = bufferedViewport(viewport, policy.supported);
      try {
        let data = await policy.load(acquired, controller.signal);
        if (controller.signal.aborted) return;
        if (acquired !== viewport && data.clipped) {
          acquired = viewport;
          data = await policy.load(viewport, controller.signal);
        }
        if (controller.signal.aborted) return;
        cache.observeEdition(data.edition);
        if (data.edition && data.exhaustive) {
          cache.put(acquired, data, data.edition, data.geometry.features.reduce(
            (sum, feature) => sum + geometryWeight(feature.geometry.coordinates), 0));
        }
        publish({ view: viewport, acquired, data, policy, version });
      } catch {
        if (!controller.signal.aborted) publish({ view: viewport, acquired, data: null, policy, version });
      }
    }, 40);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [cache, policy, viewport, revision, version]);
  const compatible = policy && result?.policy === policy && result.version === version ? result : undefined;
  const retained = policy && lastUsable?.policy === policy && lastUsable.version === version ? lastUsable : undefined;
  return { data: compatible?.view === viewport ? compatible?.data : undefined,
    previous: retained && viewport && viewportOverlaps(retained.acquired, viewport) &&
      (policy?.retainAcrossScales || policy?.scale(retained.acquired.zoom) === policy?.scale(viewport.zoom)) ? retained.data : undefined,
    retry: () => { cache.clear(); setResult(undefined); setRevision(value => value + 1); } };
}

function layerPolicy(layer: Layer): SpatialPolicy<Awaited<ReturnType<typeof loadLayer>>> {
  return {
    load: (view, signal) => loadLayer(layer, view, signal),
    scale: layer === 'buildings' ? () => 0 : planningScale,
    supported: layer === 'buildings' ? boundedDisplay : undefined,
    retainAcrossScales: layer !== 'buildings',
  };
}

const layerPolicies = {
  buildings: layerPolicy('buildings'),
  LT_C_UQ111: layerPolicy('LT_C_UQ111'),
  LT_C_UQ121: layerPolicy('LT_C_UQ121'),
  LT_C_UQ123: layerPolicy('LT_C_UQ123'),
  LT_C_UPISUQ161: layerPolicy('LT_C_UPISUQ161'),
};

function useLayer(layer: Layer | null, viewport: Viewport | null, version: string) {
  return useSpatial(layer ? layerPolicies[layer] : null, viewport, version);
}

type LayerResult = ReturnType<typeof useLayer>['data'];

function layerStatus(label: string, enabled: boolean, viewport: Viewport | null, data: LayerResult, showLabel = true, retained = false) {
  if (!enabled) return null;
  return <p className="cv-tech" role="status" data-atlas-layer-status={label}>
    {showLabel && <><strong>{label}</strong>{' · '}</>}
    {!viewport ? '표시할 필지 범위 없음' : data === undefined ? (retained ? '갱신 중 · 이전 범위 표시' : '조회 중') : data === null ? (retained ? '레이어 응답 처리 실패 · 이전 범위 표시' : '레이어 응답 처리 실패') :
      [data.status, `응답 ${data.provided}건 / 표시 ${data.geometry.features.length}건`,
        data.omitted ? `잘못된 도형 ${data.omitted}건 제외` : '',
        data.partial ? `일부 도형 제외 ${data.partial}건` : '',
        data.duplicates ? `중복 객체 ${data.duplicates}건 통합` : '',
        data.omittedByServer ? `제공처 도형 누락 ${data.omittedByServer}건` : '',
        ...data.reasons, failedStates.has(data.state) && retained ? '이전 범위 표시' : '', showLabel ? data.source : '', `자료 제공 범위 ${data.coverage}`].filter(Boolean).join(' · ')}
  </p>;
}

/** 레이어 상태 15가지를 다섯 가지 배지로 묶는다 · 세부 문구는 배지 아래에 그대로 둔다 */
function layerBadge(viewport: Viewport | null, data: LayerResult): { label: string; tone: string } {
  if (!viewport) return { label: '결과 없음', tone: 'muted' };
  if (data === undefined) return { label: '조회 중', tone: 'neutral' };
  if (data === null) return { label: '실패', tone: 'bad' };
  const s = data.status;
  if (s === '조회 결과 0건') return { label: '결과 없음', tone: 'muted' };
  if (s === states.outside || s === states.unavailable || data.reasons.includes('인덱스 이용 불가')) return { label: '쓸 수 없음', tone: 'muted' };
  if ([states.auth_failed, states.provider_failed, states.incomplete, states.invalid_response].includes(s)) return { label: '실패', tone: 'bad' };
  if (s === states.feature_limit) return { label: '범위 축소', tone: 'sand' };
  if (s === states.query_failed) return { label: '실패', tone: 'bad' };
  if (s === states.partial || s === states.zoom_in || s === states.zoom_in_required || data.reasons.length || data.omitted || data.partial || data.omittedByServer)
    return { label: '일부', tone: 'sand' };
  return { label: '조회 완료', tone: 'neutral' };
}

function layerRow(label: string, control: ReactNode, enabled: boolean, viewport: Viewport | null, data: LayerResult, retained = false) {
  const badge = enabled ? layerBadge(viewport, data) : null;
  return <li key={label} className="cv-layer-row">
    <div className="cv-layer-top">{control}{badge && <span className={`cv-badge cv-tone-${badge.tone}`}>{badge.label}</span>}</div>
    {enabled && layerStatus(label, enabled, viewport, data, false, retained)}
    {enabled && data?.source && <details className="cv-layer-source">
      <summary>자료 출처 및 기준일</summary><p className="cv-tech">{data.source}</p>
    </details>}
  </li>;
}

const administrativeReply = z.object({
  type: z.literal('FeatureCollection'),
  state: z.enum(['ok', 'partial', 'empty', 'outside', 'unavailable', 'query_failed']),
  coverage: z.string(), level: z.enum(['sido', 'sigungu', 'emd']),
  source: z.object({ edition: z.string(), classification: z.enum(['legal', 'administrative']),
    name: z.string(), url: z.string(), reference_date: z.string(), synthetic: z.boolean(), license: z.string().nullish() }).nullable(),
  features: z.array(z.object({ type: z.literal('Feature'),
    geometry: z.object({ type: z.enum(['Polygon', 'MultiPolygon']), coordinates: z.array(z.unknown()) }),
    properties: z.object({ code: z.string(), label: z.string(),
      label_position: z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]) }) })),
});

export async function loadAdministrative(viewport: Viewport, signal: AbortSignal) {
  const params = new URLSearchParams({ bbox: viewport.bounds.join(','), zoom: String(viewport.zoom) });
  const response = await fetch('/api/atlas/administrative-boundaries?' + params, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]), cache: 'no-store',
  });
  if (!response.ok) throw Error('administrative_boundary_http_' + response.status);
  const result = administrativeReply.parse(await response.json());
  const valid = renderLayerFeatures(result.features);
  const ids = new Set(valid.geometry.features.map(feature => feature.id));
  return { ...result, geometry: valid.geometry,
    features: result.features.filter(feature => ids.has(JSON.stringify([feature.properties.label,
      feature.geometry.type === 'Polygon' ? [feature.geometry.coordinates] : feature.geometry.coordinates]))),
    omitted: valid.omitted, partial: valid.partial, edition: result.source?.edition,
    exhaustive: ['ok', 'empty'].includes(result.state) && !valid.omitted && !valid.partial,
    clipped: result.state === 'partial' };
}

const adminPolicy = { load: loadAdministrative, scale: (zoom: number) => zoom < 11 ? 0 : zoom < 13 ? 1 : 2 };

export function useAtlasReferenceTiles(active: boolean) {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    void fetch('/api/atlas/reference-tile-status', {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]), cache: 'no-store',
    }).then(async response => {
      if (!response.ok) return;
      const result = z.object({ available: z.boolean() }).parse(await response.json());
      if (!controller.signal.aborted) setEnabled(result.available);
    }).catch(() => { if (!controller.signal.aborted) setEnabled(false); });
    return () => controller.abort();
  }, [active]);
  return active && enabled;
}

const layerGroups = [
  { id: 'land', name: '토지 이용', description: '용도지역 · 지구단위계획 · 필지',
    parcels: true, buildings: false, administrative: false, projects: false, planning: ['LT_C_UQ111', 'LT_C_UPISUQ161'] },
  { id: 'constraints', name: '개발 제약', description: '고도·경관지구 · 지구단위계획 · 용도지역',
    parcels: false, buildings: false, administrative: false, projects: false, planning: ['LT_C_UQ111', 'LT_C_UQ121', 'LT_C_UQ123', 'LT_C_UPISUQ161'] },
  { id: 'redevelopment', name: '정비사업', description: '사업지 위치 · 행정경계 · 필지',
    parcels: true, buildings: false, administrative: true, projects: true, planning: [] },
  { id: 'inventory', name: '공간 현황', description: '필지 · 건물 윤곽 · 행정경계',
    parcels: true, buildings: true, administrative: true, projects: false, planning: [] },
] as const;

function LayerThumbnail({ group }: { group: typeof layerGroups[number]['id'] }) {
  return <svg className="atlas-layer-thumbnail" viewBox="0 0 100 45" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <rect width="100" height="45" fill="#ebe9e1" />
    <path d="M0 7 21 15 45 12 66 21 100 10M17 45 31 27 43 21 59 0M81 45 67 31 60 21"
      fill="none" stroke="#fcfbf8" strokeWidth="4" />
    {(group === 'land' || group === 'constraints') && <>
      <path d="M0 0H46L39 12 22 14 0 6Z" fill="#c8cda0" />
      <path d="m32 28 13-6 16 3 14 19H20Z" fill="#eac399" />
      <path d="m53 10 9-10h38v9L66 19Z" fill="#ddbaae" />
      <path d="m54 12 12 7 21-8 3 17-23 8-12-11Z" fill="none" stroke="#805d83" strokeDasharray="3 2" />
    </>}
    {(group === 'land' || group === 'inventory' || group === 'redevelopment') &&
      <path d="m0 22 19 7 7-11 11-3M3 10 0 23M12 13 7 25M23 16 18 27M38 30l9 15m-1-21 11 21m-26-2 30-12m24-12 15 8m-22-5 5 15m11-22 6 5m-16 13 16-8m-17 12 17 4"
        fill="none" stroke="#a99a89" strokeWidth=".65" />}
    {group === 'constraints' && <path d="m9 17 16 4 19-5 16 9 14 19H46L5 31Z" fill="#9a6d91" fillOpacity=".48" stroke="#805d83" />}
    {(group === 'inventory' || group === 'redevelopment') &&
      <path d="M9 0 28 20 53 27 71 24 96 45" fill="none" stroke="#746f61" strokeDasharray="3 2" />}
    {group === 'inventory' && <path d="m18 30 7 2-3 5-8-2Zm25 2 8-4 3 5-8 4Zm34-26 12-3 1 4-12 4Zm8 16 11-4 2 5-12 4Z" fill="#766d63" />}
    {group === 'redevelopment' && <g fill="#805035" stroke="#fff8f2" strokeWidth="1.6">
      <circle cx="23" cy="12" r="4" /><circle cx="49" cy="29" r="5" /><circle cx="79" cy="15" r="4" />
    </g>}
  </svg>;
}

export function useAtlasLayers(active: boolean, currentViewport: Viewport | null, _siteId?: string, version = '', projectsEnabled = true) {
  const frame = useRef<HTMLDivElement>(null);
  const [showBuildings, setShowBuildings] = useState(true);
  const [showAdministrative, setShowAdministrative] = useState(true);
  const [showProjects, setShowProjects] = useState(true);
  const [showParcels, setShowParcels] = useState(true);
  const [selectedPlanning, setSelectedPlanning] = useState<PlanningLayer[]>(['LT_C_UQ111']);
  const viewport = useMemo(() => active && currentViewport ? currentViewport : null,
    [active, currentViewport?.zoom, currentViewport?.bounds[0], currentViewport?.bounds[1], currentViewport?.bounds[2], currentViewport?.bounds[3]]);
  const eligible = (layer: Layer | 'administrative') => !!viewport && layerEligible(layer, viewport.zoom);
  const administrativeRequest = useSpatial(showAdministrative && active && eligible('administrative') ? adminPolicy : null, viewport, version);
  const administrative = administrativeRequest.data;
  const buildingRequest = useLayer(showBuildings && eligible('buildings') ? 'buildings' : null, viewport, version);
  const zoning = useLayer(selectedPlanning.includes('LT_C_UQ111') && eligible('LT_C_UQ111') ? 'LT_C_UQ111' : null, viewport, version);
  const landscape = useLayer(selectedPlanning.includes('LT_C_UQ121') && eligible('LT_C_UQ121') ? 'LT_C_UQ121' : null, viewport, version);
  const height = useLayer(selectedPlanning.includes('LT_C_UQ123') && eligible('LT_C_UQ123') ? 'LT_C_UQ123' : null, viewport, version);
  const district = useLayer(selectedPlanning.includes('LT_C_UPISUQ161') && eligible('LT_C_UPISUQ161') ? 'LT_C_UPISUQ161' : null, viewport, version);
  const requests = [zoning, landscape, height, district];
  const keys = Object.keys(planningLayers) as PlanningLayer[];
  const building = buildingRequest.data;
  const requestedPlans = requests.map((request, i) => selectedPlanning.includes(keys[i]) && eligible(keys[i])
    ? (canRetain(request.data) ? request.previous : request.data) : undefined);
  const editions = new Set(requestedPlans.flatMap(plan => plan?.datasetEdition ? [plan.datasetEdition] : []));
  const plans = editions.size > 1 ? requestedPlans.map(() => undefined) : requestedPlans;
  const displayedBuilding = eligible('buildings') && showBuildings ? (canRetain(building) ? buildingRequest.previous : building) : undefined;
  const displayedAdministrative = eligible('administrative') && showAdministrative ? (canRetain(administrative) ? administrativeRequest.previous : administrative) : undefined;
  const combined = useMemo<AtlasPolygons>(() => ({ type: 'FeatureCollection',
    features: plans.flatMap((plan, i) => (plan?.geometry.features ?? []).map(feature => ({
      ...feature, id: keys[i] + '/' + feature.id, properties: { ...feature.properties, layer: keys[i], color: zoningColor(feature.properties?.label) },
    }))),
  }), [plans[0], plans[1], plans[2], plans[3]]);
  const administrativeLabels = useMemo(() => displayedAdministrative?.features.map(feature => ({
    id: feature.properties.code, name: feature.properties.label, position: feature.properties.label_position,
    level: displayedAdministrative.level,
  })), [displayedAdministrative]);
  const presets = [
    { label: '기본 지도', buildings: true, planning: ['LT_C_UQ111'] as PlanningLayer[] },
    { label: '도시계획', buildings: false, planning: keys },
    { label: '필지 분석', buildings: true, planning: [] as PlanningLayer[] },
  ];
  const selectedCount = Number(projectsEnabled && showProjects) + Number(showAdministrative) + Number(showBuildings) + Number(showParcels) + selectedPlanning.length;
  return {
    frame,
    presets: <div role="group" aria-label="지도 표시 방식">
      {presets.map(preset => {
        const pressed = showAdministrative && showParcels && showBuildings === preset.buildings &&
          selectedPlanning.length === preset.planning.length && preset.planning.every(key => selectedPlanning.includes(key));
        return <button key={preset.label} type="button" className={pressed ? 'peak-button primary' : 'peak-button'}
          aria-pressed={pressed} onClick={() => {
            setShowAdministrative(true);
            setShowParcels(true);
            setShowBuildings(preset.buildings);
            setSelectedPlanning(preset.planning);
          }}>{preset.label}</button>;
      })}
    </div>,
    controls: <section className="cv-surface cv-layer-panel" aria-labelledby="atlas-layer-title">
      <h3 id="atlas-layer-title">레이어</h3>
      <p className="cv-small">선택 {selectedCount}개</p>
      <div className="cv-layer-groups">
      <div><h4>기본 공간 정보</h4>
      <ul>
        {projectsEnabled && <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showProjects}
          onChange={event => setShowProjects(event.currentTarget.checked)} /> 정비사업 위치</label></li>}
        <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showAdministrative}
          onChange={event => setShowAdministrative(event.currentTarget.checked)} /> 행정경계</label>
          {showAdministrative && <p className="cv-tech" role="status">{!viewport ? '지도 범위 없음' :
            !eligible('administrative') ? '현재 축척에서 숨김' : administrative === undefined ? (displayedAdministrative ? '갱신 중 · 이전 범위 표시' : '조회 중') : administrative === null ? (displayedAdministrative ? '조회 실패 · 이전 범위 표시' : '조회 실패') :
              [({ ok: '조회 완료', partial: '일부 결과', empty: '조회 결과 0건',
                outside: '지원 범위 밖', unavailable: '자료 사용 불가', query_failed: '조회 실패' })[administrative.state],
                '제공 범위 ' + administrative.coverage, failedStates.has(administrative.state) && displayedAdministrative ? '이전 범위 표시' : '', administrative.omitted ? `잘못된 도형 ${administrative.omitted}건 제외` : '',
              ].filter(Boolean).join(' · ')}</p>}
          {administrative?.source && <details className="cv-layer-source">
            <summary>자료 출처 및 기준일</summary>
            <p className="cv-tech">{[administrative.source.name, administrative.source.edition,
              administrative.source.reference_date, administrative.source.classification === 'legal' ? '법정구역' : '행정구역',
              administrative.source.synthetic ? '합성 자료' : '', administrative.source.license ?? ''].filter(Boolean).join(' · ')}</p>
            {administrative.source.url.startsWith('https://') &&
              <a href={administrative.source.url} target="_blank" rel="noreferrer">행정경계 출처</a>}
          </details>}
        </li>
        {layerRow('건물', <label className="cv-check"><input type="checkbox" checked={showBuildings}
          onChange={event => setShowBuildings(event.currentTarget.checked)} /> 건물 윤곽 {showBuildings && !eligible('buildings') ? '· 확대하면 표시' : ''}</label>, showBuildings && eligible('buildings'), viewport, building, !!displayedBuilding)}
        <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showParcels}
          onChange={event => setShowParcels(event.currentTarget.checked)} /> 일반 필지 {showParcels && viewport && viewport.zoom < 15 ? '· 확대하면 표시' : ''}</label></li>
      </ul></div>
      <div><h4>도시계획 정보</h4><ul>
      {keys.map((key, i) => layerRow(planningLayers[key], <label className="cv-check"><input type="checkbox"
          checked={selectedPlanning.includes(key)} onChange={event => { const checked = event.currentTarget.checked; setSelectedPlanning(previous => checked
            ? [...previous, key] : previous.filter(value => value !== key)); }} /> {planningLayers[key]}
          {selectedPlanning.includes(key) && !eligible(key) ? ' · 확대하면 표시' : ''}</label>,
          selectedPlanning.includes(key) && eligible(key), viewport, requests[i].data, !!plans[i]))}
      </ul></div>
      </div>
      {viewport && <div className="atlas-layer-health" aria-label="지도 자료 상태">
        {showAdministrative && (administrative === null || administrative?.state === 'partial' || administrative?.state === 'outside') &&
          <span>행정경계 · {administrative === null ? '실패' : administrative.state === 'partial' ? '일부' : '지원 범위 밖'}</span>}
        {([[showBuildings && eligible('buildings'), '건물', building],
          ...keys.map((key, i) => [selectedPlanning.includes(key) && eligible(key), planningLayers[key], requests[i].data] as const)] as const)
          .map(([enabled, label, data]) => {
            if (!enabled) return null;
            const badge = layerBadge(viewport, data);
            return badge.label === '조회 완료' ? null : <span key={label} className={'cv-tone-' + badge.tone}>{label} · {badge.label}</span>;
          })}
      </div>}
      {showAdministrative && (administrative === null || (administrative?.state === 'unavailable' || administrative?.state === 'query_failed')) &&
        <button type="button" className="peak-button" onClick={administrativeRequest.retry}>행정경계 다시 조회</button>}
      {showBuildings && (building === null || ['unavailable', 'query_failed'].includes(building?.state ?? '')) && <button type="button" className="peak-button" onClick={buildingRequest.retry}>건물 다시 조회</button>}
      {keys.map((key, i) => selectedPlanning.includes(key) && (requests[i].data === null ||
        ['unavailable', 'auth_failed', 'provider_failed', 'incomplete', 'invalid_response'].includes(requests[i].data?.state ?? '')) &&
        <button key={key} type="button" className="peak-button" onClick={requests[i].retry}>{planningLayers[key]} 다시 조회</button>)}
      {editions.size > 1 && <p className="cv-tech" role="status">계획자료 판본이 변경되어 도형 표시를 중단했습니다. 레이어를 다시 조회하세요.</p>}
      <p className="cv-small">참고용 · 면적·금융 입력에 반영하지 않습니다. 녹지지역은 법정 용도지역이며 실제 식생을 뜻하지 않습니다.</p>
    </section>,
    legend: (combined.features.length || displayedBuilding?.geometry.features.length) ? (() => {
      // 12/07 · 범례가 지도를 가리지 않도록 기본 접힘. 버튼에 항목 수를 보여주고 누르면 펼친다.
      const items = [
        ...Array.from(new Set(combined.features.filter(feature => feature.properties?.layer === 'LT_C_UQ111').map(feature => feature.properties?.label ?? '미분류'))).map(label =>
          <span key={label}><i style={{ background: zoningColor(label), opacity: .6 }} />{label}</span>),
        ...keys.slice(1).flatMap((key, i) => plans[i + 1]?.geometry.features.length ? [<span key={key}><i style={{ background: ['#476e86', '#a16b44', '#805d83'][i] }} />{planningLayers[key]}</span>] : []),
        ...(displayedBuilding?.geometry.features.length ? [<span key="building"><i style={{ background: '#766d63', opacity: .55 }} />건물 윤곽</span>] : []),
      ];
      const refreshing = requests.some(request => request.data === undefined && request.previous) || (building === undefined && displayedBuilding);
      return <details className="cv-parcel-legend" aria-label="지도 범례">
        <summary>범례 {items.length}</summary>
        <div className="cv-parcel-legend-items">{items}{refreshing && <span>갱신 중 · 이전 범위 표시</span>}</div>
      </details>;
    })() : null,
    statuses: <>{layerStatus('건물', showBuildings, viewport, building)}
      {keys.map((key, i) => <span key={key}>{layerStatus(planningLayers[key], selectedPlanning.includes(key), viewport, requests[i].data)}</span>)}
    </>,
    showParcels,
    showProjects,
    administrative: displayedAdministrative?.geometry,
    administrativeLabels,
    buildings: displayedBuilding?.geometry,
    planning: combined,
  };
}
