import { z } from 'zod';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import { fields, presentation, type View } from './model';

const money = new Intl.NumberFormat('ko-KR');
const area = z.object({ values: z.object({
  total_gfa_m2: z.union([z.number().nonnegative(), z.string().regex(/^\d+(\.\d+)?$/)]).nullable(),
}) });
const accounts = z.array(z.unknown());
const account = z.object({
  id: z.string(), side: z.enum(['cost', 'revenue']),
  economic_total: z.int().nonnegative().nullable(),
  provenance: z.object({
    status: z.enum(['assumed', 'observed', 'derived']),
    as_of: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    vat_basis: z.enum(['included', 'excluded', 'not_applicable']),
  }).optional(),
});
const vat = { included: 'VAT 포함', excluded: 'VAT 제외', not_applicable: 'VAT 해당 없음' };

type FieldState = ReturnType<typeof presentation> & { asOf?: string; coverage?: string };
const missing: FieldState = { text: '값 미확인', status: '미확인', note: '결측을 0으로 대입하지 않음' };
const stale: FieldState = { text: '표시 보류', status: '이전 판본', note: '현재 조건으로 다시 계산하세요.' };
const sourceError: FieldState = { text: '표시 보류', status: '원천 장애', note: '원천 응답 실패는 값 0이 아님' };
const sourceErrors = ['auth_error', 'timeout', 'malformed_response', 'source_failure'];

const primary: Record<View, readonly string[]> = {
  project: ['F04', 'F05', 'F06'],
  association: ['F07', 'F08', 'F09', 'F10', 'F11', 'F14'],
  contractor: ['F12', 'F13'],
  stage: ['F02', 'F16'],
};

function accountValue(lines: unknown, id: string, side: 'cost' | 'revenue', note: string): FieldState {
  const rows = accounts.safeParse(lines).data?.filter(row =>
    typeof row === 'object' && row !== null && 'id' in row && row.id === id);
  const current = rows?.length === 1 ? account.safeParse(rows[0]).data : undefined;
  if (!current || current.side !== side || current.economic_total === null) return missing;
  return {
    text: `${money.format(current.economic_total)} 원`, status: '범위 제한',
    note: current.economic_total === 0 ? '명시된 유효 0 · 결과의 범위 확인 필요' : note,
    asOf: current.provenance?.as_of,
    coverage: current.provenance && vat[current.provenance.vat_basis],
  };
}

export function studioD11(session: Session | null, pendingInput: boolean, task: View) {
  const view = session?.view;
  const source = view?.source_state;
  const sourceStatus = source && sourceErrors.includes(source) ? sourceError
    : source === 'stale' || source === 'version_changed' || view?.freshness.retrieval === 'stale' ? stale : null;
  const result = pendingInput || sourceStatus ? null : reviewState.currentResult(session);
  const calculation = view?.calculation_state;
  const financeReason = view?.finance_safety.reason;
  const unsupported = financeReason === 'refundable_amount_unsupported' || financeReason === 'finance_inclusive_cost_unsupported';
  const runStatus = sourceStatus ?? (pendingInput || (calculation === 'stale' && !!view?.request_sequence) || view?.result?.status === 'stale' ||
    (view?.result?.status === 'calculated' && !result) ? stale : unsupported ? {
      text: '표시하지 않음', status: '미지원', note: '현재 금융 구조는 가정 계산 범위를 벗어납니다.',
    } : missing);
  const quantity = area.safeParse(result?.quantity).data?.values.total_gfa_m2;
  const isProjectConnectionProblem = runStatus === stale || runStatus === sourceError;
  const rows = fields.filter(field => field.view === task).map(field => {
    let state: FieldState;
    switch (field.id) {
      case 'F01':
        state = isProjectConnectionProblem ? runStatus : {
          text: view ? '현재 연결' : missing.text,
          status: view ? '범위 제한' : missing.status,
          note: 'Site · 원천 스냅샷 · Plan / Scenario / Run',
        };
        break;
      case 'F03':
        state = quantity == null ? runStatus : {
          text: `${typeof quantity === 'number' ? money.format(quantity) : quantity} ㎡`, status: '범위 제한',
          note: '수량 / 건축연면적 가정',
        };
        break;
      case 'F04':
        state = result ? accountValue(result.lines, 'general_sale', 'revenue', field.note) : runStatus;
        break;
      case 'F05':
        state = result ? accountValue(result.lines, 'construction', 'cost', field.note) : runStatus;
        break;
      case 'F06':
        state = result ? {
          text: `${money.format(result.maximum_cash_deficit)} 원`, status: '범위 제한',
          note: result.maximum_cash_deficit === 0 ? '명시된 유효 0 · 결과의 범위 확인 필요' : '최대 월말 부족액',
        } : runStatus;
        break;
      default:
        state = field.rights === 'restricted' || field.support === 'unsupported' || field.support === 'concept'
          ? presentation(field, 'baseline') : { ...(sourceStatus ?? missing), note: sourceStatus?.note ?? field.note };
    }
    return {
      id: field.id, label: field.label, subject: field.subject, state,
      primary: primary[task].includes(field.id) || (task === 'project' && field.id === 'F01' && isProjectConnectionProblem),
    };
  });
  // X1 exposes a model cost line, not a contract reference or a reader authorization.
  const relatedContract = sourceStatus ?? {
    ...missing, note: '계약 범위·판본·열람권 확인',
  };
  const context = view && session ? {
    site: `${view.mapping.site_id} · ${view.mapping.site_version}`,
    source: `${view.source.source_version} · ${view.snapshot_id}`,
    plan: `${view.request.plan.plan_id} · v${view.request.plan.version}`,
    scenario: `${view.request.scenario.scenario_id} · v${view.request.scenario.version}`,
    run: result ? `${view.revision} / ${view.request_sequence} · ${result.binding.model_version}` : runStatus.status,
  } : null;
  return { rows, result, relatedContract, context, rulePrimary: task === 'stage' };
}
