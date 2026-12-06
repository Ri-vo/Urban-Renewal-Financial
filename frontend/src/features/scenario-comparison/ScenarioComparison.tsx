import type { ReactNode } from 'react';
import { z } from 'zod';
import { reviewState } from '../../state';
import type { Comparison, Session } from '../../contracts';
import { CashFlowChart } from '../finance/CashFlowChart';
import { fundingSummary, semanticReasonText } from '../finance/FinanceResults';

export type ComparisonView = Comparison['comparison'];

const labels = {
  revenue: '일반분양 수입', cost_before_finance: '직접공사비', finance_cost: '금융비용',
  scoped_margin_before_finance: '금융 전 부분 수지', scoped_margin_after_finance: '금융 후 부분 수지',
  additional_funding_required: '추가 조달 필요액', remaining_funds: '범위 내 잔여 자금',
  pre_financing_max_cash_shortfall: '금융 전 최대 누적 부족액',
  closing_cash: '기말 현금잔액', maximum_cash_deficit: '최대 월말 부족액',
  interest_paid: '누적 지급 이자',
};

const monthly = [
  ['closing_cash', '현금 차이'], ['interest_paid', '이자 차이'], ['fees_paid', '수수료 차이'],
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
  run_not_current: '유효한 현재 비교에 사용할 산정 결과가 필요합니다.',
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
    <div className="evidence-table"><table>
      <thead><tr><th scope="col">공사비 기준면적</th><th scope="col">기준안</th><th scope="col">수정안</th></tr></thead>
      <tbody>
        <tr><th scope="row">면적 정의</th>{[baseline, alternative].map((session, index) => {
          const definition = basisDefinition(session);
          return <td key={index}>{definition ? definitions[definition] : '미확인'}</td>;
        })}</tr>
        <tr><th scope="row">적용 면적 (㎡)</th>{[baseline, alternative].map((session, index) => {
          const parsed = quantity.safeParse((reviewState.currentResult(session) ?? reviewState.currentScopedResult(session))?.quantity);
          return <td key={index}>{parsed.data?.values.construction_basis_area_m2 ?? '미확인'}</td>;
        })}</tr>
        <tr><th scope="row">근거 상태</th>{[baseline, alternative].map((session, index) => {
          const parsed = quantity.safeParse((reviewState.currentResult(session) ?? reviewState.currentScopedResult(session))?.quantity);
          const status = parsed.data?.evidence_status;
          return <td key={index}>{status ? evidenceLabels[status] : '근거 미확인'}</td>;
        })}</tr>
      </tbody>
    </table></div>
  </details>;
}

function summaryAmount(result: CurrentResult, key: keyof typeof labels) {
  if (!result) return null;
  if (key === 'interest_paid') return fundingSummary(result.periods).paidInterest;
  if (key === 'pre_financing_max_cash_shortfall') return result.pre_financing_summary?.maximum_cash_shortfall ?? null;
  if (key === 'closing_cash' || key === 'maximum_cash_deficit') return result[key];
  return result.economics[key];
}

type Comparable = Extract<ComparisonView, { state: 'comparable' }>;
const briefMetrics = ['interest_paid', 'maximum_cash_deficit', 'closing_cash'] as const;

