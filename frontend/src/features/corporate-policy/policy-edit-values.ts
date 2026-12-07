import type { PolicyCondition } from './policy-contract';

type Unit = PolicyCondition['unit'];
type Bound = NonNullable<PolicyCondition['lower']>;
export type Comparison = 'gte' | 'gt' | 'lte' | 'lt' | 'range';

export function comparisonOf(c: PolicyCondition): Comparison {
  if (c.lower && c.upper) return 'range';
  if (c.upper) return c.upper.inclusive ? 'lte' : 'lt';
  return c.lower?.inclusive === false ? 'gt' : 'gte';
}

export function changeComparison(c: PolicyCondition, comparison: Comparison): PolicyCondition {
  const fallback: Bound = { value: c.unit === 'ratio' ? '0/1' : '0', inclusive: true };
  if (comparison === 'range') return { ...c, lower: c.lower ?? { ...c.upper ?? fallback, inclusive: true },
    upper: c.upper ?? { ...c.lower ?? fallback, inclusive: true } };
  if (comparison === 'gte' || comparison === 'gt') return { ...c,
    lower: { ...(c.lower ?? c.upper ?? fallback), inclusive: comparison === 'gte' }, upper: undefined };
  return { ...c, lower: undefined, upper: { ...(c.upper ?? c.lower ?? fallback), inclusive: comparison === 'lte' } };
}

function gcd(a: bigint, b: bigint): bigint {
  a = a < 0n ? -a : a;
  while (b) [a, b] = [b, a % b];
  return a;
}

// Exact decimal when possible; otherwise an exact fraction in the display unit.
function rationalText(n: bigint, d: bigint): string {
  const divisor = gcd(n, d);
  n /= divisor; d /= divisor;
  let rest = d;
  while (rest % 2n === 0n) rest /= 2n;
  while (rest % 5n === 0n) rest /= 5n;
  if (rest !== 1n) return String(n) + '/' + String(d);
  const negative = n < 0n;
  const magnitude = negative ? -n : n;
  let remainder = magnitude % d;
  let fraction = '';
  while (remainder) {
    remainder *= 10n;
    fraction += String(remainder / d);
    remainder %= d;
  }
  return (negative ? '-' : '') + String(magnitude / d) + (fraction ? '.' + fraction : '');
}

export function editUnit(unit: Unit): string {
  return unit === 'KRW' ? '억원' : unit === 'ratio' ? '%' : '개월';
}

export function editValue(value: string, unit: Unit): string {
  if (!/^-?\d+(?:\/[1-9]\d*)?$/.test(value)) return value;
  const [n, d = '1'] = value.split('/');
  if (unit === 'KRW') return rationalText(BigInt(n), BigInt(d) * 100000000n);
  if (unit === 'ratio') return rationalText(BigInt(n) * 100n, BigInt(d));
  return rationalText(BigInt(n), BigInt(d));
}

// The wire contract accepts integers (KRW/month) or rational strings (ratio).
// Invalid, non-integral or out-of-contract input is never rounded or coerced to zero.
export function wireValue(raw: string, unit: Unit): string | null {
  const text = raw.trim();
  if (text.length > 80) return null;
  const fraction = /^(-?\d+)\/([1-9]\d*)$/.exec(text);
  const decimal = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text);
  let n: bigint, d: bigint;
  if (unit === 'ratio' && fraction) {
    n = BigInt(fraction[1]); d = BigInt(fraction[2]);
  } else if (decimal) {
    n = BigInt(decimal[2] + (decimal[3] ?? '')) * (decimal[1] ? -1n : 1n);
    d = 10n ** BigInt((decimal[3] ?? '').length);
  } else return null;
  if (unit === 'KRW') n *= 100000000n;
  else if (unit === 'ratio') d *= 100n;
  const divisor = gcd(n, d);
  n /= divisor; d /= divisor;
  const integer = /^-?(0|[1-9][0-9]{0,15})$/;
  if (unit === 'ratio') return integer.test(String(n)) && /^[1-9][0-9]{0,15}$/.test(String(d)) ? String(n) + '/' + String(d) : null;
  return d === 1n && integer.test(String(n)) ? String(n) : null;
}

export function describeCondition(c: PolicyCondition): string {
  const unit = editUnit(c.unit);
  const format = (b: Bound, side: 'lower' | 'upper') => editValue(b.value, c.unit) + unit + ' ' +
    (side === 'lower' ? (b.inclusive ? '이상' : '초과') : (b.inclusive ? '이하' : '미만'));
  return [c.lower && format(c.lower, 'lower'), c.upper && format(c.upper, 'upper')].filter(Boolean).join(' · ') || '조건 미설정';
}
