/// <reference types="vite/client" />
import { useCallback, useEffect, useRef, useState } from 'react';
import { Layer, Map, NavigationControl, Source } from 'react-map-gl/maplibre';
import type { MapLayerMouseEvent } from 'react-map-gl/maplibre';
import type { Map as LibreMap } from 'maplibre-gl';
import type { FeatureCollection, MultiPolygon, Polygon } from 'geojson';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { z } from 'zod';
import { LatestRequest } from '../../api';

const pilotView = { longitude: 126.85816, latitude: 37.503604, zoom: 17 };
const style = { version: 8, sources: {}, layers: [
  { id: 'background', type: 'background', paint: { 'background-color': '#e9eff8' } },
] } as const satisfies React.ComponentProps<typeof Map>['mapStyle'];

const pnu = z.string().regex(/^[0-9]{19}$/);
const ring = z.array(z.tuple([z.number(), z.number()])).min(4);
const polygon = z.array(ring).min(1);
const geometry = z.discriminatedUnion('type', [
  z.object({ type: z.literal('Polygon'), coordinates: polygon }),
  z.object({ type: z.literal('MultiPolygon'), coordinates: z.array(polygon).min(1) }),
]);
const sourceEdition = z.object({
  region: z.enum(['11', '41']), source_edition: z.string(), reference_date: z.string(),
});
const areaValue = z.number().finite().positive();
const parcelProperties = z.object({
  pnu, address: z.string().nullable(), site_id: z.string().nullish(), map_area_m2: areaValue.nullish(),
})
  .merge(sourceEdition.partial());
const candidateProperties = z.object({ pnu, site_id: z.string(), reference_date: z.string(),
  source_edition: z.string().optional() });

function features<Properties extends z.ZodType>(properties: Properties) {
  return z.array(z.object({
    type: z.literal('Feature'), geometry, properties,
  }));
}

const viewport = z.object({
  type: z.literal('FeatureCollection'),
  state: z.enum(['ok', 'zoom_in_required', 'unavailable', 'query_failed']),
  source_edition: z.string().nullable(),
  reference_date: z.string().nullable(),
  coverage: z.enum(['full', 'partial', 'outside', 'unknown']),
  sources: z.array(sourceEdition).default([]),
  features: features(parcelProperties),
});
const outlines = z.object({
  type: z.literal('FeatureCollection'),
  state: z.literal('ok'),
  source_edition: z.string().nullable(),
  features: features(candidateProperties),
});
const addressCandidate = z.object({
  road_address: z.string(), lot_address: z.string(), pnu: pnu.nullable(), different_road: z.boolean(),
});
const searchResponse = z.object({
  type: z.literal('FeatureCollection'),
  state: z.enum(['matched', 'partial', 'unmatched', 'candidates', 'address_retryable', 'address_service_unavailable']),
  features: features(parcelProperties.merge(sourceEdition)),
  candidates: z.array(addressCandidate).default([]),
});

type ParcelFeature = z.infer<ReturnType<typeof features<typeof parcelProperties>>>[number];
type SearchResponse = z.infer<typeof searchResponse>;
type Viewport = z.infer<typeof viewport>;
const empty: FeatureCollection<Polygon | MultiPolygon> = { type: 'FeatureCollection', features: [] };
const parcelFill = 'atlas-parcel-fill';
const candidateFill = 'atlas-candidate-fill';
const selectedFill = 'atlas-selected-parcel-fill';
const designationLabels = {
  zone: '용도지역',
  district: '용도지구',
  district_unit_plan: '지구단위계획',
} as const;
const designationGroup = z.object({
  state: z.enum(['available', 'empty', 'unavailable', 'failed']),
  items: z.array(z.object({
    code: z.string().nullable(), name: z.string().nullable(), relation: z.string().nullable(),
    reference_date: z.string().nullable(),
  })),
});
const parcelDetails = z.object({
  pnu, source_edition: z.string(), map_area_m2: areaValue.nullable(),
  official_area: z.object({
    value_m2: areaValue, source: z.string(), reference_date: z.string().nullable(),
  }).nullable(),
  designations: z.object({
    source: z.string(), groups: z.object({
      zone: designationGroup, district: designationGroup, district_unit_plan: designationGroup,
    }),
  }),
});
type ParcelDetails = z.infer<typeof parcelDetails>;
type Selection = { feature: ParcelFeature; details?: ParcelDetails | 'failed' };
const areaFormat = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 2 });

