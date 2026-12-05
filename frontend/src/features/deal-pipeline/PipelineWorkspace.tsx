import { useCallback, useEffect, useRef, useState } from 'react';
import type { ComponentType } from 'react';
import type { Comparison, ReviewRequest, Session } from '../../contracts';
import type { TimingReply } from '../scenario-comparison/sales-timing-contract';
import { reviewState } from '../../state';
import { addDeal, draftKey, emptyPipeline, identityFromSession, identityStatus, readPipeline, savePipeline, proposalRunNotice, readProposalRuns, recordProposalRun, reviewSwitchDecision, setAsideProposalRuns, siteReference, siteReferences, updateDeal, withBoundDraft } from './pipeline';
import type { DealCase, Pipeline } from './pipeline';
import { ProposalMatrix } from './ProposalMatrix';
import type { DealSourceReview } from './pipeline-matrix';
import { proposalOverview } from './proposal-overview';
import { PageHeading, useWorkspace } from '../../shared/design/WorkspaceShell';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { readProposalNote, saveProposalNote } from './proposal-note';
import { CvModal } from '../../shared/ui/CvModal';
import type { RestoreCarry } from '../finance/restore-carry';

export interface LiveReview {
  session: Session;
  pendingReverse?: Map<string, Session[]>;
  pair: { reply: Comparison; baseline: Session } | null;
  lastRun: Session | null;
  baseline: ReviewRequest | null;
  screeningTemplate: Session['view'] | null;
  needsRefresh: boolean;
  timing?: TimingReply | null;
  decisionInherited: boolean;
  /** 복원 때 일시 장애로 미확인이 된 근거의 원본(#317 후속). 탭 저장본에만 쓴다. */
  restoreCarry?: RestoreCarry | null;
}
export interface ReviewWorkspaceProps {
  proposalId?: string;
  memoRevision?: number;
  entryRequest?: { mode: 'candidate' | 'assumed'; sequence: number };
  onEntryHandled?: () => void;
  independent?: boolean;
  onOpenIndependent?: () => void;
  onOpenCandidate?: () => void;
  draftStorageKey?: string;
  caseLabel?: string;
  manualCase?: boolean;
  onCapture?: (live: LiveReview, rawDraft: string, entryMode: 'candidate' | 'assumed') => boolean;
  liveReview?: LiveReview;
  retainLiveReview?: (live: LiveReview) => void;
  onBusyChange?: (busy: boolean) => void;
  /** Reports edits held only in the Review's editors; a Review remount would drop them. */
  onUnappliedChange?: (unapplied: boolean) => void;
  onDraftSaved?: () => void;
}
const independentDraftKey = 'peak:independent-review:inputs';
const workspaceModeKey = 'peak:workspace-mode';

