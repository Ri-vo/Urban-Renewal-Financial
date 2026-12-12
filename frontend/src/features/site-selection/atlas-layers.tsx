import type { ReactNode } from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { z } from 'zod';
import type { Position } from './parcel-projection';
import type { AtlasViewport } from './AtlasMapCanvas';
import { viewportOverlaps } from './atlas-viewport';
import { boundedDisplay, bufferedViewport, geometryWeight, SpatialCache, SPATIAL_REQUEST_DEBOUNCE_MS } from './atlas-spatial-cache';
import { polygonFeature, validMapRing, type AtlasPolygons } from './atlas-map-geometry';

const planningLayers = {
  LT_C_UQ111: '용도지역',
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
  if (layer === 'administrative') return zoom < 16;
  if (layer === 'buildings') return zoom >= 15;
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
  const sourceDate = 'reference_date' in reply ? reply.reference_date : null;
  const source = 'source_editions' in reply
    ? '건물 통합정보(AL_D010)'
    : [reply.source, sourceDate ?? '기준일 미제공'].filter(Boolean).join(' · ');
  const omittedByServer = 'omitted_features' in reply ? reply.omitted_features : 0;
  const reasonLabels: Record<string, string> = {
    feature_limit: '조회 건수 한도 초과 · 더 확대하면 전체를 볼 수 있습니다',
    invalid_geometries_skipped: '원천 자료의 일부 유효하지 않은 도형 제외',
    index_incomplete: '지역 자료 일부만 구축됨',
    index_unavailable: '건물 자료 저장소 이용 불가',
    unresolved_geometry: '일부 구역 경계가 미확정 상태일 수 있음',
    outside_dataset_footprint: '자료 제공 범위 밖을 포함',
  };
  const reasons = 'partial_reasons' in reply ? reply.partial_reasons.map(reason => reasonLabels[reason] ?? reason) : [];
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
  ttlMs: number;
};

function useSpatial<T extends SpatialReply>(policy: SpatialPolicy<T> | null, viewport: Viewport | null, version: string) {
  const ttlMs = policy?.ttlMs;
  const cache = useMemo(() => new SpatialCache<T>(ttlMs), [ttlMs]);
  const [revision, setRevision] = useState(0);
  type Pending = { key: string; controller: AbortController; promise: Promise<T> };
  const pending = useRef<Pending | undefined>(undefined);
  function cancelPending() {
    pending.current?.controller.abort();
    pending.current = undefined;
  }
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
  useEffect(() => {
    cache.clear();
    return cancelPending;
  }, [cache, policy, version]);
  useEffect(() => {
    if (!policy || !viewport) { cancelPending(); setResult(undefined); setLastUsable(undefined); return; }
    const hit = cache.get(viewport, policy.scale);
    if (hit) {
      cancelPending();
      publish({ view: viewport, acquired: hit.view, data: hit.data, policy, version });
      return;
    }
    let acquired = bufferedViewport(viewport, policy.supported);
    // The snapped buffer and scale identify the work, not the viewport object.
    // Keep ownership inside this hook (and therefore this workspace/page).
    const key = JSON.stringify([acquired.bounds, policy.scale(acquired.zoom)]);
    if (pending.current?.key !== key) cancelPending();
    let subscribed = true;
    let exact: AbortController | undefined;
    const timer = window.setTimeout(async () => {
      let entry = pending.current;
      if (!entry) {
        const controller = new AbortController();
        entry = { key, controller, promise: policy.load(acquired, controller.signal) };
        pending.current = entry;
      }
      const current = entry;
      try {
        let data = await current.promise;
        if (!subscribed || current.controller.signal.aborted) return;
        if (acquired !== viewport && data.clipped) {
          acquired = viewport;
          exact = new AbortController();
          data = await policy.load(viewport, exact.signal);
        }
        if (!subscribed || current.controller.signal.aborted) return;
        cache.observeEdition(data.edition);
        if (data.edition && data.exhaustive) {
          cache.put(acquired, data, data.edition, data.geometry.features.reduce(
            (sum, feature) => sum + geometryWeight(feature.geometry.coordinates), 0));
        }
        publish({ view: viewport, acquired, data, policy, version });
      } catch {
        if (subscribed && !current.controller.signal.aborted) publish({ view: viewport, acquired, data: null, policy, version });
      } finally {
        if (pending.current === current && subscribed) pending.current = undefined;
      }
    }, SPATIAL_REQUEST_DEBOUNCE_MS);
    return () => { subscribed = false; window.clearTimeout(timer); exact?.abort(); };
  }, [cache, policy, viewport, revision, version]);
  const compatible = policy && result?.policy === policy && result.version === version ? result : undefined;
  const retained = policy && lastUsable?.policy === policy && lastUsable.version === version ? lastUsable : undefined;
  return { data: compatible?.view === viewport ? compatible?.data : undefined,
    previous: retained && viewport && viewportOverlaps(retained.acquired, viewport) &&
      (policy?.retainAcrossScales || policy?.scale(retained.acquired.zoom) === policy?.scale(viewport.zoom)) ? retained.data : undefined,
    retry: () => { cancelPending(); cache.clear(); setResult(undefined); setRevision(value => value + 1); } };
}

