import type { AxReport, AxTable } from './live-contract';

export type ReportRow = AxTable['rows'][number];

export function numeric(value: unknown): number | undefined {
  if (typeof value !== 'number' && (typeof value !== 'string' || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value.trim()))) return;
  const number = Number(value);
  return Number.isFinite(number) ? number : undefined;
}

// Exact rational wire values are converted only for presentation.
export function reportNumeric(value: unknown): number | undefined {
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    const fraction = value as Record<string, unknown>;
    const numerator = numeric(fraction.numerator), denominator = numeric(fraction.denominator);
    if (numerator === undefined || denominator === undefined || denominator === 0) return;
    const quotient = numerator / denominator;
    return Number.isFinite(quotient) ? quotient : undefined;
  }
  return numeric(value);
}

export function displayNumber(value: unknown, unit: unknown, field?: unknown): string | undefined {
  const number = reportNumeric(value);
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
    case 'KRW_per_member': return format(1, 0, '원/인');
    case 'KRW/m2': return format(1, 0, '원/㎡');
    case 'm': return format(1, 0, 'm');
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

// Primary-view columns only; full and explicitly requested tables retain their original columns.
const primaryColumns: Record<string, [string, string][]> = {
  market_transactions: [['name', '단지'], ['date', '거래일'], ['exclusive_m2', '전용면적'], ['price_krw', '거래가격'], ['distance_m', '거리']],
  market_age_area: [['area_min_m2', '면적 하한'], ['area_max_exclusive_m2', '상한 미만'], ['old_median_krw', '노후 중앙값'], ['new_median_krw', '신축 중앙값'], ['median_difference_krw', '차액']],
  market_area_supply: [['area_min_m2', '면적 하한'], ['area_max_exclusive_m2', '상한 미만'], ['source', '공고'], ['public_sale_units', '공급 물량'], ['advertised_max_price_range_krw', '공고 최고가 범위']],
  contract_benchmark_cohort: [['project_name', '사업지'], ['district', '지역'], ['total_gfa_m2', '총연면적'], ['adj_2026_10_krw_m2', '보정 단가'], ['price_reference_date', '가격 기준일'], ['source_url', '출처']],
  contract_cost_cases: [['project_name', '사업지'], ['district', '지역'], ['total_gfa_m2', '총연면적'], ['adj_2026_10_krw_m2', '보정 단가'], ['price_reference_date', '가격 기준일'], ['source_url', '출처']],
};
export function reportPrimaryColumns(table: AxTable) {
  const selected = primaryColumns[table.id]?.filter(([key]) => table.rows.some(row => row[key] != null))
    .map(([key, label]) => ({ key, label }));
  if (!selected?.length) return undefined;
  // Keep material row-level qualifications visible.
  const qualifications = (table.display_columns ?? []).filter(column =>
    ['display_status', 'display_reason', 'display_scope', 'display_limitation', 'evidence_status'].includes(column.key) &&
    table.rows.some(row => row[column.key] != null));
  return [...selected, ...qualifications];
}

export function constructionAreaNote(row: ReportRow): string | undefined {
  if (row.field !== 'total_construction_cost_krw' || row.value == null) return;
  const area = displayNumber(row.total_gfa_m2, 'm2');
  const detail = row.area_evidence as Record<string, unknown> | undefined;
  const proxy = row.expected_cost_proxy as Record<string, unknown> | undefined;
  const basis = detail?.basis === 'reference_median' ? '유사사업 세대당 연면적 중앙값' :
    detail?.basis === 'standard_scenario' ? '표준 세대당 연면적 가정' :
    detail?.basis === 'existing_plan_total_gfa' ? '개발계획 기준' : undefined;
  return [area ? '총연면적 ' + area + ' 기준' : undefined, basis,
    proxy?.basis === 'national_residential_construction_proxy' ? '전국 주거용 공사비 참고' : undefined]
    .filter(Boolean).join(' · ') || undefined;
}

export function comparisonNumber(value: unknown, unit: unknown): string {
  if (value == null) return '미산정';
   return displayNumber(value, unit === 'KRW' ? 'KRW_100M' : unit) ??
    (typeof value === 'string' || typeof value === 'number' ? String(value) : typeof value === 'boolean' ? (value ? '예' : '아니요') : '미산정');
}

export const cellUnits: Record<string, string> = {
  price_krw: 'KRW', exclusive_m2: 'm2', total_gfa_m2: 'm2', rate_percent: 'annual_percent',
  public_sale_units: 'units', sample_n: 'count', old_count: 'count', new_count: 'count',
  distance_m: 'm', area_min_m2: 'm2', area_max_exclusive_m2: 'm2', old_median_krw: 'KRW', new_median_krw: 'KRW',
  median_difference_krw: 'KRW', median_difference_pct: 'percent',
  adj_2026_10_krw_m2: 'KRW/m2', base_months_p50: 'month',
};

const INTERNAL_TOKEN_LABELS: Record<string, string> = {
  observed: '관측 자료', calculated: '산정값', assumed: '가정값', reference_only: '참고 자료',
  explicit_user_scenario: '사용자 지정 가정', unavailable: '자료 부족',
  not_applicable: '해당 없음', not_executed: '미실행',
  ax_default_scenario: '기본 민감도 시나리오',
  ax_default_largest_volume_row_10_percent_decrease: '최대 물량 주택형 분양가 -10% 가정',
  'standard-economic-reference-1': '표준 경제성 검토 기준',
  bounded_exhaustive_grid: '제한 범위 격자 탐색',
  analytical_compensation: '해석적 보전 산정',
  missing_baseline_inputs: '기준 사업수지 입력 부족',
  risk_baseline_not_calculable: '기준 사업수지 산정 불가',
  incomplete_budget: '탐색 시간 한도 초과',
  candidate_budget_exhausted: '후보 평가 시간 한도 초과',
  execution_budget_exhausted: '실행 시간 한도 초과',
  eligible_current_run_required: '현재 조건의 유효한 사업수지 계산 필요',
  eligible_finance_result_required: '유효한 사업수지 계산 결과 부족',
  no_feasible_candidate: '탐색 범위 내 충족 후보 없음',
};

const INTERNAL_RULE_RE = /^(?:urf-[a-z0-9-]+:|p33-data-[a-z0-9-]+|[a-f0-9]{64})$/i;

export function humanToken(value: string): string {
  const trimmed = value.trim();
  if (INTERNAL_TOKEN_LABELS[trimmed]) return INTERNAL_TOKEN_LABELS[trimmed];
  if (trimmed.startsWith('urf-r3-')) return '도급 벤치마크 기준';
  if (INTERNAL_RULE_RE.test(trimmed)) return '공식 참고 자료';
  return trimmed;
}

export function humanSource(value: unknown): string | undefined {
  if (typeof value !== 'string' || !value.trim()) return undefined;
  const trimmed = value.trim();
  if (/^https?:\/\//i.test(trimmed)) {
    return trimmed.includes('dart.fss.or.kr') ? 'DART 공시' : '공시 원문';
  }
  return humanToken(trimmed);
}

export function indicator(label: string, row?: ReportRow, calculation = false) {
  const status = row?.status ?? row?.state;
  const origin = row?.value_origin ?? row?.evidence_status ?? row?.classification ?? status;
  const raw = row?.value;
  const expected = row?.scope === 'expected_report';
  const tag = status === 'stale' ? '재확인 필요' :
    expected && origin === 'assumed' && raw != null ? '예상' :
    origin === 'assumed' || origin === 'explicit_user_scenario' ? '가정' :
      origin === 'reference_only' || status === 'reference_only' || row?.scope === 'reference_not_adopted' ? '참고' : undefined;
  const missing = status === 'not_applicable' ? '해당 없음' :
    status === 'unsupported' ? '지원 범위 외' : calculation ? '미산정' : '미확인';
  const usable = (typeof raw === 'number' || typeof raw === 'string') && raw !== '' &&
    status !== 'not_applicable' && status !== 'unsupported';
  const value = usable ? displayNumber(raw, row?.unit, row?.metric ?? row?.field) ?? String(raw) : missing;
  const source = humanSource(row?.source ?? row?.source_family ?? row?.source_ref);
  const definitions: Record<string, string> = {
    cost_before_finance: '도급계약액·전체 사업비와 구분',
    revenue: '실제 계약 실적·총사업 수입과 구분',
    scoped_margin_after_finance: '전체 사업이익과 구분',
    maximum_cash_deficit: '월별 자금수지 기준 · 확정 조달액 아님',
  };
  const definition = typeof row?.metric === 'string' ? definitions[row.metric] ?? row.display_definition : row?.display_definition;
  const note = [row?.display_scope === '현재 검토 조건(기준안)' ? undefined : row?.display_scope, source,
    row?.observation_date ?? row?.reference_date ?? row?.source_date,
    displayNumber(row?.sample_n, 'count'),
    !usable && row?.display_reason === '상세 근거 및 산정 제한 확인 필요' ? undefined : row?.display_reason, definition].filter(part => typeof part === 'string' && part).join(' · ');
  return { label, value: expected ? (tag === '예상' && usable ? value + ' (예상)' : value) : tag ? value + ' · ' + tag : value,
    note: expected ? [source, row?.observation_date ?? row?.reference_date ?? row?.source_date].filter(Boolean).join(' · ') : note,
    badge: expected ? undefined : tag };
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
