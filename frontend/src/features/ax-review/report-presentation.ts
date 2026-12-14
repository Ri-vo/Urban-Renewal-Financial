import type { AxReport, AxTable } from './live-contract';

export type ReportRow = AxTable['rows'][number];

export function numeric(value: unknown): number | undefined {
  if (typeof value !== 'number' && (typeof value !== 'string' || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value.trim()))) return;
  const number = Number(value);
  return Number.isFinite(number) ? number : undefined;
}

export function displayNumber(value: unknown, unit: unknown, field?: unknown): string | undefined {
  const number = numeric(value);
  if (number === undefined) return;
  const format = (scale: number, precision: number, suffix: string) => {
    const scaled = number / scale;
    const options = scaled !== 0 && Math.abs(scaled) < 0.5 * 10 ** -precision
      ? { maximumSignificantDigits: 3 }
      : { maximumFractionDigits: precision };
    return scaled.toLocaleString('ko-KR', options) + suffix;
  };
  switch (unit) {
    case 'KRW':
      if (field === 'price_krw' || Math.abs(number) >= 1e8) return format(1e8, field === 'price_krw' ? 2 : 1, '억 원');
      return Math.abs(number) >= 1e4 ? format(1e4, 1, '만 원') : format(1, 0, '원');
    case 'KRW_100M': return format(1e8, field === 'price_krw' ? 2 : 1, '억 원');
    case 'KRW/m2': return format(1, 0, '원/㎡');
    case 'm2': return format(1, field === 'exclusive_m2' ? 1 : 0, '㎡');
    case 'units': return format(1, 0, '세대');
    case 'months': return format(1, 1, '개월');
    case 'month':
      return field === 'base_months_p50' ? format(1, 1, '개월') : format(1, 0, '월차');
    case 'ratio': return format(0.01, 2, '%');
    case 'annual_percent': return format(1, 2, '%');
    case 'percent': return format(1, 1, '%');
    case 'count': return format(1, 0, '건');
  }
}

export const cellUnits: Record<string, string> = {
  price_krw: 'KRW', exclusive_m2: 'm2', total_gfa_m2: 'm2', rate_percent: 'annual_percent',
  public_sale_units: 'units', sample_n: 'count', old_count: 'count', new_count: 'count',
  area_min_m2: 'm2', area_max_exclusive_m2: 'm2', old_median_krw: 'KRW', new_median_krw: 'KRW',
  median_difference_krw: 'KRW', median_difference_pct: 'percent',
  adj_2026_10_krw_m2: 'KRW/m2', base_months_p50: 'month',
};

export function indicator(label: string, row?: ReportRow, calculation = false) {
  const status = row?.status ?? row?.state;
  const origin = row?.value_origin ?? row?.evidence_status ?? row?.classification ?? status;
  const raw = row?.value;
  const tag = status === 'stale' ? '재확인 필요' :
    origin === 'assumed' || origin === 'explicit_user_scenario' ? '가정' :
      origin === 'reference_only' || status === 'reference_only' || row?.scope === 'reference_not_adopted' ? '참고' : undefined;
  const missing = status === 'not_applicable' ? '해당 없음' :
    status === 'unsupported' ? '지원 범위 외' : calculation ? '미산정' : '미확인';
  const usable = (typeof raw === 'number' || typeof raw === 'string') && raw !== '' &&
    status !== 'not_applicable' && status !== 'unsupported';
  const value = usable ? displayNumber(raw, row?.unit, row?.metric ?? row?.field) ?? String(raw) : missing;
  const source = row?.source ?? row?.source_family ?? row?.source_ref;
  const note = [row?.display_scope, typeof source === 'string' ? source : undefined,
    row?.observation_date ?? row?.reference_date ?? row?.source_date,
    displayNumber(row?.sample_n, 'count'), row?.display_reason, row?.display_definition].filter(part => typeof part === 'string' && part).join(' · ');
  return { label, value: tag ? value + ' · ' + tag : value, note, badge: tag };
}

export function reviewSummary(report: AxReport) {
  const findings = report.tables.find(table => table.id === 'review_highlights')?.rows ?? [];
  const checks = report.tables.find(table => table.id === 'priority_checks')?.rows ?? [];
  return {
    findings: findings.slice(0, 4).map(row => {
      const item = indicator(String(row.display_label ?? row.label ?? '확인 수치'), row);
      return [item.label + ' ' + item.value, item.note].filter(Boolean).join(' · ');
    }),
    checks: checks.slice(0, 5).map(row => [row.display_action, row.display_limitation]
      .filter(part => typeof part === 'string').join(' · ')).filter(Boolean),
  };
}