function layerPolicy(layer: Layer): SpatialPolicy<Awaited<ReturnType<typeof loadLayer>>> {
  return {
    load: (view, signal) => loadLayer(layer, view, signal),
    scale: layer === 'buildings' ? () => 0 : planningScale,
    supported: layer === 'buildings' ? boundedDisplay : undefined,
    retainAcrossScales: layer !== 'buildings',
    ttlMs: layer === 'buildings' ? 60_000 : 120_000,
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

/** 레이어 상태 15가지를 다섯 가지 배지로 묶는다 · 정상 상태는 조용히 숨기고 주의가 필요한 경우만 노출한다 */
function layerBadge(viewport: Viewport | null, data: LayerResult): { label: string; tone: string } {
  if (!viewport) return { label: '결과 없음', tone: 'muted' };
  if (data === undefined) return { label: '조회 중', tone: 'neutral' };
  if (data === null) return { label: '조회 실패', tone: 'bad' };
  const s = data.status;
  if (s === '조회 결과 0건' || s === '표시할 도형 없음') return { label: '결과 없음', tone: 'muted' };
  if (s === states.outside) return { label: '제공 범위 밖', tone: 'muted' };
  if (s === states.unavailable || data.reasons.includes('건물 자료 저장소 이용 불가')) return { label: '자료 미제공', tone: 'muted' };
  if ([states.auth_failed, states.provider_failed, states.incomplete, states.invalid_response, states.query_failed].includes(s)) {
    return { label: '조회 실패', tone: 'bad' };
  }
  if (s === states.feature_limit) return { label: '더 확대 필요', tone: 'sand' };
  if (s === states.partial || s === states.zoom_in || s === states.zoom_in_required || data.reasons.length || data.omitted || data.partial || data.omittedByServer)
    return { label: '일부 표시', tone: 'sand' };
  return { label: '조회 완료', tone: 'neutral' };
}

function layerIssueSummary(label: string, enabled: boolean, viewport: Viewport | null, data: LayerResult): string | null {
  if (!enabled || !viewport || data === undefined) return null;
  if (data === null) return `${label}: 자료를 불러오지 못했습니다`;
  const badge = layerBadge(viewport, data);
  if (badge.label === '조회 완료' || badge.label === '결과 없음') return null;
  const detail = data.reasons.filter(r => r !== '축척에 맞춰 단순화한 도형')[0];
  return detail ? `${label}: ${detail}` : `${label}: ${badge.label}`;
}

function layerRow(label: string, control: ReactNode, enabled: boolean, viewport: Viewport | null, data: LayerResult) {
  const badge = enabled ? layerBadge(viewport, data) : null;
  const showWarningBadge = badge && !['조회 완료', '결과 없음', '조회 중'].includes(badge.label);
  const issue = layerIssueSummary(label, enabled, viewport, data);
  return <li key={label} className="cv-layer-row">
    <div className="cv-layer-top">{control}{showWarningBadge && <span className={`cv-badge cv-tone-${badge.tone}`}>{badge.label}</span>}</div>
    {issue && <p className="cv-tech" role="status">{issue}</p>}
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
    clipped: viewport.zoom >= 11 && result.state === 'partial' };
}

// A stable request scope keeps the same edition's provinces visible through pans and zooms below 11.
const provinceView: Viewport = { bounds: [124, 32, 132, 40], zoom: 10 };
const adminPolicy = { load: loadAdministrative, scale: (zoom: number) => zoom < 11 ? 0 : zoom < 13 ? 1 : 2, ttlMs: 300_000 };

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

export type LegendContext = {
  hasProjects?: boolean;
  hasOfficial?: boolean;
  hasReference?: boolean;
  hasSearch?: boolean;
  hasSelected?: boolean;
};

const redevelopmentReply = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in_required', 'unavailable', 'query_failed']),
  candidate: z.object({ boundary_id: z.string(), source_version: z.string() }).nullish(),
  dataset_edition: z.string().optional(),
  window_exhaustive: z.boolean().optional(),
});

