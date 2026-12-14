import { z } from 'zod';

export type MarketLocation = {
  point?: [number, number]; pnus?: string[]; region?: string; label?: string;
};

const nullableText = z.string().nullish();
const nullableNumber = z.number().nullish();
const fields = z.record(z.string(), z.unknown());
const regional = z.object({ state: z.string(), count: z.number().nullable(), rows: z.array(fields) });
export const geographicMarketSchema = z.object({
  context: fields, filters: fields.optional(), sources: z.record(z.string(), z.object({
    edition_id: z.string(), reference_date: nullableText, acquired_at: nullableText,
  })), districts: z.array(z.string()), regions: z.array(z.string()), missing_pnus: z.array(z.string()),
  page_size: z.number(),
  transaction_page_size: z.number().optional(),
  analysis: z.object({
    state: z.string(), sample_version: z.string(), period: z.array(z.string()).nullable(),
    geographic_basis: nullableText, fallback_used: z.boolean().optional(),
    effective_scope: nullableText, effective_radius_m: nullableNumber, fallback_reason: nullableText,
    missing_location: nullableNumber, indistinguishable_rows: nullableNumber, district_months: z.record(z.string(), z.number()),
    summary: z.looseObject({ transaction_count: z.number(), complex_count: z.number() }).nullable(),
    observations: z.array(z.object({
      id: z.string(), name: nullableText, date: z.string(), price_krw: z.number(),
      exclusive_m2: z.string(), krw_per_exclusive_m2: z.number(), location_basis: z.string(),
      distance_m: nullableNumber, build_year: z.number(), reb_id: nullableText,
      transaction_complex_id: nullableText, district: z.string(), parcel_edition: nullableText,
    })),
    complexes: z.array(z.object({
      id: z.string(), name: nullableText, transactions: z.number(), distance_m: nullableNumber,
      median_krw_per_exclusive_m2: z.number(), households: nullableNumber, building_count: nullableNumber,
    })),
  }),
  supply: regional, occupancy: regional,
});
export const geographicPricePreviewSchema = z.object({
  state: z.literal('eligible'),
  candidate: z.object({ price_krw: z.number(), previous_price_krw: z.number().nullable(),
    row_id: z.string(), house_type: z.string(), target_exclusive_m2: z.union([z.string(),z.number()]).nullish() }),
  confirmation_token: z.string(),
});
export type GeographicMarketReply = z.infer<typeof geographicMarketSchema>;
export type GeographicPriceIntent = {
  market_query: string; observation_id: string; sample_version: string; row_id: string;
  price_krw: number; scenario_id: string; event_version: number; revision: number;
};
