import { z } from 'zod';
import { parcelProjection } from './parcel-projection';

const pnu = z.string().regex(/^\d{10}[12]\d{8}$/);
const LOT_QUERY = /([가-힣0-9]+[동읍면리])\s*(산\s*)?([0-9]{1,4})(?:\s*-\s*([0-9]{1,4}))?(?:번지)?\s*$/;
const ROAD_QUERY = /(?:.+\s)?\S+(?:대로|로|길)\s*[0-9]+(?:-[0-9]+)?\s*$/;

export function classifyAtlasSearchQuery(raw: string): 'empty' | 'pnu' | 'address' | 'project_or_region' {
  const q = raw.trim();
  if (!q) return 'empty';
  if (pnu.safeParse(q).success) return 'pnu';
  const base = q.split(' (', 1)[0].trim();
  if (LOT_QUERY.test(base) || ROAD_QUERY.test(base)) return 'address';
  return 'project_or_region';
}
const point = z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]);
const rings = z.array(z.array(point).min(4)).min(1);
const geometry = z.discriminatedUnion('type', [
  z.object({ type: z.literal('Polygon'), coordinates: rings }),
  z.object({ type: z.literal('MultiPolygon'), coordinates: z.array(rings).min(1) }),
]);
const area = z.number().positive();
const fact = z.object({ status: z.enum(['success', 'failure', 'blocked', 'untested', 'unavailable']) });
const membership = z.object({
  state: z.string(), mode: z.enum(['recorded', 'synthetic']).nullable(),
  relationships: z.array(z.object({ pnu: z.string().regex(/^\d{10}[12]\d{8}$/), site_id: z.string(), site_name: z.string(), source_version: z.string(),
    pnu_identity: fact, official_membership: fact, reference_overlap: fact.optional() })),
});
const feature = z.object({
  type: z.literal('Feature'), geometry,
  properties: z.object({ pnu, address: z.string().nullish(), map_area_m2: area.nullish(),
    source_edition: z.string().nullish(), reference_date: z.string().nullish(), membership: membership.optional() }),
});
const collection = z.object({
  type: z.literal('FeatureCollection'),
  features: z.array(feature).refine(rows => new Set(rows.map(row => row.properties.pnu)).size === rows.length),
});
const viewport = collection.extend({
  state: z.enum(['ok', 'partial', 'zoom_in_required', 'unavailable', 'query_failed']),
  coverage: z.enum(['full', 'partial', 'outside', 'unknown']),
  min_zoom: z.number().optional(),
  conflicting_pnus: z.array(pnu).optional(),
  reason: z.enum(['insufficient_zoom', 'feature_limit', 'identity_conflict']).optional(),
});
const search = collection.extend({
  state: z.enum(['matched', 'partial', 'unmatched', 'candidates', 'address_page_exhausted', 'address_search_limit', 'address_retryable', 'address_service_unavailable']),
  reason: z.enum(['rate_limited', 'access_denied', 'provider_http_failure', 'transport_failure',
    'missing_credentials', 'invalid_payload', 'provider_error']).optional(),
  candidates: z.array(z.object({ road_address: z.string(), lot_address: z.string().default(''),
    pnu: pnu.nullable().catch(null), different_road: z.boolean() })).default([]),
  pagination: z.object({ page: z.number().int().positive(), page_size: z.number().int().positive(),
    total_count: z.number().int().nonnegative(), has_next: z.boolean() }).optional(),
  administrative_lookup: z.object({ requested_pnu: pnu, matched_pnu: pnu, effective_date: z.string(),
    basis: z.literal('legal_dong_code_change') }).optional(),
});
const candidate = collection.extend({
  state: z.literal('ok'), queried_site_id: z.string(), membership,
});
const details = z.object({
  pnu, source_edition: z.string(),
  reference_date: z.string().nullish(), map_area_m2: area.nullish(),
  official_area: z.object({ value_m2: area, source: z.string() }).nullable(),
  designations: z.object({ source: z.string(), limitation: z.string().optional(), groups: z.object({
    zone: z.object({ items: z.array(z.object({ name: z.string().nullable() })) }),
  }) }),
  planning: z.array(z.object({ layer: z.string(), state: z.string(), partial_reasons: z.array(z.string()).default([]),
    matches: z.array(z.object({ geometry_quality: z.string().optional() })).default([]) })).default([]),
  notices: z.array(z.object({ label: z.string() })).default([]),
  membership: membership.optional(),
});

