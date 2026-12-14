import { captureEditorDraft, restoreEditorDrafts, retainEditorDrafts, type EditorDrafts, type RawDrafts } from './features/finance/editor-drafts';
import type { AutomaticValue } from './state';
import { retainAlternative, takeAlternatives, transferAlternative } from './features/risk/reverse-session';
import { useFixedStress, stressBaselineSupported } from './features/fixed-stress/useFixedStress';
import type { MarketLocation } from './features/market/geographic-contract';
import { MarketDialog, marketReference, type MarketReference } from './features/market/MarketDialog';
import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiError, createApiClient } from './api';
import { CandidateSelection } from './features/site-selection/CandidateSelection';
import { CandidateSummary } from './features/screening/ScreeningSummary';
import type { Source } from './features/site-selection/CandidateSelection';
import { compositionInputs } from './features/finance/FinanceAssumptionForm';
import type { CompositionDraft } from './features/finance/FinanceAssumptionForm';
import { FinanceScheduleEditor, type ScheduleDraft } from './features/finance/FinanceScheduleEditor';
import { Finance, profitInputStatus } from './features/finance/FinanceResults';
import { InvestmentExport } from './features/investment-export/InvestmentExport';
import { exportTarget } from './features/investment-export/export-contract';
import { Redevelopment } from './features/redevelopment/RedevelopmentReview';
import { SpatialStudio } from './features/spatial-studio/SpatialStudio';
import { editorSource, retainEditorSessions, releaseCleanEditorSessions, applyStageChanges, pendingForStage, usesMonthlyFinance, type EditorSessions, type ReviewEditor } from './features/finance/stage-inputs';
import { HousingPrices } from './features/finance/HousingPrices';
import { SpatialAnalysisPanel, useSpatialSummary } from './features/spatial-studio/SpatialAnalysisPanel';
import { BuildingHubPanel } from './features/site-selection/BuildingHubPanel';
import { DevelopmentPlanEvidence } from './features/site-selection/ProjectReviewEvidence';
import { GatedFinanceEvidence } from './features/finance/GatedFinanceEvidence';
import { capturePlan, planFootprint, quantityForPlan, validFootprint, type BaselinePlan } from './features/spatial-studio/studio-model';
import { RiskWorkspace } from './features/risk/RiskWorkspace';
import { riskCapabilities } from './features/risk/risk-contract';
import { ReverseUnderwriting } from './features/risk/ReverseUnderwriting';
import { CorporatePolicy } from './features/corporate-policy/CorporatePolicy';
import type { PolicyDisclosure } from './features/corporate-policy/policy-contract';
import { PfEvidenceDialog } from './features/finance/PfEvidenceSearch';
import { ConstructionPricing, ConstructionCostReference } from './features/finance/ConstructionPricing';
import type { BenchmarkRecommendation } from './features/finance/construction-benchmark-contract';
import { ConstructionDisclosureDialog } from './features/finance/RetainedConstructionEvidence';
import { migrateLegacySelection } from './features/finance/analysis-restoration';
import { persistedRestoreRequest, restoreCarry, type RestoreCarry } from './features/finance/restore-carry';
import { rebindIntent, type RebindField } from './features/recorded-rebind/rebind-contract';
import { ScenarioComparison } from './features/scenario-comparison/ScenarioComparison';
import { DecisionBrief, readReviewState, saveReview } from './features/decision-brief/DecisionBrief';
import { RestoreVerificationNotice, restoreMessage, unverifiedRestoreItems } from './features/finance/RestoreVerification';
import type { ReviewNote } from './features/decision-brief/DecisionBrief';
import { judgmentEvidence } from './features/evidence/evidence-reader';
import { selectable, selectionSchema } from './contracts';
import type { Command, Comparison, ReviewRequest, Session, SourceSelection } from './contracts';
import { displayedReview, hideResult, reviewState } from './state';
import '@fontsource-variable/noto-sans-kr';
import './shared/design/legacy.css';
import './previews/evidence-and-claims/tokens.css';
import './previews/evidence-and-claims/product.css';
import './shared/design/canvas.css';
import './shared/design/flow-1210.css';
import { financeEvidenceEmpty } from './features/finance/FinanceEvidenceSurface';
import './features/finance/workspace.css';
import './features/spatial-studio/workspace.css';
import { proposalRunNotice, recordProposalRun } from './features/deal-pipeline/pipeline';
import { PipelineWorkspace } from './features/deal-pipeline/PipelineWorkspace';
import { readProposalNote } from './features/deal-pipeline/proposal-note';
import type { ReviewStage, ReviewStatus, ReviewWorkspaceProps } from './features/deal-pipeline/PipelineWorkspace';
import { WorkspaceShell, PageHeading, EmptyReview, useWorkspace } from './shared/design/WorkspaceShell';
import { ProjectManagement } from './features/project-management/ProjectManagement';
import { AxReviewWorkspace } from './features/ax-review/AxReviewWorkspace';
import './features/finance/finance-evidence.css';
import './features/ax-review/ax-review.css';
import './features/redevelopment/studio.css';

const api = createApiClient();
const blankNote: ReviewNote = { decision: '', note: '' };

function projectMarketLocation(project?: Session['view']['source']['project_review']): MarketLocation | undefined {
  if (!project) return undefined;
  const fields = project.basic_information?.fields;
  const region = [fields?.['시도'], fields?.['시군구']].filter(Boolean).join(' ');
  const regional = project.regional_evidence?.address.location.location;
  if (!project.identity_conflict && regional && project.regional_evidence?.catalog_id === project.catalog_id && /^\d{19}$/.test(regional.pnu)) {
    return { pnus: [regional.pnu], region: region || undefined, label: '사업 대표 필지 주변 시장' };
  }
  const location = project.identification?.location;
  if (!project.identity_conflict && project.identification?.state === 'ready' && location && typeof location === 'object') {
    const ref = location as Record<string, unknown>;
    if (typeof ref.pnu === 'string' && /^\d{19}$/.test(ref.pnu)) {
      return { pnus: [ref.pnu], region: region || undefined, label: '사업 대표 필지 주변 시장' };
    }
    const point = ref.coordinates;
    if (Array.isArray(point) && point.length === 2 && point.every(v => typeof v === 'number' && Number.isFinite(v))
        && Math.abs(point[0]) <= 180 && Math.abs(point[1]) <= 90) {
      return { point: [point[0], point[1]], region: region || undefined, label: '사업 대표 위치 주변 시장' };
    }
  }
  return region ? { region, label: '사업 관할 지역 시장' } : undefined;
}

function sameInputContext(saved: ReviewRequest, current: ReviewRequest) {
  return saved.contract_version === current.contract_version && saved.model_version === current.model_version &&
    saved.plan.site_id === current.plan.site_id && saved.plan.plan_id === current.plan.plan_id &&
    (saved.plan.source_version === current.plan.source_version ||
      (saved.plan.source_version.startsWith('assumed-plan@') && current.plan.source_version === 'catalog-only')) && saved.scenario.site_id === current.scenario.site_id &&
    saved.scenario.plan_id === current.scenario.plan_id && saved.scenario.scenario_id === current.scenario.scenario_id &&
    saved.scenario.plan_version === saved.plan.version;
}

// Initial input reference and a validated comparison run are separate.
function constructionAmount(request: ReviewRequest | null | undefined) {
  const total = (request?.p33_construction_total as { value?: unknown } | null | undefined)?.value;
  const raw = total ?? request?.scenario.construction_rate_krw_m2;
  if ((typeof raw !== 'number' && typeof raw !== 'string') || !String(raw).trim() || !Number.isFinite(Number(raw)) || Number(raw) <= 0) return null;
  return { kind: total != null ? 'total' : 'rate', amount: Number(raw) };
}

function firstCostBaseline(initial: ReviewRequest, current: ReviewRequest): ReviewRequest | null {
  const a = constructionAmount(initial), b = constructionAmount(current);
  if (!a || !b || !sameInputContext(initial, current)) return null;
  // Fill the newly supplied development, revenue and schedule conditions from the first valid run.
  // Do not convert between incompatible cost definitions or silently replace confirmed scope.
  const initialEv = (initial.budget.base_evidence as Record<string, any> | undefined)?.construction;
  const currentEv = (current.budget.base_evidence as Record<string, any> | undefined)?.construction;
  const initialScope = (initial.semantic_scope as Record<string, any> | undefined)?.cost_finance?.construction;
  const currentScope = (current.semantic_scope as Record<string, any> | undefined)?.cost_finance?.construction;
  if (!initialEv || !currentEv || a.kind !== b.kind ||
      (a.kind === 'rate' && initial.plan.construction_basis !== current.plan.construction_basis) ||
      (a.kind === 'rate' && initial.plan.construction_basis === 'explicit' &&
        initial.plan.construction_basis_area_m2 != null &&
        Number(initial.plan.construction_basis_area_m2) !== Number(current.plan.construction_basis_area_m2)) ||
      (initialEv.vat_basis !== 'unknown' && initialEv.vat_basis != null && initialEv.vat_basis !== currentEv.vat_basis) ||
      (typeof initialScope?.includes_finance === 'boolean' && initialScope.includes_finance !== currentScope?.includes_finance)) return null;
  if (a.amount === b.amount) return structuredClone(current);
  const next = structuredClone(current);
  next.scenario.construction_rate_krw_m2 = initial.scenario.construction_rate_krw_m2;
  if (a.kind === 'total') next.p33_construction_total = structuredClone(initial.p33_construction_total);
  else delete next.p33_construction_total;
  // The existing server restore path remains authoritative for source and benchmark retention.
  (next.budget.base_evidence as Record<string, unknown>).construction = {
    ...structuredClone(initialEv), vat_basis: currentEv.vat_basis,
  };
  const meta = next.construction_benchmark as Record<string, unknown> | undefined;
  const initialMeta = initial.construction_benchmark as Record<string, unknown> | undefined;
  if (meta || initialMeta?.cost) {
    const merged = { ...(meta ?? initialMeta ?? {}) };
    if (initialMeta?.cost) merged.cost = structuredClone(initialMeta.cost);
    else delete merged.cost;
    if (!meta) { delete merged.duration; delete merged.payment_assumption; }
    if (Object.keys(merged).some(key => key !== 'benchmark_version')) next.construction_benchmark = merged;
    else delete next.construction_benchmark;
  }
  if (currentScope && next.semantic_scope) {
    const scope = next.semantic_scope as Record<string, any>;
    scope.cost_finance.construction = { ...scope.cost_finance.construction,
      evidence_ref: initialEv.source_ref, vat_basis: currentEv.vat_basis };
  }
  return next;
}

const financeStatusMessages = ['현재 자금조달 조건으로 산정했습니다.', '현재 가정에서 산출 가능한 항목을 표시했습니다.',
  '현재 가정으로 계산 결과를 표시할 수 없습니다. 결과 영역의 확인 항목을 확인하세요.',
  '산정 완료 · 기준안과 대안의 비교 결과를 확인하세요.', '대안 산정 완료 · 기준안 비교 범위를 확인하세요.',
  '대안 산정 완료 · 기준안 비교는 미산정입니다. 기준안 조건을 확인하세요.'];
