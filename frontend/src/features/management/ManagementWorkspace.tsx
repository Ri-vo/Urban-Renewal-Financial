import { useEffect, useMemo, useState, type KeyboardEvent } from 'react';
import { z } from 'zod';
import { useWorkspace } from '../../shared/design/WorkspaceShell';

const nullableText = z.string().nullable();
const milestoneSchema = z.object({
  id: z.string(), name: z.string(), category: z.string(), baseline_date: nullableText,
  forecast_date: nullableText, actual_date: nullableText, owner: nullableText,
  status: z.string(), evidence: nullableText, predecessors: z.array(z.string()),
}).passthrough();
const riskSchema = z.object({
  id: z.string(), cause: z.string(), impact: z.string(), status: z.string(),
  milestone_id: nullableText, change_id: nullableText, finance_ref: nullableText,
  owner: nullableText, due_date: nullableText, mitigation_action: nullableText,
  action_status: z.string(), resolution_evidence: nullableText,
}).passthrough();
const actualValue = z.object({ status: z.enum(['missing', 'confirmed', 'unsupported']), value: z.number().nullable() });
const projectSchema = z.object({
  id: z.string(), baseline_version: z.number().int().min(1), forecast_version: z.number().int().min(1),
  registration: z.object({
    proposal_id: z.string(), plan_ref: z.string(), scenario_ref: z.string(),
    management_start_date: z.string(), owner: nullableText.optional(),
    site: z.record(z.string(), z.unknown()), source_snapshot: z.record(z.string(), z.unknown()),
  }).passthrough(),
  baselines: z.array(z.object({ version: z.number(), timestamp: z.string() }).passthrough()),
  milestones: z.record(z.string(), milestoneSchema),
  risks: z.record(z.string(), riskSchema),
  actuals: z.record(z.string(), z.object({
    month: z.string(), values: z.record(z.string(), actualValue), evidence: nullableText.optional(),
  })),
  calculations: z.record(z.string(), z.object({ status: z.string() }).passthrough()),
});
type Project = z.infer<typeof projectSchema>;
type Milestone = z.infer<typeof milestoneSchema>;
type Risk = z.infer<typeof riskSchema>;
const changesSchema = z.array(z.object({
  id: z.string(), entity: z.string(), field: z.string(), reason: z.string(),
  timestamp: z.string(), impacts: z.array(z.object({ type: z.string(), id: z.string() })).optional(),
}).passthrough());
type Changes = z.infer<typeof changesSchema>;
type LoadState = { status: 'loading' | 'error' | 'unconfigured'; project: null; changes: Changes } |
  { status: 'ready'; project: Project; changes: Changes };
const tabs = [
  { id: 'schedule', label: '일정·선행조건' },
  { id: 'risk', label: '위험·조치' },
  { id: 'fund', label: '경제성·자금' },
] as const;
type Tab = typeof tabs[number]['id'];
function display(value: string | null | undefined) { return value || '미확인'; }
function monthKeys(items: Milestone[]) {
  const dates = items.flatMap(item => [item.baseline_date, item.forecast_date, item.actual_date]).filter((x): x is string => !!x && /^\d{4}-\d{2}-\d{2}$/.test(x)).sort();
  if (!dates.length) return [] as string[];
  const first = dates[0].slice(0, 7);
  const end = dates[dates.length - 1].slice(0, 7);
  const date = new Date(first + '-01T00:00:00Z');
  const keys: string[] = [];
  while (keys.length < 24) {
    const next = date.toISOString().slice(0, 7);
    keys.push(next);
    if (next === end) break;
    date.setUTCMonth(date.getUTCMonth() + 1);
  }
  return keys;
}
function projectName(project: Project) {
  const site = project.registration.site;
  for (const key of ['display_name','site_name','name']) {
    const value = site[key];
    if (typeof value === 'string' && value.trim()) return value;
  }
  return '등록 사업 · ' + project.registration.proposal_id;
}
async function getJson(url: string, signal?: AbortSignal) {
  const response = await fetch(url, { signal, headers: { Accept: 'application/json' } });
  if (response.status === 503) throw new Error('management_storage_unconfigured');
  if (!response.ok) throw new Error('management_request_failed');
  return await response.json() as unknown;
}