function redevelopmentPolicy(selectedPoint?: Position): SpatialPolicy<SpatialReply> {
  return {
    scale: () => 12,
    ttlMs: 120_000,
    supported: view => view.bounds[2] - view.bounds[0] <= .1 && view.bounds[3] - view.bounds[1] <= .1,
    load: async (view, signal) => {
      const [w, s, e, n] = view.bounds;
      const params = new URLSearchParams({ bbox: view.bounds.join(','), zoom: String(view.zoom) });
      if (selectedPoint && selectedPoint[0] >= w && selectedPoint[0] <= e && selectedPoint[1] >= s && selectedPoint[1] <= n) {
        params.set('point', selectedPoint.join(','));
      }
      const response = await fetch('/api/atlas/redevelopment-boundaries?' + params, {
        signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]), cache: 'no-store',
      });
      if (!response.ok) throw Error('atlas_redevelopment_http_' + response.status);
      const reply = redevelopmentReply.parse(await response.json());
      const featureSchema = rawFeature.extend({ properties: z.object({ boundary_id: z.string(), source_version: z.string() }) });
      const features = reply.features.flatMap(row => {
        const parsed = featureSchema.safeParse(row);
        if (!parsed.success) return [];
        const { properties, ...feature } = parsed.data;
        return [{ ...feature, properties: { provider_id: properties.boundary_id + '/' + properties.source_version } }];
      });
      const shapes = renderLayerFeatures(features);
      const candidate = reply.candidate;
      const selected = candidate && !shapes.omitted && !shapes.partial && features.length === reply.features.length
        ? candidate.boundary_id + '/' + candidate.source_version : undefined;
      const geometry: AtlasPolygons = { ...shapes.geometry, features: shapes.geometry.features.map(feature => ({
        ...feature, properties: { ...feature.properties, candidate: feature.id === selected },
      })) };
      return { geometry, state: reply.state, edition: reply.dataset_edition,
        exhaustive: reply.state === 'ok' && reply.window_exhaustive === true && !shapes.omitted && !shapes.partial && features.length === reply.features.length,
        clipped: reply.state === 'partial' || reply.state === 'zoom_in_required' };
    },
  };
}

