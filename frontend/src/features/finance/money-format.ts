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
