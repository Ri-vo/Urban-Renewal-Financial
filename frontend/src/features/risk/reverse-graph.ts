import type { ReverseResult, ReverseValue } from './reverse-contract';

export type GraphTarget = { metric: string; op: string; value: ReverseValue | string };
export const exactValue = (value: GraphTarget['value'] | undefined) => typeof value === 'object' && value ? value.numerator + '/' + value.denominator : String(value ?? '미산정');
export function numericMetric(value: GraphTarget['value'] | undefined, metric: string): number | null {
  if (value == null || typeof value === 'boolean' || ['financing_sufficient', 'maturity_unpaid', 'terminal_debt_unpaid'].includes(metric)) return null;
  let number: number;
  if (metric === 'profit_margin') {
    const parts = typeof value === 'string' ? value.split('/') : [value.numerator, value.denominator];
    if (parts.length !== 2 || !/^-?\d+$/.test(parts[0]) || !/^[1-9]\d*$/.test(parts[1])) return null;
    number = Number(parts[0]) / Number(parts[1]) * 100;
    if (number === 0 && BigInt(parts[0]) !== 0n) return null;
  } else {
    if (typeof value !== 'string' || !/^-?\d+$/.test(value)) return null;
    number = Number(value);
  }
  return Number.isFinite(number) ? number : null;
}
/** Only plot actual returned values. No interpolated points or inferred feasibility. */
export function graphPoints(result: ReverseResult, metric: string) {
  return (result.evaluations ?? []).flatMap(point => {
    const value = point.metrics?.[metric];
    const y = numericMetric(value, metric);
    return y === null || !/^-?\d+$/.test(point.value) ? [] : [{ ...point, y, exact: exactValue(value) }];
  });
}
