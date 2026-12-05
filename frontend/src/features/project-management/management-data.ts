import { readPipeline } from '../deal-pipeline/pipeline';
import { displayEok, exactWon } from '../finance/money-format';
import { useEffect, useRef, useState } from 'react';
import { loadProject } from '../../api';
import { actualLabel, loadHistory, timeline, type History, type Project } from './live';
import type { MonthState } from './model';
import { baselineCandidates, loadBaselineCalculation, loadCurrentCalculation, type ManagementCalculation } from './finance-api';
import { amountDelta, asRecord } from './finance-boundary';

export const unknown = '미확인';
const unset = '미산정';
const text = (value: unknown) => typeof value === 'string' && value.trim() ? value : unknown;
function money(value: unknown) {
  if (typeof value !== 'number' || !Number.isSafeInteger(value)) return unset;
  const units = BigInt(Math.abs(value));
  const whole = (units / 100_000_000n).toLocaleString('ko-KR');
  const remainder = (units % 100_000_000n).toString().padStart(8, '0').replace(/0+$/, '');
  return (value < 0 ? '−' : '') + whole + (remainder ? '.' + remainder : '');
}
export const decisionLabels: Record<string, string> = { continue: '검토 계속', revise: '조건 수정', hold: '보류' };

export type DetailPart = 'history' | 'current' | 'baseline';
type Detail = { status: string; project: Project | null; history: History;
  current: ManagementCalculation | null; baseline: ManagementCalculation | null;
  pending: readonly DetailPart[]; failed: readonly DetailPart[] };
const blank: Detail = { status: '관리 사업을 선택하세요', project: null, history: [], current: null, baseline: null, pending: [], failed: [] };

export function useManagementDetail(id: string | null, revision: number) {
  const [loaded, setLoaded] = useState<{ id: string; revision: number; data: Detail }>();
  // Historical baseline results are immutable; reuse one per baseline version and candidate set.
  // Current results, history and comparisons are re-read: the server re-validates them on every read.
  const baselineReuse = useRef<{ key: string; value: ManagementCalculation | null }>(undefined);
  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    const signal = controller.signal;
    const publish = (data: Detail) => { if (!signal.aborted) setLoaded({ id, revision, data }); };
    void (async () => {
      try {
        const project = await loadProject(id, signal);
        const baselineKey = JSON.stringify([project.id, project.baseline_version, baselineCandidates(project)]);
        const reused = baselineReuse.current?.key === baselineKey ? baselineReuse.current : undefined;
        let data: Detail = { status: '', project, history: [], current: null, baseline: reused?.value ?? null,
          pending: reused ? ['history', 'current'] : ['history', 'current', 'baseline'], failed: [] };
        publish(data);
        // Each independent part is shown as soon as it settles; a failed part does not hide the others.
        const settle = <K extends DetailPart>(part: K, task: Promise<Detail[K]>, onValue?: (value: Detail[K]) => void) =>
          task.then(value => ({ value }), () => null).then(outcome => {
            if (signal.aborted) return;
            if (outcome) onValue?.(outcome.value);
            const failed = outcome ? data.failed : [...data.failed, part];
            data = { ...data, ...(outcome ? { [part]: outcome.value } : {}), pending: data.pending.filter(item => item !== part),
              failed, status: failed.length ? '일부 기록 조회 실패' : '' };
            publish(data);
          });
        await Promise.all([
          settle('history', loadHistory(id, signal)),
          settle('current', loadCurrentCalculation(project, signal)),
          reused ? undefined : settle('baseline', loadBaselineCalculation(project, signal),
            value => { baselineReuse.current = { key: baselineKey, value }; }),
        ]);
      } catch (error) {
        const code = error instanceof Error ? error.message : '';
        const status = ({
          management_unconfigured: '사업관리 저장소 미설정',
          management_http_404: '등록된 관리 사업을 찾을 수 없습니다 (404)',
          management_http_403: '이 사업에 접근할 수 없습니다 (403)',
          management_http_503: '관리 서비스에서 요청을 처리할 수 없습니다 (503)',
        } as Record<string, string>)[code] ?? '관리 사업 조회 실패';
        publish({ ...blank, status });
      }
    })();
    return () => controller.abort();
  }, [id, revision]);
  return id && loaded?.id === id && loaded.revision === revision ? loaded.data
    : id ? { ...blank, status: '사업관리 자료 조회 중' } : blank;
}