export function ComparisonSummary({ comparison, a, b, brief = false, basisMismatch = false }: {
  comparison: Comparable | null;
  a: CurrentResult;
  b: CurrentResult;
  brief?: boolean;
  basisMismatch?: boolean;
}) {
  if (!a && !b && !comparison) return null;
  const keys = brief ? briefMetrics : Object.keys(labels) as (keyof typeof labels)[];
  return <div className="evidence-table"><table><caption>{brief ? '판단에 사용한 기준안과 수정안의 사업수지 (원)' : '기준안과 수정안 비교 (원)'}</caption>
    <thead><tr>{['지표', '기준안', '수정안', '차이 (수정안 − 기준안)'].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
    <tbody>{keys.map(key => {
      const serverKey = key === 'interest_paid' ? null : key;
      const metric = serverKey ? comparison?.metrics[serverKey] : null;
      // #295: a suppressed delta keeps each run's own value from the server; the delta stays 미산정.
      const own = serverKey && metric?.reason ? comparison?.independent_values : null;
      const baseline = metric ? metric.baseline ?? (serverKey && own?.baseline[serverKey]) ?? null : summaryAmount(a, key);
      const alternative = metric ? metric.alternative ?? (serverKey && own?.alternative[serverKey]) ?? null : summaryAmount(b, key);
      const delta = key === 'interest_paid' && comparison && baseline !== null && alternative !== null
        ? alternative - baseline : metric?.delta ?? null;
      return <tr key={key}><th scope="row">{labels[key]}</th>
        <td>{comparisonAmount(baseline)}</td><td>{comparisonAmount(alternative)}</td>
        <td>{basisMismatch && key === 'cost_before_finance' ? <span className="bad">공사비 기준면적이 다릅니다.</span>
          : metric?.reason === 'partial_coverage' ? '미산정 · 일부 비용 범위'
          : metric?.reason ? '미산정 · 필수 값 미확인' : comparisonAmount(delta)}</td></tr>;
    })}</tbody>
  </table></div>;
}

function runStatus(session: Session | null, previousRun?: Session | null) {
  const scoped = reviewState.currentScopedResult(session);
  if (scoped) return '현재 입력으로 범위 지표 산출' + (scoped.semantic_reason ? ' · ' + semanticReasonText(scoped.semantic_reason) : '');
  const result = reviewState.currentResult(session);
  if (result) return '현재 조건으로 계산 완료 · 부분 검토 범위';
  if (!session) return '실행 전';
  if (session.view.calculation_state === 'calculating') return '계산 중';
  if (session.view.calculation_error) return '계산 오류 · 다시 계산하세요';
  if (session.view.result?.status === 'blocked_missing_inputs') return '필수 입력 부족 · 입력을 확인하세요';
  if (previousRun?.session_id === session.session_id) return '이전 결과 만료 · 상단에서 현재 조건으로 재산정하세요';
  return '현재 결과 미산정 · 상단에서 산정(또는 재산정)을 실행하세요';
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
  draftFootprint, rateChanged, recalculate, ready, onCompare, calculating, onInputs, baselineConfigured = false }: {
  comparison: ComparisonView | null;
  baseline?: Session | null;
  alternative?: Session | null;
  lastRun?: Session | null;
  draftFootprint?: number;
  rateChanged?: boolean;
  recalculate?: ReactNode;
  ready: boolean;
  onCompare: () => void;
  onInputs?: () => void;
  calculating?: boolean;
  baselineConfigured?: boolean;
}) {
  const a = reviewState.currentResult(baseline);
  const b = reviewState.currentResult(alternative);
  // #295: a current partial run (scoped metrics) can be compared; stale/error runs still cannot.
  const hasA = !!(a || reviewState.currentScopedResult(baseline));
  const hasB = !!(b || reviewState.currentScopedResult(alternative));
  const comparable = hasA && hasB && comparison?.state === 'comparable' ? comparison : null;
  const blocked = comparison?.state === 'not_comparable' ? comparison.reason : null;
  const basisA = basisDefinition(baseline);
  const basisB = basisDefinition(alternative);
  const basisBlocked = blocked === 'incompatible_definition_unit_or_horizon';
  const basisMismatch = basisBlocked && basisA !== null && basisB !== null && basisA !== basisB;
  const includesPlanChange = comparable?.changed_input_paths.some(path => path !== 'plan.version' && (path === 'plan' || path.startsWith('plan.') || path.startsWith('/plan'))) ?? false;
  const retainedGfa = rateChanged ? unchangedQuantity(alternative, lastRun, draftFootprint) : null;

  return <section className="card" aria-labelledby="scenario-comparison-heading">
    <h2 id="scenario-comparison-heading" tabIndex={-1}>{includesPlanChange ? '개발안 비교' : '자금조달 조건 비교'}</h2>
    <p>{includesPlanChange ? '개발안 물량 변경을 포함한 개발안 비교입니다.' : '동일 사업지의 자금조달 조건을 비교합니다. 개발안 물량 변경 여부는 계산 후 변경 입력에서 확인하세요.'} 차이 = 수정안 − 기준안 · 동일 기준일·단위·회계 범위만 비교합니다.</p>
    <section className="run-validity" aria-labelledby="run-validity-heading">
      <h3 id="run-validity-heading" tabIndex={-1}>계산 결과 유효성</h3>
      <dl><div><dt>기준안</dt><dd>{baseline ? runStatus(baseline) : baselineConfigured ? '기준 입력 설정됨 · 비교 실행 시 산정' : '기준안 미설정 · 상단의 ‘현재 조건을 기준안으로 설정’으로 지정하세요'}</dd></div>
        <div><dt>수정안</dt><dd>{calculating ? '계산 중' : runStatus(alternative, lastRun)}</dd></div></dl>
      {alternative && !hasB && !rateChanged && !calculating && <a href="#finance-inputs" onClick={onInputs ? event => { event.preventDefault(); onInputs(); } : undefined}>입력 및 재산정</a>}
    </section>
    <button disabled={!ready} onClick={onCompare}>기준안과 수정안 비교하기</button>
    {rateChanged && <div className="comparison-status">
      <p className="bad" role="status">수정안 금리가 바뀌었습니다.</p>
      {recalculate}
    </div>}
    {retainedGfa !== null && !b && <p>수정안 건축연면적 가정 · {retainedGfa} ㎡</p>}
    {blocked && !basisMismatch && <p className="bad" role="status">
      {blockedReasons[blocked] ?? '산정 기준, 기간 또는 필수 금융 입력이 맞지 않아 두 안을 비교할 수 없습니다.'}
    </p>}
    {!rateChanged && !comparison && <p className="muted">
      {hasA && hasB
        ? '현재 계산으로 기준안과 수정안 비교를 실행하세요.'
        : hasB && baselineConfigured
          ? '기준안 입력이 저장되어 있습니다. ‘기준안과 수정안 비교하기’를 누르면 기준안을 계산해 비교합니다.'
          : hasB
            ? '상단의 ‘현재 조건을 기준안으로 설정’으로 기준안을 저장한 뒤 대안을 수정해 비교하세요.'
            : '비교하려면 먼저 수정안의 사업수지를 산정(또는 재산정)하세요.'}
    </p>}
    <ComparisonSummary comparison={comparable} a={a} b={comparable ? b : null} basisMismatch={basisMismatch} />
    {basisBlocked && <ConstructionBasis baseline={baseline} alternative={alternative} />}
    {comparable && <>
      {a && b && <CashFlowChart title="기준·대안 자금수지 비교" label="기준 결과" periods={a.periods} reference={{label:"대안 결과",periods:b.periods}}/>}
      <p className="muted">가정에 따른 비교 · 법적 적합성 미판정</p>
      {comparable.periods.length ? <div className="evidence-table"><table><caption>월별 차이 (원)</caption>
        <thead><tr><th scope="col">월</th><th scope="col">기준안 월말 현금</th><th scope="col">수정안 월말 현금</th>
          {monthly.map(([key, label]) => <th scope="col" key={key}>{label}</th>)}</tr></thead>
        <tbody>{comparable.periods.map(period => <tr key={period.month}><th scope="row">{period.month}</th>
          <td>{comparisonAmount(period.metrics.closing_cash.baseline)}</td><td>{comparisonAmount(period.metrics.closing_cash.alternative)}</td>
          {monthly.map(([key]) => <td key={key}>{comparisonAmount(period.metrics[key].delta)}</td>)}</tr>)}</tbody>
      </table></div> : <p>월별 원장에 필요한 입력을 확인하세요. 표에는 두 안에서 산출된 지표의 차이를 표시합니다.</p>}
      <p className="muted">변경 입력 · {comparable.changed_input_paths.map(path => ({
        'plan.areas.building_footprint_m2': '건축면적 (계산 입력)',
        'finance.loan.annual_rate_bps': '참고 연 금리 (계산 미반영)',
        'scenario.finance.loan.annual_rate_bps': '참고 연 금리 (계산 미반영)',
        'finance.loan.facility_id': '참고 시설 식별자 (계산 미반영)',
        'finance.loan.borrower_id': '참고 차주 식별자 (계산 미반영)',
        'finance.loan.purpose': '참고 조달 목적 (계산 미반영)',
        'finance.loan.terms_note': '참고 약정 메모 (계산 미반영)',
      } as Record<string, string>)[path] ?? (path.startsWith('plan.') ? '개발안 세부 조건 (계산 입력)' : '금융·사업 가정 (계산 입력)')).filter((label, index, all) => all.indexOf(label) === index).join(', ')}</p>
      <p><a href="#decision-brief-heading">이 비교로 검토 판단 기록</a></p>
    </>}
    <p className="muted">IRR · DSCR · 모델 미지원</p>
  </section>;
}
