import { requestSchema, viewSchema } from '../../contracts';
import { MANAGEMENT_MODEL, asRecord, boundForecastInput, currentCalculationMatches } from './finance-boundary';
import { read, type Project } from './live';
import type { z } from 'zod';

type FinanceResult = NonNullable<z.infer<typeof viewSchema.shape.result>>;
export type ManagementCalculation = { id: string; result: FinanceResult };

export function financeInput(project: Project) {
  const bound = boundForecastInput(project);
  if (!bound) return null;
  const parsed = requestSchema.safeParse(bound);
  return parsed.success ? parsed.data : null;
}
function checkedCalculation(project: Project, raw: unknown, expectedId?: string): ManagementCalculation {
  if (!currentCalculationMatches(project, raw, expectedId)) throw Error('management_calculation_binding_mismatch');
  const record = asRecord(raw);
  const result = viewSchema.shape.result.parse(record?.result);
  if (!record || typeof record.id !== 'string' || !result) throw Error('invalid_calculation_result');
  return { id: record.id, result };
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
export async function requestCalculation(project: Project) {
  const input = financeInput(project);
  if (!input) throw Error('management_finance_input_unavailable');
  const response = await fetch('/api/management/projects/' + encodeURIComponent(project.id) + '/calculations', {
    method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({baseline_version:project.baseline_version,forecast_version:project.forecast_version,model:MANAGEMENT_MODEL,input}),
  });
  if (!response.ok) throw Error(response.status === 409 ? 'management_conflict' : response.status === 503 ? 'management_unconfigured' : 'management_calculation_failed');
  return checkedCalculation(project, await response.json() as unknown);
}