function selectedArea({ feature, details }: Selection) {
  if (details && details !== 'failed' && details.official_area) {
    const area = details.official_area;
    return { value: area.value_m2, label: '공식 지적면적', source: area.source, date: area.reference_date,
      mapDerived: false };
  }
  const value = (details && details !== 'failed' ? details.map_area_m2 : null) ?? feature.properties.map_area_m2;
  return value == null ? null : { value, label: '지도 산출 면적',
    source: 'EPSG:5186' + (feature.properties.source_edition ? ' · ' + feature.properties.source_edition : ''),
    date: feature.properties.reference_date, mapDerived: true };
}

function parcelAddress(feature: ParcelFeature) {
  const { address, pnu } = feature.properties;
  const main = Number(pnu.slice(11, 15));
  const sub = Number(pnu.slice(15, 19));
  return address ?? ('지번 ' + (pnu[10] === '2' ? '산' : '') + main + (sub ? '-' + sub : ''));
}

function ParcelDesignations({ selection, onDetails }: {
  selection: Selection;
  onDetails: (feature: ParcelFeature, details: ParcelDetails | 'failed') => void;
}) {
  const { feature, details } = selection;
  const { pnu, source_edition } = feature.properties;
  useEffect(() => {
    if (!source_edition) return;
    const controller = new AbortController();
    const query = new URLSearchParams({ pnu, edition: source_edition });
    void get('/api/atlas/parcel-details?' + query, parcelDetails, controller.signal)
      .then(data => {
        if (data.pnu !== pnu || data.source_edition !== source_edition) throw new Error('atlas_identity_mismatch');
        if (!controller.signal.aborted) onDetails(feature, data);
      }).catch(() => {
        if (!controller.signal.aborted) onDetails(feature, 'failed');
      });
    return () => controller.abort();
  }, [feature, pnu, source_edition, onDetails]);

  const designations = details && details !== 'failed' ? details.designations : undefined;
  return <>
    {designations && <p className="muted">지정현황 출처 · {designations.source}</p>}
    <dl>{(Object.keys(designationLabels) as (keyof typeof designationLabels)[]).map(kind => {
      const group = designations?.groups[kind];
      return <div key={kind}>
        <dt>{designationLabels[kind]}</dt>
        <dd>{group?.state === 'available' ? <ul>{group.items.map((item, index) =>
          <li key={index}>{[item.name, item.code, item.relation,
            item.reference_date && '자료 갱신일 ' + item.reference_date].filter(Boolean).join(' · ')}</li>
        )}</ul> : group?.state === 'empty' ? '조회 결과 없음'
          : group?.state === 'failed' || details === 'failed' ? '조회 실패'
          : group?.state === 'unavailable' || !source_edition ? '자료 미확인'
          : '조회 중'}</dd>
      </div>;
    })}</dl>
  </>;
}

function fitParcel(map: LibreMap, feature: ParcelFeature) {
  const { coordinates, type } = feature.geometry;
  const polygons = type === 'Polygon' ? [coordinates] : coordinates;
  let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity;
  for (const polygon of polygons) {
    for (const [lon, lat] of polygon[0]) {
      west = Math.min(west, lon);
      south = Math.min(south, lat);
      east = Math.max(east, lon);
      north = Math.max(north, lat);
    }
  }
  map.fitBounds([[west, south], [east, north]], { padding: 28, maxZoom: 20, duration: 0 });
}

