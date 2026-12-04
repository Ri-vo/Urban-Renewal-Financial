import type { InputHTMLAttributes } from 'react';

/** Display-only grouping. Values sent to the model remain decimal strings without separators. */
export const rawNumber = (value: string) => value.replace(/,/g, '');
export function groupNumber(value: string | number | null | undefined): string {
  const raw = rawNumber(String(value ?? ''));
  if (!/^-?\d*(?:\.\d*)?$/.test(raw)) return String(value ?? '');
  const [whole, fraction] = raw.split('.');
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction === undefined ? '' : '.' + fraction);
}
export function numericValid(value: string, { required = false, min = 0, max = Number.MAX_SAFE_INTEGER, decimals = 0 }: { required?: boolean; min?: number; max?: number; decimals?: number } = {}) {
  const raw = rawNumber(value);
  if (!raw) return !required;
  if (!/^-?\d+(?:\.\d+)?$/.test(raw)) return false;
  const fraction = raw.split('.')[1] ?? '';
  const n = Number(raw);
  return fraction.length <= decimals && Number.isFinite(n) && Number.isSafeInteger(Math.trunc(n)) && n >= min && n <= max;
}
type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'onInput' | 'onChange' | 'value' | 'defaultValue' | 'min' | 'max' | 'step'> & {
  value?: string | number; defaultValue?: string | number; min?: number; max?: number; decimals?: number; onRawChange?: (value: string) => void; formatOnly?: boolean;
};
export function GroupedNumberInput({value, defaultValue, min = 0, max = Number.MAX_SAFE_INTEGER, decimals = 0, onRawChange, required, formatOnly = false, ...props}: Props) {
  const controlled = value !== undefined;
  return <input {...props} type="text" inputMode={decimals ? 'decimal' : 'numeric'} required={required}
    {...(controlled ? {value: groupNumber(value)} : {defaultValue: groupNumber(defaultValue)})}
    onKeyDown={event => {
      const field=event.currentTarget, start=field.selectionStart, end=field.selectionEnd;
      if (start===null || start!==end) return;
      if (event.key==='Backspace' && start>0 && field.value[start-1]===',') field.setSelectionRange(start-1,start-1);
      if (event.key==='Delete' && field.value[start]===',') field.setSelectionRange(start+1,start+1);
    }}
    onInput={event => {
      const field = event.currentTarget, raw = rawNumber(field.value);
      const caret = field.selectionStart ?? field.value.length;
      const before = rawNumber(field.value.slice(0, caret)).length;
      const formatted = groupNumber(raw);
      field.value = formatted;
      let next = 0, seen = 0;
      while (next < formatted.length && seen < before) { if (formatted[next] !== ',') seen++; next++; }
      field.setSelectionRange(next, next);
      field.setCustomValidity((formatOnly || numericValid(raw, {required, min, max, decimals})) ? '' : `유효한 숫자를 입력하세요 (최소 ${min}, 소수 ${decimals}자리)`);
      onRawChange?.(raw);
    }} onChange={controlled ? () => {} : undefined}/>;
}
