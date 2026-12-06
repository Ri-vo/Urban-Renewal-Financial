import { z } from 'zod';
import type { ProjectReview, RedevelopmentObservation, Session } from '../../contracts';
import { evidenceRightsRestricted, evidenceUrl } from '../evidence/evidence-reader';
import { reviewState } from '../../state';
import { fields, projectEvidenceFields, presentation, type View } from './model';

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

type EvidenceDetail = { key: string; label: string; value?: string; status: string; sources: { label: string; url: string | null }[];
  asOf?: string | null; scope?: string; note?: string; };
type FieldState = ReturnType<typeof presentation> & { asOf?: string; coverage?: string; evidence?: EvidenceDetail[] };

const observationStatus: Record<RedevelopmentObservation['kind'], string> = {
  observed: '공식 기록', approved_estimate: '인가 계획 추계', approved_plan: '인가 계획', published_plan: '공고 계획',
  realized: '실적 기록', initial_contract: '최초 계약 공시', contract_amendment: '공사비 변경 기록',
  order_backlog: '시공사 수주상황', derived: '공시 기반 산출',
};
const evidenceFields: Record<string, string[]> = {
  F02: ['project_type', 'development_stage'], F03: ['development_plan'], F07: ['pre_development_valuation'],
  F08: ['post_development_valuation'], F09: ['official_proportional_rate'], F11: ['association_revenue', 'association_expenditure'],
  F12: ['construction_contract', 'construction_cost_amendment', 'contractor_backlog'],
  F18: ['pre_development_buildings', 'post_development_buildings'],
};

function documentDetails(project: ProjectReview, id: string): EvidenceDetail[] {
  if (id === 'F16') return (project.notices ?? []).map(notice => ({
    key: notice.document_id, label: notice.document_id, asOf: notice.reference_date, scope: notice.authority,
    status: notice.status === 'original_obtained' ? '원문 확인' : '문서 등록 정보 확인 · 본문 미확보',
    sources: [{ label: notice.edition, url: evidenceUrl(notice.source_url) }],
  })).sort((a, b) => a.asOf.localeCompare(b.asOf));
  const rows = (project.observations ?? []).flatMap((row, index): EvidenceDetail[] => {
    if (!evidenceFields[id]?.includes(row.field)) return [];
    const raw = String(row.value);
    const numeric = /^(-?\d+)(\.\d+)?$/.exec(raw);
    const value = numeric ? `${money.format(BigInt(numeric[1]))}${numeric[2] ?? ''}` : raw;
    const vatBasis = row.vat_basis === 'unknown' ? 'VAT 미확인' : row.vat_basis ? vat[row.vat_basis] : undefined;
    const share = row.participation_pct === undefined ? undefined : `참여 지분 ${row.participation_pct}%`;
    return [{ key: `${row.document_id}:${index}`, label: row.label, status: observationStatus[row.kind],
      value: [value, row.unit].filter(Boolean).join(' '), asOf: row.reference_date,
      sources: row.source_refs?.map(ref => ({ label: ref.document_id, url: evidenceUrl(ref.url) })) ??
        [{ label: row.edition, url: evidenceUrl(row.source_url) }],
      scope: [row.scope, vatBasis, share].filter(Boolean).join(' · '),
      note: [row.limitation_detail ?? row.limitation, row.decision_date && `의결일 ${row.decision_date}`].filter(Boolean).join(' · '),
    }];
  });
  if (id === 'F02' && project.catalog_context) {
    const context = project.catalog_context;
    for (const [field, label, value] of [['project_type', '카탈로그 사업 유형', context.project_type],
      ['development_stage', '카탈로그 사업 단계', context.stage]] as const) {
      if (value && !project.observations?.some(row => row.field === field)) rows.push({ key: field,
        label, value, status: '카탈로그 기록', asOf: project.catalog_date,
        sources: [{ label: '국토교통부 정비사업 카탈로그', url: evidenceUrl(context.url) }],
      });
    }
  }
  if (rows.length && id === 'F18') {
    const buildingFields = { pre_development_buildings: '정비 전 현황', post_development_buildings: '정비 후 건축 정보' };
    for (const [field, label] of Object.entries(buildingFields)) {
      if (project.unavailable_fields?.includes(field)) rows.push({ key: field, label, status: '미확인', sources: [] });
    }
  }
  return rows;
}