async function get<T>(path: string, schema: z.ZodType<T>, signal: AbortSignal) {
  const response = await fetch(path, { signal, cache: 'no-store' });
  if (!response.ok) throw new Error('atlas_unavailable');
  return schema.parse(await response.json());
}

function viewportMessage(reply: Viewport | 'failed' | null) {
  if (reply === 'failed' || reply?.state === 'unavailable' || reply?.state === 'query_failed') {
    return '지적 필지를 불러오지 못했습니다.';
  }
  if (!reply) return '지적 필지를 불러오는 중입니다.';
  if (reply.state === 'zoom_in_required') return '필지를 보려면 지도를 확대하세요.';
  if (reply.coverage === 'outside') return '현재 화면은 지적도 적재 범위 밖입니다.';
  if (reply.coverage === 'partial') return '현재 화면의 일부만 지적도 적재 범위에 포함됩니다.';
  if (reply.features.length) {
    const editions = reply.sources.map(source => source.source_edition);
    return '지적 필지 · ' + (editions.join(' · ') || reply.source_edition || '판본 미제공');
  }
  return reply.coverage === 'unknown'
    ? '조회된 필지가 없습니다. 이 화면의 지적도 적재 범위는 확인되지 않았습니다.'
    : '현재 화면에 지적 필지가 없습니다.';
}

