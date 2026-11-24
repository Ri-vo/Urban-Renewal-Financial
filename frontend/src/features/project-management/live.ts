import { z } from 'zod';
const textOrNull = z.string().nullable();
const milestone = z.object({
  id:z.string(),name:z.string(),category:z.string(),baseline_date:textOrNull,forecast_date:textOrNull,
  actual_date:textOrNull,owner:textOrNull,status:z.string(),evidence:textOrNull,
  predecessors:z.array(z.string()),
}).passthrough();
const risk = z.object({
  id:z.string(),cause:z.string(),impact:z.string(),status:z.string(),
  milestone_id:textOrNull,change_id:textOrNull,finance_ref:textOrNull,owner:textOrNull,
  due_date:textOrNull,mitigation_action:textOrNull,action_status:z.string(),
  resolution_evidence:textOrNull,
}).passthrough();
const actual = z.object({ month:z.string(),values:z.record(z.string(),
  z.object({status:z.enum(['missing','confirmed','unsupported']),value:z.number().nullable()})) });
export const projectSchema = z.object({
  id:z.string(),baseline_version:z.number().int().positive(),forecast_version:z.number().int().positive(),
  registration:z.object({
    proposal_id:z.string(),management_start_date:z.string(),owner:textOrNull.optional(),
    site:z.record(z.string(),z.unknown()),
  }).passthrough(),
  milestones:z.record(z.string(),milestone),
  risks:z.record(z.string(),risk),
  actuals:z.record(z.string(),actual),
  calculations:z.record(z.string(),z.unknown()).optional(),
}).passthrough();
export const historySchema = z.array(z.object({
  id:z.string(),entity:z.string(),field:z.string(),reason:z.string(),timestamp:z.string(),
}).passthrough());
export type Project = z.infer<typeof projectSchema>;
export type History = z.infer<typeof historySchema>;
export type State =
  | { status:'loading'|'unconfigured'|'error'; project:null; changes:History }
  | { status:'ready'; project:Project; changes:History };

export async function read(url:string,signal:AbortSignal):Promise<unknown> {
  const result=await fetch(url,{signal,headers:{Accept:'application/json'}});
  if (result.status===503) throw new Error('management_unconfigured');
  if (!result.ok) throw new Error('management_http_'+result.status);
  return result.json() as Promise<unknown>;
}

export async function loadProject(id: string, signal: AbortSignal): Promise<Project> {
  const project = projectSchema.parse(await read('/api/management/projects/' + encodeURIComponent(id), signal));
  if (project.id !== id) throw new Error('management_identity_mismatch');
  return project;
}

export async function loadHistory(id: string, signal: AbortSignal): Promise<History> {
  return historySchema.parse(await read('/api/management/projects/' + encodeURIComponent(id) + '/history', signal));
}

export async function saveAssignment(project: Project, riskId: string, owner: string, due: string) {
  const selectedRisk = project.risks[riskId];
  if (!selectedRisk || selectedRisk.id !== riskId || !owner.trim()) throw new Error('invalid_assignment');
  const reply = await fetch('/api/management/projects/' + encodeURIComponent(project.id) + '/risks/' + encodeURIComponent(riskId), {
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
}

/** Date markers, not inferred durations. At most 14 months in the approved chart. */
export function timeline(dates: readonly (string | null)[]) {
  const valid = dates.filter((d): d is string => !!d && /^\d{4}-(?:0[1-9]|1[0-2])-\d{2}$/.test(d)).sort();
  if (!valid.length) return [] as string[];
  const year = Number(valid[0].slice(0,4)), month = Number(valid[0].slice(5,7))-1;
  return Array.from({length:14}, (_,i) => String(year+Math.floor((month+i)/12)).padStart(4,'0')+'-'+String((month+i)%12+1).padStart(2,'0'));
}
export function actualLabel(status: string, value: number | null) {
  return status === 'confirmed' && value !== null && Number.isSafeInteger(value) && value >= 0
    ? value.toLocaleString('ko-KR') + '원'
    : status === 'missing' ? '미입력' : status === 'unsupported' ? '미지원' : '미확인';
}
