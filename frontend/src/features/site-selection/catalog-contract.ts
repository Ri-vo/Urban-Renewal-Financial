import { z } from 'zod';

const sourceSchema = z.object({ file: z.string().min(1), url: z.string().url().nullable(), sha256: z.string().regex(/^[a-f0-9]{64}$/), reference_date: z.string().nullable(), retrieved_at: z.string().nullable(), encoding: z.string(), edition_id: z.string().optional(), source_id: z.string().optional() });
const sourceEdition = (source: z.infer<typeof sourceSchema>) => source.edition_id ?? `molit:15160169:${source.sha256}`;
const recordSchema = z.object({
  catalog_id: z.string(), source_row: z.number().int().min(2), raw_fields: z.record(z.string(), z.string()),
  source_snapshot: sourceSchema, mode: z.literal('catalog_only'),
  verification: z.enum(['unverified', 'confirmed_identity_only', 'ambiguous']), review_basis: z.string().nullable(),
  review_evidence: z.record(z.string(), z.unknown()).nullable(),
  households: z.number().int().nonnegative().nullable(), pnu: z.null(), geometry: z.null(), coordinates: z.null(),
  regional_source: z.record(z.string(), z.unknown()).optional(),
  regional_catalog_id: z.string().optional(),
  regional_catalog_ids: z.array(z.string().min(1)).min(1).optional(),
  regional_record_id: z.string().optional(),
  representative_location: z.record(z.string(), z.unknown()).optional(),
  canonical_catalog_id: z.string().nullable().optional(),
  location_state: z.enum(['located', 'unlocated', 'unknown']).optional(),
  legal_site_area: z.null(), investment_availability: z.null(), financial_feasibility: z.null(), legal_verdict: z.literal('needs_expert'),
});
export const catalogSchema = z.object({
  contract_version: z.literal('atlas-r6-catalog-v1'), mode: z.literal('catalog_only'),
  state: z.enum(['ready', 'empty', 'stale']), source: sourceSchema,
  sources: z.array(sourceSchema).min(1).optional(),
  editions: z.array(z.string()).min(1).optional(),
  total_snapshot_records: z.number().int().positive(), total: z.number().int().nonnegative(),
  page: z.number().int().positive(), page_size: z.number().int().min(1).max(100),
  records: z.array(recordSchema).max(100), limitations: z.array(z.string()),
  matched_check_ids: z.array(z.string()).optional(),
  filter_options: z.object({
    provinces: z.array(z.string()),
    cities: z.array(z.object({ province: z.string(), name: z.string() })),
    types: z.array(z.string()),
    stages: z.array(z.string()),
    stage_groups: z.array(z.object({ id: z.string(), label: z.string() })).optional(),
  }).optional(),
}).refine(reply => {
  const ids = new Set(reply.records.map(row => row.catalog_id));
  const sources = reply.sources ?? [reply.source];
  const allowed = new Map<string, z.infer<typeof sourceSchema>>();
  for (const s of sources) {
    const edition = sourceEdition(s);
    if (s.edition_id && edition !== `${s.source_id}:${s.sha256}`) return false;
    if (allowed.has(edition)) return false;
    allowed.set(edition, s);
  }
  const primaryEdition = sourceEdition(reply.source);
  const primary = allowed.get(primaryEdition);
  if (!primary || primary.sha256 !== reply.source.sha256 || primary.edition_id !== reply.source.edition_id) return false;
  if (reply.editions) {
    const editionSet = new Set(reply.editions);
    if (editionSet.size !== reply.editions.length || editionSet.size !== allowed.size || reply.editions.some(ed => !allowed.has(ed))) {
      return false;
    }
  }
  return reply.total <= reply.total_snapshot_records && reply.records.length <= reply.page_size && ids.size === reply.records.length && reply.records.every(row => {
    const rowEdition = sourceEdition(row.source_snapshot);
    const expected = allowed.get(rowEdition);
    return !!expected &&
      row.source_snapshot.sha256 === expected.sha256 &&
      row.source_snapshot.edition_id === expected.edition_id &&
      row.catalog_id === `${rowEdition}:${row.source_row}`;
  });
}, 'Invalid catalog row identity');

export type CatalogRecord = z.infer<typeof recordSchema>;
export const atlasProjectsSchema = z.object({
  state: z.enum(['ok', 'partial', 'unavailable']),
  catalog_edition: z.string().optional(),
  catalog_editions: z.array(z.string()).min(1).optional(),
  coverage: z.object({ catalog_rows: z.number(), located_rows: z.number(), displayed_rows: z.number() }).optional(),
  projects: z.array(z.object({
    record: recordSchema,
    position: z.tuple([z.number().min(124).max(132), z.number().min(32).max(40)]),
    site_id: z.string().nullable(),
    location: z.object({
      kind: z.enum(['verified', 'representative', 'reference']),
      basis: z.enum(['seoul_workbook_address', 'catalog_lot_expression', 'recorded_parcel', 'regional_representative_parcel']),
      pnu: z.string().regex(/^\d{19}$/), parcel_edition: z.string().nullable(),
      source_edition: z.string(), source_url: z.string().url().nullable(),
      source_record: z.string(), reference_date: z.string().nullable(), address: z.string().nullable(),
    }),
  })).max(5000),
  boundaries: z.array(z.object({
    catalog_id: z.string(), kind: z.literal('reference'),
    source_edition: z.string(), source_record: z.string(),
  })),
}).refine(reply => {
  if (reply.catalog_editions) {
    const set = new Set(reply.catalog_editions);
    if (set.size !== reply.catalog_editions.length || reply.catalog_edition !== reply.catalog_editions.join(',')) return false;
  }
  const allowed = reply.catalog_editions ?? (reply.catalog_edition ? reply.catalog_edition.split(',') : []);
  const seen = new Set<string>();
  for (const project of reply.projects) {
    const id = project.record.catalog_id;
    if (seen.has(id)) return false;
    seen.add(id);
    if (allowed.length && !allowed.some(ed => id.startsWith(ed + ':'))) return false;
  }
  return true;
}, 'Invalid atlas projects contract');
export type AtlasProjects = z.infer<typeof atlasProjectsSchema>;
export const locationLabels = { verified: '확인된 사업지 위치', representative: '주소 기반 대표 위치', reference: '기록 필지 기반 참조 위치' };
export type AtlasProject = z.infer<typeof atlasProjectsSchema>['projects'][number];
export type CatalogQuery = {
  q?: string; province?: string; city?: string; type?: string; stage?: string; stage_groups?: string;
  page?: number; page_size?: number; include_filters?: 1; edition?: string;
  location?: 'located' | 'unlocated' | 'unknown';
  location_priority?: 1;
  review?: 'eligible' | 'catalog' | 'unavailable' | 'unknown';
  /** Client-supplied workspace UI filtering hint only; never an authoritative authorization decision. */
  eligible_ids?: string;
  check_ids?: string;
};