export default function AtlasParcelMap({ siteIds, selectedSiteId, disabled, onSelect }: {
  siteIds: ReadonlySet<string>;
  selectedSiteId: string;
  disabled: boolean;
  onSelect: (siteId: string) => void;
}) {
  const [request] = useState(() => new LatestRequest());
  const [searchRequest] = useState(() => new LatestRequest());
  const [selectionRequest] = useState(() => new LatestRequest());
  const [resolution, setResolution] = useState<'pending' | 'unmatched' | 'failed'>();
  const [address, setAddress] = useState('');
  const [search, setSearch] = useState<SearchResponse | 'pending' | 'failed'>();
  const [candidateData, setCandidateData] = useState<z.infer<typeof outlines>>();
  const [reply, setReply] = useState<Viewport | 'failed' | null>(null);
  const [pending, setPending] = useState(true);
  const [selected, setSelected] = useState(() => new globalThis.Map<string, Selection>());
  const rememberDetails = useCallback((feature: ParcelFeature, details: ParcelDetails | 'failed') => {
    setSelected(previous => {
      const key = feature.properties.pnu;
      // Ignore a response from a removed parcel or a previous selection of this PNU.
      if (previous.get(key)?.feature !== feature) return previous;
      return new globalThis.Map(previous).set(key, { feature, details });
    });
  }, []);
  function remove(pnu: string) {
    selectionRequest.invalidate();
    setResolution(undefined);
    setSelected(previous => {
      const next = new globalThis.Map(previous);
      next.delete(pnu);
      return next;
    });
  }
  const mapRef = useRef<LibreMap | null>(null);
  const pendingFocus = useRef<ParcelFeature | undefined>(undefined);
  const inspector = useRef<HTMLHeadingElement>(null);
  const loaded = useRef(false);
  const measurement = useRef<{ reply: Viewport; start: number } | undefined>(undefined);
  const [mapFailed, setMapFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void get('/api/atlas/candidate-outlines', outlines, controller.signal).then(data => {
      if (!controller.signal.aborted) setCandidateData(data);
    }).catch(() => {});
    return () => {
      controller.abort();
      request.invalidate();
      searchRequest.invalidate();
      selectionRequest.invalidate();
    };
  }, [request, searchRequest, selectionRequest]);

  function searchAddress() {
    selectionRequest.invalidate();
    setResolution(undefined);
    setSearch('pending');
    const query = new URLSearchParams({ q: address.trim() });
    void searchRequest.run(signal => get('/api/atlas/address-search?' + query, searchResponse, signal),
      outcome => setSearch('value' in outcome ? outcome.value : 'failed'));
  }

  function resolveCandidate(candidate: z.infer<typeof addressCandidate>) {
    selectionRequest.invalidate();
    if (!candidate.pnu) {
      setResolution('unmatched');
      return;
    }
    setResolution('pending');
    const query = new URLSearchParams({ pnu: candidate.pnu });
    void selectionRequest.run(signal => get('/api/atlas/address-search?' + query, searchResponse, signal),
      outcome => {
        if (!('value' in outcome)) {
          setResolution('failed');
          return;
        }
        const feature = outcome.value.features.find(item => item.properties.pnu === candidate.pnu);
        setResolution(feature ? undefined : 'unmatched');
        if (feature) confirm(feature, true);
      });
  }

  function confirm(feature: ParcelFeature, move: boolean) {
    selectionRequest.invalidate();
    setResolution(undefined);
    const currentViewport = reply && reply !== 'failed' && reply.features.includes(feature)
      ? reply : undefined;
    const properties = {
      ...feature.properties,
      source_edition: feature.properties.source_edition ?? currentViewport?.source_edition ?? undefined,
      reference_date: feature.properties.reference_date ?? currentViewport?.reference_date ?? undefined,
    };
    setSelected(previous => {
      const existing = previous.get(properties.pnu);
      const next = new globalThis.Map(previous);
      // Address confirmation focuses the result even when it is already selected.
      next.delete(properties.pnu);
      if (!existing || move) {
        const useExisting = existing?.feature.properties.source_edition === properties.source_edition;
        next.set(properties.pnu, useExisting && existing ? existing : { feature: { ...feature, properties } });
      }
      return next;
    });
    if (move) {
      if (mapRef.current) fitParcel(mapRef.current, feature);
      else pendingFocus.current = feature;
    }
    const site = candidateData?.features.find(item => item.properties.pnu === feature.properties.pnu);
    const siteId = properties.site_id ?? site?.properties.site_id;
    if (!disabled && siteId && (move || !selected.has(properties.pnu))) onSelect(siteId);
    else requestAnimationFrame(() => inspector.current?.focus({ preventScroll: true }));
  }

  function refresh(map: LibreMap) {
    const start = performance.now();
    measurement.current = undefined;
    setPending(true);
    const bounds = map.getBounds();
    const query = new URLSearchParams({
      bbox: [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()].join(','),
      zoom: String(map.getZoom()),
    });
    void request.run(signal => get('/api/atlas/parcels?' + query, viewport, signal), outcome => {
      if ('value' in outcome && outcome.value.state === 'ok' && outcome.value.features.length) {
        measurement.current = { reply: outcome.value, start };
      }
      setReply('value' in outcome ? outcome.value : 'failed');
      setPending(false);
    });
  }

  function select(event: MapLayerMouseEvent) {
    const selection = event.features?.find(feature => feature.layer.id === selectedFill &&
      selected.has(feature.properties.pnu));
    if (selection) {
      remove(selection.properties.pnu);
      return;
    }
    const candidate = event.features?.find(feature => feature.layer.id === candidateFill);
    if (candidate) {
      const props = candidateProperties.safeParse(candidate.properties);
      if (props.success && siteIds.has(props.data.site_id)) {
        const outline = candidateData?.features.find(item => item.properties.pnu === props.data.pnu);
        const current = reply && reply !== 'failed' && reply.features.find(item => item.properties.pnu === props.data.pnu);
        if (current) confirm(current, false);
        else if (outline) confirm({ ...outline, properties: { ...outline.properties, address: null,
          source_edition: outline.properties.source_edition ?? candidateData?.source_edition ?? undefined } }, false);
        return;
      }
    }
    const parcel = event.features?.find(feature => feature.layer.id === parcelFill);
    const clickedPnu = pnu.safeParse(parcel?.properties?.pnu);
    if (clickedPnu.success && reply && reply !== 'failed' && reply.state === 'ok') {
      const current = reply.features.find(feature => feature.properties.pnu === clickedPnu.data);
      if (current) confirm(current, false);
    }
  }

  if (mapFailed) return <p role="status">지도를 표시하지 못했습니다. 후보 목록을 사용하세요.</p>;
  const parcels = reply && reply !== 'failed' && reply.state === 'ok' ? reply.features : [];
  const candidates = candidateData?.features.filter(feature => siteIds.has(feature.properties.site_id)) ?? [];
  const selections = Array.from(selected.values());
  const areas = selections.map(selectedArea);
  const included = areas.filter(area => area !== null);
  const total = included.reduce((sum, area) => sum + area.value, 0);
  return <div role="region" aria-label="Atlas 지적 필지 지도" style={{ gridColumn: '1 / -1', minWidth: 0 }}>
    <p className="muted">등록 후보 필지와 지적도 참고 경계</p>
    <div role="search" aria-label="Atlas 주소 검색">
      <form onSubmit={event => { event.preventDefault(); searchAddress(); }}>
        <label htmlFor="atlas-address">지번 또는 도로명주소</label>
        <input id="atlas-address" value={address} maxLength={120} required minLength={2}
          onChange={event => {
            setAddress(event.target.value);
            searchRequest.invalidate();
            selectionRequest.invalidate();
            setResolution(undefined);
            setSearch(undefined);
          }} />
        <button type="submit" disabled={address.trim().length < 2}>주소로 필지 찾기</button>
      </form>
      {search === 'pending' && <p role="status">주소를 검색하는 중입니다. 지도에서 필지를 선택할 수 있습니다.</p>}
      {(search === 'failed' || (typeof search === 'object' && search.state === 'address_retryable')) &&
        <p role="status">주소를 조회할 수 없습니다. <button type="button" onClick={searchAddress}>다시 시도</button></p>}
      {typeof search === 'object' && <>
        {search.state === 'address_service_unavailable' && <p role="status">주소 검색 서비스 오류가 발생했습니다.</p>}
        {search.state === 'unmatched' && <p role="status">검색 결과가 없습니다</p>}
        {!!search.candidates.length && <ol aria-label="검색 주소 후보">
          {search.candidates.map((candidate, index) => <li key={index}>
            <button type="button" onClick={() => resolveCandidate(candidate)}>
              <span>{candidate.road_address}</span><br /><span>{candidate.lot_address}</span>
            </button>
            {candidate.different_road && <p>입력한 도로명과 다른 결과입니다</p>}
          </li>)}
        </ol>}
        {resolution === 'pending' && <p role="status">연결된 필지를 확인하고 있습니다.</p>}
        {resolution === 'unmatched' && <p role="status">주소는 찾았지만 연결된 필지가 없습니다</p>}
        {resolution === 'failed' && <p role="status">필지를 조회할 수 없습니다. 주소 후보를 다시 선택하세요.</p>}
        {search.state === 'partial' && <p role="status">일부 지번을 확인하지 못했습니다. 확인된 필지를 검토하거나 지도에서 선택하세요.</p>}
        {!!search.features.length && <ul aria-label="주소와 일치하는 필지">
          {search.features.map(feature => <li key={feature.properties.pnu}>
            <button type="button" onClick={() => confirm(feature, true)}>
              {feature.properties.address ?? '주소 미제공'} · {feature.properties.pnu} · 이 필지 확인
            </button>
          </li>)}
        </ul>}
      </>}
    </div>
    <Map workerUrl={workerUrl} initialViewState={pilotView} mapStyle={style} style={{ height: 340 }}
      attributionControl={false} renderWorldCopies={false} maxZoom={24}
      interactiveLayerIds={[selectedFill, candidateFill, parcelFill]}
      onLoad={event => {
        mapRef.current = event.target;
        event.target.once('webglcontextlost', () => setMapFailed(true));
        if (pendingFocus.current) fitParcel(event.target, pendingFocus.current);
        pendingFocus.current = undefined;
        loaded.current = true;
        refresh(event.target);
      }}
      onMoveStart={() => {
        request.invalidate();
        measurement.current = undefined;
        setPending(true);
      }}
      onMoveEnd={event => { if (loaded.current) refresh(event.target); }}
      onIdle={event => {
        const sample = measurement.current;
        if (sample && sample.reply === reply && event.target.isSourceLoaded('atlas-parcels')) {
          performance.measure('atlas-parcels-interactive', {
            start: sample.start, detail: { count: sample.reply.features.length },
          });
          measurement.current = undefined;
        }
      }}
      onError={() => { if (!loaded.current) setMapFailed(true); }}
      onClick={select}>
      <NavigationControl showCompass={false} />
      <Source id="atlas-parcels" type="geojson" data={parcels.length ? { ...empty, features: parcels } : empty}>
        <Layer id={parcelFill} type="fill" paint={{ 'fill-color': '#6c93b8', 'fill-opacity': 0.17 }} />
        <Layer id="atlas-parcel-line" type="line" paint={{ 'line-color': '#587692', 'line-width': 1 }} />
      </Source>
      <Source id="atlas-candidates" type="geojson" data={candidates.length ? {
        ...empty, features: candidates,
      } : empty}>
        <Layer id={candidateFill} type="fill" paint={{
          'fill-color': ['case', ['==', ['get', 'site_id'], selectedSiteId], '#ad4b0a', '#d57226'],
          'fill-opacity': 0.35,
        }} />
        <Layer id="atlas-candidate-line" type="line" paint={{ 'line-color': '#9c440c', 'line-width': 2.5 }} />
      </Source>
      <Source id="atlas-selected-parcel" type="geojson" data={{
        ...empty, features: selections.map(({ feature }) => feature),
      }}>
        <Layer id={selectedFill} type="fill" paint={{ 'fill-color': '#14498a', 'fill-opacity': 0.14 }} />
        <Layer id="atlas-selected-parcel-line" type="line" paint={{ 'line-color': '#14498a', 'line-width': 4 }} />
      </Source>
    </Map>
    <p role="status">{viewportMessage(pending ? null : reply)}</p>
    <aside aria-label="선택한 지적 필지" className="d4-inspector">
      <h3 tabIndex={-1} ref={inspector}>선택한 지적 필지</h3>
      <p role="status">선택 {selections.length}개 · 면적 합계 {included.length ? areaFormat.format(total) + '㎡' : '산출 불가'}
        {' · '}{selections.length}개 중 {included.length}개 반영
        {included.some(area => area.mapDerived) && ' · 지도 산출 면적 포함'}
      </p>
      <button type="button" className="secondary" disabled={!selected.size} onClick={() => {
        selectionRequest.invalidate();
        setResolution(undefined);
        setSelected(new globalThis.Map());
        inspector.current?.focus({ preventScroll: true });
      }}>선택 초기화</button>
      {!!selections.length && <ul aria-label="선택 필지 목록">
        {selections.map((selection, index) => {
          const { feature } = selection;
          const properties = feature.properties;
          const area = areas[index];
          const address = parcelAddress(feature);
          return <li key={properties.pnu}>
            <h4>{address}</h4>
            <button type="button" className="secondary" aria-label={address + ' 선택 해제'}
              onClick={() => {
                remove(properties.pnu);
                inspector.current?.focus({ preventScroll: true });
              }}>선택 해제</button>
            <dl>
              <dt>PNU</dt><dd>{properties.pnu}</dd>
              <dt>면적</dt><dd>{area
                ? [areaFormat.format(area.value) + '㎡', area.label, area.source, area.date].filter(Boolean).join(' · ')
                : '면적 자료 미확인'}</dd>
              <dt>지적도 기준일</dt><dd>{properties.reference_date ?? '미제공'}</dd>
              <dt>지적도 판본</dt><dd>{properties.source_edition ?? '미제공'}</dd>
            </dl>
            <ParcelDesignations selection={selection} onDetails={rememberDetails} />
          </li>;
        })}
      </ul>}
    </aside>
  </div>;
}
