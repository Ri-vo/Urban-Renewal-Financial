import type { ReviewRequest, SourceSelection } from '../../contracts';

// The older selection path used a fixture plan ID. Preserve its assumptions and
// provenance while binding the saved input to the new empty selection plan.
export function migrateLegacySelection(saved: ReviewRequest, current: ReviewRequest, selection?: SourceSelection | null): ReviewRequest {
  if (!selection || selection.catalog_id || !saved.plan.source_version.startsWith('assumed-plan@') ||
      saved.plan.site_id !== current.plan.site_id || current.plan.source_version !== 'catalog-only') return saved;
  return { ...saved, plan: { ...saved.plan, plan_id: current.plan.plan_id },
    scenario: { ...saved.scenario, plan_id: current.plan.plan_id, scenario_id: current.scenario.scenario_id } };
}
