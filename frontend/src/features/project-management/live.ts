import { z } from 'zod';
import { sameJson } from './finance-boundary';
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

export function managementFetch(url: string, init: RequestInit = {}) {
  const deadline = AbortSignal.timeout(15_000);
  return fetch(url, { ...init, signal: init.signal ? AbortSignal.any([init.signal, deadline]) : deadline });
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
  const saved = risk.parse(await reply.json());
  if (saved.id !== riskId || saved.owner !== owner.trim() || saved.due_date !== (due || null)) {
    throw Error('management_assignment_mismatch');
  }
}

export async function registerManagement(input: { proposal_id: string } & Record<string, unknown>) {
  const endpoint = '/api/management/projects';
  const body = JSON.stringify(input);
  const submitted: unknown = JSON.parse(body);
  const matches = (project: Project) => /^[a-f0-9]{32}$/.test(project.id) && sameJson(project.registration, submitted);
  try {
    const reply = await managementFetch(endpoint, {
      method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body,
    });
    if (!reply.ok) {
      const payload = await reply.json().catch(() => null);
      throw Error(payload?.error === 'management_storage_unconfigured' ? 'management_unconfigured' : 'management_register_' + reply.status);
    }
    const project = projectSchema.parse(await reply.json());
    if (!matches(project)) throw Error('management_registration_mismatch');
    return project;
  } catch (error) {
    if (error instanceof Error && /^management_(unconfigured|register_4(?!09)\d\d)$/.test(error.message)) throw error;
    // A timed-out or malformed acknowledgement can follow a committed write.
    // Verify the exact registration before presenting the success state.
    const reply = await managementFetch(endpoint + '?' + new URLSearchParams({ proposal_id: input.proposal_id }),
      { headers: { Accept: 'application/json' }, cache: 'no-store' });
    if (!reply.ok) throw error;
    const projects = projectSchema.array().parse(await reply.json());
    if (projects.length === 1 && matches(projects[0])) return projects[0];
    throw error;
  }
}

export { timeline, actualLabel } from '../../shared/design/management-model';
