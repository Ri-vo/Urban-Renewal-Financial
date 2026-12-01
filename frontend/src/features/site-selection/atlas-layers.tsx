import type { ReactNode } from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { z } from 'zod';
import type { Position } from './parcel-projection';
import type { AtlasViewport } from './AtlasMapCanvas';
import { viewportOverlaps } from './atlas-viewport';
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
  if (layer === 'LT_C_UQ111') return zoom >= 12;
  return zoom >= 17;
}

export function planningViewportSupported({ bounds: [west, south, east, north] }: Viewport) {
  // Mirror the provider adapter's geographic and request-area limits.
  return west >= 124 && south >= 32 && east <= 132 && north <= 40 &&
    (east - west) * (north - south) * 111 ** 2 * Math.cos((south + north) * Math.PI / 360) <= 9.5;
}

const point = z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]);
const ring = z.array(point).refine(validMapRing);
const polygon = z.array(ring).min(1);
const rawFeature = z.object({
  type: z.literal('Feature'),
  geometry: z.object({ type: z.enum(['Polygon', 'MultiPolygon']), coordinates: z.array(z.unknown()).min(1) }),
  properties: z.object({ building_id: z.string().optional(), label: z.string().nullish(), code: z.string().nullish() }),
});
const collection = z.object({
  type: z.literal('FeatureCollection'), features: z.array(z.unknown()), coverage: z.string(),
});
const buildings = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in_required', 'unavailable', 'query_failed']),
  source_editions: z.array(z.string()), partial_reasons: z.array(z.string()),
});
const planning = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in', 'outside', 'no_result', 'unavailable', 'auth_failed', 'provider_failed', 'feature_limit', 'incomplete', 'invalid_response']),
  layer: z.string(), extent: z.tuple([z.number(), z.number(), z.number(), z.number()]),
  source: z.string(), observed_at: z.string().nullable(), reference_date: z.string().nullable(),
  omitted_features: z.number().int().nonnegative().default(0),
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
    const parts = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
    const valid = parts.flatMap(part => {
      const parsed = polygon.safeParse(part);
      return parsed.success ? [parsed.data] : [];
    });
    if (!valid.length) {
      omitted++;
      continue;
    }
    const id = properties.building_id ?? JSON.stringify([properties.label, valid]);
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
  params.set(isBuilding ? 'zoom' : 'layer', isBuilding ? String(viewport.zoom) : layer);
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
  };
  const reasons = 'partial_reasons' in reply ? reply.partial_reasons.map(reason => reasonLabels[reason] ?? reason) : [];
  const status = reply.state === 'ok' && !reply.features.length ? '조회 결과 0건' : states[reply.state];
  return { ...shapes, state: reply.state, source, omittedByServer, reasons, status, provided: reply.features.length,
    coverage: reply.coverage === 'unknown' ? '미확인' : reply.coverage === 'partial' ? '부분' : reply.coverage };
}

function useLayer(layer: Layer | null, viewport: Viewport | null) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{
    layer: Layer; viewport: Viewport; data: Awaited<ReturnType<typeof loadLayer>> | null;
  }>();
  useEffect(() => {
    if (!layer || !viewport) { setResult(undefined); return; }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadLayer(layer, viewport, controller.signal).then(data => {
        if (!controller.signal.aborted) setResult({ layer, viewport, data });
      }).catch(() => {
        if (!controller.signal.aborted) setResult({ layer, viewport, data: null });
      });
    }, 200);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [layer, viewport, revision]);
  return { data: result?.layer === layer && result.viewport === viewport ? result.data : undefined,
    previous: layer && viewport && result?.layer === layer && viewportOverlaps(result.viewport, viewport) ? result.data : undefined,
    retry: () => { setResult(undefined); setRevision(value => value + 1); } };
}

type LayerResult = ReturnType<typeof useLayer>['data'];

function layerStatus(label: string, enabled: boolean, viewport: Viewport | null, data: LayerResult, showLabel = true, retained = false) {
  if (!enabled) return null;
  return <p className="cv-tech" role="status" data-atlas-layer-status={label}>
    {showLabel && <><strong>{label}</strong>{' · '}</>}
    {!viewport ? '표시할 필지 범위 없음' : data === undefined ? (retained ? '갱신 중 · 이전 범위 표시' : '조회 중') : data === null ? '레이어 응답 처리 실패' :
      [data.status, `응답 ${data.provided}건 / 표시 ${data.geometry.features.length}건`,
        data.omitted ? `잘못된 도형 ${data.omitted}건 제외` : '',
        data.partial ? `일부 도형 제외 ${data.partial}건` : '',
        data.duplicates ? `중복 객체 ${data.duplicates}건 통합` : '',
        data.omittedByServer ? `제공처 도형 누락 ${data.omittedByServer}건` : '',
        ...data.reasons, showLabel ? data.source : '', `자료 제공 범위 ${data.coverage}`].filter(Boolean).join(' · ')}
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
    omitted: valid.omitted, partial: valid.partial };
}

