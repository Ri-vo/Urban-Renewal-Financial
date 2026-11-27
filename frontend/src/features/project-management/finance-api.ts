import { requestSchema, viewSchema } from '../../contracts';
import { MANAGEMENT_MODEL, asRecord, boundForecastInput, currentCalculationMatches, baselineCalculationMatches } from './finance-boundary';
import { managementFetch, read, type Project } from './live';
import type { z } from 'zod';

type FinanceResult = NonNullable<z.infer<typeof viewSchema.shape.result>>;
export type ManagementCalculation = { id: string; result: FinanceResult };

export function financeInput(project: Project) {
  const bound = boundForecastInput(project);
  if (!bound) return null;
  const parsed = requestSchema.safeParse(bound);
  return parsed.success ? parsed.data : null;
}
function parsedCalculation(raw: unknown): ManagementCalculation {
  const record = asRecord(raw);
  const result = viewSchema.shape.result.parse(record?.result);
  if (!record || typeof record.id !== 'string' || !result) throw Error('invalid_calculation_result');
  return { id: record.id, result };
}

function checkedCalculation(project: Project, raw: unknown, expectedId?: string): ManagementCalculation {
  if (!currentCalculationMatches(project, raw, expectedId)) throw Error('management_calculation_binding_mismatch');
  return parsedCalculation(raw);
}

export async function loadBaselineCalculation(project: Project, signal: AbortSignal): Promise<ManagementCalculation | null> {
  const url = '/api/management/projects/' + encodeURIComponent(project.id);
  const baseline = await read(url + '/baselines/' + project.baseline_version, signal);
  const ids = Object.entries(project.calculations ?? {}).flatMap(([id, meta]) => {
    const row = asRecord(meta), binding = asRecord(row?.binding);
    return /^[a-f0-9]{32}$/.test(id) && row?.id === id && binding?.project_id === project.id &&
      binding.baseline_version === project.baseline_version && typeof binding.forecast_version === 'number' &&
      Number.isSafeInteger(binding.forecast_version) && binding.forecast_version <= project.forecast_version &&
      binding.forecast_version > 0 ? [{id,version:binding.forecast_version}] : [];
  }).sort((a,b)=>b.version-a.version);
  for (const {id} of ids) {
    const raw = await read(url + '/calculations/' + id + '?historical=1', signal);
    if (!baselineCalculationMatches(project,baseline,raw,id)) continue;
    const calculation = parsedCalculation(raw);
    if (calculation.result.status === 'calculated') return calculation;
  }
  return null;
}

export async function loadCurrentCalculation(project: Project, signal: AbortSignal): Promise<ManagementCalculation | null> {
  const ids = Object.entries(project.calculations ?? {}).filter(([id, meta]) => {
    const row = asRecord(meta);
    return /^[a-f0-9]{32}$/.test(id) && row?.id === id && row.status === 'current';
  }).map(([id]) => id);
  if (!ids.length) return null;
  const id = ids[ids.length - 1];
  return checkedCalculation(project, await read('/api/management/projects/' + encodeURIComponent(project.id) + '/calculations/' + id, signal), id);
}
export async function loadReferencedCalculation(projectId: string, calculationId: string, signal: AbortSignal) {
  if (!/^[a-f0-9]{32}$/.test(calculationId)) throw Error('invalid_calculation_reference');
  const raw = await read('/api/management/projects/' + encodeURIComponent(projectId) + '/calculations/' + calculationId + '?historical=1', signal);
  const row = asRecord(raw);
  if (row?.id !== calculationId || asRecord(row.binding)?.project_id !== projectId) throw Error('management_calculation_binding_mismatch');
  return parsedCalculation(raw);
}
export async function requestCalculation(project: Project) {
  const input = financeInput(project);
  if (!input) throw Error('management_finance_input_unavailable');
  const response = await managementFetch('/api/management/projects/' + encodeURIComponent(project.id) + '/calculations', {
    method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({baseline_version:project.baseline_version,forecast_version:project.forecast_version,model:MANAGEMENT_MODEL,input}),
  });
  if (!response.ok) throw Error(response.status === 409 ? 'management_conflict' : response.status === 503 ? 'management_unconfigured' : 'management_calculation_failed');
  return checkedCalculation(project, await response.json() as unknown);
}
