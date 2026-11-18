import { useCallback, useEffect, useRef, useState } from 'react';
import type { ComponentType } from 'react';
import type { Comparison, ReviewRequest, Session } from '../../contracts';
import { reviewState } from '../../state';
import { addDeal, draftKey, emptyPipeline, identityFromSession, identityStatus, readPipeline, savePipeline, siteReference, siteReferences, updateDeal, withBoundDraft } from './pipeline';
import type { DealCase, Pipeline } from './pipeline';
import { ProposalMatrix } from './ProposalMatrix';
import type { DealSourceReview } from './pipeline-matrix';
import { proposalOverview } from './proposal-overview';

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
}
export function PipelineWorkspace({ Review }: { Review: ComponentType<ReviewWorkspaceProps> }) {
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
  }, [active?.local_deal_id]);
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
  return <>
    <section className="card" aria-label="세 가지 업무 진입">
      <h2 id="workspace-entry-heading" tabIndex={-1}>오늘 이어갈 검토를 선택하세요</h2>
      <div className="workspace-entries">
        <div><button disabled={busy} onClick={() => {
          setPipeline(value => ({ ...value, activeId: null }));
          setEntryRequest(value => ({ mode: 'candidate', sequence: (value?.sequence ?? 0) + 1 }));
        }}>후보를 새로 찾기</button><p>Atlas에서 후보 자료와 출처를 확인합니다.</p></div>
        <div><button disabled={busy} onClick={() => {
          proposalName.current?.focus(); proposalName.current?.scrollIntoView({ block: 'center' });
        }}>기존 제안 검토</button><p>Pipeline에서 제안별로 저장한 입력과 판단을 이어갑니다.</p></div>
        <div><button disabled={busy} onClick={() => {
          setPipeline(value => ({ ...value, activeId: null }));
          setEntryRequest(value => ({ mode: 'assumed', sequence: (value?.sequence ?? 0) + 1 }));
        }}>새 가정 경제성 검토</button><p>사업지 연결 없이 수지 가정을 입력합니다.</p></div>
      </div>
    </section>
    <section className="card" aria-label="Deal Pipeline">
      <h2>Deal Pipeline · 기존 사업 제안</h2>
      <p>Atlas 후보와 수동 제안을 같은 탭에서 보관합니다. local Deal ID는 공식 사업 ID가 아닙니다. 다른 탭·기기·탭 종료 후 복구는 보장하지 않습니다.</p>
      <p role="status">{message}</p>
      <form onSubmit={event => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        const name = String(fields.get('name') ?? '').trim();
        if (!name) return;
        const saved = register({ local_deal_id: crypto.randomUUID(), display_name: name, entry_origin: 'manual_proposal',
          provenance: String(fields.get('provenance') ?? ''), official_id_hint: String(fields.get('official') ?? ''),
          lifecycle: 'active', created_at: new Date().toISOString(), identity: null,
          identityReason: '사용자 제안 · 공식 식별·위치·판본 미확인, 자동 통합 차단' });
        if (saved) event.currentTarget.reset();
      }}><fieldset disabled={busy || !!loaded.warning}><legend>수동 제안 등록</legend><div className="fields">
        <label>제안명<input ref={proposalName} name="name" required maxLength={120} /></label>
        <label>제안 자료·출처<textarea name="provenance" maxLength={2000} /></label>
        <label>공식 Site ID 참고값 (선택·미확인)<input name="official" maxLength={200} /></label>
      </div><button>제안 등록</button></fieldset></form>
      <button ref={archiveToggleRef} type="button" className="secondary" aria-pressed={showArchived} onClick={() => setShowArchived(value => !value)}>아카이브 포함</button>
      {!pipeline.cases.length && <p>보관한 제안이 없습니다. 수동 제안을 등록하거나 아래 Atlas 검토를 보관하세요.</p>}
      <ul className="pipeline-overview">{referenceCases.filter(deal => showArchived || deal.lifecycle === 'active').map(deal => {
        const overview = proposalOverview({ getItem: key => sessionStorage.getItem(key) }, deal.local_deal_id);
        const number = pipeline.cases.findIndex(item => item.local_deal_id === deal.local_deal_id) + 1;
        const summaryId = `proposal-summary-${deal.local_deal_id}`;
        return <li key={deal.local_deal_id}>
          <div className="pipeline-row-actions"><span className="muted">제안 {number}</span>
          <button aria-describedby={summaryId} disabled={busy} onClick={() => openDeal(deal)}>{deal.display_name} · 열기</button>
          <button className="secondary" disabled={busy || !!loaded.warning} onClick={() => changeArchiveState(deal)}>{deal.lifecycle === 'active' ? '아카이브' : '다시 활성화'}</button>
          </div>
          <p id={summaryId}><strong>저장된 수동 판단: {overview.decision}</strong> · {overview.action}</p>
          <p>{identityStatus(deal, referenceCases, references)} · {deal.lifecycle === 'active' ? '현재 목록' : '보관함'}</p>
          <details><summary>제안 {number} 출처·연결·복원 범위</summary><p>{overview.detail}</p>
          </details>
        </li>;
      })}</ul>
      <button className="secondary" disabled={busy} onClick={() => commit({ ...pipeline, activeId: null })}>Atlas · 기존 검토로 돌아가기</button>
      {active && <aside aria-label="현재 제안 상세">
        <h3 ref={detailHeadingRef} tabIndex={-1}>{active.display_name}</h3>
        <p>독립 제안 · 보관은 삭제나 사업 부적합 판정이 아닙니다. 입력·메모를 복원한 뒤 현재 조건을 재확인하세요.</p>
        <details><summary>현재 제안의 출처·식별 상세</summary>
        <p>local Deal ID {active.local_deal_id} · {active.lifecycle}</p>
        <p>{identityStatus(activeReference ?? active, referenceCases, references)}</p>
        <p>공식 Site ID: {activeReference?.identity?.selectedSiteId ? activeReference.identity.officialId : active.official_id_hint || '미확인'}</p>
        <p>원본 제안·출처: {active.provenance || 'Unknown'}</p>
        </details>
        <form onSubmit={event => {
          event.preventDefault(); const form = new FormData(event.currentTarget);
          commit(updateDeal(pipeline, active.local_deal_id, { display_name: String(form.get('title') ?? ''), provenance: String(form.get('details') ?? '') }));
        }} key={active.local_deal_id}><fieldset disabled={busy || !!loaded.warning}><legend>현재 제안 편집</legend>
          <label>현재 제안명<input name="title" required maxLength={120} defaultValue={active.display_name} /></label>
          <label>현재 제안 출처<textarea name="details" maxLength={2000} defaultValue={active.provenance} /></label>
          <button>제안 정보 적용</button>
        </fieldset></form>
      </aside>}
    </section>
    {pipeline.cases.length >= 2 && <section className="card"><ProposalMatrix cases={pipeline.cases} busy={busy}
      onOpen={openDeal} onSourceReviewed={recordSourceReviews} /></section>}
    <Review key={active?.local_deal_id ?? 'legacy-review'} entryRequest={active ? undefined : entryRequest} draftStorageKey={active ? draftKey(active.local_deal_id) : undefined}
      liveReview={liveReviews.current.get(reviewId)}
      retainLiveReview={reboundContexts.current.has(reviewId) || (activeId && siteReference(active?.identity ?? null))
        ? live => liveReviews.current.set(reviewId, live) : undefined}
      onRebound={openRebound}
      onEntryHandled={() => setEntryRequest(undefined)}
      onDraftSaved={onDraftSaved}
      caseLabel={active?.display_name} manualCase={active?.entry_origin === 'manual_proposal'} onCapture={capture} onBusyChange={setBusy} />
  </>;
}
