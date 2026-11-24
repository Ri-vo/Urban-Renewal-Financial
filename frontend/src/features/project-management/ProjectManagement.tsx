import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { loadProject, loadHistory, saveAssignment, timeline, actualLabel, type History, type State } from './live';
import { asRecord, amountDelta } from './finance-boundary';
import { managementAtlasReference } from '../../shared/design/management-model';
import { financeInput, loadCurrentCalculation, loadBaselineCalculation, requestCalculation, type ManagementCalculation } from './finance-api';
import './project-management.css';

const tabs = ['일정·선행조건', '위험·조치', '경제성·자금'] as const;
const label = (value: string | null | undefined) => value || '미확인';
function Badge({ tone, children }: { tone: string; children: string }) {
  return <span className={`pm-badge pm-badge--${tone}`}>{children}</span>;
}

export function ProjectManagement() {
  const { page, managementProjectId } = useWorkspace();
  if (page !== 'manage') return null;
  return <div data-workspace-page="manage" className="pm">
    {managementProjectId ? <LiveManagement key={managementProjectId} id={managementProjectId} /> :
      <section className="pm-surface"><h1 tabIndex={-1}>정비 사업 관리</h1><p>관리 사업을 선택하세요.</p><a className="peak-button" href="#/home">업무 홈</a></section>}
  </div>;
}

