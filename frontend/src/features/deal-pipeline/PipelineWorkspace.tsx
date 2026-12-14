import { useCallback, useEffect, useRef, useState } from 'react';
import type { ComponentType } from 'react';
import type { Comparison, ReviewRequest, Session, SourceSelection } from '../../contracts';
import { reviewState } from '../../state';
import { addDeal, draftKey, emptyPipeline, identityFromSession, identityStatus, readPipeline, savePipeline, proposalRunNotice, readProposalRuns, recordProposalRun, reviewSwitchDecision, setAsideProposalRuns, siteReference, siteReferences, updateDeal, withBoundDraft } from './pipeline';
import type { DealCase, Pipeline } from './pipeline';
import { ProposalMatrix } from './ProposalMatrix';
import type { DealSourceReview } from './pipeline-matrix';
import { proposalOverview } from './proposal-overview';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { Button } from '../../previews/evidence-and-claims/primitives';
import { readProposalNote, saveProposalNote } from './proposal-note';
import { CvModal } from '../../shared/ui/CvModal';
import type { RestoreCarry } from '../finance/restore-carry';
import type { BaselinePlan } from '../spatial-studio/studio-model';
import { selectionSchema } from '../../contracts';
import { managementAxTarget } from '../ax-review/live-session';
import { NlHomeComposer } from './NlHomeComposer';
import { startAxReview, startDemoAxReview, startGlobalAxReview } from '../ax-review/ax-session-store';
import type { AxSiteSelection } from '../ax-review/types';

export interface LiveReview {
  session: Session;
  pendingReverse?: Map<string, Session[]>;
  pair: { reply: Comparison; baseline: Session } | null;
  lastRun: Session | null;
  baseline: ReviewRequest | null;
  quantityBaseline?: BaselinePlan | null;
  initialCostReference?: ReviewRequest;
  screeningTemplate: Session['view'] | null;
  needsRefresh: boolean;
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
  onPickAxSite?: (selection: SourceSelection, name: string) => void;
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
  /** Summary of the review in progress, for Home's continue card. Null when no review is open. */
  onReviewStatus?: (status: ReviewStatus | null) => void;
}
export type ReviewStage = 'screening' | 'spatial' | 'finance' | 'reverse' | 'decision';
export interface ReviewStatus {
  label: string;
  stage: ReviewStage;
  planVersion: number | null;
  calculation: '산정 완료' | '부분 산정' | '재산정 필요' | '미산정';
  decided: boolean;
  saved: boolean;
  updatedAt: string;
  capture?: () => void;
}
const reviewStages: [ReviewStage[], string][] = [[['screening'], '자료 확인'], [['spatial'], '물량 편집'], [['finance', 'reverse'], '사업수지·자금'], [['decision'], '판단 보고서']];
function nextStep(status: ReviewStatus) {
  if (status.calculation === '재산정 필요') return '조건이 바뀌었습니다. 사업수지·자금에서 다시 산정하세요.';
  if (status.calculation === '미산정' || status.calculation === '부분 산정') return '사업수지·자금에서 빠진 값을 채우고 산정하세요.';
  if (!status.decided) return '판단 보고서에서 판단과 메모를 기록하세요.';
  return status.saved ? '판단 보고서에서 관리 사업 등록을 진행할 수 있습니다.' : '검토를 받은 제안에 보관하면 관리 사업으로 등록할 수 있습니다.';
}
function ContinueReviewCard({ status, busy, onContinue, onOpenProposal }: { status: ReviewStatus; busy: boolean; onContinue: () => void; onOpenProposal?: () => void }) {
  const current = reviewStages.findIndex(([pages]) => pages.includes(status.stage));
  return <section className="card peak-continue" aria-labelledby="continue-heading">
    <div className="peak-continue-meta"><span className="cv-badge cv-b-brown">진행 중인 검토</span><span>마지막 작업 · {status.updatedAt}</span></div>
    <h2 id="continue-heading">{status.label}{status.planVersion !== null && <small> · 개발안 v{status.planVersion}</small>}</h2>
    <div className="peak-continue-body">
      <ol className="peak-steps" aria-label="검토 단계">{reviewStages.map(([, label], index) => {
        const state = index < current ? 'done' : index === current ? 'now' : 'todo';
        return <li key={label} className={`is-${state}`} aria-current={state === 'now' ? 'step' : undefined}><span aria-hidden="true">{state === 'done' ? '✓' : index + 1}</span>{label}{state === 'now' && <span className="peak-sr-only"> · 현재 단계</span>}</li>;
      })}</ol>
      <div className="peak-continue-next">
        <p className="peak-continue-label">다음 할 일</p>
        <p>{nextStep(status)}</p>
        <div className="peak-continue-actions">
          <Button kind="primary" disabled={busy} onClick={onContinue}>이어서 검토하기</Button>
          {status.saved ? onOpenProposal && <Button disabled={busy} onClick={onOpenProposal}>받은 제안에서 보기</Button>
            : status.capture && <Button disabled={busy} onClick={status.capture}>받은 제안에 보관</Button>}
        </div>
      </div>
    </div>
  </section>;
}
const independentDraftKey = 'peak:independent-review:inputs';
const proposalFilters = [['active', '검토 중'], ['held', '보류'], ['archived', '보관']] as const;
type ProposalFilter = typeof proposalFilters[number][0];
const workspaceModeKey = 'peak:workspace-mode';

