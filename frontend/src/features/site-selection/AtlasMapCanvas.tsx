import type { ReactNode } from 'react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AttributionControl, Layer, Map, ScaleControl, Source, type MapRef } from 'react-map-gl/maplibre';
import { setMaxParallelImageRequests, type Map as MapLibreMap, type StyleSpecification } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { parcelGeoJSON, polygonFeature, type AtlasPolygons } from './atlas-map-geometry';
import type { ParcelFeature } from './parcel-data';
import type { Bounds } from './parcel-projection';
import { StateBlock } from '../../shared/ui/StateBlock';
import type { AtlasProject } from './catalog-contract';

const style: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#f2eee5' } }],
};
const parcelFill = 'atlas-parcel-fill';
const projectPoint = 'atlas-project-point';
const projectSelected = 'atlas-project-selected';
const projectName = 'atlas-project-name';
const interactiveLayers = [projectName, projectSelected, projectPoint, parcelFill];
const fit = { padding: 36, maxZoom: 16, duration: 0 };
const loadTimeout = 20_000;
// Camera extent includes the peninsula and Jeju. Raster coverage is narrower.
export const peninsulaOverview: Bounds = [124, 32.8, 132, 43.3];
const referenceBounds: Bounds = [124, 32, 132, 40];
const referenceAttribution = '<a href="https://www.vworld.kr/" target="_blank" rel="noopener noreferrer">국토교통부 · 브이월드</a>';

function updateOverviewMinimum(instance: MapLibreMap) {
  // The workspace panels float over the map. Keep the zoom floor independent of their padding.
  const zoom = instance.cameraForBounds(peninsulaOverview, { ...fit, absolutePadding: true })?.zoom;
  if (zoom !== undefined) instance.setMinZoom(Math.max(0, zoom));
}

export type AtlasViewport = { bounds: Bounds; zoom: number };

type Props = {
  active: boolean;
  panelPadding?: { left: number; right: number };
  focus: Bounds | null;
  focusRequest?: number;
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
  onRefresh?: () => void;
  refreshLoading?: boolean;
  refreshFailed?: boolean;
  refreshStatus?: string;
  empty?: ReactNode;
  administrative?: AtlasPolygons;
  administrativeLabels?: { id: string; name: string; position: [number, number]; level: string }[];
  projects?: AtlasProject[];
  selectedProjectId?: string;
  onProject?: (project: AtlasProject) => void;
  resetFocus?: Bounds | null;
  buildings?: AtlasPolygons;
  planning?: AtlasPolygons;
  redevelopment?: AtlasPolygons;
  referenceTiles?: boolean;
};

