import { scopedMetricLabels } from '../finance/FinanceResults';
import { createApiClient } from '../../api';
import { PfEvidenceSearch, PfAssumptionSummary } from '../finance/PfEvidenceSearch';
import { requestSchema } from '../../contracts';
import { accountLabel, calculationLabel } from './management-copy';
import { Fragment, useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { StateBlock } from '../../shared/ui/StateBlock';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { deltaTone, monthTag, type Assignment, type Tone } from './model';
import { saveAssignment, type Project } from './live';
import { financeInput, loadReferencedCalculation, requestCalculation, type ManagementCalculation } from './finance-api';
import { decisionData, decisionLabels, financeData, scheduleData, managementActions, managementOrigin, currentResultMissing, unknown, useManagementDetail } from './management-data';
import { managementAtlasReference } from '../../shared/design/management-model';
import { ManagementEditor, type EditorKind } from './ManagementEditors';
import { mayDiscardManagementDraft } from './useManagementDirty';
import { useEditorFocus } from './useEditorFocus';
import { RiskCreateForm } from './RiskCreateForm';
import { useManagementComparison, type ComparisonAmount } from './management-comparison';
import './project-management.css';

const tabs = ['일정·선행조건', '위험·조치', '경제성·자금'] as const;
type Selection = { tab: number; scheduleId: string | null; riskId: string | null; month: string | null };
const defaultSelection: Selection = { tab: 0, scheduleId: null, riskId: null, month: null };

function comparisonLabel(amount: ComparisonAmount) {
  if (amount.status === 'confirmed') return amount.value.toLocaleString('ko-KR');
  return ({ missing: '미입력', unsupported: '미지원', not_calculated: '미산정', stale: '재계산 필요', not_applicable: '해당 없음' })[amount.status];
}
function Badge({ tone, children }: { tone: Tone; children: string }) {
  return <span className={`pm-badge pm-badge--${tone}`}>{children}</span>;
}

function activityLabel(change: { entity: string; field: string }) {
  if (change.field === 'registration') return '사업 등록';
  const entity = change.entity.split(':', 1)[0];
  return ({
    baseline: '기준계획 수정', forecast: '전망 수정', milestone: '일정 저장',
    risk: '위험 및 대응 내용 저장', actual: '월별 실적 저장', calculation: '전망 다시 계산',
    pf: '대출 일정 수정', project: '사업 정보 수정',
  } as Record<string, string>)[entity] ?? '사업 정보 저장';
}

function ActivityValues({ value }: { value: unknown }) {
  if (!value || typeof value !== 'object') return <p>기록 없음</p>;
  const fields = [['name', '일정 이름'], ['forecast_date', '예상일'], ['actual_date', '완료일'],
    ['baseline_date', '기준일'], ['cause', '위험 내용'], ['owner', '담당자'],
    ['due_date', '대응 기한'], ['mitigation_action', '대응 방법'], ['resolution_evidence', '종료 근거']] as const;
  const record = value as Record<string, unknown>;
  const rows = fields.filter(([key]) => typeof record[key] === 'string' || typeof record[key] === 'number');
  return rows.length ? <dl>{rows.map(([key, label]) => <div key={key}>
    <dt>{label}</dt><dd>{String(record[key])}</dd>
  </div>)}</dl> : <p>이 항목은 사업 화면에서 확인해 주세요.</p>;
}

function managementStatus(status: string) {
  return ({ planned: '예정', in_progress: '진행 중', complete: '완료', completed: '완료',
    delayed: '지연', open: '대응 중', closed: '종료', blocked: '보류' } as Record<string, string>)[status]
    ?? (/[가-힣]/.test(status) ? status : '상태 확인 필요');
}

function activityDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '날짜 미확인' : date.toLocaleString('ko-KR', {
    dateStyle: 'medium', timeStyle: 'short',
  });
}


const pfEvidenceApi = createApiClient();

