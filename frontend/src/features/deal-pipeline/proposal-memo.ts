import { reviewState } from '../../state';
import { draftKey } from './pipeline';

/** Note-only state is separate from source provenance and from calculated results. */
const memoKey = (id: string) => draftKey(id) + ':pending-note';
type MemoStorage = Pick<Storage, 'getItem' | 'setItem'>;

export function readProposalMemo(storage: Pick<Storage, 'getItem'>, id: string) {
  const rawDraft = storage.getItem(draftKey(id));
  if (rawDraft !== null) {
    const draft = reviewState.restoreInputs(rawDraft);
    if (!draft) return { state: 'unavailable' as const, note: '' };
    return { state: 'saved' as const, note: draft.note };
  }
  const pending = storage.getItem(memoKey(id));
  if (pending === null) return { state: 'empty' as const, note: '' };
  try {
    const parsed: unknown = JSON.parse(pending);
    if (typeof parsed !== 'object' || parsed === null || !('version' in parsed) || parsed.version !== 1 ||
      !('note' in parsed) || typeof parsed.note !== 'string' || parsed.note.length > 2000)
      return { state: 'unavailable' as const, note: '' };
    return { state: 'saved' as const, note: parsed.note };
  } catch { return { state: 'unavailable' as const, note: '' }; }
}

export function saveProposalMemo(storage: MemoStorage, id: string, note: string) {
  if (note.length > 2000) throw new Error('note_too_long');
  const key = draftKey(id);
  const raw = storage.getItem(key);
  if (raw !== null) {
    const draft = reviewState.restoreInputs(raw);
    if (!draft) throw new Error('draft_unavailable');
    storage.setItem(key, reviewState.saveInputs({ ...draft, note }));
  } else {
    storage.setItem(memoKey(id), JSON.stringify({ version: 1, note }));
  }
  return true;
}
