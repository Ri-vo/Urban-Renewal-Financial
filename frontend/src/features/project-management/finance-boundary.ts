export const MANAGEMENT_MODEL = 'dev1-monthly-2.0';

type RecordValue = Record<string, unknown>;
export function asRecord(value: unknown): RecordValue | null {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as RecordValue : null;
}

/** Equality over JSON values, independent of object key order. */
export function sameJson(a: unknown, b: unknown): boolean {
  if (a === b && (a === null || typeof a !== 'object')) return a === null || typeof a === 'string' || typeof a === 'boolean' || (typeof a === 'number' && Number.isFinite(a));
  if (Array.isArray(a) || Array.isArray(b)) return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((v, i) => sameJson(v, b[i]));
  const left = asRecord(a), right = asRecord(b);
  if (!left || !right) return false;
  const keys = Object.keys(left);
  return keys.length === Object.keys(right).length && keys.every(key => Object.hasOwn(right, key) && sameJson(left[key], right[key]));
}

/** No finance request may be inferred from a date change or missing forecast. */
export function boundForecastInput(project: unknown): RecordValue | null {
  const p = asRecord(project);
  const registration = asRecord(p?.registration);
  const input = asRecord(asRecord(p?.forecast)?.finance_input);
  const plan = asRecord(input?.plan), scenario = asRecord(input?.scenario);
  const site = asRecord(registration?.site), source = asRecord(registration?.source_snapshot);
  const proof = asRecord(asRecord(registration?.provenance)?.judgment_evidence);
  const observed = source?.source_version;
  const recordedPlan = typeof observed === 'string' && plan?.source_version === 'assumed-plan@' + observed &&
    plan.evidence_status === 'assumed' && typeof source?.snapshot_id === 'string' && /^[a-f0-9]{64}$/.test(source.snapshot_id) &&
    proof?.mode === 'recorded' && proof.siteId === site?.id && proof.sourceVersion === observed && proof.snapshot === source.snapshot_id;
  if (!p || !registration || !input || !plan || !scenario || !site || !source ||
      typeof p.id !== 'string' || !p.id || !Number.isInteger(p.baseline_version) || !Number.isInteger(p.forecast_version) ||
      typeof p.baseline_version !== 'number' || p.baseline_version < 1 || typeof p.forecast_version !== 'number' || p.forecast_version < 1 ||
      input.model_version !== MANAGEMENT_MODEL ||
      typeof site.id !== 'string' || !site.id || typeof registration.plan_ref !== 'string' || !registration.plan_ref ||
      typeof registration.scenario_ref !== 'string' || !registration.scenario_ref || typeof source.source_version !== 'string' || !source.source_version ||
      plan.site_id !== site.id || plan.plan_id !== registration.plan_ref || (plan.source_version !== observed && !recordedPlan) ||
      scenario.site_id !== plan.site_id || scenario.plan_id !== plan.plan_id || scenario.scenario_id !== registration.scenario_ref ||
      typeof plan.version !== 'number' || !Number.isInteger(plan.version) || plan.version < 1 || scenario.plan_version !== plan.version ||
      typeof scenario.version !== 'number' || !Number.isInteger(scenario.version) || scenario.version < 1) return null;
  return input;
}

/** Only a current project/version/input binding with an explicit scenario-only result is displayable. */
export function currentCalculationMatches(project: unknown, calculation: unknown, expectedId?: string): boolean {
  const p = asRecord(project), calc = asRecord(calculation);
  const input = boundForecastInput(project);
  const binding = asRecord(calc?.binding), result = asRecord(calc?.result), token = asRecord(binding?.x1_binding);
  const plan = asRecord(input?.plan), scenario = asRecord(input?.scenario);
  if (!p || !calc || !input || !binding || !result || !token || !plan || !scenario ||
      typeof calc.id !== 'string' || !calc.id || (expectedId !== undefined && calc.id !== expectedId) ||
      binding.project_id !== p.id || binding.baseline_version !== p.baseline_version || binding.forecast_version !== p.forecast_version ||
      binding.model_version !== MANAGEMENT_MODEL || calc.scope !== 'scenario_only' ||
      calc.actual_pf_eligibility !== 'not_assessed' || calc.distribution_eligibility !== 'not_assessed' ||
      !sameJson(calc.input, input) || !sameJson(token, result.binding) ||
      token.site_id !== plan.site_id || token.plan_id !== plan.plan_id || token.plan_version !== plan.version ||
      token.source_version !== plan.source_version || token.scenario_id !== scenario.scenario_id || token.scenario_version !== scenario.version ||
      token.model_version !== MANAGEMENT_MODEL) return false;
  if (result.status === 'blocked_missing_inputs') return result.economics === null && result.periods === null;
  const legacyResultKeys = ['closing_debt', 'financing_sufficient', 'terminal_debt_unpaid', 'maturity_unpaid', 'peak_debt_before_repayment'];
  if (legacyResultKeys.some(key => key in result)) return false;
  if (Array.isArray(result.periods) && result.periods.some(row => {
    const p = asRecord(row);
    return p !== null && ['opening_debt', 'debt_draw', 'interest_accrued', 'principal_repayment', 'closing_debt', 'equity_injection', 'equity_cf', 'equity_distribution', 'maturity_unpaid'].some(k => k in p);
  })) return false;
  if (asRecord(asRecord(input.finance)?.loan)?.interest_mode === 'opening_balance_rate') return false;
  return result.status === 'calculated' && result.actual_project_verified === false && result.product_contract_approved === false &&
    result.currency === 'KRW' && result.period_unit === 'month';
}

/** A historical scenario may represent the current baseline only when the stored baseline
 * version and explicit finance input match its own project and calculation binding. */
export function baselineCalculationMatches(project: unknown, baseline: unknown, calculation: unknown, expectedId?: string): boolean {
  const p = asRecord(project), b = asRecord(baseline), calc = asRecord(calculation);
  const binding = asRecord(calc?.binding), snapshot = asRecord(b?.snapshot);
  if (!p || !b || !calc || !binding || !snapshot ||
      b.version !== p.baseline_version || binding.baseline_version !== b.version ||
      typeof binding.forecast_version !== 'number' || !Number.isSafeInteger(binding.forecast_version) || binding.forecast_version < 1 ||
      typeof p.forecast_version !== 'number' || binding.forecast_version > p.forecast_version) return false;
  return currentCalculationMatches({...p, forecast_version: binding.forecast_version, forecast: snapshot}, calc, expectedId);
}

export function amountDelta(base: unknown, current: unknown): number | null {
  if (typeof base !== 'number' || typeof current !== 'number' || !Number.isSafeInteger(base) || !Number.isSafeInteger(current)) return null;
  const delta = current - base;
  return Number.isSafeInteger(delta) ? delta : null;
}
