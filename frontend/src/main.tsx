import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiError, createApiClient } from './api';
import { CandidateSelection, CandidateSummary } from './candidate';
import type { Source } from './candidate';
import { Composition } from './composition';
import { Finance } from './finance';
import { ScenarioComparison } from './comparison';
import { reviewState } from './browser-state';
import { DecisionBrief, LEGACY_REVIEW_KEY, readReview, saveReview } from './decision-brief';
import type { ReviewNote } from './decision-brief';
import { selectable, selectionSchema } from './contracts';
import type { Command, Comparison, ReviewRequest, Session, SourceSelection } from './contracts';
import { hideResult } from './state';
import '../../services/review_ui/style.css';

const api = createApiClient();
const blankNote: ReviewNote = { decision: '', note: '' };
const candidateCutover = location.pathname === '/candidate/';

if (candidateCutover) {
  window.addEventListener('pageshow', event => {
    if (event.persisted) location.reload();
  });
}

function sameInputContext(saved: ReviewRequest, current: ReviewRequest) {
  return saved.contract_version === current.contract_version && saved.model_version === current.model_version &&
    saved.plan.site_id === current.plan.site_id && saved.plan.plan_id === current.plan.plan_id &&
    saved.plan.source_version === current.plan.source_version && saved.scenario.site_id === current.scenario.site_id &&
    saved.scenario.plan_id === current.scenario.plan_id && saved.scenario.scenario_id === current.scenario.scenario_id &&
    saved.scenario.plan_version === saved.plan.version;
}

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [saved, setSaved] = useState(() => candidateCutover ? null : readReview());
  const [caseName, setCaseName] = useState(saved?.case ?? 'synthetic');
  const [review, setReview] = useState<ReviewNote>(saved ? { decision: saved.decision, note: saved.note } : blankNote);
  const [message, setMessage] = useState(saved
    ? '동일 탭 입력·판단·메모 복원 · 세션 재구성 후 재계산하세요.'
    : '검토할 후보를 선택하세요.');
  const [storageUnavailable, setStorageUnavailable] = useState(false);
  const [reviewKey, setReviewKey] = useState(0);
  const [pair, setPair] = useState<{ reply: Comparison; baseline: Session } | null>(null);
  const baseline = useRef<ReviewRequest | null>(null);
  const screeningTemplate = useRef<Session['view'] | null>(null);
  const lock = useRef(false);

  useEffect(() => {
    if (candidateCutover || (!session && !saved)) return;
    const restoreA = baseline.current ?? saved?.restoreA;
    const restoreB = session?.view.request ?? saved?.restoreB;
    if (!restoreA || !restoreB) return;
    try {
      saveReview({
        ...review, case: caseName, restoreA, restoreB,
        sourceSelection: session?.source_selection ? selectionSchema.parse(session.source_selection)
          : saved?.sourceSelection,
      }, session?.view.snapshot_id ?? saved?.sourceSnapshot);
      setStorageUnavailable(false);
    } catch {
      setStorageUnavailable(true);
    }
  }, [caseName, review, saved, session]);

  async function task(work: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      if (pair) {
        setPair(null);
        void release(pair.baseline);
      }
      await work();
    } catch (error) {
      const code = error instanceof ApiError ? error.message : 'invalid_review';
      setMessage(`작업 실패 · ${code}`);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function release(old: Session) {
    try { await api.delete(old); } catch { /* Server storage is bounded. */ }
  }

  async function continueInLegacy(selected: Session) {
    const { request, snapshot_id: sourceSnapshot } = selected.view;
    const sourceSelection = selected.source_selection ? selectionSchema.parse(selected.source_selection) : null;
    sessionStorage.setItem(LEGACY_REVIEW_KEY, reviewState.saveInputs({
      ...blankNote, case: caseName, restoreA: request, restoreB: request, sourceSelection, sourceSnapshot,
    }));
    await release(selected);
    location.replace('/legacy/');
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

  async function replace(example: typeof caseName, load: () => Promise<Session>) {
    const next = await load();
    screeningTemplate.current = next.view;
    baseline.current = next.view.request;
    setCaseName(example);
    setSaved(null);
    setReview(blankNote);
    setReviewKey(key => key + 1);
    setSession(next);
    setNeedsRefresh(false);
    setMessage('후보 선택 완료 · 원천과 가정을 확인하세요.');
    if (session) await release(session);
  }

  async function restore(inputs: NonNullable<typeof saved>) {
    const next = await createBoundSession(inputs.case, inputs.sourceSelection);
    try {
      if ((inputs.sourceSnapshot && inputs.sourceSnapshot !== next.view.snapshot_id) ||
          !sameInputContext(inputs.restoreA, next.view.request) ||
          !sameInputContext(inputs.restoreB, next.view.request)) {
        throw new ApiError('binding_mismatch', undefined, 'saved_context_changed');
      }
      const reply = await api.command(next, { operation: 'edit', request: inputs.restoreB });
      screeningTemplate.current = next.view;
      baseline.current = inputs.restoreA;
      publish(hideResult(reply), next);
      setSaved(null);
      setMessage('입력·메모 복원 완료 · 현재 입력으로 다시 계산하세요.');
    } catch (error) {
      await release(next);
      throw error;
    }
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
    const base = await createBoundSession(caseName, selection);
    try {
      if (base.view.snapshot_id !== alternative.view.snapshot_id ||
          base.view.mapping.site_id !== alternative.view.mapping.site_id ||
          base.view.mapping.site_version !== alternative.view.mapping.site_version ||
          !sameInputContext(request, base.view.request)) {
        throw new ApiError('binding_mismatch');
      }
      const edited = await api.command(base, { operation: 'edit', request });
      const current = await calculateRun(edited, base.view);
      const reply = await api.compare(current, alternative);
      setPair({ reply, baseline: current });
      setMessage('현재 A/B 비교 상태를 확인하세요.');
    } catch (error) {
      await release(base);
      throw error;
    }
  }

  function publish(reply: Session, previous: Session) {
    setSession({ ...reply, source_selection: previous.source_selection });
    setNeedsRefresh(false);
  }

  async function mutate(base: Session, command: Command) {
    setSession(hideResult(base));
    setNeedsRefresh(true);
    const reply = await api.command(base, command);
    publish(reply, base);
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
    const reply = await calculateRun(base, screeningTemplate.current, attached => {
      setSession({ ...hideResult(attached), source_selection: base.source_selection });
    });
    publish(reply, base);
    setMessage('현재 계산 상태를 확인하세요.');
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

  const comparison = reviewState.currentComparison(pair?.reply ?? null, pair?.baseline ?? null, session);

  return <>
    <header><span className="brand">UR / WORKSPACE</span><span className="pill">ASSUMED ALPHA · 오프라인 · React</span></header>
    <main>
      <div className="intro"><p className="eyebrow">개발 시나리오 검토</p><h1>정비사업 검토</h1>
        <p>가정 기반 시나리오 · 실사업 수지·법적 적합성·PF 승인 미판정</p></div>
      <p id="message" role="status">{message}</p>
      {storageUnavailable && <p className="bad">탭 저장을 사용할 수 없습니다. 입력은 현재 화면에서만 유지됩니다.</p>}
      <CandidateSelection api={api} busy={busy} activeExample={caseName}
        onExample={example => void task(() => replace(example, () => api.create(example)))}
        onSource={(selection, source, original) => void task(() =>
          replace(source.mode === 'recorded' ? 'gocheok_hold' : 'synthetic', () => selectSource(selection, source, original)))} />
      <section className="card"><h2>선택 사업지 · Screening</h2>
        {saved && !session && <button className="secondary" disabled={busy}
          onClick={() => void task(() => restore(saved))}>저장 입력으로 세션 재구성</button>}
        <CandidateSummary session={session} />
        {candidateCutover && session && <>
          <p>계속하면 이 후보의 입력으로 새 검토를 시작합니다. 기존 저장 입력·메모는 대체됩니다.</p>
          <button disabled={busy} onClick={() => void task(() => continueInLegacy(session))}>
            이 후보로 레거시 검토 계속
          </button>
        </>}
      </section>
      {candidateCutover && <p><a href="/legacy/">기존 입력으로 레거시 열기</a></p>}
      {!candidateCutover && <>
      <section className="card">
        <p className="eyebrow">02 / PLAN → FINANCE</p><h2>대안의 조건</h2>
        {session ? <>
          <Composition key={session.session_id} session={session} busy={busy || needsRefresh}
            onEdit={request => void task(() => mutate(session, { operation: 'edit', request }))}
            onUndo={() => void task(() => mutate(session, { operation: 'undo' }))} />
          <p className="muted">revision {session.view.revision} · event {session.event_version} · {session.view.calculation_state}</p>
          {needsRefresh && <p className="bad">서버 상태를 다시 조회한 뒤 입력을 계속하세요.</p>}
          <div className="actions">
            <button disabled={busy || needsRefresh} onClick={() => void task(() => calculate(session))}>명시적 가정 연결 · 재계산</button>
            <button className="secondary" disabled={busy} onClick={() => void task(() => refresh(session))}>현재 세션 다시 조회</button>
          </div>
        </> : <p>후보를 먼저 선택하세요.</p>}
        <Finance session={session} />
      </section>
      <ScenarioComparison comparison={comparison} ready={!busy && !needsRefresh && !!reviewState.currentResult(session)}
        onCompare={() => { if (session) void task(() => compare(session)); }} />
      <DecisionBrief key={reviewKey} session={session} comparison={comparison} review={review} onChange={setReview}
        busy={busy} editable={!!(session || saved)} />
      </>}
    </main>
  </>;
}

createRoot(document.getElementById('root')!).render(<App />);
