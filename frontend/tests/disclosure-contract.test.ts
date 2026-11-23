import assert from 'node:assert/strict';
import test from 'node:test';
import { createDisclosureState, disclosureReplySchema } from '../src/disclosure-contract';

const selection = { corp_code: '00000001', start: '20250101', end: '20250131' };
const unavailable = { contract_version: 'd11-disclosure-1' as const, ...selection,
  state: 'unavailable' as const, evidence: [], truncated: false, comparison: null,
  comparison_reason: 'site_scope_vat_and_contract_binding_unverified' };

test('late results are ignored after selection changes', async () => {
  let resolve!: (value: typeof unavailable) => void;
  const first = new Promise<typeof unavailable>(r => { resolve = r; });
  let count = 0;
  const states: string[] = [];
  const state = createDisclosureState(s => states.push(s.state), {
    contractDisclosures: async () => ++count === 1 ? first : unavailable,
  });
  const pending = state.select(selection);
  await state.select({ ...selection, corp_code: '00000002' });
  resolve(unavailable);
  await pending;
  assert.deepEqual(states, ['loading', 'loading', 'unavailable']);
});

test('response parsing rejects fabricated comparison', () => {
  assert.equal(disclosureReplySchema.safeParse(unavailable).success, true);
  assert.equal(disclosureReplySchema.safeParse({ ...unavailable, comparison: 5 }).success, false);
});
