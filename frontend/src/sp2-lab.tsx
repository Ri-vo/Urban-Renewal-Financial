/// <reference types="vite/client" />
/** SP2 isolated mock-only browser replay. Not imported by the product UI. */
import { useEffect, useMemo, useRef, useState } from 'react';
import type { ComponentProps } from 'react';
import { createRoot } from 'react-dom/client';
import { Map } from 'react-map-gl/maplibre';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import { z } from 'zod';
import 'maplibre-gl/dist/maplibre-gl.css';

const id = 'mock:sp2:alpha';
const scenarioOptions = [
  'valid', 'concave', 'hole', 'multipolygon',
  'rights_revoked', 'rights_unknown', 'stale',
  'mixed_site', 'invalid_crs', 'invalid_polygon',
] as const;
type Scenario = typeof scenarioOptions[number];
const featureCommon = z.object({
  type: z.literal('Feature'),
  id: z.string(),
  properties: z.object({
    kind: z.enum(['project_reference_polygon', 'derived_representative_point']),
    site_id: z.literal(id), reference_only: z.literal(true),
    legal_effective_at: z.null(),
  }),
  geometry: z.object({ type: z.string(), coordinates: z.unknown() }),
});
const fixtureSchema = z.object({
  type: z.literal('FeatureCollection'),
  features: z.tuple([featureCommon, featureCommon]),
  source: z.object({
    source_namespace: z.literal('sp2_synthetic_fixture'),
    source_record_id: z.literal(id), snapshot: z.literal('sp2-synthetic-v1'),
    display_status: z.literal('mock_only'), legal_claim_eligible: z.literal(false),
    legal_effective_at: z.null(),
    render_crs: z.literal('EPSG:4326'),
    usage_rights: z.object({
      status: z.literal('synthetic_granted'),
      real_data_delivery: z.literal(false),
      public_redistribution: z.literal(false),
    }),
  }),
});
type Bundle = z.infer<typeof fixtureSchema>;
const fill = 'sp2-reference-fill';
const line = 'sp2-reference-line';
const point = 'sp2-derived-point';
const background = {
  id: 'sp2-background', type: 'background', paint: { 'background-color': '#eaf1f8' },
} as const;

function validated(payload: unknown): Bundle {
  const result = fixtureSchema.parse(payload);
  if (result.features[0].properties.kind !== 'project_reference_polygon' ||
      result.features[1].properties.kind !== 'derived_representative_point' ||
      !['Polygon', 'MultiPolygon'].includes(result.features[0].geometry.type) ||
      result.features[1].geometry.type !== 'Point' ||
      result.features[0].id !== id + ':reference' ||
      result.features[1].id !== id + ':derived-point') throw Error('invalid_sp2_fixture');
  return result;
}

function SyntheticMap({ bundle, onFailure }: { bundle: Bundle; onFailure: (reason: string) => void }) {
  const [rendered, setRendered] = useState(false);
  const [chosen, setChosen] = useState(false);
  const [visibleLayers, setVisibleLayers] = useState<string[]>([]);
  useEffect(() => {
    setRendered(false);
    setChosen(false);
    setVisibleLayers([]);
  }, [bundle]);
  const style = useMemo(() => ({
    version: 8,
    sources: {
      'sp2-project-reference': {
        type: 'geojson',
        // This is a zod-checked, server-generated fixture. No real-source path exists.
        data: JSON.parse(JSON.stringify({ type: 'FeatureCollection', features: bundle.features })),
      },
    },
    layers: [
      background,
      { id: fill, type: 'fill', source: 'sp2-project-reference',
        filter: ['==', ['get', 'kind'], 'project_reference_polygon'],
        paint: { 'fill-color': '#67a6a4', 'fill-opacity': 0.45 } },
      { id: line, type: 'line', source: 'sp2-project-reference',
        filter: ['==', ['get', 'kind'], 'project_reference_polygon'],
        paint: { 'line-color': '#174c62', 'line-width': 3 } },
      { id: point, type: 'circle', source: 'sp2-project-reference',
        filter: ['==', ['get', 'kind'], 'derived_representative_point'],
        paint: { 'circle-color': '#cd572f', 'circle-radius': 9,
                 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } },
    ],
  }) satisfies ComponentProps<typeof Map>['mapStyle'], [bundle]);

  useEffect(() => {
    if (rendered) return;
    const timeout = window.setTimeout(() => onFailure('render_timeout'), 20000);
    return () => window.clearTimeout(timeout);
  }, [rendered, onFailure]);

  return <section role="region" aria-label="SP2 합성 참고 도형 지도">
    <p>합성 참고 Polygon · 비공식 내부점 · 실제 사업지 좌표 아님 · 법적 경계 아님</p>
    {!rendered && <p role="status">합성 도형을 렌더링하는 중입니다. 관측 레이어: {visibleLayers.join(', ') || '없음'}</p>}
    <Map workerUrl={workerUrl}
      initialViewState={{
        bounds: [[126.79, 37.39], [126.91, 37.48]],
        fitBoundsOptions: { padding: 32, maxZoom: 12 },
      }}
      mapStyle={style} style={{ height: 360 }} attributionControl={false}
      renderWorldCopies={false} interactiveLayerIds={[point]}
      onClick={event => {
        if (event.features?.some(feature => feature.layer.id === point)) setChosen(true);
      }}
      onLoad={event => event.target.once('webglcontextlost', () => onFailure('webgl_context_lost'))}
      onError={event => onFailure('map_error:' + (event.error?.message || 'unknown'))}
      onIdle={event => {
        if (rendered) return;
        const visible = new Set(event.target.queryRenderedFeatures({
          layers: [fill, line, point],
        }).map(feature => feature.layer.id));
        const observed = [...visible].sort();
        setVisibleLayers(previous => previous.join('|') === observed.join('|') ? previous : observed);
        if ([fill, line, point].every(name => visible.has(name))) setRendered(true);
      }}
    />
    {rendered && <p role="status">합성 Polygon·경계선·파생 Point 렌더링 확인</p>}
    <button type="button" onClick={() => setChosen(true)} disabled={!rendered}>합성 대표점 선택</button>
    {chosen && <p>선택한 합성 Site: {id} · 비공식 참고 위치</p>}
  </section>;
}

