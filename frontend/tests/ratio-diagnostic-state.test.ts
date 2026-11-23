import assert from 'node:assert/strict';
import test from 'node:test';
import { ApiError } from '../src/api';
import { ratioDiagnosticSchema, type RatioEvidenceInput, type Session } from '../src/contracts';
import { createRatioDiagnosticState, type RatioDiagnosticState } from '../src/ratio-diagnostic-state';

const session = {} as Session;
const evidence = { site_id: 'site', edition: '2023-215' } as RatioEvidenceInput;
const response = {
  contract_version: 'b2-ratio-diagnostic-1', binding: { site_id: 'site', site_version: 'v1', source_snapshot: 'snap' },
  evidence: { ...evidence, scope: 'A2', definition: 'far', reference_date: '2023-10-30', source: 'source', metric: 'FAR' },
  evidence_status: 'caller_supplied_unverified', arithmetic: { calculated_percent: null, arithmetic_status: 'unresolved', reason: 'far_numerator_not_derivable' },
  comparison: { state: 'non_comparable', reason: 'far_unit_inconsistency', delta: null },
  legal_status: 'needs_expert', legal_threshold: null, active_real_rules: 0, legal_approval: false,
};

test('parser preserves diagnostics, null and unknown reason codes, rejects missing fields', () => {
  const parsed = ratioDiagnosticSchema.parse(response);
  assert.equal(parsed.comparison.reason, 'far_unit_inconsistency');
  assert.equal(parsed.comparison.delta, null);
  assert.equal(parsed.arithmetic.reason, 'far_numerator_not_derivable');
  assert.equal(parsed.legal_status, 'needs_expert');
  assert.equal(ratioDiagnosticSchema.parse({ ...response, comparison: { ...response.comparison, reason: 'future_reason' } }).comparison.reason, 'future_reason');
  assert.equal(ratioDiagnosticSchema.safeParse({ ...response, arithmetic: undefined }).success, false);
});

test('selection change clears old data and ignores late success and errors', async () => {
  const states: RatioDiagnosticState[] = [];
  const pending: Array<{ resolve: (value: ReturnType<typeof ratioDiagnosticSchema.parse>) => void; reject: (error: Error) => void }> = [];
  const controller = createRatioDiagnosticState(s => states.push(s), { diagnoseRatio: () => new Promise((resolve, reject) => pending.push({ resolve, reject })) });
  const first = controller.select({ session, evidence });
  const second = controller.select({ session, evidence: { ...evidence, edition: 'new' } });
  pending[1].resolve(ratioDiagnosticSchema.parse(response));
  await second;
  pending[0].resolve(ratioDiagnosticSchema.parse(response));
  await first;
  assert.deepEqual(states.map(s => s.state), ['loading', 'loading', 'success']);
  const third = controller.select({ session, evidence });
  controller.unavailable('missing_evidence');
  pending[2].reject(new ApiError('network'));
  await third;
  assert.deepEqual(states.at(-1), { state: 'unavailable', reason: 'missing_evidence' });
  const fourth = controller.select({ session, evidence });
  pending[3].reject(new ApiError('network'));
  await fourth;
  assert.equal(states.at(-1)?.state, 'error');
  if (states.at(-1)?.state === 'error') assert.equal((states.at(-1) as Extract<RatioDiagnosticState, {state: 'error'}>).error.kind, 'network');
  controller.unavailable('unsupported_operation');
  assert.deepEqual(states.at(-1), { state: 'unavailable', reason: 'unsupported_operation' });
});
