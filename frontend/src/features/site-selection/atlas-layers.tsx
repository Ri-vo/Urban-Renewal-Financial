import type { ReactNode } from 'react';
import { useEffect, useRef, useState } from 'react';
import { z } from 'zod';
import type { Position } from './parcel-projection';
import type { AtlasViewport } from './AtlasMapCanvas';
import { polygonFeature, validMapRing, type AtlasPolygons } from './atlas-map-geometry';

const planningLayers = {
  LT_C_UQ111: '도시지역',
  LT_C_UQ121: '경관지구',
  LT_C_UQ123: '고도지구',
  LT_C_UPISUQ161: '지구단위계획',
};
type PlanningLayer = keyof typeof planningLayers;
type Layer = 'buildings' | PlanningLayer;
type Viewport = AtlasViewport;

const point = z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]);
const ring = z.array(point).refine(validMapRing);
const polygon = z.array(ring).min(1);
const rawFeature = z.object({
  type: z.literal('Feature'),
  geometry: z.object({ type: z.enum(['Polygon', 'MultiPolygon']), coordinates: z.array(z.unknown()).min(1) }),
  properties: z.object({ building_id: z.string().optional(), label: z.string().nullish() }),
});
const collection = z.object({
  type: z.literal('FeatureCollection'), features: z.array(z.unknown()), coverage: z.string(),
});
const buildings = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in_required', 'unavailable', 'query_failed']),
  source_editions: z.array(z.string()), partial_reasons: z.array(z.string()),
});
const planning = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in', 'outside', 'no_result', 'unavailable']),
  layer: z.string(), extent: z.tuple([z.number(), z.number(), z.number(), z.number()]),
  source: z.string(), observed_at: z.string().nullable(), reference_date: z.string().nullable(),
  omitted_features: z.number().int().nonnegative().default(0),
});

export function renderLayerFeatures(rows: unknown[]) {
  const partsById = new Map<string, Map<string, Position[][]>>();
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
    if (!existing) partsById.set(id, rendered);
  }
  const geometry: AtlasPolygons = { type: 'FeatureCollection',
    features: Array.from(partsById, ([id, parts]) => polygonFeature(id, Array.from(parts.values()))),
  };
  return { geometry, omitted, partial, duplicates };
}

const states = {
  ok: '조회 완료', partial: '부분 결과', zoom_in_required: '축척 또는 범위 제한',
  zoom_in: '조회 범위 초과', outside: '제공 범위 밖', no_result: '조회 결과 0건',
  unavailable: '미설정 또는 제공처 응답 불가', query_failed: '건물 인덱스 조회 실패',
};

export async function loadLayer(layer: Layer, viewport: Viewport, signal: AbortSignal) {
  const bbox = viewport.bounds;
  const params = new URLSearchParams({ bbox: bbox.join(','), view: 'map' });
  const isBuilding = layer === 'buildings';
  params.set(isBuilding ? 'zoom' : 'layer', isBuilding ? String(viewport.zoom) : layer);
  const response = await fetch('/api/atlas/' + (isBuilding ? 'buildings' : 'planning') + '?' + params, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]), cache: 'no-store',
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
  return { ...shapes, source, omittedByServer, reasons, status, provided: reply.features.length,
    coverage: reply.coverage === 'unknown' ? '미확인' : reply.coverage === 'partial' ? '부분' : reply.coverage };
}

function useLayer(layer: Layer | null, viewport: Viewport | null) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{
    layer: Layer; viewport: Viewport; data: Awaited<ReturnType<typeof loadLayer>> | null;
  }>();
  useEffect(() => {
    setResult(undefined);
    if (!layer || !viewport) return;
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
  return { data: result?.layer === layer && result.viewport === viewport ? result.data : undefined, retry: () => { setResult(undefined); setRevision(value => value + 1); } };
}

type LayerResult = ReturnType<typeof useLayer>['data'];

function layerStatus(label: string, enabled: boolean, viewport: Viewport | null, data: LayerResult, showLabel = true) {
  if (!enabled) return null;
  return <p className="cv-tech" role="status" data-atlas-layer-status={label}>
    {showLabel && <><strong>{label}</strong>{' · '}</>}
    {!viewport ? '표시할 필지 범위 없음' : data === undefined ? '조회 중' : data === null ? '레이어 응답 처리 실패' :
      [data.status, `응답 ${data.provided}건 / 표시 ${data.geometry.features.length}건`,
        data.omitted ? `잘못된 도형 ${data.omitted}건 제외` : '',
        data.partial ? `일부 도형 제외 ${data.partial}건` : '',
        data.duplicates ? `중복 객체 ${data.duplicates}건 통합` : '',
        data.omittedByServer ? `제공처 도형 누락 ${data.omittedByServer}건` : '',
        ...data.reasons, data.source, `자료 제공 범위 ${data.coverage}`].filter(Boolean).join(' · ')}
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
  if (s === states.query_failed) return { label: '실패', tone: 'bad' };
  if (s === states.partial || s === states.zoom_in || s === states.zoom_in_required || data.reasons.length || data.omitted || data.partial || data.omittedByServer)
    return { label: '일부', tone: 'sand' };
  return { label: '조회 완료', tone: 'neutral' };
}

function layerRow(label: string, control: ReactNode, enabled: boolean, viewport: Viewport | null, data: LayerResult) {
  const badge = enabled ? layerBadge(viewport, data) : null;
  return <li className="cv-layer-row">
    <div className="cv-layer-top">{control}{badge && <span className={`cv-badge cv-tone-${badge.tone}`}>{badge.label}</span>}</div>
    {enabled && layerStatus(label, enabled, viewport, data, false)}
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
    setResult(undefined);
    if (!enabled || !viewport) return;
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
    retry: () => { setResult(undefined); setRevision(value => value + 1); } };
}

