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

function decimalNumber(value: number): string {
  const raw = String(value);
  const match = /^(-?)(\d+)(?:\.(\d+))?e([+-]?\d+)$/i.exec(raw);
  if (!match) return raw;
  const digits = match[2] + (match[3] ?? '');
  const point = match[2].length + Number(match[4]);
  return match[1] + (point <= 0 ? '0.' + '0'.repeat(-point) + digits
    : point >= digits.length ? digits + '0'.repeat(point - digits.length)
    : digits.slice(0, point) + '.' + digits.slice(point));
}

/** Group exact source decimals; do not convert precise strings to binary floats. */
export function groupedDecimal(value: unknown, missing = '미산정'): string {
  if (typeof value !== 'string' && typeof value !== 'number') return missing;
  if (typeof value === 'number' && !Number.isFinite(value)) return missing;
  const raw = typeof value === 'number' ? decimalNumber(value) : String(value);
  const match = /^([+−-]?)(\d+)(?:\.(\d+))?$/.exec(raw);
  if (!match) return typeof value === 'number' ? raw : missing;
  const fraction = (match[3] ?? '').replace(/0+$/, '');
  const whole = match[2].replace(/^0+(?=\d)/, '');
  const sign = /^0+$/.test(whole) && !fraction ? '' : match[1] === '+' ? '' : match[1];
  return sign + whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction ? '.' + fraction : '');
}
export function exactWon(value: unknown, missing = '미산정'): string {
  const grouped = groupedDecimal(value, missing);
  if (grouped === missing) return missing;
  const source = typeof value === 'number' ? decimalNumber(value) : String(value);
  const fraction = /\.(\d+)$/.exec(source)?.[1];
  return (fraction ? grouped.replace(/\.\d+$/, '') + '.' + fraction : grouped) + '원';
}
/** Use integer arithmetic for large money, including API integer strings. */
export function displayWon(value: unknown, missing = '미산정'): string {
  if (typeof value !== 'string' && typeof value !== 'number') return missing;
  if (typeof value === 'number' && !Number.isFinite(value)) return missing;
  const raw = typeof value === 'number' ? decimalNumber(value) : String(value);
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(raw);
  if (!match) return exactWon(value, missing);
  const fraction = match[3] ?? '';
  const scale = 10n ** BigInt(fraction.length);
  const magnitude = BigInt(match[2] + fraction);
  const unit = magnitude >= 100000000n * scale ? 100000000n : magnitude >= 10000n * scale ? 10000n : 1n;
  if (unit === 1n) return groupedDecimal(value, missing) + '원';
  const divisor = unit * scale;
  const tenths = (magnitude * 10n + divisor / 2n) / divisor;
  return (match[1] && magnitude ? '−' : '') + groupedDecimal(String(tenths / 10n)) +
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
