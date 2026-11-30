const full = new Intl.NumberFormat('ko-KR');
const one = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 1 });

/** 화면에서 읽기 쉬운 금액 · 억/만 원 단위로 줄이고, 정확한 값은 full()로 함께 보여준다. */
export function compactWon(value: number) {
  const abs = Math.abs(value);
  const sign = value < 0 ? '−' : '';
  if (abs >= 1e8) return `${sign}${one.format(abs / 1e8)}억`;
  if (abs >= 1e4) return `${sign}${one.format(abs / 1e4)}만`;
  return `${sign}${full.format(abs)}원`;
}
export const fullWon = (value: number) => `${full.format(value)}원`;

/** Group exact source decimals; do not convert precise strings to binary floats. */
export function groupedDecimal(value: unknown, missing = '미산정'): string {
  if (typeof value !== 'string' && typeof value !== 'number') return missing;
  if (typeof value === 'number' && !Number.isFinite(value)) return missing;
  const raw = String(value);
  const match = /^([+−-]?)(\d+)(?:\.(\d+))?$/.exec(raw);
  if (!match) return typeof value === 'number' ? raw : missing;
  const fraction = (match[3] ?? '').replace(/0+$/, '');
  return match[1] + match[2].replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction ? '.' + fraction : '');
}
export function exactWon(value: unknown, missing = '미산정'): string {
  const raw = groupedDecimal(value, missing);
  return raw === missing ? missing : raw + '원';
}
/** Use integer arithmetic for large money, including API integer strings. */
export function displayWon(value: unknown, missing = '미산정'): string {
  if (typeof value !== 'string' && typeof value !== 'number') return missing;
  if (typeof value === 'number' && !Number.isFinite(value)) return missing;
  if (typeof value === 'number' && !Number.isInteger(value)) {
    return Math.abs(value) >= 10000 ? compactWon(value) + '원' : exactWon(value, missing);
  }
  if (!/^-?\d+$/.test(String(value))) return exactWon(value, missing);
  const integer = BigInt(String(value));
  const magnitude = integer < 0n ? -integer : integer;
  const unit = magnitude >= 100000000n ? 100000000n : magnitude >= 10000n ? 10000n : 1n;
  if (unit === 1n) return exactWon(value, missing);
  const tenths = (magnitude * 10n + unit / 2n) / unit;
  return (integer < 0n ? '−' : '') + groupedDecimal(String(tenths / 10n)) +
    (tenths % 10n ? '.' + String(tenths % 10n) : '') + (unit === 100000000n ? '억원' : '만원');
}
/** Compact presentation in a column with the fixed unit 억원. */
export function displayEok(value: unknown): string {
  if (typeof value !== 'number' || !Number.isSafeInteger(value)) return '미산정';
  const magnitude = BigInt(Math.abs(value));
  const sign = value < 0 ? '−' : '';
  if (magnitude > 0n && magnitude < 1000000n) return value < 0 ? '−0.01 초과(음수)' : '0.01 미만';
  const hundredths = (magnitude + 500000n) / 1000000n;
  return sign + groupedDecimal(String(hundredths / 100n)) +
    (hundredths % 100n ? '.' + String(hundredths % 100n).padStart(2, '0').replace(/0+$/, '') : '');
}