function Lab() {
  const [scenario, setScenario] = useState<Scenario>('valid');
  const currentScenario = useRef<Scenario>('valid');
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [pending, setPending] = useState(true);
  const [reason, setReason] = useState('');
  const [mapFailed, setMapFailed] = useState(false);
  const [mapFailureReason, setMapFailureReason] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    // Preserve the MapLibre container across successful scenario switches.
    // Clear it only if the new request is denied or invalid.
    setPending(true); setReason(''); setMapFailed(false); setMapFailureReason('');
    async function load() {
      try {
        const response = await fetch('/api/atlas/sp2-synthetic-reference?scenario=' + scenario, {
          signal: controller.signal, cache: 'no-store',
        });
        const payload: unknown = await response.json();
        if (!response.ok) {
          const error = z.object({ error: z.string() }).parse(payload);
          throw Error(error.error);
        }
        if (!controller.signal.aborted) setBundle(validated(payload));
      } catch (error) {
        if (!controller.signal.aborted) {
          setBundle(null);
          setReason(error instanceof Error ? error.message : 'invalid_response');
        }
      } finally {
        if (!controller.signal.aborted) setPending(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [scenario]);
  return <main style={{ maxWidth: 760, margin: '0 auto', padding: 24, fontFamily: 'system-ui, sans-serif' }}>
    <h1>SP2 · 합성 Geometry 기술 실험</h1>
    <p>개발 전용 · 실제 고척4 좌표·지적정보 없음 · 상용 배포 승인 아님</p>
    <label htmlFor="scenario">합성 반례 선택 </label>
    <select id="scenario" value={scenario} onChange={event => {
      const next = event.target.value as Scenario;
      currentScenario.current = next;
      setScenario(next);
    }}>
      {scenarioOptions.map(value => <option key={value} value={value}>{value}</option>)}
    </select>
    {pending && <p role="status">합성 계약을 불러오는 중입니다. 이전 지도는 새 결과가 검증될 때까지 참고 상태입니다.</p>}
    {reason && <p role="status">합성 도형 차단: {reason} · 목록 fallback</p>}
    {bundle && !mapFailed && !reason && <SyntheticMap bundle={bundle}
      onFailure={reason => {
        if (currentScenario.current !== scenario) return; // stale MapLibre events after unmount
        setMapFailed(true); setMapFailureReason(reason);
      }} />}
    {mapFailed && <p role="status">합성 지도 렌더 실패 · 목록 fallback · {mapFailureReason}</p>}
    {!pending && (!bundle || mapFailed) && <p>합성 후보 목록: {id} · 지도와 독립된 선택 경로</p>}
    <footer><small>Source: SP2 fabricated fixture only. B1 geometry=null; Legal Rule OFF.</small></footer>
  </main>;
}

createRoot(document.getElementById('root')!).render(<Lab />);
