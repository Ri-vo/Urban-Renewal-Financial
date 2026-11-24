import { z } from 'zod';

const pnu = z.string().regex(/^\d{19}$/);
const point = z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]);
const rings = z.array(z.array(point).min(4)).min(1);
const geometry = z.discriminatedUnion('type', [
  z.object({ type: z.literal('Polygon'), coordinates: rings }),
  z.object({ type: z.literal('MultiPolygon'), coordinates: z.array(rings).min(1) }),
]);
const area = z.number().positive();
const feature = z.object({
  type: z.literal('Feature'), geometry,
  properties: z.object({ pnu, address: z.string().nullish(), map_area_m2: area.nullish(),
    source_edition: z.string().nullish(), reference_date: z.string().nullish() }),
});
const collection = z.object({
  type: z.literal('FeatureCollection'), features: z.array(feature),
});
const viewport = collection.extend({
  state: z.enum(['ok', 'zoom_in_required', 'unavailable', 'query_failed']),
  coverage: z.enum(['full', 'partial', 'outside', 'unknown']),
});
const search = collection.extend({
  state: z.enum(['matched', 'partial', 'unmatched', 'candidates', 'address_retryable', 'address_service_unavailable']),
  candidates: z.array(z.object({ road_address: z.string(), pnu: pnu.nullable(), different_road: z.boolean() })).default([]),
});
const fact = z.object({ status: z.enum(['success', 'failure', 'blocked', 'untested', 'unavailable']) });
const membership = z.object({
  state: z.string(), mode: z.enum(['recorded', 'synthetic']).nullable(),
  relationships: z.array(z.object({ pnu, site_id: z.string(), site_name: z.string(), source_version: z.string(),
    pnu_identity: fact, official_membership: fact })),
});
const candidate = collection.extend({
  state: z.literal('ok'), queried_site_id: z.string(), membership,
});
const details = z.object({
  pnu, source_edition: z.string(),
  official_area: z.object({ value_m2: area, source: z.string() }).nullable(),
  designations: z.object({ source: z.string(), groups: z.object({
    zone: z.object({ items: z.array(z.object({ name: z.string().nullable() })) }),
  }) }),
  notices: z.array(z.object({ label: z.string() })).default([]),
  membership: membership.optional(),
});

export type ParcelFeature = z.infer<typeof feature>;
export type ParcelDetails = z.infer<typeof details>;
export const pilotBounds = '126.854,37.5015,126.862,37.506';

async function get<T>(route: string, params: Record<string, string>, schema: z.ZodType<T>, signal: AbortSignal) {
  const response = await fetch('/api/atlas/' + route + '?' + new URLSearchParams(params), { signal, cache: 'no-store' });
  if (!response.ok) throw Error('atlas_http_' + response.status);
  return schema.parse(await response.json());
}

export function loadParcels(signal: AbortSignal) {
  return get('parcels', { bbox: pilotBounds, zoom: '17' }, viewport, signal);
}

const addressText = (value: string) => value.normalize('NFKC').split(' (', 1)[0].trim().replace(/\s+/g, ' ')
  .replace(/^(?:서울시?|경기) /, region => region.startsWith('서울') ? '서울특별시 ' : '경기도 ');

export async function searchParcels(q: string, signal: AbortSignal) {
  const reply = await get('address-search', { q }, search, signal);
  if (reply.state !== 'candidates') return reply;
  const query = addressText(q);
  const exact = reply.candidates.filter(candidate => {
    const address = addressText(candidate.road_address);
    return !candidate.different_road && (address === query || address.endsWith(' ' + query));
  });
  if (exact.length !== 1 || !exact[0].pnu) return reply;
  const id = exact[0].pnu;
  const resolved = await get('address-search', { pnu: id }, search, signal);
  if (resolved.features.some(feature => feature.properties.pnu !== id)) throw Error('atlas_address_identity_mismatch');
  return resolved;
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

export function projectParcels(features: ParcelFeature[]) {
  const rings = features.flatMap(feature => {
    const { geometry } = feature;
    const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
    // The design canvas uses SVG polygons. A polygon cannot represent interior rings.
    return polygons.flatMap((polygon, index) => polygon.length === 1 ? [
      { feature, index, points: polygon[0] },
    ] : []);
  });
  const [west, south, east, north] = pilotBounds.split(',').map(Number);
  const limits = rings.reduce((bounds, { points }) => points.reduce(([w, s, e, n], [x, y]) =>
    [Math.min(w, x), Math.min(s, y), Math.max(e, x), Math.max(n, y)], bounds),
    features.length === 0 ? [west, south, east, north] : [Infinity, Infinity, -Infinity, -Infinity]);
  const [w, s, e, n] = limits;
  if (!(e > w && n > s)) return [];
  const longitudeScale = Math.cos((s + n) * Math.PI / 360);
  const scale = Math.min(600 / ((e - w) * longitudeScale), 340 / (n - s));
  return rings.map(({ feature, index, points }) => ({
    feature, index, points: points.map(([x, y]) => [
      320 + (x - (w + e) / 2) * longitudeScale * scale,
      190 - (y - (s + n) / 2) * scale,
    ].join(',')).join(' '),
  }));
}