export function useAtlasLayers(active: boolean, currentViewport: Viewport | null, siteId?: string) {
  const frame = useRef<HTMLDivElement>(null);
  const [showBuildings, setShowBuildings] = useState(false);
  const [showAdministrative, setShowAdministrative] = useState(false);
  const [selectedPlanning, setSelectedPlanning] = useState<PlanningLayer | null>(null);
  useEffect(() => {
    setShowBuildings(false);
    setSelectedPlanning(null);
  }, [siteId]);
  const viewport = active ? currentViewport : null;
  const administrativeRequest = useAdministrative(showAdministrative && active, viewport);
  const administrative = administrativeRequest.data;
  const buildingRequest = useLayer(showBuildings ? 'buildings' : null, viewport);
  const planningRequest = useLayer(selectedPlanning, viewport);
  const building = buildingRequest.data;
  const plan = planningRequest.data;
  return {
    frame,
    controls: <section className="cv-surface cv-layer-panel" aria-labelledby="atlas-layer-title">
      <h3 id="atlas-layer-title">레이어</h3>
      <ul>
        <li className="cv-layer-row"><label className="cv-check"><input type="checkbox" checked={showAdministrative}
          onChange={event => setShowAdministrative(event.currentTarget.checked)} /> 행정경계</label>
          {showAdministrative && <p className="cv-tech" role="status">{!viewport ? '지도 범위 없음' :
            administrative === undefined ? '조회 중' : administrative === null ? '조회 실패' :
              [({ ok: '조회 완료', partial: '일부 결과', empty: '조회 결과 0건',
                outside: '지원 범위 밖', unavailable: '자료 사용 불가', query_failed: '조회 실패' })[administrative.state],
                administrative.source && [administrative.source.name, administrative.source.edition,
                  administrative.source.reference_date, administrative.source.classification === 'legal' ? '법정구역' : '행정구역',
                  administrative.source.synthetic ? '합성 자료' : '', administrative.source.license ?? ''].filter(Boolean).join(' · '),
                '제공 범위 ' + administrative.coverage, administrative.omitted ? `잘못된 도형 ${administrative.omitted}건 제외` : '',
              ].filter(Boolean).join(' · ')}</p>}
          {administrative?.source?.url.startsWith('https://') &&
            <a href={administrative.source.url} target="_blank" rel="noreferrer">행정경계 출처</a>}
        </li>
        {layerRow('건물', <label className="cv-check"><input type="checkbox" checked={showBuildings}
          onChange={event => setShowBuildings(event.currentTarget.checked)} /> 건물 윤곽</label>, showBuildings, viewport, building)}
        {layerRow(selectedPlanning ? planningLayers[selectedPlanning] : '', <label className="cv-layer-select">도시계획
          <select value={selectedPlanning ?? ''} onChange={event => {
            const value = event.currentTarget.value;
            setSelectedPlanning(Object.hasOwn(planningLayers, value) ? value as PlanningLayer : null);
          }}>
            <option value="">끄기</option>
            {Object.entries(planningLayers).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>, !!selectedPlanning, viewport, plan)}
      </ul>
      {showAdministrative && (administrative === null || (administrative?.state === 'unavailable' || administrative?.state === 'query_failed')) &&
        <button type="button" className="peak-button" onClick={administrativeRequest.retry}>행정경계 다시 조회</button>}
      {showBuildings && building === null && <button type="button" className="peak-button" onClick={buildingRequest.retry}>건물 다시 조회</button>}
      {selectedPlanning && plan === null && <button type="button" className="peak-button" onClick={planningRequest.retry}>도시계획 다시 조회</button>}
      <p className="cv-small">참고용 · 면적·금융 입력에 반영하지 않습니다{(showBuildings || selectedPlanning) && viewport ? ` · 조회 범위 기준 zoom ${viewport.zoom}` : ''}</p>
    </section>,
    legend: (plan?.geometry.features.length || building?.geometry.features.length) ? <div className="cv-parcel-legend" aria-label="지도 범례">
      {!!plan?.geometry.features.length && selectedPlanning && <span><i style={{ background: '#3c72a0', opacity: .5 }} />{planningLayers[selectedPlanning]}</span>}
      {!!building?.geometry.features.length && <span><i style={{ background: '#51392c', opacity: .55 }} />건물 윤곽</span>}
    </div> : null,
    statuses: <>
      {layerStatus('건물', showBuildings, viewport, building)}
      {layerStatus(selectedPlanning ? planningLayers[selectedPlanning] : '', !!selectedPlanning, viewport, plan)}
      {(showBuildings || selectedPlanning) && <p className="cv-tech">
        {viewport && `조회 범위 기준 zoom ${viewport.zoom} · `}불러온 범위의 레이어 · 참고 표시
      </p>}
    </>,
    administrative: administrative?.geometry,
    administrativeLabels: administrative?.features.map(feature => ({ id: feature.properties.code,
      name: feature.properties.label, position: feature.properties.label_position })),
    buildings: building?.geometry,
    planning: plan?.geometry,
  };
}