export function AtlasMapCanvas({ active, panelPadding, focus, focusRequest, candidateBounds, resetFocus, loadedBounds, parcels, selected, busy,
  onParcel, onViewportChange, reference, official, search, empty, buildings, planning, redevelopment, administrative, administrativeLabels,
  projects, selectedProjectId, onProject, referenceTiles, onRefresh, refreshLoading, refreshFailed, refreshStatus }: Props) {
  const map = useRef<MapRef>(null);
  const left = panelPadding?.left ?? 36;
  const right = panelPadding?.right ?? 36;
  const fitOptions = useMemo(() => ({
    ...fit,
    padding: { top: 100, bottom: 36, left, right },
  }), [left, right]);
  const cameraFit = panelPadding ? fitOptions : fit;
  const [initialBounds, setInitialBounds] = useState(focus);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [hover, setHover] = useState(false);
  const [tileFailure, setTileFailure] = useState(false);
  const lastFocus = useRef<Bounds | null>(focus);
  const lastFocusRequest = useRef(focusRequest);
  const resizeFrame = useRef<number | undefined>(undefined);
  useEffect(() => () => {
    if (resizeFrame.current !== undefined) cancelAnimationFrame(resizeFrame.current);
  }, []);
  const parcelData = useMemo(() => parcelGeoJSON(parcels, selected, reference, official, search), [parcels, selected, reference, official, search]);
  const adminNames = useMemo(() => ({
    type: 'FeatureCollection' as const,
    features: (administrativeLabels ?? []).map(({ id, name, position, level }) => ({
      type: 'Feature' as const, id, geometry: { type: 'Point' as const, coordinates: position },
      properties: { name, level },
    })),
  }), [administrativeLabels]);
  const projectPoints = useMemo(() => ({
    type: 'FeatureCollection' as const,
    features: (projects ?? []).map(({ record, position, location }) => ({
      type: 'Feature' as const, id: record.catalog_id,
      geometry: { type: 'Point' as const, coordinates: position },
      properties: {
        catalogId: record.catalog_id,
        locationKind: location.kind,
        name: record.raw_fields['구역명칭'],
        selected: selectedProjectId === record.catalog_id,
      },
    })),
  }), [projects, selectedProjectId]);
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
    if (!active || !ready || !focus || !instance?.getContainer().clientWidth) return;
    const requested = focusRequest !== undefined && focusRequest !== lastFocusRequest.current;
    if (!requested && lastFocus.current?.every((value, index) => value === focus[index])) return;
    if (focusRequest !== undefined) lastFocusRequest.current = focusRequest;
    lastFocus.current = focus;
    instance.fitBounds(focus, cameraFit);
  }, [active, ready, focus, focusRequest, cameraFit]);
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
      initialViewState={{ bounds: initialBounds, fitBoundsOptions: cameraFit }}
      attributionControl={false} renderWorldCopies={false} dragRotate={false} touchPitch={false}
      pitchWithRotate={false} maxPitch={0} interactiveLayerIds={interactiveLayers}
      cursor={!busy && hover ? 'pointer' : undefined}
      onMouseMove={event => setHover(Boolean(event.features?.length))}
      onMouseOut={() => setHover(false)}
      onClick={event => {
        if (busy) return;
        const marker = event.features?.find(feature =>
          feature.layer.id === projectSelected || feature.layer.id === projectPoint || feature.layer.id === projectName);
        if (marker && (event.target.getZoom() < 15 || !event.features?.some(f => f.layer.id === parcelFill && f.properties?.selected))) {
          const project = projects?.find(item => item.record.catalog_id === marker.properties.catalogId);
          if (project) { onProject?.(project); return; }
        }
        const parcel = event.features?.find(feature => feature.layer.id === parcelFill);
        if (parcel && typeof parcel.properties.pnu === 'string' &&
            (event.target.getZoom() >= 15 || parcel.properties.reference || parcel.properties.official || parcel.properties.search)) {
          onParcel(parcel.properties.pnu);
          return;
        }
        if (marker) {
          const project = projects?.find(item => item.record.catalog_id === marker.properties.catalogId);
          if (project) onProject?.(project);
        }
      }}
      onLoad={event => {
        event.target.once('webglcontextlost', () => setFailed(true));
        updateOverviewMinimum(event.target);
        setReady(true);
        reportViewport(event.target);
      }}
      onError={event => {
        if (!event.target) setFailed(true);
        const sourceId = 'sourceId' in event ? event.sourceId : null;
        if (sourceId === 'atlas-reference-base') setTileFailure(true);
      }}
      onMoveStart={() => setTileFailure(false)}
      onMoveEnd={event => { if (ready) reportViewport(event.target); }}
      onResize={event => {
        if (!ready || resizeFrame.current !== undefined) return;
        resizeFrame.current = requestAnimationFrame(() => {
          resizeFrame.current = undefined;
          updateOverviewMinimum(event.target);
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
      <Source id="atlas-planning" type="geojson" data={planning ?? emptyOverlay}>
        <Layer id="atlas-planning-fill" type="fill" filter={['==', ['get', 'layer'], 'LT_C_UQ111']}
          paint={{ 'fill-color': ['coalesce', ['get', 'color'], '#a4a7a5'], 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 7, .10, 10, .10, 12, .15, 14, .20, 15, .28] }} />
        <Layer id="atlas-planning-zoning-line" type="line" filter={['==', ['get', 'layer'], 'LT_C_UQ111']}
          paint={{ 'line-color': '#8e8c81', 'line-width': ['interpolate', ['linear'], ['zoom'], 7, .3, 14, .5, 15, .75], 'line-opacity': ['interpolate', ['linear'], ['zoom'], 7, 0, 12, 0, 14, .25, 15, .6] }} />
        <Layer id="atlas-planning-landscape" type="line" filter={['==', ['get', 'layer'], 'LT_C_UQ121']}
          paint={{ 'line-color': '#476e86', 'line-width': 1.75, 'line-dasharray': [2, 2], 'line-opacity': .8 }} />
        <Layer id="atlas-planning-height" type="line" filter={['==', ['get', 'layer'], 'LT_C_UQ123']}
          paint={{ 'line-color': '#a16b44', 'line-width': 1.75, 'line-dasharray': [1, 2], 'line-opacity': .8 }} />
        <Layer id="atlas-planning-district" type="line" filter={['==', ['get', 'layer'], 'LT_C_UPISUQ161']}
          paint={{ 'line-color': '#805d83', 'line-width': 1.75, 'line-dasharray': [4, 2], 'line-opacity': .85 }} />
      </Source>
      <Source id="atlas-buildings" type="geojson" data={buildings ?? emptyOverlay}>
        <Layer id="atlas-buildings-fill" type="fill" paint={{ 'fill-color': '#766d63', 'fill-opacity': .14 }} />
        <Layer id="atlas-buildings-line" type="line" paint={{ 'line-color': '#766d63', 'line-width': .9, 'line-opacity': .7 }} />
      </Source>
      <Source id="atlas-parcels" type="geojson" data={parcelData}>
        <Layer id={parcelFill} type="fill" paint={{
          'fill-color': ['case', ['boolean', ['get', 'selected'], false], '#f4a983', ['boolean', ['get', 'official'], false], '#c57443', ['boolean', ['get', 'reference'], false], '#fce1cf', '#fff'],
          'fill-opacity': ['case', ['any', ['boolean', ['get', 'selected'], false], ['boolean', ['get', 'official'], false], ['boolean', ['get', 'reference'], false]], 0.72, 0.14],
        }} />
        <Layer id="atlas-parcel-official" type="line"
          filter={['==', ['get', 'official'], true]}
          paint={{ 'line-color': '#62351e', 'line-width': 3.5 }} />
        <Layer id="atlas-parcel-search" type="line"
          filter={['==', ['get', 'search'], true]}
          paint={{ 'line-color': '#335f75', 'line-width': 3, 'line-dasharray': [2, 2] }} />
        <Layer id="atlas-parcel-line" type="line" paint={{
          'line-color': ['case', ['boolean', ['get', 'selected'], false], '#7b2610', ['boolean', ['get', 'official'], false], '#673322', '#c4beb3'],
          'line-width': ['case', ['boolean', ['get', 'selected'], false], 2, .9],
        }} />
      </Source>
      <Source id="atlas-redevelopment-reference" type="geojson" data={redevelopment ?? emptyOverlay} attribution={referenceAttribution}>
        <Layer id="atlas-redevelopment-fill" type="fill" paint={{ 'fill-color': '#287d63', 'fill-opacity': ['case', ['boolean', ['get', 'candidate'], false], .24, .08] }} />
        <Layer id="atlas-redevelopment-line" type="line" paint={{ 'line-color': '#287d63', 'line-width': ['case', ['boolean', ['get', 'candidate'], false], 3, 1.5], 'line-dasharray': [4, 2] }} />
      </Source>
      <Source id="atlas-administrative" type="geojson" data={administrative ?? emptyOverlay}>
        <Layer id="atlas-administrative-line" type="line" paint={{
          'line-color': '#7e8990', 'line-width': ['interpolate', ['linear'], ['zoom'], 7, 1.3, 15, .9],
          'line-opacity': .48, 'line-dasharray': [3, 2],
        }} />
      </Source>
      <Source id="atlas-administrative-names" type="geojson" data={adminNames}>
        <Layer id="atlas-administrative-name" type="symbol" maxzoom={16} layout={{
          'text-field': ['get', 'name'], 'text-font': ['sans-serif'],
          'text-size': ['match', ['get', 'level'], 'sido', 15, 'sigungu', 13, 11],
          'text-padding': 6, 'text-variable-anchor': ['center', 'top', 'bottom', 'left', 'right'],
          'text-radial-offset': .25,
        }} paint={{ 'text-color': '#495a63', 'text-opacity': .78, 'text-halo-color': '#faf8f2', 'text-halo-width': 1.5 }} />
      </Source>
      <Source id="atlas-projects" type="geojson" data={projectPoints}>
        <Layer id={projectPoint} type="circle" filter={['!=', ['get', 'selected'], true]} paint={{
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 7, 2, 10, 3, 12, 4, 13, 5, 15, 6, 16, 7],
          'circle-color': '#783b28',
          'circle-stroke-color': '#ffffff', 'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 7, .5, 10, .75, 13, 1, 16, 1.5],
        }} />
        <Layer id={projectSelected} type="circle" filter={['==', ['get', 'selected'], true]} paint={{
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 7, 5, 10, 6, 13, 8, 16, 10],
          'circle-color': '#a54b18',
          'circle-stroke-color': '#ffffff', 'circle-stroke-width': 3,
        }} />
        <Layer id={projectName} type="symbol" minzoom={7} layout={{
          'text-field': ['step', ['zoom'], ['case', ['boolean', ['get', 'selected'], false], ['get', 'name'], ''], 14, ['get', 'name']], 'text-font': ['sans-serif'],
          'text-size': ['case', ['boolean', ['get', 'selected'], false], 13.5, 12],
          'symbol-sort-key': ['case', ['boolean', ['get', 'selected'], false], 0, 1],
          'text-padding': 5, 'text-variable-anchor': ['right', 'left', 'top', 'bottom'],
          'text-radial-offset': .75, 'text-max-width': 13,
        }} paint={{
          'text-color': ['case', ['boolean', ['get', 'selected'], false], '#7b2610', '#4d2618'],
          'text-halo-color': '#ffffff', 'text-halo-width': 2,
        }} />
      </Source>
    </Map>
    {empty}
    {referenceTiles && tileFailure &&
      <p className="cv-atlas-reference-status" role="status">
        일부 배경지도 이미지 조회 실패
      </p>}
    <div className="cv-atlas-map-tools" role="group" aria-label="지도 조작">
      <button type="button" className="peak-button" aria-label="확대" disabled={!ready}
        onClick={() => map.current?.zoomIn({ duration: 0 })}>+</button>
      <button type="button" className="peak-button" aria-label="축소" disabled={!ready}
        onClick={() => map.current?.zoomOut({ duration: 0 })}>−</button>
      {(resetFocus ?? candidateBounds) && <button type="button" className="peak-button" disabled={!ready}
        aria-label="지도 초기화" title={candidateBounds ? '후보 위치로 돌아가기' : '초기 위치로 돌아가기'}
        onClick={() => {
          const target = resetFocus ?? candidateBounds;
          if (target) map.current?.fitBounds(target, cameraFit);
        }}><span className="atlas-reset-compass" aria-hidden="true" /></button>}
      {onRefresh && <button type="button" className="peak-button atlas-map-refresh" data-failed={refreshFailed || undefined}
        disabled={!ready || refreshLoading} aria-label="현재 범위 필지 재조회" aria-busy={refreshLoading}
        title={refreshLoading ? '필지 조회 중' : refreshStatus || '현재 범위 필지 재조회'} onClick={onRefresh}>
        <span className="atlas-refresh-icon" data-loading={refreshLoading || undefined} aria-hidden="true">↻</span>
      </button>}
      {refreshStatus && <span className="atlas-map-inline-status" role="status">{refreshStatus}</span>}
    </div>
  </>;
}

const emptyOverlay: AtlasPolygons = { type: 'FeatureCollection', features: [] };
