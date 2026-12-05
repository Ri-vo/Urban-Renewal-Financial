import { z } from 'zod';

export const benchmarkClassificationSchema = z.enum([
  'direct_contract_evidence',
  'supported_benchmark',
  'reference_only',
  'insufficient_data',
]);

export const costBenchmarkSchema = z.looseObject({
  classification: benchmarkClassificationSchema,
  evidence_status: z.string(),
  requires_user_confirmation: z.boolean().optional(),
  benchmark_version: z.string().optional(),
  selected_tier: z.string().optional(),
  selected_key: z.string().optional(),
  contract_regime: z.string().optional(),
  reference_month: z.string().optional(),
  reference_index_value: z.number().optional(),
  area_basis: z.string().optional(),
  vat_basis: z.string().optional(),
  sample_n: z.number().optional(),
  unit_rate_p25_krw_m2: z.number().nullable().optional(),
  unit_rate_p50_krw_m2: z.number().nullable().optional(),
  unit_rate_p75_krw_m2: z.number().nullable().optional(),
  p50_man_pyeong: z.number().nullable().optional(),
  total_construction_cost_krw: z.number().nullable().optional(),
  total_cost_status: z.string().optional(),
  reason: z.string().optional(),
  warnings: z.array(z.string()).default([]),
  limitations: z.array(z.string()).default([]),
});

export const durationBenchmarkSchema = z.looseObject({
  classification: benchmarkClassificationSchema,
  evidence_status: z.string(),
  requires_user_confirmation: z.boolean().optional(),
  benchmark_version: z.string().optional(),
  rule_id: z.string().nullable().optional(),
  cell_key: z.string().nullable().optional(),
  sample_n: z.number().optional(),
  p25_months: z.number().nullable().optional(),
  base_months_p50: z.number().nullable().optional(),
  base_months_rounded: z.number().nullable().optional(),
  p75_months: z.number().nullable().optional(),
  p90_months: z.number().nullable().optional(),
  recent_2020_2026_n: z.number().nullable().optional(),
  recent_2020_2026_p50_months: z.number().nullable().optional(),
  recent_2020_2026_p75_months: z.number().nullable().optional(),
  reason: z.string().optional(),
  warnings: z.array(z.string()).default([]),
  limitations: z.array(z.string()).default([]),
});

export const benchmarkRecommendationSchema = z.looseObject({
  benchmark_version: z.string(),
  combined_classification: benchmarkClassificationSchema,
  cost: costBenchmarkSchema,
  duration: durationBenchmarkSchema,
});

export type BenchmarkRecommendation = z.infer<typeof benchmarkRecommendationSchema>;

export const classificationLabels: Record<z.infer<typeof benchmarkClassificationSchema>, string> = {
  direct_contract_evidence: '직접 계약 공시 우선',
  supported_benchmark: '지원 벤치마크 (가정)',
  reference_only: '참고용 (경고 확인 필수)',
  insufficient_data: '적용 차단 (근거/범위 미충족)',
};

export const benchmarkWarningLabels: Record<string, string> = {
  high_rise_ge_35f_consider_p75_stress: '지상 35층 이상 고층: 임의 승수 대신 P75 스트레스 시나리오 검토 권고',
  deep_basement_ge_5f_consider_p75_stress: '지하 5층 이상 대심도: 임의 승수 대신 P75 스트레스 시나리오 검토 권고',
  limited_non_seoul_sample_n7_mostly_gyeonggi_incheon: '비서울 표본 부족(n=7, 경기·인천 편중): 참고용으로만 사용하세요.',
  missing_region_nationwide_fallback: '지역 미상으로 전국 폴백(서울 비중 70.8%)이 적용되었습니다.',
  opt_in_amended_legacy_regime_not_for_new_contracts: '2024년 이전 구계약 변경 전용 지표입니다. 신규 계약에 혼합 금지.',
  total_gfa_m2_required_for_direct_construction_cost_krw: '총연면적(total_gfa_m2)이 없어 총공사비(원)를 산출하지 못했습니다.',
  gyeonggi_transfer_caveat_redevelopment_bias_minus_5m: '경기도 재개발은 서울 기준 대비 약 -5개월 과소추정 경향 주의',
  outside_seoul_gyeonggi_unvalidated_region: '서울·경기 외 지역은 완료 표본 미검증으로 참고용(reference_only)입니다.',
};

export function formatBenchmarkWarning(code: string): string {
  if (benchmarkWarningLabels[code]) return benchmarkWarningLabels[code];
  if (code.startsWith('low_specificity_fallback:')) return `저특이도 폴백 규칙(${code.split(':')[1]}) 적용으로 참고용입니다.`;
  if (code.startsWith('recent_2020_2026_cell_sparse_n')) return `최근(2020–2026) 민감도 셀 표본이 소수(${code.slice('recent_2020_2026_cell_sparse_'.length)})입니다.`;
  return code;
}
