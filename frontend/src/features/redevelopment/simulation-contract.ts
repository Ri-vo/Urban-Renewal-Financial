import { z } from 'zod';

const nullableInt = z.int().nullable();
const nullableString = z.string().nullable();

export const simulationProvenanceItemSchema = z.object({
  value: z.union([z.int(), z.string(), z.null()]),
  source_kind: z.enum([
    'official_evidence',
    'derived_finance',
    'derived_c1',
    'market_reference',
    'user_assumption',
    'unknown',
  ]),
  note: z.string().optional(),
});

export const housingTypeSchema = z.object({
  type_id: z.string(),
  permit_type_id: z.string().nullish(),
  general_sale_units: z.int().nullable(),
  private_m2: z.union([z.string(), z.number()]).nullable(),
  supply_m2: z.union([z.string(), z.number()]).nullable(),
  general_sale_price_krw: nullableInt,
  price_basis: z.string(),
});

export const officialItemSchema = z.object({
  value: z.union([z.int(), z.string(), z.null()]),
  raw_value: z.union([z.int(), z.string(), z.null()]),
  unit: nullableString,
  document_id: nullableString,
  reference_date: nullableString,
  scope: nullableString,
  kind: nullableString,
  limitation: nullableString,
  scope_note: nullableString,
  scope_compatible_as_other_revenue: z.boolean().optional(),
  scope_compatible_as_other_costs: z.boolean().optional(),
});

export const marketModelReferenceSchema = z.object({
  house_type: z.string(),
  target_exclusive_m2: z.union([z.string(), z.number()]).nullish(),
  median_krw: nullableInt,
  transaction_count: nullableInt.optional(),
  complex_count: nullableInt.optional(),
  observation_start: nullableString.optional(),
  observation_end: nullableString.optional(),
});

export const simulationOutputsSchema = z.object({
  association_member_sale_price_krw: z.int(),
  association_member_sale_revenue_krw: z.int(),
  estimated_total_revenue_krw: z.int(),
  estimated_total_project_cost_krw: z.int(),
  net_project_balance_krw: z.int(),
  estimated_proportional_rate_pct: z.string(),
  estimated_proportional_rate_exact_pct: z.string(),
  estimated_rights_value_krw: z.int(),
  estimated_member_contribution_krw: z.int(),
  is_project_shortfall: z.boolean(),
  proportional_rate_direction: z.enum(['surplus', 'zero', 'shortfall']),
  contribution_direction: z.enum(['additional_payment', 'zero', 'refund_direction']),
});

export const simulationResultSchema = z.object({
  contract_version: z.literal('redevelopment-contribution-simulation-1'),
  status: z.enum(['calculated', 'uncalculable']),
  reason: nullableString,
  missing_inputs: z.array(z.string()),
  pricing_mode: z.enum(['by_housing_type', 'representative_price']),
  units: z.object({
    total_confirmed_member_units: nullableInt,
    reserved_units: nullableInt,
    c1_member_including_reserved_units: nullableInt,
    rental_units_excluded: nullableInt,
  }),
  housing_type_breakdown: z
    .array(
      z.object({
        type_id: z.string(),
        member_units: z.int(),
        general_sale_price_krw: nullableInt,
        member_sale_price_krw: nullableInt,
        member_sale_revenue_krw: nullableInt,
      }),
    )
    .nullable(),
  outputs: simulationOutputsSchema.nullable(),
  disclaimers: z.array(z.string()),
});

export const contributionSimulationReplySchema = z.object({
  contract_version: z.literal('redevelopment-contribution-simulation-1'),
  status: z.string(),
  binding: z.object({
    session_id: z.string(),
    event_version: z.int(),
    site_id: z.string(),
    site_version: z.string(),
    source_snapshot: z.string(),
    plan_id: z.string(),
    plan_version: z.int(),
    scenario_id: z.string(),
    scenario_version: z.int(),
    calculation_state: z.string(),
    finance_input_hash: nullableString,
  }),
  c1: z.object({
    total_units: nullableInt,
    general_sale_units: nullableInt,
    member_including_reserved_units: nullableInt,
    rental_units: nullableInt,
    housing_types: z.array(housingTypeSchema),
    housing_type_member_allocations_available: z.boolean(),
    note: z.string(),
  }),
  finance: z.object({
    status: z.string(),
    general_sale_revenue_krw: nullableInt,
    direct_construction_cost_krw: nullableInt,
    financing_cost_krw: nullableInt,
    note: z.string(),
  }),
  official_evidence: z.object({
    available: z.boolean(),
    pre_development_valuation: officialItemSchema.nullable(),
    association_revenue: officialItemSchema.nullable(),
    association_expenditure: officialItemSchema.nullable(),
    official_proportional_rate: officialItemSchema.nullable(),
  }),
  market_reference: z.object({
    state: z.enum(['available', 'unavailable']),
    site_key: z.string().optional(),
    models: z.array(marketModelReferenceSchema),
    indicative_per_m2_krw: nullableInt,
    suggested_individual_prior_asset_valuation_krw: nullableInt,
    suggested_basis: nullableString,
    is_official_appraisal: z.literal(false),
    note: z.string(),
  }),
  provenance: z.record(z.string(), simulationProvenanceItemSchema).nullable(),
  simulation: simulationResultSchema.nullable(),
  note: nullableString,
});

export type ContributionSimulationReply = z.infer<typeof contributionSimulationReplySchema>;

export interface ContributionAssumptions {
  member_sale_price_ratio_pct?: string | null;
  selected_housing_type?: string | null;
  representative_general_sale_price_krw?: number | null;
  confirmed_member_units?: number | null;
  reserved_units?: number | null;
  housing_type_member_units?: Record<string, number | null> | null;
  individual_prior_asset_valuation_krw?: number | null;
  aggregate_prior_asset_valuation_krw?: number | null;
  use_official_aggregate_valuation?: boolean;
  other_revenue_krw?: number | null;
  other_project_costs_krw?: number | null;
  general_sale_revenue_krw?: number | null;
  direct_construction_cost_krw?: number | null;
  financing_cost_krw?: number | null;
}
