import { useEffect, useId, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiError, createApiClient } from './api';
import { CandidateSelection } from './features/site-selection/CandidateSelection';
import { CandidateSummary } from './features/screening/ScreeningSummary';
import type { Source } from './features/site-selection/CandidateSelection';
import { Composition, reviewInterestRate } from './features/finance/FinanceAssumptionForm';
import type { CompositionDraft } from './features/finance/FinanceAssumptionForm';
import { FinanceScheduleEditor } from './features/finance/FinanceScheduleEditor';
import { Finance } from './features/finance/FinanceResults';
import { Redevelopment } from './features/redevelopment/RedevelopmentReview';
import { RecordedRebind } from './features/recorded-rebind/RecordedRebind';
import { SpatialStudio } from './features/spatial-studio/SpatialStudio';
import { capturePlan, planFootprint, validFootprint } from './features/spatial-studio/studio-model';
import { FinanceAssumptionNotice } from './features/finance/finance-disclosure';
import { RiskWorkspace } from './features/risk/RiskWorkspace';
import { ScenarioComparison } from './features/scenario-comparison/ScenarioComparison';
import { DecisionBrief, readReview, saveReview } from './features/decision-brief/DecisionBrief';
import type { ReviewNote } from './features/decision-brief/DecisionBrief';
import { judgmentEvidence } from './features/evidence/evidence-reader';
import { selectable, selectionSchema } from './contracts';
import type { Command, Comparison, ReviewRequest, Session, SourceSelection } from './contracts';
import { hideResult, reviewState } from './state';
import './features/site-selection/d4-product.css';
import './review.css';
import './features/site-selection/source-matrix.css';
import './previews/evidence-and-claims/tokens.css';
import './previews/evidence-and-claims/product.css';
import './features/redevelopment/product.css';
import { PipelineWorkspace } from './features/deal-pipeline/PipelineWorkspace';
import type { ReviewWorkspaceProps } from './features/deal-pipeline/PipelineWorkspace';
import { SalesTiming } from './features/scenario-comparison/SalesTiming';
import type { TimingReply } from './features/scenario-comparison/sales-timing-contract';

const api = createApiClient();
const blankNote: ReviewNote = { decision: '', note: '' };

function sameInputContext(saved: ReviewRequest, current: ReviewRequest) {
  return saved.contract_version === current.contract_version && saved.model_version === current.model_version &&
    saved.plan.site_id === current.plan.site_id && saved.plan.plan_id === current.plan.plan_id &&
    saved.plan.source_version === current.plan.source_version && saved.scenario.site_id === current.scenario.site_id &&
    saved.scenario.plan_id === current.scenario.plan_id && saved.scenario.scenario_id === current.scenario.scenario_id &&
    saved.scenario.plan_version === saved.plan.version;
}

