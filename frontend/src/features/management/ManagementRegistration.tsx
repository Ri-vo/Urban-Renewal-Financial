import { useState } from 'react';
import type { Session } from '../../contracts';
import type { ReviewNote } from '../decision-brief/DecisionBrief';
import { useWorkspace } from '../../shared/design/WorkspaceShell';

export function ManagementRegistration({ session, proposalId, review }: {
  session: Session | null; proposalId?: string; review: ReviewNote;
}) {
  const { reloadManagement, openManagement } = useWorkspace();
  const [expanded, setExpanded] = useState(false);
  const [startDate, setStartDate] = useState('');
  const [owner, setOwner] = useState('');
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [registeredId, setRegisteredId] = useState<string | null>(null);
  const request = session?.view.request;
  const eligible = !!request && !!proposalId && !!review.decision && !!review.note.trim();
  async function register() {
    if (!eligible || !request || !session || !proposalId || !startDate || saving) return;
    setSaving(true);
    setMessage('등록을 요청하고 있습니다');
    try {
      // #170 accepts an explicit caller-asserted registration; this is not a legal determination.
      const body = {
        proposal_id: proposalId,
        site: { id: session.view.mapping.site_id },
        plan_ref: request.plan.plan_id,
        scenario_ref: request.scenario.scenario_id,
        source_snapshot: { source_version: session.view.source.source_version, snapshot_id: session.view.snapshot_id },
        provenance: { source: 'peak_manual_registration', decision: review.decision },
        management_start_date: startDate,
        baseline: { review_request: request, judgment: review.decision, judgment_note: review.note, registered_source_snapshot: session.view.snapshot_id },
        owner: owner.trim() || null,
      };
      const response = await fetch('/api/management/projects', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        setMessage(response.status === 503 ? '사업관리 저장소가 연결되지 않았습니다 · 등록하지 못했습니다' :
          response.status === 409 ? '이미 다른 조건으로 등록된 원래 제안입니다 · 기존 등록 내용을 확인하세요' :
          '사업관리 등록 실패 · 완료된 것으로 표시하지 않습니다');
        return;
      }
      const result: unknown = await response.json();
      const id = result && typeof result === 'object' && 'id' in result ? result.id : null;
      if (typeof id !== 'string' || !/^[A-Za-z0-9-]{1,128}$/.test(id)) {
        setMessage('서버가 등록 결과를 반환했지만 사업 식별자를 확인하지 못했습니다');
        return;
      }
      setRegisteredId(id);
      setMessage('관리 사업 등록 완료 · 기준계획 v1을 서버에 기록했습니다');
      reloadManagement();
    } catch { setMessage('등록 요청 결과를 확인하지 못했습니다 · 중복 등록 전에 상태를 다시 조회하세요'); }
    finally { setSaving(false); }
  }
  return <section className="peak-management-register" aria-label="관리 사업으로 등록하기">
    <header><h2>관리 사업으로 등록하기</h2><p>명시적으로 등록할 때만 선택한 개발안·조건을 기준계획 v1로 보관합니다</p></header>
    {!registeredId ? <>
      {!expanded ? <button type="button" className="secondary" disabled={!eligible} onClick={() => setExpanded(true)}>관리 사업으로 등록</button> :
        <div className="peak-management-register-review">
          <h3>등록할 자료 확인</h3>
          <dl>
            <div><dt>원래 제안</dt><dd>{proposalId ?? '미연결'}</dd></div>
            <div><dt>선택 사업지</dt><dd>{session?.view.mapping.site_id ?? '미확인'}</dd></div>
            <div><dt>개발안</dt><dd>{request?.plan.plan_id ?? '미확인'}</dd></div>
            <div><dt>금융 조건</dt><dd>{request?.scenario.scenario_id ?? '미확인'} · 미확정 약정 여부 별도 확인 필요</dd></div>
            <div><dt>판단</dt><dd>{review.decision || '미선택'} · {review.note || '메모 없음'}</dd></div>
            <div><dt>일정·법적 근거</dt><dd>원본 기록과 판본은 별도 확인 필요 · 확정 일정으로 추정하지 않음</dd></div>
          </dl>
          <div className="peak-management-register-fields">
            <label>관리 시작일<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)} required /></label>
            <label>사업 책임자 (선택)<input value={owner} maxLength={120} onChange={event => setOwner(event.target.value)} /></label>
          </div>
          <div className="peak-management-register-actions">
            <button type="button" className="secondary" disabled={saving} onClick={() => setExpanded(false)}>취소</button>
            <button type="button" className="primary" disabled={!startDate || !eligible || saving} onClick={() => void register()}>{saving ? '등록 중…' : '기준계획 v1로 등록'}</button>
          </div>
        </div>}
      {!eligible && <p className="muted">제안 연결·현재 검토 세션·판단 선택·판단 메모가 확인된 경우에만 등록할 수 있습니다</p>}
    </> : <div className="peak-management-register-success">
      <strong>관리 사업으로 등록되었습니다</strong><p>이제 일정과 위험을 별도 기록으로 관리할 수 있습니다</p>
      <button type="button" className="primary" onClick={() => openManagement(registeredId)}>일정·선행조건 열기</button>
    </div>}
    {message && <p role="status">{message}</p>}
  </section>;
}
