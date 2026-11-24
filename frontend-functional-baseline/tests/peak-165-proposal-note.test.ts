import assert from 'node:assert/strict';
import test from 'node:test';
import { readProposalNote, saveProposalNote } from '../src/features/deal-pipeline/proposal-note';
import { draftKey } from '../src/features/deal-pipeline/pipeline';

const ids = ['00000000-0000-4000-a000-000000000001', '00000000-0000-4000-a000-000000000002'];
function store() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => { values.set(k, v); },
  };
}

test('review notes remain isolated by proposal ID and do not modify original provenance', () => {
  const storage = store();
  saveProposalNote(storage, ids[0], '물량 판본 확인');
  saveProposalNote(storage, ids[1], '사업비 근거 확인');
  assert.deepEqual(readProposalNote(storage, ids[0]), { state: 'saved', note: '물량 판본 확인' });
  assert.deepEqual(readProposalNote(storage, ids[1]), { state: 'saved', note: '사업비 근거 확인' });
  assert.equal(storage.getItem(draftKey(ids[0])), null);
});

test('corrupted review draft is never silently overwritten by a memo save', () => {
  const storage = store();
  storage.setItem(draftKey(ids[0]), 'corrupted');
  assert.deepEqual(readProposalNote(storage, ids[0]), { note: '', state: 'unavailable' });
  assert.throws(() => saveProposalNote(storage, ids[0], 'update'), /stored_draft_unreadable/);
  assert.equal(storage.getItem(draftKey(ids[0])), 'corrupted');
});

test('review note limit is explicit', () => {
  const storage = store();
  assert.throws(() => saveProposalNote(storage, ids[0], 'a'.repeat(2001)), /note_too_long/);
  assert.equal(storage.getItem(draftKey(ids[0])), null);
});
