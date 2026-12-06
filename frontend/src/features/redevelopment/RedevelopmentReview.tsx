import { useEffect, useId, useRef, useState } from 'react';
import type { createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { StatusBadge } from '../../shared/ui/StatusBadge';
import { CashFlowTable } from '../finance/FinanceResults';
import { exactWon } from '../finance/money-format';
import { ContributionSimulationCard } from './ContributionSimulationCard';
import { viewMeta, type View } from './model';
import { isCurrentSimulationReply, type ContributionSimulationReply } from './simulation-contract';
import { studioD11 } from './studio-model';

const views: View[] = ['project', 'association', 'contractor', 'stage'];
const contextLabels = { site: 'Site', source: '원천 스냅샷', plan: 'Plan', scenario: 'Scenario', run: 'Run' };

export function Redevelopment({
  session,
  pendingInput,
  api,
}: {
  session: Session | null;
  pendingInput: boolean;
  api?: ReturnType<typeof createApiClient>;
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
  const { rows, result, relatedContract, context, rulePrimary } = studioD11(session, pendingInput, task);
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
      <p>사업 수지·조합 권리·시공사·정비 단계를 주체별로 검토합니다.</p>
    </div></div>
    <nav className="d11-perspectives" aria-label="업무 관점">{views.map(view =>
      <button key={view} type="button" aria-current={task === view ? 'page' : undefined} onClick={() => setTask(view)}>
        {view === 'contractor' ? '시공사' : viewMeta[view].label}
      </button>)}</nav>
    <div className="d11-workspace">
      <section className="d11-board" aria-label={viewMeta[task].label}>
        <h2>{viewMeta[task].question}</h2><p>{viewMeta[task].intro}</p>
        <div className="d11-field-list">
          {[...rows.filter(row => row.primary), ...rows.filter(row => !row.primary)].map(row =>
            <div key={row.id} className="d11-field" data-priority={row.primary ? 'primary' : 'supporting'}>
              <div className="d11-field__name"><span className="d11-overline">{row.subject}</span><h3>{row.label}</h3></div>
              <div className="d11-field__value">
                {row.id === 'F10' ? (
                  <ContributionSimulationCard
                    session={session}
                    pendingInput={pendingInput}
                    fallbackStatus={row.state.status}
                    fallbackNote={row.state.note}
                    api={api}
                    onReplyChange={setSimReply}
                  />
                ) : (
                  <>
                    <strong>{row.state.text}</strong><StatusBadge label={row.state.status}/>
                    <p>{row.state.note}</p>
                    {(row.id === 'F03' || (row.state.evidence?.length ?? 0) > 1) && row.state.evidence?.slice(0, row.id === 'F11' ? 2 : 1).map(fact =>
                      <p key={fact.key}>{fact.label}{fact.value ? ` · ${fact.value}` : ''} · {fact.status}</p>)}
                    {row.id === 'F05' && <p>
                      도급 계약금액 / 공사비 · {relatedContract.status} · {relatedContract.note}
                    </p>}
                  </>
                )}
              </div>
              <div className="d11-field-actions">
                <button type="button" className="d11-link" aria-label={`${row.label} 근거 보기`}
                  onClick={event => open(event.currentTarget, row.id)}>근거·범위 보기</button>
                {row.id === 'F05' && <button type="button" className="d11-link"
                  onClick={event => open(event.currentTarget, row.id, true)}>도급 계약금액 / 공사비</button>}
              </div>
            </div>)}
        </div>
      </section>
      <aside className="d11-aside">
        <span className="d11-overline">다음 확인</span><h2>{viewMeta[task].next}</h2>
        <div className="d11-alert" data-priority={rulePrimary ? 'primary' : 'supporting'}>
          <StatusBadge label="법적 적용 미판정"/><p>공식 적용성·권리 판정은 전문가와 원문으로 별도 확인합니다.</p>
        </div>
        <h3>현재 연결</h3>
        {context && <dl>{Object.entries(contextLabels).map(([key, label]) =>
          <div key={key}><dt>{label}</dt><dd>{context[key as keyof typeof contextLabels]}</dd></div>)}</dl>}
      </aside>
    </div>
    <dialog ref={dialog} className="d11-dialog" aria-labelledby={evidenceTitle}
      onCancel={event => { event.preventDefault(); close(); }}>
      {selected && evidence && <>
        <h2 id={evidenceTitle}>{item?.related ? '도급 계약금액 / 공사비' : selected.label}</h2>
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
        <button type="button" className="d11-secondary" onClick={close}>닫고 검토로 돌아가기</button>
      </>}
    </dialog>
  </section>;
}
