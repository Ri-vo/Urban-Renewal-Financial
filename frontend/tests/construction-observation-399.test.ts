import assert from 'node:assert/strict';
import test from 'node:test';
import { applyConstructionRateInput, applyConstructionTotalInput } from '../src/features/finance/construction-input';
import type { ReviewRequest } from '../src/contracts';

const source = {
  status: 'observed', source_ref: 'opendart:contract-399',
  as_of: '2026-12-08', vat_basis: 'unknown',
  note: '{"document_id":"contract-399","area_basis":"unknown"}',
};
type ObservationRequest = ReviewRequest & { budget: { base_evidence: { construction: typeof source } }; construction_observed_evidence?: typeof source & { input_snapshot?: Record<string, any> } };
function example(): ObservationRequest {
  return {
    scenario: { construction_rate_krw_m2: '2450000', periods: ['2026-12'] },
    budget: { base_evidence: { construction: { ...source } }, revenues: {} },
    plan: { construction_basis: 'explicit', construction_basis_area_m2: null, evidence_status: 'observed' },
  } as unknown as ObservationRequest;
}

test('observed source remains untouched after separate user VAT/finance/area declarations', () => {
  const before = example();
  const after = applyConstructionRateInput(before, {
    basis: 'explicit', basisAreaM2: '3500', vatBasis: 'excluded',
    includesFinance: false, preserveIncludesFinance: false,
  }) as ObservationRequest;
  assert.deepEqual(before.budget.base_evidence.construction, source);
  assert.deepEqual(Object.fromEntries(Object.entries(after.construction_observed_evidence!).filter(([key]) => key !== 'input_snapshot')), source);
  assert.equal((after.budget.base_evidence.construction as {status:string}).status, 'assumed');
  assert.equal((after.budget.base_evidence.construction as {vat_basis:string}).vat_basis, 'excluded');
  assert.equal((after.semantic_scope as any)?.cost_finance?.construction?.includes_finance, false);
  assert.equal(after.plan.construction_basis_area_m2, '3500');
  const edited = applyConstructionRateInput(after, { vatBasis: 'included', preserveIncludesFinance: true }) as ObservationRequest;
  assert.deepEqual(edited.construction_observed_evidence, after.construction_observed_evidence);
  assert.equal((edited.semantic_scope as any)?.cost_finance?.construction?.includes_finance, false);
});

test('unknown evidence is not promoted to observed and financial inclusion is not assumed false', () => {
  const before = example();
  before.budget.base_evidence.construction = { ...source, status: 'unknown' };
  const after = applyConstructionRateInput(before, { basis: 'explicit', basisAreaM2: '3500' }) as ObservationRequest;
  assert.equal(after.construction_observed_evidence, undefined);
  assert.equal((after.semantic_scope as any)?.cost_finance?.construction?.includes_finance ?? null, null);
});

test('the original observed evidence survives a change of adopted unit rate', () => {
  const before = example();
  const after = applyConstructionRateInput(before, {
    rate: '2667401', sourceRef: 'user-input-construction',
    vatBasis: 'excluded', includesFinance: false, preserveIncludesFinance: false,
  }) as ObservationRequest;
  assert.deepEqual(Object.fromEntries(Object.entries(after.construction_observed_evidence!).filter(([key]) => key !== 'input_snapshot')), source);
  assert.equal(after.scenario.construction_rate_krw_m2, '2667401');
});


test('original numeric inputs and meaning survive editing, mode changes, and A/B persistence', async () => {
  const { reviewState } = await import('../src/state');
  const { requestSchema } = await import('../src/contracts');
  const before = example() as any;
  Object.assign(before, { contract_version: 'test-contract', model_version: 'test-model', finance: {} });
  Object.assign(before.plan, { site_id: 'test-site', plan_id: 'test-plan', version: 1, source_version: 'test-source',
    construction_basis_area_m2: '3000', areas: { observed_total_gfa_m2: '3100', assumed_total_gfa_m2: '3200' } });
  Object.assign(before.scenario, { site_id: 'test-site', plan_id: 'test-plan', scenario_id: 'test-scenario', version: 1, plan_version: 1 });
  before.semantic_scope = { cost_finance: { construction: { includes_finance: null, evidence_ref: 'original-scope', vat_basis: 'unknown', periods: ['2026-12'] } } };
  const after = applyConstructionRateInput(before, { rate: '2700000', basisAreaM2: '3500', vatBasis: 'excluded', includesFinance: false, preserveIncludesFinance: false }) as any;
  const original = after.construction_observed_evidence.input_snapshot;
  assert.equal(original.construction_rate_krw_m2, '2450000');
  assert.equal(original.construction_basis_area_m2, '3000');
  assert.equal(original.observed_total_gfa_m2, '3100');
  assert.equal(original.assumed_total_gfa_m2, '3200');
  assert.equal(original.finance_scope.includes_finance, null);
  assert.equal(after.construction_observed_evidence.vat_basis, 'unknown');
  const total = applyConstructionTotalInput(after, { totalKrw: 8000000000 }) as any;
  assert.deepEqual(total.construction_observed_evidence, after.construction_observed_evidence);
  const saved = reviewState.saveInputs({ case: 'synthetic', restoreA: requestSchema.parse(after), restoreB: requestSchema.parse(total), decision: '', note: '' });
  const restored = reviewState.restoreInputs(saved)!;
  assert.deepEqual((restored.restoreA as any).construction_observed_evidence, after.construction_observed_evidence);
  assert.deepEqual((restored.restoreB as any).construction_observed_evidence, after.construction_observed_evidence);
  assert.equal(before.scenario.construction_rate_krw_m2, '2450000');
});

test('original document total and explicit zero area are retained when switching to rate', () => {
  const before = example() as any;
  before.scenario.construction_rate_krw_m2 = null;
  before.plan.construction_basis_area_m2 = '0';
  before.p33_construction_total = { value: 7350000000, unit: 'KRW', status: 'derived', source_ref: 'original-total', as_of: '2026-12-01', note: 'consortium total' };
  const after = applyConstructionRateInput(before, { rate: '2700000', basisAreaM2: '3500' }) as any;
  assert.deepEqual(after.construction_observed_evidence.input_snapshot.construction_total, before.p33_construction_total);
  assert.equal(after.construction_observed_evidence.input_snapshot.construction_basis_area_m2, '0');
  assert.equal(after.p33_construction_total, undefined);
});

test('legacy metadata-only observations never acquire fabricated original numbers', () => {
  const before = example() as any;
  before.construction_observed_evidence = { ...source };
  before.budget.base_evidence.construction = { ...source, status: 'assumed', vat_basis: 'excluded' };
  const after = applyConstructionRateInput(before, { rate: '2700000', basisAreaM2: '3500' }) as any;
  assert.deepEqual(after.construction_observed_evidence, source);
  assert.equal(after.construction_observed_evidence.input_snapshot, undefined);
});