export type ParcelFeature = z.infer<typeof feature>;
export type ParcelDetails = z.infer<typeof details>;
export type AddressPagination = NonNullable<z.infer<typeof search>['pagination']>;
export type AddressCandidate = z.infer<typeof search>['candidates'][number];
type Bounds = [number, number, number, number];

async function get<T>(route: string, params: Record<string, string>, schema: z.ZodType<T>, signal: AbortSignal) {
  const response = await fetch('/api/atlas/' + route + '?' + new URLSearchParams(params), {
    signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]), cache: 'no-store',
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    if (response.status === 503 && (error?.error === 'inventory_unconfigured' || error?.state === 'inventory_unavailable' ||
        error?.error === 'inventory_unavailable')) throw Error(error?.error ?? error.state);
    throw Error('atlas_http_' + response.status);
  }
  return schema.parse(await response.json());
}

export async function loadCatalogMembership(siteId: string, signal: AbortSignal) {
  const reply = await get('membership', { site_id: siteId }, membership, signal);
  if (reply.relationships.some(row => row.site_id !== siteId)) throw Error('atlas_membership_mismatch');
  return reply;
}

export function loadViewportParcels(bounds: Bounds, zoom: number, signal: AbortSignal) {
  return get('display-parcels', { bbox: bounds.join(','), zoom: String(zoom) }, viewport, signal);
}

function loadParcels(bounds: Bounds, signal: AbortSignal) {
  return loadViewportParcels(bounds, 17, signal);
}

const addressText = (value: string) => value.normalize('NFKC').split(' (', 1)[0].trim().replace(/\s+/g, ' ')
  .replace(/^(?:서울시?|경기) /, region => region.startsWith('서울') ? '서울특별시 ' : '경기도 ');

export function isExactAddress(candidate: AddressCandidate, q: string) {
  const address = addressText(candidate.road_address);
  const query = addressText(q);
  return !!query && !candidate.different_road && (address === query || address.endsWith(' ' + query));
}

export async function searchParcels(q: string, signal: AbortSignal, page?: number) {
  if (pnu.safeParse(q).success) return resolvePnu(q, signal);
  const reply = await get('address-search', { q, ...(page === undefined ? {} : { page: String(page) }) }, search, signal);
  if (reply.pagination && reply.pagination.page !== (page ?? 1)) throw Error('atlas_address_page_mismatch');
  if (reply.state !== 'candidates' || page !== undefined || reply.pagination?.has_next) return reply;
  const exact = reply.candidates.filter(candidate => isExactAddress(candidate, q));
  if (exact.length !== 1 || !exact[0].pnu) return reply;
  return resolvePnu(exact[0].pnu, signal);
}

export async function resolvePnu(id: string, signal: AbortSignal) {
  pnu.parse(id);
  const resolved = await get('address-search', { pnu: id }, search, signal);
  const change = resolved.administrative_lookup;
  const expected = change?.requested_pnu === id ? change.matched_pnu : id;
  if (resolved.features.some(feature => feature.properties.pnu !== expected)) throw Error('atlas_address_identity_mismatch');
  return resolved;
}

function polygons(feature: ParcelFeature) {
  const { geometry } = feature;
  return geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
}

function extent(features: ParcelFeature[]): Bounds {
  const bounds: Bounds = [Infinity, Infinity, -Infinity, -Infinity];
  for (const feature of features) {
    for (const [exterior] of polygons(feature)) {
      for (const [x, y] of exterior) {
        bounds[0] = Math.min(bounds[0], x);
        bounds[1] = Math.min(bounds[1], y);
        bounds[2] = Math.max(bounds[2], x);
        bounds[3] = Math.max(bounds[3], y);
      }
    }
  }
  return bounds;
}

