import { useFixedStress } from './features/fixed-stress/useFixedStress';
import { MarketDialog } from './features/market/MarketDialog';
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
import { InvestmentExport } from './features/investment-export/InvestmentExport';
import { exportTarget } from './features/investment-export/export-contract';
import { Redevelopment } from './features/redevelopment/RedevelopmentReview';
import { RecordedRebind } from './features/recorded-rebind/RecordedRebind';
import { SpatialStudio } from './features/spatial-studio/SpatialStudio';
import { capturePlan, planFootprint, validFootprint } from './features/spatial-studio/studio-model';
import { FinanceAssumptionNotice } from './features/finance/finance-disclosure';
import { RiskWorkspace } from './features/risk/RiskWorkspace';
import { ReverseUnderwriting } from './features/risk/ReverseUnderwriting';
import { CorporatePolicy } from './features/corporate-policy/CorporatePolicy';
import type { PolicyDisclosure } from './features/corporate-policy/policy-contract';
import { ConstructionPricing } from './features/finance/ConstructionPricing';
import { ScenarioComparison } from './features/scenario-comparison/ScenarioComparison';
import { DecisionBrief, readReview, saveReview } from './features/decision-brief/DecisionBrief';
import type { ReviewNote } from './features/decision-brief/DecisionBrief';
import { judgmentEvidence } from './features/evidence/evidence-reader';
import { selectable, selectionSchema } from './contracts';
import type { Command, Comparison, ReviewRequest, Session, SourceSelection } from './contracts';
import { hideResult, reviewState } from './state';
import '@fontsource-variable/noto-sans-kr';
import './shared/design/legacy.css';
import './previews/evidence-and-claims/tokens.css';
import './previews/evidence-and-claims/product.css';
import './shared/design/canvas.css';
import { PipelineWorkspace } from './features/deal-pipeline/PipelineWorkspace';
import { readProposalNote } from './features/deal-pipeline/proposal-note';
import type { ReviewWorkspaceProps } from './features/deal-pipeline/PipelineWorkspace';
import { WorkspaceShell, PageHeading, EmptyReview, useWorkspace } from './shared/design/WorkspaceShell';
import { SalesTiming } from './features/scenario-comparison/SalesTiming';
import { ProjectManagement } from './features/project-management/ProjectManagement';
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
  liveReview, retainLiveReview, onRebound, proposalId, memoRevision }: ReviewWorkspaceProps) {
  const { page, navigate, setProject, managementAtlasProjectId, reloadManagement } = useWorkspace();
  const [market, setMarket] = useState<{ entry: string; opener: HTMLElement; siteId?: string; siteVersion?: string; snapshot?: string; label?: string } | null>(null);
  const screeningHeading = useRef<HTMLHeadingElement>(null);
  const [session, setSession] = useState<Session | null>(liveReview?.session ?? null);
  const [busy, setBusy] = useState(false);
  const [screeningTab, setScreeningTab] = useState<'status' | 'market'>('status');
  const [financeMode, setFinanceMode] = useState<'finance' | 'risk' | 'redevelopment' | 'spatial'>('finance');
  const [showPolicy, setShowPolicy] = useState(() => /^#\/decision\/policy\/[a-f0-9]{32}$/.test(location.hash));
  const [policyTarget, setPolicyTarget] = useState<{metric: string; op: string; value: string; sessionId: string; event: number; nonce: string} | null>(null);
  const [policyDisclosure, setPolicyDisclosure] = useState<{sessionId: string; event: number; policy: PolicyDisclosure} | null>(null);
  const policyOrigin = useRef<'finance' | 'risk' | 'decision'>('decision');
  useEffect(() => { try { const value = sessionStorage.getItem('p35:' + (draftStorageKey ?? 'default') + ':origin');
    if (value === 'risk' || value === 'finance' || value === 'decision') policyOrigin.current = value; } catch { /* optional */ } }, [draftStorageKey]);
  useEffect(() => { const changed = () => { if (/^#\/decision\/policy\/[a-f0-9]{32}$/.test(location.hash)) setShowPolicy(true); };
    addEventListener('hashchange', changed); return () => removeEventListener('hashchange', changed); }, []);
  function openPolicy(origin: 'finance' | 'risk' | 'decision') { policyOrigin.current = origin; setShowPolicy(true); navigate('decision');
    try { const key = 'p35:' + (draftStorageKey ?? 'default'); sessionStorage.setItem(key + ':origin', origin);
      const id = sessionStorage.getItem(key + ':active'); if (id && /^[a-f0-9]{32}$/.test(id)) location.hash = '#/decision/policy/' + id;
    } catch { /* optional restoration */ } }
  const [needsRefresh, setNeedsRefresh] = useState(liveReview?.needsRefresh ?? false);
  const [saved, setSaved] = useState(() => readReview(draftStorageKey));
  const [decisionInherited, setDecisionInherited] = useState(liveReview?.decisionInherited ?? !!saved?.decision);
  const [decisionBasis, setDecisionBasis] = useState<ReviewRequest | null>(saved?.decisionBasis ?? null);
  const [caseName, setCaseName] = useState(saved?.case ?? 'synthetic');
  const [entryMode, setEntryMode] = useState<'candidate' | 'assumed'>(saved?.entryMode ?? 'candidate');
  const [review, setReview] = useState<ReviewNote>(saved ? { decision: saved.decision, note: saved.note, judgmentEvidence: saved.judgmentEvidence } : blankNote);
  const seenMemoRevision = useRef(memoRevision);
  useEffect(() => {
    if (!proposalId || (seenMemoRevision.current === memoRevision && saved)) return;
    seenMemoRevision.current = memoRevision;
    try {
      const memo = readProposalNote(sessionStorage, proposalId);
      if (memo.state === 'saved') setReview(current => ({ ...current, note: memo.note }));
    } catch { /* Preserve current input when storage is unavailable. */ }
  }, [proposalId, memoRevision]);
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
      setMessage('현재 기준안과 수정안 비교 상태를 확인하세요.');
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
    onEntryHandled?.();
  }, [entryRequest]);

  const selectedName = session?.view.source.records?.find(row => row.site_id === session.view.mapping.site_id)?.fields.site_name?.value;
  useEffect(() => {
    setProject(caseLabel ?? (entryMode === 'assumed' && session ? '가정 경제성 검토' : typeof selectedName === 'string' ? selectedName : saved?.restoreB.plan.site_id ?? '검토 대상 미선택'));
  }, [caseLabel, selectedName, entryMode, !!session, saved]);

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
  const stressEnabled = !!currentResult && !busy && !needsRefresh && !draftBlocked;
  const stress = useFixedStress(api, displayedSession, stressEnabled);
  useEffect(() => { setPolicyTarget(null); }, [session?.session_id, session?.event_version]);
  const comparison = reviewState.currentComparison(pair?.reply ?? null, pair?.baseline ?? null, displayedSession);
  const exportSession = currentResult && !busy && !needsRefresh ? displayedSession : null;
  const currentPolicyTarget = policyTarget && exportSession && policyTarget.sessionId === exportSession.session_id &&
    policyTarget.event === exportSession.event_version ? policyTarget : null;
  const disclosure = exportSession && policyDisclosure?.sessionId === exportSession.session_id && policyDisclosure.event === exportSession.event_version ? policyDisclosure.policy : null;
  const exportBaseline = comparison?.state === 'comparable' && pair ? exportTarget(pair.baseline) : null;
  const exportComparison = comparison?.state === 'comparable' && exportBaseline
    ? { pair_id: comparison.pair_id, baseline: exportBaseline } : null;
  const exportKey = exportSession
    ? [exportSession.session_id, exportSession.event_version, exportComparison?.pair_id].join(':') : 'unavailable';
  const canCalculate = reviewState.canCalculate(session, {
    busy, needsRefresh, footprintValid: !pendingFootprint || validFootprint(footprint),
  }, screeningTemplate.current);
  const canCompare = !busy && !needsRefresh && !!currentResult &&
    !session?.view.request.plan.plan_id.startsWith('rebound-plan-');
  const historicalDecision = !!review.decision && (decisionInherited || !currentResult || !decisionBasis ||
    JSON.stringify(decisionBasis) !== JSON.stringify(session?.view.request));

  const headings: Record<'atlas' | 'screening' | 'spatial' | 'finance' | 'reverse' | 'decision', [string, string | undefined]> = {
    atlas: ['사업지 탐색', '등록 후보에서 사업지를 고르거나, 지도에서 주소로 필지를 찾아 선택합니다\n선택한 필지의 면적과 근거는 필지별로 펼쳐 봅니다'],
    screening: ['확인 항목 점검', undefined],
    spatial: ['물량 편집', undefined],
    finance: ['사업수지와 월별 자금 흐름', '금융 가정으로 수입·비용과 월별 잔액을 계산하고, 최대 차입과 자금이 처음 부족해지는 달을 확인합니다'],
    reverse: ['목표 충족 조건 찾기', '목표를 맞추려면 한 가지 가정이 얼마여야 하는지 거꾸로 찾습니다 · 기준은 사업수지의 현재 계산 Run입니다'],
    decision: ['판단과 근거', undefined],
  };
  const heading = page === 'landing' || page === 'home' || page === 'manage' ? headings.atlas : headings[page];
  function startAssumed() { void task(() => replace('synthetic', () => api.create('synthetic'), 'assumed')); }
  return <div data-workspace-page={page} hidden={page === 'home' || page === 'landing' || page === 'manage'}>
    <div className={`intro${(page === 'finance' || page === 'decision') && session ? ' has-tools' : ''}`}><PageHeading title={heading[0]}>{heading[1]}</PageHeading>
      {(page === 'finance' || page === 'decision') && session && <div className="cv-page-tools">
        <InvestmentExport key={`${exportKey}:${page}`} api={api} session={exportSession}
          scope={page === 'finance' ? 'finance' : 'decision_brief'} comparison={exportComparison} policyDisclosure={disclosure} />
      </div>}
    </div>
    <p id="message" className="peak-status" role="status" aria-atomic="true">{message}</p>
    {market && <MarketDialog api={api} opener={market.opener} entry={market.entry}
      candidateLabel={market.label ?? (entryMode === 'assumed' ? '가정 경제성 검토' : typeof selectedName === 'string' ? selectedName : undefined)}
      session={!market.siteId || (session?.view.mapping.site_id === market.siteId &&
        session.view.mapping.site_version === market.siteVersion && session.view.snapshot_id === market.snapshot) ? session : null}
      adoptionBlocked={busy || needsRefresh || draftBlocked || (market.entry === 'Atlas Inspector' && (!!caseLabel || !!managementAtlasProjectId))} onClose={() => setMarket(null)}
      onAdopted={(next, previous) => {
        publish(next, previous);
        setTiming(null); setTimingError(''); setPair(null); setLastRun(null);
        setDecisionInherited(true); setMessage('승인된 가격을 현재 Scenario에 반영했습니다. 다시 계산하세요.');
        setMarket(null);
      }}
      onAdoptionError={() => { setNeedsRefresh(true); setTiming(null); setTimingError(''); }} />}
    {storageUnavailable && <p className="peak-notice peak-error">탭 저장을 사용할 수 없습니다. 입력은 현재 화면에서만 유지됩니다.</p>}
    {caseLabel && <details className="peak-inset"><summary>{caseLabel} · 독립 제안 검토</summary><p>이 제안의 입력·판단·메모를 별도 보관합니다. 공식 ID 참고값은 자동 연결되지 않습니다. 새 세션 복원 뒤 재계산 전 미산정.</p>{manualCase && <button disabled={busy || !!session || !!saved} onClick={startAssumed}>이 제안의 가정 Finance 시작</button>}</details>}
    {saved && !session && <section className="card"><h2>이 탭에 보관한 검토가 있습니다</h2><p>입력과 판단·메모를 복원한 뒤 현재 조건으로 재계산하세요. 이전 계산 결과는 복원하지 않습니다.</p><button disabled={busy} onClick={() => void task(() => restore(saved))}>저장 입력으로 세션 재구성</button></section>}
    <div className="peak-stack" hidden={page !== 'atlas'}>
      {caseLabel && !managementAtlasProjectId && <p className="cv-note-sand">현재 독립 제안 검토 중 · 후보 목록과 지도는 열람할 수 있지만 다른 사업지 연결은 <a href="#/home">업무 홈</a>에서 시작하세요.</p>}
      <div><CandidateSelection key={managementAtlasProjectId ?? 'atlas'} api={api} busy={busy} activeExample={caseName} active={page === 'atlas'}
        managementProjectId={managementAtlasProjectId}
        connectLock={caseLabel && !managementAtlasProjectId ? '독립 제안 검토 중에는 다른 사업지를 연결할 수 없습니다.' : undefined}
        onMarket={(opener, siteId, siteVersion, snapshot, label) => setMarket({ entry: 'Atlas Inspector', opener, siteId, siteVersion, snapshot, label })}
        onExample={example => { if (caseLabel || managementAtlasProjectId) return; void task(async () => { await replace(example, () => api.create(example)); navigate('screening'); }); }}
        onSource={(selection, source, original) => { if (caseLabel || managementAtlasProjectId) return; void task(async () => {
          setMessage('사업지 자료와 검토 가정을 불러오는 중');
          await replace(source.mode === 'recorded' ? 'gocheok_hold' : 'synthetic', () => selectSource(selection, source, original));
          setMessage('사업지 검토를 시작했습니다. 금융 입력은 미검증 가정이며 법적 적용 여부는 확인이 필요합니다.');
          navigate('screening');
          requestAnimationFrame(() => { screeningHeading.current?.focus(); });
        }); }} /></div>
    </div>
    <div className="peak-stack" hidden={page !== 'screening'}>
      <h2 ref={screeningHeading} tabIndex={-1} className="peak-sr-only">선택 사업지 · Screening</h2>
      {session && <div role="tablist" aria-label="확인 항목 점검 보기" className="cv-screen-tabs">
        <button type="button" role="tab" id="screening-tab-status" aria-selected={screeningTab === 'status'} aria-controls="screening-panel"
          onClick={() => setScreeningTab('status')}>자료 상태</button>
        <button type="button" role="tab" id="screening-tab-market" data-testid="market-open-screening" aria-selected={screeningTab === 'market'} aria-controls="screening-panel"
          onClick={() => setScreeningTab('market')}>시장 근거</button>
      </div>}
      <div id="screening-panel" role={session ? 'tabpanel' : undefined} aria-labelledby={session ? (screeningTab === 'market' ? 'screening-tab-market' : 'screening-tab-status') : undefined}>
        {(!session || screeningTab === 'status') && <CandidateSummary session={session} />}
        {session && screeningTab === 'market' && page === 'screening' && <MarketDialog inline api={api} opener={document.body} entry="Screening"
          candidateLabel={entryMode === 'assumed' ? '가정 경제성 검토' : typeof selectedName === 'string' ? selectedName : undefined}
          session={session} adoptionBlocked={busy || needsRefresh || draftBlocked}
          onClose={() => { setScreeningTab('status'); requestAnimationFrame(() => document.getElementById('screening-tab-market')?.focus()); }}
          onAdopted={(next, previous) => {
            publish(next, previous);
            setTiming(null); setTimingError(''); setPair(null); setLastRun(null);
            setDecisionInherited(true); setMessage('승인된 가격을 현재 Scenario에 반영했습니다. 다시 계산하세요.');
            setScreeningTab('status');
          }}
          onAdoptionError={() => { setNeedsRefresh(true); setTiming(null); setTimingError(''); }} />}
      </div>
      {session && <div className="actions"><a className="peak-button" href="#/atlas">후보 목록으로</a><a className="peak-button" href="#/spatial">개발안 물량 확인</a></div>}
    </div>
    {!session && !saved && page !== 'atlas' && <EmptyReview busy={busy} onStart={startAssumed} />}
    <div hidden={page !== 'spatial'}>
      {session && <SpatialStudio session={session} baseline={baselinePlan.current} baselineRun={pair?.baseline ?? null}
        footprint={footprint} pending={draftBlocked || busy || needsRefresh} locked={busy || needsRefresh}
        formId={compositionFormId} compareReady={canCompare} onFootprint={setFootprintDraft} onCancel={() => setFootprintDraft(null)}
        onUndo={() => void task(() => mutate(session, { operation: 'undo' }))} onCompare={() => void task(() => compare(session))} />}
    </div>
    <div className="cv-stack-32 peak-stack" hidden={page !== 'finance'}>
      {session && <nav className="cv-finance-modes" aria-label="분석 모드"><a href="#/atlas" aria-current={entryMode !== 'assumed' ? 'page' : undefined}>{entryMode !== 'assumed' && typeof selectedName === 'string' ? `사업지 연결 · ${selectedName}` : '사업지 연결'}</a><a href="#/finance" aria-current={entryMode === 'assumed' ? 'page' : undefined}>가정 분석 · 사업지 없음</a></nav>}
      <button type="button" data-testid="market-open-finance" onClick={event =>
        setMarket({ entry: 'Finance', opener: event.currentTarget })}>시장 근거</button>
      {entryMode === 'assumed' && session && <section aria-label="사업지 연결" className="cv-panel cv-unlinked"><strong>사업지 미연결 · 가정만으로 계산한 결과입니다</strong><p>Plan 물량과 금융 입력은 미검증 가정입니다<br />사업지를 연결하면 그 사업지의 Plan과 근거 상태를 함께 봅니다</p>
        {session.view.request.plan.site_id === 'synthetic' && onRebound && <RecordedRebind key={session.session_id} api={api} origin={session} blocked={busy || needsRefresh || storageUnavailable || draftBlocked} onOpen={openRebound} onRecover={recoverOrigin} />}</section>}
      {session && <section aria-labelledby="finance-inputs" className="cv-stack cv-finance-inputs">
        <h2 id="finance-inputs" tabIndex={-1} className="cv-h2">금융 가정</h2>
        <Composition key={'composition:' + session.session_id + ':' + session.event_version} session={session} busy={busy || needsRefresh} recalculate recalculateDisabled={scheduleDirty || !canCalculate}
          formId={compositionFormId} footprint={footprint} onFootprint={setFootprintDraft} onDraftChange={setDraft}
          onEdit={(request, recalculate) => void task(() => mutate(session, { operation: 'edit', request }, recalculate))} onUndo={() => void task(() => mutate(session, { operation: 'undo' }))} />
        {draftBlocked && <p className="cv-note-sand" role="status"><strong>입력이 바뀌었습니다.</strong> 현재 입력으로 재계산하기 전까지 이전 결과와 차이는 표시하지 않습니다.</p>}
        {scheduleDirty && <p className="cv-tech">기간·월별 가정을 먼저 적용한 뒤 재계산하세요.</p>}
        {needsRefresh && <p className="peak-notice peak-error">서버 상태를 다시 조회한 뒤 입력을 계속하세요.</p>}
        <FinanceAssumptionNotice session={session} />
        <FinanceScheduleEditor session={session} busy={busy || needsRefresh} onDirtyChange={setScheduleDirty} onEdit={request => void task(() => mutate(session, { operation: 'edit', request }))} />
        <ConstructionPricing key={`pricing:${session.session_id}:${session.event_version}`} request={session.view.request}
          disabled={busy || needsRefresh || draftBlocked} onEdit={request => void task(() => mutate(session, { operation: 'edit', request }))} />
        <details><summary>문의용 계산 설정 보기</summary><p>계산 문제를 문의할 때 사용하는 기록입니다. 입력한 값은 위의 가정과 일정에서 확인할 수 있습니다.</p><pre>{JSON.stringify({ budget: session.view.request.budget, finance: session.view.request.finance, semantic_scope: session.view.request.semantic_scope, source_version: session.view.request.plan.source_version, model_version: session.view.request.model_version }, null, 2)}</pre></details>
        <div className="actions"><button disabled={busy} onClick={() => void task(() => refresh(session))}>현재 세션 다시 조회</button></div>
      </section>}
      {session && <div style={{ opacity: draftBlocked ? 0.45 : 1 }}><Finance session={displayedSession} stress={stress.value} onStress={stress.execute} onStressCheck={stress.check} stressCanCheck={stress.canCheck} stressEnabled={stressEnabled} baselineRunId={stress.baselineRunId} /></div>}
      {session && <button type="button" onClick={() => openPolicy('finance')}>기업 심사 기준 열기</button>}
      {session && <details className="peak-inset peak-advanced" open={financeMode === 'risk' || undefined}><summary>추가 검토 · 민감도·정비사업</summary><div className="peak-tabs" role="group" aria-label="Finance 분석 모드"><button aria-pressed={financeMode === 'risk'} onClick={() => setFinanceMode('risk')}>Risk / 민감도</button><button aria-pressed={financeMode === 'redevelopment'} onClick={() => setFinanceMode('redevelopment')}>정비사업 검토</button></div>
        {financeMode === 'redevelopment' && <Redevelopment session={displayedSession} pendingInput={d11InputPending} />}
        {financeMode === 'risk' && <section aria-labelledby="risk-heading" className="risk-workspace"><h3 id="risk-heading">Risk / 단변량 민감도</h3><p>현재 Finance 기준에 한 변수씩 독립 적용합니다. 각 조건은 별도 Run입니다.</p><RiskWorkspace key={`${session?.session_id}:${session?.event_version}:${busy || needsRefresh}`} api={api} session={busy || needsRefresh ? null : displayedSession} />
          <button type="button" onClick={() => openPolicy('risk')}>기업 심사 기준 열기</button>
          <p className="cv-reverse-link">목표에 맞는 가정을 거꾸로 찾으려면 <a href="#/reverse">목표 충족 조건 찾기</a>에서 계산하세요</p>
        </section>}
      </details>}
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

    </div>
    <div className="peak-stack" hidden={page !== 'reverse'}>
      {page === 'reverse' && (displayedSession && !busy && !needsRefresh && !draftBlocked ?
            <ReverseUnderwriting key={`${displayedSession.session_id}:${displayedSession.event_version}:${currentPolicyTarget?.nonce ?? ''}`}
              api={api} session={displayedSession} initialTarget={currentPolicyTarget} onAlternative={(origin, create) => task(async () => {
                if (origin.session_id !== session?.session_id || origin.event_version !== session.event_version ||
                    !reviewState.currentResult(origin)) throw new ApiError('binding_mismatch');
                const newSession = await create();
                const alternative = { ...newSession, source_selection: origin.source_selection };
                const reply = await api.compare(origin, alternative);
                if (reply.comparison.state !== 'comparable') throw new ApiError('binding_mismatch');
                if (pair && pair.baseline.session_id !== origin.session_id) await release(pair.baseline);
                baseline.current = origin.view.request;
                setPair({ reply, baseline: origin });
                publish(alternative, origin);
                setDecisionInherited(true);
                setMessage('역산 결과를 수정안으로 만들었습니다. 비교 화면에서 확인하세요.');
              })} /> : <p>목표 충족 조건을 찾으려면 먼저 기준안의 사업수지를 계산해 주세요.</p>)}
    </div>
    <div hidden={page !== 'decision'}>
      <DecisionBrief policySlot={page === 'decision' ? <CorporatePolicy key={draftStorageKey ?? 'default'} api={api} session={exportSession} storageKey={draftStorageKey ?? 'default'}
        onDisclosure={policy => setPolicyDisclosure(policy && exportSession ? { sessionId: exportSession.session_id, event: exportSession.event_version, policy } : null)}
        onReturn={showPolicy && policyOrigin.current !== 'decision' ? () => { setShowPolicy(false); if (policyOrigin.current === 'risk') setFinanceMode('risk'); navigate(policyOrigin.current === 'risk' ? 'finance' : policyOrigin.current); } : undefined}
        onReverse={target => { if (!exportSession) return; setPolicyTarget({ ...target, sessionId: exportSession.session_id,
          event: exportSession.event_version, nonce: crypto.randomUUID() }); setShowPolicy(false); navigate('reverse'); }} /> : null}
        stress={stress.value} proposalId={proposalId} onRegistered={reloadManagement} key={reviewKey} restoredRequest={saved?.restoreB} session={displayedSession} baseline={pair?.baseline ?? null}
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
    </div>
    {session && onCapture && <details className="peak-inset"><summary>현재 검토 보관</summary><p>이 탭에 입력·판단·메모를 제안별로 보관합니다. 계산 결과는 저장하지 않습니다.</p><button disabled={busy || needsRefresh} onClick={() => {
      const restoreA = baseline.current; const live = currentLiveReview();
      if (restoreA && live) transferred.current = onCapture(live,
        reviewState.saveInputs({ ...review, decisionBasis, case: caseName, entryMode, restoreA,
          restoreB: session.view.request, sourceSelection: session.source_selection, sourceSnapshot: session.view.snapshot_id }), entryMode);
    }}>이 검토를 Pipeline에 보관</button></details>}
  </div>;
}

// A changed/expired anonymous workspace must not restore another workspace's
// tab drafts, proposal registry, or corporate policy. The scope is not a credential.
const alphaScope = document.querySelector<HTMLMetaElement>('meta[name="peak-alpha-workspace"]')?.content;
const root = document.getElementById('root')!;
let canOpen = true;
if (alphaScope) {
  try {
    if (sessionStorage.getItem('peak-alpha-workspace') !== alphaScope) {
      sessionStorage.clear();
      sessionStorage.setItem('peak-alpha-workspace', alphaScope);
    }
  } catch {
    canOpen = false;
    root.textContent = '검토 자료를 안전하게 분리할 수 없습니다. 새 브라우저 프로필에서 다시 접속하세요.';
  }
}
if (canOpen) createRoot(root).render(<WorkspaceShell><PipelineWorkspace Review={App} /><ProjectManagement /></WorkspaceShell>);