export function ManagementWorkspace({ active }: { active: boolean }) {
  const { managementProjectId, navigate, reloadManagement } = useWorkspace();
  const [tab, setTab] = useState<Tab>('schedule');
  const [selectedMilestone, setSelectedMilestone] = useState<string | null>(null);
  const [selectedRisk, setSelectedRisk] = useState<string | null>(null);
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);
  const [state, setState] = useState<LoadState>({ status: 'loading', project: null, changes: [] });
  const [revision, setRevision] = useState(0);
  const [owner, setOwner] = useState('');
  const [due, setDue] = useState('');
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  useEffect(() => {
    if (!active || !managementProjectId) return;
    const controller = new AbortController();
    setState({ status: 'loading', project: null, changes: [] });
    void (async () => {
      try {
        const id = encodeURIComponent(managementProjectId);
        const project = projectSchema.parse(await getJson('/api/management/projects/' + id, controller.signal));
        let changes: Changes = [];
        try { changes = changesSchema.parse(await getJson('/api/management/projects/' + id + '/history', controller.signal)); }
        catch { if (!controller.signal.aborted) setMessage('변경 기록은 조회할 수 없습니다 · 현재 사업 정보는 유지됩니다'); }
        if (!controller.signal.aborted) setState({ status: 'ready', project, changes });
      } catch (error) {
        if (!controller.signal.aborted) setState({
          status: error instanceof Error && error.message === 'management_storage_unconfigured' ? 'unconfigured' : 'error',
          project: null, changes: [],
        });
      }
    })();
    return () => controller.abort();
  }, [active, managementProjectId, revision]);

  const project = state.status === 'ready' ? state.project : null;
  const milestones = project ? Object.values(project.milestones) : [];
  const risks = project ? Object.values(project.risks) : [];
  const months = useMemo(() => monthKeys(milestones), [project]);
  const currentMilestone = milestones.find(item => item.id === selectedMilestone) ?? milestones[0] ?? null;
  const currentRisk = risks.find(item => item.id === selectedRisk) ?? risks[0] ?? null;
  const actualMonths = project ? Object.keys(project.actuals).sort() : [];
  const currentMonth = selectedMonth && actualMonths.includes(selectedMonth) ? selectedMonth : actualMonths[0] ?? null;
  useEffect(() => {
    setOwner(currentRisk?.owner ?? '');
    setDue(currentRisk?.due_date ?? '');
  }, [currentRisk?.id, currentRisk?.owner, currentRisk?.due_date]);

  async function assign() {
    if (!project || !currentRisk || saving || !managementProjectId || !owner.trim()) return;
    setSaving(true);
    setMessage('담당·기한 변경을 요청하고 있습니다');
    try {
      const body = {
        expected_version: project.forecast_version,
        cause: currentRisk.cause, impact: currentRisk.impact, status: currentRisk.status,
        milestone_id: currentRisk.milestone_id, change_id: currentRisk.change_id,
        finance_ref: currentRisk.finance_ref, owner: owner.trim(), due_date: due || null,
        mitigation_action: currentRisk.mitigation_action, action_status: currentRisk.action_status,
        resolution_evidence: currentRisk.resolution_evidence, reason: '관리 사업 화면에서 담당·기한 지정',
      };
      const response = await fetch('/api/management/projects/' + encodeURIComponent(managementProjectId) +
        '/risks/' + encodeURIComponent(currentRisk.id), {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        setMessage(response.status === 409 ? '다른 변경과 충돌했습니다 · 다시 조회한 후 수정하세요' :
          response.status === 503 ? '사업관리 저장소가 미설정되어 저장하지 못했습니다' : '담당·기한 저장 실패 · 변경 사항을 적용하지 않았습니다');
        if (response.status === 409) setRevision(value => value + 1);
        return;
      }
      setMessage('담당·기한 저장 완료 · 서버 기록을 다시 조회합니다');
      setRevision(value => value + 1);
      reloadManagement();
    } catch { setMessage('요청 실패 · 담당·기한 저장 여부를 확인하지 못했습니다'); }
    finally { setSaving(false); }
  }
  function switchTab(next: Tab) { setTab(next); setMessage(''); }
  function tabKey(event: KeyboardEvent<HTMLDivElement>) {
    const current = tabs.findIndex(item => item.id === tab);
    const next = event.key === 'ArrowRight' ? (current + 1) % tabs.length : event.key === 'ArrowLeft' ?
      (current + tabs.length - 1) % tabs.length : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
    if (next < 0) return;
    event.preventDefault();
    switchTab(tabs[next].id);
    document.getElementById('peak-mgmt-tab-' + tabs[next].id)?.focus();
  }

  return <section className="peak-management-screen" aria-labelledby="peak-management-heading" hidden={!active}>
    <header className="peak-management-header">
      <h1 id="peak-management-heading" tabIndex={-1}>정비 사업 관리</h1>
      {project && <><h2>{projectName(project)}</h2>
        <div className="peak-management-metadata">
          <span>기준계획 v{project.baseline_version}</span>
          <span>관리 시작일 · {display(project.registration.management_start_date)}</span>
          <span>책임자 · {display(project.registration.owner)}</span>
          <span>원래 제안 · {project.registration.proposal_id}</span>
        </div></>}
      <div className="peak-management-actions">
        <button type="button" className="secondary" onClick={() => navigate('home')}>업무 홈으로 돌아가기</button>
        <button type="button" className="secondary" disabled title="선택 사업지와 원래 지도 상태의 복귀 계약 미연결">사업지 지도 열기</button>
        <button type="button" className="secondary" disabled title="등록 당시 판단의 불변 스냅샷 참조 미연결">당시 판단 다시 열기</button>
      </div>
    </header>
    {!managementProjectId && <p className="peak-management-empty">사이드바 또는 업무 홈에서 관리 사업을 선택하세요</p>}
    {managementProjectId && state.status === 'loading' && <p role="status" className="peak-management-empty">관리 사업을 조회하고 있습니다</p>}
    {managementProjectId && state.status === 'unconfigured' && <p role="status" className="peak-management-empty">사업관리 저장소가 설정되지 않았습니다 · 기록과 금액을 임의로 표시하지 않습니다</p>}
    {managementProjectId && state.status === 'error' && <p role="status" className="peak-management-empty">관리 사업을 불러오지 못했습니다 <button type="button" className="secondary" onClick={() => setRevision(value => value + 1)}>다시 조회</button></p>}
    {project && <>
      <div role="tablist" aria-label="관리 영역" onKeyDown={tabKey} className="peak-management-tabs">
        {tabs.map(item => <button key={item.id} type="button" role="tab" id={'peak-mgmt-tab-' + item.id}
          aria-selected={tab === item.id} aria-controls={'peak-mgmt-panel-' + item.id} tabIndex={tab === item.id ? 0 : -1}
          onClick={() => switchTab(item.id)}>{item.label}</button>)}
      </div>
      <div className="peak-management-grid">
        <div>
          <section id="peak-mgmt-panel-schedule" role="tabpanel" aria-labelledby="peak-mgmt-tab-schedule" hidden={tab !== 'schedule'} className="peak-management-work-area">
            <h2>일정·선행조건</h2>
            <p className="muted">기준일·예상일·실제일을 구분합니다 · 일정의 기간은 제공되지 않아 날짜만 표시합니다</p>
            {milestones.length ? <>
              <div className="peak-management-gantt" role="region" aria-label="일정 날짜 비교" tabIndex={0}>
                <div className="peak-management-gantt-row" style={{ gridTemplateColumns: '220px repeat(' + months.length + ',minmax(46px,1fr))' }}>
                  <strong>주요 일정</strong>{months.map(month => <span key={month}>{month}</span>)}
                </div>
                {milestones.map(item => <button key={item.id} type="button" className="peak-management-gantt-row" style={{ gridTemplateColumns: '220px repeat(' + months.length + ',minmax(46px,1fr))' }}
                  aria-pressed={currentMilestone?.id === item.id} onClick={() => setSelectedMilestone(item.id)}>
                  <strong>{item.name}</strong>
                  {months.map(month => <span key={month} aria-label={month + ' 일정'} className="peak-management-gantt-cell">
                    {item.baseline_date?.startsWith(month) && <i title={'기준일 ' + item.baseline_date} className="baseline" />}
                    {item.forecast_date?.startsWith(month) && <i title={'예상일 ' + item.forecast_date} className="forecast" />}
                    {item.actual_date?.startsWith(month) && <i title={'실제일 ' + item.actual_date} className="actual" />}
                  </span>)}
                </button>)}
              </div>
              <div className="peak-management-table-scroll"><table><thead><tr><th>일정</th><th>선행조건</th><th>기준일</th><th>현재 예상일</th><th>실제일</th><th>담당</th><th>상태</th></tr></thead>
                <tbody>{milestones.map(item => <tr key={item.id} className={item.id === currentMilestone?.id ? 'selected' : ''} onClick={() => setSelectedMilestone(item.id)}>
                  <td>{item.name}</td><td>{item.predecessors.length ? item.predecessors.map(id => project.milestones[id]?.name ?? id).join(', ') : '없음'}</td>
                  <td>{display(item.baseline_date)}</td><td>{display(item.forecast_date)}</td><td>{display(item.actual_date)}</td>
                  <td>{display(item.owner)}</td><td>{item.status}</td>
                </tr>)}</tbody></table></div>
              {currentMilestone && <div className="peak-management-selected">
                <strong>{currentMilestone.name}</strong><span>선행 일정: {currentMilestone.predecessors.map(id => project.milestones[id]?.name ?? id).join(', ') || '없음'}</span>
                <span>근거: {display(currentMilestone.evidence)}</span>
              </div>}
            </> : <p className="peak-management-empty">등록된 일정이 없습니다 · 기준일과 예상일을 추정하지 않습니다</p>}
          </section>

          <section id="peak-mgmt-panel-risk" role="tabpanel" aria-labelledby="peak-mgmt-tab-risk" hidden={tab !== 'risk'} className="peak-management-work-area">
            <h2>위험·조치</h2>
            {risks.length ? <>
              <div className="peak-management-risk-list">
                {risks.map(item => <button type="button" key={item.id} aria-pressed={item.id === currentRisk?.id} onClick={() => setSelectedRisk(item.id)}>
                  <strong>{item.cause}</strong><span>{item.status} · 담당 {display(item.owner)} · 기한 {display(item.due_date)}</span>
                  <small>{item.milestone_id ? '원인 일정 · ' + (project.milestones[item.milestone_id]?.name ?? item.milestone_id) : '원인 일정 미연결'}</small>
                </button>)}
              </div>
              {currentRisk && <div className="peak-management-risk-detail">
                <small>선택 위험 상세</small><h3>{currentRisk.cause}</h3>
                <p>영향: {currentRisk.impact}</p><p>대응: {display(currentRisk.mitigation_action)}</p>
                <p>연결 자금: {display(currentRisk.finance_ref)}</p>
                <div className="peak-management-assign">
                  <label>담당자<input value={owner} maxLength={100} onChange={event => setOwner(event.target.value)} /></label>
                  <label>대응 기한<input type="date" value={due} onChange={event => setDue(event.target.value)} /></label>
                  <button type="button" className="primary" disabled={saving || !owner.trim()} onClick={() => void assign()}>{saving ? '저장 중…' : '담당·기한 지정'}</button>
                </div>
                <div className="peak-management-actions">
                  <button type="button" className="secondary" disabled={!currentRisk.milestone_id} onClick={() => {
                    setSelectedMilestone(currentRisk.milestone_id); switchTab('schedule');
                  }}>원인 일정 열기</button>
                  <button type="button" className="secondary" onClick={() => switchTab('fund')}>최신 경제성 보기</button>
                </div>
              </div>}
            </> : <p className="peak-management-empty">등록된 위험이 없습니다 · 금융 민감도와 업무 위험은 별도입니다</p>}
          </section>

          <section id="peak-mgmt-panel-fund" role="tabpanel" aria-labelledby="peak-mgmt-tab-fund" hidden={tab !== 'fund'} className="peak-management-work-area">
            <div className="peak-management-section-head"><h2>경제성·자금</h2><button type="button" className="primary" disabled title="입력/모델/기준 판본을 선택하는 계산 계약 확인 필요">최신 전망 재계산</button></div>
            <p className="peak-management-notice">기준계획 v{project.baseline_version} · 현재 전망 및 PF 약정에 따른 금액은 계산 결과가 확인될 때까지 미산정</p>
            <div className="peak-management-fund-summary">
              {['사업손익','최초 부족월','최대 차입','PF 한도 초과 부족액'].map(item =>
                <div key={item}><strong>{item}</strong><span>기준계획 —</span><span>확인 실적 —</span><span>최신 전망 미산정</span></div>)}
            </div>
            <div className="peak-management-costs">
              {['총 사업비','계약 확정액','실지급액','앞으로 예상 비용','완료 예상 총사업비'].map(label =>
                <div key={label}><span>{label}</span><strong>미산정</strong></div>)}
            </div>
            <h3>확인 실적 · 월별 입력 상태</h3>
            {actualMonths.length ? <div className="peak-management-table-scroll"><table>
              <thead><tr><th>월</th><th>항목</th><th>확인 상태</th><th>금액(원)</th></tr></thead>
              <tbody>{actualMonths.flatMap(month => Object.entries(project.actuals[month].values).map(([key,value]) =>
                <tr key={month + key} className={month === currentMonth ? 'selected' : ''} onClick={() => setSelectedMonth(month)}>
                  <td>{month}</td><td>{key}</td><td>{value.status}</td><td>{value.status === 'confirmed' && value.value !== null ? value.value.toLocaleString('ko-KR') : '—'}</td>
                </tr>))}</tbody>
            </table></div> : <p className="peak-management-empty">확인된 월별 실적이 없습니다</p>}
            <p className="muted">PF·브릿지 분해와 최신 전망 계산은 실제 입력·계산 결과가 제공된 경우에만 표시합니다</p>
          </section>
        </div>
        <aside className="peak-management-history" aria-label="변경 기록과 근거">
          <section className="peak-management-next-action">
            <h2>다음 조치</h2>
            <p>담당 미지정 위험 {risks.filter(item => !item.owner).length}건</p>
            <p>일정 근거 미제공 {milestones.filter(item => !item.evidence).length}건</p>
            <p className="muted">업무 완료 판정이나 미처리 변경 총건수가 아닙니다</p>
          </section>
          <section>
            <h2>변경 기록</h2>
            {state.status === 'ready' && state.changes.length ? <ul>{state.changes.slice().reverse().slice(0,30).map(item =>
              <li key={item.id}><strong>{item.entity} · {item.field}</strong><span>{item.reason}</span>
                <small>{item.timestamp}</small></li>)}</ul> : <p className="muted">연결된 변경 기록 없음 또는 조회 불가</p>}
          </section>
        </aside>
      </div>
    </>}
    {message && <p className="peak-management-message" role="status">{message}</p>}
  </section>;
}
