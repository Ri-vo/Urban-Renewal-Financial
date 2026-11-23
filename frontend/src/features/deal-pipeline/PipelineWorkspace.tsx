import { useCallback, useEffect, useRef, useState } from 'react';
import type { ComponentType } from 'react';
import type { Comparison, ReviewRequest, Session } from '../../contracts';
import { reviewState } from '../../state';
import { addDeal, draftKey, emptyPipeline, identityFromSession, identityStatus, readPipeline, savePipeline, siteReference, siteReferences, updateDeal, withBoundDraft } from './pipeline';
import type { DealCase, Pipeline } from './pipeline';
import { ProposalMatrix } from './ProposalMatrix';
import type { DealSourceReview } from './pipeline-matrix';
import { proposalOverview } from './proposal-overview';
import { readProposalMemo, saveProposalMemo } from './proposal-memo';
import { ManagementWorkspace } from '../management/ManagementWorkspace';
import { PageHeading, useWorkspace } from '../../shared/design/WorkspaceShell';
import { Button, Tabs } from '../../previews/evidence-and-claims/primitives';
import { StatusBadge } from '../../shared/ui/StatusBadge';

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
    if (!activeId || page !== 'home') return;
    try {
      const memo = readProposalMemo(sessionStorage, activeId);
      setMemoDraft(memo.state === 'unavailable' ? '' : memo.note);
    } catch { setMessage('검토 메모를 읽지 못했습니다 · 기존 자료는 유지됩니다'); }
  }, [activeId, page, memoRevision]);
  function applyMemo() {
    if (!activeId || loaded.warning) return;
    try {
      saveProposalMemo(sessionStorage, activeId, memoDraft);
      setMemoRevision(value => value + 1);
      setMessage('제안 검토 메모를 동일 탭에 보관했습니다 · 원본 출처와 판단은 변경하지 않았습니다');
    } catch { setMessage('검토 메모를 보관하지 못했습니다 · 기존 저장 자료는 유지됩니다'); }
  }
  function openIndependentAssumption() {
    setPipeline(value => ({ ...value, activeId: null }));
    setEntryRequest(value => ({ mode: 'assumed', sequence: (value?.sequence ?? 0) + 1 }));
    navigate('finance');
  }
  function proposalSite(deal: DealCase) {
    return deal.identity?.selectedSiteId ?? (deal.official_id_hint ? '사업지 참고값 · ' + deal.official_id_hint : '사업지 연결 미확인');
  }
  return <>
    <div data-workspace-page="home" hidden={page !== 'home'}>
      <PageHeading title={homeTab === 'start' ? '업무 시작하기' : '기존 제안 검토'}>후보 탐색, 받은 제안 검토, 가정 분석 중 지금 할 일을 고르세요</PageHeading>
      <div className="peak-section-head peak-home-toolbar">
        <div className="peak-kpis" aria-label="제안 현황">
          {([
            [loaded.warning ? null : cases.filter(deal => deal.lifecycle === 'active').length, '검토 중인 제안'],
            [loaded.warning ? null : cases.filter(deal => !!siteReference(deal.identity)).length, '사업지 연결'],
            [loaded.warning ? null : heldCount, '수동 보류'],
            [loaded.warning ? null : cases.filter(deal => deal.lifecycle === 'archived').length, '보관함'],
          ] as const).map(([value, label]) => <div key={label}><strong>{value ?? '확인 불가'}{value !== null && <small>건</small>}</strong><span>{label}</span></div>)}
        </div>
        <Tabs labels={['업무 시작', '기존 제안 검토']} value={homeTab === 'start' ? '업무 시작' : '기존 제안 검토'} onChange={label => setHomeTab(label === '업무 시작' ? 'start' : 'existing')} />
      </div>
      <p className="peak-status" role="status">{message}</p>
      {homeTab === 'start' && <section aria-label="세 가지 업무 진입" className="peak-three">
        {[
          { image: 'entry-atlas', stage: '후보 탐색', title: '새 사업지 찾기', description: '후보 목록과 출처를 살펴보고 다음에 검토할 사업지를 고릅니다', label: '후보 탐색 열기', action: () => {
            setPipeline(value => ({ ...value, activeId: null }));
            setEntryRequest(value => ({ mode: 'candidate', sequence: (value?.sequence ?? 0) + 1 })); navigate('atlas');
          } },
          { image: 'entry-proposal', stage: '기존 제안', title: '받은 제안 검토', description: '사업지와 제안을 구분하고, 제안별 판단과 메모를 확인합니다', label: '제안 목록 열기', action: () => setHomeTab('existing') },
          { image: 'entry-assumed', stage: '명시 가정', title: '가정으로 경제성 검토', description: '확인된 사업지와 별도로, 범위를 정한 가정을 두고 검토합니다', label: '가정 분석 열기', action: () => {
            setPipeline(value => ({ ...value, activeId: null }));
            setEntryRequest(value => ({ mode: 'assumed', sequence: (value?.sequence ?? 0) + 1 })); navigate('finance');
          } },
        ].map(item => <article className="card peak-entry-card" key={item.image}><div className="peak-inset"><img src={`/design/peak-v04/${item.image}.svg`} alt="" /></div><div><small>{item.stage}</small><h3>{item.title}</h3><p>{item.description}</p><Button disabled={busy} onClick={item.action}>{item.label}</Button></div></article>)}
      </section>}
      {homeTab === 'start' && <section className="peak-managed-projects" aria-labelledby="peak-management-title">
        <div className="peak-section-head">
          <h2 id="peak-management-title">관리 중인 사업</h2>
          {(management.status === 'error' || management.status === 'unconfigured') &&
            <button type="button" className="secondary" onClick={reloadManagement}>다시 조회</button>}
        </div>
        {management.status === 'loading' && <p role="status" className="peak-managed-empty">관리 사업을 조회하고 있습니다</p>}
        {management.status === 'unconfigured' && <p role="status" className="peak-managed-empty">사업관리 저장소가 연결되지 않았습니다 · 등록 사업과 변경 건수는 확인할 수 없습니다</p>}
        {management.status === 'error' && <p role="status" className="peak-managed-empty">관리 사업 조회 실패 · 이전 결과를 임의로 표시하지 않습니다</p>}
        {management.status === 'ready' && (management.projects.length ? (
          <ul className="peak-managed-list">
            {management.projects.map(project => {
              const linkedDeal = cases.find(deal => deal.local_deal_id === project.proposalId);
              return <li key={project.id} className="peak-managed-row">
                <strong>{linkedDeal?.display_name ?? `등록 제안 · ${project.proposalId}`}</strong>
                <div className="peak-managed-badges">
                  <StatusBadge label={`기준계획 v${project.baselineVersion}`} />
                  <span className="peak-managed-unknown">미처리 변경 건수 미연결</span>
                </div>
                <button type="button" className="secondary" onClick={() => openManagement(project.id)}>관리 페이지</button>
              </li>;
            })}
          </ul>
        ) : <p className="peak-managed-empty">등록된 관리 사업이 없습니다</p>)}
      </section>}
      {homeTab === 'existing' && <div className="peak-proposal-screen">
        <div className="peak-proposal-toolbar">
          <form className="peak-proposal-register" onSubmit={event => {
            event.preventDefault();
            const fields = new FormData(event.currentTarget);
            const name = String(fields.get('name') ?? '').trim();
            if (!name) return;
            const saved = register({
              local_deal_id: crypto.randomUUID(), display_name: name, entry_origin: 'manual_proposal',
              provenance: String(fields.get('provenance') ?? ''), official_id_hint: String(fields.get('official') ?? ''),
              lifecycle: 'active', created_at: new Date().toISOString(), identity: null,
              identityReason: '사용자 제안 · 공식 식별·위치·판본 미확인, 자동 통합 차단',
            });
            if (saved) event.currentTarget.reset();
          }}>
            <fieldset disabled={busy || !!loaded.warning}>
              <legend className="peak-sr-only">수동 제안 등록</legend>
              <div className="peak-proposal-add">
                <label>제안 이름<input ref={proposalName} name="name" placeholder="예: 중앙역 제안" required maxLength={120} /></label>
                <Button type="submit">화면에 제안 추가</Button>
              </div>
              <details className="peak-inset peak-proposal-source-tools">
                <summary>제안 출처·참고값 입력</summary>
                <label>제안 자료·출처<textarea name="provenance" maxLength={2000} /></label>
                <label>공식 Site ID 참고값 (선택·미확인)<input name="official" maxLength={200} /></label>
              </details>
            </fieldset>
          </form>
          <div className="peak-proposal-filters">
            <label>제안 검색<input type="search" value={search} placeholder="이름 또는 사업지" onChange={event => setSearch(event.target.value)} /></label>
            <Button ref={archiveToggleRef} aria-pressed={showArchived} onClick={() => setShowArchived(value => !value)}>
              {showArchived ? '진행 중 제안 보기' : '보관함 보기 · ' + cases.filter(deal => deal.lifecycle === 'archived').length + '건'}
            </Button>
          </div>
        </div>
        <div className="peak-proposal-review">
          <section aria-label="제안 목록">
            <h2 id="workspace-entry-heading" tabIndex={-1}>{showArchived ? '보관함' : '현재 검토 대상'}</h2>
            <div className="peak-proposal-results">
              <ul className="peak-proposal-list">
                {referenceCases.filter(deal => (showArchived ? deal.lifecycle === 'archived' : deal.lifecycle === 'active') &&
                  [deal.display_name, proposalSite(deal)].some(value => value.toLocaleLowerCase().includes(search.toLocaleLowerCase()))
                ).map(deal => {
                  const overview = proposalOverview({ getItem: key => sessionStorage.getItem(key) }, deal.local_deal_id);
                  const summaryId = 'proposal-summary-' + deal.local_deal_id;
                  return <li key={deal.local_deal_id}>
                    <button type="button" aria-pressed={deal.local_deal_id === activeId}
                      aria-describedby={summaryId} disabled={busy} onClick={() => openDeal(deal)} className="peak-proposal-row">
                      <span><strong>{deal.display_name}</strong><span className="peak-proposal-site">{proposalSite(deal)}</span></span>
                      <StatusBadge label={deal.lifecycle === 'archived' ? '보관됨' : overview.decision} />
                    </button>
                    <p className="peak-sr-only" id={summaryId}>{identityStatus(deal, referenceCases, references)} · {overview.action}</p>
                  </li>;
                })}
              </ul>
              {!referenceCases.some(deal => (showArchived ? deal.lifecycle === 'archived' : deal.lifecycle === 'active') &&
                [deal.display_name, proposalSite(deal)].some(value => value.toLocaleLowerCase().includes(search.toLocaleLowerCase()))) &&
                <p className="peak-proposal-empty">{showArchived ? '보관한 제안이 없습니다' : pipeline.cases.length ? '검색 조건에 맞는 제안이 없습니다' : '등록된 제안이 없습니다'}</p>}
            </div>
          </section>
          {active ? <aside className="peak-proposal-detail" aria-label="현재 제안 상세">
            <div className="peak-proposal-identity">
              <h2 ref={detailHeadingRef} tabIndex={-1}>{active.display_name}</h2>
              <StatusBadge label={active.lifecycle === 'archived' ? '보관됨' : overviews.get(active.local_deal_id)?.decision ?? '미선택'} />
            </div>
            <p className="peak-proposal-site">{proposalSite(active)}</p>
            <div className="peak-proposal-warning">
              <strong>현재 계산 결과 없음 · 입력과 메모만 검토</strong>
              <span>과거 판단은 현재 결과가 아닙니다</span>
              <span>같은 사업지의 다른 제안과 자동으로 합치지 않습니다</span>
            </div>
            <form className="peak-proposal-memo" key={active.local_deal_id} onSubmit={event => { event.preventDefault(); applyMemo(); }}>
              <label htmlFor="peak-proposal-review-note">검토 메모</label>
              <textarea id="peak-proposal-review-note" maxLength={2000} rows={4} value={memoDraft}
                disabled={busy || !!loaded.warning} onChange={event => setMemoDraft(event.target.value)} />
              <div className="peak-proposal-actions">
                <Button type="submit" kind="primary" disabled={busy || !!loaded.warning}>메모 반영</Button>
                <Button disabled={busy || !!loaded.warning} onClick={() => changeArchiveState(active)}>
                  {active.lifecycle === 'active' ? '보관' : '보관 해제'}
                </Button>
              </div>
            </form>
            <details className="peak-proposal-history"><summary>이력·출처·복원 범위 확인</summary>
              <p>{overviews.get(active.local_deal_id)?.detail ?? '검토 기록 미확인'}</p>
              <p>{identityStatus(activeReference ?? active, referenceCases, references)}</p>
              <p>원본 제안·출처: {active.provenance || '미확인'}</p>
              <p>제안 생성: {active.created_at} · 저장은 동일 탭 임시 보관이며 판단 이력 API 미연결</p>
              <details className="peak-proposal-metadata-editor"><summary>제안 이름·원본 출처 수정 (고급)</summary>
                <form key={active.local_deal_id} onSubmit={event => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  commit(updateDeal(pipeline, active.local_deal_id, {
                    display_name: String(form.get('title') ?? ''),
                    provenance: String(form.get('details') ?? ''),
                  }));
                }}>
                  <fieldset disabled={busy || !!loaded.warning}>
                    <label>현재 제안명<input name="title" required maxLength={120} defaultValue={active.display_name} /></label>
                    <label>현재 제안 출처<textarea name="details" maxLength={2000} defaultValue={active.provenance} /></label>
                    <Button type="submit">제안 정보 적용</Button>
                  </fieldset>
                </form>
              </details>
            </details>
            {management.status === 'ready' && management.projects.filter(project => project.proposalId === active.local_deal_id).map(project =>
              <section key={project.id} className="peak-proposal-managed">
                <strong>연결된 관리 사업</strong>
                <span>기준계획 v{project.baselineVersion}</span><button type="button" className="secondary" onClick={() => openManagement(project.id)}>관리 페이지 열기</button>
              </section>)}
            <div className="peak-proposal-bottom-actions">
              <Button disabled={busy} onClick={() => navigate('finance')}>이 제안으로 재개</Button>
              <Button disabled={busy} onClick={() => navigate('screening')}>근거 확인</Button>
              <Button disabled={busy} onClick={openIndependentAssumption}>독립 가정 분석</Button>
            </div>
          </aside> : <aside className="peak-proposal-detail" aria-label="현재 제안 상세">
            <h2>제안 상세</h2>
            <p className="muted">목록에서 검토할 제안을 고르세요</p>
          </aside>}
        </div>
        <p className="muted peak-proposal-storage">입력·판단·메모는 동일 탭에 임시 보관하며 계산 결과는 저장하지 않습니다</p>
      </div>}
      {homeTab === 'existing' && pipeline.cases.length >= 2 && <details className="peak-inset peak-proposal-matrix-tools"><summary>제안별 출처 비교 · 추가 검증</summary>
        <section className="card"><ProposalMatrix cases={pipeline.cases} busy={busy} onOpen={openDeal} onSourceReviewed={recordSourceReviews} /></section>
      </details>}
    </div>
    <div data-workspace-page="management" hidden={page !== 'management'}><ManagementWorkspace active={page === 'management'} /></div>
    <Review key={active?.local_deal_id ?? 'legacy-review'} entryRequest={active ? undefined : entryRequest} draftStorageKey={active ? draftKey(active.local_deal_id) : undefined}
      liveReview={liveReviews.current.get(reviewId)} retainLiveReview={reboundContexts.current.has(reviewId) || (activeId && siteReference(active?.identity ?? null)) ? live => liveReviews.current.set(reviewId, live) : undefined}
      onRebound={openRebound} onEntryHandled={() => setEntryRequest(undefined)} onDraftSaved={onDraftSaved}
      caseLabel={active?.display_name} manualCase={active?.entry_origin === 'manual_proposal'} proposalId={active?.local_deal_id} memoRevision={memoRevision} onCapture={capture} onBusyChange={setBusy} />
  </>;
}
