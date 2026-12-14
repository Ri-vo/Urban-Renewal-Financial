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


// Explicit ownership. The caller cannot replace another stage's request wholesale.
const ownedPaths: Record<ReviewEditor, string[]> = {
  development: ['plan', 'scenario.price_rows', 'budget.base_evidence.general_sale'],
  pricing: ['plan.construction_basis', 'plan.construction_basis_area_m2', 'plan.evidence_status',
    'scenario.construction_rate_krw_m2', 'p33_construction_total', 'construction_observed_evidence',
    'budget.base_evidence.construction', 'semantic_scope.version', 'semantic_scope.source_ref', 'semantic_scope.cost_finance.construction', 'construction_benchmark.cost'],
  housing: ['scenario.price_rows', 'budget.base_evidence.general_sale'],
  financeCost: ['finance.cost_assumption'],
  schedule: ['scenario.periods', 'scenario.receipt_weights', 'scenario.payment_weights', 'scenario.opening_cash_krw',
    'finance.opening_cash', 'finance.opening_balance_date', 'finance.loan', 'finance.schedule',
    'finance.cost_assumption.allocation_method', 'finance.cost_assumption.allocation_weights',
    'project_schedule', 'construction_benchmark.payment_assumption', 'semantic_scope'],
};
const equal = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const object = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
function at(value: unknown, path: string): unknown {
  return path.split('.').reduce<unknown>((node, key) => object(node) ? node[key] : undefined, value);
}
function put(value: Record<string, unknown>, path: string, next: unknown) {
  const parts = path.split('.');
  let node = value;
  for (const key of parts.slice(0, -1)) {
    if (!object(node[key])) node[key] = {};
    node = node[key] as Record<string, unknown>;
  }
  const key = parts.at(-1)!;
  if (next === undefined) delete node[key];
  else node[key] = structuredClone(next);
}
function changes(base: unknown, draft: unknown, prefix: string): string[] {
  if (equal(base, draft)) return [];
  if ((object(base) && object(draft)) || (base === undefined && object(draft))) {
    const before = object(base) ? base : {};
    return [...new Set([...Object.keys(before), ...Object.keys(draft as object)])]
      .flatMap(key => changes(before[key], (draft as Record<string, unknown>)[key], prefix ? prefix + '.' + key : key));
  }
  // Arrays remain a complete validation unit; no implicit row reconciliation.
  return [prefix];
}
function owns(editor: ReviewEditor, path: string) {
  if (!ownedPaths[editor].some(root => path === root || path.startsWith(root + '.'))) return false;
  if (editor === 'development' && /^plan\.(site_id|plan_id|version|source_version)$/.test(path)) return false;
  if (editor === 'financeCost' && /\.(allocation_method|allocation_weights)(\.|$)/.test(path)) return false;
  if (editor === 'pricing' && path.startsWith('semantic_scope.') && path.endsWith('.periods')) return false;
  if (editor === 'schedule' && path.startsWith('semantic_scope.') && !path.endsWith('.periods')) return false;
  return true;
}
export function applyStageChanges(editor: ReviewEditor, source: Session, draft: ReviewRequest, current: Session): ReviewRequest {
  if (!sameContext(source, current) || source.event_version > current.event_version) {
    throw Error('검토 대상이나 판본이 달라 적용하지 않았습니다. 편집값은 보존했습니다.');
  }
  const result = structuredClone(current.view.request);
  const beforeCost = source.view.request.finance.cost_assumption;
  const nextCost = draft.finance.cost_assumption;
  const latestCost = current.view.request.finance.cost_assumption;
  const modeOf = (value: unknown) => (value as { mode?: string } | undefined)?.mode;
  // A mode change replaces the discriminated assumption as a unit, including obsolete allocation fields.
  const changesCostMode = modeOf(beforeCost) !== modeOf(nextCost) &&
    (editor === 'financeCost' || (editor === 'schedule' && modeOf(nextCost) === 'monthly'));
  if (changesCostMode) {
    if (!equal(beforeCost, latestCost) && !equal(nextCost, latestCost)) {
      throw Error('같은 금융비용 조건이 다른 편집에서 변경되었습니다. 편집값은 보존했습니다.');
    }
    put(result as Record<string, unknown>, 'finance.cost_assumption', nextCost);
  }
  for (const path of changes(source.view.request, draft, '')) {
    if (path.split('.').some(key => ['__proto__', 'prototype', 'constructor'].includes(key))) throw Error('지원하지 않는 입력 필드입니다.');
    if (editor === 'pricing' && path.startsWith('semantic_scope.cost_finance.') && path.endsWith('.periods') && at(current.view.request, path) === undefined) {
      put(result as Record<string, unknown>, path, current.view.request.scenario.periods);
      continue;
    }
    if (changesCostMode && (path === 'finance.cost_assumption' || path.startsWith('finance.cost_assumption.'))) continue;
    if (!owns(editor, path)) continue;
    const previous = at(source.view.request, path), next = at(draft, path), latest = at(current.view.request, path);
    if (!equal(previous, latest) && !equal(next, latest)) {
      throw Error('같은 입력이 다른 편집에서 변경되었습니다. 편집값은 보존했습니다. 최신 조건을 확인하세요.');
    }
    put(result as Record<string, unknown>, path, next);
  }
  return result;
}

export function usesMonthlyFinance(request: ReviewRequest | undefined) {
  const assumption = request?.finance.cost_assumption as { mode?: string } | undefined;
  return assumption?.mode === 'monthly' || (!assumption && Array.isArray(request?.finance.schedule) && request.finance.schedule.length > 0);
}
export function pendingForStage(stage: 'development' | 'business' | 'cashflow' | 'scenario', dirty: EditorDirty, request?: ReviewRequest) {
  if (stage === 'development') return dirty.development;
  if (stage === 'business') return dirty.development || dirty.pricing || dirty.housing || dirty.financeCost ||
    (dirty.schedule && usesMonthlyFinance(request));
  return Object.values(dirty).some(Boolean);
}
