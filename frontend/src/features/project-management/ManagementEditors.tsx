import type { FormEvent } from 'react';
import { projectSchema, read, writeManagement, type Project } from './live';
import { requestSchema } from '../../contracts';
import { financeInput, requestCalculation } from './finance-api';
import type { Comparison } from './management-comparison';
import { z } from 'zod';

export type EditorKind = 'milestone' | 'actual' | 'baseline' | 'forecast' | 'pf' | 'risk';

const milestoneReply = z.object({ review_required: z.boolean(), milestone: z.object({ id: z.string() }) });

type Props = {
  kind: EditorKind;
  project: Project;
  openedVersion: number;
  milestoneId?: string;
  riskId?: string;
  month?: string;
  comparison?: Comparison | null;
  pfDates?: { bridge_maturity: string | null; first_pf_expected_draw: string | null };
  saving: boolean;
  onCancel: () => void;
  onSave: (write: () => Promise<string>) => void;
};

export function ManagementEditor({ kind, project, openedVersion, milestoneId, riskId, month, comparison, pfDates, saving, onCancel, onSave }: Props) {
  const milestone = milestoneId ? project.milestones[milestoneId] : undefined;
  const risk = riskId ? project.risks[riskId] : undefined;
  const baseline = kind === 'baseline';
  const snapshot = baseline ? undefined : project.forecast;
  const actualMonth = month ?? '';
  const currentVersion = baseline ? project.baseline_version : project.forecast_version;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name) ?? '').trim();
    const reason = value('reason');
    const evidence = value('evidence') || null;
    if (!reason || (openedVersion !== currentVersion && !form.has('confirm_version'))) return;
    onSave(async () => {
      const expected_version = project.forecast_version;
      if (kind === 'milestone') {
        const result = milestoneReply.parse(await writeManagement(project.id, milestone ? 'milestones/' + encodeURIComponent(milestone.id) : 'milestones', {
          expected_version, reason, evidence, name: value('name'), category: value('category'),
          baseline_date: milestone?.baseline_date ?? null, forecast_date: value('forecast_date') || null,
          actual_date: value('actual_date') || null, owner: value('owner') || null, status: value('status'),
          predecessors: form.getAll('predecessors').map(String),
        }));
        if (milestone && milestone.id !== result.milestone.id) throw Error('저장 응답의 일정 ID가 일치하지 않습니다.');
        if (result.review_required) return '일정 저장 완료 · 연결된 일정과 위험 검토 필요';
      } else if (kind === 'pf') {
        await writeManagement(project.id, 'pf-schedule', {
          expected_version, reason, event: value('event'), date: value('pf_date') || null,
        });
      } else if (kind === 'risk') {
        if (!risk) throw Error('위험 기록을 다시 조회하세요.');
        const status = value('status');
        if (status === 'closed' && !evidence) throw Error('위험 종료에는 종료 근거가 필요합니다.');
        await writeManagement(project.id, 'risks/' + encodeURIComponent(risk.id), {
          expected_version, reason, status, cause: risk.cause, impact: risk.impact,
          milestone_id: risk.milestone_id, change_id: risk.change_id, finance_ref: risk.finance_ref,
          owner: value('owner') || null, due_date: value('due_date') || null,
          action_status: value('action_status'), mitigation_action: value('mitigation_action') || null,
          resolution_evidence: evidence,
        });
      } else if (kind === 'actual') {
        const month = value('month');
        const account = value('account');
        const status = value('status');
        const amount = value('amount');
        const confirmed = status === 'confirmed';
        if (!account || (confirmed && (!/^\d+$/.test(amount) || !Number.isSafeInteger(Number(amount))))) {
          throw Error('유효한 계정과 정수 원화 금액을 입력하세요.');
        }
        const previous = project.actuals[month];
        if (previous && !comparison) throw Error('기존 실적의 비교 근거를 다시 조회한 뒤 저장하세요.');
        const comparisonBasis = Object.fromEntries((comparison?.rows ?? []).flatMap(row =>
          row.month === month && row.account !== account && Object.hasOwn(previous?.values ?? {}, row.account) && row.actual.comparison_basis
            ? [[row.account, row.actual.comparison_basis]] : []));
        await writeManagement(project.id, 'actuals', {
          expected_version, month, reason, evidence: evidence ?? previous?.evidence ?? null,
          values: { ...previous?.values, [account]: { status, value: confirmed ? Number(amount) : null } },
          comparison_basis: comparisonBasis,
        });
      } else {
        const supplied = value('snapshot');
        const existing = baseline
          ? await read('/api/management/projects/' + encodeURIComponent(project.id) + '/baselines/' + project.baseline_version, AbortSignal.timeout(15000))
          : null;
        let changes: unknown;
        try {
          changes = supplied ? JSON.parse(supplied) : {};
        } catch {
          throw Error('판본 수정 내용은 JSON 객체로 입력하세요.');
        }
        if (!changes || typeof changes !== 'object' || Array.isArray(changes)) throw Error('판본 수정 내용은 JSON 객체로 입력하세요.');
        const prior = baseline ? (existing as { snapshot: Record<string, unknown> }).snapshot : snapshot;
        const next = { ...prior, ...changes };
        if ('finance_input' in changes && next.finance_input !== null) {
          const parsed = requestSchema.safeParse(next.finance_input);
          if (!parsed.success) throw Error('금융 계산 입력이 계산 API 계약과 일치하지 않습니다.');
        }
        const saved = projectSchema.parse(await writeManagement(project.id, baseline ? 'baselines' : 'forecast', {
          expected_version: baseline ? project.baseline_version : expected_version, snapshot: next, reason, evidence,
          ...(baseline && milestone ? { milestone_dates: { [milestone.id]: value('baseline_date') || null } } : {}),
        }));
        if (saved.id !== project.id) throw Error('저장 응답의 사업 ID가 일치하지 않습니다.');
        if (!baseline && form.has('calculate')) {
          if (!financeInput(saved)) return '전망 저장 완료 · 현재 사업과 연결된 유효한 금융 입력이 없어 미산정';
          try {
            const reply = await requestCalculation(saved);
            return reply.result.status === 'calculated' ? '전망 저장 및 재계산 완료' : '전망 저장 완료 · 미산정';
          } catch {
            return '전망은 저장됐습니다. 최신 판본을 다시 조회한 뒤 재계산하세요.';
          }
        }
      }
      return '저장 완료 · 서버 기록을 다시 조회합니다';
    });
  }

  return <form className="pm-panel pm-editor" onSubmit={submit}>
    <fieldset disabled={saving}>
      <legend>{{ milestone: milestone ? '일정 수정' : '일정 등록', actual: '월별 실적 입력', baseline: '기준계획 개정', forecast: '전망 수정', pf: 'PF 일정 수정', risk: '위험 조치 수정' }[kind]}</legend>
      <div className="pm-editor-fields">
      {kind === 'milestone' && <>
        <label>일정명<input name="name" required defaultValue={milestone?.name} /></label>
        <label>분류<input name="category" required defaultValue={milestone?.category} /></label>
        <label>담당자<input name="owner" defaultValue={milestone?.owner ?? ''} /></label>
        <label>예상일<input name="forecast_date" type="date" defaultValue={milestone?.forecast_date ?? ''} /></label>
        <label>실제일<input name="actual_date" type="date" defaultValue={milestone?.actual_date ?? ''} /></label>
        <label>상태<input name="status" required defaultValue={milestone?.status ?? 'planned'} /></label>
        <label>선행조건<select name="predecessors" multiple defaultValue={milestone?.predecessors ?? []}>
          {Object.values(project.milestones).filter(item => item.id !== milestone?.id).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
      </>}
      {kind === 'pf' && <>
        <p>현재 브릿지 만기 {pfDates?.bridge_maturity ?? '미확정'} · 본PF 예상 인출 {pfDates?.first_pf_expected_draw ?? '미확정'}</p>
        <label>변경 항목<select name="event"><option value="bridge_maturity">브릿지 만기</option><option value="first_pf_expected_draw">본PF 예상 인출</option></select></label>
        <label>변경일 (비우면 미확정)<input name="pf_date" type="date" /></label>
      </>}
      {kind === 'risk' && risk && <>
        <p>{risk.cause}</p>
        <label>담당자<input name="owner" defaultValue={risk.owner ?? ''} /></label>
        <label>대응 기한<input name="due_date" type="date" defaultValue={risk.due_date ?? ''} /></label>
        <label>위험 상태<select name="status" defaultValue={risk.status}>{[...new Set([risk.status, 'open', 'closed'])].map(status =>
          <option key={status} value={status}>{({ open: '대응 중', closed: '종료' } as Record<string, string>)[status] ?? status}</option>)}</select></label>
        <label>조치 상태<input name="action_status" required defaultValue={risk.action_status} /></label>
        <label>대응 조치<textarea name="mitigation_action" defaultValue={risk.mitigation_action ?? ''} /></label>
      </>}
      {kind === 'actual' && <>
        <label>실적 월<input name="month" type="month" required defaultValue={actualMonth} /></label>
        <label>실적 항목<input name="account" required list="pm-actual-accounts" /></label>
        <datalist id="pm-actual-accounts">{[...new Set(Object.values(project.actuals).flatMap(row => Object.keys(row.values)))].map(account =>
          <option key={account} value={account} />)}</datalist>
        <label>실적 상태<select name="status"><option value="confirmed">확인</option><option value="missing">미입력</option><option value="unsupported">미지원</option></select></label>
        <label>확인 금액 (원)<input name="amount" type="number" min="0" step="1" /></label>
      </>}
      {(baseline || kind === 'forecast') && <>
        <p>현재 판본 v{baseline ? project.baseline_version : project.forecast_version} · 변경 권한 정책 미확인</p>
        {baseline && milestone && <label>{milestone.name} 기준일<input name="baseline_date" type="date" defaultValue={milestone.baseline_date ?? ''} /></label>}
        <label>변경할 판본 필드 (JSON 객체)<textarea name="snapshot" rows={4} required={!milestone} /></label>
        {!baseline && <label><input type="checkbox" name="calculate" />저장 후 재계산</label>}
      </>}
      <label>변경 사유<input name="reason" required /></label>
      {kind !== 'pf' && <label>{kind === 'risk' ? '종료 근거' : '근거 참조'}<input name="evidence" defaultValue={risk?.resolution_evidence ?? milestone?.evidence ?? ''} /></label>}
      </div>
      {openedVersion !== currentVersion && <label key={currentVersion} className="pm-editor-confirm">
        <input type="checkbox" name="confirm_version" required />최신 판본 v{currentVersion}의 기록을 검토했고 이 입력을 적용합니다.
      </label>}
      <div className="pm-editor-actions">
        <button type="button" onClick={onCancel}>취소</button>
        <button type="submit" className="primary">저장</button>
      </div>
    </fieldset>
  </form>;
}