function useAdministrative(enabled: boolean, viewport: Viewport | null) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ viewport: Viewport; data: Awaited<ReturnType<typeof loadAdministrative>> | null }>();
  useEffect(() => {
    if (!enabled || !viewport) { setResult(undefined); return; }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadAdministrative(viewport, controller.signal).then(data => {
        if (!controller.signal.aborted) setResult({ viewport, data });
      }).catch(() => {
        if (!controller.signal.aborted) setResult({ viewport, data: null });
      });
    }, 200);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [enabled, viewport, revision]);
  return { data: enabled && result?.viewport === viewport ? result.data : undefined,
    previous: enabled && viewport && result && viewportOverlaps(result.viewport, viewport) ? result.data : undefined,
    retry: () => { setResult(undefined); setRevision(value => value + 1); } };
}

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

export function useAtlasLayers(active: boolean, currentViewport: Viewport | null, _siteId?: string, referenceTiles = false) {
  const frame = useRef<HTMLDivElement>(null);
  const [showBuildings, setShowBuildings] = useState(true);
  const [showAdministrative, setShowAdministrative] = useState(true);
  const [showParcels, setShowParcels] = useState(true);
  const [selectedPlanning, setSelectedPlanning] = useState<PlanningLayer[]>(['LT_C_UQ111']);
  const viewport = useMemo(() => active && currentViewport ? currentViewport : null,
    [active, currentViewport?.zoom, currentViewport?.bounds[0], currentViewport?.bounds[1], currentViewport?.bounds[2], currentViewport?.bounds[3]]);
  const planningSupported = !!viewport && planningViewportSupported(viewport);
  const eligible = (layer: Layer | 'administrative') => !!viewport && layerEligible(layer, viewport.zoom) &&
    (layer === 'buildings' || layer === 'administrative' || planningSupported);
  const zoningImage = referenceTiles && !!viewport && viewport.zoom >= 12 &&
    !planningSupported && selectedPlanning.includes('LT_C_UQ111');
  const administrativeRequest = useAdministrative(showAdministrative && active && eligible('administrative'), viewport);
  const administrative = administrativeRequest.data;
  const buildingRequest = useLayer(showBuildings && eligible('buildings') ? 'buildings' : null, viewport);
  const zoning = useLayer(selectedPlanning.includes('LT_C_UQ111') && eligible('LT_C_UQ111') ? 'LT_C_UQ111' : null, viewport);
  const landscape = useLayer(selectedPlanning.includes('LT_C_UQ121') && eligible('LT_C_UQ121') ? 'LT_C_UQ121' : null, viewport);
  const height = useLayer(selectedPlanning.includes('LT_C_UQ123') && eligible('LT_C_UQ123') ? 'LT_C_UQ123' : null, viewport);
  const district = useLayer(selectedPlanning.includes('LT_C_UPISUQ161') && eligible('LT_C_UPISUQ161') ? 'LT_C_UPISUQ161' : null, viewport);
  const requests = [zoning, landscape, height, district];
  const keys = Object.keys(planningLayers) as PlanningLayer[];
  const building = buildingRequest.data;
  const plans = requests.map((request, i) => selectedPlanning.includes(keys[i]) && eligible(keys[i]) ? request.data ?? (request.data === undefined ? request.previous : undefined) : undefined);
  const displayedBuilding = eligible('buildings') && showBuildings ? building ?? (building === undefined ? buildingRequest.previous : undefined) : undefined;
  const displayedAdministrative = eligible('administrative') && showAdministrative ? administrative ?? (administrative === undefined ? administrativeRequest.previous : undefined) : undefined;
  const combined: AtlasPolygons = { type: 'FeatureCollection', features: plans.flatMap((plan, i) => (plan?.geometry.features ?? []).map(feature => ({ ...feature, properties: { ...feature.properties, layer: keys[i], color: zoningColor(feature.properties?.label) } }))) };
  const presets = [
    { label: '기본 지도', buildings: true, planning: ['LT_C_UQ111'] as PlanningLayer[] },
    { label: '도시계획', buildings: false, planning: keys },
    { label: '필지 분석', buildings: true, planning: [] },
  ];
  const selectedCount = Number(showAdministrative) + Number(showBuildings) + Number(showParcels) + selectedPlanning.length;
  return {
    frame,
    zoningImage,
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
        <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showAdministrative}
          onChange={event => setShowAdministrative(event.currentTarget.checked)} /> 행정경계</label>
          {showAdministrative && <p className="cv-tech" role="status">{!viewport ? '지도 범위 없음' :
            !eligible('administrative') ? '현재 축척에서 숨김' : administrative === undefined ? (displayedAdministrative ? '갱신 중 · 이전 범위 표시' : '조회 중') : administrative === null ? '조회 실패' :
              [({ ok: '조회 완료', partial: '일부 결과', empty: '조회 결과 0건',
                outside: '지원 범위 밖', unavailable: '자료 사용 불가', query_failed: '조회 실패' })[administrative.state],
                '제공 범위 ' + administrative.coverage, administrative.omitted ? `잘못된 도형 ${administrative.omitted}건 제외` : '',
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
          {key === 'LT_C_UQ111' && zoningImage ? ' · 참고 지도 이미지' :
            selectedPlanning.includes(key) && !eligible(key) ? (viewport && !planningSupported ? ' · 조회 범위를 좁히면 표시' : ' · 확대하면 표시') : ''}</label>,
          selectedPlanning.includes(key) && eligible(key), viewport, requests[i].data, !!plans[i]))}
      </ul></div>
      </div>
      {showAdministrative && (administrative === null || (administrative?.state === 'unavailable' || administrative?.state === 'query_failed')) &&
        <button type="button" className="peak-button" onClick={administrativeRequest.retry}>행정경계 다시 조회</button>}
      {showBuildings && (building === null || ['unavailable', 'query_failed'].includes(building?.state ?? '')) && <button type="button" className="peak-button" onClick={buildingRequest.retry}>건물 다시 조회</button>}
      {keys.map((key, i) => selectedPlanning.includes(key) && (requests[i].data === null ||
        ['unavailable', 'auth_failed', 'provider_failed', 'incomplete', 'invalid_response'].includes(requests[i].data?.state ?? '')) &&
        <button key={key} type="button" className="peak-button" onClick={requests[i].retry}>{planningLayers[key]} 다시 조회</button>)}
      <p className="cv-small">참고용 · 면적·금융 입력에 반영하지 않습니다. 녹지지역은 법정 용도지역이며 실제 식생을 뜻하지 않습니다.</p>
    </section>,
    legend: (zoningImage || combined.features.length || displayedBuilding?.geometry.features.length) ? <div className="cv-parcel-legend" aria-label="지도 범례">
      {zoningImage && <span>도시지역 참고 이미지 · 상세 도형은 확대</span>}
      {Array.from(new Set(combined.features.filter(feature => feature.properties?.layer === 'LT_C_UQ111').map(feature => feature.properties?.label ?? '미분류'))).map(label =>
        <span key={label}><i style={{ background: zoningColor(label), opacity: .6 }} />{label}</span>)}
      {keys.slice(1).map((key, i) => plans[i + 1]?.geometry.features.length ? <span key={key}><i style={{ background: ['#476e86', '#a16b44', '#805d83'][i] }} />{planningLayers[key]}</span> : null)}
      {!!displayedBuilding?.geometry.features.length && <span><i style={{ background: '#766d63', opacity: .55 }} />건물 윤곽</span>}
      {(requests.some(request => request.data === undefined && request.previous) || (building === undefined && displayedBuilding)) && <span>갱신 중 · 이전 범위 표시</span>}
    </div> : null,
    statuses: <>{layerStatus('건물', showBuildings, viewport, building)}
      {keys.map((key, i) => <span key={key}>{layerStatus(planningLayers[key], selectedPlanning.includes(key), viewport, requests[i].data)}</span>)}
    </>,
    showParcels,
    administrative: displayedAdministrative?.geometry,
    administrativeLabels: displayedAdministrative?.features.map(feature => ({ id: feature.properties.code,
      name: feature.properties.label, position: feature.properties.label_position })),
    buildings: displayedBuilding?.geometry,
    planning: combined,
  };
}
