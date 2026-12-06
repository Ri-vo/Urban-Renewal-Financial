import { useManagementDirty } from './useManagementDirty';
import { calculationLabel } from './management-copy';
import { useRef, useState, type FormEvent } from 'react';
import { loadHistory, managementFetch, projectSchema, read, riskSchema, type History, type Project } from './live';

type Props = {
  project: Project;
  changes: History;
  busy: boolean;
  onCancel: () => void;
  onDirty: (dirty: boolean) => void;
  onSave: (write: () => Promise<string>) => void;
  onCreated: (id: string) => void;
};

type Review = { project: Project; changes: History };

export function RiskCreateForm({ project, changes, busy, onCancel, onSave, onCreated, onDirty }: Props) {
  const draft = useManagementDirty(onDirty);
  const [openedHistory] = useState(changes);
  const [review, setReview] = useState<Review | null>(null);
  const [error, setError] = useState('');
  const [blocked, setBlocked] = useState(false);
  const [refreshRequired, setRefreshRequired] = useState(false);
  const slot = useRef<HTMLParagraphElement>(null);
  const current = review?.project ?? project;
  const history = review?.changes ?? openedHistory;
  const url = '/api/management/projects/' + encodeURIComponent(project.id);

  function fail(message: string) {
    setError(message);
    requestAnimationFrame(() => slot.current?.focus());
    return message;
  }

  async function refresh(): Promise<Review> {
    const signal = AbortSignal.timeout(15_000);
    const [body, latestHistory] = await Promise.all([read(url, signal), loadHistory(project.id, signal)]);
    const latest = projectSchema.parse(body);
    if (latest.id !== project.id) throw Error('project_mismatch');
    return { project: latest, changes: latestHistory };
  }

  function reloadVersion() {
    onSave(async () => {
      try {
        setReview(await refresh());
        setRefreshRequired(false);
        return fail('최신 전망 판본을 불러왔습니다. 판본을 확인한 뒤 다시 저장하세요.');
      } catch {
        return fail('최신 전망 판본 조회에 실패했습니다. 다시 조회하세요.');
      }
    });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || blocked || refreshRequired) return;
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name) ?? '').trim();
    const optional = (name: string) => value(name) || null;
    const reason = value('reason');
    const expected_version = current.forecast_version;
    const fields = {
      cause: value('cause'), impact: value('impact'), status: value('status'),
      owner: optional('owner'), due_date: optional('due_date'), mitigation_action: optional('mitigation_action'),
      milestone_id: optional('milestone_id'), change_id: optional('change_id'), finance_ref: optional('finance_ref'),
      action_status: 'pending', resolution_evidence: optional('resolution_evidence'),
    };
    if (!fields.cause || !fields.impact || !reason) {
      fail('위험 원인, 영향, 등록 사유를 입력하세요.');
      return;
    }
    if (!['open', 'closed'].includes(fields.status) || (fields.status === 'closed' && !fields.resolution_evidence)) {
      fail('위험 상태를 확인하세요. 종료 상태에는 종료 근거가 필요합니다.');
      return;
    }
    if (review && !form.has('confirm_version')) return;
    if ((fields.milestone_id && !Object.hasOwn(current.milestones, fields.milestone_id))
      || (fields.change_id && !history.some(change => change.id === fields.change_id))
      || (fields.finance_ref && !Object.hasOwn(current.calculations ?? {}, fields.finance_ref))) {
      fail('현재 사업의 일정, 변경 이력 또는 재무 계산을 선택하세요.');
      return;
    }
    setError('');
    const matches = (entry: unknown) => {
      const record = riskSchema.safeParse(entry);
      return record.success && Object.entries(fields).every(([key, item]) =>
        record.data[key as keyof typeof fields] === item);
    };
    const creation = (entry: History[number]) => entry.entity.startsWith('risk:') && entry.field === 'record'
      && entry.previous === null && entry.reason === reason && entry.forecast_version === expected_version + 1;

    onSave(async () => {
      let receivedId: string | undefined;
      try {
        const reply = await managementFetch(url + '/risks', {
          method: 'POST',
          headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
          body: JSON.stringify({ ...fields, reason, expected_version }),
        });
        if (reply.status === 409) {
          setRefreshRequired(true);
          try {
            setReview(await refresh());
            setRefreshRequired(false);
          } catch {
            return fail('409 충돌 · 최신 판본을 다시 조회하세요.');
          }
          return fail('409 충돌 · 최신 판본을 불러왔습니다. 변경 내용을 확인한 뒤 다시 저장하세요.');
        }
        if (reply.status === 503) {
          const body = await reply.json().catch(() => null);
          if (body?.error === 'management_storage_unconfigured') {
            return fail('503 저장 실패 · 관리 저장소를 사용할 수 없습니다. 입력을 유지했습니다.');
          }
          throw Error('HTTP 503');
        }
        if (reply.status >= 400 && reply.status < 500) {
          const body = await reply.json().catch(() => null);
          return fail(body?.error === 'invalid_reference'
            ? '현재 사업에서 사용할 수 없는 참조입니다. 연결 근거를 다시 선택하세요.'
            : '저장 실패 · HTTP ' + reply.status + ' · 입력을 유지했습니다.');
        }
        if (!reply.ok) throw Error('risk_write_unconfirmed');
        const saved = riskSchema.parse(await reply.json());
        receivedId = saved.id;
        const latest = await refresh();
        const entry = latest.changes.find(change => creation(change) && change.entity === 'risk:' + saved.id);
        if (!matches(saved) || !matches(latest.project.risks[saved.id]) || !matches(entry?.new)
          || latest.project.forecast_version < expected_version + 1) throw Error('risk_verification_failed');
        onCreated(saved.id);
        return '위험 등록 완료 · ' + saved.id + ' · 전망 v' + (expected_version + 1);
      } catch (error) {
        setBlocked(true);
        const prefix = error instanceof Error && error.message === 'HTTP 503' ? '503 저장 결과 미확인' : '저장 결과 미확인';
        try {
          const latest = await refresh();
          const candidate = latest.changes.find(change => creation(change) && matches(change.new)
            && matches(latest.project.risks[change.entity.slice('risk:'.length)]));
          if (receivedId && candidate?.entity === 'risk:' + receivedId) {
            onCreated(receivedId);
            return '위험 등록 완료 · ' + receivedId + ' · 전망 v' + (expected_version + 1);
          }
          const detail = candidate ? '일치 후보 ' + candidate.entity.slice('risk:'.length) : '일치 후보 없음';
          return fail(prefix + ' · ' + detail + ' · 목록과 이력을 확인하세요. 이 입력의 재전송을 잠갔습니다.');
        } catch {
          return fail(prefix + ' · 목록과 이력 조회 실패 · 이 입력의 재전송을 잠갔습니다.');
        }
      }
    });
  }

  return <form ref={draft.ref} className="pm-panel pm-editor" onSubmit={submit} onInput={draft.changed} onChange={draft.changed}
    onInvalid={() => setError('필수 입력 항목과 입력 형식을 확인하세요.')}>
    <p ref={slot} tabIndex={-1} role="alert">{error}</p>
    <fieldset disabled={busy}>
      <legend>신규 위험 등록</legend>
      <div className="pm-risk-groups">
        <div className="pm-risk-group">
          <label>위험 원인<textarea name="cause" required autoFocus rows={3} /></label>
          <label>영향<textarea name="impact" required rows={3} /></label>
        </div>
        <div className="pm-risk-group">
          <label>담당자<input name="owner" /></label>
          <label>대응 기한<input name="due_date" type="date" /></label>
          <label>대응 조치<textarea name="mitigation_action" rows={3} /></label>
        </div>
        <div className="pm-risk-group">
          <label>원인 일정<select name="milestone_id"><option value="">연결 안 함</option>
            {Object.values(current.milestones).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>
          <label>관련 변경 이력<select name="change_id"><option value="">연결 안 함</option>
            {history.map(item => <option key={item.id} value={item.id}>{({ registration: '사업 등록', calculation: '사업수지 계산', synthetic: '예시 자료 등록' } as Record<string, string>)[item.reason] ?? item.reason} · {new Date(item.timestamp).toLocaleDateString('ko-KR')}</option>)}
          </select></label>
          <label>관련 사업수지 계산<select name="finance_ref"><option value="">연결 안 함</option>
            {Object.entries(current.calculations ?? {}).map(([id, calculation], index) => <option key={id} value={id}>{calculationLabel(calculation)} · 기록 {index + 1}</option>)}
          </select></label>
        </div>
      </div>
      <div className="pm-editor-fields">
        <label>위험 상태<select name="status"><option value="open">대응 중</option><option value="closed">종료</option></select></label>
        <label>종료 근거<input name="resolution_evidence" /></label>
        <label>등록 사유<input name="reason" required /></label>
      </div>
      {review && <label key={current.forecast_version} className="pm-editor-confirm">
        <input name="confirm_version" type="checkbox" required />최신 전망 v{current.forecast_version}을 확인했습니다.
      </label>}
      <div className="pm-editor-actions">
        {refreshRequired && <button type="button" onClick={reloadVersion}>최신 판본 다시 조회</button>}
        <button type="button" onClick={onCancel}>{blocked ? '닫기' : '취소'}</button>
        <button type="submit" className="primary" disabled={blocked || refreshRequired}>{busy ? '확인 중…' : '저장'}</button>
      </div>
    </fieldset>
  </form>;
}