function App({ draftStorageKey, caseLabel, manualCase, onCapture, onBusyChange, onUnappliedChange, onReviewStatus, independent, onOpenIndependent, onOpenCandidate, entryRequest, onEntryHandled, onDraftSaved,
  liveReview, retainLiveReview, proposalId, memoRevision, onPickAxSite }: ReviewWorkspaceProps) {
  const { page, navigate, managementAtlasProjectId, reloadManagement } = useWorkspace();
  const [market, setMarket] = useState<{ entry: string; opener: HTMLElement; siteId?: string; siteVersion?: string; snapshot?: string; label?: string; reference?: MarketReference; officialId?: string; location?: MarketLocation } | null>(null);
  const screeningHeading = useRef<HTMLHeadingElement>(null);
  const [session, setSession] = useState<Session | null>(liveReview?.session ?? null);
  const [benchmarkState, setBenchmarkState] = useState<{ sessionId: string; revision: number; data: BenchmarkRecommendation } | null>(null);
  const benchmark = session && benchmarkState && benchmarkState.sessionId === session.session_id && benchmarkState.revision === session.view.revision
    ? benchmarkState.data : null;
  useEffect(() => {
    if (!session) { setBenchmarkState(null); return; }
    const targetSessionId = session.session_id;
    const targetRevision = session.view.revision;
    const ac = new AbortController();
    api.recommendConstructionBenchmarks(session, 'new_2024_2026', ac.signal)
      .then(data => {
        if (!ac.signal.aborted) {
          setBenchmarkState(prev =>
            prev && prev.sessionId === targetSessionId && prev.revision > targetRevision
              ? prev
              : { sessionId: targetSessionId, revision: targetRevision, data });
        }
      })
      .catch(err => {
        if (!ac.signal.aborted && (err as { name?: string })?.name !== 'AbortError') {
          setBenchmarkState(prev => (prev?.sessionId === targetSessionId && prev?.revision === targetRevision ? null : prev));
        }
      });
    return () => ac.abort();
  }, [session?.session_id, session?.view.revision]);
  const [{ selection: spatialSelection, referenceOnly }, setSpatialSelection] = useState({ selection: '', referenceOnly: false });
  const [parcelResetKey, setParcelResetKey] = useState(0);
  const updateSpatialSelection = useCallback((selection: string, referenceOnly = false) => {
    setSpatialSelection({ selection, referenceOnly });
  }, []);
  const spatialSummary = useSpatialSummary(spatialSelection, page === 'spatial' && !!session);
  const [busy, setBusy] = useState(false);
  const [screeningTab, setScreeningTab] = useState<'status' | 'market'>('status');
  const [financeTab, setFinanceTab] = useState<'summary' | 'cashflow' | 'scenario'>('summary');
  const [scenarioTab, setScenarioTab] = useState<'comparison' | 'stress' | 'risk' | 'reverse' | 'redevelopment'>('comparison');
  const [financeCostDirty, setFinanceCostDirty] = useState(!!liveReview?.editorDrafts?.financeCost?.dirty);
  const [pfEvidenceOpener, setPfEvidenceOpener] = useState<HTMLButtonElement | null>(null);
  const [constructionDisclosureOpener, setConstructionDisclosureOpener] = useState<HTMLButtonElement | null>(null);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [targetMenuOpen, setTargetMenuOpen] = useState(false);
  const targetMenuRef = useRef<HTMLDivElement>(null);
  const targetTriggerRef = useRef<HTMLButtonElement>(null);
  const targetMenuId = useId();
  useEffect(() => {
    if (!targetMenuOpen) return;
    const outside = (event: PointerEvent) => {
      if (event.target instanceof Node && !targetMenuRef.current?.contains(event.target)) setTargetMenuOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { setTargetMenuOpen(false); targetTriggerRef.current?.focus(); }
    };
    const close = () => setTargetMenuOpen(false);
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    window.addEventListener('hashchange', close);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape);
      window.removeEventListener('hashchange', close);
    };
  }, [targetMenuOpen]);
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
  const [storedReview] = useState(() => readReviewState(draftStorageKey));
  const [saved, setSaved] = useState(() => storedReview.state === 'ok' || storedReview.state === 'version_mismatch' ? storedReview.inputs ?? null : null);
  const [automaticInputs, setAutomaticInputs] = useState<ReviewRequest | undefined>(liveReview?.automaticInputs ?? saved?.automaticInputs);
  const [automaticSnapshot, setAutomaticSnapshot] = useState(liveReview?.automaticSnapshot ?? saved?.automaticSnapshot);
  const [automaticValues, setAutomaticValues] = useState<AutomaticValue[]>(liveReview?.automaticValues ?? saved?.automaticValues ?? []);
  const recordAutomatic = (value: AutomaticValue) => setAutomaticValues(previous =>
    previous.some(item => item.field === value.field) ? previous : [...previous, structuredClone(value)]);
  const [decisionInherited, setDecisionInherited] = useState(liveReview?.decisionInherited ?? !!saved?.decision);
  const [decisionBasis, setDecisionBasis] = useState<ReviewRequest | null>(saved?.decisionBasis ?? null);
  const [caseName, setCaseName] = useState(saved?.case ?? 'manual');
  const [entryMode, setEntryMode] = useState<'candidate' | 'assumed'>(saved?.entryMode ?? (independent ? 'assumed' : 'candidate'));
  const [review, setReview] = useState<ReviewNote>(saved ? { decision: saved.decision, note: saved.note, judgmentEvidence: saved.judgmentEvidence } : blankNote);
  // 마운트 때의 편집 가능 값: 판본이 다른 저장본은 사용자가 바꾸기 전까지 다시 쓰지 않는다(#317 후속).
  const mountedEditable = useRef([review, caseName, entryMode, decisionBasis]);
  const carry = useRef<RestoreCarry | null>(liveReview?.restoreCarry ?? null);
  const seenMemoRevision = useRef(memoRevision);
  useEffect(() => {
    if (!proposalId || (seenMemoRevision.current === memoRevision && saved)) return;
    seenMemoRevision.current = memoRevision;
    try {
      const memo = readProposalNote(sessionStorage, proposalId);
      if (memo.state === 'saved') setReview(current => ({ ...current, note: memo.note }));
    } catch { /* Preserve current input when storage is unavailable. */ }
  }, [proposalId, memoRevision]);
  const [message, setMessage] = useState('');
  const [messageError, setMessageError] = useState(false);
  const [routineRestoreMessage, setRoutineRestoreMessage] = useState<string | null>(null);
  const [storageUnavailable, setStorageUnavailable] = useState(false);
  const [runHistoryNotice, setRunHistoryNotice] = useState('');
  const [calculating, setCalculating] = useState(false);
  const [reviewKey, setReviewKey] = useState(0);
  const [draftReset, resetDraft] = useState(0);
  const [pair, setPair] = useState<{ reply: Comparison; baseline: Session } | null>(liveReview?.pair ?? null);
  const [lastRun, setLastRun] = useState<Session | null>(liveReview?.lastRun ?? null);
  const [draft, setDraft] = useState<CompositionDraft | null>(null);
  const [footprintDraft, setFootprintDraft] = useState<string | null>(null);
  const [scheduleDirty, setScheduleDirty] = useState(!!liveReview?.editorDrafts?.schedule?.dirty);
  const [cashflowSelectedMonth, setCashflowSelectedMonth] = useState<string | null>(null);
  const [cashflowDraftPreview, setCashflowDraftPreview] = useState<ScheduleDraft | null>(null);
  const [pricingDirty, setPricingDirty] = useState(!!liveReview?.editorDrafts?.pricing?.dirty);
  const [developmentDirty, setDevelopmentDirty] = useState(!!liveReview?.editorDrafts?.development?.dirty);
  const [housingPricesDirty, setHousingPricesDirty] = useState(!!liveReview?.editorDrafts?.housing?.dirty);
  const compositionFormId = useId();
  const [draftSources, setDraftSources] = useState<EditorSessions>(() => liveReview?.editorDrafts ? restoreEditorDrafts(liveReview.editorDrafts, liveReview.session.view.request, liveReview.session).sessions : {});
  const editorDrafts = useRef<EditorDrafts>(liveReview?.editorDrafts ?? saved?.editorDrafts ?? {});
  const editorDirty = { development: developmentDirty, pricing: !!draft?.dirty || pricingDirty, housing: housingPricesDirty, financeCost: financeCostDirty, schedule: scheduleDirty };
  useEffect(() => { setDraftSources(held => releaseCleanEditorSessions(held, editorDirty)); },
    [draftSources, developmentDirty, draft?.dirty, pricingDirty, housingPricesDirty, financeCostDirty, scheduleDirty]);
  const baseline = useRef<ReviewRequest | null>(liveReview?.baseline ?? null);
  const savedBaselineRef = useRef<ReviewRequest | null>(liveReview?.baseline ?? null);
  const initialPlanRef = useRef<ReviewRequest | null>(liveReview?.quantityBaseline?.request ?? null);
  const previousPlanRef = useRef<ReviewRequest | null>(null);
  const initialCostReference = useRef<ReviewRequest | undefined>(liveReview?.initialCostReference);
  const baselinePlan = useRef<BaselinePlan | null>(
    liveReview?.quantityBaseline ??
      (liveReview?.baseline ? capturePlan(liveReview.session, liveReview.baseline) : null),
  );
  const screeningTemplate = useRef<Session['view'] | null>(liveReview?.screeningTemplate ?? null);
  const lock = useRef(false);
  const pendingReverse = useRef(liveReview?.pendingReverse ?? new Map<string, Session[]>());
  const liveSessions = useRef(liveReview);
  const transferred = useRef(false);
  const captureLock = useRef(false);
  const reverseVisited = useRef(false);
  if (page === 'reverse') reverseVisited.current = true;
  function currentLiveReview() {
    return session ? { session, pendingReverse: pendingReverse.current, pair, lastRun, needsRefresh, decisionInherited, baseline: baseline.current,
      quantityBaseline: baselinePlan.current, initialCostReference: initialCostReference.current, automaticInputs, automaticSnapshot, automaticValues, editorDrafts: editorDrafts.current, screeningTemplate: screeningTemplate.current, restoreCarry: carry.current } : undefined;
  }
  useEffect(() => { liveSessions.current = currentLiveReview(); }, [session, pair, lastRun, needsRefresh, decisionInherited, automaticInputs, automaticSnapshot, automaticValues, draftReset]);
  useEffect(() => () => {
    const live = liveSessions.current;
    if (transferred.current || !live) return;
    if (retainLiveReview) { retainLiveReview(live); return; }
    for (const owned of [live.session, live.pair?.baseline, ...[...(live.pendingReverse?.values() ?? [])].flat()]) {
      if (owned) void api.delete(owned).catch(() => { /* Bounded server storage remains the fallback. */ });
    }
  }, []);

  function persistReview() {
    if (!session && !saved) return;
    if (reviewState.keepsStoredVersion(storedReview, !!session, mountedEditable.current, [review, caseName, entryMode, decisionBasis])) return;
    const restoreA = session ? baseline.current : (saved?.restoreA ?? null);
    const restoreB = session ? persistedRestoreRequest(session, carry.current) : saved?.restoreB;
    const quantityBaseline = session ? (baselinePlan.current?.request ?? null) : (saved?.quantityBaseline ?? null);
    const initialCost = session ? initialCostReference.current : saved?.initialCostReference;
    if (!restoreB) return;
    try {
      saveReview({
        ...review, decisionBasis, case: caseName, entryMode, restoreA, restoreB, quantityBaseline, initialCostReference: initialCost, editorDrafts: editorDrafts.current, automaticInputs, automaticSnapshot, automaticValues,
        sourceSelection: session?.source_selection ? selectionSchema.parse(session.source_selection)
          : saved?.sourceSelection,
      }, session?.view.snapshot_id ?? saved?.sourceSnapshot, draftStorageKey);
      setStorageUnavailable(false);
      onDraftSaved?.();
    } catch {
      setStorageUnavailable(true);
    }
  }
  function recordEditorDraft<K extends ReviewEditor>(editor: K, data: RawDrafts[K], dirty: boolean) {
    if (!session) return;
    const source = editorSource(session, draftSources, editor);
    // Also retain UI-only choices/touched blanks without making them calculation blockers.
    (editorDrafts.current as Record<string, unknown>)[editor] = captureEditorDraft(editor, source, data, dirty);
    persistReview();
  }
  useEffect(persistReview, [caseName, entryMode, review, saved, session, decisionBasis, draftStorageKey, onDraftSaved, reviewKey, automaticInputs, automaticSnapshot, automaticValues]);

  useEffect(() => { onBusyChange?.(busy); }, [busy, onBusyChange]);

  async function task(work: () => Promise<void>, failure?: string) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setMessageError(false);
    setRoutineRestoreMessage(null);
    try {
      await work();
    } catch (error) {
      const sourceChanged = error instanceof ApiError && error.code === 'source_snapshot_changed';
      setMessageError(true);
      setMessage(sourceChanged ? '원천 자료가 달라져 열지 못했습니다. 후보 자료를 다시 조회한 뒤 검토를 시작하세요.'
        : failure ?? '작업을 완료하지 못했습니다. 현재 입력을 확인하고 다시 시도하세요.');
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function releasePending(origin: Session) {
    const pending = takeAlternatives(pendingReverse.current, origin);
    await Promise.all(pending.map(async item => { try { await api.delete(item); } catch { /* Server storage is bounded. */ } }));
  }

  async function release(old: Session) {
    await releasePending(old);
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
    let active = preserveJudgment ? hideResult(next) : next;
    let initialCalculationNotice = '';
    screeningTemplate.current = next.view;
    if (!preserveJudgment && entry === 'candidate' && active.view.result === null
        && reviewState.canCalculate(active, { busy: false, needsRefresh: false, footprintValid: true }, screeningTemplate.current)) {
      try {
        active = await calculateRun(active, screeningTemplate.current, attached => {
          active = attached;
        });
        screeningTemplate.current = active.view;
      } catch (err) {
        screeningTemplate.current = active.view;
        initialCalculationNotice = err instanceof ApiError && err.code === 'binding_mismatch'
          ? '검토 대상 기준 정보를 다시 확인한 뒤 산정을 실행하세요.'
          : '초기 사업수지 산정을 완료하지 못했습니다. 필수 입력을 확인한 뒤 다시 산정하세요.';
      }
    }
    const validBaseline = reviewState.hasComparableBaseline(active);
    baseline.current = validBaseline ? structuredClone(active.view.request) : null;
    savedBaselineRef.current = baseline.current ? structuredClone(baseline.current) : null;
    initialPlanRef.current = structuredClone(active.view.request);
    previousPlanRef.current = null;
    initialCostReference.current = undefined;
    baselinePlan.current = capturePlan(active, structuredClone(active.view.request), quantityForPlan(active));
    if (previousSite && previousSite !== next.view.mapping.site_id) {
      updateSpatialSelection('');
      setParcelResetKey(key => key + 1);
    }
    setCaseName(example);
    setTargetMenuOpen(false);
    setFinanceMode('finance');
    setFinanceTab('summary');
    
    setScreeningTab('status');
    setScheduleDirty(false); setFinanceCostDirty(false);
    setDevelopmentDirty(false); setHousingPricesDirty(false);
    setDraft(null); setFootprintDraft(null); setScheduleDirty(false); setFinanceCostDirty(false); setPricingDirty(false);
    setPricingDirty(false);
    setEntryMode(entry);
    setSaved(null);
    if (!preserveJudgment) setReview(blankNote);
    setDecisionBasis(null);
    setDecisionInherited(preserveJudgment);
    setReviewKey(key => key + 1);
    setPair(null);
    setDraft(null);
    setFootprintDraft(null);
    setLastRun(reviewState.currentResult(active) || reviewState.currentScopedResult(active) ? active : null);
    editorDrafts.current = {};
    setDraftSources({});
    setAutomaticInputs(structuredClone(active.view.request));
    setAutomaticSnapshot(active.view.snapshot_id);
    setAutomaticValues([]);
    setSession(active);
    setNeedsRefresh(false);
    if (initialCalculationNotice) {
      setMessageError(true);
      setMessage(initialCalculationNotice);
    } else {
      setMessage(example === 'illustrative' ? '가상 시뮬레이션입니다. 모든 값은 예시 가정이며 시장 관측이나 예측이 아닙니다.' : entry === 'assumed' ? '독립 분석을 열었습니다. 입력하지 않은 값은 미확인 상태입니다.' : '');
    }
    if (pair) await release(pair.baseline);
    if (session) await release(session);
  }

  async function restore(inputs: NonNullable<typeof saved>) {
    const next = await createBoundSession(inputs.case, inputs.sourceSelection);
    try {
      if (inputs.sourceSnapshot && inputs.sourceSnapshot !== next.view.snapshot_id) {
        throw new ApiError('binding_mismatch', undefined, 'source_snapshot_changed');
      }
      const original = inputs.automaticInputs;
      const regional = next.view.source.project_review?.regional_evidence;
      const prepareSavedRequest = (raw: ReviewRequest, stripRegionalParcel: boolean): ReviewRequest => {
        const migrated = migrateLegacySelection(raw, next.view.request, inputs.sourceSelection);
        if (!stripRegionalParcel || !regional) return migrated;
        const refs = Array.isArray(migrated.plan.evidence_ids) ? migrated.plan.evidence_ids : [];
        if (!refs.some(ref => typeof ref === 'string' && ref.startsWith('parcel-area|'))) return migrated;
        return {
          ...migrated,
          plan: {
            ...migrated.plan,
            evidence_ids: refs.filter(ref => typeof ref !== 'string' || (!ref.startsWith('parcel-area|') &&
              ref !== regional?.assumptions.assumed_far_percent?.evidence_id)),
            areas: {
              ...(migrated.plan.areas as Record<string, unknown>),
              legal_site_area_m2: null,
              assumed_far_percent: null,
              assumed_bcr_percent: null,
            },
          },
        };
      };
      const restoredA = inputs.restoreA ? prepareSavedRequest(inputs.restoreA, true) : null;
      const restoredB = prepareSavedRequest(inputs.restoreB, false);
      const savedQtyBase = inputs.quantityBaseline ?? inputs.restoreA ?? next.view.request;
      const restoredQtyBaseline = savedQtyBase ? prepareSavedRequest(savedQtyBase, true) : null;
      const restoredInitialCost = inputs.initialCostReference ? prepareSavedRequest(inputs.initialCostReference, true) : undefined;
      if ((restoredA && !sameInputContext(restoredA, next.view.request)) ||
          (restoredQtyBaseline && !sameInputContext(restoredQtyBaseline, next.view.request)) ||
          (restoredInitialCost && !sameInputContext(restoredInitialCost, next.view.request)) ||
          !sameInputContext(restoredB, next.view.request)) {
        throw new ApiError('binding_mismatch', undefined, 'saved_context_changed');
      }
      restoreEditorDrafts(inputs.editorDrafts, inputs.restoreB, next);
      const reply = await api.command(next, { operation: 'restore', request: restoredB });
      const restoredDrafts = restoreEditorDrafts(inputs.editorDrafts, inputs.restoreB, reply);
      setAutomaticInputs(original && sameInputContext(original, next.view.request)
        ? structuredClone(original) : structuredClone(next.view.request));
      setAutomaticSnapshot(original && sameInputContext(original, next.view.request) ? inputs.automaticSnapshot : next.view.snapshot_id);
      setAutomaticValues(original && sameInputContext(original, next.view.request) ? inputs.automaticValues ?? [] : []);
      screeningTemplate.current = next.view;
      setScreeningTab('status');
      if (pair) void release(pair.baseline);
      setPair(null);
      baseline.current = restoredA;
      savedBaselineRef.current = restoredA ? structuredClone(restoredA) : null;
      initialPlanRef.current = restoredQtyBaseline ? structuredClone(restoredQtyBaseline) : null;
      previousPlanRef.current = null;
      initialCostReference.current = restoredInitialCost;
      let restoredBaselineQty = restoredQtyBaseline ? quantityForPlan(next) : null;
      if (restoredQtyBaseline) {
        // Reuse only a quantity bound to the same complete plan, including its version.
        if (!restoredBaselineQty || JSON.stringify(restoredQtyBaseline.plan) !== JSON.stringify(next.view.request.plan)) {
          try {
            restoredBaselineQty = await api.calculateQuantity(restoredQtyBaseline.plan);
          } catch {
            restoredBaselineQty = null;
          }
        }
      }
      baselinePlan.current = restoredQtyBaseline ? capturePlan(next, restoredQtyBaseline, restoredBaselineQty) : null;
      carry.current = restoreCarry(restoredB, reply);
      publish(hideResult(reply), next);
      editorDrafts.current = restoredDrafts.drafts;
      setDraftSources(restoredDrafts.sessions);
      setDevelopmentDirty(!!restoredDrafts.drafts.development?.dirty);
      setPricingDirty(!!restoredDrafts.drafts.pricing?.dirty);
      setHousingPricesDirty(!!restoredDrafts.drafts.housing?.dirty);
      setFinanceCostDirty(!!restoredDrafts.drafts.financeCost?.dirty);
      setScheduleDirty(!!restoredDrafts.drafts.schedule?.dirty);
      setSaved(null);
      const restoredMsg = restoreMessage(reply.view.restore_verification);
      setRoutineRestoreMessage(unverifiedRestoreItems(reply.view.restore_verification).length === 0 ? restoredMsg : null);
      setMessage(restoredMsg);
    } catch (error) {
      await release(next);
      throw error;
    }
  }

  async function createBoundSession(example: typeof caseName, selection?: SourceSelection | null) {
    if (selection) {
      const { response } = selection.catalog_id ? await api.projectSource(selection.catalog_id) : await api.source(selection.source_case);
      const source = selection.use_fallback ? response.fallback : response;
      if (!source) throw new ApiError('binding_mismatch', undefined, 'source_snapshot_changed');
      return selectSource(selection, source, response);
    }
    return api.create(example);
  }

  async function compare(alternative: Session, initialRequest?: ReviewRequest) {
    const request = initialRequest ?? baseline.current;
    if (!request || !(reviewState.currentResult(alternative) ?? reviewState.currentScopedResult(alternative))) throw new ApiError('binding_mismatch');
    const selection = alternative.source_selection ? selectionSchema.parse(alternative.source_selection) : null;
    const retained = initialRequest ? undefined : pair?.baseline;
    const base = retained ?? await createBoundSession(caseName, selection);
    try {
      if (base.view.snapshot_id !== alternative.view.snapshot_id ||
          base.view.mapping.site_id !== alternative.view.mapping.site_id ||
          base.view.mapping.site_version !== alternative.view.mapping.site_version ||
          !sameInputContext(request, base.view.request)) {
        throw new ApiError('binding_mismatch');
      }
      const current = retained ?? await calculateRun(await api.command(base, { operation: 'restore', request }), base.view);
      if (initialRequest) {
        const expected = constructionAmount(initialRequest), actual = constructionAmount(current.view.request);
        if (!reviewState.hasComparableBaseline(current) || !expected || !actual ||
            expected.kind !== actual.kind || expected.amount !== actual.amount) throw new ApiError('binding_mismatch');
      }
      const reply = await api.compare(current, alternative);
      if (initialRequest) {
        baseline.current = structuredClone(current.view.request);
        savedBaselineRef.current = structuredClone(current.view.request);
        initialCostReference.current = undefined;
        setReviewKey(key => key + 1);
      }
      setPair({ reply, baseline: current });
      const unverified = unverifiedRestoreItems(current.view.restore_verification).length;
      setMessage('기준안과 대안의 비교 결과를 확인하세요.' + (unverified ? ` 기준안의 저장 근거 ${unverified}건은 다시 확인하지 못해 미확인 가정으로 계산했습니다.` : ''));
      return reply.comparison.state === 'comparable';
    } catch (error) {
      if (retained) setPair(null);
      await release(base);
      throw error;
    }
  }

  function publish(reply: Session, previous: Session, appliedEditor?: ReviewEditor) {
    const retainedDrafts = retainEditorSessions(draftSources, previous, reply, editorDirty, appliedEditor);
    setDraftSources(retainedDrafts);
    // Only a confirmed writer/context replacement consumes a draft; failures never reach here.
    editorDrafts.current = retainEditorDrafts(editorDrafts.current, retainedDrafts);
    if (reply.session_id !== previous.session_id || reply.event_version !== previous.event_version) void releasePending(previous);
    setSession({ ...reply, source_selection: previous.source_selection });
    if (!retainedDrafts.pricing) { setPricingDirty(false); setDraft(null); }
    setNeedsRefresh(false);
    setFootprintDraft(null);
    if (reviewState.currentResult(reply) || reviewState.currentScopedResult(reply)) {
      setLastRun(reply);
      if (proposalId) setRunHistoryNotice(proposalRunNotice(recordProposalRun(sessionStorage, proposalId, reply)));
    }
  }

  function rememberInitialCost(reply: Session) {
    if (baseline.current || constructionAmount(initialCostReference.current ?? baselinePlan.current?.request) ||
        !constructionAmount(reply.view.request)) return;
    initialCostReference.current = structuredClone(reply.view.request);
  }

  async function mutate(base: Session, command: Command, recalculate = false, adoptCostReference = false) {
    setSession(hideResult(base));
    setDecisionInherited(true);
    setNeedsRefresh(true);
    const reply = await api.command(base, command);
    if (reply.view.request.plan.version !== base.view.request.plan.version ||
        JSON.stringify(reply.view.request.plan) !== JSON.stringify(base.view.request.plan)) {
      previousPlanRef.current = structuredClone(base.view.request);
    }
    if (adoptCostReference) rememberInitialCost(reply);
    publish(reply, base);
    if (recalculate) {
      await calculate({ ...reply, source_selection: base.source_selection });
      return;
    }
    setMessage(command.operation === 'undo'
      ? '직전 입력을 복원했습니다. 사업수지에서 재계산하면 복원한 조건의 결과를 볼 수 있습니다.'
      : '수정안에 적용했습니다. 사업수지에서 재계산하면 변경한 조건의 결과를 볼 수 있습니다.');
  }

  async function applyValidatedEdit(base: Session, request: ReviewRequest, recalculate = false, editor?: ReviewEditor, adoptCostReference = false) {
    if (lock.current) return;
    let issue: string | undefined;
    await task(async () => {
      let reply: Session;
      try {
        reply = await api.command(base, { operation: 'edit', request });
      } catch (error) {
        const invalid = error instanceof ApiError && (error.status === 400 || error.status === 422);
        if (!invalid) {
          setSession(hideResult(base));
          setNeedsRefresh(true);
        }
        issue = invalid
          ? '입력 조합을 적용할 수 없습니다. 대지면적, 연면적 구성 합계와 주택형 면적을 확인하세요.'
          : '서버의 현재 입력을 다시 확인한 뒤 재시도하세요.';
        return;
      }
      setDecisionInherited(true);
      if (reply.view.request.plan.version !== base.view.request.plan.version ||
          JSON.stringify(reply.view.request.plan) !== JSON.stringify(base.view.request.plan)) {
        previousPlanRef.current = structuredClone(base.view.request);
      }
      if (adoptCostReference) rememberInitialCost(reply);
      publish(reply, base, editor);
      if (recalculate) await calculate({ ...reply, source_selection: base.source_selection });
      else setMessage('입력을 적용했습니다. 재계산하면 현재 사업수지에 반영됩니다.');
    });
    if (issue) throw new Error(issue);
  }

  async function applyEditorRequest(editor: ReviewEditor, request: ReviewRequest, recalculate = false, adoptCostReference = false) {
    if (lock.current || needsRefresh || !session) return;
    try {
      const source = editorSource(session, draftSources, editor);
      const currentRequest = applyStageChanges(editor, source, request, session);
      if (JSON.stringify(currentRequest) === JSON.stringify(session.view.request)) {
        if (recalculate) await task(() => calculate(session));
        return;
      }
      await applyValidatedEdit(session, currentRequest, recalculate, editor, adoptCostReference);
    } catch (error) {
      setMessageError(true);
      setMessage(error instanceof Error ? error.message : '입력을 적용하지 못했습니다. 편집 값은 보존했습니다.');
      throw error;
    }
  }

  async function refresh(base: Session, keepFootprintDraft = false) {
    const refreshed = await api.refresh(base);
    publish(refreshed, base);
    if (keepFootprintDraft && footprintDraft !== null && footprintDraft !== (planFootprint(refreshed.view.request) ?? '')) {
      setFootprintDraft(footprintDraft);
    }
    setMessage('현재 서버 상태를 조회했습니다.');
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
    const eligible = !baseline.current
      && reviewState.hasComparableBaseline(reply)
      && !reply.view.request.plan.plan_id.startsWith('rebound-plan-');
    const initial = initialCostReference.current ?? baselinePlan.current?.request;
    const initialAmount = constructionAmount(initial);
    const firstReference = eligible && initial && initialAmount ? firstCostBaseline(initial, reply.view.request) : null;
    const needsReferenceRun = !!firstReference &&
      JSON.stringify(firstReference) !== JSON.stringify(reply.view.request);
    const autoEstablished = eligible && (!initialAmount || (!!firstReference && !needsReferenceRun));
    if (autoEstablished) {
      baseline.current = structuredClone(reply.view.request);
      savedBaselineRef.current = structuredClone(reply.view.request);
      initialCostReference.current = undefined;
      if (!baselinePlan.current) {
        baselinePlan.current = capturePlan(reply, baseline.current, quantityForPlan(reply));
      }
    }
    publish(reply, base);
    setMessage(reviewState.currentResult(reply) ? '현재 자금조달 조건으로 산정했습니다.'
      : reviewState.currentScopedResult(reply) ? '현재 가정에서 산출 가능한 항목을 표시했습니다.'
      : '현재 가정으로 계산 결과를 표시할 수 없습니다. 결과 영역의 확인 항목을 확인하세요.');
    if (eligible && needsReferenceRun && firstReference) {
      try {
        await compare({ ...reply, source_selection: base.source_selection }, firstReference);
      } catch {
        setMessage('초기 공사비 기준안 산정에 실패했습니다. 현재 조건으로 기준안을 다시 설정할 수 있습니다.');
      }
      return;
    }
    if (eligible && initialAmount && !firstReference) {
      setMessage('초기 공사비와 현재 산정 기준이 다릅니다. 비교하려면 기준안을 확인하거나 다시 설정하세요.');
      return;
    }
    if (!autoEstablished && (pair || (baseline.current && JSON.stringify(baseline.current) !== JSON.stringify(reply.view.request))) &&
        (reviewState.currentResult(reply) ?? reviewState.currentScopedResult(reply)) &&
        !reply.view.request.plan.plan_id.startsWith('rebound-plan-')) {
      try {
        const compared = await compare({ ...reply, source_selection: base.source_selection });
        setMessage(compared ? '산정 완료 · 기준안과 대안의 비교 결과를 확인하세요.' : '대안 산정 완료 · 기준안 비교 범위를 확인하세요.');
      } catch {
        setMessage('대안 산정 완료 · 기준안 비교는 미산정입니다. 기준안 조건을 확인하세요.');
      }
    }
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
      current = {
        ...await api.command(current, {
          operation: 'attach_screening', input: template.screening_input, rule_id: template.rule_id,
          mapping: { ...template.screening_mapping, plan_version: current.view.request.plan.version },
        }),
        source_selection: base.source_selection,
      };
      onAttach?.(current);
    }
    return {
      ...await api.command(current, { operation: 'calculate' }),
      source_selection: base.source_selection,
    };
  }

  useEffect(() => {
    if (!entryRequest) return;
    if (entryRequest.mode === 'assumed' && !session && !saved) {
      void task(() => replace('manual', () => api.create('manual'), 'assumed'),
        '독립 가정 분석을 열지 못했습니다. 가정 분석 열기를 다시 눌러 주세요.');
    }
    onEntryHandled?.();
  }, [entryRequest]);

  const project = session?.view.source.project_review;
  const representativeParcel = project?.regional_evidence?.address.location.location?.pnu;
  const selectedName = session?.view.source.records?.find(row => row.site_id === session.view.mapping.site_id)?.fields.site_name?.value;
  const reviewLabel = caseName === 'illustrative' || (!session?.source_selection && caseName === 'synthetic') ? '가상 시뮬레이션' : entryMode === 'assumed' ? '독립 가정 분석'
    : typeof selectedName === 'string' ? selectedName : caseLabel ?? '예시 검토';
  const activeCandidate = session?.source_selection
    ? { id: session.view.mapping.site_id, version: session.view.mapping.site_version, snapshot: session.view.snapshot_id }
    : undefined;
  const planVersion = session?.view.request.plan.version;
  const appliedFootprint = session && planFootprint(session.view.request);
  const footprint = footprintDraft ?? appliedFootprint ?? '';
  const pendingFootprint = footprint !== (appliedFootprint ?? '');
  const draftBlocked = pendingFootprint || !!draft?.dirty || financeCostDirty || scheduleDirty || pricingDirty || developmentDirty || housingPricesDirty;
  const businessDraftBlocked = pendingFootprint || pendingForStage('business', editorDirty, session?.view.request);
  const visibleDraftBlocked = page === 'finance' && financeTab === 'summary' ? businessDraftBlocked : draftBlocked;
  const d11InputPending = busy || needsRefresh || draftBlocked;
  const { session: displayedSession } = displayedReview(session,
    { draftBlocked: visibleDraftBlocked, needsRefresh, busy, redevelopment: financeMode === 'redevelopment' });
  const displayedQuantities = quantityForPlan(session)?.values;
  const appliedUnits = displayedQuantities?.general_sale_units;
  const displayedTotalGfa = displayedQuantities?.total_gfa_m2;
  const displayedFootprint = displayedQuantities?.building_footprint_m2 ?? appliedFootprint;
  const currentResult = reviewState.currentResult(displayedSession);
  // Historical display only: never feed stale results into export, comparison or underwriting.
  const historicalFinance = !currentResult && !reviewState.currentScopedResult(displayedSession) && lastRun && session?.session_id === lastRun.session_id && reviewState.currentResult(lastRun) ? lastRun : null;
  const scopedResult = reviewState.currentScopedResult(displayedSession);
  const analysisSession = (currentResult || scopedResult) && !busy && !needsRefresh && !draftBlocked ? displayedSession : null;
  const stressEnabled = stressBaselineSupported(displayedSession) && !busy && !needsRefresh && !draftBlocked;
  const stress = useFixedStress(api, displayedSession, stressEnabled);
  useEffect(() => { setPolicyTarget(null); }, [session?.session_id, session?.event_version]);
  const comparison = reviewState.currentComparison(pair?.reply ?? null, pair?.baseline ?? null, displayedSession);
  const exportSession = !busy && !needsRefresh && !draftBlocked && displayedSession && exportTarget(displayedSession)
    ? displayedSession : null;
  const currentPolicyTarget = policyTarget && analysisSession && policyTarget.sessionId === analysisSession.session_id &&
    policyTarget.event === analysisSession.event_version ? policyTarget : null;
  const disclosure = exportSession && policyDisclosure?.sessionId === exportSession.session_id && policyDisclosure.event === exportSession.event_version ? policyDisclosure.policy : null;
  const exportBaseline = comparison?.state === 'comparable' && pair ? exportTarget(pair.baseline) : null;
  const exportComparison = comparison?.state === 'comparable' && exportBaseline
    ? { pair_id: comparison.pair_id, baseline: exportBaseline } : null;
  const exportKey = exportSession
    ? [exportSession.session_id, exportSession.event_version, exportComparison?.pair_id].join(':') : 'unavailable';
  const canCalculate = reviewState.canCalculate(session, {
    busy, needsRefresh, footprintValid: !developmentDirty && !housingPricesDirty && (!pendingFootprint || validFootprint(footprint, project ? 4 : 1)),
  }, screeningTemplate.current);
  const hasValidAlternative = reviewState.hasComparableBaseline(displayedSession);
  const canCompare = !busy && !needsRefresh && !draftBlocked && !!baseline.current && !!session &&
    !session.view.request.plan.plan_id.startsWith('rebound-plan-') && (hasValidAlternative || canCalculate);
  const canEstablishBaseline = !draftBlocked && !needsRefresh && !busy && !session?.view.request.plan.plan_id.startsWith('rebound-plan-') && hasValidAlternative;
  const baselineScopeNote = (req: ReviewRequest) => {
    const hasFin = !!constructionAmount(req) || (Array.isArray(req.scenario.price_rows) && req.scenario.price_rows.some(r => r.price_krw != null));
    const hasPer = Array.isArray(req.scenario.periods) && req.scenario.periods.length > 0;
    return hasFin && hasPer ? '개발안·재무 입력' : hasFin ? '부분 재무 입력' : '개발안 물량 기준';
  };
  const baselineCandidates = [
    ['saved', '저장된 기준안', savedBaselineRef.current],
    ['initial', '보존된 개발안', initialPlanRef.current],
    ['previous', '이전 개발안', previousPlanRef.current],
  ] as const;
  const baselineOptions = (() => {
    if (!session) return [];
    const seen = new Set<string>();
    const list: { key: 'saved' | 'initial' | 'previous'; label: string; planVersion: number; scenarioVersion: number; scopeNote: string }[] = [];
    for (const [key, label, req] of baselineCandidates) {
      if (!req || !sameInputContext(req, session.view.request)) continue;
      const sig = JSON.stringify(req);
      if (seen.has(sig)) continue;
      seen.add(sig);
      list.push({ key, label, planVersion: req.plan.version, scenarioVersion: req.scenario.version, scopeNote: baselineScopeNote(req) });
    }
    return list;
  })();
  const selectedBaselineKey = baseline.current ? baselineOptions.find(option =>
    JSON.stringify(baselineCandidates.find(([key]) => key === option.key)?.[2]) === JSON.stringify(baseline.current)
  )?.key : undefined;
  function selectBaselineOption(key: 'saved' | 'initial' | 'previous') {
    if (busy || !session) return;
    const req = key === 'saved' ? savedBaselineRef.current : key === 'initial' ? initialPlanRef.current : previousPlanRef.current;
    if (!req || !sameInputContext(req, session.view.request)) return;
    if (pair) void release(pair.baseline);
    baseline.current = structuredClone(req);
    setPair(null);
    setReviewKey(k => k + 1);
    const label = key === 'saved' ? '저장된 기준안' : key === 'initial' ? '보존된 개발안' : '이전 개발안';
    setMessage(`${label} (개발안 v${req.plan.version})을 기준안으로 선택했습니다. 비교 실행을 눌러 확인하세요.`);
  }
  async function compareFromWorkspace(target: Session) {
    if (draftBlocked || needsRefresh || !baseline.current) return;
    let alternative = target;
    if (!reviewState.hasComparableBaseline(alternative)) {
      setSession(hideResult(alternative));
      setNeedsRefresh(true);
      setMessage('대안 재산정 중 · 비교 준비');
      setCalculating(true);
      let calculated: Session;
      try {
        calculated = await calculateRun(alternative, screeningTemplate.current, attached => {
          setSession({ ...hideResult(attached), source_selection: alternative.source_selection });
        });
      } finally {
        setCalculating(false);
      }
      publish(calculated, alternative);
      alternative = { ...calculated, source_selection: alternative.source_selection };
      if (!reviewState.hasComparableBaseline(alternative)) {
        setMessageError(true);
        setMessage('현재 대안에서 비교 가능한 재무 지표를 산출하지 못했습니다. 필수 입력을 확인하세요.');
        return;
      }
    }
    await compare(alternative);
  }
  function establishComparisonBaseline() {
    if (!canEstablishBaseline || !session) return;
    if (pair) void release(pair.baseline);
    baseline.current = structuredClone(session.view.request);
    savedBaselineRef.current = structuredClone(session.view.request);
    initialCostReference.current = undefined;
    baselinePlan.current = capturePlan(session, baseline.current, quantityForPlan(session));
    setPair(null); setReviewKey(key => key + 1);
    setMessage('현재 산정 조건을 기준안으로 저장했습니다. 대안을 수정하고 비교하세요.');
  }
  const historicalDecision = !!review.decision && (decisionInherited || !decisionBasis ||
    JSON.stringify(decisionBasis) !== JSON.stringify(session?.view.request));

  const headings: Record<'atlas' | 'screening' | 'spatial' | 'finance' | 'reverse' | 'decision', [string, string | undefined]> = {
    atlas: ['후보 목록', undefined],
    screening: ['자료 확인', undefined],
    spatial: ['물량 편집', session ? `${reviewLabel} · 현재 개발안` : undefined],
    finance: ['사업수지·자금', undefined],
    reverse: ['사업수지·자금', '목표를 맞추려면 한 가지 가정이 얼마여야 하는지 거꾸로 찾습니다 · 기준은 사업수지의 현재 계산 Run입니다'],
    decision: ['판단 보고서', undefined],
  };
  const heading = page === 'landing' || page === 'home' || page === 'proposals' || page === 'manage' || page === 'ax-review' ? headings.atlas : headings[page];
  function startAssumed() {
    if (independent || caseLabel) {
      if (session && !window.confirm('현재 검토 조건을 초기화하고 직접 입력을 시작할까요?')) return;
      void task(() => replace('manual', () => api.create('manual'), 'assumed'),
        '독립 가정 분석을 열지 못했습니다. 가정 분석 열기를 다시 눌러 주세요.');
    } else {
      onOpenIndependent?.();
    }
  }
  const switchDraftBlocked = draftBlocked;
  const switchBlocked = busy || switchDraftBlocked || needsRefresh;
  const targetSwitchBlocked = busy || needsRefresh;
  const calculationBlockReason = busy ? '산정 중' : needsRefresh ? '현재 검토 다시 불러오기 필요' : developmentDirty ? '개발안 변경사항 미적용' : housingPricesDirty ? '분양가격 변경사항 미적용' : financeCostDirty ? '금융비용 변경사항 미적용' : scheduleDirty && (financeTab !== 'summary' || usesMonthlyFinance(session?.view.request)) ? '기간·월별 가정 미적용' : pricingDirty ? '공사비 기준 변경사항 미적용' : pendingFootprint && !canCalculate ? '건축면적 입력 확인 필요' : !canCalculate ? '사업지 기초 입력 확인 필요' : draft && !draft.valid ? '공사비 및 분석 조건 입력 확인 필요' : '';
  const financeCalculationLabel = busy ? '산정 중' : calculationBlockReason ? '조건 확인 필요' : session?.view.calculation_status === 'calculation_failed' ? '산정 실패' : session?.view.calculation_status === 'recalculation_required' ? '재산정 필요' : currentResult ? '산정 완료' : scopedResult ? '부분 산정' : '산정 가능';
  useEffect(() => { onUnappliedChange?.(switchDraftBlocked); }, [switchDraftBlocked, onUnappliedChange]);
  const reviewStage = page === 'screening' || page === 'spatial' || page === 'finance' || page === 'decision' || page === 'reverse';
  const financeActive = page === 'finance' || page === 'reverse';
  const activeFinanceTab = page === 'reverse' ? 'scenario' : financeTab;
  const activeScenarioTab = page === 'reverse' ? 'reverse' : scenarioTab;
  const inlineConditions = activeFinanceTab === 'summary';
  function selectFinanceTab(tab: 'summary' | 'cashflow' | 'scenario') {
    setFinanceTab(tab); setFinanceMode(tab === 'scenario' && scenarioTab === 'redevelopment' ? 'redevelopment' : tab === 'scenario' && scenarioTab === 'risk' ? 'risk' : 'finance'); if (page === 'reverse') { setScenarioTab('comparison'); navigate('finance'); }
  }
  function selectScenarioTab(value: typeof scenarioTab) {
    setScenarioTab(value); setFinanceTab('scenario');
    if (value === 'reverse') navigate('reverse');
    else { if (page === 'reverse') navigate('finance'); setFinanceMode(value === 'risk' ? 'risk' : value === 'redevelopment' ? 'redevelopment' : 'finance'); }
  }
  const editKey = [session?.session_id, session?.event_version, draftReset].join(':');
  const sourceFor = (editor: ReviewEditor) => editorSource(session!, draftSources, editor);
  const editorKey = (editor: ReviewEditor) => [sourceFor(editor).session_id, sourceFor(editor).event_version, draftReset].join(':');
  const pricingCanSubmit = !busy && !needsRefresh && (draft?.dirty ? draft.valid : !calculationBlockReason);
  const pricingApplyOnly = pendingFootprint || pendingForStage('business', { ...editorDirty, pricing: false }, session?.view.request) || !canCalculate;
  function confirmReplacement() {
    return !switchDraftBlocked || window.confirm('이 사업지에는 적용하지 않은 물량 또는 자금조달 조건 편집이 있습니다. 연결에 성공하면 이 편집을 버리고 새 검토를 열까요?');
  }
  function discardDraft() {
    editorDrafts.current = {};
    setDraftSources({});
    setDraft(null); setFootprintDraft(null); setScheduleDirty(false); setFinanceCostDirty(false); setPricingDirty(false);
    setDevelopmentDirty(false); setHousingPricesDirty(false);
    resetDraft(reset => reset + 1);
  }
  function applyMarketPrice(next: Session, previous: Session) {
    if (pair) void release(pair.baseline);
    publish(next, previous);
    setPair(null); setLastRun(null);
    setDecisionInherited(true);
    setMessage('선택한 가격 가정을 반영했습니다. 사업수지에서 재계산하세요.');
  }
  function captureReview() {
    if (!onCapture || !session || switchBlocked || storageUnavailable || captureLock.current) return;
    captureLock.current = true;
    try {
      const restoreA = baseline.current; const quantityBaseline = baselinePlan.current?.request ?? null; const live = currentLiveReview();
      if (live) transferred.current = onCapture(live,
        reviewState.saveInputs({ ...review, decisionBasis, case: caseName, entryMode, restoreA, quantityBaseline, initialCostReference: initialCostReference.current, editorDrafts: editorDrafts.current, automaticInputs, automaticSnapshot, automaticValues,
          restoreB: persistedRestoreRequest(session, carry.current), sourceSelection: session.source_selection, sourceSnapshot: session.view.snapshot_id }), entryMode);
    } catch { transferred.current = false; }
    if (!transferred.current) {
      captureLock.current = false;
      setMessageError(true); setMessage('제안 보관에 실패했습니다. 현재 검토를 유지하고 다시 시도하세요.');
    }
  }
  // 업무 홈의 '진행 중인 검토' 카드: 마지막으로 연 검토 단계와 산정 상태만 알린다.
  const [lastStage, setLastStage] = useState<ReviewStage>(() => entryMode === 'assumed' ? 'finance' : 'screening');
  useEffect(() => {
    if (page === 'screening' || page === 'spatial' || page === 'finance' || page === 'reverse' || page === 'decision') setLastStage(page);
  }, [page]);
  const captureRef = useRef(captureReview);
  captureRef.current = captureReview;
  const requestCapture = useCallback(() => captureRef.current(), []);
  const statusCalculation: ReviewStatus['calculation'] = !session ? '미산정' : session.view.calculation_status === 'recalculation_required' ? '재산정 필요'
    : session.view.calculation_status === 'partially_calculated' ? '부분 산정' : session.view.calculation_status === 'calculated' || currentResult ? '산정 완료' : '미산정';
  const statusCapture = !!onCapture && !!session && !switchBlocked && !storageUnavailable;
  const statusTime = session ? [session.session_id, session.event_version].join(':') : '';
  const [updatedAt, setUpdatedAt] = useState('');
  useEffect(() => {
    if (statusTime) setUpdatedAt(new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }));
  }, [statusTime, review.decision]);
  useEffect(() => {
    if (!onReviewStatus) return;
    onReviewStatus(session ? { label: reviewLabel, stage: lastStage, planVersion: typeof planVersion === 'number' ? planVersion : null, calculation: statusCalculation,
      decided: !!review.decision, saved: !!proposalId, updatedAt: updatedAt ? '오늘 ' + updatedAt : '이번 탭', capture: statusCapture ? requestCapture : undefined } : null);
  }, [onReviewStatus, !!session, reviewLabel, lastStage, planVersion, statusCalculation, review.decision, proposalId, updatedAt, statusCapture, requestCapture]);
  useEffect(() => () => onReviewStatus?.(null), [onReviewStatus]);
  const regionalMarket = projectMarketLocation(project);
  // 12/10 · 시나리오 분석 5가지를 카드로 펼치고 지금 계산할 수 있는지 함께 보인다.
  const anyResult = !!(currentResult || scopedResult);
  const riskCaps = riskCapabilities(displayedSession, { busy, needsRefresh, draftBlocked });
  const scenarioKinds: { key: typeof scenarioTab; label: string; description: string; ready: boolean; state: string }[] = [
    { key: 'comparison', label: '기준·대안 비교', description: '사업성 비교', ready: canCompare,
      state: canCompare ? '비교 가능' : anyResult ? '기준안 설정 필요' : '산정 필요' },
    { key: 'stress', label: '스트레스 테스트', description: '공사비 상승·분양 지연', ready: stressEnabled,
      state: stressEnabled ? '계산 가능' : '입력 필요' },
    { key: 'risk', label: '민감도 분석', description: '분양가·공사비 조합 분석', ready: riskCaps.state === 'ready',
      state: riskCaps.badge ?? '' },
    { key: 'reverse', label: '투자조건 역산', description: '목표 달성 조건', ready: !!currentResult,
      state: currentResult ? '계산 가능' : '산정 필요' },
    { key: 'redevelopment', label: '정비사업 검토', description: '조합원 분담금 및 사업 조건', ready: true, state: '바로 확인' },
  ];
  const evidenceEmpty = !!project && financeEvidenceEmpty(project, session);
  // 12/10 · 미산정 표의 이동 버튼: 공사비는 왼쪽 분석 조건 입력칸으로, 나머지는 상세 조건의 해당 영역으로 간다.
  function openFinanceInput(place: string) {
    const cash = place === '기간·수납·지급·금융비용 가정 수정';
    selectFinanceTab(cash ? 'cashflow' : 'summary');
    window.setTimeout(() => {
      const target = document.getElementById(cash ? 'finance-schedule-editor' : place === '공사비 산정 기준' ? compositionFormId : place === '일반분양 주택형별 가격' ? 'finance-housing-prices' : 'finance-cost-editor');
      const fold = target?.querySelector('details');
      if (fold) fold.open = true;
      target?.scrollIntoView({ block:'center', behavior:'smooth' });
      target?.querySelector<HTMLElement>('input:not([disabled]), select:not([disabled])')?.focus({ preventScroll:true });
    },0);
  }
  return <div className="cv-review-workspace" data-workspace-page={page} hidden={page === 'home' || page === 'proposals' || page === 'landing' || page === 'manage' || page === 'ax-review'}>
    {page !== 'atlas' && <div className={`intro${(financeActive || page === 'decision' || page === 'spatial') && session ? ' has-tools' : ''}`}><PageHeading title={heading[0]}>{heading[1]}</PageHeading>
      {(financeActive || page === 'decision') && session && <div className="cv-page-tools">
        <InvestmentExport key={`${exportKey}:${page}`} api={api} session={exportSession}
          scope={financeActive ? 'finance' : 'decision_brief'} comparison={exportComparison} policyDisclosure={disclosure} />
      </div>}
      {page === 'spatial' && session && <div className="cv-page-tools">
        <DevelopmentPlanEvidence project={project} session={session} siteName={reviewLabel}
          loading={busy && needsRefresh} open={evidenceOpen} onOpenChange={setEvidenceOpen}
          spatialEvidence={
            evidenceOpen && (spatialSelection || representativeParcel) ? (
              <div className="cv-spatial-evidence cv-plan-section" key={session.session_id}>
                <details className="cv-spatial-disclosure">
                  <summary>{spatialSelection ? `필지 분석 · ${spatialSelection.split(',').length}필지` : '필지 분석 · 지역 대표 필지'}</summary>
                  {representativeParcel && spatialSelection !== representativeParcel && (
                    <button type="button" className="peak-button" onClick={() => updateSpatialSelection(representativeParcel, true)}>
                      지역 대표 필지 선택
                    </button>
                  )}
                  {spatialSelection && (
                    <SpatialAnalysisPanel
                      key={spatialSelection}
                      selection={spatialSelection}
                      state={spatialSummary}
                    />
                  )}
                </details>
                {spatialSelection && (
                  <details className="cv-spatial-disclosure" key={spatialSelection}>
                    <summary>건축물 공공자료</summary>
                    <BuildingHubPanel selection={spatialSelection} />
                  </details>
                )}
              </div>
            ) : null
          }
        />
      </div>}
    </div>}
    {session && reviewStage && !financeActive && page !== 'spatial' && <section className="cv-review-context" aria-label="현재 검토 대상">
      {page === 'screening' ? <div className="cv-screening-context">
        <strong>{reviewLabel}</strong>
        <span>{project ? (project.status === 'catalog_only' ? '카탈로그 자료' : '부분 자료 확보') : session.view.mode === 'recorded' ? '사업지 기록 · 개발안 가정 별도' : '예시 자료 · 개발안 가정'}</span>
      </div> : page === 'decision' ? <div className="cv-decision-context">
        <strong>{reviewLabel}</strong>
        <span>개발안 {planVersion}판{project && typeof session.view.request.plan.total_units === 'number' ? ' · 총 ' + session.view.request.plan.total_units.toLocaleString('ko-KR') + '세대' : ''}</span>
        <span>{project ? (project.status === 'catalog_only' ? '카탈로그 자료' : '부분 자료') : session.view.mode === 'recorded' ? '사업지 기록 · 개발안 가정 별도' : '예시 자료 · 개발안 가정'}</span>
      </div> : <>
      <div><span>{entryMode === 'assumed' ? '사업지 미연결' : activeCandidate ? '현재 연결된 사업지' : '현재 검토 대상'}</span>
        <strong>{reviewLabel}</strong></div>
      <div><span>적용 개발안</span>
        <strong>{'현재 개발안 · 판본 ' + planVersion}</strong></div>
      <p>{project ? '연결된 사업지 기록과 직접 입력한 가정을 확인합니다.'
        : '사업지 자료의 수치와 검토용 개발안 가정은 별도로 확인할 수 있습니다.'}</p>
      </>}
    </section>}
    {(() => {
      // 12/10 · 사업수지 산정 상태 안내는 사업수지·자금 화면에서만 보인다.
      const financeStatus = financeStatusMessages.includes(message);
      const comparable = financeStatus && message.includes('비교') && !message.includes('미산정');
      const suppressRoutineMessage = !messageError && !!message && (
        (financeStatus && !financeActive)
        || (financeActive && message === '입력을 적용했습니다. 재계산하면 현재 사업수지에 반영됩니다.')
        || routineRestoreMessage === message
        || page === 'spatial'
        || (page === 'decision' && ((!!currentResult && message === '현재 자금조달 조건으로 산정했습니다.')
          || (!!scopedResult && message === '현재 가정에서 산출 가능한 항목을 표시했습니다.')))
      );
      const status = <p id="message" hidden={!message || suppressRoutineMessage} className={'peak-status' + (messageError ? ' peak-error' : '')}
        role={messageError ? 'alert' : 'status'} aria-atomic="true">{suppressRoutineMessage ? '' : message}</p>;
      return comparable && financeActive && !messageError ? <div className="pf-status-band">{status}
        <button type="button" className="secondary" onClick={() => { selectScenarioTab('comparison'); requestAnimationFrame(() => document.getElementById('scenario-comparison-heading')?.scrollIntoView({ block: 'start' })); }}>비교 보기</button></div> : status;
    })()}
    {constructionDisclosureOpener && session && financeActive && <ConstructionDisclosureDialog key={'contracts:' + editKey} search={api.retainedContracts} project={project} opener={constructionDisclosureOpener} onClose={() => setConstructionDisclosureOpener(null)} />}
    {pfEvidenceOpener && session && financeActive && <PfEvidenceDialog key={'pf:' + editKey} api={api} session={session}
      siteId={session.source_selection?.catalog_id ?? session.view.mapping.site_id}
      opener={pfEvidenceOpener} onClose={() => setPfEvidenceOpener(null)} />}
    {market && <MarketDialog api={api} opener={market.opener} entry={market.entry} location={market.location} currentProjectLocation={regionalMarket}
      candidateLabel={market.label ?? (entryMode === 'assumed' ? '가정 경제성 검토' : typeof selectedName === 'string' ? selectedName : undefined)}
      projectReference={market.reference ?? (!market.siteId ? marketReference(project?.key) : undefined)}
      projectOfficialId={market.officialId ?? (!market.siteId ? project?.official_project_id ?? undefined : undefined)}
      session={!market.siteId || (session?.view.mapping.site_id === market.siteId &&
        session.view.mapping.site_version === market.siteVersion && session.view.snapshot_id === market.snapshot) ? session : null}
      adoptionBlocked={busy || needsRefresh || developmentDirty || housingPricesDirty || (market.entry === 'Atlas Inspector' && (!!caseLabel || !!managementAtlasProjectId))} onClose={() => setMarket(null)}
      onAdopted={(next, previous) => {
        applyMarketPrice(next, previous);
        setMarket(null);
      }}
      onAdoptionError={() => { setNeedsRefresh(true); }} />}
    {storageUnavailable && <p className="peak-notice peak-error">탭 저장을 사용할 수 없습니다. 입력은 현재 화면에서만 유지됩니다.</p>}
    {page !== 'atlas' && (page !== 'spatial' || unverifiedRestoreItems(session?.view.restore_verification).length > 0) && (
      <RestoreVerificationNotice verification={session?.view.restore_verification} />
    )}
    {runHistoryNotice && <p className="peak-notice peak-error" role="status">{runHistoryNotice}</p>}
    {session?.view.request.plan.source_version.startsWith('assumed-plan@') && <p className="peak-notice">이전에 선택한 사업지의 합성 예시에서 시작한 가정입니다. 실제 사업지 관측값으로 확인된 입력이 아닙니다.</p>}
    {caseLabel && <details className="peak-inset"><summary>{caseLabel} · 독립 제안 검토</summary><p>이 제안의 입력·판단·메모를 별도 보관합니다. 공식 ID 참고값은 자동 연결되지 않습니다. 새 세션 복원 뒤 재계산 전 미산정.</p>{manualCase && <button disabled={busy || !!session || !!saved} onClick={startAssumed}>이 제안의 가정 Finance 시작</button>}</details>}
    {page !== 'atlas' && saved && !session && <section className="card"><h2>이 탭에 보관한 검토가 있습니다</h2><p>검토 입력과 판단·메모를 불러올 수 있습니다. 결과를 보려면 복원한 입력으로 재계산하세요.</p><button disabled={busy} onClick={() => void task(() => restore(saved),
        '저장한 검토를 복원하지 못했습니다. 입력은 이 탭에 남아 있습니다. 다시 시도하거나 후보 자료를 확인하세요.')}>이어서 검토하기</button></section>}
    {page !== 'atlas' && !session && (storedReview.state === 'version_mismatch' || (storedReview.state === 'corrupt' && !saved)) && <section className="card" role="status">
      {storedReview.state === 'version_mismatch' ? <><h2>보관한 검토의 저장 형식 판본이 다릅니다</h2>
        <p>이 탭의 보관 자료는 저장 형식 판본 {storedReview.version}입니다. 손상된 자료와는 다른 상태입니다.</p>
        <p>{storedReview.inputs ? '입력 형식이 맞아 위에서 복원할 수 있습니다. 복원하면 사업지·원천 판본과 저장 근거를 서버가 다시 확인합니다.'
          : '입력 형식이 이 화면과 달라 복원하지 않았습니다.'}</p></>
        : <><h2>보관한 검토를 읽을 수 없습니다</h2><p>이 탭의 보관 자료가 손상되었거나 필요한 항목이 빠져 복원할 수 없습니다.</p></>}
      <p>새 검토를 시작하면 이 탭의 보관 자료를 새 입력으로 덮어씁니다.</p></section>}
    <div className="atlas-route" hidden={page !== 'atlas'}>
      {caseLabel && !managementAtlasProjectId && <p className="cv-note-sand">현재 독립 제안 검토 중 · 후보 목록과 지도는 열람할 수 있지만 다른 사업지 연결은 <a href="#/home">업무 홈</a>에서 시작하세요.</p>}
      <CandidateSelection key={managementAtlasProjectId ?? 'atlas'} api={api} busy={busy} active={page === 'atlas'}
        onPickAxSite={managementAtlasProjectId ? undefined : onPickAxSite}
        onParcelSelection={updateSpatialSelection}
        selectionResetKey={parcelResetKey}
        onGeographicMarket={!managementAtlasProjectId ? (opener, location) =>
          setMarket({ entry: 'Atlas Inspector', opener, location }) : undefined}
        managementProjectId={managementAtlasProjectId}
        activeCandidate={activeCandidate} currentReview={session ? reviewLabel : undefined}
        sessionAlert={unverifiedRestoreItems(session?.view.restore_verification).length > 0}
        sessionControls={(saved && !session) || (session && (onCapture || (session.view.restore_verification?.items.length ?? 0) > 0)) ? <>
          {saved && !session && <><p>복원한 입력은 사업수지에서 다시 계산할 수 있습니다.</p>
            <button type="button" className="secondary" disabled={busy} onClick={() => void task(() => restore(saved),
              '저장한 검토를 복원하지 못했습니다. 입력은 이 탭에 남아 있습니다. 다시 시도하거나 후보 자료를 확인하세요.')}>이어서 검토하기</button></>}
          {session && <RestoreVerificationNotice verification={session.view.restore_verification} />}
          {session && onCapture && <div className="atlas-session-capture">
            <p className="cv-small">이 탭에 입력·판단·메모를 제안별로 보관합니다.</p>
            <button type="button" className="secondary" disabled={switchBlocked || storageUnavailable} onClick={() => captureReview()}>현재 검토 보관 (Pipeline)</button>
          </div>}
        </> : undefined}
        onResume={() => navigate('screening')}
        onOpenCandidate={independent && !session && !managementAtlasProjectId ? onOpenCandidate : undefined}
        switchBlocked={switchBlocked}
        connectLock={caseLabel && !managementAtlasProjectId ? '이 제안의 입력을 보존하려면 업무 홈에서 새 사업지 검토를 여세요.' : undefined}
        onMarket={(opener, siteId, siteVersion, snapshot, label) => setMarket({ entry: 'Atlas Inspector', opener, siteId, siteVersion, snapshot, label,
        })}
        onProjectMarket={(opener, source, location) => {
          const site = source.records?.[0];
          if (!site || !source.project_review) return;
          setMarket({ entry: 'Atlas Inspector', opener, location: location ?? projectMarketLocation(source.project_review),
            siteId: site.site_id, siteVersion: site.version,
            snapshot: source.snapshot_id, label: String(site.fields.site_name?.value ?? ''), reference: marketReference(source.project_review.key), officialId: source.project_review.official_project_id ?? undefined });
        }}
        onSource={(selection, source, original) => { if (caseLabel || managementAtlasProjectId || !confirmReplacement()) return; void task(async () => {
          if (!selection.catalog_id || selection.catalog_id !== source.project_review?.catalog_id) {
            throw new ApiError('binding_mismatch');
          }
          setMessage('사업지 기록과 검토 입력을 불러오는 중');
          if (independent && session && !session.source_selection) {
            const request = session.view.request;
            const fields: RebindField[] = [];
            const plan = request.plan as Record<string, any>;
            const budget = request.budget as Record<string, any>;
            const priceRows = request.scenario.price_rows as Array<{price_krw?: number | null}> | null;
            if (budget.base_evidence?.general_sale?.status === 'assumed' && priceRows?.length === 1 && priceRows[0].price_krw != null && window.confirm('현재 일반분양 단가 가정을 새 사업지로 가져올까요? 대상의 동일 주택형 가격이 미입력인 경우에만 가능합니다.')) fields.push('sale_price');
            if (plan.evidence_status === 'assumed' && plan.areas?.building_footprint_m2 != null && window.confirm('현재 건축면적 가정을 새 사업지로 가져올까요?')) fields.push('footprint');
            if (budget.base_evidence?.construction?.status === 'assumed' && request.scenario.construction_rate_krw_m2 != null && window.confirm('현재 공사비 단가 가정을 새 사업지로 가져올까요?')) fields.push('construction_rate');
            if (fields.length) {
              const intent = rebindIntent(session, selection.source_case, original, selection.site_id, selection.use_fallback, crypto.randomUUID(), fields, selection.catalog_id);
              if (!intent) throw new ApiError('binding_mismatch');
              await replace('gocheok_hold', () => api.rebind(intent));
              navigate('screening');
              return;
            }
          }
          await replace('gocheok_hold', () => selectSource(selection, source, original));
          navigate('screening');
          requestAnimationFrame(() => { screeningHeading.current?.focus(); });
        }, session ? '새 사업지를 연결하지 못했습니다. 기존 검토 대상과 입력을 유지했습니다. 다시 시도하세요.'
          : '사업지를 연결하지 못했습니다. 후보 상세에서 다시 시도하세요.'); }} />
    </div>
    <div className="peak-stack" hidden={page !== 'screening'}>
      <h2 ref={screeningHeading} tabIndex={-1} className="peak-sr-only">선택 사업지 · Screening</h2>
      {session && <div className="cv-screen-tabs-row"><div role="tablist" aria-label="확인 항목 점검 보기" className="cv-screen-tabs" onKeyDown={event => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        const next = event.key === 'Home' ? 'status' : event.key === 'End' ? 'market'
          : screeningTab === 'status' ? 'market' : 'status';
        setScreeningTab(next);
        document.getElementById('screening-tab-' + next)?.focus();
      }}>
        <button type="button" role="tab" id="screening-tab-status" aria-selected={screeningTab === 'status'} aria-controls="screening-panel"
          tabIndex={screeningTab === 'status' ? 0 : -1} onClick={() => setScreeningTab('status')}>자료 상태</button>
        <button type="button" role="tab" id="screening-tab-market" data-testid="market-open-screening" aria-selected={screeningTab === 'market'} aria-controls="screening-panel"
          tabIndex={screeningTab === 'market' ? 0 : -1} onClick={() => setScreeningTab('market')}>시장 근거</button>
      </div></div>}
      <div id="screening-panel" role={session ? 'tabpanel' : undefined} aria-labelledby={session ? (screeningTab === 'market' ? 'screening-tab-market' : 'screening-tab-status') : undefined}>
        {/* 12/07 · 검토 대상이 없을 때는 위 안내 카드(빈 상태·이어서 검토하기)만 보이고 빨간 오류 문구는 띄우지 않는다. */}
        {session && screeningTab === 'status' && <CandidateSummary
          key={session ? `${session.session_id}:${session.view.snapshot_id}:${session.view.mapping.site_id}:${session.view.mapping.site_version}` : 'none'}
          session={session} />}
        {session && screeningTab === 'market' && page === 'screening' && <MarketDialog inline api={api} opener={document.body} entry="Screening"
          candidateLabel={entryMode === 'assumed' ? '가정 경제성 검토' : typeof selectedName === 'string' ? selectedName : undefined}
          projectReference={marketReference(project?.key)} projectOfficialId={project?.official_project_id ?? undefined}
          location={regionalMarket} currentProjectLocation={regionalMarket}
          session={session} adoptionBlocked={busy || needsRefresh || developmentDirty || housingPricesDirty}
          onClose={() => { setScreeningTab('status'); requestAnimationFrame(() => document.getElementById('screening-tab-status')?.focus()); }}
          onAdopted={(next, previous) => {
            applyMarketPrice(next, previous);
            setScreeningTab('status');
          }}
          onAdoptionError={() => { setNeedsRefresh(true); }} />}
      </div>
    </div>
    {!session && !saved && page !== 'atlas' && !financeActive && <EmptyReview busy={busy} onStart={startAssumed} />}
    <div className="cv-spatial-workspace" hidden={page !== 'spatial'}>
      {session && (
        <SpatialStudio
          key={editorKey('development')}
          savedDraft={editorDrafts.current.development?.data}
          onDraftState={(data, dirty) => recordEditorDraft('development', data, dirty)}
          session={sourceFor('development')}
          liveSession={session}
          baseline={baselinePlan.current}
          locked={busy || needsRefresh}
          applying={busy}
          financeDraftDirty={!!draft?.dirty || housingPricesDirty || financeCostDirty || scheduleDirty || pricingDirty}
          selectedParcelArea={referenceOnly ? undefined : spatialSummary.area}
          onDirtyChange={setDevelopmentDirty}
          onAutomaticValue={recordAutomatic}
          onApplyRequest={request => applyEditorRequest('development', request)}
          onUndo={() => void task(() => mutate(session, { operation: 'undo' }))}
          onOpenEvidence={() => setEvidenceOpen(true)}
          onNavigateFinance={() => navigate('finance')}
          recovery={
            needsRefresh && (
              <button
                type="button"
                className="peak-button"
                disabled={busy}
                onClick={() => void task(() => refresh(session, true), '현재 검토를 다시 불러오지 못했습니다. 다시 시도하세요.')}
              >
                현재 검토 다시 불러오기
              </button>
            )
          }

        />
      )}
    </div>

    <div className={`pf-workspace${activeFinanceTab==="scenario"&&activeScenarioTab==="comparison"?" pf-comparison-layout":""}`} hidden={!financeActive}>
      {session && <div className="pf-action-row" role="region" aria-label="현재 검토 대상"><div className="pf-target-label"><div className="pf-target-menu" ref={targetMenuRef} style={{position:'relative', minWidth:0}}>
        <small>검토 대상</small>
        <button ref={targetTriggerRef} type="button" className="pf-target-trigger" aria-label={reviewLabel + ' / 개발안 v' + planVersion + ' · 검토 대상 변경'} aria-expanded={targetMenuOpen && !targetSwitchBlocked} aria-controls={targetMenuId} disabled={targetSwitchBlocked} onClick={()=>setTargetMenuOpen(v=>!v)}>
          <strong>{reviewLabel}</strong><span className="pf-target-version" style={{fontSize:11,color:'#77716a',background:'#f1efeb',padding:'3px 6px',borderRadius:4,whiteSpace:'nowrap'}}>개발안 v{planVersion}</span>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true" style={{flexShrink:0,transform:targetMenuOpen && !targetSwitchBlocked ? 'rotate(180deg)' : undefined}}><path d="m6 9 6 6 6-6"/></svg>
        </button>
        <div id={targetMenuId} className="pf-target-options" hidden={!targetMenuOpen || targetSwitchBlocked}><button type="button" className="pf-target-option" disabled={targetSwitchBlocked} onClick={()=>{setTargetMenuOpen(false); if (entryMode==='candidate' && !independent) { navigate('atlas'); } else { if (!confirmReplacement()) return; discardDraft(); onOpenCandidate?.(); }}}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M20 10c0 6-8 11-8 11S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg><span className="pf-target-option-copy"><span>사업지 변경</span><small>후보 탐색에서 선택</small></span><span aria-hidden="true" className="pf-target-arrow" style={{marginLeft:'auto',color:'#77716a'}}>↗</span></button><button type="button" className="pf-target-option" disabled={targetSwitchBlocked || (entryMode==='assumed' && caseName==='manual')} onClick={()=>{setTargetMenuOpen(false); if(independent) startAssumed(); else { if (!confirmReplacement()) return; discardDraft(); onOpenIndependent?.(); }}}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/></svg><span className="pf-target-option-copy"><span>직접 조건 입력</span><small>사업지 지정 없이 검토</small></span><span aria-hidden="true" className="pf-target-arrow" style={{marginLeft:'auto',color:'#77716a'}}>→</span></button></div>
      </div><span className={'pf-calc-state' + (financeCalculationLabel === '산정 가능' ? ' pf-calc-ready' : '')}>{financeCalculationLabel}</span>{activeFinanceTab === 'summary' && financeCalculationLabel === '산정 가능' && <small className="pf-ready-description">현재 조건으로 산정을 시작할 수 있습니다.</small>}</div><div>{activeFinanceTab === "cashflow" && <button type="button" className="pf-primary" disabled={!!calculationBlockReason || !!draft?.dirty} onClick={() => void task(() => calculate(session))}>자금수지 산정</button>}{inlineConditions && <button type="submit" className="pf-primary" form={compositionFormId} data-recalculate disabled={!pricingCanSubmit} title={!pricingCanSubmit ? calculationBlockReason || undefined : undefined}>{busy ? "산정 중" : draft?.dirty && pricingApplyOnly ? "조건 적용" : lastRun || currentResult || scopedResult ? "재산정" : "사업수지 산정"}</button>}</div></div>}
      <div className="pf-tabs-row">
        <nav className="pf-tabs" aria-label="사업수지 분석 영역">{([['summary','사업성 분석'],['cashflow','자금수지'],['scenario','시나리오 분석']] as const).map(([key,label]) => <button type="button" key={key} aria-pressed={activeFinanceTab === key} onClick={() => selectFinanceTab(key)}>{label}</button>)}</nav>
        {session && <div className="pf-tab-links">
          <button type="button" className="cv-link-button" data-testid="market-open-finance" onClick={event =>
            setMarket({ entry: 'Finance', opener: event.currentTarget, location: spatialSelection ? { pnus: spatialSelection.split(','), label: '선택 필지 주변 시장' } : regionalMarket })}>시장 근거</button>
          <button type="button" className="cv-link-button" aria-haspopup="dialog" onClick={event => setConstructionDisclosureOpener(event.currentTarget)}>도급 공시 조회</button>
          <button type="button" className="cv-link-button" aria-haspopup="dialog" onClick={event => setPfEvidenceOpener(event.currentTarget)}>PF 공시 근거</button>
          {(currentResult || scopedResult) && !draftBlocked && <button type="button" className="cv-link-button" disabled={busy || needsRefresh || !canEstablishBaseline}
            title={!canEstablishBaseline ? '비교 가능한 산정 지표가 하나 이상 필요합니다.' : undefined}
            onClick={establishComparisonBaseline}>현재 조건을 기준안으로 설정</button>}
        </div>}
      </div>
      {activeFinanceTab === 'scenario' && <div className="pf-scenario-select"><div className="pf-scenario-cards" role="group" aria-label="분석 유형">{scenarioKinds.map(kind => <button key={kind.key} type="button" aria-pressed={activeScenarioTab === kind.key}
        onClick={() => selectScenarioTab(kind.key)}><strong>{kind.label}</strong><span>{kind.description}</span>{!kind.ready && kind.state && <span className={`cv-badge ${kind.state === '부분 분석 가능' ? 'cv-b-stone' : 'cv-b-sand'}`}>{kind.state}</span>}</button>)}</div></div>}
      <div className="pf-summary-controls">
      {!session && <p className="pf-entry-note">검토할 사업지를 선택하세요. 확인된 사업지 조건으로 기준안과 대안을 시작합니다.</p>}
      <div className="cv-finance-toolbar">
        {!session && <div className="pf-entry-actions" role="group" aria-label="검토 시작 방식">
          <div><strong>사업지 선택</strong><small>사업지 자료와 개발계획 연동</small><button type="button" className="pf-entry-primary" disabled={switchBlocked} onClick={onOpenCandidate}>사업지 기반 분석</button></div><div className="pf-independent-area"><small>사업지 연결 없이 검토</small><button type="button" disabled={switchBlocked} onClick={independent ? startAssumed : onOpenIndependent}>직접 조건 입력</button></div>
        </div>}

      </div>
      {activeFinanceTab !== 'scenario' && session && (currentResult || scopedResult) && !baseline.current && !canEstablishBaseline && !busy && (
        <p className="pf-entry-note">비교 가능한 산정 지표가 없습니다. 분석 조건에서 공사비 또는 분양 수입을 확인하세요.</p>
      )}
      {!session && !saved && <div className="pf-entry-empty"><strong>아직 산정된 사업수지가 없습니다.</strong><span>사업지를 연결하거나 직접 조건을 입력한 뒤 산정하세요. 확인되지 않은 조건은 임의로 채우지 않습니다.</span></div>}
      {session && !currentResult && !scopedResult && !busy && entryMode==='assumed' && caseName==='manual' && <p className="pf-entry-note">공사비와 분양가격을 확인한 뒤 산정하세요. 월별 일정은 자금수지에서 설정합니다.</p>}
      
      {session && project && !evidenceEmpty && <GatedFinanceEvidence project={project} session={session} />}
      </div>
      <div className={activeFinanceTab === 'summary' || activeFinanceTab === 'cashflow' ? 'pf-analysis-grid' : 'pf-result-area'} hidden={activeFinanceTab==="scenario" && activeScenarioTab !== "stress"}>
      {session && <section hidden={!inlineConditions} aria-labelledby="finance-inputs" className="cv-stack cv-finance-inputs">
        <div className="cv-head-row"><h2 id="finance-inputs" tabIndex={-1} className="cv-h2">분석 조건</h2>
          {switchDraftBlocked && <button type="button" className="cv-link-button" disabled={busy} onClick={discardDraft}>변경 취소</button>}
          </div>
        {activeFinanceTab !== "scenario" && <div className="pf-development-conditions">
          <div className="pf-development-heading"><strong>개발 조건</strong><small>개발안 v{planVersion}</small></div>
          <dl><div><dt>{displayedTotalGfa == null && displayedFootprint != null ? '건축면적' : '총연면적'}</dt><dd>{displayedTotalGfa == null && displayedFootprint == null ? '미확인' : Number(displayedTotalGfa ?? displayedFootprint).toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + '㎡'}</dd></div>
          <div><dt>일반분양 물량</dt><dd>{typeof appliedUnits === 'number' || typeof appliedUnits === 'string' ? Number(appliedUnits).toLocaleString('ko-KR') + '세대' : '미확인'}</dd></div></dl>
        </div>}
        {benchmark?.cost && <ConstructionCostReference benchmark={benchmark} />}
        {profitInputStatus(displayedSession, '공사비 산정 기준') && <div className="pf-input-status-row"><span>공사비 조건</span><small>{profitInputStatus(displayedSession, '공사비 산정 기준')}</small></div>}
        <ConstructionPricing savedDraft={editorDrafts.current.pricing?.data} onDraftState={(data, dirty) => recordEditorDraft('pricing', data, dirty)} key={'pricing:' + editorKey('pricing')} request={sourceFor('pricing').view.request} currentRequest={session.view.request} project={project}
          disabled={busy || needsRefresh}
          onOpenDevelopment={() => {  navigate('spatial'); }}
          onAdoptReference={request => void applyEditorRequest('pricing', request, false, true).catch(() => {})}
          onEdit={request => void applyEditorRequest('pricing', request).catch(() => {})}
          inline={{
            formId: compositionFormId,
            baseline: baseline.current ?? initialCostReference.current ?? baselinePlan.current?.request ?? null,
            blocked: !pricingCanSubmit,
            onDraftChange: setDraft,
            legacyComposition: !project && !!planFootprint(sourceFor('pricing').view.request) && !!compositionInputs(sourceFor('pricing').view.request),
            onCalculate: (request, changed) => { if (changed) void applyEditorRequest('pricing', request, !pricingApplyOnly).catch(() => {}); else void task(() => calculate(session)); },
            onApplyBenchmark: benchmark?.cost.classification === 'supported_benchmark' && benchmark.cost.unit_rate_p50_krw_m2 != null ? () => void task(async () => {
              const reply = await api.applyConstructionCostBenchmark(session, 'p50');
              rememberInitialCost(reply);
              publish(reply, session);
              setMessage('공사비 참고 단가를 적용했습니다. 산정하면 반영됩니다.');
            }) : undefined,
          }} />
        <div id="finance-housing-prices" className="pf-inline-housing" hidden={activeFinanceTab !== 'summary'}>{profitInputStatus(displayedSession, '일반분양 주택형별 가격') && <div className="pf-input-status-row"><small>{profitInputStatus(displayedSession, '일반분양 주택형별 가격')}</small></div>}<HousingPrices savedDraft={editorDrafts.current.housing?.data} onDraftState={(data, dirty) => recordEditorDraft('housing', data, dirty)} key={'housing-prices:' + editorKey('housing')} request={sourceFor('housing').view.request} locked={busy || needsRefresh} onDirty={setHousingPricesDirty} onOpenDevelopment={() => navigate('spatial')} onApply={request => applyEditorRequest('housing', request)} onRefreshBenchmarks={async () => { await task(async () => { const reply = await api.refreshSalePriceBenchmarks(session); publish(reply, session); setMessage('미입력·갱신 대상 일반분양 가격에 시장 기준가를 반영했습니다. 직접 입력·공식 분양가는 유지됩니다.'); }); }} onAdoptBenchmarkReference={async (rowId, reference) => { await task(async () => { const reply = await api.adoptSalePriceBenchmark(session, rowId, reference); publish(reply, session); setMessage('선택한 확장 시장 참고 분양가를 시장 기반 가정으로 채택했습니다. 재산정하면 사업수지에 반영됩니다.'); }); }} /></div>
        <div hidden={activeFinanceTab !== 'summary'}>{profitInputStatus(displayedSession, '금융비용') && <div className="pf-input-status-row"><small>{profitInputStatus(displayedSession, '금융비용')}</small></div>}<FinanceScheduleEditor savedDraft={editorDrafts.current.financeCost?.data} onDraftState={(data, dirty) => recordEditorDraft('financeCost', data, dirty)} key={'finance-cost:' + editorKey('financeCost')} draftKey={editorKey('financeCost')} view="profit" session={sourceFor('financeCost')} busy={busy || needsRefresh} onDirtyChange={setFinanceCostDirty} onOpenCashflow={() => selectFinanceTab('cashflow')} onEdit={request => applyEditorRequest('financeCost', request)} /></div>
        {calculationBlockReason && !busy && !needsRefresh && <div className="pf-inline-confirm" role="status" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}><strong>{calculationBlockReason}</strong> {developmentDirty ? <button type="button" className="cv-link-button" style={{ border: 0, background: 'transparent', whiteSpace: 'nowrap' }} onClick={()=>navigate("spatial")}>개발안 확인 <span aria-hidden="true">→</span></button> : housingPricesDirty || scheduleDirty || pricingDirty || financeCostDirty ? <button type="button" className="pf-inline-action" onClick={()=>openFinanceInput(scheduleDirty ? '기간·수납·지급·금융비용 가정 수정' : housingPricesDirty ? '일반분양 주택형별 가격' : pricingDirty ? '공사비 산정 기준' : '금융비용')}>입력 확인 →</button> : !canCalculate ? <button type="button" className="cv-link-button" onClick={()=>navigate("screening")}>자료 확인 →</button> : null}</div>}
        {needsRefresh && !busy && <p className="peak-notice peak-error">입력이나 계산 상태를 확인하지 못했습니다. 아래 ‘현재 세션 다시 조회’를 누른 뒤 재계산하세요.</p>}
        {needsRefresh && <button type="button" disabled={busy} onClick={() => void task(() => refresh(session),
          '현재 검토 입력을 다시 불러오지 못했습니다. 다시 시도하세요.')}>현재 검토 다시 불러오기</button>}
      </section>}
      {session && <section hidden={activeFinanceTab !== 'cashflow'} className="cv-stack cv-finance-inputs pf-cashflow-editor"><div className="cv-head-row"><h2 className="cv-h2">자금수지 조건</h2>{switchDraftBlocked && <button type="button" className="pf-inline-action" disabled={busy} onClick={discardDraft}>변경 취소</button>}</div><FinanceScheduleEditor savedDraft={editorDrafts.current.schedule?.data} onDraftState={(data, dirty) => recordEditorDraft('schedule', data, dirty)} key={'schedule:' + editorKey('schedule')} draftKey={editorKey('schedule')} view="cashflow" session={sourceFor('schedule')} project={project} benchmark={benchmark} busy={busy || needsRefresh} onDirtyChange={setScheduleDirty} onOpenProfitFinanceCost={() => openFinanceInput('금융비용')} selectedMonth={cashflowSelectedMonth} onSelectMonth={setCashflowSelectedMonth} onDraftPreview={setCashflowDraftPreview} onEdit={request => void applyEditorRequest('schedule', request).catch(() => {})} /><button type="button" className="pf-inline-action" disabled={busy || needsRefresh || !!draftBlocked} onClick={() => void task(() => mutate(session, { operation:'undo' }))}>↶ 직전 가정 복원</button></section>}
      {session && <div hidden={activeFinanceTab==="scenario" && activeScenarioTab==="comparison"}><Finance onOpenBaseline={() => selectFinanceTab('summary')} calculationBlockReason={calculationBlockReason} calculationLabel={financeCalculationLabel} historicalSession={historicalFinance} onScheduleEdit={() => openFinanceInput('기간·수납·지급·금융비용 가정 수정')} baselineSession={comparison?.state === "comparable" && comparison.periods.length > 0 && Object.values(comparison.metrics).every(metric => !metric?.reason || metric.reason === "missing_or_invalid_numeric_value") ? pair?.baseline ?? null : null} mode={activeFinanceTab === 'summary' ? 'summary' : activeFinanceTab === 'cashflow' ? 'cashflow' : activeScenarioTab === 'stress' ? 'stress' : 'hidden'} onStressView={() => selectScenarioTab('stress')} onComparisonView={() => selectScenarioTab('comparison')} onOpenInput={openFinanceInput} onPfScheduleRisk={api.pfScheduleRisk} session={displayedSession} stress={stress.value} onStress={stress.execute} onStressCheck={stress.check} stressCanCheck={stress.canCheck} stressEnabled={stressEnabled} baselineRunId={stress.baselineRunId} selectedMonth={cashflowSelectedMonth} onSelectMonth={setCashflowSelectedMonth} scheduleDraftPreview={cashflowDraftPreview} scheduleDirty={scheduleDirty} /></div>}
      </div>
      {analysisSession && activeFinanceTab === 'summary' && <button type="button" onClick={() => openPolicy('finance')}>기업 심사 기준 열기</button>}
      {session && activeFinanceTab === 'scenario' && activeScenarioTab === 'redevelopment' && <Redevelopment session={displayedSession} pendingInput={d11InputPending} api={api} onOpenCalculation={() => selectFinanceTab("summary")} />}
      {session && activeFinanceTab === 'scenario' && activeScenarioTab === 'risk' && <section aria-labelledby="risk-heading" className="risk-workspace"><RiskWorkspace key={session.session_id} api={api} session={busy || needsRefresh ? null : displayedSession} draftBlocked={draftBlocked} needsRefresh={needsRefresh} busy={busy} onOpenInput={openFinanceInput} onOpenBaseline={() => selectFinanceTab('summary')} /></section>}
      <div className="pf-scenario-content" hidden={activeFinanceTab !== 'scenario' || activeScenarioTab !== 'comparison'}>
      <ScenarioComparison
        comparison={comparison}
        baseline={pair?.baseline ?? null}
        baselineRequest={baseline.current}
        baselineOptions={baselineOptions}
        selectedBaselineKey={selectedBaselineKey}
        onSelectBaseline={selectBaselineOption}
        alternative={displayedSession}
        lastRun={lastRun}
        reviewLabel={reviewLabel}
        calculating={calculating}
        baselineConfigured={!!baseline.current}
        draftBlocked={draftBlocked}
        ready={canCompare}
        onEstablishBaseline={canEstablishBaseline ? establishComparisonBaseline : undefined}
        onInputs={() => selectFinanceTab('summary')}
        onOpenCashflow={() => selectFinanceTab('cashflow')}
        onOpenSpatial={() => navigate('spatial')}
        onOpenDecision={() => navigate('decision')}
        onCompare={() => { if (session) void task(async () => { await compareFromWorkspace(session); }); }}
      />
    </div>
    </div>
    <div className="peak-stack" hidden={!financeActive || activeScenarioTab !== 'reverse' || activeFinanceTab !== 'scenario'}>
      {(reverseVisited.current && displayedSession && !busy && !needsRefresh && !draftBlocked ?
            <ReverseUnderwriting key={`${displayedSession.session_id}:${displayedSession.event_version}:${currentPolicyTarget?.nonce ?? ''}`}
              api={api} session={displayedSession} initialTarget={currentPolicyTarget} onAlternative={(origin, create) => task(async () => {
                if (origin.session_id !== session?.session_id || origin.event_version !== session.event_version ||
                    !(reviewState.currentResult(origin) ?? reviewState.currentScopedResult(origin))) throw new ApiError('binding_mismatch');
                const newSession = await create();
                const alternative = { ...newSession, source_selection: origin.source_selection };
                if (alternative.session_id === origin.session_id ||
                    alternative.session_id === pair?.baseline.session_id) throw new ApiError('binding_mismatch');
                retainAlternative(pendingReverse.current, origin, alternative);
                let reply: Comparison;
                try {
                  reply = await api.compare(origin, alternative);
                  if (reply.comparison.state !== 'comparable') throw new ApiError('binding_mismatch');
                } catch (error) {
                  // The server retains this idempotent application for retry.
                  throw error;
                }
                transferAlternative(pendingReverse.current, origin, alternative);
                if (pair && pair.baseline.session_id !== origin.session_id) await release(pair.baseline);
                baseline.current = origin.view.request;
                savedBaselineRef.current = structuredClone(origin.view.request);
                initialCostReference.current = undefined;
                baselinePlan.current = capturePlan(origin, origin.view.request);
                setPair({ reply, baseline: origin });
                publish(alternative, origin);
                setDecisionInherited(true);
                setFinanceMode('finance');
                setFinanceTab('scenario'); setScenarioTab('comparison');
                navigate('finance');
                setMessage('역산 결과를 수정안으로 만들었습니다. 비교 화면에서 확인하세요.');
              })} /> : <p>{draftBlocked
                ? '적용되지 않은 입력 변경이 있습니다. 입력을 적용하고 재산정한 뒤 투자조건 역산을 실행할 수 있습니다.'
                : needsRefresh
                  ? '세션 상태를 다시 불러온 뒤 재산정하세요.'
                  : '목표 충족 조건을 찾으려면 먼저 상단에서 기준안의 사업수지를 산정(또는 재산정)해 주세요.'}</p>)}
    </div>
    <div hidden={page !== 'decision'}>
      <DecisionBrief contextProvided={!!session} policySlot={<CorporatePolicy key={draftStorageKey ?? 'default'} api={api} session={analysisSession} storageKey={draftStorageKey ?? 'default'}
        onDisclosure={policy => setPolicyDisclosure(policy && exportSession ? { sessionId: exportSession.session_id, event: exportSession.event_version, policy } : null)}
        onReturn={showPolicy && policyOrigin.current !== 'decision' ? () => { setShowPolicy(false); if (policyOrigin.current === 'risk') { setFinanceMode('risk'); setFinanceTab('scenario'); setScenarioTab('risk'); } navigate(policyOrigin.current === 'risk' ? 'finance' : policyOrigin.current); } : undefined}
        onReverse={target => { if (!analysisSession) return; setPolicyTarget({ ...target, sessionId: analysisSession.session_id,
          event: analysisSession.event_version, nonce: crypto.randomUUID() }); setShowPolicy(false); navigate('reverse'); }} />}
        stress={stress.value} proposalId={proposalId} onCaptureProposal={onCapture && !switchBlocked && !storageUnavailable ? () => captureReview() : undefined} onRegistered={reloadManagement} key={reviewKey} restoredRequest={saved?.restoreB} session={displayedSession} baseline={pair?.baseline ?? null}
        comparison={comparison} review={review}
        storageUnavailable={storageUnavailable} onRetrySave={persistReview}
        historicalDecision={historicalDecision} evidencePending={needsRefresh}
        onReconfirm={!busy && !needsRefresh && session ? () => {
          setDecisionBasis(session.view.request);
          setDecisionInherited(false);
          setReview(previous => ({ ...previous, judgmentEvidence: judgmentEvidence(session) }));
        } : undefined}
        onChange={(next, reason) => {
          if (next.decision !== review.decision ||
              (reason === 'undo' && next.judgmentEvidence !== review.judgmentEvidence)) {
            setDecisionBasis(reason === 'undo' ? null : session?.view.request ?? null);
            setDecisionInherited(reason === 'undo');
          }
          setReview(next);
        }}
        busy={busy} editable={!!(session || saved)} />
    </div>
    {session && onCapture && page !== 'atlas' && page !== 'finance' && page !== 'reverse' && <div className={page === 'screening' ? 'cv-screening-footer' : 'cv-review-capture-slot'}>
      {onCapture && <details className="peak-inset cv-review-capture">
        <summary>현재 검토 보관</summary>
        <p>이 탭에 입력·판단·메모를 제안별로 보관합니다. 산출 이력에는 계산 상태와 입력 판본을 남깁니다.</p>
        <button disabled={switchBlocked || storageUnavailable} onClick={() => captureReview()}>이 검토를 Pipeline에 보관</button>
      </details>}
    </div>}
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
if (canOpen) createRoot(root).render(<WorkspaceShell><PipelineWorkspace Review={App} /><AxReviewWorkspace /><ProjectManagement /></WorkspaceShell>);
