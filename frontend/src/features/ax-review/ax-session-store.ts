import { ApiError, createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { createDemoReviewState, integratedReviewPrompt } from './demo-fixtures';
import { matchesRiskBaseline } from '../risk/risk-contract';
import type { AxExecution, AxGlobalQuery, AxInterpretation, AxQuery, AxReport, AxTable, AxTask } from './live-contract';
import { humanToken, displayNumber, indicator, numeric } from './report-presentation';
import { openAxSession, type AxSessionTarget } from './live-session';
import type { AxReviewState, AxSiteSelection, AxConversationTurn, AxReportChange } from './types';

const api = createApiClient();
let demo: AxReviewState | null = null;

export interface LiveAxReview extends AxReviewState {
  kind: 'live';
  loadTarget?: () => Promise<AxSessionTarget>;
  globalMode?: 'discover' | 'compare_projects' | 'reassess';
  session?: Session;
  execution?: AxExecution;
  alternative?: Session;
  standalone?: { id: string; query: string; tables: AxTable[]; prior: boolean; document?: NonNullable<AxTask['result']>['document']; interpretation?: AxInterpretation }[];
  approvalOperation?: { key: string; id: string };
  busy: boolean;
  problem?: string;
  appliedContext?: boolean;
  reportChanges?: AxReportChange[];
  stale?: boolean;
  pending?: { message: string; global?: AxGlobalQuery };
  dismissed?: string[];
}

const live = new Map<string, LiveAxReview>();
const routes = new Map<string, string>();
const listeners = new Set<() => void>();
export function subscribeAxReview(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
export function liveAxReview(id: string) { return live.get(id); }

function publish(state: LiveAxReview) {
  live.set(state.id, state);
  listeners.forEach(listener => listener());
}

export function startAxReview(site: AxSiteSelection, prompt: string, key: string, loadTarget: NonNullable<LiveAxReview['loadTarget']>) {
  if (site.isDemo) return startDemoAxReview(prompt);
  const existing = routes.get(key);
  if (existing) {
    const state = live.get(existing)!;
    if (prompt.trim() && !state.busy) publish({ ...state, pending: { message: prompt } });
    return existing;
  }
  const id = crypto.randomUUID();
  routes.set(key, id);
  publish({ id, kind: 'live', site, initialPrompt: prompt, workspace: null, turns: [],
    loadTarget, pending: { message: prompt }, busy: false });
  return id;
}

export function startGlobalAxReview(site: AxSiteSelection | null, message: string, global: AxGlobalQuery) {
  const id = crypto.randomUUID();
  publish({ id, kind: 'live', site, initialPrompt: message, workspace: null, turns: [],
    globalMode: 'intent' in global ? global.intent.path : 'discover',
    pending: { message, global }, busy: false });
  return id;
}

export function startDemoAxReview(prompt?: string): string {
  demo = createDemoReviewState(prompt);
  return 'demo';
}
export function resetDemoAxReview() { demo = createDemoReviewState(); return demo; }
export function resolveAxReviewRoute(id: string | null) {
  return id === 'demo' ? demo ??= createDemoReviewState() : id ? live.get(id) : undefined;
}
export function saveAxReviewState(next: AxReviewState) {
  if (next.kind === 'demo') demo = next;
}

const statusLabels: Record<string, string> = {
  supported: '완료', partial: '완료', blocked: '진행 불가', failed: '실행 실패',
  out_of_scope: '검토 범위 외', excluded: '검토 범위 외', unsupported: '지원 범위 외',
  unsupported_scope: '지원 범위 외', needs_clarification: '추가 답변 필요',
  unavailable: '자료 없음', insufficient_data: '자료 부족', reference_only: '참고 자료',
  insufficient_evidence: '근거 부족', all_feasible: '탐색 범위 내 조건 충족',
  infeasible: '탐색 범위 내 충족 조건 없음', solved: '탐색 범위 내 조건 충족',
};

const REPORTABLE_TASK_STATUSES = new Set(['supported', 'partial', 'solved', 'all_feasible']);

function explainTaskLimitation(task: AxTask): string | undefined {
  if (task.clarification) return task.clarification;
  const reason = task.reason;
  if (reason) {
    const label = humanToken(reason);
    if (label !== reason) return `${label} · 수주 사전검토나 개발 조건 입력으로 누락 항목을 먼저 확인해 주세요.`;
  }
  if (task.status === 'blocked' || task.status === 'failed') {
    return '현재 사업지의 기준 입력 또는 계산 조건이 부족해 해당 검토를 실행하지 못했습니다. 수주 사전검토로 가용 자료와 누락 조건을 먼저 확인해 주세요.';
  }
  if (task.status === 'unsupported' || task.status === 'out_of_scope' || task.status === 'excluded') {
    return '현재 지원 범위에서 처리할 수 없는 요청입니다. 조건을 구체화하거나 지원되는 검토 항목으로 요청해 주세요.';
  }
  if (task.status === 'infeasible') {
    return '지정한 탐색 범위 내에서 목표 조건을 충족하는 조합을 찾지 못했습니다. 탐색 범위나 조건을 조정해 다시 검토해 주세요.';
  }
  if (task.status === 'partial' && task.tables.length === 0) {
    return '일부 기준 입력(개발계획·분양가·공사비 조건 등)이 부족해 비교 산출물을 생성하지 못했습니다. 수주 사전검토로 현재 가용 자료를 확인해 주세요.';
  }
  return undefined;
}
function reviewTurnDetails(report: AxReport): Pick<AxConversationTurn, 'partialItems' | 'artifactRefs' | 'excludedNote' | 'followUps'> {
  const rows = (id: string) => report.tables.find(table => table.id === id)?.rows ?? [];
  const economics = rows('current_economics');
  const benchmarks = rows('contract_benchmark');
  const metric = (key: string) => economics.find(row => row.metric === key);
  const cost = benchmarks.find(row => row.field === 'unit_rate_p50_krw_m2');
  const duration = benchmarks.find(row => row.field === 'base_months_p50');
  const candidates = [
    { label: '일반분양 수입', row: metric('revenue') },
    { label: '금융비 후 부분 차액', row: metric('scoped_margin_after_finance') },
    { label: '참고 공사비 단가', row: cost, reference: true },
    { label: '참고 공사기간', row: duration, reference: true },
  ];
  const usable = candidates.filter(({ row }) => row && numeric(row.value) !== undefined &&
    !row.stale && !['stale', 'unsupported', 'not_applicable', 'unavailable'].includes(String(row.status ?? row.state)));
  const partialItems = [...usable, ...candidates.filter(item => !usable.includes(item) && !item.reference && item.row && item.row.value == null)]
    .slice(0, 3).map(({ label, row, reference }) => {
      const item = indicator(label, row, true);
      return { label, value: item.value, ...(reference ? { note: '비교 사례 기준' } : {}) };
    });
  const hasSection = (id: string) => report.sections.some(section => section.id === id);
  const artifactRefs: NonNullable<AxConversationTurn['artifactRefs']> = [];
  if (hasSection('profile')) artifactRefs.push({ artifactId: 'profile', title: '수주 사전검토 결과', subtitle: '현재 보고서 · 사업 현황 및 핵심 지표' });
  if (hasSection('contracts') && (cost?.value != null || duration?.value != null ||
      ['contract_benchmark_cohort', 'contract_history', 'contract_cost_cases'].some(id => rows(id).length)))
    artifactRefs.push({ artifactId: 'contracts', title: '유사 도급 사례', subtitle: '현재 보고서 · 도급 근거' });
  const followUps: NonNullable<AxConversationTurn['followUps']> = [];
  if (hasSection('contracts')) followUps.push({ label: '도급 근거 보완', prompt: '유사 도급 사례와 공사비 근거를 보완해 줘.' });
  if (hasSection('market')) followUps.push({ label: '분양시장 검토', prompt: '주변 분양시장과 시세를 검토해 줘.' });
  return { partialItems, artifactRefs, followUps, excludedNote: '계산 제외: IRR · DSCR' };
}

// Compare consecutive, same-session report payloads, not cumulative update flags alone.
function alternativeReportChanges(previous: AxExecution['review'] | undefined, next: AxExecution['review'], tasks: AxTask[]): AxReportChange[] | undefined {
  if (!previous || !next || previous.snapshot.binding.session_id !== next.snapshot.binding.session_id ||
      previous.snapshot.binding.site_id !== next.snapshot.binding.site_id ||
      previous.snapshot.snapshot_hash === next.snapshot.snapshot_hash ||
      !next.report.tables.some(table => table.id === 'bilateral_economics' && table.rows.length)) return;
  const update = next.section_updates?.economics;
  if (!update?.query_id || !tasks.some(task => task.query_id === update.query_id) ||
      JSON.stringify(update) === JSON.stringify(previous.section_updates?.economics)) return;
  const payload = (report: AxReport, id: string) => {
    const section = report.sections.find(item => item.id === id);
    if (!section) return undefined;
    return JSON.stringify([section, report.tables.filter(table => section.table_ids.includes(table.id)),
      report.charts.filter(chart => section.table_ids.includes(chart.table_id))]);
  };
  return next.report.sections.flatMap(section => {
    const before = payload(previous.report, section.id);
    const after = payload(next.report, section.id);
    if (before === undefined || after === undefined) return [];
    const stale = next.section_updates?.[section.id]?.stale ||
      next.report.tables.some(table => section.table_ids.includes(table.id) && table.rows.some(row => row.stale === true));
    const status: AxReportChange['status'] = stale ? 'stale' : before === after ? 'unchanged' : 'updated';
    return [{ id: section.id, label: section.title, status }];
  });
}

function turn(role: AxConversationTurn['role'], text: string): AxConversationTurn {
  return { id: crypto.randomUUID(), role, text };
}
export function reviewProblem(error: unknown) {
  if (error instanceof ApiError && error.code === 'ax_discovery_household_bound_ambiguous') {
    return '탐색할 계획세대수의 최소값이나 최대값을 구체적으로 입력해 주세요.';
  }
  if (error instanceof ApiError && (error.status === 409 || error.status === 404 || error.kind === 'binding_mismatch')) {
    return '검토 조건이나 자료 판본이 변경되었거나 세션이 만료되었습니다. 사업지와 검토 조건을 다시 확인해 주세요.';
  }
  if (error instanceof ApiError && error.kind === 'timeout') return '응답 시간이 초과되었습니다. 기존 결과를 유지했습니다.';
  if (error instanceof ApiError && error.status === 422) return '요청에 필요한 조건을 확인해 주세요. 기존 결과를 유지했습니다.';
  if (error instanceof ApiError && error.status === 503) return '현재 검토 서비스 또는 자료를 사용할 수 없습니다.';
  if (error instanceof Error && error.message === 'management_review_baseline_unavailable') return '사업관리 기준계획을 현재 검토 세션으로 열 수 없습니다.';
  return '요청을 처리하지 못했습니다. 기존 결과를 유지했습니다.';
}

export async function executeGlobalAxTurn(id: string, message: string, query: AxGlobalQuery) {
  const state = live.get(id);
  if (!state || state.busy) return;
  const turns = [...state.turns, turn('user', message)];
  const next = { ...state, turns, pending: undefined, busy: true, problem: undefined };
  publish(next);
  try {
    const result = await api.executeAxGlobal(query);
    const interp = result.interpretation ?? undefined;
    const standalone = [...(state.standalone ?? []), {
      id: result.operation_id, query: message, tables: result.tables, prior: false,
      ...(interp ? { interpretation: interp } : {}),
    }].slice(-12);
    const response: AxConversationTurn = {
      ...turn('peak', interp && !interp.stale ? interp.conclusion.text : result.tables.length ? '요청한 검토 결과를 정리했습니다.' : (statusLabels[result.status] ?? '검토 결과 확인 필요') + ' 상태입니다.'),
      ...(result.tables.length ? { artifactRefs: [{ artifactId: result.operation_id, title: message || '검토 결과', subtitle: '산출물 보기' }] } : {}),
      ...(result.reason ? { boundaryNote: `처리 제한 사유: ${humanToken(result.reason)}` } : {}),
    };
    publish({ ...next, busy: false, standalone, turns: [...turns, response] });
  } catch (error) {
    const problem = error instanceof ApiError && (error.kind === 'binding_mismatch' || error.status === 404)
      ? '요청과 일치하는 사업지 결과를 확인할 수 없습니다.' : reviewProblem(error);
    publish({ ...next, busy: false, problem, turns: [...turns, turn('peak', problem)] });
  }
}

export async function executeAxTurn(id: string, message: string, answerTo?: string, recover = false) {
  const state = live.get(id);
  if (!state || state.busy || (state.stale && !recover) || (answerTo && !state.execution?.context_ref)) return;
  if (!state.loadTarget) {
    if (state.globalMode === 'discover' && message.trim()) await executeGlobalAxTurn(id, message, { message });
    return;
  }
  const turns = message.trim() ? [...state.turns, turn('user', message)] : state.turns;
  let next: LiveAxReview = { ...state, turns, pending: undefined, busy: true, problem: undefined };
  publish(next);
  try {
    let session = next.session;
    if (recover) {
      const target = await state.loadTarget();
      session = await openAxSession(session ? {
        ...target,
        siteVersion: session.view.mapping.site_version,
        sourceVersion: session.view.source.source_version,
        selection: session.source_selection ?? target.selection,
        request: session.view.request,
        existing: session,
      } : target, true);
    } else if (!session) {
      session = await openAxSession(await state.loadTarget());
    }
    next = { ...next, session };
    const context_ref = recover ? undefined : next.execution?.context_ref;
    // The unchanged first-party preset already has a known executor.
    // Modified requests and clarification answers must still use natural-language routing.
    const isReviewPreset = !answerTo && message.trim() === integratedReviewPrompt(state.site?.name);
    const query: AxQuery = message.trim() && !isReviewPreset
      ? { message, ...(context_ref ? { context_ref } : {}), ...(answerTo ? { answer_to: answerTo } : {}) }
      : { tasks: [{ query: message.trim() || '사업지 통합 사전검토', depends_on: [], intent: { path: 'review' } }], ...(context_ref ? { context_ref } : {}) };
    const execution = await api.executeAx(session, query);
    if (recover && !execution.review) {
      publish({ ...next, stale: true, busy: false, problem: '새 보고서를 생성하지 못했습니다. 이전 결과를 유지했습니다.' });
      return;
    }
    const newTasks = answerTo ? execution.results.filter(task => task.query_id === answerTo ||
      task.status !== state.execution?.results.find(previous => previous.query_id === task.query_id)?.status) : execution.results;
    const returnedInterp = execution.interpretation;
    const interp = returnedInterp && !returnedInterp.stale &&
      (!returnedInterp.operation_id || returnedInterp.operation_id === execution.operation_id) &&
      (returnedInterp.scope === 'standalone_task' ||
        (returnedInterp.scope === 'integrated_review' &&
          returnedInterp.snapshot_hash === execution.review?.snapshot.snapshot_hash))
      ? returnedInterp : undefined;
    const failedSections = Object.entries(execution.review?.section_updates ?? {}).filter(([, section]) =>
      section.operation_id === execution.operation_id && (section.stale || section.status === 'partial'));
    const hasStale = !!returnedInterp?.stale || failedSections.length > 0;
    const integratedTask = newTasks.some(task => task.path === 'review' && !task.presentation_only &&
      (task.status === 'supported' || task.status === 'partial'));
    const report = integratedTask ? execution.review?.report : undefined;
    const facts = report?.tables.find(table => table.id === 'review_highlights')?.rows ?? [];
    const benchmark = (field: string) => {
      const row = facts.find(row => row.field === field && row.source_table_id === 'contract_benchmark');
      return row ? displayNumber(row.value, row.unit, row.field) : undefined;
    };
    const cost = benchmark('unit_rate_p50_krw_m2');
    const duration = benchmark('base_months_p50');
    const hasReferences = !!(cost || duration);
    const baseline = report?.tables.find(table => table.id === 'current_economics')?.rows;
    const missing = baseline ? [
      ['revenue', '일반분양 수입'], ['cost_before_finance', '공사비'], ['finance_cost', '금융비용'],
    ].filter(([key]) => numeric(baseline.find(row => row.metric === key)?.value) === undefined).map(([, label]) => label) : [];
    const reviewText = [
      '사전검토를 완료했습니다.',
      hasReferences ? '유사 도급 사례를 바탕으로 참고 공사비 또는 공사기간을 확인했습니다.' : undefined,
      missing.length ? '기준안의 ' + missing.join('·') + '의 산정이 완료되지 않아 사업수지 판단은 제한적입니다.' : undefined,
      '검토 결과에서 세부 내용을 확인할 수 있습니다.',
    ].filter(Boolean).join(' ');
    const followUp = report?.tables.find(table => table.id === 'priority_checks')?.rows[0]?.display_action;
    const currentTables = execution.results.filter(task =>
      REPORTABLE_TASK_STATUSES.has(task.status) && task.tables.length > 0);
    const standaloneInterp = interp?.scope === 'standalone_task' ? interp : undefined;
    const attachToTask = !!standaloneInterp && execution.results.length === 1 && currentTables.length === 1;
    const firstLimitation = !interp && !execution.review && currentTables.length === 0
      ? newTasks.map(explainTaskLimitation).find(Boolean)
      : (!interp && currentTables.length === 0 && newTasks.some(t => !REPORTABLE_TASK_STATUSES.has(t.status))
        ? newTasks.filter(t => !REPORTABLE_TASK_STATUSES.has(t.status)).map(explainTaskLimitation).find(Boolean)
        : undefined);
    const turnText = interp
      ? interp.conclusion.text
      : report ? reviewText : currentTables.length ? '요청한 검토 결과를 정리했습니다. 산출물에서 세부 내용을 확인할 수 있습니다.'
        : (statusLabels[execution.status] ?? '검토 결과 확인 필요') + ' 상태입니다.';
    const failedIds = new Set(failedSections.map(([sectionId]) => sectionId));
    const reportSections = execution.review?.report.sections ?? [];
    const failedTitles = reportSections.filter(section => failedIds.has(section.id)).map(section => section.title);
    const boundaryNote = hasStale
      ? '이전 결과가 포함되어 있습니다 · 재확인 필요' +
        (failedTitles.length && failedTitles.length < reportSections.length ? ' · ' + failedTitles.join(', ') : '')
      : firstLimitation ?? (!interp && typeof followUp === 'string' && followUp ? '다음 단계: ' + followUp + '.' : undefined);
    const response: AxConversationTurn = {
      ...turn('peak', turnText),
      ...(report && !hasStale ? reviewTurnDetails(report) : {}),
      ...(boundaryNote ? { boundaryNote } : {}),
      ...(newTasks.length === 1 && integratedTask && report ? {} : { progress: newTasks.map(task => ({ label: task.query,
        status: REPORTABLE_TASK_STATUSES.has(task.status) || task.status === 'infeasible' ? 'done' : 'blocked',
        note: task.clarification ?? statusLabels[task.status] ?? '결과 확인 필요' })) }),
    };
    const hasNewStandalone = currentTables.length > 0 || !!standaloneInterp;
    const standalone = (hasNewStandalone || recover || (execution.review && !state.execution?.review)) ? [
      ...(recover || (execution.review && !state.execution?.review) ? [] : (state.standalone ?? []))
        .filter(item => !currentTables.some(task => task.query === item.query))
        .map(item => ({ ...item, prior: true })),
      ...currentTables.map((task, idx) => ({ id: `${execution.operation_id}-${task.query_id}`,
        query: task.query, tables: task.tables, prior: false, document: task.result?.document,
        ...(idx === 0 && attachToTask ? { interpretation: standaloneInterp } : {}) })),
      ...(standaloneInterp && !attachToTask ? [{ id: `${execution.operation_id}-interpretation`,
        query: '요청 종합 해석', tables: [], prior: false, interpretation: standaloneInterp }] : []),
    ].slice(-12) : (state.standalone ?? []);
    const refs = response.artifactRefs ?? [];
    for (const task of currentTables.slice(0, 2)) {
      if (task.presentation_only) continue;
      refs.push({ artifactId: execution.operation_id + '-' + task.query_id, title: task.query || '검토 결과', subtitle: '산출물 보기' });
    }
    if (refs.length) response.artifactRefs = refs.slice(0, 3);
    const reportChanges = recover ? undefined : execution.review?.snapshot.snapshot_hash === state.execution?.review?.snapshot.snapshot_hash
      ? state.reportChanges : alternativeReportChanges(state.execution?.review, execution.review, newTasks);
    publish({ ...next, execution, standalone, reportChanges, stale: false, busy: false, turns: [...turns, response],
      approvalOperation: undefined, dismissed: answerTo ? state.dismissed : undefined });
  } catch (error) {
    const problem = reviewProblem(error);
    const stale = recover || isStaleReview(error);
    publish({ ...next, stale, busy: false, problem, turns: [...turns, turn('peak', problem)] });
  }
}

export function dismissAxQuestion(id: string, queryId: string) {
  const state = live.get(id);
  if (state && !state.busy) publish({ ...state, dismissed: [...(state.dismissed ?? []), queryId] });
}

function isStaleReview(error: unknown) {
  return error instanceof ApiError && (error.status === 409 || error.status === 404 || error.kind === 'binding_mismatch');
}

export function restartAxReview(id: string) {
  void executeAxTurn(id, '', undefined, true);
}

export function eligibleAxApproval(state: LiveAxReview | undefined, task: AxTask, table: AxTable) {
  const approval = table.approval;
  if (!approval || !state?.session || state.stale || state.alternative || task.presentation_only ||
      !['partial', 'supported', 'solved', 'all_feasible'].includes(task.status) ||
      !state.execution?.results.includes(task) || !task.tables.includes(table)) return;
  return ('preview_intent' in approval ? approval.event_version === state.session.event_version
    : matchesRiskBaseline(approval.baseline, state.session)) ? approval : undefined;
}

export async function applyAxAlternative(id: string, task: AxTask, table: AxTable) {
  const state = live.get(id);
  if (!state?.session || state.busy) return;
  const approval = eligibleAxApproval(state, task, table);
  if (!approval || !window.confirm('이 대안을 별도 검토 세션에 적용할까요?')) return;
  const key = approval.candidate_hash;
  const operation = state.approvalOperation?.key === key ? state.approvalOperation.id : crypto.randomUUID();
  const next = { ...state, busy: true, approvalOperation: { key, id: operation } };
  publish(next);
  try {
    let alternative: Session;
    if ('preview_intent' in approval) {
      alternative = await api.applyAxDevelopment(state.session, approval, operation);
    } else {
      const { baseline, operation_id } = approval;
      alternative = await api.reverseApply(state.session, baseline, operation_id, approval.candidate_hash, { allowScopedResult: true });
    }
    publish({ ...next, busy: false, problem: undefined,
      alternative: { ...alternative, source_selection: state.session.source_selection },
      turns: [...state.turns, turn('peak', '별도 검토 세션에 대안을 적용했습니다.')] });
  } catch (error) {
    publish({ ...next, busy: false, problem: reviewProblem(error),
      stale: isStaleReview(error) });
  }
}

export function continueAxAlternative(id: string) {
  const state = live.get(id);
  if (!state?.alternative || state.busy) return;
  publish({ ...state, session: state.alternative, alternative: undefined, execution: undefined, standalone: undefined,
    appliedContext: true, reportChanges: undefined, approvalOperation: undefined, dismissed: undefined,
    turns: state.turns.map(item => ({ ...item, artifactRefs: undefined, followUps: undefined })) });
  void executeAxTurn(id, '');
}
