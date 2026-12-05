import type { ReverseResult, ReverseValue } from './reverse-contract';

export type GraphTarget = { metric: string; op: string; value: ReverseValue | string };
export const exactValue = (value: GraphTarget['value'] | undefined) => typeof value === 'object' && value ? value.numerator + '/' + value.denominator : String(value ?? '미산정');
export function numericMetric(value: GraphTarget['value'] | undefined, metric: string): number | null {
  if (value == null || typeof value === 'boolean' || ['financing_sufficient', 'maturity_unpaid', 'terminal_debt_unpaid'].includes(metric)) return null;
  let number: number;
  if (metric === 'construction_cost_coverage_ratio' || metric === 'construction_and_financing_cost_coverage_ratio') {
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

/** The API returns runs of evaluated grid points, not continuous intervals. */
export function rangeText(regions: [unknown, unknown][] | undefined, best: unknown, bounds: { lower: string; upper: string }) {
  const hit = (regions ?? []).find(([a, b]) => { try { return BigInt(String(a)) <= BigInt(String(best)) && BigInt(String(best)) <= BigInt(String(b)); } catch { return false; } });
  if (!hit) return `${best}`;
  const [a, b] = hit.map(String);
  return a === b ? a : `${a}~${b} (검색 범위 ${bounds.lower}~${bounds.upper})`;
}

/** Subtract exact integers before conversion so neighboring large values remain distinct. */
export function integerGraphPosition(value: string, lower: string, upper: string): number {
  const low = BigInt(lower), high = BigInt(upper);
  return low === high ? 0.5 : Number((BigInt(value) - low) * 1000000000n / (high - low)) / 1000000000;
}

/** Normalize exact rational values before converting to a display coordinate. */
export function ratioGraphPositions(values: string[]): number[] {
  const ratios = values.map(value => { const [n, d] = value.split('/'); return { n: BigInt(n), d: BigInt(d) }; });
  const compare = (a: typeof ratios[number], b: typeof ratios[number]) => a.n * b.d - b.n * a.d;
  const low = ratios.reduce((a, b) => compare(a, b) <= 0n ? a : b);
  const high = ratios.reduce((a, b) => compare(a, b) >= 0n ? a : b);
  const span = compare(high, low);
  return ratios.map(value => span === 0n ? 0.5 : Number(compare(value, low) * high.d * 1000000000n / (value.d * span)) / 1000000000);
}
