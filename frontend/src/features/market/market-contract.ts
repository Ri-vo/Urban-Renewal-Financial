import { z } from 'zod';

const fields = z.record(z.string(), z.unknown());
const version = z.union([z.string().min(1), z.number().int()]);
const state = z.looseObject({ state: z.string().min(1) });
export const marketEvidenceSchema = z.looseObject({
  schema_version: z.literal(1),
  site: z.looseObject({ key: z.string().min(1), names: z.array(z.string()), sources: z.array(z.string()) }),
  indicators: z.looseObject({
    resale_market: state,
    supply: state.optional(),
    occupancy: state.optional(),
    regional_unsold: state.optional(),
  }),
  finance: z.looseObject({ automatic_application: z.literal(false), status: z.string() }),
  binding: z.looseObject({
    scope: z.literal('reviewed_project_reference').optional(),
    session_id: z.string(), scenario_id: z.string(), event_version: version,
    site_id: z.string(), site_version: version, source_snapshot: z.string(),
  }).optional(),
  analysis: z.looseObject({
    state: z.string(), filters: fields, evidence_version: z.string().min(1),
    summary: fields.nullable(), sample_version: z.string().nullable().optional(),
    complexes: z.array(z.looseObject({
      id: z.string(), name: z.string().nullish(), transactions: z.number().int().nonnegative(),
      selected: z.boolean(), distance_m: z.number().nonnegative().nullish(),
      median_krw_per_exclusive_m2: z.number().nonnegative().nullish(),
    })),
  }).optional(),
});

export const pricePreviewSchema = z.looseObject({
  state: z.enum(['eligible', 'ineligible']),
  reasons: z.array(z.string()),
  candidate: z.looseObject({ price_krw: z.number(), row_id: z.string(), approval_ref: z.string() }).nullable(),
  confirmation_token: z.string().nullable(),
});

export type MarketEvidence = z.infer<typeof marketEvidenceSchema>;
export type PricePreview = z.infer<typeof pricePreviewSchema>;
export type PriceIntent = {
  site: string; scenario_id: string; revision: number; event_version: number;
  evidence_version: string; house_type: string; exclusive_m2: string; sample_version: string | null; filters: Record<string, string>;
};