function App({ draftStorageKey, caseLabel, manualCase, onCapture, onBusyChange, entryRequest, onEntryHandled, onDraftSaved,
  liveReview, retainLiveReview, onRebound }: ReviewWorkspaceProps) {
  const entryHeading = useRef<HTMLHeadingElement>(null);
  const screeningHeading = useRef<HTMLHeadingElement>(null);
  const [session, setSession] = useState<Session | null>(liveReview?.session ?? null);
  const [busy, setBusy] = useState(false);
  const [financeMode, setFinanceMode] = useState<'finance' | 'risk' | 'redevelopment' | 'spatial'>('finance');
  const [needsRefresh, setNeedsRefresh] = useState(liveReview?.needsRefresh ?? false);
  const [saved, setSaved] = useState(() => readReview(draftStorageKey));
  const [decisionInherited, setDecisionInherited] = useState(liveReview?.decisionInherited ?? !!saved?.decision);
  const [decisionBasis, setDecisionBasis] = useState<ReviewRequest | null>(saved?.decisionBasis ?? null);
  const [caseName, setCaseName] = useState(saved?.case ?? 'synthetic');
  const [entryMode, setEntryMode] = useState<'candidate' | 'assumed'>(saved?.entryMode ?? 'candidate');
  const [review, setReview] = useState<ReviewNote>(saved ? { decision: saved.decision, note: saved.note, judgmentEvidence: saved.judgmentEvidence } : blankNote);
  const [message, setMessage] = useState(liveReview ? '이 제안의 검토 세션을 이어갑니다.' : saved
    ? '동일 탭 입력·판단·메모 복원 · 세션 재구성 후 재계산하세요.'
    : '검토할 후보를 선택하세요.');
  const [storageUnavailable, setStorageUnavailable] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [reviewKey, setReviewKey] = useState(0);
  const [pair, setPair] = useState<{ reply: Comparison; baseline: Session } | null>(liveReview?.pair ?? null);
  const [lastRun, setLastRun] = useState<Session | null>(liveReview?.lastRun ?? null);
  const [draft, setDraft] = useState<CompositionDraft | null>(null);
  const [footprintDraft, setFootprintDraft] = useState<string | null>(null);
  const [scheduleDirty, setScheduleDirty] = useState(false);
  const compositionFormId = useId();
  const [timing, setTiming] = useState<TimingReply | null>(null);
  const [timingError, setTimingError] = useState('');
  const baseline = useRef<ReviewRequest | null>(liveReview?.baseline ?? null);
  const baselinePlan = useRef(liveReview?.baseline ? capturePlan(liveReview.session, liveReview.baseline) : null);
  const screeningTemplate = useRef<Session['view'] | null>(liveReview?.screeningTemplate ?? null);
  const lock = useRef(false);
  const liveSessions = useRef(liveReview);
  const transferred = useRef(false);
  function currentLiveReview() {
    return session ? { session, pair, lastRun, needsRefresh, decisionInherited, baseline: baseline.current,
      screeningTemplate: screeningTemplate.current } : undefined;
  }
  useEffect(() => { liveSessions.current = currentLiveReview(); }, [session, pair, lastRun, needsRefresh, decisionInherited]);
  useEffect(() => () => {
    const live = liveSessions.current;
    if (transferred.current || !live) return;
    if (retainLiveReview) { retainLiveReview(live); return; }
    for (const owned of [live.session, live.pair?.baseline]) {
      if (owned) void api.delete(owned).catch(() => { /* Bounded server storage remains the fallback. */ });
    }
  }, []);

  function persistReview() {
    if (!session && !saved) return;
    const restoreA = baseline.current ?? saved?.restoreA;
    const restoreB = session?.view.request ?? saved?.restoreB;
    if (!restoreA || !restoreB) return;
    try {
      saveReview({
        ...review, decisionBasis, case: caseName, entryMode, restoreA, restoreB,
        sourceSelection: session?.source_selection ? selectionSchema.parse(session.source_selection)
          : saved?.sourceSelection,
      }, session?.view.snapshot_id ?? saved?.sourceSnapshot, draftStorageKey);
      setStorageUnavailable(false);
      onDraftSaved?.();
    } catch {
      setStorageUnavailable(true);
    }
  }
  useEffect(persistReview, [caseName, entryMode, review, saved, session, decisionBasis, draftStorageKey, onDraftSaved]);

  useEffect(() => { onBusyChange?.(busy); }, [busy, onBusyChange]);

  async function task(work: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setTiming(null);
    setTimingError('');
    try {
      await work();
    } catch (error) {
      const sourceChanged = error instanceof ApiError && error.code === 'source_snapshot_changed';
      setMessage(sourceChanged ? '원천 자료가 변경됐습니다. 현재 근거와 판본을 다시 확인하세요.'
        : '작업 실패 · 연결과 현재 입력을 확인한 뒤 다시 시도하세요.');
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function release(old: Session) {
    try { await api.delete(old); } catch { /* Server storage is bounded. */ }
  }

  async function selectSource(selection: SourceSelection, source: Source, original: Source) {
    const site = source.records?.find(row => row.site_id === selection.site_id);
    if (!site || !selectable(source) || source.snapshot_id !== selection.source_snapshot) {
      throw new ApiError('binding_mismatch', undefined, 'source_snapshot_changed');
    }
    const next = await api.select(selection);
    const rows = next.view.source.records;
    if (next.view.mapping.site_version !== site.version ||
        next.view.mapping.plan_site_id !== selection.site_id || rows?.length !== 1 ||
        rows[0].site_id !== site.site_id || rows[0].version !== site.version ||
        next.view.source.source_version !== source.source_version ||
        next.view.mode !== source.mode || next.view.source_state !== source.state ||
        next.source_selection?.original_state !== original.state) {
      await release(next);
      throw new ApiError('binding_mismatch');
    }
    return next;
  }

  async function replace(example: typeof caseName, load: () => Promise<Session>, entry: typeof entryMode = 'candidate') {
    const next = await load();
    const previousSite = session?.view.mapping.site_id ?? saved?.sourceSelection?.site_id ?? saved?.restoreB.plan.site_id;
    const preserveJudgment = !!next.source_selection && !!review.decision && previousSite === next.view.mapping.site_id;
    const active = preserveJudgment ? hideResult(next) : next;
    screeningTemplate.current = next.view;
    baseline.current = next.view.request;
    baselinePlan.current = capturePlan(next, next.view.request);
    setCaseName(example);
    setFinanceMode('finance');
    setEntryMode(entry);
    setSaved(null);
    if (!preserveJudgment) setReview(blankNote);
    setDecisionBasis(null);
    setDecisionInherited(preserveJudgment);
    setReviewKey(key => key + 1);
    setPair(null);
    setDraft(null);
    setFootprintDraft(null);
    setLastRun(reviewState.currentResult(active) ? active : null);
    setSession(active);
    setNeedsRefresh(false);
    setMessage(entry === 'assumed' ? '가정 경제성 · 공식 Site 미연결 · 현재 입력으로 재계산하세요.' : '후보 선택 완료 · 원천과 가정을 확인하세요.');
    if (pair) await release(pair.baseline);
    if (session) await release(session);
  }

  async function restore(inputs: NonNullable<typeof saved>) {
    const next = await createBoundSession(inputs.case, inputs.sourceSelection);
    try {
      if (inputs.sourceSnapshot && inputs.sourceSnapshot !== next.view.snapshot_id) {
        throw new ApiError('binding_mismatch', undefined, 'source_snapshot_changed');
      }
      if (!sameInputContext(inputs.restoreA, next.view.request) ||
          !sameInputContext(inputs.restoreB, next.view.request)) {
        throw new ApiError('binding_mismatch', undefined, 'saved_context_changed');
      }
      const reply = await api.command(next, { operation: 'edit', request: inputs.restoreB });
      screeningTemplate.current = next.view;
      baseline.current = inputs.restoreA;
      baselinePlan.current = capturePlan(next, inputs.restoreA);
      publish(hideResult(reply), next);
      setSaved(null);
      setMessage('입력·메모 복원 완료 · 현재 입력으로 다시 계산하세요.');
    } catch (error) {
      await release(next);
      throw error;
    }
  }

  function openRebound(target: Session) {
    const origin = currentLiveReview();
    if (!origin || !onRebound || storageUnavailable) return false;
    const request = target.view.request;
    const opened = onRebound(origin, { session: target, baseline: request, pair: null, lastRun: target,
      screeningTemplate: target.view, needsRefresh: false, decisionInherited: false },
      reviewState.saveInputs({ ...blankNote, case: 'gocheok_hold', entryMode: 'candidate',
        restoreA: request, restoreB: request, sourceSelection: target.source_selection,
        sourceSnapshot: target.view.snapshot_id }));
    if (opened) transferred.current = true;
    return opened;
  }

  function recoverOrigin() {
    if (!session) return;
    const origin = session;
    void task(async () => {
      await restore({ ...review, decisionBasis, case: caseName, entryMode,
        restoreA: baseline.current ?? origin.view.request, restoreB: origin.view.request,
        sourceSelection: null, sourceSnapshot: origin.view.snapshot_id });
      await release(origin);
    });
  }

  async function createBoundSession(example: typeof caseName, selection?: SourceSelection | null) {
    if (selection) {
      const { response } = await api.source(selection.source_case);
      const source = selection.use_fallback ? response.fallback : response;
      if (!source) throw new ApiError('binding_mismatch', undefined, 'source_snapshot_changed');
      return selectSource(selection, source, response);
    }
    return api.create(example);
  }

  async function compare(alternative: Session) {
    const request = baseline.current;
    if (!request || !reviewState.currentResult(alternative)) throw new ApiError('binding_mismatch');
    const selection = alternative.source_selection ? selectionSchema.parse(alternative.source_selection) : null;
    const retained = pair?.baseline;
    const base = retained ?? await createBoundSession(caseName, selection);
    try {
      if (base.view.snapshot_id !== alternative.view.snapshot_id ||
          base.view.mapping.site_id !== alternative.view.mapping.site_id ||
          base.view.mapping.site_version !== alternative.view.mapping.site_version ||
          !sameInputContext(request, base.view.request)) {
        throw new ApiError('binding_mismatch');
      }
      const current = retained ?? await calculateRun(await api.command(base, { operation: 'edit', request }), base.view);
      const reply = await api.compare(current, alternative);
      setPair({ reply, baseline: current });
      setMessage('현재 A/B 비교 상태를 확인하세요.');
    } catch (error) {
      if (retained) setPair(null);
      await release(base);
      throw error;
    }
  }

  function publish(reply: Session, previous: Session) {
    setSession({ ...reply, source_selection: previous.source_selection });
    setNeedsRefresh(false);
    setDraft(null);
    setFootprintDraft(null);
    if (reviewState.currentResult(reply)) setLastRun(reply);
  }

  async function mutate(base: Session, command: Command, recalculate = false) {
    setSession(hideResult(base));
    setDecisionInherited(true);
    setNeedsRefresh(true);
    const reply = await api.command(base, command);
    publish(reply, base);
    if (recalculate) {
      await calculate({ ...reply, source_selection: base.source_selection });
      return;
    }
    setMessage(command.operation === 'undo'
      ? '직전 대안 입력 복원 · 재계산 전 미산정'
      : '조건 적용 완료 · 이전 결과를 숨겼습니다.');
  }

  async function refresh(base: Session) {
    setSession(hideResult(base));
    setNeedsRefresh(true);
    publish(hideResult(await api.refresh(base)), base);
    setMessage('현재 서버 상태 조회 완료 · 현재 입력으로 다시 계산하세요.');
  }

  async function calculate(base: Session) {
    setSession(hideResult(base));
    setNeedsRefresh(true);
    setMessage('계산 중 · 이전 결과 숨김');
    setCalculating(true);
    let reply: Session;
    try {
      reply = await calculateRun(base, screeningTemplate.current, attached => {
        setSession({ ...hideResult(attached), source_selection: base.source_selection });
      });
    } finally {
      setCalculating(false);
    }
    publish(reply, base);
    setMessage('현재 계산 상태를 확인하세요.');
    if (pair && reviewState.currentResult(reply)) await compare({ ...reply, source_selection: base.source_selection });
  }

  async function calculateRun(base: Session, template: Session['view'] | null, onAttach?: (session: Session) => void) {
    let current = base;
    if (!current.view.screening_input) {
      if (!template?.screening_input || !template.screening_mapping || !template.rule_id ||
          template.snapshot_id !== current.view.snapshot_id ||
          template.mapping.site_id !== current.view.mapping.site_id ||
          template.mapping.site_version !== current.view.mapping.site_version) {
        throw new ApiError('binding_mismatch');
      }
      current = await api.command(current, {
        operation: 'attach_screening', input: template.screening_input, rule_id: template.rule_id,
        mapping: { ...template.screening_mapping, plan_version: current.view.request.plan.version },
      });
      onAttach?.(current);
    }
    return api.command(current, { operation: 'calculate' });
  }

  useEffect(() => {
    if (!entryRequest) return;
    if (entryRequest.mode === 'candidate') setEntryMode('candidate');
    else void task(() => replace('synthetic', () => api.create('synthetic'), 'assumed'));
    entryHeading.current?.focus();
    entryHeading.current?.scrollIntoView({ block: 'start' });
    onEntryHandled?.();
  }, [entryRequest]);

  const appliedRate = session && reviewInterestRate(session.view.request);
  const lastRate = lastRun && reviewInterestRate(lastRun.view.request);
  const pendingRate = !!draft && Number.isFinite(draft.rate) && draft.rate !== appliedRate;
  const rateChanged = lastRate !== null && (pendingRate || appliedRate !== lastRate);
  const appliedFootprint = session && planFootprint(session.view.request);
  const footprint = footprintDraft ?? appliedFootprint ?? '';
  const pendingFootprint = footprint !== (appliedFootprint ?? '');
  const draftBlocked = pendingFootprint || pendingRate || !!draft?.dirty || scheduleDirty;
  const d11InputPending = busy || needsRefresh || draftBlocked;
  const hideCurrent = draftBlocked || (financeMode === 'redevelopment' && d11InputPending);
  const displayedSession = hideCurrent && session ? hideResult(session) : session;
  const displayedTiming = hideCurrent || needsRefresh ? null : timing;
  const currentResult = reviewState.currentResult(displayedSession);
  const comparison = reviewState.currentComparison(pair?.reply ?? null, pair?.baseline ?? null, displayedSession);
  const canCalculate = reviewState.canCalculate(session, {
    busy, needsRefresh, footprintValid: !pendingFootprint || validFootprint(footprint),
  }, screeningTemplate.current);
  const canCompare = !busy && !needsRefresh && !!currentResult &&
    !session?.view.request.plan.plan_id.startsWith('rebound-plan-');
  const historicalDecision = !!review.decision && (decisionInherited || !currentResult || !decisionBasis ||
    JSON.stringify(decisionBasis) !== JSON.stringify(session?.view.request));

  return <>
    <header><span className="brand">UR / WORKSPACE</span><span className="pill">ASSUMED ALPHA · 오프라인 · React</span></header>
    <main>
      <div className="intro"><p className="eyebrow">개발 시나리오 검토</p><h1 ref={entryHeading} tabIndex={-1}>정비사업 검토</h1>
        <p>가정 기반 시나리오 · 실사업 수지·법적 적합성·PF 승인 미판정</p></div>
      <p id="message" role="status" aria-atomic="true">{message}</p>
      {storageUnavailable && <p className="bad">탭 저장을 사용할 수 없습니다. 입력은 현재 화면에서만 유지됩니다.</p>}
      {!caseLabel && <section className="card" aria-label="검토 시작점">
        <h2>가정 경제성 바로 시작</h2>
        <p>지도·법령 검색 없이 synthetic 고정 가정 모델로 시작합니다. 공식 Site 미연결 · Mock / Assumed · Rule OFF / needs_expert · 실제 PF 적격 미판정.</p>
        <button disabled={busy} onClick={() => void task(() => replace('synthetic', () => api.create('synthetic'), 'assumed'))}>가정 경제성 바로 시작</button>
        {entryMode === 'assumed' && <button className="secondary" disabled={busy} onClick={() => setEntryMode('candidate')}>후보 탐색으로 돌아가기</button>}
      </section>}
      {entryMode === 'assumed' && <p role="status">C · 제한 Assumed Finance · 공식 Site 미연결 · 같은 탭 입력·메모만 복원 · 다른 탭·기기·탭 종료 후 복구 미보장</p>}
      {entryMode === 'assumed' && session?.view.request.plan.site_id === 'synthetic' && onRebound &&
        <RecordedRebind key={session.session_id} api={api} origin={session}
          blocked={busy || needsRefresh || storageUnavailable || draftBlocked}
          onOpen={openRebound} onRecover={recoverOrigin} />}
      {caseLabel && <section className="card" aria-label="제안 검토 컨텍스트">
        <h2>{caseLabel} · 독립 제안 검토</h2>
        <p>이 제안의 입력·판단·메모를 별도 보관합니다. 공식 ID 참고값은 자동 연결되지 않습니다. 새 세션 복원 뒤 재계산 전 미산정.</p>
        {manualCase && <button disabled={busy || !!session || !!saved} onClick={() => void task(() => replace('synthetic', () => api.create('synthetic'), 'assumed'))}>이 제안의 가정 Finance 시작</button>}
      </section>}
      <div hidden={!!caseLabel || entryMode === 'assumed'}><CandidateSelection api={api} busy={busy} visible={!caseLabel && entryMode !== 'assumed'} activeExample={caseName}
        onExample={example => void task(() => replace(example, () => api.create(example)))}
        onSource={(selection, source, original) => void task(async () => {
          setMessage('Plan·Finance 연결 중 · 원천과 가정 확인');
          await replace(source.mode === 'recorded' ? 'gocheok_hold' : 'synthetic', () => selectSource(selection, source, original));
          setMessage('Plan·Finance 연결 완료 · 명시 선택 · 금융 입력은 미검증 가정 · 법적 적용 미판정');
          requestAnimationFrame(() => {
            screeningHeading.current?.focus();
            screeningHeading.current?.scrollIntoView({ block: 'start' });
          });
        })} /></div>
      {session && onCapture && <button disabled={busy || needsRefresh} onClick={() => {
        const restoreA = baseline.current;
        const live = currentLiveReview();
        if (restoreA && live) transferred.current = onCapture(live,
          reviewState.saveInputs({ ...review, decisionBasis, case: caseName, entryMode, restoreA,
            restoreB: session.view.request, sourceSelection: session.source_selection, sourceSnapshot: session.view.snapshot_id }), entryMode);
      }}>이 검토를 Pipeline에 보관</button>}
      <section className="card"><h2 ref={screeningHeading} tabIndex={-1}
        aria-label={session?.source_selection ? 'Plan·Finance 연결 완료 · 선택 사업지 · Screening · 금융 입력은 미검증 가정 · 법적 적용 미판정' : undefined}>선택 사업지 · Screening</h2>
        {saved && !session && <button className="secondary" disabled={busy}
          onClick={() => void task(() => restore(saved))}>저장 입력으로 세션 재구성</button>}
        <CandidateSummary session={session} />
      </section>
      <section className="card">
        <h2 id="finance-inputs" tabIndex={-1}>대안의 조건</h2>
        {session ? <>
          <FinanceAssumptionNotice session={session} />
          <p>기본 가정 4개를 입력하고, 필요하면 기간·월별 차입·상환 가정을 펼쳐 수정하세요. 각 입력 영역의 적용 버튼을 누른 뒤 재계산하세요.</p>
          <details><summary>전체 가정·기간·회계 범위 원문</summary><pre>{JSON.stringify({ budget: session.view.request.budget, finance: session.view.request.finance, semantic_scope: session.view.request.semantic_scope, source_version: session.view.request.plan.source_version, model_version: session.view.request.model_version }, null, 2)}</pre></details>
          <Composition key={session.session_id + ':' + session.event_version} session={session} busy={busy || needsRefresh}
            formId={compositionFormId} footprint={footprint} onFootprint={setFootprintDraft} onDraftChange={setDraft}
            onEdit={(request, recalculate) => void task(() => mutate(session, { operation: 'edit', request }, recalculate))}
            onUndo={() => void task(() => mutate(session, { operation: 'undo' }))} />
          <FinanceScheduleEditor session={session} busy={busy || needsRefresh}
            onDirtyChange={setScheduleDirty} onEdit={request => void task(() => mutate(session, { operation: 'edit', request }))} />
          {needsRefresh && <p className="bad">서버 상태를 다시 조회한 뒤 입력을 계속하세요.</p>}
          <div className="actions">
            {!rateChanged && <button disabled={!canCalculate || draftBlocked}
              onClick={() => void task(() => calculate(session))}>명시적 가정 연결 · 재계산</button>}
            <button className="secondary" disabled={busy} onClick={() => void task(() => refresh(session))}>현재 세션 다시 조회</button>
          </div>
        </> : <p>후보를 먼저 선택하세요.</p>}
        {session && <div className="actions" role="group" aria-label="Finance 분석 모드">
          <button type="button" className="secondary" aria-pressed={financeMode === 'finance'}
            onClick={() => setFinanceMode('finance')}>Finance</button>
          <button type="button" className="secondary" aria-pressed={financeMode === 'risk'}
            onClick={() => setFinanceMode('risk')}>Risk / 민감도</button>
          <button type="button" className="secondary" aria-pressed={financeMode === 'spatial'}
            onClick={() => setFinanceMode('spatial')}>Spatial Studio</button>
          <button type="button" className="secondary" aria-pressed={financeMode === 'redevelopment'}
            onClick={() => setFinanceMode('redevelopment')}>정비사업 검토</button>
        </div>}
        {financeMode === 'spatial' && session && <SpatialStudio session={session} baseline={baselinePlan.current}
          baselineRun={pair?.baseline ?? null} footprint={footprint} pending={pendingFootprint || busy || needsRefresh}
          locked={busy || needsRefresh} formId={compositionFormId} compareReady={canCompare}
          onFootprint={setFootprintDraft} onCancel={() => setFootprintDraft(null)}
          onUndo={() => void task(() => mutate(session, { operation: 'undo' }))}
          onCompare={() => void task(() => compare(session))} />}
        {financeMode === 'finance' && <Finance session={displayedSession} />}
        {financeMode === 'redevelopment' && <Redevelopment session={displayedSession}
          pendingInput={d11InputPending} />}
        {financeMode === 'risk' &&
          <section aria-labelledby="risk-heading" className="risk-workspace">
            <h3 id="risk-heading">Risk / 단변량 민감도</h3>
            <p>현재 Finance 기준에 한 변수씩 독립 적용합니다. 각 조건은 별도 Run입니다.</p>
            <RiskWorkspace key={`${session?.session_id}:${session?.event_version}:${busy || needsRefresh}`}
              api={api} session={busy || needsRefresh ? null : displayedSession} />
          </section>}
      </section>
      <ScenarioComparison comparison={comparison} baseline={pair?.baseline ?? null} alternative={displayedSession}
        lastRun={lastRun} calculating={calculating} draftFootprint={pendingFootprint ? Number(footprint || NaN) : undefined} rateChanged={rateChanged}
        recalculate={rateChanged && canCalculate && !scheduleDirty && session && (!draft || draft.valid) ? (
          draftBlocked
            ? <button type="submit" form={compositionFormId} data-recalculate>다시 계산</button>
            : <button onClick={() => void task(() => calculate(session))}>다시 계산</button>
        ) : null}
        ready={canCompare}
        onCompare={() => { if (session) void task(() => compare(session)); }}
        timing={session?.view.mode === 'recorded' && session.view.mapping.site_id === 'seoul:OA-22856:1081' &&
          <SalesTiming key={session.session_id} busy={busy || needsRefresh || !!draftBlocked} reply={displayedTiming} serverError={timingError}
            onDirty={() => { setTiming(null); setTimingError(''); }}
            onRun={inputs => void task(async () => {
              try {
                setTiming(await api.salesTiming(session, inputs));
                setMessage('계약·수납 시차 비교 결과를 확인하세요.');
              } catch (error) {
                setTimingError(error instanceof ApiError ? error.message : 'calculation_failed');
              }
            })} />} />
      <DecisionBrief key={reviewKey} session={displayedSession} baseline={pair?.baseline ?? null}
        comparison={comparison} timing={displayedTiming} review={review}
        storageUnavailable={storageUnavailable} onRetrySave={persistReview}
        historicalDecision={historicalDecision} evidencePending={needsRefresh}
        onReconfirm={!busy && !needsRefresh && currentResult && session ? () => {
          setDecisionBasis(session.view.request);
          setDecisionInherited(false);
          setReview(previous => ({ ...previous, judgmentEvidence: judgmentEvidence(session) }));
        } : undefined}
        onChange={(next, reason) => {
          if (next.decision !== review.decision ||
              (reason === 'undo' && next.judgmentEvidence !== review.judgmentEvidence)) {
            setDecisionBasis(reason === 'undo' ? null : session?.view.request ?? null);
            setDecisionInherited(!currentResult || reason === 'undo');
          }
          setReview(next);
        }}
        busy={busy} editable={!!(session || saved)} />
    </main>
  </>;
}

createRoot(document.getElementById('root')!).render(<PipelineWorkspace Review={App} />);
