import { reviewState } from '../../state';
import { draftKey } from './pipeline';

/** The design's memo is a review field, not source provenance. Never fabricate a result. */
type Reader = Pick<Storage, 'getItem'>;
type Writer = Pick<Storage, 'getItem' | 'setItem'>;
const memoKey = (dealId: string) => `peak-v04-proposal-memo:${dealId}`;

export function readProposalNote(storage: Reader, dealId: string): { note: string; state: 'saved' | 'empty' | 'unavailable' } {
  const raw = storage.getItem(draftKey(dealId));
  if (raw !== null) {
    const parsed = reviewState.restoreInputs(raw);
    return parsed ? { note: parsed.note ?? '', state: 'saved' } : { note: '', state: 'unavailable' };
  }
  const pending = storage.getItem(memoKey(dealId));
  if (pending === null) return { note: '', state: 'empty' };
  try {
    const json: unknown = JSON.parse(pending);
    if (!json || typeof json !== 'object' || !('version' in json) || json.version !== 1 ||
      !('note' in json) || typeof json.note !== 'string' || json.note.length > 2000) {
      return { note: '', state: 'unavailable' };
    }
    return { note: json.note, state: 'saved' };
  } catch { return { note: '', state: 'unavailable' }; }
}

export function saveProposalNote(storage: Writer, dealId: string, note: string): void {
  if (note.length > 2000) throw new Error('note_too_long');
  const raw = storage.getItem(draftKey(dealId));
  if (raw === null) {
    storage.setItem(memoKey(dealId), JSON.stringify({ version: 1, note }));
    return;
  }
  const original = reviewState.restoreInputs(raw);
  if (!original) throw new Error('stored_draft_unreadable');
  storage.setItem(draftKey(dealId), reviewState.saveInputs({ ...original, note }));
}
