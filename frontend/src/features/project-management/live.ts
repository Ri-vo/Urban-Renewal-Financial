import { workspaceHeaders } from '../../shared/alpha-workspace';
import { z } from 'zod';
const textOrNull = z.string().nullable();
const milestone = z.object({
  id:z.string(),name:z.string(),category:z.string(),baseline_date:textOrNull,forecast_date:textOrNull,
  actual_date:textOrNull,owner:textOrNull,status:z.string(),evidence:textOrNull,
  predecessors:z.array(z.string()),
}).passthrough();
export const riskSchema = z.object({
  id:z.string(),cause:z.string(),impact:z.string(),status:z.string(),
  milestone_id:textOrNull,change_id:textOrNull,finance_ref:textOrNull,owner:textOrNull,
  due_date:textOrNull,mitigation_action:textOrNull,action_status:z.string(),
  resolution_evidence:textOrNull,
}).passthrough();
const actual = z.object({ month:z.string(),values:z.record(z.string(),
  z.object({status:z.enum(['missing','confirmed','unsupported']),value:z.number().nullable()})), evidence:textOrNull.optional() });
export const projectSchema = z.object({
  id:z.string(),baseline_version:z.number().int().positive(),forecast_version:z.number().int().positive(),
  registration:z.object({
    proposal_id:z.string(),management_start_date:z.string(),owner:textOrNull.optional(),
    site:z.record(z.string(),z.unknown()),
  }).passthrough(),
  milestones:z.record(z.string(),milestone),
  risks:z.record(z.string(),riskSchema),
  actuals:z.record(z.string(),actual),
  forecast:z.record(z.string(),z.unknown()).optional(),
  calculations:z.record(z.string(),z.unknown()).optional(),
}).passthrough();
export const historySchema = z.array(z.object({
  id:z.string(),entity:z.string(),field:z.string(),reason:z.string(),timestamp:z.string(),
  actor: textOrNull.optional(),
  impacts: z.array(z.object({ type: z.string(), id: z.string() })).optional(),
  forecast_version: z.number().int().optional(),
}).passthrough());
export type Project = z.infer<typeof projectSchema>;
export type History = z.infer<typeof historySchema>;
export type State =
  | { status:'loading'|'unconfigured'|'error'; project:null; changes:History }
  | { status:'ready'; project:Project; changes:History };

export function managementFetch(url: string, init: RequestInit = {}) {
  const deadline = AbortSignal.timeout(15_000);
  return fetch(url, { ...init, headers: workspaceHeaders(init.headers),
    signal: init.signal ? AbortSignal.any([init.signal, deadline]) : deadline });
}

export async function read(url:string,signal:AbortSignal):Promise<unknown> {
  const result=await managementFetch(url,{signal,headers:{Accept:'application/json'}});
  if (result.status===503) {
    const payload = await result.json().catch(() => null);
    throw Error(payload?.error === 'management_storage_unconfigured' ? 'management_unconfigured' : 'management_http_503');
  }
  if (!result.ok) throw new Error('management_http_'+result.status);
  return result.json() as Promise<unknown>;
}

export async function loadHistory(id: string, signal: AbortSignal): Promise<History> {
  return historySchema.parse(await read('/api/management/projects/' + encodeURIComponent(id) + '/history', signal));
}

export async function writeManagement(id: string, path: string, body: unknown): Promise<unknown> {
  const response = await managementFetch('/api/management/projects/' + encodeURIComponent(id) + '/' + path, {
    method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (response.ok) return response.json();
  if (response.status === 409) throw Error('management_conflict');
  if (response.status === 503) throw Error('management_unconfigured');
  if (response.status === 404) throw Error('사업 또는 선택한 기록을 찾을 수 없습니다.');
  const result = await response.json().catch(() => null);
  if (result?.error === 'invalid_dependency') throw Error('자기 참조 또는 순환 선행조건을 저장할 수 없습니다.');
  throw Error('저장 실패 · HTTP ' + response.status);
}

export async function saveAssignment(project: Project, riskId: string, owner: string, due: string) {
  const selectedRisk = project.risks[riskId];
  if (!selectedRisk || selectedRisk.id !== riskId || !owner.trim()) throw new Error('invalid_assignment');
  const reply = await managementFetch('/api/management/projects/' + encodeURIComponent(project.id) + '/risks/' + encodeURIComponent(riskId), {
    method:'POST', headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({
      expected_version:project.forecast_version,cause:selectedRisk.cause,impact:selectedRisk.impact,
      status:selectedRisk.status,milestone_id:selectedRisk.milestone_id,
      change_id:selectedRisk.change_id,finance_ref:selectedRisk.finance_ref,
      owner:owner.trim(),due_date:due||null,mitigation_action:selectedRisk.mitigation_action,
      action_status:selectedRisk.action_status,resolution_evidence:selectedRisk.resolution_evidence,
      reason:'사업관리 화면에서 담당·기한 지정',
    }),
  });
  if (!reply.ok) throw new Error(reply.status === 409 ? 'management_conflict' : reply.status === 503 ? 'management_unconfigured' : 'management_write_failed');
  const saved = riskSchema.parse(await reply.json());
  if (saved.id !== riskId || saved.owner !== owner.trim() || saved.due_date !== (due || null)) {
    throw Error('management_assignment_mismatch');
  }
}

export { timeline, actualLabel } from '../../shared/design/management-model';
