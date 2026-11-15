import type { ReactNode } from 'react';
import { z } from 'zod';
import { reviewState } from './state';
import type { Comparison, Session } from './contracts';

export type ComparisonView = Comparison['comparison'];

const labels = {
  revenue: '수입', cost_before_finance: '금융 전 비용', finance_cost: '금융비용',
  project_profit: '범위 내 이익', closing_cash: '최종 현금', maximum_cash_deficit: '최대 부족금액',
  peak_debt_before_repayment: '상환 전 최대 차입',
};

const monthly = [
  ['closing_cash', '현금 차이'], ['closing_debt', '차입잔액 차이'],
  ['principal_repayment', '상환 차이'], ['interest_paid', '이자 차이'],
] as const;

export function comparisonAmount(value: number | null) {
  return value === null ? '미산정' : value.toLocaleString('ko-KR');
}


const blockedReasons: Record<string, string> = {
  different_site: '두 안의 사업지가 다릅니다.',
  different_source_snapshot: '두 안의 자료 기준이 다릅니다.',
  incompatible_definition_unit_or_horizon: '두 안의 산정 정의, 단위 또는 기간이 다릅니다.',
  incompatible_periods: '두 안의 계산 기간이 다릅니다.',
  missing_financial_inputs: '비교에 필요한 금융 입력이 없습니다.',
  run_not_current: '유효한 현재 A/B 계산이 필요합니다.',
  source_not_available: '비교에 필요한 원천 자료를 확인할 수 없습니다.',
  invalid_run_binding: '두 안의 현재 계산을 확인할 수 없습니다.',
};

const area = z.union([z.number(), z.string().regex(/^\d+(?:\.\d+)?$/)]).nullable();
const quantity = z.object({
  values: z.object({ total_gfa_m2: area.optional(), construction_basis_area_m2: area.optional() }),
  evidence_status: z.enum(['observed', 'derived', 'assumed', 'unknown']).optional(),
});
const footprint = z.object({ building_footprint_m2: area });
const definitions = { total_gfa_m2: '건축연면적', explicit: '별도 입력한 공사비 기준면적' } as const;
const evidenceLabels = { observed: '관측 자료', derived: '자료에서 산출', assumed: '가정', unknown: '근거 미확인' };

type CurrentResult = ReturnType<typeof reviewState.currentResult>;

function basisDefinition(session: Session | null) {
  const basis = session?.view.request.plan.construction_basis;
  return basis === 'total_gfa_m2' || basis === 'explicit' ? basis : null;
}

function ConstructionBasis({ baseline, alternative }: { baseline: Session | null; alternative: Session | null }) {
  return <details className="comparison-basis"><summary>비교 기준 보기</summary>
    <table>
      <thead><tr><th scope="col">공사비 기준면적</th><th scope="col">기준 A</th><th scope="col">대안 B</th></tr></thead>
      <tbody>
        <tr><th scope="row">면적 정의</th>{[baseline, alternative].map((session, index) => {
          const definition = basisDefinition(session);
          return <td key={index}>{definition ? definitions[definition] : '미확인'}</td>;
        })}</tr>
        <tr><th scope="row">적용 면적 (㎡)</th>{[baseline, alternative].map((session, index) => {
          const parsed = quantity.safeParse(reviewState.currentResult(session)?.quantity);
          return <td key={index}>{parsed.data?.values.construction_basis_area_m2 ?? '미확인'}</td>;
        })}</tr>
        <tr><th scope="row">근거 상태</th>{[baseline, alternative].map((session, index) => {
          const parsed = quantity.safeParse(reviewState.currentResult(session)?.quantity);
          const status = parsed.data?.evidence_status;
          return <td key={index}>{status ? evidenceLabels[status] : '근거 미확인'}</td>;
        })}</tr>
      </tbody>
    </table>
  </details>;
}

function summaryAmount(result: CurrentResult, key: keyof typeof labels) {
  if (!result) return null;
  if (key === 'peak_debt_before_repayment') return null;
  if (key === 'closing_cash' || key === 'maximum_cash_deficit') return result[key];
  return result.economics[key];
}

function unchangedQuantity(alternative: Session | null, lastRun: Session | null, draftFootprint?: number) {
  if (!alternative || !lastRun || alternative.session_id !== lastRun.session_id) return null;
  const last = footprint.safeParse(lastRun.view.request.plan.areas).data?.building_footprint_m2;
  const applied = footprint.safeParse(alternative.view.request.plan.areas).data?.building_footprint_m2;
  if (last == null || applied == null || Number(last) !== Number(applied) ||
      Number(last) !== Number(draftFootprint ?? applied) || basisDefinition(lastRun) !== basisDefinition(alternative)) return null;
  return quantity.safeParse(reviewState.currentResult(lastRun)?.quantity).data?.values.total_gfa_m2 ?? null;
}

