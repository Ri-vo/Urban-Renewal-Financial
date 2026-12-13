import { useEffect, useId, useRef, useState } from 'react';
import type { createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { CashFlowTable } from '../finance/FinanceResults';
import { exactWon } from '../finance/money-format';
import { ContributionSimulationCard } from './ContributionSimulationCard';
import type { View } from './model';
import { isCurrentSimulationReply, type ContributionSimulationReply } from './simulation-contract';
import { studioD11 } from './studio-model';

const views: View[] = ['project', 'association', 'contractor', 'stage'];
const labels: Record<View, string> = { project: '사업 수지', association: '조합·권리', contractor: '시공사', stage: '추진 현황' };
const headings: Record<View, string> = { project: '사업 수지 검토', association: '조합 권리 및 분담금 검토', contractor: '시공사 계약 검토', stage: '사업 추진 현황' };
const rowLabels: Record<string, string> = {
  F04: '일반분양 수입', F05: '직접공사비', F06: '최대 월말 자금 부족액', F03: '개발 계획 물량',
  F08: '종후자산 추산·평가액', F09: '공식 비례율', F12: '도급 계약금액 / 공사비',
};
const icons: Record<string, string> = { F04: 'M3 18V11h4v7m3 0V6h4v12m3 0V3h4v15M2 21h20', F05: 'M3 21h18M7 21V3h3v18M3 7h18M16 7v7h3v-3', F06: 'M3 5h18v14H3zM7 9l3 6 2-4 2 4 3-6M6 12h12', F03: 'm12 3 10 6-10 6L2 9zM2 13l10 6 10-6M2 17l10 6 10-6' };

export function Redevelopment({
  session,
  pendingInput,
  api,
  onOpenCalculation,
}: {
  session: Session | null;
  pendingInput: boolean;
  api?: ReturnType<typeof createApiClient>;
  onOpenCalculation?: () => void;
}) {
  const [task, setTask] = useState<View>('project');
  const [item, setItem] = useState<{ id: string; related: boolean; context: string } | null>(null);
  const [simReply, setSimReply] = useState<ContributionSimulationReply | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const historyEntry = useRef(false);
  const returning = useRef(false);
  const title = useId();
  const evidenceTitle = useId();
  const { rows, result, relatedContract } = studioD11(session, pendingInput, task);
  const visibleRows = rows.filter(row => row.id !== 'F01');
  const staleRows = visibleRows.filter(row => row.state.status === '이전 판본');
  const showRecalculation = task === 'project' && staleRows.length > 0 &&
    staleRows.every(row => row.state.note === '현재 조건으로 다시 계산하세요.');
  const simulationRow = visibleRows.find(row => row.id === 'F10');
  const contractRow = visibleRows.find(row => row.id === 'F12');
  const stageFacts = visibleRows.find(row => row.id === 'F02')?.state.evidence ?? [];
  const stageSummary = [
    { label: '사업 유형', facts: stageFacts.filter(f => /사업.?유형/.test(f.label)) },
    { label: '사업 단계', facts: stageFacts.filter(f => /사업.?단계|추진.?단계/.test(f.label)) },
  ];
  const listRows = visibleRows.filter(row => row.id !== 'F10' && row.id !== 'F12');
  function displayValue(row: typeof visibleRows[number]) {
    return row.state.status === '미확인' ? '미확인' : row.state.status === '이전 판본' && showRecalculation ? '—' : row.state.text;
  }
  const contextKey = JSON.stringify([session?.session_id, session?.event_version, session?.view.snapshot_id,
    session?.view.request_sequence, session?.view.calculation_state, pendingInput]);
  const evidenceIsCurrent = item?.context === contextKey;
  const selected = rows.find(row => row.id === item?.id);
  const evidence = evidenceIsCurrent ? (item?.related ? relatedContract : selected?.state) : {
    text: '표시 보류', status: '이전 판본', note: '현재 연결을 확인한 뒤 근거를 다시 여세요.', evidence: undefined,
  };

  function restore() {
    historyEntry.current = false;
    returning.current = false;
    dialog.current?.close();
    setItem(null);
    opener.current?.focus();
  }

  useEffect(() => {
    if (item && dialog.current && !dialog.current.open) dialog.current.showModal();
  }, [item]);

  useEffect(() => {
    function back() {
      if (historyEntry.current) restore();
    }
    window.addEventListener('popstate', back);
    return () => window.removeEventListener('popstate', back);
  }, []);

  function open(button: HTMLButtonElement, id: string, related = false) {
    opener.current = button;
    try {
      window.history.pushState(window.history.state, '');
      historyEntry.current = true;
    } catch {
      historyEntry.current = false;
    }
    setItem({ id, related, context: contextKey });
  }

  function close() {
    if (!historyEntry.current) {
      restore();
    } else if (!returning.current) {
      returning.current = true;
      window.history.back();
    }
  }

  return <section className="d13-app d13-product d11-app d11-studio" aria-labelledby={title}>
    <div className="d11-heading"><div>
      <p className="d11-breadcrumb">Deal Studio / Redevelopment</p>
      <h2 id={title}>정비사업 검토</h2>
      <p>사업 수지, 조합원 부담, 시공사 수주 조건 및 사업 추진 현황을 검토합니다.</p>
    </div></div>
    <nav className="d11-perspectives" aria-label="업무 관점">{views.map(view =>
      <button key={view} type="button" aria-current={task === view ? 'page' : undefined} onClick={() => setTask(view)}>
        {labels[view]}
      </button>)}</nav>
    <div className="d11-workspace">
      <section className="d11-board" aria-label={labels[task]}>
        <h2>{headings[task]}</h2>
        {showRecalculation && <div className="d11-recalculate" role="status">
          <span>현재 조건으로 재산정이 필요합니다.</span>
          {onOpenCalculation && <button type="button" className="d11-primary" onClick={onOpenCalculation}>산정 조건 확인 ↗</button>}
        </div>}
        {simulationRow && <section className="d11-feature">
          <div className="d11-feature-heading"><h3>권리가액·분담금 시뮬레이션</h3>
            <button type="button" className="d11-link d11-evidence-action" onClick={event => open(event.currentTarget, simulationRow.id)}>상세 근거 <span aria-hidden="true">›</span></button>
          </div>
          <ContributionSimulationCard session={session} pendingInput={pendingInput} fallbackStatus={simulationRow.state.status}
            fallbackNote={simulationRow.state.note} api={api} onReplyChange={setSimReply}/>
          {simulationRow.state.status === '이전 판본' && onOpenCalculation && <button type="button" className="d11-link d11-evidence-action" onClick={onOpenCalculation}>산정 조건 확인 ↗</button>}
        </section>}
        {contractRow && <section className="d11-feature">
          <div className="d11-feature-heading"><h3>도급 계약금액 / 공사비</h3>
            <button type="button" className="d11-link d11-evidence-action" onClick={event => open(event.currentTarget, contractRow.id)}>상세 근거 <span aria-hidden="true">›</span></button>
          </div>
          <div className="d11-highlight"><strong>{displayValue(contractRow)}</strong>
            {contractRow.state.status !== '미확인' && <StatusBadge label={contractRow.state.status}/>}
            {contractRow.state.evidence?.filter(fact => fact.value).map(fact => <div key={fact.key} className="d11-contract-fact"><span>{fact.label}</span><b>{fact.value}</b><small>{fact.status}{fact.asOf ? ' · ' + fact.asOf : ''}</small></div>)}
          </div>
        </section>}
        {task === 'stage' && <div className="d11-stage-summary">{stageSummary.map(metric => <div className="d11-highlight" key={metric.label}>
          <span>{metric.label}</span>
          {metric.facts.length ? metric.facts.map(fact => <div key={fact.key}><strong>{fact.value ?? '미확인'}</strong><small>{fact.status}{fact.asOf ? ' · ' + fact.asOf : ''}</small></div>) : <strong>미확인</strong>}
        </div>)}</div>}
        {task === 'association' && <h3 className="d11-group-label">공식 자료</h3>}
        {listRows.length > 0 && <div className="d11-field-list">
          {[...listRows.filter(row => row.primary), ...listRows.filter(row => !row.primary)].map(row =>
            <div key={row.id} className="d11-field" data-priority={row.primary ? 'primary' : 'supporting'}>
              <div className="d11-field__name"><h3>
                {icons[row.id] && <span className="d11-field-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d={icons[row.id]}/></svg></span>}
                {rowLabels[row.id] ?? row.label}{row.id === 'F05' && <span className="d11-estimate">추정</span>}</h3></div>
              <div className="d11-field__value">
                <strong className={row.state.status === '미확인' || row.state.status === '이전 판본' ? 'd11-muted-value' : undefined}>{displayValue(row)}</strong>
                {row.state.status !== '미확인' && !(showRecalculation && row.state.status === '이전 판본') && <StatusBadge label={row.state.status}/>}
                {row.id === 'F02' && row.state.evidence?.filter(fact => !stageSummary.some(metric => metric.facts.includes(fact))).map(fact =>
                  <p key={fact.key}>{fact.label}{fact.value ? ` · ${fact.value}` : ''} · {fact.status}</p>)}
              </div>
              <div className="d11-field-actions">
                <button type="button" className="d11-link d11-evidence-action" aria-label={`${rowLabels[row.id] ?? row.label} 근거 보기`}
                  onClick={event => open(event.currentTarget, row.id)}>상세 근거 <span aria-hidden="true">›</span></button>
                {row.id === 'F05' && <button type="button" className="d11-link d11-evidence-action"
                  onClick={event => open(event.currentTarget, row.id, true)}>도급 계약 정보 ↗</button>}
              </div>
            </div>)}
        </div>}
        {(task === 'association' || task === 'stage') && <p className="d11-legal-note">공식 적용성·권리 판정은 전문가와 원문으로 별도 확인합니다.</p>}
      </section>

    </div>
    <dialog ref={dialog} className="d11-dialog" aria-labelledby={evidenceTitle}
      onCancel={event => { event.preventDefault(); close(); }}>
      {selected && evidence && <>
        <div className="d11-dialog-heading">
          <h2 id={evidenceTitle}>{item?.related ? '도급 계약금액 / 공사비' : (rowLabels[selected.id] ?? selected.label)}</h2>
          <button type="button" className="d11-dialog-close" aria-label="닫기" onClick={close}>
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>
          </button>
        </div>
        <StatusBadge label={evidence.status}/><p>{evidence.note}</p>
        <p>{evidence.text}</p>
        {(evidence.asOf || evidence.coverage) && <dl>
          {evidence.asOf && <div><dt>기준일</dt><dd>{evidence.asOf}</dd></div>}
          {evidence.coverage && <div><dt>범위</dt><dd>{evidence.coverage}</dd></div>}
        </dl>}
        {!!evidence.evidence?.length && <dl className="cv-project-facts">{evidence.evidence.map(fact =>
          <div key={fact.key}>
            <dt>{fact.label}</dt><dd>
              {fact.value && <strong>{fact.value}</strong>}
              <p>{fact.status}{fact.sources.length > 0 && ` · ${fact.asOf ?? '기준일 미확인'}`}</p>
              {fact.scope && <p>{fact.scope}</p>}{fact.note && <p>{fact.note}</p>}
              {fact.sources.map(source => <p key={source.label}>{source.url
                ? <a href={source.url} target="_blank" rel="noopener noreferrer">{source.label}</a> : source.label}</p>)}
            </dd>
          </div>)}</dl>}
        {selected.id === 'F06' && evidenceIsCurrent && result && <CashFlowTable periods={result.periods}/>}
        {selected.id === 'F10' && evidenceIsCurrent && isCurrentSimulationReply(simReply, session, pendingInput) && simReply?.simulation?.outputs && (
          <dl className="cv-project-facts">
            <div><dt>조합원 분양가</dt><dd><strong>{exactWon(simReply.simulation.outputs.association_member_sale_price_krw)}</strong></dd></div>
            <div><dt>조합원 분양수입</dt><dd><strong>{exactWon(simReply.simulation.outputs.association_member_sale_revenue_krw)}</strong></dd></div>
            <div><dt>추정 총수입</dt><dd><strong>{exactWon(simReply.simulation.outputs.estimated_total_revenue_krw)}</strong></dd></div>
            <div><dt>추정 총사업비</dt><dd><strong>{exactWon(simReply.simulation.outputs.estimated_total_project_cost_krw)}</strong></dd></div>
            <div><dt>추정 비례율</dt><dd><strong>{simReply.simulation.outputs.estimated_proportional_rate_pct}%</strong></dd></div>
            <div><dt>추정 권리가액</dt><dd><strong>{exactWon(simReply.simulation.outputs.estimated_rights_value_krw)}</strong></dd></div>
            <div><dt>추정 분담금</dt><dd><strong>{exactWon(simReply.simulation.outputs.estimated_member_contribution_krw)}</strong></dd></div>
          </dl>
        )}
      </>}
    </dialog>
  </section>;
}
