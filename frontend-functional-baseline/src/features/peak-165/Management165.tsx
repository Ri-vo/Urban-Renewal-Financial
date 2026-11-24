import type { ReactNode } from 'react';

/** Approved #165 MgA, MgA-Risk, MgA-Fund presentation. Data comes only from #170 API. */
export type ManagementTab165 = 'schedule' | 'risk' | 'fund';
export type Milestone165 = {
  id: string; name: string; category: string; baseline: string | null; forecast: string | null;
  actual: string | null; owner: string | null; status: string; predecessors: string[];
  evidence: string | null;
};
export type Risk165 = {
  id: string; cause: string; impact: string; status: string; owner: string | null; due: string | null;
  milestoneId: string | null; financeRef: string | null; mitigation: string | null;
};
export type Change165 = { id: string; title: string; reason: string; time: string };
export type Actual165 = { month: string; key: string; status: string; value: number | null };
export type ManagementData165 = {
  id: string; title: string; proposalId: string; baselineVersion: number; forecastVersion: number;
  owner: string | null; startDate: string;
  milestones: readonly Milestone165[]; risks: readonly Risk165[];
  changes: readonly Change165[]; actuals: readonly Actual165[];
};
const tabs: { id: ManagementTab165; label: string }[] = [
  { id: 'schedule', label: '일정·선행조건' }, { id: 'risk', label: '위험·조치' },
  { id: 'fund', label: '경제성·자금' },
];
function label(v: string | null | undefined) { return v ?? '미확인'; }
function monthIndex(date: string | null, months: readonly string[]) {
  return date ? months.indexOf(date.slice(0,7)) : -1;
}