const names = (ids: readonly string[], rows: Project['milestones']) => ids.map(id => rows[id]?.name ?? id).join(' · ');
export function scheduleData(project: Project | null, maturity: string | null = null) {
  const milestones = project?.milestones ?? {};
  const items = Object.values(milestones);
  const days = timeline([maturity, ...items.flatMap(item => [item.baseline_date, item.forecast_date, item.actual_date])]);
  const axis = days.map((day, index) => ({ index, year: day.slice(0, 4), label: Number(day.slice(5)) + '월' }));
  const position = (date: string | null) => {
    const index = date ? days.indexOf(date.slice(0, 7)) : -1;
    return index < 0 ? undefined : { left: (index * 100 / days.length) + '%', width: (100 / days.length) + '%' };
  };
  const todayIndex = days.indexOf(new Date().toISOString().slice(0, 7));
  const schedule = items.map(item => {
    const successors = items.filter(other => other.predecessors.includes(item.id)).map(other => other.id);
    const relations = [...new Set([...item.predecessors, ...successors])];
    const forecast = text(item.forecast_date);
    return { id: item.id, name: item.name, basis: text(item.evidence), owner: text(item.owner),
      status: item.status, actual: item.actual_date, baseline: text(item.baseline_date), forecast,
      changed: !!item.forecast_date && item.forecast_date !== item.baseline_date,
      precondition: names(item.predecessors, milestones) || null, links: names(relations, milestones) || null,
      relations, evidence: item.evidence, geometry: {
        baseline: position(item.baseline_date), forecast: position(item.forecast_date),
        unconfirmed: item.forecast_date || item.actual_date ? undefined
          : position(item.baseline_date) ?? { left: '0%', width: '100%' },
        today: todayIndex < 0 ? undefined : (todayIndex * 100 / days.length) + '%',
      },
    };
  });
  return { axis, yearGroups: [...new Set(axis.map(month => month.year))], schedule, maturityPosition: position(maturity) };
}

export function decisionData(project: Project | null) {
  const reg = project?.registration;
  const baseline = asRecord(reg?.baseline);
  return {
    date: text(reg?.management_start_date), title: '등록 당시 판단',
    rows: [
      ['판단', decisionLabels[text(baseline?.decision)] ?? unknown], ['메모', text(baseline?.note)],
      ['개발안', text(reg?.plan_ref)], ['금융 조건', text(reg?.scenario_ref)],
      ['원천 스냅샷', text(baseline?.source_snapshot)],
    ],
  };
}

