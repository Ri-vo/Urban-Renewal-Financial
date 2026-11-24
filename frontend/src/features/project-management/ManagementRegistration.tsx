import { useState } from 'react';
import { briefEvidenceState } from '../evidence/evidence-reader';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import type { ReviewNote } from '../decision-brief/DecisionBrief';
import { useWorkspace } from '../../shared/design/WorkspaceShell';

/** #165 Decision registration: explicit confirmation only; #170 is the write contract. */
export function ManagementRegistration({ session, proposalId, review, disabled }: {
  session: Session | null;
  proposalId?: string;
  review: ReviewNote;
  disabled: boolean;
}) {
  const { openManagement, reloadManagement } = useWorkspace();
  const [editing, setEditing] = useState(false);
  const [date, setDate] = useState('');
  const [owner, setOwner] = useState('');
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [registered, setRegistered] = useState<string | null>(null);
  const request = session?.view.request;
  const current = reviewState.currentResult(session);
  const eligible = !!session && !!request && !!current && !!proposalId &&
    !!review.decision && !!review.note.trim() && !disabled &&
    briefEvidenceState(review.judgmentEvidence, session).recheck === null;

  async function submit() {
    if (!eligible || !session || !request || !proposalId || !date || saving) return;
    setSaving(true);
    setMessage('사업관리 등록 요청 중 · 기존 사업을 자동 생성하지 않습니다');
    const body = {
      proposal_id: proposalId,
      site: { id: request.plan.site_id },
      plan_ref: request.plan.plan_id,
      scenario_ref: request.scenario.scenario_id,
      source_snapshot: {
        source_version: session.view.source.source_version,
        snapshot_id: session.view.snapshot_id,
      },
      provenance: {
        source: 'manual_registration',
        decision: review.decision,
        judgment_evidence: review.judgmentEvidence ?? null,
      },
      management_start_date: date,
      baseline: {
        request: session.view.request,
        finance_input: session.view.request,
        decision: review.decision,
        note: review.note,
        source_snapshot: session.view.snapshot_id,
      },
      owner: owner.trim() || null,
    };
    try {
      const response = await fetch('/api/management/projects', {
        method:'POST',
        headers:{'Content-Type':'application/json',Accept:'application/json'},
        body:JSON.stringify(body),
      });
      if (!response.ok) {
        setMessage(response.status===503 ? '사업관리 저장소가 연결되지 않아 등록하지 못했습니다' :
          response.status===409 ? '기존 제안과 등록 조건이 충돌합니다 · 이미 등록된 사업을 조회하세요' :
          '사업관리 등록 실패 · 등록 성공으로 표시하지 않습니다');
        return;
      }
      const result: unknown = await response.json();
      if (!result || typeof result !== 'object' || !('registration' in result) ||
        !result.registration || typeof result.registration !== 'object' || !('proposal_id' in result.registration) || result.registration.proposal_id !== proposalId || !('id' in result) ||
        typeof result.id !== 'string' || !/^[A-Za-z0-9-]{1,128}$/.test(result.id)) {
        setMessage('서버 응답의 사업 ID를 확인하지 못했습니다 · 중복 등록하기 전에 조회하세요');
        return;
      }
      setRegistered(result.id);
      setMessage('관리 사업 등록 확인 완료 · 서버 목록을 다시 불러옵니다');
      reloadManagement();
    } catch {
      setMessage('등록 요청 결과 확인 실패 · 중복 등록하기 전에 상태를 다시 조회하세요');
    } finally { setSaving(false); }
  }
  return <section className="peak-inset" aria-label="관리 사업으로 등록하기">
    <header><h2>관리 사업으로 등록하기</h2>
      <p>검토 계속은 자동 등록이 아닙니다. 등록 전 대상·판본·가정·판단을 명시적으로 확인합니다.</p>
    </header>
    {registered ? <div className="peak-inset">
      <strong>관리 사업으로 등록했습니다</strong>
      <p>현재 사업관리 기준계획은 등록 당시의 가정으로 별도 관리합니다</p>
      <button type="button" className="primary" onClick={()=>openManagement(registered)}>일정·선행조건 열기</button>
    </div> : !editing ? <>
      <button type="button" className="secondary" disabled={!eligible} onClick={()=>setEditing(true)}>관리 사업으로 등록</button>
      {!eligible && <p className="muted">연결된 제안과 현재 계산, 선택 판단 및 판단 메모가 있어야 합니다.</p>}
    </> : <div className="peak-inset">
      <h3>등록할 조건 확인</h3>
      <dl>
        <div><dt>원래 제안</dt><dd>{proposalId}</dd><small>제안 ID</small></div>
        <div><dt>선택 사업지</dt><dd>{request?.plan.site_id ?? '미확인'}</dd><small>신원·권리 확인은 별도</small></div>
        <div><dt>개발안</dt><dd>{request?.plan.plan_id ?? '미확인'}</dd><small>현재 Plan</small></div>
        <div><dt>금융 조건</dt><dd>{request?.scenario.scenario_id ?? '미확인'}</dd><small>시나리오 판본</small></div>
        <div><dt>판단</dt><dd>{review.decision}</dd><small>담당자가 명시 선택</small></div>
        <div><dt>판단 메모</dt><dd>{review.note}</dd><small>원본 출처와 분리</small></div>
      </dl>
      <div className="fields">
        <label>관리 시작일<input type="date" value={date} required onChange={event=>setDate(event.currentTarget.value)}/></label>
        <label>사업 책임자 (선택)<input value={owner} maxLength={120} onChange={event=>setOwner(event.currentTarget.value)}/></label>
      </div>
      <div className="actions">
        <button type="button" className="secondary" disabled={saving} onClick={()=>setEditing(false)}>취소</button>
        <button type="button" className="primary" disabled={!eligible||!date||saving} onClick={()=>void submit()}>
          {saving?'등록 중…':'기준계획 v1로 등록'}
        </button>
      </div>
    </div>}
    {message && <p className="peak-status" role="status">{message}</p>}
  </section>;
}
