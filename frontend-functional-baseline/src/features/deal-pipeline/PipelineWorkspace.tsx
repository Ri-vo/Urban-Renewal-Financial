import { useCallback, useEffect, useRef, useState } from 'react';
import type { ComponentType } from 'react';
import type { Comparison, ReviewRequest, Session } from '../../contracts';
import { reviewState } from '../../state';
import { addDeal, draftKey, emptyPipeline, identityFromSession, identityStatus, readPipeline, savePipeline, siteReference, siteReferences, updateDeal, withBoundDraft } from './pipeline';
import type { DealCase, Pipeline } from './pipeline';
import { ProposalMatrix } from './ProposalMatrix';
import type { DealSourceReview } from './pipeline-matrix';
import { proposalOverview } from './proposal-overview';
import { useWorkspace } from '../../shared/design/WorkspaceShell';
import { Workspace165Header, Workspace165Start, Workspace165Review } from '../peak-165/Workspace165';
import { readProposalNote, saveProposalNote } from './proposal-note';
import { ManagementController } from '../management/ManagementController';

export interface LiveReview {
  session: Session;
  pair: { reply: Comparison; baseline: Session } | null;
  lastRun: Session | null;
  baseline: ReviewRequest | null;
  screeningTemplate: Session['view'] | null;
  needsRefresh: boolean;
  decisionInherited: boolean;
}
export interface ReviewWorkspaceProps {
  entryRequest?: { mode: 'candidate' | 'assumed'; sequence: number };
  onEntryHandled?: () => void;
  draftStorageKey?: string;
  caseLabel?: string;
  manualCase?: boolean;
  onCapture?: (live: LiveReview, rawDraft: string, entryMode: 'candidate' | 'assumed') => boolean;
  onRebound?: (origin: LiveReview, target: LiveReview, rawDraft: string) => boolean;
  liveReview?: LiveReview;
  retainLiveReview?: (live: LiveReview) => void;
  onBusyChange?: (busy: boolean) => void;
  onDraftSaved?: () => void;
  proposalId?: string;
  memoRevision?: number;
}
export function PipelineWorkspace({ Review }: { Review: ComponentType<ReviewWorkspaceProps> }) {
  const { page, navigate, management, reloadManagement, openManagement } = useWorkspace();
  const [homeTab, setHomeTab] = useState<'start' | 'existing'>('start');
  const [search, setSearch] = useState('');
  const [loaded] = useState(() => {
    try { return readPipeline(sessionStorage); }
    catch { return { value: emptyPipeline(), warning: '탭 저장 접근 실패 · 현재 화면에서만 유지' }; }
  });
  const [pipeline, setPipeline] = useState(loaded.value);
  const [identityIssues, setIdentityIssues] = useState(() => new Map<string, string>());
  const liveReviews = useRef(new Map<string, LiveReview>());
  const reboundContexts = useRef(new Set<string>());
  const [message, setMessage] = useState(loaded.warning);
  const [busy, setBusy] = useState(false);
  const [, setDraftRevision] = useState(0);
  const [memoDraft, setMemoDraft] = useState('');
  const [memoRevision, setMemoRevision] = useState(0);
  const onDraftSaved = useCallback(() => setDraftRevision(value => value + 1), []);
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
    ? null : Array.from(overviews.values()).filter(item => item.decision === '보류').length;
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
  function commit(next: Pipeline, successAnnouncement?: string) {
    if (loaded.warning) { setMessage(loaded.warning); return false; }
    try {
      savePipeline(sessionStorage, next);
      setPipeline(next);
      setMessage(successAnnouncement
        ? `${successAnnouncement} · 동일 탭에 임시 보관했습니다. 계산 결과는 저장하지 않습니다.`
        : '동일 탭 임시 보관 · 계산 결과는 저장하지 않습니다.');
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
      const registered = commit(next, `제안 등록 완료: ${deal.display_name}`);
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
    if (!registered || active || !siteReference(evidence.identity)) return false;
    // The new DealCase owns this Atlas session; grouping never shares it with another case.
    liveReviews.current.set(id, live);
    return true;
  }
  const reviewId = active?.local_deal_id ?? 'legacy-review';
  function openRebound(origin: LiveReview, target: LiveReview, rawDraft: string) {
    const { mapping, source } = target.session.view;
    const name = source.records?.[0]?.fields.site_name?.value;
    const id = crypto.randomUUID();
    if (!register({ local_deal_id: id, display_name: typeof name === 'string' ? name : mapping.site_id,
      entry_origin: 'atlas', provenance: `Recorded · ${source.source_version} · ${source.snapshot_id}`,
      official_id_hint: '', lifecycle: 'active', created_at: new Date().toISOString(),
      ...identityFromSession(target.session) }, rawDraft)) return false;
    liveReviews.current.set(reviewId, origin);
    liveReviews.current.set(id, target);
    reboundContexts.current.add(reviewId);
    reboundContexts.current.add(id);
    pendingDetailFocus.current = id;
    return true;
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
    if (!commit(updateDeal(pipeline, deal.local_deal_id, { lifecycle: archiving ? 'archived' : 'active' }),
      `${deal.display_name} · ${archiving ? '아카이브 완료' : '다시 활성화 완료'}`)) pendingArchiveFocus.current = false;
  }
  function openDeal(deal: DealCase) {
    pendingDetailFocus.current = deal.local_deal_id;
    if (!commit({ ...pipeline, activeId: deal.local_deal_id }, `제안 상세 열기 완료: ${deal.display_name}`)) pendingDetailFocus.current = null;
    // When the selected case is already active, React may not rerun the effect.
    if (pipeline.activeId === deal.local_deal_id) detailHeadingRef.current?.focus();
  }
  const references = siteReferences({ ...pipeline, cases: referenceCases });
  const activeId = active?.local_deal_id;
  useEffect(() => {
    if (!activeId) { setMemoDraft(''); return; }
    try {
      const current = readProposalNote(sessionStorage, activeId);
      if (current.state === 'unavailable') {
        setMessage('검토 메모의 저장 형식이 올바르지 않습니다 · 이전 내용을 변경하지 않습니다');
        setMemoDraft('');
      } else setMemoDraft(current.note);
    } catch {
      setMemoDraft('');
      setMessage('검토 메모를 읽을 수 없습니다 · 기존 자료는 유지됩니다');
    }
  }, [activeId]);

  function saveMemo() {
    if (!activeId || loaded.warning) return;
    try {
      saveProposalNote(sessionStorage, activeId, memoDraft);
      setMemoRevision(value => value + 1);
      setMessage('검토 메모를 저장했습니다 · 원본 출처와 판단은 변경하지 않았습니다');
    } catch {
      setMessage('검토 메모 저장 실패 · 기존 자료는 유지됩니다');
    }
  }

  const viewProposals = referenceCases.map(deal => ({
    id: deal.local_deal_id,
    title: deal.display_name,
    site: deal.identity?.selectedSiteId ?? (deal.official_id_hint ? '사업지 참고값 · ' + deal.official_id_hint : '사업지 연결 미확인'),
    status: overviews.get(deal.local_deal_id)?.decision ?? '미판정',
    archived: deal.lifecycle === 'archived',
    description: overviews.get(deal.local_deal_id)?.detail ?? '판단 기록 미확인',
    provenance: deal.provenance,
    createdAt: deal.created_at,
    identityExplanation: identityStatus(deal, referenceCases, references),
  }));
  const viewSelected = viewProposals.find(item => item.id === activeId) ?? null;
  const managedProjects = management.projects.map(project => {
    const linked = cases.find(deal => deal.local_deal_id === project.proposalId);
    return { id: project.id, baselineVersion: project.baselineVersion,
      title: linked?.display_name ?? '등록 제안 · ' + project.proposalId };
  });
  return <>
    <div data-workspace-page="home" className="v165-home" hidden={page !== 'home'}>
      <Workspace165Header tab={homeTab} onTabChange={setHomeTab} counts={[
        { label: '검토 중인 제안', value: loaded.warning ? null : cases.filter(deal => deal.lifecycle === 'active').length },
        { label: '사업지 연결', value: loaded.warning ? null : cases.filter(deal => !!siteReference(deal.identity)).length },
        { label: '수동 보류', value: loaded.warning ? null : heldCount },
        { label: '보관함', value: loaded.warning ? null : cases.filter(deal => deal.lifecycle === 'archived').length },
      ]} />
      {message && <p className="v165-status" role="status">{message}</p>}
      {homeTab === 'start' && <Workspace165Start entries={[
        { id: 'atlas', eyebrow: '후보 탐색', title: '새 사업지 찾기',
          description: '후보 목록과 출처를 살펴보고 다음에 검토할 사업지를 고릅니다',
          actionLabel: '후보 탐색 열기', onOpen: () => {
            setPipeline(value => ({ ...value, activeId: null }));
            setEntryRequest(value => ({ mode: 'candidate', sequence: (value?.sequence ?? 0) + 1 }));
            navigate('atlas');
          }},
        { id: 'proposal', eyebrow: '기존 제안', title: '받은 제안 검토',
          description: '사업지와 제안을 구분하고, 제안별 판단과 메모를 확인합니다',
          actionLabel: '제안 목록 열기', onOpen: () => setHomeTab('existing') },
        { id: 'assumed', eyebrow: '명시 가정', title: '가정으로 경제성 검토',
          description: '확인된 사업지와 별도로, 범위를 정한 가정을 두고 검토합니다',
          actionLabel: '가정 분석 열기', onOpen: () => {
            setPipeline(value => ({ ...value, activeId: null }));
            setEntryRequest(value => ({ mode: 'assumed', sequence: (value?.sequence ?? 0) + 1 }));
            navigate('finance');
          }},
      ]} managed={{ status: management.status, projects: managedProjects }}
        onRetryManagement={reloadManagement} onOpenManagement={openManagement} disabled={busy} />}
      {homeTab === 'existing' && <Workspace165Review
        proposals={viewProposals} selected={viewSelected} search={search} onSearchChange={setSearch}
        showArchived={showArchived} onToggleArchived={() => setShowArchived(value => !value)}
        warning={loaded.warning} busy={busy} onOpenManagement={openManagement} memo={memoDraft} onMemoChange={setMemoDraft}
        onSaveMemo={saveMemo} nameInputRef={proposalName} detailTitleRef={detailHeadingRef} archiveButtonRef={archiveToggleRef}
        onCreate={({ name, provenance, official }) => {
          if (!name) return false;
          return register({
            local_deal_id: crypto.randomUUID(), display_name: name, entry_origin: 'manual_proposal',
            provenance, official_id_hint: official, lifecycle: 'active',
            created_at: new Date().toISOString(), identity: null,
            identityReason: '사용자 제안 · 공식 식별·위치·판본 미확인, 자동 통합 차단',
          });
        }}
        onOpen={id => { const deal = cases.find(item => item.local_deal_id === id); if (deal) openDeal(deal); }}
        onArchive={id => { const deal = cases.find(item => item.local_deal_id === id); if (deal) changeArchiveState(deal); }}
        onResume={() => navigate('finance')}
        onEvidence={() => navigate('screening')}
        onIndependent={() => {
          setPipeline(value => ({ ...value, activeId: null }));
          setEntryRequest(value => ({ mode: 'assumed', sequence: (value?.sequence ?? 0) + 1 }));
          navigate('finance');
        }}
        onUpdateMetadata={({ title, provenance }) => {
          if (active) commit(updateDeal(pipeline, active.local_deal_id, { display_name: title, provenance }));
        }}
        relatedManagement={managedProjects.filter(project => management.status === 'ready' &&
          management.projects.some(item => item.id === project.id && item.proposalId === activeId))}
        advancedContent={pipeline.cases.length >= 2 &&
          <ProposalMatrix cases={pipeline.cases} busy={busy} onOpen={openDeal}
            onSourceReviewed={recordSourceReviews} />}
      />}
    </div>
    <div data-workspace-page="management" hidden={page !== 'management'}><ManagementController active={page === 'management'} /></div>
    <Review key={active?.local_deal_id ?? 'legacy-review'} entryRequest={active ? undefined : entryRequest} draftStorageKey={active ? draftKey(active.local_deal_id) : undefined}
      liveReview={liveReviews.current.get(reviewId)} retainLiveReview={reboundContexts.current.has(reviewId) || (activeId && siteReference(active?.identity ?? null)) ? live => liveReviews.current.set(reviewId, live) : undefined}
      onRebound={openRebound} onEntryHandled={() => setEntryRequest(undefined)} onDraftSaved={onDraftSaved}
      caseLabel={active?.display_name} manualCase={active?.entry_origin === 'manual_proposal'} proposalId={active?.local_deal_id} memoRevision={memoRevision} onCapture={capture} onBusyChange={setBusy} />
  </>;
}