export function parcelFailure(error: unknown) {
  const code = error instanceof Error ? error.message : '';
  if (code === 'inventory_unconfigured') return '현재 지적 자료가 연결되지 않아 지도에서 필지를 확인할 수 없습니다.';
  if (code === 'inventory_unavailable') return '지적 자료를 사용할 수 없습니다. 등록 후보 목록에서 검토를 계속할 수 있습니다.';
  if (code === 'atlas_http_409' || code === 'atlas_identity_mismatch') return '지적 판본 불일치 · 다시 검색하세요';
  if (code === 'atlas_address_identity_mismatch') return '주소·PNU 불일치 · 다시 검색하세요';
  if (code === 'atlas_edition_missing') return '지적 판본 미확인 · 다시 검색하세요';
  return '필지 조회 실패 · 자료 또는 응답 상태를 확인하세요';
}

function viewportMessage(reply: z.infer<typeof viewport>) {
  if (reply.state === 'partial') return '일부 필지만 표시 · 더 확대하세요';
  if (reply.state === 'zoom_in_required') return '조회 범위 초과 · 더 구체적인 주소 또는 PNU로 조회하세요';
  if (reply.state === 'unavailable') return '지적 인벤토리 사용 불가';
  if (reply.state === 'query_failed') return '필지 조회 실패';
  if (reply.coverage === 'outside') return '지적 인벤토리 지원 범위 밖입니다';
  if (!reply.features.length) return '조회 범위에서 반환된 필지 0건 · 제공 범위 미확인';
  return '';
}

export async function neighborhood(anchors: ParcelFeature[], signal: AbortSignal, searchResult = false) {
  if (!anchors.length) return { features: [], message: '표시할 후보 위치 자료가 없습니다 · 주소 또는 PNU로 조회하세요' };
  const [west, south, east, north] = extent(anchors);
  const x = (west + east) / 2;
  const y = (south + north) / 2;
  // Server zoom and limits still apply. Use a bounded window centered on the returned geometry.
  const bounds: Bounds = [Math.max(-180, x - .002), Math.max(-90, y - .001125),
    Math.min(180, x + .002), Math.min(90, y + .001125)];
  try {
    const reply = await loadParcels(bounds, signal);
    const message = viewportMessage(reply);
    if (!searchResult) return { features: reply.features, message };
    const visible = new Map(reply.features.map(({ properties }) => [properties.pnu, properties.source_edition]));
    if (!message && anchors.every(({ properties }) => visible.get(properties.pnu) === properties.source_edition)) {
      return { features: reply.features, message };
    }
    return { features: anchors, message: (message || '검색 결과가 여러 조회 범위에 걸쳐 있습니다') + ' · 검색 필지만 표시' };
  } catch (error) {
    if (!searchResult || signal.aborted) throw error;
    return { features: anchors, message: parcelFailure(error) + ' · 검색 필지만 표시' };
  }
}

export async function loadCandidateParcels(siteId: string, signal: AbortSignal) {
  const reply = await get('candidate-outlines', { site_id: siteId }, candidate, signal);
  if (reply.queried_site_id !== siteId || reply.membership.relationships.some(row => row.site_id !== siteId)) {
    throw Error('atlas_candidate_identity_mismatch');
  }
  const ids = new Set(reply.membership.mode === 'recorded'
    ? reply.membership.relationships.filter(row => row.pnu_identity.status === 'success').map(row => row.pnu)
    : []);
  return reply.features.filter(feature => ids.has(feature.properties.pnu));
}

export async function loadParcelDetails(parcel: ParcelFeature, signal: AbortSignal) {
  const { pnu, source_edition } = parcel.properties;
  if (!source_edition) return null;
  const reply = await get('parcel-details', { pnu, edition: source_edition }, details, signal);
  if (reply.pnu !== pnu || reply.source_edition !== source_edition) throw Error('atlas_identity_mismatch');
  return reply;
}

export function parcelMapProjection(features: ParcelFeature[]) {
  return parcelProjection(extent(features));
}