export function ProjectManagement() {
  const { page, managementProjectId, reloadManagement, setManagementNavigationGuard } = useWorkspace();
  const activeId = page === 'manage' ? managementProjectId : null;
  const [operations, setOperations] = useState<Record<string, { revision: number; pending?: 'save' | 'calculate'; message: string }>>({});
  const operation = activeId ? operations[activeId] : undefined;
  const detail = useManagementDetail(activeId, operation?.revision ?? 0);
  const [editor, setEditor] = useState<{ kind: EditorKind | 'risk-create'; project: Project; milestoneId?: string; riskId?: string } | null>(null);
  // Retain the original row while refresh is pending or the selected record was removed.
  const loaded = detail.project;
  const opened = editor?.project.id === activeId ? editor : null;
  const record = loaded && opened ? { ...loaded,
    milestones: opened.milestoneId && !loaded.milestones[opened.milestoneId] && opened.project.milestones[opened.milestoneId]
      ? { ...loaded.milestones, [opened.milestoneId]: opened.project.milestones[opened.milestoneId] } : loaded.milestones,
    risks: opened.riskId && !loaded.risks[opened.riskId] && opened.project.risks[opened.riskId]
      ? { ...loaded.risks, [opened.riskId]: opened.project.risks[opened.riskId] } : loaded.risks,
  } : loaded ?? opened?.project ?? null;
  const mb1 = useManagementComparison(loaded, operation?.revision ?? 0);
  const comparisonRows = mb1?.comparison?.rows;
  const activeEditor = editor?.project.id === activeId ? editor : null;
  const atlasId = record && managementAtlasReference(record, record.id) ? record.id : null;
  const project = { baselineVersion: record ? '기준계획 ' + record.baseline_version + '차' : unknown,
    startDate: record?.registration.management_start_date ?? unknown,
    owner: record?.registration.owner ?? unknown, originProposal: record?.registration.proposal_id ?? unknown };
  const [selections, setSelections] = useState<Record<string, Selection>>({});
  const { tab, scheduleId: selectedSchedule, riskId: selectedRisk, month: selectedMonth } =
    (activeId && selections[activeId]) || defaultSelection;
  const dirty = useRef(false);
  const busyGuard = useRef(false);
  function setDirty(value: boolean) { dirty.current = value; }
  function discardDraft() {
    if (!mayDiscardManagementDraft(dirty.current, busyGuard.current || writing.current.size > 0,
      () => window.confirm('저장하지 않은 변경사항을 폐기하시겠습니까?'))) return false;
    dirty.current = false;
    return true;
  }
  useEffect(() => {
    setManagementNavigationGuard(() => discardDraft());
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (dirty.current || busyGuard.current) { event.preventDefault(); event.returnValue = ''; }
    };
    window.addEventListener('beforeunload', beforeUnload);
    return () => { setManagementNavigationGuard(null); window.removeEventListener('beforeunload', beforeUnload); };
  }, []);
  function select(change: Partial<Selection>) {
    const current = (activeId && selections[activeId]) || defaultSelection;
    const effective = { ...current, scheduleId: current.scheduleId ?? Object.keys(record?.milestones ?? {})[0] ?? null, riskId: current.riskId ?? Object.keys(record?.risks ?? {})[0] ?? null };
    if (Object.entries(change).every(([key, value]) => effective[key as keyof Selection] === value)) return true;
    if (!discardDraft()) return false;
    setEditor(null); setAssignment(null);
    if (activeId) setSelections(all => ({ ...all, [activeId]: { ...(all[activeId] ?? defaultSelection), ...change } }));
    return true;
  }
  const setTab = (tab: number) => select({ tab });
  const setSelectedSchedule = (scheduleId: string | null) => select({ scheduleId });
  const [assignment, setAssignment] = useState<{ projectId: string; riskId: string; value: Assignment } | null>(null);
  const saving = operation?.pending === 'save';
  const calculating = operation?.pending === 'calculate';
  busyGuard.current = saving || calculating;
  const message = operation?.message;
  const [panel, setPanel] = useState<{ kind: 'evidence'; key: string } | { kind: 'decision' } | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const riskReturn = useRef<{ projectId: string; riskId: string; target: string } | null>(null);
  const riskDetail = useRef<HTMLDivElement>(null);
  const writing = useRef(new Set<string>());
  const editorFocus = useEditorFocus(activeId, !!record, !!editor, saving || calculating);
  function openEditor(next: NonNullable<typeof editor>, target: HTMLButtonElement) {
    if (!discardDraft()) return;
    setAssignment(null);
    editorFocus.remember(target.id, next.project.id);
    setEditor(next);
  }
  function closeEditor(expected = editor, force = false) {
    if (!force && !discardDraft()) return;
    dirty.current = false;
    if (expected) editorFocus.restore(expected.project.id);
    setEditor(current => current === expected ? null : current);
  }
  const previousProject = useRef<string | null>(null);
  const returnContext = useRef<{ id: string; opener: HTMLElement; x: number; y: number } | null>(null);
  useEffect(() => {
    if (!activeId || previousProject.current === activeId) return;
    previousProject.current = activeId;
    returnContext.current = null;
    riskReturn.current = null;
    setPanel(null); setEditor(null);
  }, [activeId]);
  useEffect(() => {
    const returning = returnContext.current;
    if (!returning || activeId !== returning.id || record?.id !== returning.id) return;
    returnContext.current = null;
    // 불러오는 동안 상태 블록으로 바뀌었다 돌아오면 원래 링크가 새로 그려지므로 같은 링크를 다시 찾는다
    const target = returning.opener.isConnected ? returning.opener
      : document.querySelector<HTMLElement>(`[data-workspace-page="manage"] [data-return-anchor="${returning.opener.dataset.returnAnchor ?? ''}"]`);
    target?.focus({ preventScroll: true });
    window.scrollTo(returning.x, returning.y);
  }, [activeId, record?.id]);

  function rememberReturn(event: React.MouseEvent<HTMLAnchorElement>) {
    if (!activeId || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    returnContext.current = { id: activeId, opener: event.currentTarget, x: window.scrollX, y: window.scrollY };
  }
  const proposalId = record?.registration.proposal_id;
  const origin = managementOrigin({ getItem: key => window.sessionStorage.getItem(key) }, proposalId);
  const originalProposal = origin.proposal;
  const registeredName = record && (originalProposal?.display_name
    ?? (typeof record.registration.site.name === 'string' && record.registration.site.name.trim()
      ? record.registration.site.name : null));
  const proposalHref = originalProposal ? `#/home/proposal/${originalProposal.local_deal_id}` : undefined;

  const maturity = mb1?.pf?.bridge_maturity ?? null;
  const { axis, yearGroups, schedule, maturityPosition } = scheduleData(record, maturity);
  const row = schedule.find(item => item.id === selectedSchedule) ?? schedule[0];
  const linked = schedule.flatMap((item, index) => row?.relations.includes(item.id) ? [index] : []);
  const riskRows = Object.values(record?.risks ?? {}).map(risk => ({
    ...risk, title: risk.cause, due: risk.due_date, fund: risk.finance_ref ? calculationLabel(record?.calculations?.[risk.finance_ref]) : '연결된 계산 없음',
    source: risk.id, schedule: schedule.findIndex(item => item.id === risk.milestone_id),
    needsAssignment: !risk.owner || !risk.due_date, tone: (risk.owner ? 'neutral' : 'sand') as Tone,
    evidence: risk.resolution_evidence ? risk.id : null,
  }));
  const risk = riskRows.find(item => item.id === selectedRisk) ?? riskRows[0];
  const referenceId = riskReturn.current?.projectId === activeId && tab === 2
    ? riskRows.find(item => item.id === riskReturn.current?.riskId)?.finance_ref : null;
  const [reference, setReference] = useState<{ projectId: string; id: string; value: ManagementCalculation | null }>();
  useEffect(() => {
    if (!activeId || !referenceId) return;
    const controller = new AbortController();
    const publish = (value: ManagementCalculation | null) => {
      if (!controller.signal.aborted) setReference({ projectId: activeId, id: referenceId, value });
    };
    void loadReferencedCalculation(activeId, referenceId, controller.signal).then(publish, () => publish(null));
    return () => controller.abort();
  }, [activeId, referenceId]);
  const linkedCalculation = reference?.projectId === activeId && reference?.id === referenceId ? reference : undefined;
  const riskOwners = [...new Set(['', record?.registration.owner, ...riskRows.map(item => item.owner),
    ...Object.values(record?.milestones ?? {}).map(item => item.owner)]
    .filter((owner): owner is string => typeof owner === 'string'))];
  const form = assignment && assignment.projectId === record?.id && assignment.riskId === risk?.id
    ? assignment.value : { owner: risk?.owner ?? '', due: risk?.due ?? '' };
  function setForm(value: Assignment) {
    if (record && risk) {
      setDirty(value.owner !== (risk.owner ?? '') || value.due !== (risk.due ?? ''));
      setAssignment({ projectId: record.id, riskId: risk.id, value });
    }
  }
  const unassigned = riskRows.filter(risk => risk.needsAssignment).length;
  const { months, forecast, costs, recalculated } = financeData(saving || calculating ? { ...detail, current: null } : detail);
  // Parts publish independently (#244); an unresolved current result is not yet a missing one.
  const currentPending = detail.pending.includes('current');
  const partialStatus = detail.status || (mb1?.failed.length ? '일부 기록 조회 실패' : '');
  const month = months.find(item => item.month === selectedMonth) ?? months[0];
  const scheduleMonth = row && record?.milestones[row.id]?.forecast_date?.slice(0, 7);
  const linkedScheduleMonth = months.findIndex(item => item.month === scheduleMonth);
  const counts = [String(schedule.filter(item => item.changed).length || ''),
    String(unassigned || ''), record && !recalculated && !currentPending ? '1' : ''];
  const decisionAtRegistration = mb1?.decision?.status === 'captured' ? {
    date: mb1.decision.snapshot.registered_at,
    title: decisionLabels[mb1.decision.snapshot.decision] ?? unknown,
    rows: [
      ['판단 메모', mb1.decision.snapshot.note], ['기준판본', 'v1'],
      ['개발안', mb1.decision.snapshot.plan_ref], ['금융 시나리오', mb1.decision.snapshot.scenario_ref],
      ['입력 해시', mb1.decision.snapshot.input_hash],
    ],
  } : mb1?.decision?.status === 'unsupported' ? {
    date: unknown, title: '등록 당시 판단 미지원', rows: [['사유', '서버에 저장된 판단 스냅샷이 없습니다']],
  } : decisionData(record);
  const selectedChange = panel?.kind === 'evidence' ? detail.history.find(change => change.id === panel.key) : undefined;
  const changes = detail.history;
  const registrationDate = mb1?.decision?.status === 'captured' ? mb1.decision.snapshot.registered_at
    : changes.find(change => change.entity === 'project' && change.field === 'registration')?.timestamp;
  const evidence = panel?.kind === 'evidence' ? (() => {
    if (panel.key.startsWith('month:')) {
      const key = panel.key.slice('month:'.length);
      const monthly = months.find(item => item.month === key);
      const actual = record?.actuals[key];
      const activeCalculation = recalculated ? detail.current : null;
      const binding = activeCalculation?.result.binding;
      return {
        title: key + ' 입력·근거',
        source: actual ? '사업관리 확인 실적' : '전망 가정 계산',
        date: key,
        version: record ? `기준계획 v${record.baseline_version} · 전망 ${record.forecast_version}차` : unknown,
        reason: monthly?.actuals.join(' · ') || '확인 실적 미입력',
        record: activeCalculation?.id ?? unknown,
        links: binding ? `${binding.model_version} · ${binding.input_hash}` : unknown,
      };
    }
    const change = changes.find(item => item.id === panel.key);
    const milestone = schedule.find(item => item.id === panel.key);
    const risk = riskRows.find(item => item.id === panel.key);
    return {
      title: (change ? activityLabel(change) : null) ?? milestone?.name ?? risk?.title ?? '등록 근거',
      source: milestone?.basis ?? (risk ? '위험 대응 내용' : undefined) ?? unknown,
      date: change?.timestamp ?? milestone?.actual ?? unknown,
      version: change ? (change.forecast_version?.toString() ?? unknown) : record ? String(record.forecast_version) : unknown,
      reason: change?.reason ?? risk?.resolution_evidence ?? unknown,
      record: change?.id ?? milestone?.id ?? risk?.id ?? unknown,
      links: change?.impacts?.map(item => {
        if (item.type === 'milestone') return '일정 ' + (record?.milestones[item.id]?.name ?? item.id);
        if (item.type === 'risk') return '위험 ' + (record?.risks[item.id]?.cause ?? item.id);
        return (item.type === 'finance' ? '재무 계산 ' : item.type + ' ') + item.id;
      }).join(' · ') || milestone?.links || risk?.milestone_id || unknown,
    };
  })() : null;

  function openPanel(next: NonNullable<typeof panel>, from: EventTarget | null) {
    opener.current = from as HTMLElement | null;
    setPanel(next);
  }
  function closePanel() {
    setPanel(null);
    requestAnimationFrame(() => opener.current?.focus());
  }
  function closeRiskCreate() {
    if (!discardDraft()) return;
    setEditor(current => current?.kind === 'risk-create' ? null : current);
    requestAnimationFrame(() => document.getElementById('pm-risk-create')?.focus());
  }
  function onTabKey(event: KeyboardEvent) {
    const next = { ArrowRight: (tab + 1) % 3, ArrowLeft: (tab + 2) % 3, Home: 0, End: 2 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    if (setTab(next)) tabRefs.current[next]?.focus();
  }
  async function assign() {
    if (!record || !risk || !riskOwners.includes(form.owner) || !form.owner || !form.due) return;
    await performWrite(record.id, 'save', async () => {
      await saveAssignment(record, risk.id, form.owner, form.due);
      setDirty(false);
      setAssignment(value => value?.projectId === record.id && value.riskId === risk.id ? null : value);
      reloadManagement();
      return '서버 저장 응답 확인 · 실제 기록을 다시 조회합니다';
    });
  }
  async function recalculate() {
    if (!record || !financeInput(record)) return;
    await performWrite(record.id, 'calculate', async () => {
      const reply = await requestCalculation(record);
      return reply.result.status === 'calculated' ? '계산 응답 확인 · 현재 판본을 다시 조회합니다' : '필수 입력 부족 · 미산정';
    });
  }
  async function performWrite(id: string, pending: 'save' | 'calculate', write: () => Promise<string>) {
    if (writing.current.has(id)) return;
    writing.current.add(id);
    setOperations(value => ({ ...value, [id]: { revision: value[id]?.revision ?? 0, pending, message: '' } }));
    let outcome = pending === 'save' ? '저장 결과 미확인 · 현재 기록을 다시 조회합니다' : '계산 결과 미확인 · 현재 기록을 다시 조회합니다';
    try {
      outcome = await write();
    } catch (error) {
      if (error instanceof Error && error.message === 'management_conflict') {
        outcome = '다른 변경으로 전망 판본이 바뀌었습니다 · 현재 기록을 다시 조회합니다';
      } else if (error instanceof Error && error.message === 'management_unconfigured') {
        outcome = '관리 서비스를 사용할 수 없습니다 (503) · 잠시 후 다시 시도하세요';
      } else if (error instanceof Error && pending === 'save') {
        outcome = '저장 실패 · ' + error.message;
      }
    } finally {
      setOperations(value => ({ ...value, [id]: { revision: (value[id]?.revision ?? 0) + 1, message: outcome } }));
      writing.current.delete(id);
    }
  }

  const nextActions = managementActions(loaded, currentResultMissing(detail, saving || calculating) && !!loaded && !!financeInput(loaded));

  // 관리 사업이 없거나 아직 못 불러온 상태는 빈 표·간트 대신 이유와 다음 행동을 보여준다
  const viewState = !activeId ? 'empty' : record ? null
    : detail.status === '사업관리 자료 조회 중' ? 'loading'
    : detail.status === '사업관리 저장소 미설정' ? 'unsupported' : 'error';
  // Keep the active management draft mounted while the post-write project refresh is pending or fails.
  if (viewState && !activeEditor) return <div data-workspace-page="manage" hidden={page !== 'manage'} className="pm">
    <header className="pm-header"><div className="pm-title"><h1 tabIndex={-1}>정비 사업 관리</h1></div></header>
    {viewState === 'empty' && <StateBlock tone="empty" title="관리 중인 사업이 없습니다"
      action={<a className="peak-button" href="#/decision">판단 보고서로 이동</a>}>
      <p>판단 보고서에서 관리 사업으로 등록하면 이곳에서 일정·위험·자금을 관리합니다</p></StateBlock>}
    {viewState === 'loading' && <StateBlock tone="loading" title="관리 사업 자료를 불러오는 중입니다"><p>일정·위험·자금 기록을 조회하고 있습니다</p></StateBlock>}
    {viewState === 'unsupported' && <StateBlock tone="unsupported" title="사업관리 기능을 아직 쓸 수 없습니다">
      <p>관리 사업을 저장할 곳이 연결되지 않았습니다 · 후보 탐색부터 판단 보고서까지는 그대로 쓸 수 있습니다</p></StateBlock>}
    {viewState === 'error' && activeId && <StateBlock tone="error" title="관리 사업을 불러오지 못했습니다"
      action={<button type="button" className="peak-button" onClick={() => setOperations(value => ({ ...value, [activeId]: { revision: (value[activeId]?.revision ?? 0) + 1, message: '' } }))}>다시 조회</button>}>
      <p>{detail.status || '응답 상태를 확인하세요'} · 입력한 기록은 지워지지 않았습니다</p></StateBlock>}
  </div>;

  const editorNode = activeEditor && activeEditor.kind !== 'risk-create' ? <ManagementEditor
          key={activeEditor.project.id + ':' + activeEditor.kind + ':' + (activeEditor.milestoneId ?? activeEditor.riskId ?? '')}
          kind={activeEditor.kind} project={record ?? activeEditor.project} milestoneId={activeEditor.milestoneId} month={month?.month}
          openedVersion={activeEditor.kind === 'baseline' ? activeEditor.project.baseline_version : activeEditor.project.forecast_version}
          comparison={mb1?.comparison} pfDates={mb1?.pf ?? undefined} riskId={activeEditor.riskId}
          saving={saving || calculating || !loaded} onDirty={setDirty} onCancel={() => closeEditor()}
          onSave={write => void performWrite(activeEditor.project.id, 'save', async () => {
            const result = await write();
            closeEditor(activeEditor, true);
            return result;
          })}
        /> : null;
  const riskCreateNode = activeEditor?.kind === 'risk-create' ? <RiskCreateForm
          key={activeEditor.project.id}
          project={activeEditor.project} changes={changes} busy={saving || calculating || !loaded}
          onDirty={setDirty} onCancel={closeRiskCreate}
          onSave={write => void performWrite(activeEditor.project.id, 'save', write)}
          onCreated={id => {
            setDirty(false);
            setEditor(current => current === activeEditor ? null : current);
            setSelections(all => ({ ...all, [activeEditor.project.id]: { ...(all[activeEditor.project.id] ?? defaultSelection), riskId: id, tab: 1 } }));
            requestAnimationFrame(() => document.getElementById('pm-risk-create')?.focus());
          }}
        /> : null;
  const editorAt = (place: 'schedule-row' | 'schedule-new' | 'pf' | 'risk' | 'fund', id?: string) => {
    if (!activeEditor || !editorNode) return null;
    const k = activeEditor.kind;
    const here = place === 'schedule-row' ? (k === 'milestone' || k === 'baseline') && !!activeEditor.milestoneId && activeEditor.milestoneId === id
      : place === 'schedule-new' ? k === 'milestone' && !activeEditor.milestoneId
      : place === 'pf' ? k === 'pf'
      : place === 'risk' ? k === 'risk' && activeEditor.riskId === id
      : k === 'actual' || k === 'forecast' || (k === 'baseline' && !activeEditor.milestoneId);
    return here ? editorNode : null;
  };
  return <div data-workspace-page="manage" hidden={page !== 'manage'} className="pm" onKeyDown={event => {
    if (event.key !== 'Escape' || event.defaultPrevented) return;
    if (panel) { event.preventDefault(); closePanel(); }
    else if (activeEditor && !saving && !calculating) {
      event.preventDefault();
      if (activeEditor.kind === 'risk-create') closeRiskCreate();
      else closeEditor();
    }
  }}>
    <header className="pm-header">
      <div className="pm-title">
        <h1 tabIndex={-1}>{registeredName ?? '정비 사업 관리'}</h1>
        <div className="pm-badges">
          <Badge tone="brown">{`${project.baselineVersion} · 등록일 ${registrationDate?.slice(0, 10) ?? unknown}`}</Badge>
          <Badge tone="neutral">{record ? `전망 ${record.forecast_version}차` : '전망 판본 미확인'}</Badge>
          <Badge tone="neutral">{`관리 시작 ${project.startDate}`}</Badge>
          <Badge tone="neutral">{`책임 · ${project.owner}`}</Badge>

        </div>
      </div>
      <div className="actions">
        <a className="peak-button" data-return-anchor="atlas" href={atlasId ? `#/atlas/management/${atlasId}` : undefined} aria-disabled={!atlasId} onClick={atlasId ? rememberReturn : undefined} title="등록 당시 사업지·원천 판본 확인 시 열기">사업지 지도 열기</a>
        <a className="peak-button" data-return-anchor="origin-proposal" href={proposalHref} aria-disabled={!proposalHref} onClick={proposalHref ? rememberReturn : undefined}>원래 제안 열기</a>
        <Button disabled={!record} onClick={event => openPanel({ kind: 'decision' }, event.currentTarget)}>등록 당시 근거 보기</Button>
        <small>{!proposalHref ? (origin.warning ? '제안 저장소에 접근할 수 없습니다. 등록 당시 근거를 확인하세요.' : '이 탭에 원래 제안이 없습니다. 등록 당시 근거를 확인하세요.') : '등록 당시 근거는 읽기 전용으로 확인할 수 있습니다'}</small>
      </div>
    </header>

    <div role="tablist" aria-label="관리 영역" className="pm-tabs" onKeyDown={onTabKey}>
      {tabs.map((label, index) => <button key={label} ref={element => { tabRefs.current[index] = element; }} role="tab" id={`pm-tab-${index}`} aria-controls={`pm-panel-${index}`}
        aria-selected={tab === index} tabIndex={tab === index ? 0 : -1} onClick={() => setTab(index)}>{label}{counts[index] && <span className="pm-count">{counts[index]}</span>}</button>)}
    </div>

    <div className="pm-layout">
      <div className="pm-main">
        {tab !== 1 && activeId && riskReturn.current?.projectId === activeId && <Button onClick={() => {
          const target = riskReturn.current;
          if (!target) return;
          riskReturn.current = null;
          select({ tab: 1, riskId: target.riskId });
          requestAnimationFrame(() => riskDetail.current?.querySelector<HTMLElement>(target.target)?.focus());
        }}>위험 상세로 돌아가기</Button>}
        {tab === 0 && <section role="tabpanel" id="pm-panel-0" aria-labelledby="pm-tab-0" className="pm-section">
          {record && <div className="pm-edit-actions">
            <Button id="pm-milestone-create" disabled={saving || calculating} onClick={event => openEditor({ kind: 'milestone', project: record }, event.currentTarget)}>일정 등록</Button>
            {row && <>
              <Button id="pm-milestone-edit" disabled={saving || calculating} onClick={event => openEditor({ kind: 'milestone', project: record, milestoneId: row.id }, event.currentTarget)}>선택 일정 수정</Button>
              <Button id="pm-milestone-baseline" disabled={saving || calculating} onClick={event => openEditor({ kind: 'baseline', project: record, milestoneId: row.id }, event.currentTarget)}>기준일 개정</Button>
            </>}
          </div>}
          {(mb1?.pf || activeEditor?.kind === 'pf') && <div className="pm-panel">
            <p>브릿지 만기 {mb1?.pf?.bridge_maturity ?? '미확정'} · 본PF 예상 인출 {mb1?.pf?.first_pf_expected_draw ?? '미확정'}</p>
            {mb1?.pf && <p>{({ undetermined: '일정 미확정', condition_not_met: '만기 초과 조건 미충족', review_required: 'PF 일정 검토 필요' })[mb1.pf.status]}</p>}
            {record && <Button id="pm-pf-edit" disabled={saving || calculating} onClick={event => openEditor({ kind: 'pf', project: record }, event.currentTarget)}>PF 일정 수정</Button>}
            {editorAt('pf')}
            {mb1?.pf?.risk_id && riskRows.some(item => item.id === mb1.pf?.risk_id) && <Button onClick={() => {
              select({ riskId: mb1.pf?.risk_id ?? null, tab: 1 });
            }}>관련 위험 열기</Button>}
          </div>}
          {record && <details><summary>기준계획과 최신 전망의 PF 참조</summary>
            {(() => { const parsed = requestSchema.safeParse((detail.baseline?.result as any)?.input_snapshot); const forecastInput = financeInput(record);
              return <><h4>기준계획</h4>{parsed.success ? <PfAssumptionSummary request={parsed.data} /> : <p>기준 계산 입력 미확인</p>}
                <h4>최신 전망 입력</h4>{forecastInput ? <PfAssumptionSummary request={forecastInput} /> : <p>전망 입력 미확인</p>}
                <p>각 항목은 해당 판본의 입력이며 실제 지급·대출 실적이 아닙니다.</p></>;
            })()}
          </details>}
          {record && <PfEvidenceSearch key={record.id} api={pfEvidenceApi} readOnly disabled={false}
            siteId={typeof record.registration.site.catalog_id === 'string' ? record.registration.site.catalog_id :
              typeof record.registration.site.site_id === 'string' ? record.registration.site.site_id :
              typeof record.registration.site.id === 'string' ? record.registration.site.id : undefined} />}
          <div className="pm-section-head">
            <div><h2>일정·선행조건</h2><p className="muted">일정을 누르면 연결된 일정이 함께 표시됩니다</p></div>
            <ul className="pm-legend" aria-label="범례">
              <li><i className="pm-l-baseline" />기준일</li><li><i className="pm-l-forecast" />현재 예상</li><li><i className="pm-l-changed" />변경됨</li>
              <li><i className="pm-l-unconfirmed" />미확정</li><li><i className="pm-l-milestone" />만기</li>
            </ul>
          </div>
          <div className="pm-surface pm-gantt-scroll">
            <div className="pm-gantt">
              <div className="pm-gantt-head"><span />
                <div>
                  <div className="pm-years" style={{ gridTemplateColumns: axis.length ? `${axis.filter(month => month.year === yearGroups[0]).length}fr ${axis.filter(month => month.year !== yearGroups[0]).length}fr` : undefined }}><span>{yearGroups[0]}</span><span>{yearGroups.slice(1).join(' · ')}</span></div>
                  <div className="pm-months" style={{ gridTemplateColumns: axis.length ? `repeat(${axis.length},minmax(0,1fr))` : undefined }}>{axis.map(m => <span key={m.index}>{m.label}</span>)}</div>
                </div>
              </div>
              {maturity && maturityPosition && <div className="pm-gantt-head">
                <span className="pm-gantt-name">브릿지 만기 {maturity}</span>
                <span className="pm-gantt-track" aria-hidden="true">
                  <i className="pm-bar-milestone" style={{ left: maturityPosition.left }} />
                </span>
              </div>}
              {schedule.map((item, index) => {
                const g = item.geometry;
                const selected = item.id === row?.id;
                return <button key={item.id} className={`pm-gantt-row${selected ? ' is-selected' : linked.includes(index) ? ' is-linked' : ''}`} aria-pressed={selected} onClick={() => setSelectedSchedule(item.id)}>
                  <span className="pm-gantt-name"><strong>{item.name}</strong>{linked.includes(index) && <Badge tone="sand">영향</Badge>}</span>
                  <span className="pm-gantt-track" aria-hidden="true">
                    {g.baseline && <i className="pm-bar-baseline" style={g.baseline} />}
                    {g.forecast && <i className={`pm-bar-forecast${item.changed ? ' is-changed' : ''}`} style={g.forecast} />}
                    {g.unconfirmed && <i className="pm-bar-unconfirmed" style={g.unconfirmed} />}
                    {g.today && <i className="pm-today" style={{ left: g.today }} />}
                  </span>
                  <span className="peak-sr-only">{`기준 ${item.baseline} · 현재 예상 ${item.forecast} · ${managementStatus(item.status)}`}</span>
                </button>;
              })}
            </div>
          </div>
          <div className="pm-surface pm-table-scroll">
            <table className="pm-table pm-sched">
              <caption className="peak-sr-only">일정 목록</caption><colgroup><col style={{ width: '19.7%' }} /><col style={{ width: '15.5%' }} /><col style={{ width: '14.1%' }} /><col style={{ width: '14.1%' }} /><col style={{ width: '9.9%' }} /><col style={{ width: '12.7%' }} /><col style={{ width: '14%' }} /></colgroup>
              <thead><tr><th scope="col">일정</th><th scope="col">연결 근거</th><th scope="col">기준일</th><th scope="col">현재 예상일</th><th scope="col">실제일</th><th scope="col">담당</th><th scope="col">상태</th></tr></thead>
              <tbody>{editorAt('schedule-new') && <tr className="pm-inline-row is-new"><td colSpan={7}>{editorAt('schedule-new')}</td></tr>}
                {schedule.map((item, index) => <Fragment key={item.id}><tr className={item.id === row?.id ? 'is-selected' : linked.includes(index) ? 'is-linked' : ''} onClick={() => setSelectedSchedule(item.id)}>
                <th scope="row">{item.name}</th><td className="muted">{item.basis}</td><td>{item.baseline}</td><td>{item.forecast}</td>
                <td>{item.actual ?? '—'}</td><td>{item.owner}</td><td><Badge tone={item.changed ? 'brown' : 'neutral'}>{managementStatus(item.status)}</Badge></td></tr>
                {editorAt('schedule-row', item.id) && <tr className="pm-inline-row"><td colSpan={7}>{editorAt('schedule-row', item.id)}</td></tr>}</Fragment>)}</tbody>
            </table>
          </div>
          {row && <div className="pm-panel pm-detail-grid">
            <div><small>선택한 일정</small><strong className="pm-detail-title">{row.name}</strong><span><Badge tone={row.changed ? 'brown' : 'neutral'}>{managementStatus(row.status)}</Badge></span></div>
            {linkedScheduleMonth >= 0 && <Button onClick={() => select({ month: months[linkedScheduleMonth].month, tab: 2 })}>
              {scheduleMonth} 자금 행 열기
            </Button>}
            <div><small>선행조건</small><span>{row.precondition ?? '없음'}</span></div>
            <div><small>연결된 일정·자금</small><span>{row.links ?? '연결 일정 없음'}</span></div>
            <div><small>{`담당 · ${row.owner}`}</small>{row.evidence && <Button onClick={event => openPanel({ kind: 'evidence', key: row.id }, event.currentTarget)}>근거 보기</Button>}</div>
          </div>}
        </section>}

        {tab === 1 && <section role="tabpanel" id="pm-panel-1" aria-labelledby="pm-tab-1" className="pm-section">
          <div className="pm-section-head"><h2>위험·조치</h2><Button id="pm-risk-create"
            disabled={!record || saving || calculating || !!activeEditor}
            onClick={() => { if (record) setEditor({ kind: 'risk-create', project: record }); }}>위험 직접 등록</Button></div>
          {riskCreateNode && <div className="pm-inline-block is-new">{riskCreateNode}</div>}
          <ul className="pm-surface pm-risk-list">{riskRows.map(item => <li key={item.id}>
            <button aria-pressed={item.id === risk?.id} onClick={() => select({ riskId: item.id })}>
              <span className="pm-risk-top"><strong>{item.title}</strong><Badge tone={item.tone}>{managementStatus(item.status)}</Badge></span>
              <span className="muted">{`담당자 ${item.owner ?? '미지정'} · 기한 ${item.due ?? '미지정'}`}</span>
            </button></li>)}</ul>
          {risk && <div ref={riskDetail} className="pm-surface pm-risk-detail">
            <div><h3>{risk.title}</h3><Badge tone={risk.tone}>{managementStatus(risk.status)}</Badge></div>
            <dl>
              <dt>관련 일정</dt><dd>{risk.schedule >= 0 ? schedule[risk.schedule].name : '연결 일정 없음'}</dd><dt>관련 사업수지 계산</dt><dd>{risk.fund}</dd><dt>영향</dt><dd>{risk.impact}</dd>
              <dt>담당 · 기한</dt><dd>{`${risk.owner ?? '미지정'} · ${risk.due ?? '미지정'}`}</dd>
            </dl>
            {risk.needsAssignment && <form className="pm-panel pm-assign" onSubmit={event => { event.preventDefault(); void assign(); }}>
              <label>담당자<select disabled={!!activeEditor || saving || calculating} value={form.owner} onChange={event => setForm({ ...form, owner: event.target.value })}>{riskOwners.map(owner => <option key={owner}>{owner}</option>)}</select></label>
              <label>대응 기한<input type="date" disabled={!!activeEditor || saving || calculating} value={form.due} onChange={event => setForm({ ...form, due: event.target.value })} /></label>
              <Button kind="primary" type="submit" disabled={!!activeEditor || !form.owner || !form.due || calculating} loading={saving} loadingLabel="지정 중…">담당·기한 지정</Button>
            </form>}
            <div className="actions">
              {record && <Button id="pm-risk-edit" disabled={saving || calculating} onClick={event => openEditor({ kind: 'risk', project: record, riskId: risk.id }, event.currentTarget)}>위험 조치 수정</Button>}
              <Button id="pm-risk-origin" disabled={risk.schedule < 0} onClick={() => {
                if (activeId) riskReturn.current = { projectId: activeId, riskId: risk.id, target: '#pm-risk-origin' };
                select({ scheduleId: risk.milestone_id, tab: 0 });
              }}>원인 일정 열기</Button>
              <Button id="pm-risk-finance" onClick={() => {
                if (activeId) riskReturn.current = { projectId: activeId, riskId: risk.id, target: '#pm-risk-finance' };
                const linkedDate = risk.id === mb1?.pf?.risk_id ? mb1?.pf?.first_pf_expected_draw
                  : risk.milestone_id ? record?.milestones[risk.milestone_id]?.forecast_date : null;
                if (linkedDate) {
                  const linkedMonth = months.findIndex(item => item.month === linkedDate.slice(0, 7));
                  if (linkedMonth >= 0) select({ month: months[linkedMonth].month });
                }
                setTab(2);
              }}>최신 경제성 보기</Button>
              {risk.evidence && <Button onClick={event => openPanel({ kind: 'evidence', key: risk.id }, event.currentTarget)}>근거 보기</Button>}
              {changes.some(change => change.entity === 'risk:' + risk.id) && <Button onClick={event => {
                const change = [...changes].reverse().find(item => item.entity === 'risk:' + risk.id);
                if (change) openPanel({ kind: 'evidence', key: change.id }, event.currentTarget);
              }}>위험 변경 이력 열기</Button>}
            </div>
            {editorAt('risk', risk.id) && <div className="pm-inline-block">{editorAt('risk', risk.id)}</div>}
          </div>}
        </section>}

        {tab === 2 && <section role="tabpanel" id="pm-panel-2" aria-labelledby="pm-tab-2" className="pm-section">
          {referenceId && <section className="pm-panel" aria-label="위험에 연결된 재무 계산">
            <h3>위험에 연결된 재무 계산</h3>
            <p>{referenceId}</p>
            <p>{!linkedCalculation ? '조회 중' : !linkedCalculation.value ? '연결된 계산 조회 실패'
              : linkedCalculation.value.result.status === 'calculated'
                ? `금융 후 부분 수지 ${linkedCalculation.value.result.economics.scoped_margin_after_finance.toLocaleString('ko-KR')}`
                : '연결된 계산 미산정'}</p>
          </section>}
          {record && <div className="pm-edit-actions">
            <Button id="pm-actual-edit" disabled={saving || calculating} onClick={event => openEditor({ kind: 'actual', project: record }, event.currentTarget)}>월별 실적 입력</Button>
            <Button id="pm-plan-baseline" disabled={saving || calculating} onClick={event => openEditor({ kind: 'baseline', project: record }, event.currentTarget)}>기준계획 개정</Button>
            <Button id="pm-forecast-edit" disabled={saving || calculating} onClick={event => openEditor({ kind: 'forecast', project: record }, event.currentTarget)}>전망 수정</Button>
          </div>}
          {editorAt('fund') && <div className="pm-inline-block">{editorAt('fund')}</div>}
          {mb1?.comparison && !saving && !calculating && <div className="pm-surface pm-table-scroll">
            <table className="pm-table">
              <caption>월·계정별 재무 비교 (원)</caption>
              <thead><tr>{['월', '계정', '기준계획', '실적', '전망', '실적 차이', '전망 차이'].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
              <tbody>{mb1.comparison.rows.map(item => <tr key={JSON.stringify([item.month, item.account])}>
                <td>{item.month}</td><th scope="row">{accountLabel(item.account)}</th>
                {[item.baseline, item.actual, item.forecast, item.delta.actual_minus_baseline, item.delta.forecast_minus_baseline].map((value, index) =>
                  <td key={index} title={value.reason ?? undefined}>{comparisonLabel(value)}</td>)}
              </tr>)}</tbody>
            </table>
            {!mb1.comparison.rows.length && <p>월별 재무 자료 없음</p>}
          </div>}
          {comparisonRows && !saving && !calculating && ([
            ['baseline', '기준계획'], ['actual', '확인 실적'], ['forecast', '최신 전망'],
          ] as const).map(([field, label]) => <details key={field} className="pm-panel">
            <summary>{label} 월·계정별 원장</summary>
            <div className="pm-table-scroll"><table className="pm-table">
              <caption>{label} 월·계정별 금액 (원)</caption>
              <thead><tr><th scope="col">월</th><th scope="col">계정</th><th scope="col">금액</th><th scope="col">상태 사유</th></tr></thead>
              <tbody>{comparisonRows.map(item => <tr key={JSON.stringify([item.month, item.account])}>
                <td>{item.month}</td><th scope="row">{accountLabel(item.account)}</th>
                <td>{comparisonLabel(item[field])}</td><td>{item[field].reason ?? '—'}</td>
              </tr>)}</tbody>
            </table></div>
            {!comparisonRows.length && <p>월별 재무 자료 없음</p>}
          </details>)}
          {mb1?.comparison && !saving && !calculating && (() => {
            const { baseline, current, actuals_integration, unsupported } = mb1.comparison.finance;
            return <details className="pm-surface pm-table-scroll"><summary>관리 금융 지표 상세</summary>
              <table className="pm-table">
                <caption>관리 금융 지표 상세 (원)</caption>
                <thead><tr><th scope="col">지표</th><th scope="col">기준계획</th><th scope="col">최신 전망</th></tr></thead>
                <tbody>
                  <tr><th scope="row">최초 부족월</th>{[baseline, current].map((value, index) => <td key={index} title={value.first_shortfall_month.reason ?? undefined}>
                    {value.first_shortfall_month.value ?? (value.first_shortfall_month.status === 'not_applicable' ? '해당 없음' : '미산정')}
                  </td>)}</tr>
                  {([['금융 후 부분 수지', 'scoped_margin_after_finance'], ['최초 부족액', 'first_shortfall_amount'], ['월말 최대 차입잔액', 'peak_borrowing_balance']] as const).map(([label, field]) =>
                    <tr key={field}><th scope="row">{label}</th>{[baseline, current].map((value, index) =>
                      <td key={index} title={value[field].reason ?? undefined}>{comparisonLabel(value[field])}</td>)}</tr>)}
                  <tr><th scope="row">월말 최대 차입월</th>{[baseline, current].map((value, index) => <td key={index}>
                    {value.peak_borrowing_balance.status === 'confirmed'
                      ? value.periods.value?.filter(period => period.closing_debt === value.peak_borrowing_balance.value).map(period => period.month).join(' · ') || '미산정'
                      : comparisonLabel(value.peak_borrowing_balance)}
                  </td>)}</tr>
                  <tr><th scope="row">상환 전 최대 차입잔액</th>{[baseline, current].map((value, index) => <td key={index} title={value.peak_debt_before_repayment?.reason ?? undefined}>
                    {value.peak_debt_before_repayment ? comparisonLabel(value.peak_debt_before_repayment) : '미산정'}</td>)}</tr>
                </tbody>
              </table>
              <p title={actuals_integration.reason ?? undefined}>실적 반영 수치 · 미산정</p>
              <p title={unsupported.pf_limit_excess_shortfall.reason ?? undefined}>PF 한도 초과 부족액 · 미산정</p>
            </details>;
          })()}
          <div className="pm-section-head">
            <div><h2>경제성·자금</h2><p className="muted">기준계획 · 확인 실적 · 최신 전망 비교 · 단위 억원 · 가정 시나리오</p></div>
            <Button id="pm-recalculate" kind="primary" disabled={!record || !financeInput(record) || saving} loading={calculating} loadingLabel="재계산 중…" onClick={() => void recalculate()}>최신 전망 재계산</Button>
          </div>
          {!recalculated && (currentPending ? <p className="pm-stale" role="status">사업관리 자료 조회 중</p>
            : <p className="pm-stale" role="status"><strong>재계산 필요</strong> {detail.status || "현재 판본에 결속된 계산 결과가 없습니다"}</p>)}
          {mb1?.comparison && !saving && !calculating && <div className="pm-costs">{([['기준계획', mb1.comparison.finance.baseline], ['최신 전망', mb1.comparison.finance.current]] as const).map(([label, value]) => <div className="pm-panel" key={label}><small>{label} · 최초 부족월</small><strong>{value.first_shortfall_month.value ?? (value.first_shortfall_month.status === 'not_applicable' ? '해당 없음' : '미산정')}</strong><small>최대 차입잔액 {comparisonLabel(value.peak_borrowing_balance)}</small>
              {value.scoped_metrics && <dl>{Object.entries(value.scoped_metrics).filter(([key, amount]) =>
                scopedMetricLabels[key] && typeof amount === 'number').map(([key, amount]) =>
                <div key={key}><dt>{scopedMetricLabels[key]}</dt><dd>{amount.toLocaleString('ko-KR')}{key === 'duration' ? '개월' : '원'}</dd></div>)}</dl>}</div>)}</div>}
          {recalculated && <div className="pm-costs">{costs.map(cost => <div className="pm-panel" key={cost.label}><small>{cost.label}</small><strong title={cost.exact}>{cost.value}</strong><small>{cost.note}</small></div>)}</div>}
          <div className="pm-surface pm-table-scroll">
            <table className="pm-table pm-forecast">
              <caption className="peak-sr-only">기준계획·최신 전망 비교 (억원)</caption>
              <thead><tr><th scope="col">항목</th><th scope="col">{project.baselineVersion}</th><th scope="col">최신 전망</th><th scope="col">차이</th></tr></thead>
              <tbody>{forecast.map(item => <tr key={item.item}><th scope="row">{item.item}</th><td title={item.exact.baseline}>{item.display.baseline}</td>
                <td title={item.exact.after} className={recalculated ? 'pm-strong' : 'pm-stale-value'}>{recalculated ? item.display.after : item.before}</td>
                <td title={item.exact.delta}>{recalculated && <Badge tone={deltaTone(item.delta)}>{item.display.delta}</Badge>}</td></tr>)}</tbody>
            </table>
          </div>
          <details><summary>비교 금액 원 단위</summary><dl>{forecast.map(item => <div key={item.item}><dt>{item.item}</dt><dd>기준 {item.exact.baseline} · 전망 {item.exact.after} · 차이 {item.exact.delta}</dd></div>)}</dl></details>
          <p className="muted">확인 실적과 전망은 별도 자료입니다. 승인 총사업비·계약 확정액·실지급액·잔여 비용·완료 예상 총사업비의 집계는 미지원 또는 근거 미확인입니다.</p>
          <div className="pm-surface pm-table-scroll">
            <table className="pm-table pm-months-table">
              <caption className="peak-sr-only">월별 자금 흐름 (억원)</caption>
              <thead><tr><th scope="col">월</th><th scope="col">사업비 지급</th><th scope="col">분양 수납</th><th scope="col">단일 차입 인출</th><th scope="col">월말 잔액</th><th scope="col"><span className="peak-sr-only">상태</span></th></tr></thead>
              <tbody>{months.map(item => <tr key={item.month}
                className={[item.month === month?.month ? 'is-selected' : item.month === scheduleMonth || item.state === 'changed' || item.state === 'peak' ? 'is-linked' : '', item.state === 'peak' ? 'pm-strong' : ''].join(' ')}>
                <th scope="row"><button className="pm-row-button" aria-pressed={item.month === month?.month} onClick={() => select({ month: item.month })}>{item.month}</button></th>
                <td title={item.exact.payment}>{item.display.payment}</td><td title={item.exact.receipt}>{item.display.receipt}</td><td title={item.exact.draw}>{item.display.draw}</td>
                <td title={item.exact.balance} className={item.balance.startsWith('−') ? 'pm-negative' : item.balance === '미산정' ? 'pm-warning' : ''}>{item.display.balance}</td>
                <td>{item.state && <Badge tone={item.state === 'missing' ? 'sand' : 'brown'}>{monthTag[item.state]}</Badge>}</td></tr>)}</tbody>
            </table>
          </div>
          {month && <div className="pm-panel pm-why">
            <div><strong>{`${month.month} · 왜 달라졌나`}</strong><p>{month.actuals.join(" · ") || "확인 실적 미입력"}</p>
              <small className="muted">{`입력 · 사업비 지급 ${month.payment} · 분양 수납 ${month.receipt} · 단일 차입 ${month.draw} · PF/브릿지 구분 미지원`}</small></div>
            <Button onClick={event => openPanel({ kind: 'evidence', key: 'month:' + month.month }, event.currentTarget)}>입력·근거 열기</Button>
          </div>}
        </section>}
      </div>

      <aside className="pm-rail" aria-label="사업 진행 내역과 관련 자료">
        {panel?.kind === 'evidence' && evidence && <section className="pm-surface pm-focus" aria-label="근거">
          <small className="pm-rail-label">근거</small><h3>{evidence.title}</h3>
          {selectedChange ? <dl>
            <dt>저장한 날짜</dt><dd>{activityDate(selectedChange.timestamp)}</dd>
            <dt>작성자</dt><dd>{selectedChange.actor ?? '작성자 정보 없음'}</dd>
            {!['registration', 'calculation', 'synthetic'].includes(selectedChange.reason) && <>
              <dt>저장한 이유</dt><dd>{selectedChange.reason || '입력하지 않음'}</dd>
            </>}
          </dl> : <dl>{([['출처', 'source'], ['기준일', 'date'], ['판본', 'version'], ['사유', 'reason']] as const).map(([label, key]) => <div key={key}><dt>{label}</dt><dd>{evidence[key]}</dd></div>)}</dl>}
          {selectedChange && (selectedChange.entity.startsWith('milestone:') || selectedChange.entity.startsWith('risk:')) && <details>
            <summary>바뀌기 전과 후 보기</summary>
            <h4>이전 내용</h4><ActivityValues value={selectedChange.previous} />
            <h4>저장한 내용</h4><ActivityValues value={selectedChange.new} />
          </details>}

          <Button onClick={closePanel}>닫고 돌아가기</Button>
        </section>}
        {panel?.kind === 'decision' && <section className="pm-surface pm-focus" aria-label="등록 당시 근거">
          <small className="pm-rail-label">{`당시 판단 · ${decisionAtRegistration.date}`}</small><h3>{decisionAtRegistration.title}</h3>
          <dl>{decisionAtRegistration.rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          <Button onClick={closePanel}>닫고 돌아가기</Button>
        </section>}
        {!panel && <>
          <section className="pm-surface pm-next"><small className="pm-rail-label">다음 조치</small>
            {nextActions.length ? nextActions.map(item => <div key={item.key}><strong>{item.title}</strong><small className="muted">{item.detail}</small>
              <button type="button" onClick={() => {
                if (!select({ tab: item.tab, ...(item.scheduleId ? { scheduleId: item.scheduleId } : {}), ...(item.riskId ? { riskId: item.riskId } : {}) })) return;
                requestAnimationFrame(() => (item.tab === 2 ? document.getElementById('pm-recalculate') : tabRefs.current[item.tab])?.focus());
              }}>확인하기</button></div>) : <p>현재 확인할 조치가 없습니다.</p>}</section>
          {(message || partialStatus) && <p role="status">{message || partialStatus}</p>}
          <section className="pm-panel pm-history"><small className="pm-rail-label">사업 진행 내역</small>
            {changes.map(change => <button key={change.id} onClick={event => openPanel({ kind: 'evidence', key: change.id }, event.currentTarget)}><small className="muted">{activityDate(change.timestamp)} · {change.actor ?? '작성자 정보 없음'}</small><strong>{activityLabel(change)}</strong><small className="muted">{['registration', 'calculation', 'synthetic'].includes(change.reason) ? null : change.reason}</small></button>)}
            <div><small className="muted">{`${registrationDate?.slice(0, 10) ?? unknown} · ${project.owner}`}</small><strong>{record ? '최초 기준계획 등록' : unknown}</strong><small className="muted">판단 보고서에서 등록</small></div>
          </section>
        </>}
      </aside>
    </div>
  </div>;
}
