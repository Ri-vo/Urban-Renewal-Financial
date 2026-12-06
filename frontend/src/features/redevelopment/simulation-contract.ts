import { z } from 'zod';
import type { Session } from '../../contracts';

const nullableInt = z.int().nullable();
const nullableString = z.string().nullable();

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
  finance_status: z.string(),
  finance_values: z.record(z.string(), nullableInt),
  housing_type_prices: z.record(z.string(), nullableInt),
  official_valuation: z.object({
    status: z.string(),
    value: nullableInt,
    document_id: nullableString,
    has_aggregate_totals: z.boolean(),
  }),
  market_reference: z.object({
    state: z.enum(['unavailable', 'area_required', 'eligible']),
    suggested_krw: nullableInt,
    indicative_per_m2_krw: nullableInt,
    is_official_appraisal: z.literal(false),
  }),
  provenance: z.record(z.string(), z.object({
    value: z.union([z.int(), z.string(), z.null()]),
    source_kind: z.enum(['official_evidence', 'derived_finance', 'derived_c1', 'market_reference', 'user_assumption', 'unknown']),
  })).nullable(),
  simulation: z.object({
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
    housing_type_breakdown: z.array(z.object({
      type_id: z.string(),
      member_units: z.int(),
      general_sale_price_krw: nullableInt,
      member_sale_price_krw: nullableInt,
      member_sale_revenue_krw: nullableInt,
    })).nullable(),
    outputs: simulationOutputsSchema.nullable(),
    disclaimers: z.array(z.string()),
  }).nullable(),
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
  existing_reference_area_m2?: string | null;
  other_revenue_krw?: number | null;
  other_project_costs_krw?: number | null;
  general_sale_revenue_krw?: number | null;
  direct_construction_cost_krw?: number | null;
  financing_cost_krw?: number | null;
}

export function simulationBindingKey(session: Session | null): string {
  if (!session) return '';
  const { view } = session;
  return [
    session.session_id, session.event_version, view.mapping.site_id, view.mapping.site_version,
    view.snapshot_id, view.request.plan.plan_id, view.request.plan.version,
    view.request.scenario.scenario_id, view.request.scenario.version,
    view.calculation_state, view.result?.binding.input_hash ?? 'none',
  ].join(':');
}

export function isCurrentSimulationReply(
  reply: ContributionSimulationReply | null,
  session: Session | null,
  pendingInput: boolean,
  appliedSignature?: string,
  currentSignature?: string,
): boolean {
  if (!reply || !session || pendingInput) return false;
  if (appliedSignature !== undefined && currentSignature !== undefined && appliedSignature !== currentSignature) {
    return false;
  }
  const b = reply.binding;
  const { view } = session;
  return (
    b.session_id === session.session_id &&
    b.event_version === session.event_version &&
    b.site_id === view.mapping.site_id &&
    b.site_version === view.mapping.site_version &&
    b.source_snapshot === view.snapshot_id &&
    b.plan_id === view.request.plan.plan_id &&
    b.plan_version === view.request.plan.version &&
    b.scenario_id === view.request.scenario.scenario_id &&
    b.scenario_version === view.request.scenario.version &&
    b.calculation_state === view.calculation_state &&
    b.finance_input_hash === (view.result?.binding.input_hash ?? null)
  );
}
