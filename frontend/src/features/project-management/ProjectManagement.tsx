import { useRef, useState, type KeyboardEvent } from 'react';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { Button } from '../../previews/evidence-and-claims/primitives';
import {
  costs, decisionAtRegistration, deltaTone, evidence, forecast, ganttGeometry, linkedSchedule, managedProjects, monthAxis,
  monthExplanation, monthTag, monthsAfter, monthsBefore, periodLabel, riskOwners, riskView, risks, schedule, scheduleTone,
  type Assignment, type EvidenceKey, type Tone,
} from './model';
import './project-management.css';

const tabs = ['일정·선행조건', '위험·조치', '경제성·자금'] as const;
function Badge({ tone, children }: { tone: Tone; children: string }) {
  return <span className={`pm-badge pm-badge--${tone}`}>{children}</span>;
}

/** 정비 사업 관리 · 일정·선행조건 / 위험·조치 / 경제성·자금. 데이터는 model.ts의 합성 예시. */
export function ProjectManagement() {
  const { page } = useWorkspace();
  const project = managedProjects[0];
  const [tab, setTab] = useState(0);
  const [selectedSchedule, setSelectedSchedule] = useState(3);
  const [selectedRisk, setSelectedRisk] = useState(0);
  const [selectedMonth, setSelectedMonth] = useState(4);
  const [assignments, setAssignments] = useState<Record<number, Assignment>>({});
  const [form, setForm] = useState<Assignment>({ owner: riskOwners[0], due: '2026-12-15' });
  const [saving, setSaving] = useState(false);
  const [recalculated, setRecalculated] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [panel, setPanel] = useState<{ kind: 'evidence'; key: EvidenceKey } | { kind: 'decision' } | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const riskRows = risks.map((risk, index) => riskView(risk, assignments[index]));
  const unassigned = riskRows.filter(risk => risk.status === '담당 미지정').length;
  const counts = ['2', unassigned ? String(unassigned) : '', recalculated ? '' : '1'];
  const linked = linkedSchedule(selectedSchedule);
  const months = recalculated ? monthsAfter : monthsBefore;
  const month = months[selectedMonth];
  const axis = monthAxis();

  function openPanel(next: NonNullable<typeof panel>, from: EventTarget | null) {
    opener.current = from as HTMLElement | null;
    setPanel(next);
  }
  function closePanel() {
    setPanel(null);
    requestAnimationFrame(() => opener.current?.focus());
  }
  function onTabKey(event: KeyboardEvent) {
    const next = { ArrowRight: (tab + 1) % 3, ArrowLeft: (tab + 2) % 3, Home: 0, End: 2 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setTab(next);
    tabRefs.current[next]?.focus();
  }
  function assign() {
    setSaving(true);
    // TODO(API): 위험 담당·기한 저장 요청으로 교체
    setTimeout(() => { setAssignments(value => ({ ...value, [selectedRisk]: form })); setSaving(false); }, 600);
  }
  function recalculate() {
    setCalculating(true);
    // TODO(API): 최신 전망 재계산 요청으로 교체
    setTimeout(() => { setRecalculated(true); setCalculating(false); }, 900);
  }

  const row = schedule[selectedSchedule];
  const risk = riskRows[selectedRisk];
  const nextActions = [
    { title: unassigned ? 'R-01 담당자·기한 지정' : 'R-01 조치 진행 확인', detail: '브릿지 만기 전 본PF 인출 미확정' },
    { title: recalculated ? '최신 전망 검토 메모 남기기' : '자금 전망 재계산', detail: 'CH-01 반영 · 2027-03~06' },
    { title: '착공 예상일 확정', detail: '선행조건: 본PF 인출 · 관리처분인가' },
  ];

  return <div data-workspace-page="manage" hidden={page !== 'manage'} className="pm">
    <header className="pm-header">
      <div className="pm-title">
        <h1 tabIndex={-1}>정비 사업 관리</h1>
        <div className="pm-badges">
          <Badge tone="brown">{`${project.baselineVersion} · ${project.registeredAt}`}</Badge>
          <Badge tone="neutral">{`관리 시작 ${project.registeredAt}`}</Badge>
          <Badge tone="neutral">{`책임 · ${project.owner}`}</Badge>
          <Badge tone="muted">{`원래 제안 · ${project.originProposal}`}</Badge>
        </div>
      </div>
      <div className="actions"><a className="peak-button" href="#/atlas">사업지 지도 열기</a><Button onClick={event => openPanel({ kind: 'decision' }, event.currentTarget)}>당시 판단 다시 열기</Button></div>
    </header>

    <div role="tablist" aria-label="관리 영역" className="pm-tabs" onKeyDown={onTabKey}>
      {tabs.map((label, index) => <button key={label} ref={element => { tabRefs.current[index] = element; }} role="tab" id={`pm-tab-${index}`} aria-controls={`pm-panel-${index}`}
        aria-selected={tab === index} tabIndex={tab === index ? 0 : -1} onClick={() => setTab(index)}>{label}{counts[index] && <span className="pm-count">{counts[index]}</span>}</button>)}
    </div>

    <div className="pm-layout">
      <div className="pm-main">
        {tab === 0 && <section role="tabpanel" id="pm-panel-0" aria-labelledby="pm-tab-0" className="pm-section">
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
                  <div className="pm-years"><span>2026</span><span>2027</span></div>
                  <div className="pm-months">{axis.map(m => <span key={m.index}>{m.label}</span>)}</div>
                </div>
              </div>
              {schedule.map((item, index) => {
                const g = ganttGeometry(item);
                const selected = index === selectedSchedule;
                return <button key={item.name} className={`pm-gantt-row${selected ? ' is-selected' : linked.includes(index) ? ' is-linked' : ''}`} aria-pressed={selected} onClick={() => setSelectedSchedule(index)}>
                  <span className="pm-gantt-name"><strong>{item.name}</strong>{linked.includes(index) && <Badge tone="sand">영향</Badge>}</span>
                  <span className="pm-gantt-track" aria-hidden="true">
                    <i className="pm-bar-baseline" style={g.baseline} />
                    {g.gap && <i className="pm-bar-gap" style={g.gap} />}
                    {g.forecast && <i className={`pm-bar-forecast${item.changed ? ' is-changed' : ''}`} style={g.forecast} />}
                    {g.milestone && <i className="pm-bar-milestone" style={g.milestone} />}
                    {g.unconfirmed && <i className="pm-bar-unconfirmed" style={g.unconfirmed} />}
                    {g.tag && <b className={`pm-bar-tag pm-tag--${g.tag.tone}`} style={{ left: g.tag.left }}>{g.tag.text}</b>}
                    <i className="pm-today" style={{ left: g.today }} />
                  </span>
                  <span className="peak-sr-only">{`기준 ${periodLabel(item.baseline)} · 현재 예상 ${item.forecast ? periodLabel(item.forecast) : '미확정'} · ${item.status}`}</span>
                </button>;
              })}
            </div>
          </div>
          <div className="pm-surface pm-table-scroll">
            <table className="pm-table pm-sched">
              <caption className="peak-sr-only">일정 목록</caption><colgroup><col style={{ width: '19.7%' }} /><col style={{ width: '15.5%' }} /><col style={{ width: '14.1%' }} /><col style={{ width: '14.1%' }} /><col style={{ width: '9.9%' }} /><col style={{ width: '12.7%' }} /><col style={{ width: '14%' }} /></colgroup>
              <thead><tr><th scope="col">일정</th><th scope="col">연결 근거</th><th scope="col">기준일</th><th scope="col">현재 예상일</th><th scope="col">실제일</th><th scope="col">담당</th><th scope="col">상태</th></tr></thead>
              <tbody>{schedule.map((item, index) => <tr key={item.name} className={index === selectedSchedule ? 'is-selected' : linked.includes(index) ? 'is-linked' : ''} onClick={() => setSelectedSchedule(index)}>
                <th scope="row">{item.name}</th><td className="muted">{item.basis}</td><td>{periodLabel(item.baseline)}</td><td>{item.forecast ? periodLabel(item.forecast) : '검토 필요'}</td>
                <td>{item.actual ?? '—'}</td><td>{item.owner}</td><td><Badge tone={scheduleTone(item.status)}>{item.status}</Badge></td></tr>)}</tbody>
            </table>
          </div>
          <div className="pm-panel pm-detail-grid">
            <div><small>선택한 일정</small><strong className="pm-detail-title">{row.name}</strong><span><Badge tone={scheduleTone(row.status)}>{row.status}</Badge></span></div>
            <div><small>선행조건</small><span>{row.precondition ?? '없음'}</span></div>
            <div><small>연결된 일정·자금</small><span>{row.links ?? '연결 일정 없음'}</span></div>
            <div><small>{`담당 · ${row.owner}`}</small>{row.evidence && <Button onClick={event => openPanel({ kind: 'evidence', key: row.evidence! }, event.currentTarget)}>근거 보기</Button>}</div>
          </div>
        </section>}

        {tab === 1 && <section role="tabpanel" id="pm-panel-1" aria-labelledby="pm-tab-1" className="pm-section">
          <div className="pm-section-head"><h2>위험·조치</h2><Button>위험 직접 등록</Button></div>
          <ul className="pm-surface pm-risk-list">{riskRows.map((item, index) => <li key={item.id}>
            <button aria-pressed={index === selectedRisk} onClick={() => setSelectedRisk(index)}>
              <span className="pm-risk-top"><strong>{item.title}</strong><Badge tone={item.tone}>{item.status}</Badge></span>
              <span className="muted">{`${item.source} · 담당 ${item.owner ?? '미지정'} · 기한 ${item.due ?? '미지정'}`}</span>
            </button></li>)}</ul>
          <div className="pm-surface pm-risk-detail">
            <div><small className="muted">{risk.source}</small><h3>{risk.title}</h3><Badge tone={risk.tone}>{risk.status}</Badge></div>
            <dl>
              <dt>원인 일정</dt><dd>{risk.cause}</dd><dt>연결 자금</dt><dd>{risk.fund}</dd><dt>영향</dt><dd>{risk.impact}</dd>
              <dt>담당 · 기한</dt><dd>{`${risk.owner ?? '미지정'} · ${risk.due ?? '미지정'}`}</dd>
            </dl>
            {risk.needsAssignment && <form className="pm-panel pm-assign" onSubmit={event => { event.preventDefault(); assign(); }}>
              <label>담당자<select value={form.owner} onChange={event => setForm({ ...form, owner: event.target.value })}>{riskOwners.map(owner => <option key={owner}>{owner}</option>)}</select></label>
              <label>대응 기한<input type="date" value={form.due} onChange={event => setForm({ ...form, due: event.target.value })} /></label>
              <Button kind="primary" type="submit" loading={saving} loadingLabel="지정 중…">담당·기한 지정</Button>
            </form>}
            <div className="actions">
              <Button onClick={() => { setSelectedSchedule(risk.schedule); setTab(0); }}>원인 일정 열기</Button>
              <Button onClick={() => { setSelectedMonth(4); setTab(2); }}>최신 경제성 보기</Button>
              {risk.evidence && <Button onClick={event => openPanel({ kind: 'evidence', key: risk.evidence! }, event.currentTarget)}>근거 보기</Button>}
            </div>
          </div>
        </section>}

        {tab === 2 && <section role="tabpanel" id="pm-panel-2" aria-labelledby="pm-tab-2" className="pm-section">
          <div className="pm-section-head">
            <div><h2>경제성·자금</h2><p className="muted">기준계획 · 확인 실적 · 최신 전망 비교 · 단위 억원 · 합성 예시</p></div>
            <Button kind="primary" disabled={recalculated} loading={calculating} loadingLabel="재계산 중…" onClick={recalculate}>최신 전망 재계산</Button>
          </div>
          {!recalculated && <p className="pm-stale" role="status"><strong>재계산 필요</strong> CH-01이 아직 반영되지 않아 아래 최신 전망과 월별 표는 변경 전 값입니다</p>}
          <div className="pm-surface pm-table-scroll">
            <table className="pm-table pm-forecast">
              <caption className="peak-sr-only">기준계획·확인 실적·최신 전망 비교 (억원)</caption>
              <thead><tr><th scope="col">항목</th><th scope="col">기준계획 v1</th><th scope="col">확인 실적</th><th scope="col">최신 전망</th><th scope="col">차이</th></tr></thead>
              <tbody>{forecast.map(item => <tr key={item.item}><th scope="row">{item.item}</th><td>{item.baseline}</td><td className="muted">{item.actual}</td>
                <td className={recalculated ? 'pm-strong' : 'pm-stale-value'}>{recalculated ? item.after : item.before}</td>
                <td>{recalculated && <Badge tone={deltaTone(item.delta)}>{item.delta}</Badge>}</td></tr>)}</tbody>
            </table>
          </div>
          <div className="pm-costs">{costs.map(cost => <div className="pm-panel" key={cost.label}><small>{cost.label}</small><strong>{cost.value}</strong><small>{cost.note}</small></div>)}</div>
          <div className="pm-surface pm-table-scroll">
            <table className="pm-table pm-months-table">
              <caption className="peak-sr-only">월별 자금 흐름 (억원)</caption>
              <thead><tr><th scope="col">월</th><th scope="col">사업비 지급</th><th scope="col">분양 수납</th><th scope="col">PF 인출</th><th scope="col">브릿지</th><th scope="col">월말 잔액</th><th scope="col"><span className="peak-sr-only">상태</span></th></tr></thead>
              <tbody>{months.map((item, index) => <tr key={item.month}
                className={[index === selectedMonth ? 'is-selected' : item.state === 'changed' || item.state === 'peak' ? 'is-linked' : '', item.state === 'peak' ? 'pm-strong' : ''].join(' ')}>
                <th scope="row"><button className="pm-row-button" aria-pressed={index === selectedMonth} onClick={() => setSelectedMonth(index)}>{item.month}</button></th>
                <td>{item.payment}</td><td>{item.receipt}</td><td>{item.pf}</td><td>{item.bridge}</td>
                <td className={item.balance.startsWith('−') ? 'pm-negative' : item.balance === '미산정' ? 'pm-warning' : ''}>{item.balance}</td>
                <td>{item.state && <Badge tone={item.state === 'missing' ? 'sand' : 'brown'}>{monthTag[item.state]}</Badge>}</td></tr>)}</tbody>
            </table>
          </div>
          <div className="pm-panel pm-why">
            <div><strong>{`${month.month} · 왜 달라졌나`}</strong><p>{monthExplanation(month, selectedMonth, recalculated)}</p>
              <small className="muted">{`입력 · 사업비 지급 ${month.payment} · 분양 수납 ${month.receipt} · PF 인출 ${month.pf} · 브릿지 ${month.bridge}`}</small></div>
            <Button onClick={event => openPanel({ kind: 'evidence', key: month.state === 'missing' ? 'actual' : 'ch01' }, event.currentTarget)}>입력·근거 열기</Button>
          </div>
        </section>}
      </div>

      <aside className="pm-rail" aria-label="변경 기록과 근거">
        {panel?.kind === 'evidence' && <section className="pm-surface pm-focus" aria-label="근거">
          <small className="pm-rail-label">근거</small><h3>{evidence[panel.key].title}</h3>
          <dl>{([['출처', 'source'], ['기준일', 'date'], ['판본', 'version'], ['사유', 'reason'], ['기록', 'record'], ['연결', 'links']] as const).map(([label, key]) => <div key={key}><dt>{label}</dt><dd>{evidence[panel.key][key]}</dd></div>)}</dl>
          <Button onClick={closePanel}>닫고 돌아가기</Button>
        </section>}
        {panel?.kind === 'decision' && <section className="pm-surface pm-focus" aria-label="당시 판단">
          <small className="pm-rail-label">{`당시 판단 · ${decisionAtRegistration.date}`}</small><h3>{decisionAtRegistration.title}</h3>
          <dl>{decisionAtRegistration.rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          <Button onClick={closePanel}>닫고 돌아가기</Button>
        </section>}
        {!panel && <>
          <section className="pm-surface pm-next"><small className="pm-rail-label">다음 조치</small>
            {nextActions.map(item => <div key={item.title}><strong>{item.title}</strong><small className="muted">{item.detail}</small></div>)}</section>
          <section className="pm-panel pm-history"><small className="pm-rail-label">변경 기록</small>
            <button onClick={event => openPanel({ kind: 'evidence', key: 'ch01' }, event.currentTarget)}><small className="muted">CH-01 · 2026-12-08 · 금융팀</small><strong>본PF 최초 인출 예상일 변경</strong><small className="muted">일정 2 · 위험 1 · 자금 1 영향</small></button>
            <div><small className="muted">{`${project.registeredAt} · ${project.owner}`}</small><strong>{`${project.baselineVersion} 등록`}</strong><small className="muted">판단 보고서에서 등록</small></div>
          </section>
        </>}
      </aside>
    </div>
  </div>;
}
