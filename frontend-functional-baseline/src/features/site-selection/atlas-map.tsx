/// <reference types="vite/client" />
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ComponentProps } from 'react';
import { Map, Marker } from 'react-map-gl/maplibre';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { z } from 'zod';

// A local drawing surface for synthetic points. It requires no tile, sprite or glyph service.
const mapStyle = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e9eff8' } }],
} satisfies ComponentProps<typeof Map>['mapStyle'];

interface Props {
  markers: readonly { siteId: string; name: string; longitude: number; latitude: number }[];
  selectedSiteId: string;
  disabled: boolean;
  onSelect: (siteId: string) => void;
}

export default function AtlasMap({ markers, selectedSiteId, disabled, onSelect }: Props) {
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading');
  useEffect(() => {
    if (state !== 'loading') return;
    const timeout = window.setTimeout(() => setState('failed'), 10_000);
    return () => window.clearTimeout(timeout);
  }, [state]);

  if (!markers.length) return null;
  if (state === 'failed') return <p role="status">지도를 사용할 수 없습니다. 후보 목록에서 선택하세요.</p>;

  const longitudes = markers.map(marker => marker.longitude);
  const latitudes = markers.map(marker => marker.latitude);
  return <div role="region" aria-label="Atlas 합성 후보 지도">
    <p className="muted">합성 후보 지도 · 배경 지도 및 실제 위치 정보 없음</p>
    {state === 'loading' && <p role="status">지도를 불러오는 중입니다. 후보 목록에서 계속 선택할 수 있습니다.</p>}
    <Map
      workerUrl={workerUrl}
      initialViewState={{
        bounds: [[Math.min(...longitudes), Math.min(...latitudes)], [Math.max(...longitudes), Math.max(...latitudes)]],
        fitBoundsOptions: { padding: 40, maxZoom: 11 },
      }}
      mapStyle={mapStyle}
      style={{ height: 240 }}
      attributionControl={false}
      renderWorldCopies={false}
      onLoad={event => {
        event.target.once('webglcontextlost', () => setState('failed'));
        setState('ready');
      }}
      onError={() => setState('failed')}
    >
      {state === 'ready' && markers.map(({ siteId, name, longitude, latitude }) =>
        <Marker key={siteId} longitude={longitude} latitude={latitude}>
          <button type="button" disabled={disabled} aria-pressed={siteId === selectedSiteId}
            className={siteId === selectedSiteId ? undefined : 'secondary'}
            onClick={() => onSelect(siteId)}>{name}</button>
        </Marker>)}
    </Map>
  </div>;
}


// The district preview is independent of candidate and redevelopment geometry.
const districtView = { longitude: 126.858, latitude: 37.495, zoom: 10.6 };
const districtAttribution = '행정구 참고: VWorld / 국토교통부 · 원천 판본 미확인';
const districtBackground = {
  id: 'district-background', type: 'background', paint: { 'background-color': '#e9eff8' },
} as const;
const districtRegion = '구로구 주변 행정구 참고 지도';
const districtLoading = '행정구 참고 지도를 불러오는 중입니다.';

const districtStyle = {
  version: 8,
  sources: {
    'guro-reference-wms': {
      type: 'raster',
      tiles: ['/api/atlas/reference-wms?bbox={bbox-epsg-3857}'],
      tileSize: 256,
      attribution: districtAttribution,
    },
  },
  layers: [
    districtBackground,
    { id: 'district-reference-image', type: 'raster', source: 'guro-reference-wms', paint: { 'raster-opacity': 0.85 } },
  ],
} satisfies ComponentProps<typeof Map>['mapStyle'];