function LiveManagement({ id }: { id: string }) {
  const { reloadManagement } = useWorkspace();
  const [state, setState] = useState<State>({status:'loading',project:null,changes:[]});
  const [revision, setRevision] = useState(0);
  const [tab, setTab] = useState(0);
  const [selectedSchedule, setSelectedSchedule] = useState<string | null>(null);
  const [selectedRisk, setSelectedRisk] = useState<string | null>(null);
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);
  const [owner, setOwner] = useState('');
  const [due, setDue] = useState('');
  const [saving, setSaving] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [calculation, setCalculation] = useState<ManagementCalculation | null>(null);
  const [calculationFailed, setCalculationFailed] = useState(false);
  const [baselineCalculation, setBaselineCalculation] = useState<ManagementCalculation | null>(null);
  const [baselineFailed, setBaselineFailed] = useState(false);
  const [message, setMessage] = useState('');
  const [historyFailed, setHistoryFailed] = useState(false);
  const [panel, setPanel] = useState<{title:string; rows:[string,string][]} | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => {
    const abort = new AbortController();
    setState({status:'loading',project:null,changes:[]}); setHistoryFailed(false); setPanel(null); setCalculation(null); setCalculationFailed(false); setBaselineCalculation(null); setBaselineFailed(false);
    void (async () => {
      try {
        const project = await loadProject(id, abort.signal);
        let changes: History = [];
        try { changes = await loadHistory(id, abort.signal); }
        catch { if (!abort.signal.aborted) setHistoryFailed(true); }
        let current: ManagementCalculation | null = null;
        try { current = await loadCurrentCalculation(project, abort.signal); }
        catch { if (!abort.signal.aborted) setCalculationFailed(true); }
        let base: ManagementCalculation | null = null;
        try { base = await loadBaselineCalculation(project, abort.signal); }
        catch { if (!abort.signal.aborted) setBaselineFailed(true); }
        if (!abort.signal.aborted) { setCalculation(current); setBaselineCalculation(base); setState({status:'ready',project,changes}); }
      } catch (error) {
        if (!abort.signal.aborted) setState({status:error instanceof Error && error.message === 'management_unconfigured' ? 'unconfigured' : 'error',project:null,changes:[]});
      }
    })();
    return () => abort.abort();
  }, [id,revision]);
  const project = state.status === 'ready' ? state.project : null;
  const schedule = Object.values(project?.milestones ?? {});
  const risks = Object.values(project?.risks ?? {});
  const row = schedule.find(item => item.id === selectedSchedule) ?? schedule[0];
  const risk = risks.find(item => item.id === selectedRisk) ?? risks[0];
  useEffect(() => { setOwner(risk?.owner ?? ''); setDue(risk?.due_date ?? ''); }, [risk?.id,risk?.owner,risk?.due_date]);
  function openPanel(title: string, rows: [string,string][], from: EventTarget | null) { opener.current = from as HTMLElement | null; setPanel({title,rows}); }
  function closePanel() { setPanel(null); requestAnimationFrame(() => opener.current?.focus()); }
  function onTabKey(event: KeyboardEvent) {
    const next = {ArrowRight:(tab+1)%3,ArrowLeft:(tab+2)%3,Home:0,End:2}[event.key];
    if(next===undefined) return; event.preventDefault(); setTab(next); tabRefs.current[next]?.focus();
  }
  async function assign() {
    if (!project || !risk || !owner.trim() || saving || calculating) return;
    setSaving(true); setCalculation(null); setMessage('담당자와 기한을 저장하는 중입니다');
    try {
      await saveAssignment(project,risk.id,owner,due);
      setMessage('서버 저장 응답 확인 · 실제 기록을 다시 조회합니다'); reloadManagement(); setRevision(v=>v+1);
    } catch(error) {
      setMessage(error instanceof Error && error.message === 'management_conflict' ? '변경 충돌 · 실제 기록을 다시 조회합니다' : '저장 결과 미확인 · 다시 조회 후 확인하세요');
      setRevision(v=>v+1);
    } finally { setSaving(false); }
  }
  async function recalculate() {
    if (!project || !financeInput(project) || saving || calculating) return;
    setCalculating(true); setCalculation(null); setMessage('현재 저장된 전망 입력으로 시나리오 재계산 중');
    try {
      const reply = await requestCalculation(project);
      setMessage(reply.result.status === 'calculated' ? '서버 계산 응답 확인 · 판본과 현재 기록을 다시 조회합니다' : '필수 입력 부족 · 계산값을 표시하지 않습니다');
    } catch (error) {
      setMessage(error instanceof Error && error.message === 'management_conflict' ? '판본 변경 · 현재 입력을 다시 조회합니다' : '계산 결과 미확인 · 현재 기록을 다시 조회합니다');
    } finally { setCalculating(false); setRevision(v=>v+1); }
  }
  if (!project) return <section className="pm-surface" role="status"><h1 tabIndex={-1}>정비 사업 관리</h1><p>{state.status==='loading'?'사업관리 자료 조회 중':state.status==='unconfigured'?'사업관리 저장소 미설정':'관리 사업 조회 실패 · 이전 값 표시 안 함'}</p>{state.status!=='loading'&&<Button onClick={()=>setRevision(v=>v+1)}>다시 조회</Button>}</section>;
  const axis = timeline(schedule.flatMap(item=>[item.baseline_date,item.forecast_date,item.actual_date]));
  const years = [...new Set(axis.map(m=>m.slice(0,4)))];
  const indexFor = (date: string | null) => date ? axis.indexOf(date.slice(0,7)) : -1;
  const position = (i: number) => ({left: (i*100/axis.length)+'%', width: (100/axis.length)+'%'});
  const links = row ? new Set([...row.predecessors, ...schedule.filter(item=>item.predecessors.includes(row.id)).map(item=>item.id)]) : new Set<string>();
  const dependencyNames = (ids: readonly string[]) => ids.map(key=>schedule.find(item=>item.id===key)?.name ?? key).join(' · ') || '기록 없음';
  const months = Object.values(project.actuals).sort((a,b)=>a.month.localeCompare(b.month));
  const current = calculation?.result.status === 'calculated' ? calculation.result : null;
  const money = (value: number | null | undefined) => value == null || !Number.isSafeInteger(value) ? '미산정' : value.toLocaleString('ko-KR') + '원';
  const baseResult = baselineCalculation?.result.status === 'calculated' ? baselineCalculation.result : null;
  const metrics = (result: typeof current) => {
    const first = result?.periods.find(item => item.cash_deficit > 0);
    const debt = result?.periods.map(item => typeof item.opening_debt === 'number' && Number.isSafeInteger(item.opening_debt + item.debt_draw) ? item.opening_debt + item.debt_draw : null);
    const peak = debt && debt.every((v): v is number => v !== null) ? Math.max(...debt) : null;
    return {profit:result?.economics.project_profit ?? null,firstMonth:result ? first?.month ?? '계산 기간 내 없음' : null,firstAmount:result ? first?.cash_deficit ?? 0 : null,peak};
  };
  const baseMetrics = metrics(baseResult), currentMetrics = metrics(current);
  const delta = (base: number | null, latest: number | null) => {
    const value = amountDelta(base,latest);
    return value === null ? '미산정' : value === 0 ? '변화 없음' : (value>0?'+':'')+money(value);
  };
  const financeRows = [
    ['사업손익', money(baseMetrics.profit), money(currentMetrics.profit), delta(baseMetrics.profit,currentMetrics.profit)],
    ['최초 부족월', baseMetrics.firstMonth ?? '미산정', currentMetrics.firstMonth ?? '미산정', baseMetrics.firstMonth !== null && currentMetrics.firstMonth !== null ? baseMetrics.firstMonth === currentMetrics.firstMonth ? '변화 없음' : baseMetrics.firstMonth+' → '+currentMetrics.firstMonth : '미산정'],
    ['최초 부족액', money(baseMetrics.firstAmount), money(currentMetrics.firstAmount), delta(baseMetrics.firstAmount,currentMetrics.firstAmount)],
    ['상환 전 최대 차입잔액', money(baseMetrics.peak), money(currentMetrics.peak), delta(baseMetrics.peak,currentMetrics.peak)],
    ['PF 한도 초과 부족액', '미지원','미지원','미지원'],
  ];
  const monthKeys = [...new Set([...months.map(item=>item.month), ...(current?.periods.map(item=>item.month) ?? [])])].sort();
  const activeMonth = selectedMonth && monthKeys.includes(selectedMonth) ? selectedMonth : monthKeys[0];
  const month = months.find(item=>item.month===activeMonth);
  const registration = project.registration;
  const baseline = asRecord(registration.baseline);
  const decision = typeof baseline?.decision === 'string' ? ({continue:'검토 계속',revise:'조건 수정',hold:'보류'} as Record<string,string>)[baseline.decision] : undefined;
  const registeredNote = typeof baseline?.note === 'string' ? baseline.note : null;
  const judgmentRows: [string,string][] = [
    ['원래 제안',registration.proposal_id],['기준판본','등록 당시 기준계획 v1'],['판단',decision ?? '미확인'],['메모',registeredNote ?? '미확인'],
    ['개발안',typeof registration.plan_ref === 'string' ? registration.plan_ref : '미확인'],
    ['금융 조건',typeof registration.scenario_ref === 'string' ? registration.scenario_ref : '미확인'],
    ['원천 스냅샷',typeof baseline?.source_snapshot === 'string' ? baseline.source_snapshot : '미확인'],
    ['계산','당시 계산 결과 원본은 별도 확인 필요'],
  ];
  const unassigned = risks.filter(item=>!item.owner).length;
  return <>
    <header className="pm-header"><div className="pm-title"><h1 tabIndex={-1}>정비 사업 관리</h1><div className="pm-badges">
      <Badge tone="brown">{`기준계획 v${project.baseline_version}`}</Badge><Badge tone="neutral">{`관리 시작 ${project.registration.management_start_date}`}</Badge><Badge tone="neutral">{`책임 · ${label(project.registration.owner)}`}</Badge><Badge tone="muted">{`원래 제안 · ${project.registration.proposal_id}`}</Badge>
    </div></div><div className="actions"><Button disabled={!managementAtlasReference(project,id)} title="등록 당시의 사업지 식별 근거가 결속된 경우에만 열 수 있습니다" onClick={()=>{location.hash='#/atlas/management/'+id;}}>사업지 지도 열기</Button><Button disabled={!decision || registeredNote === null} onClick={e=>openPanel('등록 당시 판단 · 현재 판단 아님',judgmentRows,e.currentTarget)}>당시 판단 다시 열기</Button></div></header>
    <div role="tablist" aria-label="관리 영역" className="pm-tabs" onKeyDown={onTabKey}>
      {tabs.map((name,i)=><button key={name} ref={el=>{tabRefs.current[i]=el;}} role="tab" id={`pm-tab-${i}`} aria-controls={`pm-panel-${i}`} aria-selected={tab===i} tabIndex={tab===i?0:-1} onClick={()=>setTab(i)}>{name}{i===1&&unassigned>0&&<span className="pm-count">{unassigned}</span>}</button>)}
    </div>
    {message && <p className="peak-status" role="status">{message}</p>}
    <div className="pm-layout"><div className="pm-main">
      {tab===0&&<section role="tabpanel" id="pm-panel-0" aria-labelledby="pm-tab-0" className="pm-section">
        <div className="pm-section-head"><div><h2>일정·선행조건</h2><p className="muted">일정을 누르면 연결된 일정이 함께 표시됩니다</p></div><ul className="pm-legend" aria-label="범례"><li><i className="pm-l-baseline"/>기준일</li><li><i className="pm-l-forecast"/>현재 예상</li><li><i className="pm-l-changed"/>변경됨</li></ul></div>
        {axis.length>0&&<div className="pm-surface pm-gantt-scroll"><div className="pm-gantt"><div className="pm-gantt-head"><span/><div>
          <div className="pm-years" style={{gridTemplateColumns:years.map(y=>axis.filter(m=>m.startsWith(y)).length+'fr').join(' ')}}>{years.map(y=><span key={y}>{y}</span>)}</div>
          <div className="pm-months">{axis.map(m=><span key={m}>{Number(m.slice(5))}월</span>)}</div>
        </div></div>{schedule.map(item=>{const b=indexFor(item.baseline_date),f=indexFor(item.forecast_date);return <button key={item.id} className={`pm-gantt-row${row?.id===item.id?' is-selected':links.has(item.id)?' is-linked':''}`} aria-pressed={row?.id===item.id} onClick={()=>setSelectedSchedule(item.id)}><span className="pm-gantt-name"><strong>{item.name}</strong>{links.has(item.id)&&<Badge tone="sand">연결</Badge>}</span><span className="pm-gantt-track" aria-hidden="true">{b>=0&&<i className="pm-bar-baseline" style={position(b)}/>}{f>=0&&<i className={`pm-bar-forecast${item.forecast_date!==item.baseline_date?' is-changed':''}`} style={position(f)}/>}</span><span className="peak-sr-only">{label(item.baseline_date)+' · '+label(item.forecast_date)}</span></button>})}</div><p className="muted">첫 일정부터 14개월의 날짜 표식입니다. 기간·범위 밖 날짜는 아래 목록에서 확인합니다.</p></div>}
        <div className="pm-surface pm-table-scroll"><table className="pm-table"><caption className="peak-sr-only">일정 목록</caption><thead><tr><th>일정</th><th>연결 근거</th><th>기준일</th><th>현재 예상일</th><th>실제일</th><th>담당</th><th>상태</th></tr></thead><tbody>{schedule.map(item=><tr key={item.id} className={row?.id===item.id?'is-selected':links.has(item.id)?'is-linked':''}><th scope="row"><button className="pm-row-button" onClick={()=>setSelectedSchedule(item.id)}>{item.name}</button></th><td>{label(item.evidence)}</td><td>{label(item.baseline_date)}</td><td>{label(item.forecast_date)}</td><td>{label(item.actual_date)}</td><td>{label(item.owner)}</td><td><Badge tone="neutral">{item.status}</Badge></td></tr>)}</tbody></table>{!schedule.length&&<p className="muted">등록된 일정 없음</p>}</div>
        {row&&<div className="pm-panel pm-detail-grid"><div><small>선택한 일정</small><strong className="pm-detail-title">{row.name}</strong><span><Badge tone="neutral">{row.status}</Badge></span></div><div><small>선행조건</small><span>{dependencyNames(row.predecessors)}</span></div><div><small>연결된 일정</small><span>{dependencyNames([...links])}</span></div><div><small>{'담당 · '+label(row.owner)}</small>{row.evidence&&<Button onClick={e=>openPanel(row.name,[['등록 근거',row.evidence??'미확인']],e.currentTarget)}>근거 보기</Button>}</div></div>}
      </section>}
      {tab===1&&<section role="tabpanel" id="pm-panel-1" aria-labelledby="pm-tab-1" className="pm-section">
        <div className="pm-section-head"><h2>위험·조치</h2><Button disabled title="직접 등록 화면 연결 미완료">위험 직접 등록</Button></div>
        <ul className="pm-surface pm-risk-list">{risks.map(item=><li key={item.id}><button aria-pressed={risk?.id===item.id} disabled={saving || calculating} onClick={()=>setSelectedRisk(item.id)}><span className="pm-risk-top"><strong>{item.cause}</strong><Badge tone={item.owner?'neutral':'sand'}>{item.status}</Badge></span><span className="muted">{`담당 ${label(item.owner)} · 기한 ${label(item.due_date)}`}</span></button></li>)}</ul>
        {!risks.length&&<p className="muted">등록된 사업관리 위험 없음</p>}
        {risk&&<div className="pm-surface pm-risk-detail"><div><h3>{risk.cause}</h3><Badge tone="neutral">{risk.status}</Badge></div><dl><dt>원인 일정</dt><dd>{risk.milestone_id?dependencyNames([risk.milestone_id]):'미확인'}</dd><dt>연결 자금</dt><dd>{label(risk.finance_ref)}</dd><dt>영향</dt><dd>{risk.impact}</dd><dt>담당 · 기한</dt><dd>{label(risk.owner)+' · '+label(risk.due_date)}</dd><dt>대응</dt><dd>{label(risk.mitigation_action)}</dd></dl>
          <form className="pm-panel pm-assign" onSubmit={e=>{e.preventDefault();void assign();}}><label>담당자<input value={owner} disabled={saving || calculating} onChange={e=>setOwner(e.target.value)} required maxLength={120}/></label><label>대응 기한<input type="date" value={due} disabled={saving || calculating} onChange={e=>setDue(e.target.value)}/></label><Button kind="primary" type="submit" disabled={!owner.trim()||saving||calculating} loading={saving} loadingLabel="지정 중…">담당·기한 지정</Button></form>
          <div className="actions"><Button disabled={!risk.milestone_id||!schedule.some(m=>m.id===risk.milestone_id)} onClick={()=>{setSelectedSchedule(risk.milestone_id);setTab(0);}}>원인 일정 열기</Button><Button onClick={()=>setTab(2)}>최신 경제성 보기</Button>{risk.resolution_evidence&&<Button onClick={e=>openPanel(risk.cause,[['해결 근거',risk.resolution_evidence??'미확인']],e.currentTarget)}>근거 보기</Button>}</div></div>}
      </section>}
      {tab===2&&<section role="tabpanel" id="pm-panel-2" aria-labelledby="pm-tab-2" className="pm-section">
        <div className="pm-section-head"><div><h2>경제성·자금</h2><p className="muted">기준계획 · 확인 실적 · 최신 전망 비교</p></div><Button kind="primary" disabled={!financeInput(project)||saving||calculating} loading={calculating} loadingLabel="재계산 중…" onClick={()=>void recalculate()}>최신 전망 재계산</Button></div>
        <p className="pm-stale" role="status"><strong>{current ? '가정 시나리오' : calculationFailed ? '계산 조회 실패' : calculation?.result.status === 'blocked_missing_inputs' ? '필수 입력 부족' : '현재 계산 없음'}</strong> {financeInput(project) ? '단일 차입 모델 · 실제 PF 적격·브릿지·분배 적격은 미판정' : '판본에 결속된 금융 전망 입력 미등록 · 일정만으로 금융 입력을 추정하지 않습니다'}</p>
        <div className="pm-surface pm-table-scroll"><table className="pm-table pm-forecast"><thead><tr><th>항목</th><th>기준계획 v{project.baseline_version}</th><th>확인 실적</th><th>최신 전망</th><th>차이</th></tr></thead><tbody>{financeRows.map(([item,base,value,difference])=><tr key={item}><th scope="row">{item}</th><td>{base}</td><td>미산정</td><td>{value}</td><td>{difference}</td></tr>)}</tbody></table></div>
        <p className="muted">{baseResult ? '기준계획의 저장 입력과 일치한 시나리오 계산 기록 · 확인 실적과 구분' : baselineFailed ? '기준계획 계산 조회 실패 · 차이 미산정' : '기준계획 입력·판본에 결속된 계산 기록 없음 · 차이 미산정'}</p>
        <div className="pm-costs">{['승인 사업비','계약 확정액','실지급액','남은 예상비용','완료 예상 총사업비'].map(name=><div className="pm-panel" key={name}><small>{name}</small><strong>미산정</strong></div>)}</div>
        <div className="pm-surface pm-table-scroll"><table className="pm-table pm-months-table"><thead><tr><th>월</th><th>가정 사업비 지급</th><th>가정 총 수납</th><th>단일 차입 인출</th><th>브릿지</th><th>월말 잔액</th></tr></thead><tbody>{monthKeys.map(key=>{const period=current?.periods.find(item=>item.month===key);return <tr key={key} className={activeMonth===key?'is-selected':''}><th scope="row"><button className="pm-row-button" onClick={()=>setSelectedMonth(key)}>{key}</button></th><td>{money(period?.payments)}</td><td>{money(period?.receipts)}</td><td>{money(period?.debt_draw)}</td><td>미지원</td><td>{money(period?.closing_cash)}</td></tr>})}</tbody></table>{!monthKeys.length&&<p className="muted">등록된 월별 실적·계산 없음</p>}</div>
        {month&&<div className="pm-panel pm-why"><div><strong>{month.month+' · 등록 실적'}</strong><dl>{Object.entries(month.values).map(([key,value])=><div key={key}><dt>{key}</dt><dd>{actualLabel(value.status,value.value)}</dd></div>)}</dl><small className="muted">항목별 실적은 확인된 상태만 표시하며 전망으로 자동 환산하지 않습니다.</small></div></div>}
      </section>}
    </div><aside className="pm-rail" aria-label="변경 기록과 근거">
      {panel?<section className="pm-surface pm-focus" aria-label="근거"><small className="pm-rail-label">근거</small><h3>{panel.title}</h3><dl>{panel.rows.map(([key,value])=><div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl><Button onClick={closePanel}>닫고 돌아가기</Button></section>:<>
        <section className="pm-surface pm-next"><small className="pm-rail-label">다음 조치</small><div><strong>{'담당 미지정 위험 '+unassigned+'건'}</strong><small className="muted">총 미처리 변경 건수 아님</small></div><div><strong>{'일정 근거 미제공 '+schedule.filter(item=>!item.evidence).length+'건'}</strong><small className="muted">법적 판단 아님</small></div></section>
        <section className="pm-panel pm-history"><small className="pm-rail-label">변경 기록</small>{historyFailed?<p role="status">변경 기록 조회 실패</p>:state.changes.length?state.changes.slice().reverse().map(item=><button key={item.id} onClick={e=>openPanel(item.entity+' · '+item.field,[['변경 ID',item.id],['사유',item.reason],['기록',item.timestamp]],e.currentTarget)}><small className="muted">{item.timestamp}</small><strong>{item.entity+' · '+item.field}</strong><small className="muted">{item.reason}</small></button>):<p className="muted">조회된 변경 기록 없음</p>}</section>
      </>}
    </aside></div>
  </>;
}
