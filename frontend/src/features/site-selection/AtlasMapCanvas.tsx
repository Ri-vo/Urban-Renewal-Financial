import type { ReactNode } from 'react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AttributionControl, Layer, Map, Marker, ScaleControl, Source, type MapRef } from 'react-map-gl/maplibre';
import { setMaxParallelImageRequests, type Map as MapLibreMap, type StyleSpecification } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { parcelGeoJSON, polygonFeature, type AtlasPolygons } from './atlas-map-geometry';
import type { ParcelFeature } from './parcel-data';
import type { Bounds } from './parcel-projection';
import { StateBlock } from '../../shared/ui/StateBlock';

const style: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#f2eee5' } }],
};
const parcelFill = 'atlas-parcel-fill';
const interactiveLayers = [parcelFill];
const fit = { padding: 36, maxZoom: 16, duration: 0 };
const loadTimeout = 20_000;
const referenceBounds: Bounds = [124, 32, 132, 40];
const referenceAttribution = '<a href="https://www.vworld.kr/" target="_blank" rel="noopener noreferrer">국토교통부 · 브이월드</a>';

export type AtlasViewport = { bounds: Bounds; zoom: number };

type Props = {
  active: boolean;
  focus: Bounds | null;
  candidateBounds: Bounds | null;
  loadedBounds: Bounds | null;
  parcels: ParcelFeature[];
  selected: ReadonlySet<string>;
  reference: ReadonlySet<string>;
  official: ReadonlySet<string>;
  search: ReadonlySet<string>;
  busy: boolean;
  onParcel: (pnu: string) => void;
  /** Initial and settled camera bounds, including container resizes. WGS84 west/south/east/north. */
  onViewportChange?: (viewport: AtlasViewport) => void;
  empty?: ReactNode;
  administrative?: AtlasPolygons;
  administrativeLabels?: { id: string; name: string; position: [number, number] }[];
  buildings?: AtlasPolygons;
  planning?: AtlasPolygons;
  referenceTiles?: boolean;
  zoningImage?: boolean;
};

