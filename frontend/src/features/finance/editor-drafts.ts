import type { ReviewRequest, Session } from '../../contracts';

export const reviewEditors = ['development', 'pricing', 'housing', 'financeCost', 'schedule'] as const;
export type ReviewEditor = typeof reviewEditors[number];
export type EditorSessions = Partial<Record<ReviewEditor, Session>>;
export type EditorDirty = Record<ReviewEditor, boolean>;

function sameContext(a: Session, b: Session) {
  return a.session_id === b.session_id && a.view.snapshot_id === b.view.snapshot_id &&
    a.view.mapping.site_id === b.view.mapping.site_id && a.view.mapping.site_version === b.view.mapping.site_version &&
    a.view.request.plan.plan_id === b.view.request.plan.plan_id &&
    a.view.request.scenario.scenario_id === b.view.request.scenario.scenario_id;
}

export function editorSource(current: Session, held: EditorSessions, editor: ReviewEditor): Session {
  const source = held[editor];
  return source && sameContext(source, current) ? source : current;
}

// Keep only unapplied siblings mounted on their original input. A successful writer resets itself.
export function retainEditorSessions(held: EditorSessions, previous: Session, next: Session,
  dirty: EditorDirty, applied?: ReviewEditor): EditorSessions {
  if (!sameContext(previous, next)) return {};
  return Object.fromEntries(reviewEditors.filter(editor => dirty[editor] && editor !== applied)
    .map(editor => [editor, editorSource(previous, held, editor)]));
}

export function releaseCleanEditorSessions(held: EditorSessions, dirty: EditorDirty): EditorSessions {
  const keep = reviewEditors.filter(editor => held[editor] && dirty[editor]);
  return keep.length === Object.keys(held).length ? held :
    Object.fromEntries(keep.map(editor => [editor, held[editor]]));
}

const equal = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const record = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value);

function merge(base: unknown, draft: unknown, latest: unknown): unknown {
  if (equal(draft, base)) return latest;
  if (equal(latest, base) || equal(latest, draft)) return draft;
  if (record(base) && record(draft) && record(latest)) {
    const result: Record<string, unknown> = {};
    for (const key of new Set([...Object.keys(base), ...Object.keys(draft), ...Object.keys(latest)])) {
      const value = merge(base[key], draft[key], latest[key]);
      if (value !== undefined) result[key] = value;
    }
    return result;
  }
  // Arrays (products, price rows, monthly schedules) are validated as complete units.
  throw Error('같은 입력이 다른 편집에서 변경되었습니다. 입력값은 보존했습니다. 변경된 조건을 확인한 뒤 해당 입력을 다시 편집하세요.');
}

export function mergeEditorRequest(source: Session, draft: ReviewRequest, current: Session): ReviewRequest {
  if (!sameContext(source, current) || source.event_version > current.event_version) {
    throw Error('검토 대상이나 판본이 달라 적용하지 않았습니다. 현재 검토를 다시 확인하세요.');
  }
  return merge(source.view.request, draft, current.view.request) as ReviewRequest;
}
