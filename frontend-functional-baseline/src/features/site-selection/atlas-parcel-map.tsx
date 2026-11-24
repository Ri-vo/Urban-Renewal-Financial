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
import { membership, membershipStatus, ParcelMembership, UnmappedMembership } from './atlas-membership';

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
  region: z.string().regex(/^[0-9]{2}$/), source_edition: z.string(), reference_date: z.string().nullable(),
});
const areaValue = z.number().finite().positive();
const parcelProperties = z.object({
  pnu, address: z.string().nullable(), membership: membership.optional(), site_id: z.string().nullish(), map_area_m2: areaValue.nullish(),
})
  .merge(sourceEdition.partial());
const candidateProperties = z.object({ pnu, site_id: z.string(), reference_date: z.string().nullable(),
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
const redevelopmentProperties = z.object({ boundary_id: z.string(), linked_site_id: z.string().nullable(),
  source_version: z.string().optional(),
});
const redevelopmentViewport = z.object({
  type: z.literal('FeatureCollection'), state: z.enum(['ok', 'partial', 'zoom_in_required', 'unavailable', 'query_failed']),
  coverage: z.string(), source: z.string().nullable(), reference_date: z.string().nullable(),
  limitations: z.array(z.string()), features: features(redevelopmentProperties),
});
const computedOverlap = z.object({
  pnu: pnu.nullable(), source_edition: z.string().nullish(),
  relation: z.enum(['positive_area', 'touch_only', 'disjoint', 'invalid']),
  intersection_area_m2: z.number().nonnegative().nullable(), parcel_fraction: z.number().min(0).max(1).nullable(),
  partial_parcel: z.boolean().optional(),
});
const referenceResult = z.object({
  type: z.literal('FeatureCollection'),
  state: z.enum(['ok', 'partial', 'unbound', 'version_conflict', 'boundary_unavailable',
    'invalid_boundary', 'boundary_too_large', 'parcel_unavailable', 'parcel_query_failed', 'parcel_limit']),
  queried_site_id: z.string().nullable(), boundary_id: z.string().optional(), source_version: z.string().optional(),
  area_crs: z.string().optional(), intersection_area_sum_m2: z.number().nonnegative().optional(),
  official_membership_verified: z.literal(false),
  boundary: z.object({ type: z.literal('Feature'), geometry, properties: redevelopmentProperties }).optional(),
  association: z.object({ state: z.enum(['provisional', 'unbound', 'version_conflict']), site_id: z.string().nullable(),
    source_version: z.string().nullable() }).optional(),
  boundary_source: z.object({ observation: z.enum(['live', 'recorded', 'synthetic']),
    observed_at: z.string().nullish(), response_sha256: z.string().nullish(),
  }).nullish(),
  features: features(parcelProperties.extend({ computed_reference_overlap: computedOverlap })),
  comparison: z.object({
    residential_area_m2: z.number(), published_zone_area_m2: z.number(),
    matching: z.array(pnu), missing: z.array(pnu), extra: z.array(pnu), partially_intersecting: z.array(pnu),
  }).nullish(),
  intersections: z.array(computedOverlap).default([]), limitations: z.array(z.string()).default([]),
});
type ReferenceResult = z.infer<typeof referenceResult>;
const referenceState = {
  unbound: '연결이 확인된 참고 경계 없음',
  version_conflict: '참고 경계 판본이 달라 재선택이 필요합니다',
  boundary_unavailable: '참고 경계를 조회할 수 없습니다',
  invalid_boundary: '참고 경계 형상 검증 실패',
  boundary_too_large: '참고 경계가 계산 범위를 초과합니다',
  parcel_unavailable: '지적 자료를 조회할 수 없습니다',
  parcel_query_failed: '필지 조회 실패',
  parcel_limit: '필지 개수 제한으로 후보 집합을 산출하지 못했습니다',
} as const;
const referenceObservation = { live: '실시간 조회', recorded: '저장된 실응답 재생', synthetic: '합성 자료' } as const;

const buildingProperties = z.object({
  building_id: z.string(), source_id: z.string().nullable(), pnu: z.string().nullable(),
  a8: z.string().nullable(), a9: z.string().nullable(), category: z.string(), source_edition: z.string(),
});
const buildingViewport = z.object({
  type: z.literal('FeatureCollection'), state: z.enum(['ok', 'partial', 'unavailable', 'query_failed', 'zoom_in_required']),
  coverage: z.string(), source_editions: z.array(z.string()), partial_reasons: z.array(z.string()),
  features: features(buildingProperties),
});
const outlines = z.object({
  type: z.literal('FeatureCollection'),
  state: z.literal('ok'),
  source_edition: z.string().nullable(),
  features: features(candidateProperties),
});
const membershipOutlines = outlines.extend({
  queried_site_id: z.string(),
  membership,
  features: features(parcelProperties.omit({ address: true })),
});
type SiteMembership = {
  siteId: string;
  evidence?: z.infer<typeof membership>;
  features: ParcelFeature[];
  geometryUnavailable: boolean;
};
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
const membershipFill = 'atlas-membership-fill';
const referenceFill = 'atlas-redevelopment-fill';
const computedParcelFill = 'atlas-computed-reference-fill';
const selectedFill = 'atlas-selected-parcel-fill';
const designationLabels = {
  zone: '용도지역',
  district: '용도지구',
  district_unit_plan: '지구단위계획',
} as const;
const designationRecord = z.object({
  code: z.string().nullable(), name: z.string().nullable(), relation: z.string().nullable(),
  reference_date: z.string().nullable(),
});
const designationGroup = z.object({
  state: z.enum(['available', 'empty', 'unavailable', 'incomplete', 'failed']),
  items: z.array(designationRecord),
});
const planningLayers = {
  LT_C_UQ111: { label: '도시지역', color: '#2c865e' },
  LT_C_UQ121: { label: '경관지구', color: '#995117' },
  LT_C_UQ123: { label: '고도지구', color: '#853487' },
  LT_C_UPISUQ161: { label: '지구단위계획', color: '#a93666' },
} as const;
type PlanningLayer = keyof typeof planningLayers;
const notice = z.object({ label: z.string(), url: z.string().url() });
const planningProperties = z.object({
  label: z.string(), code: z.string().nullish(), notice_id: z.string().nullish(),
  notice_year: z.string().nullish(), notice_number: z.string().nullish(), notice: notice.nullable(),
  plan_notices: z.object({
    snapshot_date: z.string(),
    boundary_status: z.enum(['confirmed', 'related', 'unverified']),
    related: z.array(notice.extend({ note: z.string().optional(), missing_from_snapshot: z.boolean().optional() })),
  }).optional(),
});
const planningMetadata = z.object({
  layer: z.enum(['LT_C_UQ111', 'LT_C_UQ121', 'LT_C_UQ123', 'LT_C_UPISUQ161']),
  label: z.string(), source: z.string(), source_url: z.string().url(),
  state: z.enum(['ok', 'partial', 'no_result', 'unavailable', 'outside', 'zoom_in']),
  extent: z.array(z.number()).length(4), coverage: z.literal('unknown'),
  observed_at: z.string().nullable(), reference_date: z.string().nullable(),
});
const planningViewport = planningMetadata.extend({ features: features(planningProperties) });
const parcelPlanning = planningMetadata.extend({ matches: z.array(planningProperties.extend({
  relation: z.enum(['contained', 'overlap', 'touching']),
})) });
const planningStatus = {
  partial: '일부 경계 자료를 확인할 수 없음',
  ok: '도형 조회 완료', no_result: '조회 범위에 반환된 도형 없음 · 제공 범위 미확인',
  unavailable: '자료 미확인 · 조회 실패', outside: '조회 지원 범위 밖', zoom_in: '경계를 보려면 지도를 확대하세요',
} as const;
const planningRelations = { contained: '전체 포함', overlap: '일부 교차', touching: '경계 접촉' } as const;
const parcelDetails = z.object({
  pnu, source_edition: z.string(), membership: membership.optional(), map_area_m2: areaValue.nullable(),
  official_area: z.object({
    value_m2: areaValue, source: z.string(), reference_date: z.string().nullable(),
  }).nullable(),
  designations: z.object({
    source: z.string(), state: z.enum(['complete', 'unavailable', 'incomplete', 'failed']).optional(),
    record_count: z.number().nullable().optional(), records: z.array(designationRecord).optional(), groups: z.object({
      zone: designationGroup, district: designationGroup, district_unit_plan: designationGroup,
    }),
  }),
  planning: z.array(parcelPlanning).default([]),
  notices: z.array(notice).default([]),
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

  const detail = details === 'failed' ? undefined : details;
  const designations = detail?.designations;
  return <>
    {designations && <p className="muted">지정현황 출처 · {designations.source}
      {designations.record_count != null && ' · ' + designations.record_count + '건'}</p>}
    <dl>{(Object.keys(designationLabels) as (keyof typeof designationLabels)[]).map(kind => {
      const group = designations?.groups[kind];
      return <div key={kind}>
        <dt>{designationLabels[kind]}</dt>
        <dd>{group?.state === 'available' ? <ul>{group.items.map((item, index) =>
          <li key={index}>{[item.name, item.code, item.relation,
            item.reference_date && '자료 갱신일 ' + item.reference_date].filter(Boolean).join(' · ')}</li>
        )}</ul> : group?.state === 'empty' ? '조회 결과 없음'
          : group?.state === 'incomplete' ? '응답 불완전'
          : group?.state === 'failed' || details === 'failed' ? '조회 실패'
          : group?.state === 'unavailable' || !source_edition ? '자료 미확인'
          : '조회 중'}</dd>
      </div>;
    })}</dl>
    {!!designations?.records?.length && <details>
      <summary>전체 지정현황 응답 {designations.record_count}건</summary>
      <ul>{designations.records.map((item, index) => <li key={index}>
        {[item.name, item.code, item.relation, item.reference_date].filter(Boolean).join(' · ')}
      </li>)}</ul>
    </details>}
    {!!detail?.planning.length && <details open>
      <summary>도시계획 경계 교차 · {detail.planning[0].source}</summary>
      <ul>{detail.planning.map(layer => <li key={layer.layer}>
        <strong>{layer.label}</strong>{layer.matches.length ? <ul>{layer.matches.map((match, index) => <li key={index}>
          {match.label} · {planningRelations[match.relation]}
          {match.plan_notices?.boundary_status === 'confirmed' && ' · 표시 경계 고시 확인'}
          {match.notice && <> · <a href={match.notice.url} target="_blank" rel="noreferrer">{match.notice.label}</a></>}
          {match.plan_notices?.boundary_status === 'unverified' && ' · 고시 미확인'}
          {!!match.plan_notices?.related.length && <ul aria-label="관련 고시">
            {match.plan_notices.related.map(item => <li key={item.url}>
              관련 고시 · 경계 판본 미확인 · <a href={item.url} target="_blank" rel="noreferrer">{item.label}</a>
              {item.note && ' · ' + item.note}
              {item.missing_from_snapshot && <> · {match.plan_notices?.snapshot_date} 스냅샷에서 찾을 수 없음</>}
            </li>)}
          </ul>}
        </li>)}</ul> : ' · ' + (layer.state === 'ok' ? '반환 도형과 교차 없음' : planningStatus[layer.state])}
        {layer.state === 'partial' && layer.matches.length > 0 && <> · {planningStatus.partial}</>}
        <small className="muted"> · {layer.layer}{layer.observed_at && ' · 조회 ' + layer.observed_at.slice(0, 10)} · 기준일 미제공</small>
      </li>)}</ul>
    </details>}
    {!!detail?.notices.length && <ul aria-label="필지 관련 공식 고시">
      {detail.notices.map(item => <li key={item.url}><a href={item.url} target="_blank" rel="noreferrer">{item.label}</a></li>)}
    </ul>}
  </>;
}

function fitParcels(map: LibreMap, features: ParcelFeature[]) {
  const polygons = features.flatMap(({ geometry }) => geometry.type === 'Polygon'
    ? [geometry.coordinates] : geometry.coordinates);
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

export default function AtlasParcelMap({ siteIds, selectedSiteId, referenceSiteId, onReferenceLinks, disabled, onSelect }: {
  siteIds: ReadonlySet<string>;
  selectedSiteId: string;
  referenceSiteId: string;
  onReferenceLinks: (ids: string[]) => void;
  disabled: boolean;
  onSelect: (siteId: string) => void;
}) {
  const [request] = useState(() => new LatestRequest());
  const [searchRequest] = useState(() => new LatestRequest());
  const [selectionRequest] = useState(() => new LatestRequest());
  const [buildingRequest] = useState(() => new LatestRequest());
  const [boundaryRequest] = useState(() => new LatestRequest());
  const [boundaries, setBoundaries] = useState<z.infer<typeof redevelopmentViewport> | 'failed' | null>(null);
  const [inspectReference, setInspectReference] = useState(false);
  const [referenceChoice, setReferenceChoice] = useState<{ parent: string; boundaryId: string; version: string; bbox: string }>();
  const manualReference = referenceChoice?.parent === referenceSiteId ? referenceChoice : undefined;
  const referenceKey = manualReference
    ? new URLSearchParams({ boundary_id: manualReference.boundaryId, source_version: manualReference.version,
      bbox: manualReference.bbox, zoom: '17' }).toString()
    : referenceSiteId ? new URLSearchParams({ site_id: referenceSiteId }).toString() : '';
  const [referenceReply, setReferenceReply] = useState<{ key: string; result: ReferenceResult | 'failed' }>();
  const spatialReference = referenceReply?.key === referenceKey ? referenceReply.result : undefined;
  useEffect(() => setReferenceChoice(undefined), [referenceSiteId]);
  useEffect(() => {
    if (!referenceKey) return;
    const controller = new AbortController();
    const store = (result: ReferenceResult | 'failed') => {
      if (!controller.signal.aborted) setReferenceReply({ key: referenceKey, result });
    };
    void get('/api/atlas/reference-intersections?' + referenceKey, referenceResult, controller.signal)
      .then(result => {
        if (manualReference ? result.boundary_id !== manualReference.boundaryId || result.queried_site_id !== null
            || !!result.source_version && result.source_version !== manualReference.version
          : result.queried_site_id !== referenceSiteId
            || result.association?.state === 'provisional' && result.association.site_id !== referenceSiteId) {
          throw new Error('atlas_reference_identity_mismatch');
        }
        store(result);
      }).catch(() => store('failed'));
    return () => controller.abort();
  }, [referenceKey, manualReference, referenceSiteId]);
  const [buildings, setBuildings] = useState<z.infer<typeof buildingViewport> | 'failed' | null>(null);
  useEffect(() => {
    onReferenceLinks(boundaries && boundaries !== 'failed' && (boundaries.state === 'ok' || boundaries.state === 'partial')
      ? boundaries.features.flatMap(feature => feature.properties.linked_site_id ? [feature.properties.linked_site_id] : []) : []);
  }, [boundaries, onReferenceLinks]);
  const [inspectBuilding, setInspectBuilding] = useState(false);
  const [buildingDetail, setBuildingDetail] = useState<z.infer<typeof buildingProperties> | null>(null);
  const [resolution, setResolution] = useState<'pending' | 'unmatched' | 'failed'>();
  const [address, setAddress] = useState('');
  const [search, setSearch] = useState<SearchResponse | 'pending' | 'failed'>();
  const [candidateData, setCandidateData] = useState<z.infer<typeof outlines>>();
  const [membershipFocus, setMembershipFocus] = useState<{ parent: string; siteId: string }>();
  const [siteMembership, setSiteMembership] = useState<SiteMembership>();
  const membershipSite = membershipFocus?.parent === referenceSiteId ? membershipFocus.siteId : referenceSiteId;
  const currentMembership = membershipSite === siteMembership?.siteId ? siteMembership : undefined;
  useEffect(() => setMembershipFocus(undefined), [referenceSiteId]);
  useEffect(() => {
    if (!membershipSite) return;
    const controller = new AbortController();
    const query = new URLSearchParams({ site_id: membershipSite });
    const store = (data: Omit<SiteMembership, 'siteId'>) => {
      if (!controller.signal.aborted) setSiteMembership({ siteId: membershipSite, ...data });
    };
    void get('/api/atlas/candidate-outlines?' + query, membershipOutlines, controller.signal)
      .then(result => {
        if (result.queried_site_id !== membershipSite
            || result.membership.relationships.some(row => row.site_id !== membershipSite)) {
          throw new Error('atlas_membership_site_mismatch');
        }
        const pnus = new Set(result.membership.relationships.map(row => row.pnu));
        store({ evidence: result.membership, geometryUnavailable: false, features: result.features
          .filter(({ properties }) => pnus.has(properties.pnu))
          .map(feature => ({ ...feature, properties: { ...feature.properties, address: null } })) });
      }).catch(async () => {
        if (controller.signal.aborted) return;
        const evidence = await get('/api/atlas/membership?' + query, membership, controller.signal)
          .then(result => result.relationships.every(row => row.site_id === membershipSite) ? result : undefined)
          .catch(() => undefined);
        store({ evidence, geometryUnavailable: true, features: [] });
      });
    return () => controller.abort();
  }, [membershipSite]);
  const [reply, setReply] = useState<Viewport | 'failed' | null>(null);
  const [pending, setPending] = useState(true);
  const [planningBounds, setPlanningBounds] = useState('');
  const [enabledLayers, setEnabledLayers] = useState<PlanningLayer[]>(['LT_C_UQ111']);
  const [planning, setPlanning] = useState<Partial<Record<PlanningLayer, z.infer<typeof planningViewport> | 'failed'>>>({});
  useEffect(() => {
    setPlanning({});
    if (!planningBounds || !enabledLayers.length) return;
    const controller = new AbortController();
    for (const layer of enabledLayers) {
      const params = new URLSearchParams({ bbox: planningBounds, layer });
      void get('/api/atlas/planning?' + params, planningViewport, controller.signal)
        .then(data => {
          if (data.layer !== layer) throw new Error('atlas_layer_mismatch');
          if (!controller.signal.aborted) setPlanning(previous => ({ ...previous, [layer]: data }));
        }).catch(() => {
          if (!controller.signal.aborted) setPlanning(previous => ({ ...previous, [layer]: 'failed' }));
        });
    }
    return () => controller.abort();
  }, [enabledLayers, planningBounds]);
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
      buildingRequest.invalidate();
      boundaryRequest.invalidate();
    };
  }, [request, searchRequest, selectionRequest, buildingRequest, boundaryRequest]);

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
      if (mapRef.current) fitParcels(mapRef.current, [feature]);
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
    const bbox = [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()].join(',');
    setPlanningBounds(bbox);
    const query = new URLSearchParams({
      bbox,
      zoom: String(map.getZoom()),
    });
    void boundaryRequest.run(signal => get('/api/atlas/redevelopment-boundaries?' + query, redevelopmentViewport, signal),
      outcome => setBoundaries('value' in outcome ? outcome.value : 'failed'));
    void buildingRequest.run(signal => get('/api/atlas/buildings?' + query, buildingViewport, signal),
      outcome => setBuildings('value' in outcome ? outcome.value : 'failed'));
    void request.run(signal => get('/api/atlas/parcels?' + query, viewport, signal), outcome => {
      if ('value' in outcome && outcome.value.state === 'ok' && outcome.value.features.length) {
        measurement.current = { reply: outcome.value, start };
      }
      setReply('value' in outcome ? outcome.value : 'failed');
      setPending(false);
    });
  }

  function select(event: MapLayerMouseEvent) {
    if (inspectReference) {
      const feature = event.features?.find(item => item.layer.id === referenceFill);
      const props = redevelopmentProperties.pick({ boundary_id: true, source_version: true }).safeParse(feature?.properties);
      if (props.success && props.data.source_version && planningBounds) {
        setReferenceChoice({ parent: referenceSiteId, boundaryId: props.data.boundary_id,
          version: props.data.source_version, bbox: planningBounds });
      }
      return;
    }

    if (inspectBuilding) {
      const clicked = event.features?.find(feature => feature.layer.id === 'atlas-building-fill');
      const id = clicked?.properties?.building_id;
      if (typeof id === 'string' && buildings && buildings !== 'failed') {
        setBuildingDetail(buildings.features.find(feature => feature.properties.building_id === id)?.properties ?? null);
      }
      return;
    }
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
      if (current) {
        confirm(current, false);
        return;
      }
    }
    const linked = event.features?.find(feature => feature.layer.id === membershipFill);
    const linkedPnu = pnu.safeParse(linked?.properties.pnu);
    const referencePnu = pnu.safeParse(event.features?.find(feature => feature.layer.id === computedParcelFill)?.properties.pnu);
    if (referencePnu.success && spatialReference && spatialReference !== 'failed') {
      const feature = spatialReference.features.find(item => item.properties.pnu === referencePnu.data);
      if (feature) {
        confirm(feature, false);
        return;
      }
    }
    if (linkedPnu.success) {
      const feature = currentMembership?.features.find(item => item.properties.pnu === linkedPnu.data);
      if (feature) confirm(feature, false);
    }
  }

  if (mapFailed) return <div className="peak-atlas-map-failed" role="status"><strong>지도를 불러오지 못했습니다</strong><p>왼쪽 등록 후보 목록과 선택은 그대로 유지됩니다</p><button type="button" className="secondary" onClick={() => setMapFailed(false)}>다시 불러오기</button></div>;
  const parcels = reply && reply !== 'failed' && reply.state === 'ok' ? reply.features : [];
  const candidates = candidateData?.features.filter(feature => siteIds.has(feature.properties.site_id)) ?? [];
  const linkedParcels = currentMembership?.features ?? [];
  const linkedPnus = new Set(currentMembership?.evidence?.relationships.map(row => row.pnu));
  const drawablePnus = new Set(linkedParcels.map(row => row.properties.pnu));
  const unmappedLinks = [...linkedPnus].filter(pnu => !drawablePnus.has(pnu));
  const linkSiteName = currentMembership?.evidence?.relationships[0]?.site_name;
  const computedReference = spatialReference && spatialReference !== 'failed' ? spatialReference : undefined;
  const referenceParcels = computedReference?.features ?? [];
  const showReferenceResult = !!manualReference || !!computedReference && computedReference.state !== 'unbound';
  const selections = Array.from(selected.values());
  const areas = selections.map(selectedArea);
  const included = areas.filter(area => area !== null);
  const total = included.reduce((sum, area) => sum + area.value, 0);
  const unmappedCount = selections.filter(({ feature }) => {
    const { site_id, membership } = feature.properties;
    return !(site_id && siteIds.has(site_id)) && !membership?.relationships.some(row => siteIds.has(row.site_id));
  }).length;
  return <div role="region" aria-label="Atlas 지적 필지 지도" className="peak-atlas-map">
    <h2>지도에서 필지 찾기</h2>
    <div role="search" aria-label="Atlas 주소 검색" className="peak-atlas-address-search">
      <form onSubmit={event => { event.preventDefault(); searchAddress(); }}>
        <label htmlFor="atlas-address">지번 또는 도로명주소</label>
        <input id="atlas-address" placeholder="지번 또는 도로명주소" value={address} maxLength={120} required minLength={2}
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
    <details className="peak-atlas-layer-controls"><summary>도시계획 레이어 설정</summary><fieldset aria-label="도시계획 레이어">
      <legend>도시계획 경계 · 국토교통부 / VWorld</legend>
      {(Object.keys(planningLayers) as PlanningLayer[]).map(layer => {
        const result = planning[layer];
        return <div key={layer}>
          <label><input type="checkbox" checked={enabledLayers.includes(layer)} onChange={event => {
            const checked = event.target.checked;
            setEnabledLayers(current => checked ? [...current, layer] : current.filter(item => item !== layer));
          }} /> <span aria-hidden="true" style={{
            display: 'inline-block', width: 12, borderTop: '3px solid ' + planningLayers[layer].color,
            verticalAlign: 'middle',
          }} /> {planningLayers[layer].label} <span className="muted">{layer}</span></label>
          {enabledLayers.includes(layer) && <span role="status" className="muted">
            {' · '}{result === 'failed' ? planningStatus.unavailable : result ? planningStatus[result.state] : '조회 중'}
            {result && result !== 'failed' && <> · <a href={result.source_url} target="_blank" rel="noreferrer">원천·이용조건</a></>}
          </span>}
        </div>;
      })}
    </fieldset></details>
    <details className="peak-atlas-map-diagnostics"><summary>건물·참고 경계 조회 상태</summary><div>
      <label><input type="checkbox" checked={inspectBuilding} onChange={event => {
        setInspectBuilding(event.target.checked);
        if (event.target.checked) setInspectReference(false);
      }} /> 건물 상세 선택</label>
      <p role="status">건물 용도 · {buildings === 'failed' ? '조회 실패' : !buildings ? '조회 중' :
        buildings.state === 'partial' ? '일부 자료만 표시' : buildings.state === 'zoom_in_required' ? '지도를 확대하세요' :
        buildings.state === 'unavailable' ? '건물 자료 없음' : buildings.state === 'query_failed' ? '조회 실패' : '조회 완료'}
        {buildings && buildings !== 'failed' && buildings.partial_reasons.includes('index_incomplete') && ' · 표본 또는 미완성 자료'}
        {buildings && buildings !== 'failed' && buildings.partial_reasons.includes('feature_limit') && ' · 표시 개수 제한'}
        {buildings && buildings !== 'failed' && buildings.partial_reasons.includes('invalid_geometries_skipped') && ' · 유효하지 않은 도형 제외'}</p>
      <p className="muted">단독주택 주황 · 공동주택 빨강 · 근린생활 노랑 · 미분류 회색. 원천 용도는 참고 자료입니다.</p>
      {buildingDetail && <p>건물 {buildingDetail.building_id} · 필지 {buildingDetail.pnu ?? '미제공'} · 용도 {buildingDetail.a8 ?? '미제공'} / {buildingDetail.a9 ?? '미제공'} · 판본 {buildingDetail.source_edition}</p>}
    </div>
    <div><p role="status">정비구역 참고 경계 · {boundaries === 'failed' ? '조회 실패' : !boundaries ? '조회 중' : boundaries.state === 'unavailable' ? '자료 미검증 · 표시 비활성' : boundaries.state === 'query_failed' ? '조회 실패' : boundaries.state === 'zoom_in_required' ? '지도를 확대하세요' : `${boundaries.state === 'partial' ? '일부 참고 자료' : '참고 자료'} · ${boundaries.features.length}건`} · 판본·표시 조건 미확인 · 공식 경계 또는 법적 판단 아님</p></div></details>
    {membershipSite && <div className="peak-atlas-membership-summary" aria-label="사업지 연결 필지">
      <p role="status">{!!linkedParcels.length && <span className="peak-atlas-membership-swatch" aria-hidden="true" />}{!currentMembership ? '사업지 연결 근거 조회 중' : linkedPnus.size
        ? `${linkSiteName} · 연결 근거 ${linkedPnus.size}필지 · 지도 표시 ${linkedParcels.length}필지`
        : membershipStatus(currentMembership.evidence)}
        {currentMembership?.evidence?.mode === 'synthetic' && ' · 합성 검증 자료'}
        {currentMembership?.geometryUnavailable && ' · 지적도 조회 불가'}</p>
      {!!linkedParcels.length && <button type="button" className="secondary"
        onClick={() => { if (mapRef.current) fitParcels(mapRef.current, linkedParcels); }}>연결 필지로 이동</button>}
      {membershipFocus && membershipFocus.siteId !== referenceSiteId &&
        <button type="button" className="secondary" onClick={() => setMembershipFocus(undefined)}>선택 사업지로 돌아가기</button>}
    </div>}
    {currentMembership?.evidence && !!unmappedLinks.length && <UnmappedMembership
      key={membershipSite} data={currentMembership.evidence} pnus={unmappedLinks} siteId={membershipSite} />}
    <div className="peak-atlas-membership-summary">
      <label><input type="checkbox" checked={inspectReference} onChange={event => {
        setInspectReference(event.target.checked);
        if (event.target.checked) setInspectBuilding(false);
      }} /> 참고 경계 선택</label>
      {manualReference && <button type="button" className="secondary"
        onClick={() => setReferenceChoice(undefined)}>참고 경계 선택 해제</button>}
    </div>
    {showReferenceResult && <section aria-label="참고 경계 필지 교차" className="peak-atlas-reference-result">
      {!computedReference ? <p role="status">{spatialReference === 'failed' ? '교차 결과를 조회할 수 없습니다' : '참고 경계와 필지의 교차를 계산하는 중입니다'}</p>
        : computedReference.state === 'ok' || computedReference.state === 'partial' ? <>
          <p role="status">참고 교차 후보 {referenceParcels.length}필지 · {computedReference.state === 'partial' ? '일부 자료 · 범위 미확정' : '조회 범위 계산 완료'}
            {computedReference.boundary_source && ' · ' + referenceObservation[computedReference.boundary_source.observation]}</p>
          <p className="muted">{computedReference.association?.state === 'provisional' ? 'R8 참고 연결 · 사업지 연계 잠정'
            : '사업지 미연결'} · 공식 소속 미확정</p>
          {!!referenceParcels.length && <button type="button" className="secondary" onClick={() => {
            if (mapRef.current) fitParcels(mapRef.current, referenceParcels);
          }}>참고 교차 필지로 이동</button>}
          <details><summary>교차 면적·PNU·출처</summary>
            <p>필지별 교차 면적 합계 {areaFormat.format(computedReference.intersection_area_sum_m2 ?? 0)}㎡
              {' · '}면적 기준 {computedReference.area_crs} · 경계 판본 {computedReference.source_version}</p>
            <p>경계 접촉 {computedReference.intersections.filter(row => row.relation === 'touch_only').length}필지
              {' · '}비교차 {computedReference.intersections.filter(row => row.relation === 'disjoint').length}필지
              {' · '}검증 불가 {computedReference.intersections.filter(row => row.relation === 'invalid').length}건</p>
            {computedReference.boundary_source?.observed_at && <p>경계 조회 기록 {computedReference.boundary_source.observed_at}</p>}
            {computedReference.comparison && <p>주거용 부분 조서 {areaFormat.format(computedReference.comparison.residential_area_m2)}㎡
              {' · '}고시 구역 면적 {areaFormat.format(computedReference.comparison.published_zone_area_m2)}㎡
              {' · '}일치 {computedReference.comparison.matching.length} · 미조회 {computedReference.comparison.missing.length}
              {' · '}추가 {computedReference.comparison.extra.length} · 부분 교차 {computedReference.comparison.partially_intersecting.length}</p>}
            {!!computedReference.limitations.length && <ul aria-label="교차 결과 제한">
              {computedReference.limitations.map(limit => <li key={limit}>{limit}</li>)}</ul>}
            <ul>{referenceParcels.map(parcel => {
              const row = parcel.properties.computed_reference_overlap;
              return <li key={parcel.properties.pnu}>{parcel.properties.pnu} · {areaFormat.format(row.intersection_area_m2 ?? 0)}㎡
                {' · '}{areaFormat.format((row.parcel_fraction ?? 0) * 100)}% · {parcel.properties.source_edition}</li>;
            })}</ul>
          </details>
        </> : <p role="status">{referenceState[computedReference.state]}</p>}
    </section>}
    <Map workerUrl={workerUrl} initialViewState={pilotView} mapStyle={style} style={{ height: 380 }}
      attributionControl={false} renderWorldCopies={false} maxZoom={24}
      interactiveLayerIds={inspectReference ? [referenceFill] : inspectBuilding ? ['atlas-building-fill']
        : [selectedFill, candidateFill, parcelFill, membershipFill, computedParcelFill]}
      onLoad={event => {
        mapRef.current = event.target;
        event.target.once('webglcontextlost', () => setMapFailed(true));
        if (pendingFocus.current) fitParcels(event.target, [pendingFocus.current]);
        pendingFocus.current = undefined;
        loaded.current = true;
        refresh(event.target);
      }}
      onMoveStart={() => {
        request.invalidate();
        buildingRequest.invalidate();
        boundaryRequest.invalidate();
        setBoundaries(null);
        setBuildings(null);
        setBuildingDetail(null);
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
      {enabledLayers.map(layer => {
        const result = planning[layer];
        if (!result || result === 'failed' || !result.features.length) return null;
        return <Source key={layer} id={layer} type="geojson" data={{ ...empty, features: result.features }}>
          <Layer id={layer + '-fill'} type="fill" paint={{ 'fill-color': planningLayers[layer].color, 'fill-opacity': 0.12 }} />
          <Layer id={layer + '-line'} type="line" paint={{ 'line-color': planningLayers[layer].color, 'line-width': 1.4 }} />
        </Source>;
      })}
      <Source id="atlas-redevelopment" type="geojson" data={boundaries && boundaries !== 'failed' && (boundaries.state === 'ok' || boundaries.state === 'partial') ? { ...empty, features: boundaries.features } : empty}>
        <Layer id={referenceFill} type="fill" paint={{ 'fill-color': '#a15d2d', 'fill-opacity': 0.10 }} />
        <Layer id="atlas-redevelopment-line" type="line" paint={{
          'line-color': ['case', ['all', ['!=', ['get', 'linked_site_id'], null], ['==', ['get', 'linked_site_id'], referenceSiteId]], '#8b3200', '#b18a6d'],
          'line-width': ['case', ['all', ['!=', ['get', 'linked_site_id'], null], ['==', ['get', 'linked_site_id'], referenceSiteId]], 4, 1.5],
        }} />
      </Source>
      <Source id="atlas-parcels" type="geojson" data={parcels.length ? { ...empty, features: parcels } : empty}>
        <Layer id={parcelFill} type="fill" paint={{ 'fill-color': '#F2F1ED', 'fill-opacity': 0.35 }} />
        <Layer id="atlas-parcel-line" type="line" paint={{ 'line-color': '#D6D5CE', 'line-width': 1 }} />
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
      <Source id="atlas-membership" type="geojson" data={{ ...empty, features: linkedParcels }}>
        <Layer id={membershipFill} type="fill" paint={{ 'fill-color': '#ad4b0a', 'fill-opacity': 0.18 }} />
        <Layer id="atlas-membership-line" type="line" paint={{
          'line-color': '#9A4523', 'line-width': 3, 'line-dasharray': [2, 1],
        }} />
      </Source>
      <Source id="atlas-selected-reference" type="geojson" data={{
        ...empty, features: computedReference?.boundary ? [computedReference.boundary] : [],
      }}>
        <Layer id="atlas-selected-reference-line" type="line" paint={{ 'line-color': '#145e65', 'line-width': 3 }} />
      </Source>
      <Source id="atlas-computed-reference" type="geojson" data={{ ...empty, features: referenceParcels }}>
        <Layer id={computedParcelFill} type="fill" paint={{ 'fill-color': '#237c80', 'fill-opacity': 0.24 }} />
        <Layer id="atlas-computed-reference-line" type="line" paint={{ 'line-color': '#145e65', 'line-width': 2 }} />
      </Source>
      <Source id="atlas-selected-parcel" type="geojson" data={{
        ...empty, features: selections.map(({ feature }) => feature),
      }}>
        <Layer id={selectedFill} type="fill" paint={{ 'fill-color': '#F4A983', 'fill-opacity': 0.60 }} />
        <Layer id="atlas-selected-parcel-line" type="line" paint={{ 'line-color': '#9A4523', 'line-width': 3 }} />
      </Source>
      <Source id="atlas-buildings" type="geojson" data={buildings && buildings !== 'failed' ? { ...empty, features: buildings.features } : empty}>
        <Layer id="atlas-building-fill" type="fill" paint={{ 'fill-color': ['match', ['get', 'category'],
          'detached', '#e9a66b', 'multifamily', '#dd6b6b', 'neighborhood', '#f1c75b',
          'education', '#78aad1', 'office', '#5b83c0', 'industrial', '#8b9c93', '#999999'], 'fill-opacity': 0.8 }} />
        <Layer id="atlas-building-line" type="line" paint={{ 'line-color': '#544e48', 'line-width': 1 }} />
      </Source>
    </Map>
    <p role="status">{viewportMessage(pending ? null : reply)}</p>
    <aside aria-label="선택한 지적 필지" className="d4-inspector peak-atlas-selected-parcels">
      <div className="peak-atlas-map-summary" role="status">
        <div><span>선택 필지</span><strong>{selections.length}필지</strong></div>
        <div><span>선택 면적 합계</span><strong>{included.length ? areaFormat.format(total) + '㎡' : '산출 불가'}</strong></div>
        <div><span>면적 확인</span><strong>{selections.length}개 중 {included.length}개</strong></div>
      </div>
      {included.some(area => area.mapDerived) && <p className="muted">지도 산출 면적 포함 · 공식 지적면적과 구분 필요</p>}
      {unmappedCount > 0 && <p className="peak-atlas-unmapped" role="status">현재 등록 후보와 연결 확인되지 않은 필지 {unmappedCount}건 · 개발안 입력에 자동 반영하지 않습니다</p>}
      <button type="button" className="secondary" disabled={!selected.size} onClick={() => {
        selectionRequest.invalidate();
        setResolution(undefined);
        setSelected(new globalThis.Map());
        inspector.current?.focus({ preventScroll: true });
      }}>선택 초기화</button>
      <h3 tabIndex={-1} ref={inspector}>선택 필지 상세</h3>
      {!!selections.length && <ul aria-label="선택 필지 목록" className="peak-atlas-parcel-list">
        {selections.map((selection, index) => {
          const { feature } = selection;
          const properties = feature.properties;
          const area = areas[index];
          const address = parcelAddress(feature);
          const detail = selection.details === 'failed' ? undefined : selection.details;
          const proof = detail?.membership ?? properties.membership;
          const reference = referenceParcels.find(row => row.properties.pnu === properties.pnu
            && row.properties.source_edition === properties.source_edition)?.properties.computed_reference_overlap;
          return <li key={properties.pnu}><details className="peak-atlas-parcel-detail">
            <summary><strong>{address}</strong><span>{area ? areaFormat.format(area.value) + '㎡ · ' + area.label : '면적 미확인'}</span></summary>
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
            {reference && <p className="muted">참고 경계와 {areaFormat.format(reference.intersection_area_m2 ?? 0)}㎡ 교차
              {' · '}필지 면적의 {areaFormat.format((reference.parcel_fraction ?? 0) * 100)}% · 공식 소속 미확정</p>}
            <ParcelMembership
              data={proof?.relationships.every(row => row.pnu === properties.pnu) ? proof : undefined}
              currentEdition={selection.details !== 'failed'}
              selectedSite={membershipSite}
              disabled={disabled}
              onSelectSite={id => setMembershipFocus({ parent: referenceSiteId, siteId: id })} />
            <ParcelDesignations selection={selection} onDetails={rememberDetails} />
          </details></li>;
        })}
      </ul>}
    </aside>
  </div>;
}
