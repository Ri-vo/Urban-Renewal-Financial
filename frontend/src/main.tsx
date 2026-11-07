import { useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiError, createApiClient } from './api';
import { CandidateSelection, CandidateSummary } from './candidate';
import { Composition } from './composition';
import { Finance } from './finance';
import type { Command, Session } from './contracts';
import { hideResult } from './state';
import '../../services/review_ui/style.css';

const api = createApiClient();

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [message, setMessage] = useState('검토할 후보를 선택하세요.');
  const screeningTemplate = useRef<Session['view'] | null>(null);
  const lock = useRef(false);

  async function task(work: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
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

  async function replace(load: () => Promise<Session>) {
    const next = await load();
    screeningTemplate.current = next.view;
    setSession(next);
    setNeedsRefresh(false);
    setMessage('후보 선택 완료 · 원천과 가정을 확인하세요.');
    if (session) await release(session);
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
    publish(await api.refresh(base), base);
    setMessage('현재 서버 상태 조회 완료.');
  }

  async function calculate(base: Session) {
    setSession(hideResult(base));
    setNeedsRefresh(true);
    setMessage('계산 중 · 이전 결과 숨김');
    let current = base;
    if (!current.view.screening_input) {
      const template = screeningTemplate.current;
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
      setSession({ ...hideResult(current), source_selection: base.source_selection });
    }
    publish(await api.command(current, { operation: 'calculate' }), base);
    setMessage('현재 계산 상태를 확인하세요.');
  }

  return <>
    <header><span className="brand">UR / WORKSPACE</span><span className="pill">ASSUMED ALPHA · 오프라인 · React</span></header>
    <main>
      <div className="intro"><p className="eyebrow">개발 시나리오 검토</p><h1>정비사업 검토</h1>
        <p>가정 기반 시나리오 · 실사업 수지·법적 적합성·PF 승인 미판정</p></div>
      <p id="message" role="status">{message}</p>
      <CandidateSelection api={api} busy={busy}
        onExample={example => void task(() => replace(() => api.create(example)))}
        onSource={(selection, source, original) => void task(() => replace(async () => {
          const next = await api.select(selection);
          const site = source.records?.find(row => row.site_id === selection.site_id);
          if (!site || next.view.mapping.site_version !== site.version ||
              next.view.mapping.plan_site_id !== selection.site_id ||
              next.view.source.records?.length !== 1 ||
              next.view.source.records[0].site_id !== site.site_id ||
              next.view.source.records[0].version !== site.version ||
              next.view.source.source_version !== source.source_version ||
              next.view.mode !== source.mode || next.view.source_state !== source.state ||
              next.source_selection?.original_state !== original.state) {
            await release(next);
            throw new ApiError('binding_mismatch');
          }
          return next;
        }))} />
      <section className="card"><h2>선택 사업지 · Screening</h2><CandidateSummary session={session} /></section>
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
    </main>
  </>;
}

createRoot(document.getElementById('root')!).render(<App />);
