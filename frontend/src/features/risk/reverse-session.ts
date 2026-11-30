import type { Session } from '../../contracts';

// Applications remain owned by their origin until comparison succeeds or the origin changes.
export function retainAlternative(pending: Map<string, Session[]>, origin: Session, alternative: Session) {
  const entries = pending.get(origin.session_id) ?? [];
  if (!entries.some(item => item.session_id === alternative.session_id)) entries.push(alternative);
  pending.set(origin.session_id, entries);
}

export function transferAlternative(pending: Map<string, Session[]>, origin: Session, alternative: Session) {
  const entries = (pending.get(origin.session_id) ?? []).filter(item => item.session_id !== alternative.session_id);
  if (entries.length) pending.set(origin.session_id, entries);
  else pending.delete(origin.session_id);
}

export function takeAlternatives(pending: Map<string, Session[]>, origin: Session) {
  const entries = pending.get(origin.session_id) ?? [];
  pending.delete(origin.session_id);
  return entries;
}
