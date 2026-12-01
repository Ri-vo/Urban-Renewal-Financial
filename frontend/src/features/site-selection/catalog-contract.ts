import { z } from 'zod';

const sourceSchema = z.object({ file: z.literal('molit.csv'), url: z.string().url(), sha256: z.string().regex(/^[a-f0-9]{64}$/), reference_date: z.string(), retrieved_at: z.string(), encoding: z.string() });
const recordSchema = z.object({
  catalog_id: z.string(), source_row: z.number().int().min(2), raw_fields: z.record(z.string(), z.string()),
  source_snapshot: sourceSchema, mode: z.literal('catalog_only'),
  verification: z.enum(['unverified', 'confirmed_identity_only', 'ambiguous']), review_basis: z.string().nullable(),
  review_evidence: z.record(z.string(), z.unknown()).nullable(),
  households: z.number().int().nonnegative().nullable(), pnu: z.null(), geometry: z.null(), coordinates: z.null(),
  legal_site_area: z.null(), investment_availability: z.null(), financial_feasibility: z.null(), legal_verdict: z.literal('needs_expert'),
});
export const catalogSchema = z.object({
  contract_version: z.literal('atlas-r6-catalog-v1'), mode: z.literal('catalog_only'),
  state: z.enum(['ready', 'empty', 'stale']), source: sourceSchema,
  total_snapshot_records: z.literal(1566), total: z.number().int().nonnegative(),
  page: z.number().int().positive(), page_size: z.number().int().min(1).max(100),
  records: z.array(recordSchema), limitations: z.array(z.string()),
  filter_options: z.object({
    provinces: z.array(z.string()),
    cities: z.array(z.object({ province: z.string(), name: z.string() })),
    types: z.array(z.string()),
    stages: z.array(z.string()),
  }).optional(),
}).refine(reply => {
  const ids = new Set(reply.records.map(row => row.catalog_id));
  return ids.size === reply.records.length && reply.records.every(row =>
    row.source_snapshot.sha256 === reply.source.sha256 &&
    row.catalog_id === `molit:15160169:${reply.source.sha256}:${row.source_row}`);
}, 'Invalid catalog row identity');

export type CatalogRecord = z.infer<typeof recordSchema>;
export const atlasProjectsSchema = z.object({
  state: z.enum(['ok', 'unavailable']),
  projects: z.array(z.object({
    record: recordSchema,
    position: z.tuple([z.number().min(124).max(132), z.number().min(32).max(40)]),
    site_id: z.string().nullable(),
  })).max(100),
});
export type AtlasProject = z.infer<typeof atlasProjectsSchema>['projects'][number];
export type CatalogQuery = { q?: string; province?: string; city?: string; type?: string; stage?: string; page?: number; page_size?: number; include_filters?: 1 };
