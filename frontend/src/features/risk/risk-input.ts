import type { RiskVariable } from './risk-contract';

export type InputMode = 'absolute' | 'percent' | 'basis_points';

function decimal(text: string, allowExponent = false) {
  const pattern = allowExponent ? /^([+-]?)(\d*)(?:\.(\d*))?(?:e([+-]?\d{1,2}))?$/i :
    /^([+-]?)(\d*)(?:\.(\d*))?$/;
  const parts = pattern.exec(text);
  if (!parts || (!parts[2] && !parts[3]) || text.length > 32) return null;
  const [, sign, whole, fraction = '', exponent = '0'] = parts;
  const scale = fraction.length - Number(exponent);
  if (Math.abs(scale) > 8) return null;
  const units = BigInt((sign === '-' ? '-' : '') + whole + fraction);
  return scale < 0 ? { units: units * 10n ** BigInt(-scale), scale: 0 } : { units, scale };
}

function renderDecimal(units: bigint, scale: number) {
  const sign = units < 0n ? '-' : '';
  const digits = String(units < 0n ? -units : units).padStart(scale + 1, '0');
  if (scale === 0) return sign + digits;
  const fraction = digits.slice(-scale).replace(/0+$/, '');
  return sign + digits.slice(0, -scale) + (fraction ? '.' + fraction : '');
}

export function riskChange(original: number | string, value: number | string) {
  const a = decimal(String(original).trim(), true);
  const b = decimal(String(value).trim(), true);
  if (!a || !b) return null;
  const scale = Math.max(a.scale, b.scale);
  return renderDecimal(b.units * 10n ** BigInt(scale - b.scale) - a.units * 10n ** BigInt(scale - a.scale), scale);
}

export function riskValues(raw: string, variable: RiskVariable, mode: InputMode, baseline: number | string, unit?: string) {
  const conditions = raw.split(/[,\n]/).map(item => item.trim());
  const base = decimal(String(baseline).trim(), true);
  if (!base || conditions.length > 64 || (mode !== 'absolute' &&
      mode !== (variable === 'interest_rate' ? 'basis_points' : 'percent'))) return null;
  const values: (number | string)[] = [];
  for (const condition of conditions) {
    const input = decimal(condition);
    if (!input) return null;
    let { units, scale } = input;
    if (mode === 'percent') {
      const divisor = 10n ** BigInt(scale + 2);
      units = base.units * (divisor + units);
      scale += base.scale + 2;
    } else if (mode === 'basis_points') {
      units += base.units * 10n ** BigInt(scale);
    }
    const adjusted = renderDecimal(units, scale);
    if (units < 0n) return null;
    // An explicit construction total is whole KRW like the other integer axes; it is never rounded.
    if (variable === 'construction_cost' && unit !== 'KRW') {
      const precision = decimal(adjusted);
      if (!precision || adjusted.replace('.', '').replace(/^0+/, '').length > 24) return null;
      values.push(adjusted);
    } else {
      const integer = Number(adjusted);
      if (adjusted.includes('.') || !Number.isSafeInteger(integer)) return null;
      values.push(integer);
    }
  }
  return values;
}