function GuroDistrictWmsMap() {
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading');
  useEffect(() => {
    if (state !== 'loading') return;
    const timeout = window.setTimeout(() => setState('failed'), 25_000);
    return () => window.clearTimeout(timeout);
  }, [state]);

  if (state === 'failed') {
    return <p role="status">행정구 참고 지도를 표시하지 못했습니다. 후보 목록과 행정구 필터는 계속 사용할 수 있습니다.</p>;
  }
  return <div role="region" aria-label={districtRegion}>
    <p className="muted">내부 검증용 시군구 경계(WMS 이미지) · 기준 판본 미확인 · 사업지 위치·정비구역 경계 아님</p>
    {state === 'loading' && <p role="status">{districtLoading}</p>}
    <Map
      workerUrl={workerUrl}
      initialViewState={districtView}
      mapStyle={districtStyle}
      style={{ height: 300 }}
      renderWorldCopies={false}
      onLoad={event => {
        event.target.once('webglcontextlost', () => setState('failed'));
        setState('ready');
      }}
      onError={() => setState('failed')}
    />
  </div>;
}

const ring = z.array(z.tuple([z.number(), z.number()])).min(4);
const districtReference = z.object({
  type: z.literal('FeatureCollection'),
  features: z.tuple([z.object({
    type: z.literal('Feature'),
    id: z.literal('11530'),
    properties: z.object({ sig_cd: z.literal('11530') }),
    geometry: z.object({
      type: z.literal('MultiPolygon'),
      coordinates: z.array(z.array(ring).min(1)).min(1),
    }),
  })]),
  source: z.object({
    provider: z.literal('VWorld'),
    layer: z.literal('lt_c_adsigg_info'),
    crs: z.literal('EPSG:4326'),
    retrieved_at: z.iso.datetime({ offset: true }),
    source_edition: z.null(),
    reference_only: z.literal(true),
  }),
});
type DistrictReference = z.infer<typeof districtReference>;

const districtFill = 'district-reference-fill';
const districtLine = 'district-reference-line';

function GuroDistrictVectorMap({ reference, onFailed }: {
  reference: DistrictReference;
  onFailed: () => void;
}) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (ready) return;
    const timeout = window.setTimeout(onFailed, 10_000);
    return () => window.clearTimeout(timeout);
  }, [ready, onFailed]);

  const style = useMemo(() => ({
    version: 8,
    sources: {
      'guro-reference-wfs': { type: 'geojson', data: reference, attribution: districtAttribution },
    },
    layers: [
      districtBackground,
      { id: districtFill, type: 'fill', source: 'guro-reference-wfs',
        paint: { 'fill-color': '#64a5a2', 'fill-opacity': 0.35 } },
      { id: districtLine, type: 'line', source: 'guro-reference-wfs',
        paint: { 'line-color': '#21575f', 'line-width': 2 } },
    ],
  }) satisfies ComponentProps<typeof Map>['mapStyle'], [reference]);

  return <div role="region" aria-label={districtRegion}>
    <p className="muted">내부 검증용 시군구 경계(WFS 벡터) · 기준 판본 미확인 · 사업지 위치·정비구역 경계 아님</p>
    {!ready && <p role="status">{districtLoading}</p>}
    <Map
      workerUrl={workerUrl}
      initialViewState={districtView}
      mapStyle={style}
      style={{ height: 300 }}
      renderWorldCopies={false}
      onLoad={event => event.target.once('webglcontextlost', onFailed)}
      onIdle={event => {
        if (ready) return;
        const features = event.target.queryRenderedFeatures({ layers: [districtFill, districtLine] });
        if (features.some(feature => feature.layer.id === districtFill)
            && features.some(feature => feature.layer.id === districtLine)) setReady(true);
      }}
      onError={onFailed}
    />
  </div>;
}

export function GuroDistrictReferenceMap() {
  const [reference, setReference] = useState<DistrictReference | null>();
  const fallback = useCallback(() => setReference(null), []);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 22_000);
    async function load() {
      try {
        const response = await fetch('/api/atlas/reference-wfs', {
          signal: controller.signal, cache: 'no-store',
        });
        if (!response.ok) throw new Error('Reference boundary unavailable');
        const data = districtReference.parse(await response.json());
        if (active) setReference(data);
      } catch {
        if (active) fallback();
      } finally {
        window.clearTimeout(timeout);
      }
    }
    void load();
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [fallback]);

  if (reference === undefined) return <p role="status">{districtLoading}</p>;
  if (!reference) return <GuroDistrictWmsMap />;
  return <GuroDistrictVectorMap reference={reference} onFailed={fallback} />;
}