export function AtlasMapCanvas({ active, focus, candidateBounds, loadedBounds, parcels, selected, busy,
  onParcel, onViewportChange, reference, official, search, empty, buildings, planning, administrative, administrativeLabels, referenceTiles, zoningImage }: Props) {
  const map = useRef<MapRef>(null);
  const [initialBounds, setInitialBounds] = useState(focus);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [hover, setHover] = useState(false);
  const [tileFailure, setTileFailure] = useState<'base' | 'zoning' | null>(null);
  const lastFocus = useRef<Bounds | null>(focus);
  const resizeFrame = useRef<number | undefined>(undefined);
  useEffect(() => () => {
    if (resizeFrame.current !== undefined) cancelAnimationFrame(resizeFrame.current);
  }, []);
  const parcelData = useMemo(() => parcelGeoJSON(parcels, selected, reference, official, search), [parcels, selected, reference, official, search]);
  const coverage = useMemo<AtlasPolygons>(() => {
    if (!loadedBounds) return { type: 'FeatureCollection', features: [] };
    const [w, s, e, n] = loadedBounds;
    return { type: 'FeatureCollection', features: [polygonFeature('loaded', [[[
      [w, s], [e, s], [e, n], [w, n], [w, s],
    ]]])] };
  }, [loadedBounds]);
  useEffect(() => {
    if (focus && !initialBounds) {
      lastFocus.current = focus;
      setInitialBounds(focus);
    }
  }, [focus, initialBounds]);

  useEffect(() => {
    if (!initialBounds || ready || failed) return;
    const timer = window.setTimeout(() => setFailed(true), loadTimeout);
    return () => window.clearTimeout(timer);
  }, [initialBounds, ready, failed]);

  const reportViewport = useCallback((instance: MapLibreMap) => {
    if (!active || !onViewportChange) return;
    const bounds = instance.getBounds();
    const rounded = (value: number) => Number(value.toFixed(5));
    onViewportChange({
      bounds: [rounded(bounds.getWest()), rounded(bounds.getSouth()), rounded(bounds.getEast()), rounded(bounds.getNorth())],
      zoom: Number(instance.getZoom().toFixed(1)),
    });
  }, [active, onViewportChange]);

  const fitFocus = useCallback(() => {
    const instance = map.current;
    if (!active || !ready || !focus || !instance || lastFocus.current?.every((value, index) => value === focus[index]) || !instance.getContainer().clientWidth) return;
    lastFocus.current = focus;
    instance.fitBounds(focus, fit);
  }, [active, ready, focus]);
  useEffect(fitFocus, [fitFocus]);

  useEffect(() => {
    if (referenceTiles) setMaxParallelImageRequests(4);
  }, [referenceTiles]);

  if (failed) return <div className="cv-atlas-map-fallback">
    <StateBlock tone="error" title="지도를 표시할 수 없습니다" compact
      action={<button type="button" className="peak-button" onClick={() => {
        const bounds = focus ?? initialBounds;
        lastFocus.current = bounds;
        setInitialBounds(bounds);
        setReady(false);
        setFailed(false);
      }}>지도 다시 열기</button>}>
      등록 후보 목록과 주소 검색을 계속 사용할 수 있습니다.
    </StateBlock>
    {empty}
  </div>;
  if (!initialBounds) return empty;

  return <>
    <Map ref={map} workerUrl={workerUrl} mapStyle={style} style={{ width: '100%', height: '100%' }}
      initialViewState={{ bounds: initialBounds, fitBoundsOptions: fit }}
      attributionControl={false} renderWorldCopies={false} dragRotate={false} touchPitch={false}
      pitchWithRotate={false} maxPitch={0} interactiveLayerIds={interactiveLayers}
      cursor={!busy && hover ? 'pointer' : undefined}
      onMouseMove={event => setHover(Boolean(event.features?.length))}
      onMouseOut={() => setHover(false)}
      onClick={event => {
        const pnu: unknown = event.features?.[0]?.properties.pnu;
        if (!busy && typeof pnu === 'string') onParcel(pnu);
      }}
      onLoad={event => {
        event.target.once('webglcontextlost', () => setFailed(true));
        setReady(true);
        reportViewport(event.target);
      }}
      onError={event => {
        if (!event.target) setFailed(true);
        const sourceId = 'sourceId' in event ? event.sourceId : null;
        if (sourceId === 'atlas-reference-base') setTileFailure('base');
        if (sourceId === 'atlas-zoning-image') setTileFailure(previous => previous ?? 'zoning');
      }}
      onMoveStart={() => setTileFailure(null)}
      onMoveEnd={event => { if (ready) reportViewport(event.target); }}
      onResize={event => {
        if (!ready || resizeFrame.current !== undefined) return;
        resizeFrame.current = requestAnimationFrame(() => {
          resizeFrame.current = undefined;
          reportViewport(event.target);
        });
      }}
    >
      {referenceTiles && <>
        <Source id="atlas-reference-base" type="raster" tiles={['/api/atlas/reference-tiles/base/{z}/{x}/{y}.png']}
          tileSize={256} minzoom={7} maxzoom={18} bounds={referenceBounds} attribution={referenceAttribution}>
          <Layer id="atlas-reference-base-layer" type="raster" paint={{
            'raster-opacity': .78, 'raster-saturation': -.55, 'raster-contrast': -.12,
          }} />
        </Source>
        <AttributionControl position="bottom-left" compact={false} />
      </>}
      <ScaleControl position="bottom-right" unit="metric" />
      <Source id="atlas-loaded" type="geojson" data={coverage}>
        <Layer id="atlas-loaded-fill" type="fill" paint={{ 'fill-color': '#faf8f2', 'fill-opacity': referenceTiles ? .2 : 1 }} />
        <Layer id="atlas-loaded-line" type="line" paint={{ 'line-color': '#817363', 'line-width': 1.5, 'line-dasharray': [3, 3] }} />
      </Source>
      <Source id="atlas-administrative" type="geojson" data={administrative ?? emptyOverlay}>
        <Layer id="atlas-administrative-line" type="line" paint={{ 'line-color': '#6d7980', 'line-width': 1.5, 'line-dasharray': [3, 2] }} />
      </Source>
      {administrativeLabels?.map(label => <Marker key={label.id} longitude={label.position[0]} latitude={label.position[1]}>
        <span className="cv-atlas-admin-label">{label.name}</span>
      </Marker>)}
      {zoningImage && <Source id="atlas-zoning-image" type="raster"
        tiles={['/api/atlas/reference-tiles/zoning/{z}/{x}/{y}.png']} tileSize={256} minzoom={12} maxzoom={18}
        bounds={referenceBounds} attribution={referenceAttribution}>
        <Layer id="atlas-zoning-image-layer" type="raster" paint={{ 'raster-opacity': .45 }} />
      </Source>}
      <Source id="atlas-planning" type="geojson" data={planning ?? emptyOverlay}>
        <Layer id="atlas-planning-fill" type="fill" filter={['==', ['get', 'layer'], 'LT_C_UQ111']}
          paint={{ 'fill-color': ['coalesce', ['get', 'color'], '#a4a7a5'], 'fill-opacity': .5 }} />
        <Layer id="atlas-planning-zoning-line" type="line" filter={['==', ['get', 'layer'], 'LT_C_UQ111']}
          paint={{ 'line-color': '#77766c', 'line-width': 1 }} />
        <Layer id="atlas-planning-landscape" type="line" filter={['==', ['get', 'layer'], 'LT_C_UQ121']}
          paint={{ 'line-color': '#476e86', 'line-width': 2, 'line-dasharray': [2, 2] }} />
        <Layer id="atlas-planning-height" type="line" filter={['==', ['get', 'layer'], 'LT_C_UQ123']}
          paint={{ 'line-color': '#a16b44', 'line-width': 2, 'line-dasharray': [1, 2] }} />
        <Layer id="atlas-planning-district" type="line" filter={['==', ['get', 'layer'], 'LT_C_UPISUQ161']}
          paint={{ 'line-color': '#805d83', 'line-width': 2, 'line-dasharray': [4, 2] }} />
      </Source>
      <Source id="atlas-buildings" type="geojson" data={buildings ?? emptyOverlay}>
        <Layer id="atlas-buildings-fill" type="fill" paint={{ 'fill-color': '#766d63', 'fill-opacity': .15 }} />
        <Layer id="atlas-buildings-line" type="line" paint={{ 'line-color': '#766d63', 'line-width': 1 }} />
      </Source>
      <Source id="atlas-parcels" type="geojson" data={parcelData}>
        <Layer id={parcelFill} type="fill" paint={{
          'fill-color': ['case', ['boolean', ['get', 'selected'], false], '#f4a983', ['boolean', ['get', 'official'], false], '#c57443', ['boolean', ['get', 'reference'], false], '#fce1cf', '#fff'],
          'fill-opacity': ['case', ['any', ['boolean', ['get', 'selected'], false], ['boolean', ['get', 'official'], false], ['boolean', ['get', 'reference'], false]], 0.85, 0.25],
        }} />
        <Layer id="atlas-parcel-official" type="line"
          filter={['==', ['get', 'official'], true]}
          paint={{ 'line-color': '#62351e', 'line-width': 4 }} />
        <Layer id="atlas-parcel-search" type="line"
          filter={['==', ['get', 'search'], true]}
          paint={{ 'line-color': '#335f75', 'line-width': 3, 'line-dasharray': [2, 2] }} />
        <Layer id="atlas-parcel-line" type="line" paint={{
          'line-color': ['case', ['boolean', ['get', 'selected'], false], '#7b2610', ['boolean', ['get', 'official'], false], '#673322', '#b6afa3'],
          'line-width': ['case', ['boolean', ['get', 'selected'], false], 2, 1],
        }} />
      </Source>
    </Map>
    {empty}
    {(referenceTiles && tileFailure === 'base' || zoningImage && tileFailure === 'zoning') &&
      <p className="cv-atlas-reference-status" role="status">
        {tileFailure === 'base' ? '일부 배경지도 이미지 조회 실패' : '일부 도시지역 참고 이미지 조회 실패'}
      </p>}
    <div className="cv-atlas-map-tools" role="group" aria-label="지도 조작">
      <button type="button" className="peak-button" aria-label="확대" disabled={!ready}
        onClick={() => map.current?.zoomIn({ duration: 0 })}>+</button>
      <button type="button" className="peak-button" aria-label="축소" disabled={!ready}
        onClick={() => map.current?.zoomOut({ duration: 0 })}>−</button>
      <button type="button" className="peak-button" disabled={!ready || !candidateBounds}
        onClick={() => { if (candidateBounds) map.current?.fitBounds(candidateBounds, fit); }}>후보 위치</button>
    </div>
  </>;
}

const emptyOverlay: AtlasPolygons = { type: 'FeatureCollection', features: [] };