export function Management165({
  project, tab, onTab, months, selectedMilestone, onMilestone, selectedRisk, onRisk,
  riskOwner, onRiskOwner, riskDue, onRiskDue, onSaveRisk, saving,
  selectedMonth, onMonth, message, onHome, onAtlas, onJudgment,
  evidence,
}: {
  project: ManagementData165;
  tab: ManagementTab165;
  onTab: (next: ManagementTab165) => void;
  months: readonly string[];
  selectedMilestone: string | null;
  onMilestone: (id: string) => void;
  selectedRisk: string | null;
  onRisk: (id: string) => void;
  riskOwner: string; onRiskOwner: (v: string) => void;
  riskDue: string; onRiskDue: (v: string) => void;
  onSaveRisk: () => void; saving: boolean;
  selectedMonth: string | null; onMonth: (m: string) => void;
  message: string; onHome: () => void; onAtlas?: () => void; onJudgment?: () => void;
  evidence?: ReactNode;
}) {
  const milestone = project.milestones.find(item => item.id === selectedMilestone) ?? project.milestones[0] ?? null;
  const risk = project.risks.find(item => item.id === selectedRisk) ?? project.risks[0] ?? null;
  const monthValues = [...new Set(project.actuals.map(item => item.month))].sort();
  const showTab = (id: ManagementTab165) => tab === id;
  const dependencies = (item: Milestone165) => item.predecessors.map(id => project.milestones.find(m => m.id === id)?.name ?? id).join(', ') || '없음';
  const openMilestone = (id: string | null) => { if (id) { onMilestone(id); onTab('schedule'); } };
  return <div className="v165-management">
    <header className="v165-management-header">
      <h1>정비 사업 관리</h1>
      <h2>{project.title}</h2>
      <div className="v165-management-metadata">
        <span className="v165-badge brown">기준계획 v{project.baselineVersion}</span>
        <span>관리 시작일 · {project.startDate}</span>
        <span>책임자 · {label(project.owner)}</span>
        <span>원래 제안 · {project.proposalId}</span>
      </div>
      <div className="v165-management-buttons">
        <button type="button" className="v165-button secondary" onClick={onHome}>업무 홈</button>
        <button type="button" className="v165-button secondary" disabled={!onAtlas} onClick={onAtlas}>사업지 지도 열기</button>
        <button type="button" className="v165-button secondary" disabled={!onJudgment} onClick={onJudgment}>당시 판단 다시 열기</button>
      </div>
    </header>
    <div className="v165-management-tabs" role="tablist" aria-label="사업 관리 영역">
      {tabs.map(item => <button key={item.id} role="tab" type="button" aria-selected={tab === item.id}
        onClick={() => onTab(item.id)}>{item.label}</button>)}
    </div>
    <div className="v165-management-grid">
      <div className="v165-management-primary">
        {showTab('schedule') && <section className="v165-management-schedule">
          <header><h2>일정·선행조건</h2><p>일정을 누르면 연결된 일정이 함께 표시됩니다</p></header>
          {project.milestones.length ? <>
            <div className="v165-surface v165-management-gantt" role="region" aria-label="일정 날짜 및 변경" tabIndex={0}>
              <div className="v165-management-gantt-row v165-gantt-heading">
                <strong>일정</strong><div className="v165-gantt-months" style={{ gridTemplateColumns: 'repeat(' + months.length + ',minmax(36px,1fr))' }}>
                  {months.map(month => <small key={month}>{month}</small>)}
                </div>
              </div>
              {project.milestones.map(item => {
                const b = monthIndex(item.baseline, months);
                const f = monthIndex(item.forecast, months);
                return <button type="button" className="v165-management-gantt-row" key={item.id}
                  aria-pressed={milestone?.id === item.id} onClick={() => onMilestone(item.id)}>
                  <span><strong>{item.name}</strong><small>{item.category}</small></span>
                  <span className="v165-gantt-track" style={{ gridTemplateColumns: 'repeat(' + months.length + ',minmax(36px,1fr))' }}>
                    {months.map((month,i) => <span key={month} className="v165-gantt-cell">
                      {i === b && <i className="baseline" title={'기준일 ' + item.baseline} />}
                      {i === f && <i className="forecast" title={'예상일 ' + item.forecast} />}
                      {item.actual?.startsWith(month) && <i className="actual" title={'실제일 ' + item.actual} />}
                    </span>)}
                    {b >= 0 && f >= 0 && b !== f && <span className="v165-gantt-change-span"
                      style={{ gridColumn: (Math.min(b,f)+1) + ' / ' + (Math.max(b,f)+2) }}
                      title="기준일과 예상일의 차이 · 공정 기간이 아님" />}
                  </span>
                </button>;
              })}
              <p className="v165-muted">표식과 연결선은 날짜의 차이만 나타냅니다. 기간 데이터가 없어 공사 지속 기간은 표시하지 않습니다.</p>
            </div>
            <div className="v165-surface v165-management-table"><table><thead><tr>
              <th>일정</th><th>연결 근거</th><th>기준일</th><th>현재 예상일</th><th>실제일</th><th>담당</th><th>상태</th>
            </tr></thead><tbody>{project.milestones.map(item => <tr key={item.id} className={item.id===milestone?.id?'selected':''}
              onClick={() => onMilestone(item.id)}><th>{item.name}</th><td>{dependencies(item)}</td>
              <td>{label(item.baseline)}</td><td>{label(item.forecast)}</td><td>{label(item.actual)}</td>
              <td>{label(item.owner)}</td><td>{item.status}</td></tr>)}</tbody></table></div>
            {milestone && <div className="v165-panel v165-management-milestone-detail">
              <div><small>선택 일정</small><strong>{milestone.name}</strong></div>
              <div><small>선행조건</small><span>{dependencies(milestone)}</span></div>
              <div><small>기준 / 전망</small><span>{label(milestone.baseline)} / {label(milestone.forecast)}</span></div>
              <div><small>담당 · 근거</small><span>{label(milestone.owner)} · {label(milestone.evidence)}</span></div>
            </div>}
          </> : <p className="v165-surface v165-empty">등록된 일정이 없습니다 · 기준일과 예상일을 추정하지 않습니다</p>}
        </section>}
        {showTab('risk') && <section className="v165-management-risk">
          <header><h2>위험·조치</h2><button type="button" className="v165-button secondary" disabled title="업무 위험 등록 API 화면 미연결">위험 직접 등록</button></header>
          {project.risks.length ? <>
            <div className="v165-surface v165-management-risk-list">{project.risks.map(item =>
              <button type="button" key={item.id} aria-pressed={risk?.id===item.id} onClick={() => onRisk(item.id)}>
                <strong>{item.cause}</strong><small>{item.status} · 담당 {label(item.owner)} · 기한 {label(item.due)}</small>
              </button>)}</div>
            {risk && <div className="v165-surface v165-management-risk-detail">
              <small>선택 위험 상세</small><h3>{risk.cause}</h3>
              <dl><div><dt>영향</dt><dd>{risk.impact}</dd></div>
                <div><dt>대응</dt><dd>{label(risk.mitigation)}</dd></div>
                <div><dt>연결 금융</dt><dd>{label(risk.financeRef)}</dd></div>
                <div><dt>상태</dt><dd>{risk.status}</dd></div>
              </dl>
              <div className="v165-management-risk-assignment">
                <label>담당자<input value={riskOwner} maxLength={120} onChange={event => onRiskOwner(event.currentTarget.value)} /></label>
                <label>대응 기한<input type="date" value={riskDue} onChange={event => onRiskDue(event.currentTarget.value)} /></label>
                <button type="button" className="v165-button primary" disabled={saving || !riskOwner.trim()} onClick={onSaveRisk}>담당·기한 지정</button>
              </div>
              <div className="v165-management-buttons">
                <button type="button" className="v165-button secondary" disabled={!risk.milestoneId}
                  onClick={() => openMilestone(risk.milestoneId)}>원인 일정 열기</button>
                <button type="button" className="v165-button secondary" onClick={() => onTab('fund')}>최신 경제성 보기</button>
              </div>
            </div>}
          </> : <p className="v165-surface v165-empty">등록된 사업관리 위험이 없습니다</p>}
        </section>}
        {showTab('fund') && <section className="v165-management-fund">
          <header><div><h2>경제성·자금</h2><p>기준계획·확인 실적·최신 전망을 구분합니다</p></div>
            <button type="button" className="v165-button primary" disabled title="판본·입력모델 결속이 확인된 계산 계약 필요">최신 전망 재계산</button></header>
          <p className="v165-warning">현재 계산 결과가 연결되지 않았습니다. 실제 PF 한도·월별 전망을 임의로 표시하지 않습니다.</p>
          <div className="v165-surface v165-management-table"><table><thead><tr>
            <th>항목</th><th>기준계획 v{project.baselineVersion}</th><th>확인 실적</th><th>최신 전망</th><th>차이</th>
          </tr></thead><tbody>{['사업손익','최초 부족월','최대 차입잔액','PF 한도 초과 부족액','금융비용'].map(name =>
            <tr key={name}><th>{name}</th><td>미산정</td><td>미산정</td><td>미산정</td><td>미산정</td></tr>)}</tbody></table></div>
          <div className="v165-management-costs">{['총 사업비','계약 확정액','실지급액','앞으로 예상 비용','완료 예상 총사업비'].map(name =>
            <div className="v165-panel" key={name}><small>{name}</small><strong>미산정</strong></div>)}</div>
          <h3>월별 사업비·자금 흐름</h3>
          <div className="v165-surface v165-management-table"><table><thead><tr>
            <th>월</th><th>사업비 지급</th><th>분양 수납</th><th>PF 인출</th><th>브릿지</th><th>월말 잔액</th><th>근거</th>
          </tr></thead><tbody>{monthValues.map(month => <tr key={month} className={month===selectedMonth?'selected':''}
            onClick={() => onMonth(month)}><th>{month}</th>
            <td>미산정</td><td>미산정</td><td>미산정</td><td>미산정</td><td>미산정</td>
            <td>입력 상태 확인</td></tr>)}
          </tbody></table></div>
          <details className="v165-surface v165-management-actuals"><summary>실제 등록된 월별 실적 항목·상태·금액</summary>
            {project.actuals.length ? <div className="v165-management-table"><table><thead><tr><th>월</th><th>항목</th><th>상태</th><th>금액</th></tr></thead>
              <tbody>{project.actuals.map(item => <tr key={item.month + ':' + item.key}>
                <td>{item.month}</td><td>{item.key}</td><td>{item.status}</td>
                <td>{item.status === 'confirmed' && item.value !== null ? item.value.toLocaleString('ko-KR')+'원' : '미확인'}</td>
              </tr>)}</tbody></table></div> : <p>등록된 실적 없음</p>}
          </details>
        </section>}
      </div>
      <aside className="v165-management-aside" aria-label="변경 기록과 근거">
        <section className="v165-surface"><h3>다음 조치</h3>
          <p>담당 미지정 위험 {project.risks.filter(item => !item.owner).length}건</p>
          <p>일정 근거 미제공 {project.milestones.filter(item => !item.evidence).length}건</p>
          <small>업무 완료 판정이나 총 미처리 변경 건수는 아닙니다</small>
        </section>
        <section className="v165-surface"><h3>변경 기록</h3>
          {project.changes.length ? <ul>{project.changes.slice().reverse().slice(0,30).map(change =>
            <li key={change.id}><strong>{change.title}</strong><span>{change.reason}</span>
              <small>{change.time}</small></li>)}</ul> : <p>조회된 변경 기록이 없습니다</p>}
          {evidence}
        </section>
      </aside>
    </div>
    {message && <p className="v165-warning" role="status">{message}</p>}
  </div>;
}