export function financeData(detail: Detail) {
  const latest = detail.current?.result.status === 'calculated' ? detail.current.result : null;
  const baseline = detail.baseline?.result.status === 'calculated' ? detail.baseline.result : null;
  const forecast = ([
    ['매출', baseline?.economics.revenue, latest?.economics.revenue],
    ['금융비용 전 사업비', baseline?.economics.cost_before_finance, latest?.economics.cost_before_finance],
    ['금융비용', baseline?.economics.finance_cost, latest?.economics.finance_cost],
    ['금융 후 부분 수지', baseline?.economics.scoped_margin_after_finance, latest?.economics.scoped_margin_after_finance],
    ['최대 월말 부족액', baseline?.maximum_cash_deficit, latest?.maximum_cash_deficit],
  ] as const).map(([item, a, b]) => {
    const delta = amountDelta(a, b);
    return { item, baseline: money(a), actual: unset, before: unset, after: money(b),
      delta: delta === null ? unset : (delta > 0 ? '+' : '') + money(delta),
      display: { baseline: displayEok(a), after: displayEok(b), delta: delta === null ? unset : (delta > 0 ? '+' : '') + displayEok(delta) },
      exact: { baseline: exactWon(a), after: exactWon(b), delta: exactWon(delta) } };
  });
  const periods = new Map(latest?.periods.map(item => [item.month, item]));
  const actuals = new Map(Object.values(detail.project?.actuals ?? {}).map(item => [item.month, item]));
  const months = [...new Set([...periods.keys(), ...actuals.keys()])].sort().map((month): {
    month: string; payment: string; receipt: string; pf: string; draw: string; bridge: string;
    balance: string; state: MonthState; actuals: string[]; display: { payment: string; receipt: string; draw: string; balance: string }; exact: { payment: string; receipt: string; draw: string; balance: string };
  } => {
    const period = periods.get(month);
    const actual = actuals.get(month);
    const state: MonthState = actual && Object.values(actual.values).some(value => value.status === 'missing') ? 'missing' : '';
    return { month, payment: money(period?.payments), receipt: money(period?.receipts), pf: '미지원',
      draw: money(period?.debt_draw), bridge: '미지원', balance: money(period?.closing_cash), state,
      display: { payment: displayEok(period?.payments), receipt: displayEok(period?.receipts), draw: displayEok(period?.debt_draw), balance: displayEok(period?.closing_cash) },
      exact: { payment: exactWon(period?.payments), receipt: exactWon(period?.receipts), draw: exactWon(period?.debt_draw), balance: exactWon(period?.closing_cash) },
      actuals: Object.entries(actuals.get(month)?.values ?? {}).map(([label, value]) =>
        label + ' ' + (value.status === 'confirmed' ? money(value.value) : actualLabel(value.status, value.value))),
    };
  });
  return { forecast, months, recalculated: latest !== null,
    costs: forecast.map(row => ({ label: row.item, value: row.display.after, note: '최신 전망 · 억원', exact: row.exact.after })),
  };
}


/** A missing current result is reported only once its read has settled without error. */
export function currentResultMissing(detail: Pick<Detail, 'project' | 'status' | 'current' | 'pending'>, busy: boolean) {
  return !!detail.project && !detail.status && !detail.pending.includes('current') && !busy && !detail.current;
}

export type ManagementAction = { key: string; title: string; detail: string; tab: number; scheduleId?: string; riskId?: string };
export function managementActions(project: Project | null, recalculationNeeded: boolean): ManagementAction[] {
  if (!project) return [];
  const actions: ManagementAction[] = [];
  for (const milestone of Object.values(project.milestones)) {
    for (const id of milestone.predecessors) {
      const prerequisite = project.milestones[id];
      if (prerequisite && !prerequisite.actual_date && !prerequisite.forecast_date) {
        if (!actions.some(action => action.key === 'schedule:' + id)) actions.push({
          key: 'schedule:' + id, title: prerequisite.name + ' 일정 확인',
          detail: milestone.name + '의 선행조건이 미확정입니다', tab: 0, scheduleId: id,
        });
      }
    }
  }
  for (const risk of Object.values(project.risks)) {
    if (risk.status !== 'closed' && (!risk.owner || !risk.due_date)) actions.push({
      key: 'risk:' + risk.id, title: risk.cause, detail: '담당자·기한 지정', tab: 1, riskId: risk.id,
    });
  }
  if (recalculationNeeded) actions.push({ key: 'finance', title: '최신 전망 재계산', detail: '현재 판본의 계산 결과가 없습니다', tab: 2 });
  return actions;
}

export function managementOrigin(storage: Pick<Storage, 'getItem'>, proposalId: string | undefined) {
  const pipeline = readPipeline(storage);
  return { warning: pipeline.warning, proposal: pipeline.warning ? undefined : pipeline.value.cases.find(item => item.local_deal_id === proposalId) };
}