// Adding a manual proposal also makes it active, so it switches the Review like opening one.
type ReviewSwitch = { deal: DealCase } | { mode: 'candidate' | 'assumed' } | { add: DealCase; form: HTMLFormElement };
const decisionTone: Record<string, string> = { '관리 사업 연결': 'cv-b-brown', '검토 계속': 'cv-b-brown', '조건 수정': 'cv-b-sand', '보류': 'cv-b-sand', '미선택': 'cv-b-muted', '보관됨': 'cv-b-muted', '확인 불가': 'cv-b-error' };
export function PipelineWorkspace({ Review }: { Review: ComponentType<ReviewWorkspaceProps> }) {
  const { page, navigate, navigateAxReview, management, originProposalId } = useWorkspace();
  const homeTab: 'start' | 'existing' = page === 'proposals' ? 'existing' : 'start';
  const [pickingAxSite, setPickingAxSite] = useState(false);
  const [pickedAxSite, setPickedAxSite] = useState<{ site: AxSiteSelection; selection: SourceSelection }>();
  useEffect(() => { if (page !== 'atlas') setPickingAxSite(false); }, [page]);
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus | null>(null);
  const [proposalFilter, setProposalFilter] = useState<ProposalFilter>('active');
  const [addOpen, setAddOpen] = useState(false);
  const homeHeading = useRef<HTMLHeadingElement>(null);
  const reviewHeading = useRef<HTMLHeadingElement>(null);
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
      setMessage('메모를 반영했습니다.');
    } catch { setMessage('메모 저장 실패 · 입력을 유지했습니다.'); }
  }
  const [entryRequest, setEntryRequest] = useState<ReviewWorkspaceProps['entryRequest']>();
  const detailHeadingRef = useRef<HTMLHeadingElement>(null);
  const selectedFilterRef = useRef<HTMLButtonElement>(null);
  const pendingArchiveFocus = useRef(false);
  const pendingDetailFocus = useRef<string | null>(null);
  const cases = pipeline.cases.map(deal => {
    try { return withBoundDraft(deal, sessionStorage.getItem(draftKey(deal.local_deal_id))); }
    catch { return withBoundDraft(deal, null); }
  });
  const overviews = new Map(cases.map(deal => [deal.local_deal_id,
    proposalOverview({ getItem: key => sessionStorage.getItem(key) }, deal.local_deal_id)] as const));
  const unknownReviewCount = cases.some(deal => deal.lifecycle !== 'archived' && overviews.get(deal.local_deal_id)?.state === 'unavailable');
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
      selectedFilterRef.current?.focus();
      pendingArchiveFocus.current = false;
    }
  }, [pipeline]);
  function changeArchiveState(deal: DealCase) {
    const archiving = deal.lifecycle === 'active';
    pendingArchiveFocus.current = true;
    if (commit(updateDeal(pipeline, deal.local_deal_id, { lifecycle: archiving ? 'archived' : 'active' }))) {
      setProposalFilter(archiving ? 'archived' : overviews.get(deal.local_deal_id)?.decisionCode === 'hold' ? 'held' : 'active');
      setSearch('');
    } else pendingArchiveFocus.current = false;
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
    if ('deal' in target) {
      if (homeTab === 'start') {
        setProposalFilter(filterFor(target.deal));
        setSearch('');
      }
      openDeal(target.deal);
      if (page !== 'proposals') navigate('proposals');
    }
    else if ('add' in target) {
      if (register(target.add)) {
        target.form.reset();
        setAddOpen(false);
        setProposalFilter('active');
        setSearch('');
      }
    }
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
    const origin = cases.find(deal => deal.local_deal_id === originProposalId);
    if (origin) {
      setProposalFilter(filterFor(origin));
      setSearch('');
      // Opening the original proposal from Management also remounts the Review, so it asks the same way.
      requestSwitch({ deal: origin });
    } else {
      setMessage('이 탭에서 원래 제안을 찾을 수 없습니다');
    }
  }, [originProposalId]);
  const activeId = active?.local_deal_id;
  function filterFor(deal: DealCase): ProposalFilter {
    if (deal.lifecycle === 'archived') return 'archived';
    return overviews.get(deal.local_deal_id)?.decisionCode === 'hold' ? 'held' : 'active';
  }
  function showHomeTab(next: 'start' | 'existing') {
    navigate(next === 'start' ? 'home' : 'proposals');
  }
  function analysisStatus(id: string) {
    const live = liveReviews.current.get(id);
    if (!live) return '결과 없음';
    if (live.needsRefresh) return '재확인 필요';
    if (reviewState.currentResult(live.session)) return '산정 완료';
    if (reviewState.currentScopedResult(live.session)) return '일부 산출';
    return '결과 없음';
  }
  const needle = search.trim().normalize('NFKC').toLocaleLowerCase();
  const visibleCases = referenceCases.filter(deal => filterFor(deal) === proposalFilter &&
    [deal.display_name, deal.identity?.officialId, deal.identity?.selectedSiteId, deal.official_id_hint]
      .some(value => value?.normalize('NFKC').toLocaleLowerCase().includes(needle)));
  const recentCases = [...referenceCases].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 5);
  const realHomeSites: AxSiteSelection[] = [
    ...management.projects.map(project => ({
      id: `mgmt-${project.id}`,
      name: project.name,
      subtitle: `사업관리 · 기준계획 v${project.baselineVersion}`,
      isDemo: false,
    })),
    ...cases
      .filter(deal => deal.lifecycle !== 'archived')
      .map(deal => ({
        id: `deal-${deal.local_deal_id}`,
        name: deal.display_name,
        subtitle: deal.identity?.jurisdiction ? `제안 · ${deal.identity.jurisdiction}` : '직접 등록 제안',
        isDemo: false,
      })),
  ];
  function startNaturalReview(site: AxSiteSelection | null, prompt: string) {
    if (site?.isDemo) { navigateAxReview(startDemoAxReview(prompt)); return; }
    if (!site) return;
    if (pickedAxSite?.site.id === site.id) {
      const bound = pickedAxSite.selection;
      navigateAxReview(startAxReview(site, prompt, `${site.id}:${bound.source_snapshot}`,
        async () => ({ siteId: bound.site_id, snapshot: bound.source_snapshot, selection: bound, catalogId: bound.catalog_id })));
      return;
    }
    const project = management.projects.find(item => site.id === `mgmt-${item.id}`);
    if (project) {
      navigateAxReview(startAxReview(site, prompt, `${site.id}:${project.baselineVersion}`,
        () => managementAxTarget(project.id, project.baselineVersion)));
      return;
    }
    const deal = cases.find(item => site.id === `deal-${item.local_deal_id}`);
    if (!deal) return;
    let saved: ReturnType<typeof reviewState.restoreInputs> = null;
    try { saved = reviewState.restoreInputs(sessionStorage.getItem(draftKey(deal.local_deal_id))); }
    catch { /* An in-memory Review may still be available. */ }
    const existing = liveReviews.current.get(deal.local_deal_id)?.session;
    const selection = selectionSchema.safeParse(existing?.source_selection ?? saved?.sourceSelection);
    if (!selection.success || selection.data.source_case !== 'recorded' ||
        !selection.data.catalog_id || (!existing && !saved?.sourceSelection)) {
      setMessage('제안의 검토 사업지 연결을 확인할 수 없습니다. 자료 확인에서 사업지를 연결해 주세요.');
      return;
    }
    const bound = selection.data;
    if (unapplied) { setMessage('미적용 편집을 저장하거나 취소한 뒤 검토를 시작해 주세요.'); return; }
    const reviewVersion = existing
      ? `${existing.session_id}:${existing.event_version}:${existing.view.request_sequence}`
      : JSON.stringify(saved?.restoreB);
    navigateAxReview(startAxReview(site, prompt, `${site.id}:${bound.source_snapshot}:${reviewVersion}`,
      async () => ({ siteId: bound.site_id, snapshot: bound.source_snapshot, selection: bound, catalogId: bound.catalog_id,
        existing, request: existing?.view.request ?? saved?.restoreB })));
  }
  return <>
    <div data-workspace-page={page === 'proposals' ? 'proposals' : 'home'} className="peak-workspace-home" hidden={page !== 'home' && page !== 'proposals'}>
      {homeTab === 'start' ? <NlHomeComposer
        headingRef={homeHeading}
        busy={busy}
        realSites={pickedAxSite ? [...realHomeSites, pickedAxSite.site] : realHomeSites}
        pickedSite={pickedAxSite?.site}
        onBrowseCandidates={() => { setPickingAxSite(true); navigate('atlas'); }}
        onStartReview={startNaturalReview}
        onDiscover={message => navigateAxReview(startGlobalAxReview(null, message, { message }))}
        onReassess={site => {
          const project = management.projects.find(item => site.id === `mgmt-${item.id}`);
          if (project) navigateAxReview(startGlobalAxReview(site, '등록 기준선(v1)과 예측안 비교',
            { intent: { path: 'reassess', project_id: project.id } }));
        }}
        onOpenDemo={() => navigateAxReview(startDemoAxReview())}
      /> : <div className="peak-home-heading peak-proposal-heading">
        <div>
          <h1 ref={reviewHeading} tabIndex={-1}>받은 제안</h1>
          <Button disabled={busy || !!loaded.warning} kind="primary" aria-label="제안 추가" onClick={() => setAddOpen(true)}>＋ 제안 추가</Button>
        </div>
        <p>받은 사업 제안과 보관한 검토를 모아 보고, 골라서 검토를 이어가세요.</p>
      </div>}
      <p className="peak-status" role="status">{message}</p>
      {homeTab === 'start' && reviewStatus && <section className="peak-continue-section" aria-labelledby="home-continue-heading">
        <div className="peak-home-section-head">
          <h2 id="home-continue-heading">이어서 검토하기</h2>
          <a className="peak-home-section-link" href="#/proposals">검토 기록 →</a>
        </div>
        <ContinueReviewCard status={reviewStatus} busy={busy} onContinue={() => navigate(reviewStatus.stage)}
          onOpenProposal={activeId ? () => navigate('proposals') : undefined} />
      </section>}
      {homeTab === 'start' && <section aria-labelledby="direct-tools-heading" className="peak-direct-tools">
        <div className="peak-home-section-head">
          <h2 id="direct-tools-heading">직접 검토하기</h2>
        </div>
        <div aria-label="세 가지 업무 진입" className={`peak-three${reviewStatus ? ' is-secondary' : ''}`}>
          {[
            { image: 'entry-atlas', title: '새 사업지 찾기', description: '전국 정비사업 중 검토할 사업지를 찾아보세요.', label: '사업지 찾기', action: () => {
              requestSwitch({ mode: 'candidate' });
            } },
            { image: 'entry-proposal', title: '받은 제안 검토', description: '받은 제안을 등록하고 자료와 검토 메모를 확인하세요.', label: '제안 확인하기', action: () => showHomeTab('existing') },
            { image: 'entry-assumed', title: '가정 기반 사업성 분석', description: '사업 조건을 직접 설정하고 예상 수익과 비용을 비교하세요.', label: '분석 시작하기', action: () => {
              requestSwitch({ mode: 'assumed' });
            } },
          ].map(item => <article className="card peak-entry-card" key={item.image}><div className="peak-inset"><img src={`/design/peak-v03/${item.image}.svg`} alt="" /></div><div><h3>{item.title}</h3><p>{item.description}</p><Button kind="secondary" disabled={busy} onClick={item.action}>{item.label}</Button></div></article>)}
        </div>
      </section>}
      {homeTab === 'start' && <section className="peak-recent" aria-labelledby="recent-heading">
        <h2 id="recent-heading">최근 등록한 제안</h2>
        <div className="cv-surface peak-proposal-table">
          {recentCases.length ? <table>
            <thead><tr><th scope="col">제안명</th><th scope="col">검토 상태</th><th scope="col">사업지 연결</th><th scope="col">분석 결과</th><th scope="col">등록일</th><th scope="col">다음 작업</th></tr></thead>
            <tbody>{recentCases.map(deal => <tr key={deal.local_deal_id}>
              <th scope="row">{deal.display_name}</th>
              <td>{proposalFilters.find(([key]) => key === filterFor(deal))?.[1]}</td>
              <td>{siteReference(deal.identity) ? '연결 완료' : '미연결'}</td>
              <td>{analysisStatus(deal.local_deal_id)}</td>
              <td>{/^\d{4}-\d{2}-\d{2}/.test(deal.created_at) ? deal.created_at.slice(0, 10) : '미기록'}</td>
              <td><button className="peak-home-link" disabled={busy} type="button" aria-label={`검토하기 · ${deal.display_name}`} onClick={() => {
                requestSwitch({ deal });
              }}>검토하기 →</button></td>
            </tr>)}</tbody>
          </table> : <p className="cv-review-empty">{loaded.warning ? '저장된 제안을 확인할 수 없습니다.' : '최근 등록한 제안이 없습니다.'}</p>}
        </div>
      </section>}
      {homeTab === 'start' && <section className="peak-managed" aria-labelledby="managed-heading">
        <h2 id="managed-heading">관리 중인 사업</h2>
        {management.status === 'error' && <p role="status">관리 사업 목록을 불러오지 못했습니다.</p>}
        {management.status === 'unconfigured' && <p>사업관리 저장소를 연결하면 관리 중인 사업을 볼 수 있습니다.</p>}
        {management.status === 'loading' && <p role="status">관리 사업을 불러오는 중입니다</p>}
        {management.status === 'ready' && management.projects.length === 0 && <p>등록한 관리 사업이 없습니다</p>}
        {management.projects.map(project => <div className="peak-managed-row" key={project.id}><strong>{project.name}</strong>
          <span className="peak-managed-badges"><span>{`기준계획 v${project.baselineVersion}`}</span>{project.pendingChanges !== null && project.pendingChanges > 0 && <span>{`영향 검토 ${project.pendingChanges}건`}</span>}</span>
          <a className="peak-button" href={`#/manage/${project.id}`}>관리 페이지</a></div>)}
      </section>}
      <CvModal open={addOpen && page === 'proposals'} onClose={() => setAddOpen(false)} title="제안 추가">
        <div className="cv-review-bar">
        <form className="cv-review-add" onSubmit={event => {
          event.preventDefault(); const fields = new FormData(event.currentTarget); const name = String(fields.get('name') ?? '').trim(); if (!name) return;
          requestSwitch({ form: event.currentTarget, add: { local_deal_id: crypto.randomUUID(), display_name: name, entry_origin: 'manual_proposal', provenance: String(fields.get('provenance') ?? ''), official_id_hint: String(fields.get('official') ?? ''), lifecycle: 'active', created_at: new Date().toISOString(), identity: null, identityReason: '사용자 제안 · 공식 식별·위치·판본 미확인, 자동 통합 차단' } });
        }}><fieldset disabled={busy || !!loaded.warning}><legend className="peak-sr-only">수동 제안 등록</legend>
          <div className="cv-review-inline">
            <label className="cv-field">제안 이름<span className="cv-input"><input autoFocus name="name" required maxLength={120} placeholder="예: 중앙역 제안" /></span></label>
            <Button type="submit">제안 등록</Button>
          </div>
          <details className="cv-review-more"><summary>제안 자료·출처 함께 적기</summary><div className="cv-review-more-fields">
            <label className="cv-field">제안 자료·출처<textarea name="provenance" maxLength={2000} /></label>
            <label className="cv-field">공식 사업지 ID (선택)<span className="cv-input"><input name="official" maxLength={200} /></span></label>
          </div></details>
        </fieldset></form>
        </div>
      </CvModal>
      {homeTab === 'existing' && <div className="peak-proposal-review">
        <section aria-label="제안 목록" className="cv-surface peak-proposal-panel">
          <div className="peak-tabs" role="group" aria-label="검토 상태">
            {proposalFilters.map(([key, label]) => <button key={key} type="button"
              ref={proposalFilter === key ? selectedFilterRef : undefined} aria-pressed={proposalFilter === key}
              onClick={() => setProposalFilter(key)}>
              {label} {loaded.warning || (key !== 'archived' && unknownReviewCount)
                ? '확인 불가' : cases.filter(deal => filterFor(deal) === key).length}
            </button>)}
          </div>
          <label className="cv-field"><span className="peak-sr-only">제안명 또는 사업지 검색</span>
            <span className="cv-input"><input type="search" placeholder="제안명 또는 사업지 검색" value={search} onChange={event => setSearch(event.target.value)} /></span>
          </label>
          <div className="peak-proposal-table">
            {visibleCases.length ? <table>
              <thead><tr><th scope="col">제안명</th><th scope="col">사업지 연결</th><th scope="col">분석 결과</th><th scope="col">다음 작업</th></tr></thead>
              <tbody>{visibleCases.map(deal => <tr key={deal.local_deal_id} className={deal.local_deal_id === activeId ? 'is-selected' : undefined}>
                <th scope="row">{deal.display_name}</th>
                <td>{siteReference(deal.identity) ? '연결 완료' : '미연결'}</td>
                <td>{analysisStatus(deal.local_deal_id)}</td>
                <td><button className="peak-home-link" aria-current={deal.local_deal_id === activeId || undefined}
                  aria-label={`검토하기 · ${deal.display_name}`} type="button" disabled={busy} onClick={() => requestSwitch({ deal })}>검토하기 →</button></td>
              </tr>)}</tbody>
            </table> : <p className="cv-review-empty">{loaded.warning ? '저장된 제안을 확인할 수 없습니다.'
              : needle ? '검색 조건에 맞는 제안이 없습니다.' : '이 상태의 제안이 없습니다.'}</p>}
          </div>
        </section>
        {active && (() => {
          const overview = proposalOverview({ getItem: key => sessionStorage.getItem(key) }, active.local_deal_id);
          const status = active.lifecycle === 'archived' ? '보관됨' : overview.decision;
          return <aside className="cv-surface cv-review-detail" aria-label="현재 제안 상세">
            <div className="peak-proposal-summary">
              <div className="peak-inset"><img src="/design/peak-v03/entry-proposal.svg" alt="" /></div>
              <div>
                <div className="cv-review-title"><h2 ref={detailHeadingRef} tabIndex={-1}>{active.display_name}</h2>
                  <span className={`cv-badge ${decisionTone[status] ?? 'cv-b-muted'}`}>{status === '미선택' ? (active.entry_origin === 'manual_proposal' ? '직접 등록한 제안' : '저장한 사업지') : status}</span>
                </div>
                <dl className="peak-proposal-facts">
                  <div><dt>연결 사업지</dt><dd>{siteReference(activeReference?.identity ?? null) ? activeReference?.identity?.officialId : '연결된 사업지 없음'}</dd></div>
                  <div><dt>사업성 분석</dt><dd>{analysisStatus(active.local_deal_id)}</dd></div>
                </dl>
                {analysisStatus(active.local_deal_id) === '결과 없음' && <div className="cv-review-note"><strong>아직 사업성 분석 결과가 없습니다.</strong><span>입력한 사업 조건과 검토 메모를 확인할 수 있습니다.</span></div>}
              </div>
            </div>
            <details key={active.local_deal_id + ':sources'} className="cv-review-history peak-proposal-disclosure">
              <summary>제안 자료 및 출처</summary>
              <p className="peak-proposal-provenance">{active.provenance || '등록한 제안 자료가 없습니다.'}</p>
              <Button disabled={busy} onClick={() => navigate('screening')}>사업지 근거 확인</Button>
            </details>
            {management.projects.filter(project => project.proposalId === active.local_deal_id).map(project =>
              <a className="peak-button" key={project.id} href={`#/manage/${project.id}`}>연결된 관리 사업 열기</a>)}
            <form className="cv-stack" onSubmit={event => { event.preventDefault(); const form = new FormData(event.currentTarget); saveMemo(active.local_deal_id, String(form.get('details') ?? '')); }} key={active.local_deal_id + ':memo'}>
              <fieldset disabled={busy || !!loaded.warning} className="cv-stack">
                <legend className="peak-sr-only">검토 메모</legend>
                <label className="cv-field cv-field-strong">검토 메모<textarea name="details" placeholder="검토 의견이나 추가로 확인할 내용을 입력하세요." maxLength={2000} defaultValue={readMemo(active.local_deal_id)} /></label>
                <div className="cv-review-actions peak-note-actions"><span>현재 탭에 임시 보관됩니다.</span><Button type="submit">메모 반영</Button><Button type="button" onClick={() => changeArchiveState(active)}>{active.lifecycle === 'active' ? '보관' : '보관 해제'}</Button></div>
              </fieldset>
            </form>
            <details key={active.local_deal_id + ':history'} className="cv-review-history peak-proposal-disclosure"><summary>검토 이력 및 보관 범위</summary>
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
            <div className="cv-review-actions peak-proposal-actions">
              <button className="peak-home-link" type="button" disabled={busy} onClick={() => requestSwitch({ mode: 'assumed' })}>별도 가정으로 분석하기 →</button>
              <Button kind="primary" disabled={busy} onClick={() => navigate('finance')}>제안 검토 이어가기 →</Button>
            </div>
          </aside>;
        })()}
        <p className="peak-proposal-storage">입력·판단·메모는 현재 탭에 임시 보관됩니다. 탭을 닫으면 복구하지 못할 수 있으며 계산 결과는 저장되지 않습니다.</p>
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
      onPickAxSite={pickingAxSite && page === 'atlas' ? (selection, name) => {
        setPickedAxSite({ site: { id: `atlas-${selection.catalog_id}-${selection.site_id}`, name, subtitle: '후보 탐색', isDemo: false }, selection });
        setPickingAxSite(false);
        navigate('home');
      } : undefined}
      proposalId={activeId} memoRevision={memoRevision} caseLabel={active?.display_name} manualCase={active?.entry_origin === 'manual_proposal'}
      // A saved proposal already owns its review; capturing it again would register a duplicate and move the live session.
      onCapture={active ? undefined : capture} onBusyChange={setBusy} onUnappliedChange={setUnapplied} onReviewStatus={setReviewStatus} />
  </>;
}
