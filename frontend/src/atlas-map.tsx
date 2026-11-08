/// <reference types="vite/client" />
import { useEffect, useState } from 'react';
import type { ComponentProps } from 'react';
import { Map, Marker } from 'react-map-gl/maplibre';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';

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
