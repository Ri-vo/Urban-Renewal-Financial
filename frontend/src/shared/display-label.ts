/**
 * 원자료 분류값 앞의 순번 표기("1)재개발", "6)관리처분인가")를 화면 표시에서만 뗀다.
 * 저장·필터 값은 원문 그대로 두고, 사람이 읽는 문자열에만 쓴다.
 */
export function displayLabel(value: string | null | undefined): string | undefined {
  if (value == null) return undefined;
  const text = String(value).replace(/^\s*\d+\)\s*/, '').trim();
  return text || undefined;
}
