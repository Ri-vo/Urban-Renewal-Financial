import assert from 'node:assert/strict';
import test from 'node:test';
import { readProposalMemo, saveProposalMemo } from '../src/features/deal-pipeline/proposal-memo';
import { draftKey } from '../src/features/deal-pipeline/pipeline';
import { reviewState } from '../src/state';

function memory() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => { items.set(key, value); },
    entries: items,
  };
}
const one = '00000000-0000-4000-a000-000000000001';
const two = '00000000-0000-4000-a000-000000000002';

test('different proposals retain independent notes even without review sessions', () => {
  const store = memory();
  saveProposalMemo(store, one, '원가 근거 확인');
  saveProposalMemo(store, two, '법적 인가판본 확인');
  assert.deepEqual(readProposalMemo(store, one), { state: 'saved', note: '원가 근거 확인' });
  assert.deepEqual(readProposalMemo(store, two), { state: 'saved', note: '법적 인가판본 확인' });
  assert.equal(store.getItem(draftKey(one)), null);
});

test('invalid draft refuses modification; raw source and judgment are not overwritten', () => {
  const store = memory();
  store.setItem(draftKey(one), 'bad-format');
  assert.deepEqual(readProposalMemo(store, one), { state: 'unavailable', note: '' });
  assert.throws(() => saveProposalMemo(store, one, 'new note'), /draft_unavailable/);
  assert.equal(store.getItem(draftKey(one)), 'bad-format');
});

test('notes have an explicit length limit', () => {
  const store = memory();
  assert.throws(() => saveProposalMemo(store, one, 'a'.repeat(2001)), /note_too_long/);
  assert.deepEqual(readProposalMemo(store, one), { state: 'empty', note: '' });
});