export function ScenarioComparison({ comparison, baseline = null, alternative = null, lastRun = null,
  baselineComparison, draftFootprint, rateChanged, recalculate, ready, onCompare, timing }: {
  comparison: ComparisonView | null;
  baseline?: Session | null;
  alternative?: Session | null;
  lastRun?: Session | null;
  baselineComparison?: ComparisonView;
  draftFootprint?: number;
  rateChanged?: boolean;
  recalculate?: ReactNode;
  ready: boolean;
  onCompare: () => void;
  timing?: ReactNode;
}) {
  const a = reviewState.currentResult(baseline);
  const b = reviewState.currentResult(alternative);
  const retainedMetrics = a && baselineComparison?.state === 'comparable' ? baselineComparison.metrics : null;
  const comparable = comparison?.state === 'comparable' ? comparison : null;
  const blocked = comparison?.state === 'not_comparable' ? comparison.reason : null;
  const basisA = basisDefinition(baseline);
  const basisB = basisDefinition(alternative);
  const basisBlocked = blocked === 'incompatible_definition_unit_or_horizon';
  const basisMismatch = basisBlocked && basisA !== null && basisB !== null && basisA !== basisB;
  const retainedGfa = rateChanged ? unchangedQuantity(alternative, lastRun, draftFootprint) : null;

  return <section className="card" aria-labelledby="scenario-comparison-heading">
    <h2 id="scenario-comparison-heading">기준 A와 대안 B</h2>
    <p>차이 = 대안 − 기준 · 동일 사업지 / 기준일 / 단위 / 회계 범위만 비교</p>
    <button disabled={!ready} onClick={onCompare}>현재 대안으로 A/B 비교</button>
    {rateChanged && <div className="comparison-status">
      <p className="bad" role="status">B안 금리가 바뀌었습니다.</p>
      {recalculate}
    </div>}
    {retainedGfa !== null && !b && <p>대안 B 건축연면적 가정 · {retainedGfa} ㎡</p>}
    {blocked && !basisMismatch && <p className="bad" role="status">
      {blockedReasons[blocked] ?? '현재 자료로 두 안을 비교할 수 없습니다.'}
    </p>}
    {!rateChanged && !comparison && <p className="muted">
      {a && b ? '현재 계산으로 A/B 비교를 실행하세요.' : '유효한 현재 A/B 계산이 필요합니다.'}
    </p>}
    {(comparable || a) && <table><caption>A/B 비교 (원)</caption>
      <thead><tr>{['지표', '기준 A', '대안 B', '차이 B−A'].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
      <tbody>{Object.entries(labels).map(([key, label]) => {
        const metricKey = key as keyof typeof labels;
        const metric = comparable?.metrics[metricKey];
        const baselineMetric = metric ?? retainedMetrics?.[metricKey];
        return <tr key={key}><th scope="row">{label}</th>
          <td>{comparisonAmount(baselineMetric ? baselineMetric.baseline : summaryAmount(a, metricKey))}</td>
          <td>{comparisonAmount(metric ? metric.alternative : summaryAmount(b, metricKey))}</td>
          <td>{basisMismatch && key === 'cost_before_finance' ? <span className="bad">공사비 기준면적이 다릅니다.</span>
            : metric?.reason === 'partial_coverage' ? '미산정 · 일부 비용 범위'
            : comparisonAmount(metric?.delta ?? null)}</td></tr>;
      })}</tbody>
    </table>}
    {basisBlocked && <ConstructionBasis baseline={baseline} alternative={alternative} />}
    {comparable && <>
      <p className="muted">가정에 따른 비교 · 법적 적합성 미판정</p>
      <table><caption>월별 차이 (원)</caption>
        <thead><tr><th scope="col">월</th>{monthly.map(([key, label]) => <th scope="col" key={key}>{label}</th>)}</tr></thead>
        <tbody>{comparable.periods.map(period => <tr key={period.month}><th scope="row">{period.month}</th>
          {monthly.map(([key]) => <td key={key}>{comparisonAmount(period.metrics[key].delta)}</td>)}</tr>)}</tbody>
      </table>
      <p className="muted">변경 입력 · {comparable.changed_input_paths.join(', ')}</p>
    </>}
    {timing}
  </section>;
}