export function useAtlasLayers(
  active: boolean,
  currentViewport: Viewport | null,
  _siteId?: string,
  version = '',
  projectsEnabled = true,
  legendContext?: LegendContext,
  selectedPoint?: Position,
) {
  const frame = useRef<HTMLDivElement>(null);
  const [showBuildings, setShowBuildings] = useState(true);
  const [showAdministrative, setShowAdministrative] = useState(true);
  const [showProjects, setShowProjects] = useState(true);
  const [showRedevelopment, setShowRedevelopment] = useState(true);
  const [showParcels, setShowParcels] = useState(true);
  const [selectedPlanning, setSelectedPlanning] = useState<PlanningLayer[]>(['LT_C_UQ111']);
  const viewport = useMemo(() => active && currentViewport ? currentViewport : null,
    [active, currentViewport?.zoom, currentViewport?.bounds[0], currentViewport?.bounds[1], currentViewport?.bounds[2], currentViewport?.bounds[3]]);
  const eligible = (layer: Layer | 'administrative') => !!viewport && layerEligible(layer, viewport.zoom);
  const referencePolicy = useMemo(() => redevelopmentPolicy(selectedPoint), [selectedPoint?.[0], selectedPoint?.[1]]);
  const referenceEligible = projectsEnabled && showRedevelopment && !!viewport && viewport.zoom >= 12;
  const referenceRequest = useSpatial(referenceEligible ? referencePolicy : null, viewport, version);
  const displayedReference = referenceEligible ? (canRetain(referenceRequest.data) ? referenceRequest.previous : referenceRequest.data) : undefined;
  const administrativeView = viewport && viewport.zoom < 11 ? provinceView : viewport;
  const administrativeRequest = useSpatial(showAdministrative && eligible('administrative') ? adminPolicy : null,
    administrativeView, version);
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

  const toggleZoning = () => setSelectedPlanning(previous =>
    previous.includes('LT_C_UQ111') ? previous.filter(value => value !== 'LT_C_UQ111') : [...previous, 'LT_C_UQ111']);
  const zoningActive = selectedPlanning.includes('LT_C_UQ111');
  const secondaryPlanningKeys = keys.filter(key => key !== 'LT_C_UQ111');
  const primaryIssues = [
    layerIssueSummary(planningLayers.LT_C_UQ111, zoningActive && eligible('LT_C_UQ111'), viewport, zoning.data),
    layerIssueSummary('건물 윤곽', showBuildings && eligible('buildings'), viewport, building),
  ].filter((msg): msg is string => !!msg);

  const legendItems: ReactNode[] = [
    ...(projectsEnabled && showProjects && legendContext?.hasProjects ? [
      <span key="proj-verified"><i className="cv-legend-dot" style={{ background: '#274f3f' }} />확인 위치 사업지</span>,
      <span key="proj-ref"><i className="cv-legend-dot" style={{ background: '#783b28' }} />대표·참조 위치 사업지</span>,
    ] : []),
    ...(displayedReference?.geometry.features.length ? [<span key="redevelopment-reference"><i style={{ background: '#287d63' }} />참고 정비구역 (공식 경계 아님)</span>] : []),
    ...(legendContext?.hasOfficial ? [<span key="parcel-official"><i className="cv-atlas-map-official" />공식 편입 필지</span>] : []),
    ...(legendContext?.hasReference ? [<span key="parcel-ref"><i className="cv-atlas-map-reference" />후보 참고 필지</span>] : []),
    ...(legendContext?.hasSearch ? [<span key="parcel-search"><i className="cv-atlas-map-search" />검색 필지</span>] : []),
    ...(legendContext?.hasSelected ? [<span key="parcel-sel"><i className="cv-atlas-map-selection" />선택 필지</span>] : []),
    ...Array.from(new Set(combined.features.filter(feature => feature.properties?.layer === 'LT_C_UQ111').map(feature => feature.properties?.label ?? '미분류'))).map(label =>
      <span key={label}><i style={{ background: zoningColor(label), opacity: .55 }} />{label}</span>),
    ...keys.slice(1).flatMap((key, i) => plans[i + 1]?.geometry.features.length
      ? [<span key={key}><i style={{ background: ['#476e86', '#a16b44', '#805d83'][i] }} />{planningLayers[key]}</span>] : []),
    ...(displayedBuilding?.geometry.features.length ? [<span key="building"><i style={{ background: '#766d63', opacity: .55 }} />건물 윤곽</span>] : []),
  ];
  const refreshing = requests.some(request => request.data === undefined && request.previous) || (building === undefined && displayedBuilding);

  const sourceDetails = [
    showAdministrative && administrative?.source
      ? { label: '행정경계', text: `${administrative.source.name} (${administrative.source.reference_date})`, url: administrative.source.url }
      : null,
    showBuildings && building?.source ? { label: '건물 윤곽', text: building.source, url: null } : null,
    ...keys.map((key, i) => selectedPlanning.includes(key) && requests[i].data?.source
      ? { label: planningLayers[key], text: requests[i].data!.source, url: null }
      : null),
  ].filter((item): item is { label: string; text: string; url: string | null } => !!item);

  return {
    frame,
    primaryControls: <div className="atlas-primary-layers" role="group" aria-label="주요 지도 레이어">
      <button type="button" className="atlas-layer-chip" aria-pressed={zoningActive}
        onClick={toggleZoning}>용도지역</button>
      <button type="button" className="atlas-layer-chip" aria-pressed={showParcels}
        onClick={() => setShowParcels(value => !value)}>필지{showParcels && viewport && viewport.zoom < 14 ? ' (확대 시)' : ''}</button>
      <button type="button" className="atlas-layer-chip" aria-pressed={showBuildings}
        onClick={() => setShowBuildings(value => !value)}>건물{showBuildings && !eligible('buildings') ? ' (확대 시)' : ''}</button>
    </div>,
    controls: <section className="cv-surface cv-layer-panel" aria-labelledby="atlas-layer-title">
      <h3 id="atlas-layer-title">보조 레이어</h3>
      <div className="cv-layer-groups">
        <div>
          <h4>기본 공간 정보</h4>
          <ul>
            {projectsEnabled && <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showProjects}
              onChange={event => setShowProjects(event.currentTarget.checked)} /> 정비사업 위치</label></li>}
            {projectsEnabled && <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showRedevelopment}
              onChange={event => setShowRedevelopment(event.currentTarget.checked)} /> 참고 정비구역{showRedevelopment && !referenceEligible ? ' (확대 시 표시)' : ''}</label>
              {referenceEligible && (referenceRequest.data === null || ['unavailable', 'query_failed', 'partial', 'zoom_in_required'].includes(referenceRequest.data?.state ?? '')) &&
                <p className="cv-tech" role="status">{referenceRequest.data?.state === 'partial' || referenceRequest.data?.state === 'zoom_in_required' ? '일부 참고 경계 · 더 확대하세요' : '참고 경계 조회 불가'}</p>}
              {showRedevelopment && <p className="cv-tech">수집된 참고 도형만 표시 · 공식 경계 및 전체 범위 미확인</p>}
            </li>}
            <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showAdministrative}
              onChange={event => setShowAdministrative(event.currentTarget.checked)} /> 행정경계</label>
              {showAdministrative && (administrative === null || (administrative && ['partial', 'outside', 'unavailable', 'query_failed'].includes(administrative.state))) &&
                <p className="cv-tech" role="status">{administrative === null ? '행정경계를 불러오지 못했습니다' : ({
                  partial: '일부 행정경계만 표시됩니다',
                  outside: '현재 범위는 행정경계 제공 범위 밖입니다',
                  unavailable: '행정경계 자료가 제공되지 않습니다',
                  query_failed: '행정경계 조회에 실패했습니다',
                } as Record<string, string>)[administrative.state]}</p>}
            </li>
          </ul>
        </div>
        <div>
          <h4>도시계획 상세</h4>
          <ul>
            {secondaryPlanningKeys.map(key => {
              const idx = keys.indexOf(key);
              return layerRow(
                planningLayers[key],
                <label className="cv-check">
                  <input type="checkbox" checked={selectedPlanning.includes(key)} onChange={event => {
                    const checked = event.currentTarget.checked;
                    setSelectedPlanning(previous => checked ? [...previous, key] : previous.filter(value => value !== key));
                  }} /> {planningLayers[key]}
                  {selectedPlanning.includes(key) && !eligible(key) ? ' (확대 시 표시)' : ''}
                </label>,
                selectedPlanning.includes(key) && eligible(key),
                viewport,
                requests[idx].data,
              );
            })}
          </ul>
        </div>
      </div>
      {primaryIssues.length > 0 && <div className="atlas-layer-health" role="status" aria-label="레이어 주의사항">
        {primaryIssues.map(text => <span key={text}>{text}</span>)}
      </div>}
      {showAdministrative && (administrative === null || (administrative?.state === 'unavailable' || administrative?.state === 'query_failed')) &&
        <button type="button" className="peak-button" onClick={administrativeRequest.retry}>행정경계 다시 조회</button>}
      {showBuildings && (building === null || ['unavailable', 'query_failed'].includes(building?.state ?? '')) &&
        <button type="button" className="peak-button" onClick={buildingRequest.retry}>건물 다시 조회</button>}
      {keys.map((key, i) => selectedPlanning.includes(key) && (requests[i].data === null ||
        ['unavailable', 'auth_failed', 'provider_failed', 'incomplete', 'invalid_response'].includes(requests[i].data?.state ?? '')) &&
        <button key={key} type="button" className="peak-button" onClick={requests[i].retry}>{planningLayers[key]} 다시 조회</button>)}
      {editions.size > 1 && <p className="cv-tech" role="status">계획자료 판본이 변경되어 도형 표시를 중단했습니다. 레이어를 다시 조회하세요.</p>}
      <details className="cv-layer-source">
        <summary>자료 출처 및 참고사항</summary>
        {sourceDetails.length > 0 && <ul>
          {sourceDetails.map(item => <li key={item.label} className="cv-tech">
            <strong>{item.label}</strong> · {item.text}
            {item.url && item.url.startsWith('https://') && <> · <a href={item.url} target="_blank" rel="noreferrer">출처</a></>}
          </li>)}
        </ul>}
        <p className="cv-small">참고용 · 면적·금융 입력에 자동 반영하지 않습니다. 녹지지역은 법정 용도지역이며 실제 식생을 뜻하지 않습니다.</p>
      </details>
    </section>,
    legend: legendItems.length > 0 ? <details open className="cv-parcel-legend" aria-label="지도 범례">
      <summary>범례</summary>
      <div className="cv-parcel-legend-items">{legendItems}{refreshing && <span>갱신 중 · 이전 범위 표시</span>}</div>
    </details> : null,
    statuses: null,
    showParcels,
    showProjects,
    administrative: displayedAdministrative?.geometry,
    administrativeLabels,
    buildings: displayedBuilding?.geometry,
    planning: combined,
    redevelopment: displayedReference?.geometry,
  };
}
