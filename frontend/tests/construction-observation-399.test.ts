import assert from 'node:assert/strict';
import test from 'node:test';
import { applyConstructionRateInput } from '../src/features/finance/construction-input';
import type { ReviewRequest } from '../src/contracts';

const source = {
  status: 'observed', source_ref: 'opendart:contract-399',
  as_of: '2026-12-08', vat_basis: 'unknown',
  note: '{"document_id":"contract-399","area_basis":"unknown"}',
};
function example(): ReviewRequest {
  return {
    scenario: { construction_rate_krw_m2: '2450000', periods: ['2026-12'] },
    budget: { base_evidence: { construction: { ...source } }, revenues: {} },
    plan: { construction_basis: 'explicit', construction_basis_area_m2: null, evidence_status: 'observed' },
  } as unknown as ReviewRequest;
}

test('observed source remains untouched after separate user VAT/finance/area declarations', () => {
  const before = example();
  const after = applyConstructionRateInput(before, {
    basis: 'explicit', basisAreaM2: '3500', vatBasis: 'excluded',
    includesFinance: false, preserveIncludesFinance: false,
  }) as ReviewRequest & { construction_observed_evidence?: typeof source };
  assert.deepEqual(before.budget.base_evidence.construction, source);
  assert.deepEqual(after.construction_observed_evidence, source);
  assert.equal((after.budget.base_evidence.construction as {status:string}).status, 'assumed');
  assert.equal((after.budget.base_evidence.construction as {vat_basis:string}).vat_basis, 'excluded');
  assert.equal((after.semantic_scope as any)?.cost_finance?.construction?.includes_finance, false);
  assert.equal(after.plan.construction_basis_area_m2, '3500');
  const edited = applyConstructionRateInput(after, { vatBasis: 'included', preserveIncludesFinance: true })
    as ReviewRequest & { construction_observed_evidence?: typeof source };
  assert.deepEqual(edited.construction_observed_evidence, source);
  assert.equal((edited.semantic_scope as any)?.cost_finance?.construction?.includes_finance, false);
});

test('unknown evidence is not promoted to observed and financial inclusion is not assumed false', () => {
  const before = example();
  before.budget.base_evidence.construction = { ...source, status: 'unknown' };
  const after = applyConstructionRateInput(before, { basis: 'explicit', basisAreaM2: '3500' })
    as ReviewRequest & { construction_observed_evidence?: typeof source };
  assert.equal(after.construction_observed_evidence, undefined);
  assert.equal((after.semantic_scope as any)?.cost_finance?.construction?.includes_finance, null);
});

test('the original observed evidence survives a change of adopted unit rate', () => {
  const before = example();
  const after = applyConstructionRateInput(before, {
    rate: '2667401', sourceRef: 'user-input-construction',
    vatBasis: 'excluded', includesFinance: false, preserveIncludesFinance: false,
  }) as ReviewRequest & { construction_observed_evidence?: typeof source };
  assert.deepEqual(after.construction_observed_evidence, source);
  assert.equal(after.scenario.construction_rate_krw_m2, '2667401');
});
