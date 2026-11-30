import type { ReactNode } from 'react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { z } from 'zod';
import { MAP_HEIGHT, MAP_WIDTH, type parcelProjection, type Position } from './parcel-projection';

const planningLayers = {
  LT_C_UQ111: '도시지역',
  LT_C_UQ121: '경관지구',
  LT_C_UQ123: '고도지구',
  LT_C_UPISUQ161: '지구단위계획',
};
type PlanningLayer = keyof typeof planningLayers;
type Layer = 'buildings' | PlanningLayer;
type Projection = NonNullable<ReturnType<typeof parcelProjection>>;
type Viewport = { projection: Projection; zoom: number };

const point = z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]);
const ring = z.array(point).min(4).refine(points => {
  const first = points[0];
  const last = points[points.length - 1];
  return first[0] === last[0] && first[1] === last[1] &&
    new Set(points.slice(0, -1).map(p => p.join(','))).size >= 3;
});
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

export function renderLayerFeatures(rows: unknown[], project: (point: Position) => Position) {
  const paths = new Map<string, { path: { id: string; d: string }; rendered: Set<string> }>();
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
    const existing = paths.get(id);
    const rendered = existing?.rendered ?? new Set<string>();
    const d = valid.map(part => part.map(points => 'M' + points.map(project).map(p => p.join(',')).join('L') + 'Z').join(''))
      .filter(path => {
        if (rendered.has(path)) return false;
        rendered.add(path);
        return true;
      }).join('');
    if (!d) {
      duplicates++;
      continue;
    }
    if (valid.length !== parts.length) partial++;
    if (existing) {
      existing.path.d += d;
      duplicates++;
    } else {
      paths.set(id, { path: { id, d }, rendered });
    }
  }
  return { paths: Array.from(paths.values(), entry => entry.path), omitted, partial, duplicates };
}

const states = {
  ok: '조회 완료', partial: '부분 결과', zoom_in_required: '축척 또는 범위 제한',
  zoom_in: '조회 범위 초과', outside: '제공 범위 밖', no_result: '조회 결과 0건',
  unavailable: '미설정 또는 제공처 응답 불가', query_failed: '건물 인덱스 조회 실패',
};

async function loadLayer(layer: Layer, viewport: Viewport, signal: AbortSignal) {
  const { bbox, project } = viewport.projection;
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
  const shapes = renderLayerFeatures(drawable ? reply.features : [], project);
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
  const [result, setResult] = useState<{
    layer: Layer; viewport: Viewport; data: Awaited<ReturnType<typeof loadLayer>> | null;
  }>();
  useEffect(() => {
    setResult(undefined);
    if (!layer || !viewport) return;
    const controller = new AbortController();
    void loadLayer(layer, viewport, controller.signal).then(data => {
      if (!controller.signal.aborted) setResult({ layer, viewport, data });
    }).catch(() => {
      if (!controller.signal.aborted) setResult({ layer, viewport, data: null });
    });
    return () => controller.abort();
  }, [layer, viewport]);
  return result?.layer === layer && result.viewport === viewport ? result.data : undefined;
}

type LayerResult = ReturnType<typeof useLayer>;

function layerStatus(label: string, enabled: boolean, viewport: Viewport | null, data: LayerResult, showLabel = true) {
  if (!enabled) return null;
  return <p className="cv-tech" role="status" data-atlas-layer-status={label}>
    {showLabel && <><strong>{label}</strong>{' · '}</>}
    {!viewport ? '표시할 필지 범위 없음' : data === undefined ? '조회 중' : data === null ? '레이어 응답 처리 실패' :
      [data.status, `응답 ${data.provided}건 / 표시 ${data.paths.length}건`,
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

export function useAtlasLayers(active: boolean, projection: Projection | null) {
  const svg = useRef<SVGSVGElement>(null);
  const [pixelsPerUnit, setPixelsPerUnit] = useState(0);
  const [showBuildings, setShowBuildings] = useState(false);
  const [selectedPlanning, setSelectedPlanning] = useState<PlanningLayer | null>(null);
  useEffect(() => {
    const element = svg.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setPixelsPerUnit(Math.min(width / MAP_WIDTH, height / MAP_HEIGHT));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const zoom = projection && pixelsPerUnit > 0 ? projection.zoom(pixelsPerUnit) : null;
  const viewport = useMemo(() => active && projection && zoom !== null ? { projection, zoom } : null,
    [active, projection, zoom]);
  const building = useLayer(showBuildings ? 'buildings' : null, viewport);
  const plan = useLayer(selectedPlanning, viewport);
  return {
    svg,
    controls: <section className="cv-surface cv-layer-panel" aria-labelledby="atlas-layer-title">
      <h3 id="atlas-layer-title">레이어</h3>
      <ul>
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
      <p className="cv-small">참고용 · 면적·금융 입력에 반영하지 않습니다{(showBuildings || selectedPlanning) && viewport ? ` · 표시 범위 등가 zoom ${viewport.zoom} · 지도 직접 이동·확대 미지원` : ''}</p>
    </section>,
    legend: (plan?.paths.length || building?.paths.length) ? <div className="cv-parcel-legend" aria-label="지도 범례">
      {!!plan?.paths.length && selectedPlanning && <span><i style={{ background: '#3c72a0', opacity: .5 }} />{planningLayers[selectedPlanning]}</span>}
      {!!building?.paths.length && <span><i style={{ background: '#51392c', opacity: .55 }} />건물 윤곽</span>}
    </div> : null,
    statuses: <>
      {layerStatus('건물', showBuildings, viewport, building)}
      {layerStatus(selectedPlanning ? planningLayers[selectedPlanning] : '', !!selectedPlanning, viewport, plan)}
      {(showBuildings || selectedPlanning) && <p className="cv-tech">
        {viewport && `표시 범위 등가 zoom ${viewport.zoom} · `}지도 직접 이동·확대 미지원 · 참고 표시
      </p>}
    </>,
    overlay: <g pointerEvents="none" aria-hidden="true">
      {plan?.paths.map(path => <path key={path.id} data-atlas-layer="planning"
        d={path.d} fill="#3c72a0" fillOpacity=".25" fillRule="evenodd" stroke="#315d80" />)}
      {building?.paths.map(path => <path key={path.id} data-atlas-layer="buildings"
        d={path.d} fill="#51392c" fillOpacity=".45" fillRule="evenodd" stroke="#51392c" />)}
    </g>,
  };
}