function observedState(evidence: EvidenceDetail[], note: string): FieldState {
  const first = evidence[0];
  return { text: evidence.length === 1 ? first.value ?? first.label : `근거 ${evidence.length}건`,
    status: evidence.every(item => item.status === first.status) ? first.status : '근거 확인', note, evidence };
}
const missing: FieldState = { text: '값 미확인', status: '미확인', note: '결측을 0으로 대입하지 않음' };
const stale: FieldState = { text: '표시 보류', status: '이전 판본', note: '현재 조건으로 다시 계산하세요.' };
const sourceError: FieldState = { text: '표시 보류', status: '원천 장애', note: '원천 응답 실패는 값 0이 아님' };
const sourceErrors = ['auth_error', 'timeout', 'malformed_response', 'source_failure'];

const primary: Record<View, readonly string[]> = {
  project: ['F04', 'F05', 'F06'],
  association: ['F07', 'F08', 'F09', 'F10', 'F11'],
  contractor: ['F12'],
  stage: ['F02', 'F16', 'F18'],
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
  const scopedResult = pendingInput || sourceStatus || result ? null : reviewState.currentScopedResult(session);
  const activeResult = result ?? (scopedResult && !scopedResult.semantic_reason ? scopedResult : null);
  const calculation = view?.calculation_state;
  const financeReason = view?.finance_safety.reason;
  const unsupported = financeReason === 'refundable_amount_unsupported' || financeReason === 'finance_inclusive_cost_unsupported';
  const runStatus = sourceStatus ?? (pendingInput || (calculation === 'stale' && !!view?.request_sequence) || view?.result?.status === 'stale' ||
    (view?.result?.status === 'calculated' && !result) ? stale : unsupported ? {
      text: '표시하지 않음', status: '미지원', note: '현재 금융 구조는 가정 계산 범위를 벗어납니다.',
    } : missing);
  const quantity = area.safeParse(activeResult?.quantity).data?.values.total_gfa_m2;
  const isProjectConnectionProblem = runStatus === stale || runStatus === sourceError;
  const project = view?.source.project_review;
  const activeSite = view?.source.records?.find(site => site.site_id === view.mapping.site_id);
  const canRead = !sourceStatus && !evidenceRightsRestricted(view?.source.usage_rights) &&
    !evidenceRightsRestricted(activeSite?.usage_rights);
  const rows = (project ? [...fields, ...projectEvidenceFields] : fields).filter(field => field.view === task).map(field => {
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
        state = activeResult ? accountValue(activeResult.lines, 'general_sale', 'revenue', field.note) : runStatus;
        break;
      case 'F05':
        state = activeResult ? accountValue(activeResult.lines, 'construction', 'cost', field.note) : runStatus;
        break;
      case 'F06':
        state = result ? {
          text: `${money.format(result.maximum_cash_deficit)} 원`, status: '범위 제한',
          note: result.maximum_cash_deficit === 0 ? '명시된 유효 0 · 결과의 범위 확인 필요' : '최대 월말 부족액',
        } : runStatus;
        break;
      case 'F10':
        state = sourceStatus ?? (runStatus === stale ? stale : {
          text: '추정 시뮬레이션',
          status: '가정 시뮬레이션',
          note: 'C1·Finance·시장 참고값과 사용자 가정 기반 추정; 실제 소유권·확정 분담금 아님',
        });
        break;
      default:
        state = { ...(sourceStatus ?? missing), note: sourceStatus?.note ?? field.note };
    }
    if (project && canRead) {
      const evidence = documentDetails(project, field.id);
      if (evidence.length) state = field.id === 'F03' ? { ...state, evidence } : observedState(evidence, field.note);
    }
    return {
      id: field.id, label: field.label, subject: field.subject, state,
      primary: primary[task].includes(field.id) || (task === 'project' && field.id === 'F01' && isProjectConnectionProblem),
    };
  });
  const contractEvidence = project && canRead ? documentDetails(project, 'F12') : [];
  const relatedContract = contractEvidence.length ? observedState(contractEvidence, 'DEV1 직접공사비와 공시의 계약 범위 일치 미확인')
    : sourceStatus ?? { ...missing, note: '계약 범위·판본·열람권 확인' };
  const context = view && session ? {
    site: `${view.mapping.site_id} · ${view.mapping.site_version}`,
    source: `${view.source.source_version} · ${view.snapshot_id}`,
    plan: `${view.request.plan.plan_id} · v${view.request.plan.version}`,
    scenario: `${view.request.scenario.scenario_id} · v${view.request.scenario.version}`,
    run: result
      ? `${view.revision} / ${view.request_sequence} · ${result.binding.model_version}`
      : scopedResult
        ? `${view.revision} / ${view.request_sequence} · 부분 산정 (${scopedResult.binding.model_version})`
        : runStatus.status,
  } : null;
  return { rows, result, relatedContract, context, rulePrimary: task === 'stage' };
}