// Adding a manual proposal also makes it active, so it switches the Review like opening one.
type ReviewSwitch = { deal: DealCase } | { mode: 'candidate' | 'assumed' } | { add: DealCase; form: HTMLFormElement };
const decisionTone: Record<string, string> = { '관리 사업 연결': 'cv-b-brown', '검토 계속': 'cv-b-brown', '조건 수정': 'cv-b-sand', '보류': 'cv-b-sand', '미선택': 'cv-b-muted', '보관됨': 'cv-b-muted', '확인 불가': 'cv-b-error' };
export function PipelineWorkspace({ Review }: { Review: ComponentType<ReviewWorkspaceProps> }) {
  const { page, navigate, management, originProposalId } = useWorkspace();
  const [homeTab, setHomeTab] = useState<'start' | 'existing'>('start');
  const [search, setSearch] = useState('');
  const [loaded] = useState(() => {
    try { return readPipeline(sessionStorage); }
    catch { return { value: emptyPipeline(), warning: '탭 저장 접근 실패 · 현재 화면에서만 유지' }; }
  });
  const [pipeline, setPipeline] = useState(loaded.value);
  const [independent, setIndependent] = useState(() => {
    try { return !loaded.value.activeId && sessionStorage.getItem(workspaceModeKey) === 'independent'; }
    catch { return false; }
  });
  const [identityIssues, setIdentityIssues] = useState(() => new Map<string, string>());
  const liveReviews = useRef(new Map<string, LiveReview>());
  const [message, setMessage] = useState(loaded.warning);
  const [busy, setBusy] = useState(false);
  const [unapplied, setUnapplied] = useState(false);
  const [pendingSwitch, setPendingSwitch] = useState<ReviewSwitch | null>(null);
  const [, setDraftRevision] = useState(0);
  const onDraftSaved = useCallback(() => setDraftRevision(value => value + 1), []);
  const [memoRevision, setMemoRevision] = useState(0);
  function readMemo(id: string) {
    try { return readProposalNote(sessionStorage, id).note; }
    catch { return ''; }
  }
  function saveMemo(id: string, note: string) {
    try {
      saveProposalNote(sessionStorage, id, note);
      setMemoRevision(value => value + 1);
      setMessage('');
    } catch { setMessage('메모 저장 실패 · 입력을 유지했습니다.'); }
  }
  const [showArchived, setShowArchived] = useState(false);
  const [entryRequest, setEntryRequest] = useState<ReviewWorkspaceProps['entryRequest']>();
  const proposalName = useRef<HTMLInputElement>(null);
  const detailHeadingRef = useRef<HTMLHeadingElement>(null);
  const archiveToggleRef = useRef<HTMLButtonElement>(null);
  const pendingArchiveFocus = useRef(false);
  const pendingDetailFocus = useRef<string | null>(null);
  const cases = pipeline.cases.map(deal => {
    try { return withBoundDraft(deal, sessionStorage.getItem(draftKey(deal.local_deal_id))); }
    catch { return withBoundDraft(deal, null); }
  });
  const overviews = new Map(cases.map(deal => [deal.local_deal_id,
    proposalOverview({ getItem: key => sessionStorage.getItem(key) }, deal.local_deal_id)] as const));
  const heldCount = Array.from(overviews.values()).some(item => item.state === 'unavailable')
    ? null : Array.from(overviews.values()).filter(item => item.decisionCode === 'hold').length;
  const active = cases.find(deal => deal.local_deal_id === pipeline.activeId);
  const referenceCases = cases.map(deal => {
    const issue = identityIssues.get(deal.local_deal_id);
    return deal.identity && issue ? { ...deal, identity: null, identityReason: issue + ' · 별도 관리' } : deal;
  });
  const activeReference = referenceCases.find(deal => deal.local_deal_id === active?.local_deal_id);
  function recordSourceReviews(reviews: DealSourceReview[]) {
    setIdentityIssues(previous => {
      const next = new Map(previous);
      for (const { deal, source } of reviews) {
        const issue = source.state === 'available' ? source.identityIssue : source.reason;
        if (issue) next.set(deal.local_deal_id, issue);
        else next.delete(deal.local_deal_id);
      }
      return next;
    });
  }
  function commit(next: Pipeline) {
    if (loaded.warning) { setMessage(loaded.warning); return false; }
    try {
      savePipeline(sessionStorage, next);
      setPipeline(next);
      setMessage('');
      return true;
    } catch {
      setMessage('탭 저장 실패 · 기존 제안·현재 검토·입력 유지, 다시 시도하세요.');
      return false;
    }
  }
  function register(deal: DealCase, rawDraft?: string) {
    try {
      const next = addDeal(pipeline, deal);
      // Draft is input-only and has its own case key; registry never stores Run/Delta.
      if (rawDraft) {
        const draft = reviewState.restoreInputs(rawDraft);
        if (!draft) throw Error('invalid_draft');
        if (loaded.warning) throw Error('storage_version');
        sessionStorage.setItem(draftKey(deal.local_deal_id), reviewState.saveInputs(draft));
      }
      const registered = commit(next);
      if (!registered && rawDraft) sessionStorage.removeItem(draftKey(deal.local_deal_id));
      return registered;
    } catch { setMessage('제안 입력 저장 실패 · 기존 제안·현재 검토 유지'); return false; }
  }
  function capture(live: LiveReview, rawDraft: string, entryMode: 'candidate' | 'assumed') {
    const { session } = live;
    const name = session.view.source.records?.find(row => row.site_id === session.view.mapping.site_id)?.fields.site_name?.value;
    const id = crypto.randomUUID();
    const evidence = identityFromSession(session);
    const registered = register({ local_deal_id: id, display_name: entryMode === 'assumed' ? '가정 경제성 검토' : typeof name === 'string' ? name : session.view.mapping.site_id,
      entry_origin: entryMode === 'assumed' ? 'manual_proposal' : 'atlas', provenance: JSON.stringify({ mode: session.view.mode, state: session.view.source_state,
        snapshot: session.view.snapshot_id, source_version: session.view.source.source_version }),
      official_id_hint: '', lifecycle: 'active', created_at: new Date().toISOString(), ...evidence }, rawDraft);
    if (!registered) return false;
    // The saved proposal exclusively owns this live review, independently of official identity.
    liveReviews.current.set(id, live);
    // The proposal is saved either way; a failed history write is reported on Home, not hidden as an empty history.
    const runNotice = proposalRunNotice(recordProposalRun(sessionStorage, id, session));
    if (runNotice) setMessage('제안 보관 완료 · ' + runNotice);
    liveReviews.current.delete(reviewId);
    return true;
  }
  const reviewId = active?.local_deal_id ?? (independent ? 'independent-review' : 'legacy-review');
  function openReview(mode: 'candidate' | 'assumed', resume = false) {
    if (active && !commit({ ...pipeline, activeId: null })) return;
    const nextIndependent = mode === 'assumed';
    setIndependent(nextIndependent);
    try { sessionStorage.setItem(workspaceModeKey, nextIndependent ? 'independent' : 'candidate'); }
    catch { /* Mode can still be changed in memory. */ }
    setEntryRequest(value => ({ mode, sequence: (value?.sequence ?? 0) + 1 }));
    navigate(nextIndependent || (resume && liveReviews.current.has('legacy-review')) ? 'finance' : 'atlas');
  }
  useEffect(() => {
    if (active && pendingDetailFocus.current === active.local_deal_id) {
      detailHeadingRef.current?.focus();
      pendingDetailFocus.current = null;
    }
  }, [active?.local_deal_id, homeTab]);
  useEffect(() => {
    if (pendingArchiveFocus.current) {
      archiveToggleRef.current?.focus();
      pendingArchiveFocus.current = false;
    }
  }, [pipeline]);
  function changeArchiveState(deal: DealCase) {
    const archiving = deal.lifecycle === 'active';
    pendingArchiveFocus.current = true;
    if (!commit(updateDeal(pipeline, deal.local_deal_id, { lifecycle: archiving ? 'archived' : 'active' }))) pendingArchiveFocus.current = false;
  }
  function openDeal(deal: DealCase) {
    pendingDetailFocus.current = deal.local_deal_id;
    if (!commit({ ...pipeline, activeId: deal.local_deal_id })) {
      pendingDetailFocus.current = null;
      setMessage('제안 선택을 저장하지 못했습니다. 사업관리로 돌아가 등록 당시 읽기 전용 근거를 확인하세요.');
    }
    // When the selected case is already active, React may not rerun the effect.
    if (pipeline.activeId === deal.local_deal_id) detailHeadingRef.current?.focus();
  }
  function runSwitch(target: ReviewSwitch) {
    if ('deal' in target) { openDeal(target.deal); setHomeTab('existing'); }
    else if ('add' in target) { if (register(target.add)) target.form.reset(); }
    else openReview(target.mode);
  }
  // User-initiated Pipeline switches only; Review's own entry buttons are already disabled while edits are unapplied.
  function requestSwitch(target: ReviewSwitch) {
    const next = 'deal' in target ? target.deal.local_deal_id : 'add' in target ? target.add.local_deal_id
      : target.mode === 'assumed' ? 'independent-review' : 'legacy-review';
    if (reviewSwitchDecision(reviewId, next, unapplied) === 'confirm') setPendingSwitch(target);
    else runSwitch(target);
  }
  const references = siteReferences({ ...pipeline, cases: referenceCases });
  useEffect(() => {
    if (!originProposalId) return;
    setHomeTab('existing');
    const origin = cases.find(deal => deal.local_deal_id === originProposalId);
    if (origin) {
      setShowArchived(origin.lifecycle === 'archived');
      // Opening the original proposal from Management also remounts the Review, so it asks the same way.
      requestSwitch({ deal: origin });
    } else {
      setMessage('이 탭에서 원래 제안을 찾을 수 없습니다');
    }
  }, [originProposalId]);
  const activeId = active?.local_deal_id;
  const needle = search.trim().normalize('NFKC').toLocaleLowerCase();
  const visibleCases = referenceCases.filter(deal => (showArchived || deal.lifecycle === 'active') &&
    [deal.display_name, deal.identity?.officialId, deal.identity?.selectedSiteId, deal.official_id_hint]
      .some(value => value?.normalize('NFKC').toLocaleLowerCase().includes(needle)));
  return <>
    <div data-workspace-page="home" hidden={page !== 'home'}>
      <PageHeading title={homeTab === 'start' ? '업무 시작하기' : '기존 제안 검토'}>후보 탐색, 받은 제안 검토, 가정 분석 중 지금 할 일을 고르세요</PageHeading>
      <div className="peak-tabs" role="group" aria-label="Home 업무 전환">
        <button type="button" aria-pressed={homeTab === 'start'} disabled={busy} onClick={() => setHomeTab('start')}>업무 시작</button>
        <button type="button" aria-pressed={homeTab === 'existing'} disabled={busy} onClick={() => setHomeTab('existing')}>기존 제안 검토</button>
      </div>
      <div className="peak-section-head">
        <div className="peak-kpis" aria-label="제안 현황">
          {([
            [loaded.warning ? null : cases.filter(deal => deal.lifecycle === 'active').length, '검토 중인 제안', '이 탭에 보관한 제안'],
            [loaded.warning ? null : cases.filter(deal => !!siteReference(deal.identity)).length, '사업지 연결', '제안 단위 · 같은 사업지 중복 포함'],
            [loaded.warning ? null : heldCount, '수동 보류', '사업 부적합 판정 아님'],
            [loaded.warning ? null : cases.filter(deal => deal.lifecycle === 'archived').length, '보관함', '삭제하지 않은 제안'],
          ] as const).map(([value, label]) => <div key={label}><strong>{value ?? '확인 불가'}{value !== null && <small>건</small>}</strong><span>{label}</span></div>)}
        </div>
      </div>
      <p className="peak-status" role="status">{message || (management.status === 'error' ? '관리 사업 목록 조회 실패' :
        management.status === 'unconfigured' ? '사업관리 저장소 미설정' : '')}</p>
      {homeTab === 'start' && <section aria-label="세 가지 업무 진입" className="peak-three">
        {[
          { image: 'entry-atlas', stage: '후보 탐색', title: '새 사업지 찾기', description: '후보 목록과 출처를 살펴보고 다음에 검토할 사업지를 고릅니다', label: '후보 탐색 열기', action: () => {
            requestSwitch({ mode: 'candidate' });
          } },
          { image: 'entry-proposal', stage: '기존 제안', title: '받은 제안 검토', description: '사업지와 제안을 구분하고, 제안별 판단과 메모를 확인합니다', label: '제안 목록 열기', action: () => setHomeTab('existing') },
          { image: 'entry-assumed', stage: '명시 가정', title: '가정으로 경제성 검토', description: '확인된 사업지와 별도로, 범위를 정한 가정을 두고 검토합니다', label: '가정 분석 열기', action: () => {
            requestSwitch({ mode: 'assumed' });
          } },
        ].map(item => <article className="card peak-entry-card" key={item.image}><div className="peak-inset"><img src={`/design/peak-v03/${item.image}.svg`} alt="" /></div><div><small>{item.stage}</small><h3>{item.title}</h3><p>{item.description}</p><Button disabled={busy} onClick={item.action}>{item.label}</Button></div></article>)}
      </section>}
      {homeTab === 'start' && <section className="peak-managed" aria-labelledby="managed-heading">
        <h2 id="managed-heading">관리 중인 사업</h2>
        {management.status === 'loading' && <p role="status">관리 사업을 불러오는 중입니다</p>}
        {management.status === 'ready' && management.projects.length === 0 && <p>등록한 관리 사업이 없습니다</p>}
        {management.projects.map(project => <div className="peak-managed-row" key={project.id}><strong>{project.name}</strong>
          <span className="peak-managed-badges"><span>{`기준계획 v${project.baselineVersion}`}</span>{project.pendingChanges !== null && project.pendingChanges > 0 && <span>{`영향 검토 ${project.pendingChanges}건`}</span>}</span>
          <a className="peak-button" href={`#/manage/${project.id}`}>관리 페이지</a></div>)}
      </section>}
      {homeTab === 'existing' && <div className="cv-review-bar">
        <form className="cv-review-add" onSubmit={event => {
          event.preventDefault(); const fields = new FormData(event.currentTarget); const name = String(fields.get('name') ?? '').trim(); if (!name) return;
          requestSwitch({ form: event.currentTarget, add: { local_deal_id: crypto.randomUUID(), display_name: name, entry_origin: 'manual_proposal', provenance: String(fields.get('provenance') ?? ''), official_id_hint: String(fields.get('official') ?? ''), lifecycle: 'active', created_at: new Date().toISOString(), identity: null, identityReason: '사용자 제안 · 공식 식별·위치·판본 미확인, 자동 통합 차단' } });
        }}><fieldset disabled={busy || !!loaded.warning}><legend className="peak-sr-only">수동 제안 등록</legend>
          <div className="cv-review-inline">
            <label className="cv-field">제안 이름<span className="cv-input"><input ref={proposalName} name="name" required maxLength={120} placeholder="예: 중앙역 제안" /></span></label>
            <Button type="submit">화면에 제안 추가</Button>
          </div>
          <details className="cv-review-more"><summary>제안 자료·출처 함께 적기</summary><div className="cv-review-more-fields">
            <label className="cv-field">제안 자료·출처<textarea name="provenance" maxLength={2000} /></label>
            <label className="cv-field">공식 Site ID 참고값 (선택·미확인)<span className="cv-input"><input name="official" maxLength={200} /></span></label>
          </div></details>
        </fieldset></form>
        <span className="cv-review-spacer" />
        <div className="cv-review-inline">
          <label className="cv-field">제안 검색<span className="cv-input"><input type="search" placeholder="이름 또는 사업지" value={search} onChange={event => setSearch(event.target.value)} /></span></label>
          <Button ref={archiveToggleRef} aria-pressed={showArchived} onClick={() => setShowArchived(value => !value)}>{`보관함 보기 · ${cases.filter(deal => deal.lifecycle === 'archived').length}건`}</Button>
        </div>
      </div>}
      {homeTab === 'existing' && <div className="cv-review-grid">
        <section aria-label="Deal Pipeline" className="cv-stack">
          <h2 id="workspace-entry-heading" tabIndex={-1} className="cv-h2">현재 검토 대상</h2>
          <div className="cv-surface cv-review-list">
            {!pipeline.cases.length && <p className="cv-review-empty">보관한 제안이 없습니다<br />제안을 추가하거나 후보를 연결한 뒤 현재 검토를 보관하세요</p>}
            <ul className="peak-proposal-list">{visibleCases.map(deal => {
              const overview = proposalOverview({ getItem: key => sessionStorage.getItem(key) }, deal.local_deal_id);
              const summaryId = `proposal-summary-${deal.local_deal_id}`;
              const status = deal.lifecycle === 'archived' ? '보관됨' : overview.decision;
              return <li key={deal.local_deal_id} className={deal.local_deal_id === activeId ? 'is-selected' : undefined}>
                <button className="cv-review-row" aria-describedby={summaryId} aria-current={deal.local_deal_id === activeId || undefined} disabled={busy} onClick={() => requestSwitch({ deal })}><strong>{deal.display_name}<span className="peak-sr-only"> · 제안</span></strong></button>
                <span id={summaryId} className="cv-review-site">{identityStatus(deal, referenceCases, references)}</span>
                <span className={`cv-badge ${decisionTone[status] ?? 'cv-b-muted'}`}>{status}</span>
              </li>;
            })}</ul>
          </div>
          <p className="cv-tech">입력·판단·메모는 동일 탭에 임시 보관합니다. 다른 탭·기기·탭 종료 후 복구는 보장하지 않으며 계산 결과는 저장하지 않습니다.</p>
        </section>
        {active ? (() => {
          const overview = proposalOverview({ getItem: key => sessionStorage.getItem(key) }, active.local_deal_id);
          const status = active.lifecycle === 'archived' ? '보관됨' : overview.decision;
          return <aside className="cv-surface cv-review-detail" aria-label="현재 제안 상세">
            <div className="cv-review-head">
              <div className="cv-review-title"><h2 ref={detailHeadingRef} tabIndex={-1}>{active.display_name}</h2><span className={`cv-badge ${decisionTone[status] ?? 'cv-b-muted'}`}>{status}</span></div>
              <span className="cv-sub">{activeReference?.identity?.selectedSiteId ? activeReference.identity.officialId : '사업지 미연결 · 사용자 제안'}</span>
            </div>
            <div className="cv-review-note"><strong>현재 계산 결과 없음 · 입력과 메모만 검토</strong><span>과거 판단은 현재 결과가 아닙니다<br />같은 사업지의 다른 제안과 자동으로 합치지 않습니다</span></div>
            {management.projects.filter(project => project.proposalId === active.local_deal_id).map(project =>
              <a className="peak-button" key={project.id} href={`#/manage/${project.id}`}>연결된 관리 사업 열기</a>)}
            <form className="cv-stack" onSubmit={event => { event.preventDefault(); const form = new FormData(event.currentTarget); saveMemo(active.local_deal_id, String(form.get('details') ?? '')); }} key={active.local_deal_id + ':memo'}>
              <fieldset disabled={busy || !!loaded.warning} className="cv-stack">
                <legend className="peak-sr-only">검토 메모</legend>
                <label className="cv-field cv-field-strong">검토 메모<textarea name="details" maxLength={2000} defaultValue={readMemo(active.local_deal_id)} /></label>
                <div className="cv-review-actions"><Button kind="primary" type="submit">메모 반영</Button><Button type="button" onClick={() => changeArchiveState(active)}>{active.lifecycle === 'active' ? '보관' : '보관 해제'}</Button></div>
              </fieldset>
            </form>
            <details className="cv-review-history"><summary>이력·출처·복원 범위 확인</summary>
              <p>{overview.detail} · {overview.action}</p>
              <p>{identityStatus(activeReference ?? active, referenceCases, references)}</p>
              <p>공식 Site ID: {activeReference?.identity?.selectedSiteId ? activeReference.identity.officialId : active.official_id_hint || '미확인'}</p>
              {(() => {
                const history = readProposalRuns(sessionStorage, active.local_deal_id);
                if (history.state === 'unavailable') return <p role="status">계산 이력을 읽지 못했습니다 · 탭 저장 접근 실패, 이력 없음으로 처리하지 않음</p>;
                if (history.state === 'invalid') return <div role="status"><p>{proposalRunNotice('invalid_history')}</p>
                  <Button disabled={busy} onClick={() => setMessage(setAsideProposalRuns(sessionStorage, active.local_deal_id)
                    ? '손상된 계산 이력을 별도 키에 보관했습니다 · 다음 계산부터 새 이력에 기록'
                    : '손상 이력 보관 실패 · 기존 이력 그대로, 새 계산은 이력에 기록하지 않음')}>손상 이력 따로 보관하고 새 이력 시작</Button></div>;
                if (!history.runs.length) return <p>기록된 계산 이력이 없습니다</p>;
                return <ul>{history.runs.map((run, index) =>
                <li key={index}>{run.recordedAt.slice(0, 10)} · 계획 {run.planVersion} · 시나리오 {run.scenarioVersion}
                  {' · '}{run.state === 'calculated' ? '계산 완료' : '일부 산출'}
                  {' · '}<code title={run.inputHash}>{run.inputHash.slice(0, 12)}</code>
                  <p>범위 {run.scope ?? '미기록'} · 원천 {run.sourceVersion ?? '미기록'} · 스냅샷 {run.sourceSnapshot}</p>
                  {run.financingConstraints?.state === 'violated' && <p>금융 조건 위반 · {run.financingConstraints.violations.join(', ')}</p>}
                  {run.metrics && <ul>{Object.entries(run.metrics).map(([name, value]) =>
                    <li key={name}>{name} · {value === null ? '미산정' : String(value)}</li>)}</ul>}
                  {!!run.missingInputs?.length && <p>미입력 {run.missingInputs.join(', ')}</p>}</li>)}</ul>;
              })()}
              <p>검토 메모는 이 제안의 동일 탭 기록에 저장됩니다</p>
              <form onSubmit={event => { event.preventDefault(); const form = new FormData(event.currentTarget); commit(updateDeal(pipeline, active.local_deal_id, { display_name: String(form.get('title') ?? '') })); }} key={active.local_deal_id}><fieldset disabled={busy || !!loaded.warning}><legend>현재 제안 편집</legend><div className="fields"><label>현재 제안명<input name="title" required maxLength={120} defaultValue={active.display_name} /></label></div><Button type="submit">제안 정보 적용</Button></fieldset></form>
            </details>
            <div className="cv-review-actions"><Button disabled={busy} onClick={() => navigate('finance')}>이 제안으로 재개</Button><Button onClick={() => navigate('screening')}>근거 확인</Button><Button disabled={busy} onClick={() => {
              requestSwitch({ mode: 'assumed' });
            }}>독립 가정 분석</Button></div>
          </aside>;
        })() : pipeline.cases.length > 0 && <aside className="cv-surface cv-review-detail cv-review-pick"><p>왼쪽 목록에서 검토할 제안을 고르세요</p></aside>}
      </div>}
      {homeTab === 'existing' && pipeline.cases.length >= 2 && <section className="card"><ProposalMatrix cases={pipeline.cases} busy={busy} onOpen={deal => requestSwitch({ deal })} onSourceReviewed={recordSourceReviews} /></section>}
      <CvModal open={!!pendingSwitch} onClose={() => setPendingSwitch(null)} title="적용하지 않은 입력이 있습니다">
        <p>현재 검토에 적용하지 않은 물량·금융·일정 편집이 있습니다. 다른 검토로 이동하면 이 편집만 사라지고 이미 적용한 입력은 그대로입니다.</p>
        <p className="cv-tech">편집 값은 각 입력 영역이 따로 들고 있어 여기서 대신 적용할 수 없습니다. 적용하려면 편집으로 돌아가 적용한 뒤 다시 이동하세요.</p>
        <div className="cv-review-actions">
          <Button kind="primary" onClick={() => setPendingSwitch(null)}>입력 유지</Button>
          <Button onClick={() => { setPendingSwitch(null); navigate('finance'); }}>편집으로 돌아가기</Button>
          <Button onClick={() => { const target = pendingSwitch; setPendingSwitch(null); if (target) runSwitch(target); }}>변경 버리고 이동</Button>
        </div>
      </CvModal>
    </div>
    <Review key={reviewId} entryRequest={active ? undefined : entryRequest}
      draftStorageKey={active ? draftKey(active.local_deal_id) : independent ? independentDraftKey : undefined}
      independent={!active && independent} onOpenIndependent={() => openReview('assumed')} onOpenCandidate={() => openReview('candidate', page === 'finance')}
      liveReview={liveReviews.current.get(reviewId)}
      retainLiveReview={live => liveReviews.current.set(reviewId, live)}
      onEntryHandled={() => setEntryRequest(undefined)} onDraftSaved={onDraftSaved}
      proposalId={activeId} memoRevision={memoRevision} caseLabel={active?.display_name} manualCase={active?.entry_origin === 'manual_proposal'}
      // A saved proposal already owns its review; capturing it again would register a duplicate and move the live session.
      onCapture={active ? undefined : capture} onBusyChange={setBusy} onUnappliedChange={setUnapplied} />
  </>;
}
