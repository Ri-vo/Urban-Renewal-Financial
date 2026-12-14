import { z } from 'zod';
import { reviewState } from '../../state';
import type { Comparison, ReviewRequest, Session } from '../../contracts';
import { CashFlowChart } from '../finance/CashFlowChart';
import { fundingSummary, semanticReasonText } from '../finance/FinanceResults';
import {
  buildAssumptionDiff,
  formatComparisonDelta,
  formatComparisonEok,
  formatExactWonTooltip,
} from './comparison-diff';

export type ComparisonView = Comparison['comparison'];

const labels = {
  revenue: '일반분양 수입',
  cost_before_finance: '직접공사비',
  finance_cost: '금융비용',
  scoped_margin_before_finance: '금융 전 부분 수지',
  scoped_margin_after_finance: '금융 후 부분 수지',
  additional_funding_required: '추가 조달 필요액',
  remaining_funds: '범위 내 잔여 자금',
  pre_financing_max_cash_shortfall: '금융 전 최대 누적 부족액',
  closing_cash: '기말 현금잔액',
  maximum_cash_deficit: '최대 월말 부족액',
  interest_paid: '누적 지급 이자',
};

type MetricKey = keyof typeof labels;

const economicsVisualKeys: readonly MetricKey[] = [
  'revenue', 'cost_before_finance', 'finance_cost',
  'scoped_margin_before_finance', 'scoped_margin_after_finance',
];

const monthly = [
  ['closing_cash', '현금 증감'], ['interest_paid', '이자 증감'], ['fees_paid', '수수료 증감'],
] as const;

/** Preserved for DecisionBrief compatibility (exact KRW formatting). */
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
  values: z.object({ construction_basis_area_m2: area.optional() }),
  evidence_status: z.enum(['observed', 'derived', 'assumed', 'unknown']).optional(),
});
const definitions = { total_gfa_m2: '건축연면적', explicit: '별도 입력한 공사비 기준면적' } as const;
const evidenceLabels = { observed: '관측 자료', derived: '자료에서 산출', assumed: '가정', unknown: '근거 미확인' };

type CurrentResult = ReturnType<typeof reviewState.currentResult>;
type Comparable = Extract<ComparisonView, { state: 'comparable' }>;

function basisDefinition(session: Session | null) {
  const basis = session?.view.request.plan.construction_basis;
  return basis === 'total_gfa_m2' || basis === 'explicit' ? basis : null;
}

function ConstructionBasis({ baseline, alternative }: { baseline: Session | null; alternative: Session | null }) {
  const sides = [baseline, alternative];
  const parsed = sides.map(s => quantity.safeParse((reviewState.currentResult(s) ?? reviewState.currentScopedResult(s))?.quantity).data);
  return (
    <details className="comparison-basis pf-cmp-disclosure" open>
      <summary>공사비 기준면적 불일치 상세</summary>
      <div className="pf-cmp-table-wrap">
        <table className="pf-cmp-table">
          <thead><tr><th scope="col">공사비 기준면적</th><th scope="col">기준안</th><th scope="col">대안</th></tr></thead>
          <tbody>
            <tr><th scope="row">면적 정의</th>{sides.map((s, i) => { const d = basisDefinition(s); return <td key={i}>{d ? definitions[d] : '미확인'}</td>; })}</tr>
            <tr><th scope="row">적용 면적 (㎡)</th>{parsed.map((p, i) => <td key={i}>{p?.values.construction_basis_area_m2 ?? '미확인'}</td>)}</tr>
            <tr><th scope="row">근거 상태</th>{parsed.map((p, i) => <td key={i}>{p?.evidence_status ? evidenceLabels[p.evidence_status] : '근거 미확인'}</td>)}</tr>
          </tbody>
        </table>
      </div>
    </details>
  );
}

function summaryAmount(result: CurrentResult, key: MetricKey) {
  if (!result) return null;
  if (key === 'interest_paid') return fundingSummary(result.periods).paidInterest;
  if (key === 'pre_financing_max_cash_shortfall') return result.pre_financing_summary?.maximum_cash_shortfall ?? null;
  if (key === 'closing_cash' || key === 'maximum_cash_deficit') return result[key];
  return result.economics[key];
}

function resolveMetric(key: MetricKey, comparison: Comparable | null, a: CurrentResult, b: CurrentResult) {
  const serverKey = key === 'interest_paid' ? null : key;
  const metric = serverKey ? comparison?.metrics[serverKey] : null;
  // #295: a suppressed delta keeps each run's own value from the server; the delta stays null.
  const own = serverKey && metric?.reason ? comparison?.independent_values : null;
  const baseline = metric ? metric.baseline ?? (serverKey && own?.baseline[serverKey]) ?? null : summaryAmount(a, key);
  const alternative = metric ? metric.alternative ?? (serverKey && own?.alternative[serverKey]) ?? null : summaryAmount(b, key);
  const interestReason = key === 'interest_paid' && comparison
    ? comparison.metrics.finance_cost.reason ?? (comparison.periods.length === 0
      ? comparison.metrics.closing_cash.reason ?? 'missing_or_invalid_numeric_value'
      : comparison.periods.find(period => period.metrics.interest_paid.reason)?.metrics.interest_paid.reason ?? null)
    : null;
  const reason = metric?.reason ?? interestReason ?? (key === 'interest_paid' && comparison && (baseline === null || alternative === null) ? 'missing_or_invalid_numeric_value' : null);
  const delta = key === 'interest_paid' && comparison && !reason && baseline !== null && alternative !== null
    ? alternative - baseline : metric?.delta ?? null;
  return { key, label: labels[key], baseline, alternative, delta, reason };
}

const suppressionTooltip = (reason: string | null, key?: MetricKey) => {
  if (reason === 'partial_coverage') return '일부 비용 범위만 산정되어 증감을 표시하지 않습니다.';
  if (reason === 'baseline_period_unknown') return '기준안 사업기간 미확인';
  if (reason === 'alternative_period_unknown') return '대안 사업기간 미확인';
  if (reason === 'incompatible_periods') return '사업기간 불일치로 월별 비교 제외';
  if (reason === 'incompatible_construction_cost_basis') return '공사비 산정 기준 불일치';
  if (reason === 'incompatible_revenue_scope' || reason === 'incompatible_budget_scope') return '수입·비용 산정 범위 불일치';
  if (reason === 'incompatible_financing_basis') return '금융비용 산정 기준 불일치';
  if (reason === 'missing_or_invalid_numeric_value' && key === 'finance_cost') return '금융비용 미확인';
  return '필수 값 미확인으로 증감을 산정할 수 없습니다.';
};

const briefSuppressionText = (reason: string | null) => {
  if (reason === 'partial_coverage') return '미산정 · 일부 비용 범위';
  if (reason === 'baseline_period_unknown') return '미산정 · 기준안 사업기간 미확인';
  if (reason === 'alternative_period_unknown') return '미산정 · 대안 사업기간 미확인';
  if (reason === 'incompatible_periods') return '미산정 · 사업기간 불일치';
  if (reason === 'incompatible_construction_cost_basis') return '미산정 · 공사비 산정 기준 불일치';
  if (reason === 'incompatible_revenue_scope' || reason === 'incompatible_budget_scope') return '미산정 · 수입·비용 산정 범위 불일치';
  if (reason === 'incompatible_financing_basis') return '미산정 · 금융비용 산정 기준 불일치';
  return '미산정 · 필수 값 미확인';
};

const briefMetrics = ['interest_paid', 'maximum_cash_deficit', 'closing_cash'] as const;

export function ComparisonSummary({ comparison, a, b, brief = false, basisMismatch = false }: {
  comparison: Comparable | null;
  a: CurrentResult;
  b: CurrentResult;
  brief?: boolean;
  basisMismatch?: boolean;
}) {
  if (!a && !b && !comparison) return null;
  const rows = (brief ? briefMetrics : (Object.keys(labels) as MetricKey[])).map(key => resolveMetric(key, comparison, a, b));
  const hasPartial = !brief && rows.some(r => r.reason === 'partial_coverage');
  const hasMissing = !brief && rows.some(r => r.reason !== null && r.reason !== 'partial_coverage');

  return (
    <div className={brief ? 'evidence-table' : 'pf-cmp-detail-block'}>
      <div className={brief ? undefined : 'pf-cmp-table-wrap'}>
        <table className={brief ? undefined : 'pf-cmp-table'}>
          <caption>{brief ? '판단에 사용한 기준안과 대안의 사업수지 (원)' : '비교 결과 · 억 원'}</caption>
          <thead>
            <tr>
              <th scope="col">지표</th>
              <th scope="col">기준안</th>
              <th scope="col">대안</th>
              <th scope="col">{brief ? '차이 (대안 − 기준안)' : '증감'}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(row => {
              const mismatch = basisMismatch && row.key === 'cost_before_finance';
              const suppressed = row.reason !== null;
              const deltaClass = !brief && !suppressed && row.delta !== null && row.delta !== 0
                ? (row.delta > 0 ? 'pf-cmp-delta-pos' : 'pf-cmp-delta-neg') : undefined;
              return (
                <tr key={row.key}>
                  <th scope="row">{row.label}</th>
                  <td title={brief ? undefined : formatExactWonTooltip(row.baseline) ?? '미산정'}>
                    {brief ? comparisonAmount(row.baseline) : formatComparisonEok(row.baseline)}
                  </td>
                  <td title={brief ? undefined : formatExactWonTooltip(row.alternative) ?? '미산정'}>
                    {brief ? comparisonAmount(row.alternative) : formatComparisonEok(row.alternative)}
                  </td>
                  <td
                    className={deltaClass}
                    title={brief ? undefined : mismatch ? '공사비 기준면적이 달라 비교할 수 없습니다.' : suppressed ? suppressionTooltip(row.reason, row.key) : formatExactWonTooltip(row.delta, true) ?? '미산정'}
                  >
                    {mismatch ? <span className="bad">{brief ? '공사비 기준면적이 다릅니다.' : '기준면적 불일치'}</span>
                      : suppressed ? (brief ? briefSuppressionText(row.reason) : <span className="pf-cmp-dash" aria-label={suppressionTooltip(row.reason, row.key)}>—</span>)
                      : (brief ? comparisonAmount(row.delta) : formatComparisonDelta(row.delta))}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {(hasPartial || hasMissing) && (
        <p className="pf-cmp-footnote">
          {hasPartial && '일부 비용 범위만 산정된 항목은 증감을 —로 표시합니다. '}
          {hasMissing && '필수 입력이 비어 있거나 한쪽만 산정된 지표는 —로 표시하며, 0원과 구분됩니다. 셀에 마우스를 올리면 원 단위 금액과 사유를 확인할 수 있습니다.'}
        </p>
      )}
    </div>
  );
}

function runStatus(session: Session | null, previousRun?: Session | null): { text: string; tone: 'ok' | 'partial' | 'warn' | 'muted' } {
  if (reviewState.currentScopedResult(session)) return { text: '부분 산정', tone: 'partial' };
  if (reviewState.currentResult(session)) return { text: '산정 완료', tone: 'ok' };
  if (!session) return { text: '실행 전', tone: 'muted' };
  if (session.view.calculation_state === 'calculating') return { text: '계산 중', tone: 'muted' };
  if (session.view.calculation_error) return { text: '산정 실패', tone: 'warn' };
  if (session.view.result?.status === 'blocked_missing_inputs') return { text: '입력 필요', tone: 'warn' };
  if (previousRun?.session_id === session.session_id) return { text: '재산정 필요', tone: 'warn' };
  return { text: '미산정', tone: 'muted' };
}

function siteDisplayName(session: Session | null, fallback?: string): string {
  if (fallback) return fallback;
  const name = session?.view.source.records?.find(row => row.site_id === session.view.mapping.site_id)?.fields.site_name?.value;
  return typeof name === 'string' && name.trim() ? name : '현재 검토 대상';
}

export interface BaselineOption {
  key: 'saved' | 'initial' | 'previous';
  label: string;
  planVersion: number;
  scenarioVersion: number;
  scopeNote: string;
}

export interface ScenarioComparisonProps {
  comparison: ComparisonView | null;
  baseline?: Session | null;
  alternative?: Session | null;
  baselineRequest?: ReviewRequest | null;
  baselineOptions?: readonly BaselineOption[];
  selectedBaselineKey?: 'saved' | 'initial' | 'previous';
  onSelectBaseline?: (key: 'saved' | 'initial' | 'previous') => void;
  lastRun?: Session | null;
  reviewLabel?: string;
  ready: boolean;
  onCompare: () => void;
  onEstablishBaseline?: () => void;
  onInputs?: () => void;
  onOpenCashflow?: () => void;
  onOpenSpatial?: () => void;
  onOpenDecision?: () => void;
  calculating?: boolean;
  baselineConfigured?: boolean;
  draftBlocked?: boolean;
}

export function ScenarioComparison({
  comparison, baseline = null, alternative = null, baselineRequest = null,
  baselineOptions, selectedBaselineKey, onSelectBaseline, lastRun = null,
  reviewLabel, ready, onCompare, onEstablishBaseline, onInputs, onOpenCashflow, onOpenSpatial, onOpenDecision,
  calculating = false, baselineConfigured = false, draftBlocked = false,
}: ScenarioComparisonProps) {
  const a = reviewState.currentResult(baseline);
  const b = reviewState.currentResult(alternative);
  const scopedA = reviewState.currentScopedResult(baseline);
  const scopedB = reviewState.currentScopedResult(alternative);
  const hasA = !!(a || scopedA);
  const hasB = !!(b || scopedB);
  const comparable = hasA && hasB && comparison?.state === 'comparable' ? comparison : null;
  const blocked = comparison?.state === 'not_comparable' ? comparison.reason : null;
  const basisA = basisDefinition(baseline), basisB = basisDefinition(alternative);
  const areaOf = (s: Session | null) =>
    quantity.safeParse((reviewState.currentResult(s) ?? reviewState.currentScopedResult(s))?.quantity).data?.values.construction_basis_area_m2 ??
    s?.view.request.plan.construction_basis_area_m2 ?? null;
  const areaA = areaOf(baseline), areaB = areaOf(alternative);
  const basisBlocked = blocked === 'incompatible_definition_unit_or_horizon';
  const basisMismatch = (basisBlocked || comparable?.metrics.cost_before_finance.reason === 'incompatible_construction_cost_basis') &&
    basisA !== null && basisB !== null && basisA !== basisB;
  const showConstructionBasis = (basisBlocked || comparable?.metrics.cost_before_finance.reason === 'incompatible_construction_cost_basis') &&
    ((basisA !== null && basisB !== null && basisA !== basisB) || (areaA !== null && areaB !== null && String(areaA) !== String(areaB)));
  const isPartialComparison = !!comparable && (
    Object.values(comparable.metrics).some(m => !!m && m.reason !== null) || comparable.periods.length === 0
  );
  const hasCashflowComparison = !!(comparable && comparable.periods.length > 0 && a && b && a.periods.length > 0 && b.periods.length > 0);
  const monthlySuppressionReason = comparable && comparable.periods.length === 0
    ? comparable.metrics.closing_cash.reason
    : null;
  const includesPlanChange = comparable?.changed_input_paths.some(
    p => p !== 'plan.version' && (p === 'plan' || p.startsWith('plan.') || p.startsWith('/plan')),
  ) ?? false;

  const effectiveBaseReq = baseline?.view.request ?? baselineRequest;
  const effectiveAltReq = alternative?.view.request ?? null;
  const diff = buildAssumptionDiff({
    baselineRequest: effectiveBaseReq,
    alternativeRequest: effectiveAltReq,
    changedInputPaths: comparable?.changed_input_paths ?? null,
  });

  const baselineEligible = reviewState.hasComparableBaseline(alternative);
  const baselineStatus = baseline ? runStatus(baseline) : baselineConfigured ? { text: '비교 시 산정', tone: 'partial' as const } : { text: '미설정', tone: 'muted' as const };
  const alternativeStatus = calculating ? { text: '계산 중', tone: 'muted' as const } : draftBlocked ? { text: '재산정 필요', tone: 'warn' as const } : runStatus(alternative, lastRun);
  const targetName = siteDisplayName(alternative ?? baseline, reviewLabel);
  const semanticReason = scopedB?.semantic_reason ?? scopedA?.semantic_reason ?? null;

  const visualMetrics = comparable ? economicsVisualKeys.map(key => resolveMetric(key, comparable, a, b)) : [];
  const visualMaxAbs = visualMetrics.reduce((max, item) => {
    const skip = item.reason !== null || (basisMismatch && item.key === 'cost_before_finance');
    return skip ? max : Math.max(max, Math.abs(item.baseline ?? 0), Math.abs(item.alternative ?? 0));
  }, 1);

  return (
    <section className="pf-cmp-workspace" aria-labelledby="scenario-comparison-heading">
      <header className="pf-cmp-header">
        <div>
          <h2 id="scenario-comparison-heading" tabIndex={-1}>기준·대안 비교</h2>
          <p className="pf-cmp-subtitle">
            {includesPlanChange ? '개발안 물량 변경을 포함한 기준안·대안 비교입니다.' : '기준안과 현재 대안의 변경 조건, 사업성 및 자금수지 차이를 비교합니다.'}
          </p>
        </div>
      </header>

      <div className="pf-cmp-targets" role="region" aria-label="비교 대상 선택">
        <article className="pf-cmp-target-card" aria-label="기준안">
          <div className="pf-cmp-target-top">
            <span className="pf-cmp-role">기준안</span>
            <span className={`pf-cmp-status is-${baselineStatus.tone}`}>{baselineStatus.text}</span>
          </div>
          <div className="pf-cmp-target-body">
            <strong className="pf-cmp-target-name">{baselineConfigured || baseline ? targetName : '기준안 미설정'}</strong>
            <p className="pf-cmp-target-meta">
              {effectiveBaseReq ? (
                <>
                  <span>개발안 v{effectiveBaseReq.plan.version}</span>
                  <span>시나리오 v{effectiveBaseReq.scenario.version}</span>
                  <span>{baseline ? '산정 기준안' : '저장된 기준 입력'}</span>
                  {baselineOptions?.length && !selectedBaselineKey ? <span>현재 기준안은 선택 목록에 없는 보존 입력입니다.</span> : null}
                </>
              ) : <span>현재 산정 결과를 기준안으로 지정하세요.</span>}
            </p>
          </div>
          {((baselineOptions && baselineOptions.length > 0 && onSelectBaseline) || onEstablishBaseline) && (
            <div className="pf-cmp-target-actions">
              {baselineOptions && baselineOptions.length > 0 && onSelectBaseline && (
                <div className="pf-cmp-baseline-choices" role="group" aria-label="기준안 선택">
                  {baselineOptions.map(opt => (
                    <button
                      key={opt.key}
                      type="button"
                      className={`pf-cmp-choice-btn${selectedBaselineKey === opt.key ? ' is-active' : ''}`}
                      aria-pressed={selectedBaselineKey === opt.key}
                      onClick={() => onSelectBaseline(opt.key)}
                    >
                      {opt.label} v{opt.planVersion}
                      <span className="pf-cmp-choice-scope">{opt.scopeNote}</span>
                    </button>
                  ))}
                </div>
              )}
              {onEstablishBaseline && (
                <button type="button" className="pf-inline-action" onClick={onEstablishBaseline}>
                  {baselineConfigured || baseline ? '현재 조건으로 기준안 갱신' : '현재 조건을 기준안으로 설정'}
                </button>
              )}
            </div>
          )}
        </article>

        <article className="pf-cmp-target-card" aria-label="현재 대안">
          <div className="pf-cmp-target-top">
            <span className="pf-cmp-role">현재 대안</span>
            <span className={`pf-cmp-status is-${alternativeStatus.tone}`}>{alternativeStatus.text}</span>
          </div>
          <div className="pf-cmp-target-body">
            <strong className="pf-cmp-target-name">{alternative ? targetName : '대안 없음'}</strong>
            <p className="pf-cmp-target-meta">
              {effectiveAltReq ? (
                <>
                  <span>개발안 v{effectiveAltReq.plan.version}</span>
                  <span>시나리오 v{effectiveAltReq.scenario.version}</span>
                  <span>현재 검토 조건</span>
                </>
              ) : <span>검토 대상을 먼저 선택하세요.</span>}
            </p>
          </div>
          {(onInputs || onOpenCashflow || onOpenSpatial) && (
            <div className="pf-cmp-target-actions">
              {onInputs && <button type="button" className="pf-inline-action" onClick={onInputs}>사업성 조건 →</button>}
              {onOpenCashflow && <button type="button" className="pf-inline-action" onClick={onOpenCashflow}>자금 일정 →</button>}
              {onOpenSpatial && <button type="button" className="pf-inline-action" onClick={onOpenSpatial}>물량 편집 →</button>}
            </div>
          )}
        </article>
      </div>

      <section className="pf-cmp-card pf-cmp-diff-section" aria-labelledby="cmp-changed-assumptions-heading">
        <div className="pf-cmp-section-head">
          <div className="pf-cmp-section-title">
            <h3 id="cmp-changed-assumptions-heading">{diff.state === 'preview' ? '주요 변경 조건 미리보기' : '주요 변경 조건'}</h3>
            {diff.state !== 'unverified' && (
              <span className="pf-cmp-meta-note">{diff.state === 'verified' ? '비교 결과 기준' : '비교 실행 전 · 주요 항목 기준'}</span>
            )}
          </div>
          <button type="button" className="pf-primary pf-compare-execute" disabled={!ready} onClick={onCompare}>
            {calculating ? '비교 중' : '비교 실행'}
          </button>
        </div>

        {diff.state === 'unverified' ? (
          <p className="pf-cmp-empty-note">기준안과 대안이 모두 설정되면 변경된 조건을 확인할 수 있습니다.</p>
        ) : diff.rows.length === 0 ? (
          <p className="pf-cmp-empty-note">{diff.state === 'verified' ? '변경된 조건 없음' : '확인된 주요 변경 조건 없음'}</p>
        ) : (
          <div className="pf-cmp-table-wrap">
            <table className="pf-cmp-table">
              <thead><tr><th scope="col">항목</th><th scope="col">기준안</th><th scope="col">대안</th><th scope="col">증감</th></tr></thead>
              <tbody>
                {diff.rows.map(row => (
                  <tr key={row.key} className={row.kind === 'reference' ? 'is-reference' : undefined}>
                    <th scope="row">
                      <span>{row.label}</span>
                      {row.kind === 'reference' && <span className="pf-cmp-ref-tag">참고 · 계산 미반영</span>}
                    </th>
                    <td title={row.baselineTitle}>{row.baseline}</td>
                    <td title={row.alternativeTitle}>{row.alternative}</td>
                    <td title={row.deltaTitle}>{row.delta}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {draftBlocked && <p className="cv-note-sand" role="status">적용되지 않은 입력 변경이 있습니다. 입력을 적용하고 재산정한 뒤 비교를 실행하세요.</p>}
      {semanticReason && <p className="bad" role="status">{semanticReasonText(semanticReason)}</p>}
      {blocked && (
        <p className="bad" role="status">
          {basisMismatch ? '기준안과 대안의 공사비 기준면적 정의가 달라 비교할 수 없습니다.' : blockedReasons[blocked] ?? '산정 기준, 기간 또는 필수 금융 입력이 맞지 않아 두 안을 비교할 수 없습니다.'}
        </p>
      )}
      {showConstructionBasis && <ConstructionBasis baseline={baseline} alternative={alternative} />}
      {!comparable && !blocked && !calculating && !draftBlocked && (
        <p className="pf-cmp-empty-note muted" role="status">
          {!baselineConfigured && !baseline && baselineEligible ? '현재 산정 조건을 기준안으로 설정한 뒤 대안을 수정해 비교하세요.'
            : !baselineConfigured && !baseline ? '비교 가능한 지표가 하나 이상 산정되어야 기준안을 설정할 수 있습니다.'
            : !hasB && ready ? '상단의 비교 실행을 누르면 현재 대안을 산정한 뒤 기준안과 비교합니다.'
            : !hasB ? '비교 대안의 사업수지를 먼저 산정하세요.'
            : '상단의 비교 실행을 눌러 기준안과 대안의 사업성·자금수지 차이를 확인하세요.'}
        </p>
      )}

      {comparable && (
        <>
          <div className={`pf-cmp-visual-grid${hasCashflowComparison ? "" : " is-cashflow-unavailable"}`}>
            <section className="pf-cmp-card" aria-label="사업수지 비교">
              <div className="pf-cmp-section-head">
                <h3>사업수지 비교</h3>
                <div className="pf-chart-legend"><span><i className="pf-base-key" />기준안</span><span><i />대안</span></div>
              </div>
              <div className="pf-cmp-bars">
                {visualMetrics.map(item => {
                  const skip = item.reason !== null || (basisMismatch && item.key === 'cost_before_finance');
                  return (
                    <div className="pf-economics-row" key={item.key}>
                      <div className="pf-cmp-bar-title">
                        <strong>{item.label}</strong>
                        {skip && <small className="pf-cmp-meta-note">{suppressionTooltip(item.reason, item.key).replace('필수 값 미확인으로 증감을 산정할 수 없습니다.', '필수 값 미확인')}</small>}
                      </div>
                      {([['기준안', item.baseline, 'base'], ['대안', item.alternative, 'alt']] as const).map(([name, val, cls]) => {
                        const draw = !skip && val !== null && val !== 0;
                        const pct = draw ? Math.min(50, (Math.abs(val) / visualMaxAbs) * 50) : 0;
                        return (
                          <div className="pf-bar-line" key={name}>
                            <span>{name}</span>
                            <div className="pf-bar-track">
                              {draw && <i className={cls} style={{ width: `max(2px, ${pct}%)`, left: val > 0 ? '50%' : undefined, right: val < 0 ? '50%' : undefined }} />}
                            </div>
                            <b title={formatExactWonTooltip(val) ?? '미산정'}>{formatComparisonEok(val)}</b>
                          </div>
                        );
                      })}
                    </div>
                  );
                })}
              </div>
              <p className="pf-cmp-footnote">단위: 억 원 · 전체 사업이익이 아닌 부분 수지 기준</p>
            </section>

            <section className="pf-cmp-card pf-cmp-cashflow-panel" aria-label="자금수지 비교">
              {hasCashflowComparison && a && b ? (
                <CashFlowChart title="자금수지 비교" label="대안" periods={b.periods} reference={{ label: '기준안', periods: a.periods }} />
              ) : (
                <div className="pf-cmp-cashflow-empty">
                  <div>
                    <h3>자금수지 비교</h3>
                    <p className="muted">
                      {monthlySuppressionReason === 'incompatible_periods' ? '사업기간 불일치'
                        : monthlySuppressionReason === 'baseline_period_unknown' ? '기준안 사업기간 미확인'
                        : monthlySuppressionReason === 'alternative_period_unknown' ? '대안 사업기간 미확인'
                        : '기준안·대안 월별 수납·지급·금융 일정 산정 필요'}
                    </p>
                  </div>
                  {onOpenCashflow && <button type="button" className="pf-inline-action" onClick={onOpenCashflow}>자금수지 조건 확인 →</button>}
                </div>
              )}
            </section>
          </div>

          <section className="pf-cmp-card" aria-labelledby="cmp-detail-heading">
            <div className="pf-cmp-section-head">
              <div className="pf-cmp-section-title">
                <h3 id="cmp-detail-heading">세부 비교</h3>
                {isPartialComparison && <span className="pf-cmp-status is-partial">부분 비교 · 확인된 지표 기준</span>}
              </div>
              <span className="pf-cmp-meta-note">단위: 억 원</span>
            </div>
            <ComparisonSummary comparison={comparable} a={a} b={b} basisMismatch={basisMismatch} />
          </section>

          <div className="pf-cmp-disclosures">
            {comparable.periods.length > 0 && (
              <details className="pf-cmp-disclosure">
                <summary>월별 비교 상세 ({comparable.periods.length}개월 · 억 원)</summary>
                <div className="pf-cmp-table-wrap pf-cmp-monthly-scroll">
                  <table className="pf-cmp-table">
                    <caption>월별 비교 상세 · 억 원</caption>
                    <thead>
                      <tr>
                        <th scope="col">월</th><th scope="col">기준안 월말 현금</th><th scope="col">대안 월말 현금</th>
                        {monthly.map(([key, label]) => <th scope="col" key={key}>{label}</th>)}
                      </tr>
                    </thead>
                    <tbody>
                      {comparable.periods.map(period => (
                        <tr key={period.month}>
                          <th scope="row">{period.month}</th>
                          <td title={formatExactWonTooltip(period.metrics.closing_cash.baseline) ?? '미산정'}>{formatComparisonEok(period.metrics.closing_cash.baseline)}</td>
                          <td title={formatExactWonTooltip(period.metrics.closing_cash.alternative) ?? '미산정'}>{formatComparisonEok(period.metrics.closing_cash.alternative)}</td>
                          {monthly.map(([key]) => <td key={key} title={formatExactWonTooltip(period.metrics[key].delta, true) ?? '미산정'}>{formatComparisonDelta(period.metrics[key].delta)}</td>)}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            )}

            <section className="pf-cmp-disclosure" aria-label="계산 범위 및 유의사항">
              <h3 style={{ margin: 0, fontSize: "inherit", fontWeight: 600, color: "#26251e" }}>계산 범위 및 유의사항</h3>
              <ul className="pf-cmp-notes-list">
                <li>동일 사업지·원천 기준일·단위·회계 범위 조건에서만 비교합니다.</li>
                <li>부분 수지는 일반분양 수입·직접공사비·금융비용 범위 기준이며 전체 사업이익이나 수익률을 의미하지 않습니다.</li>
                <li>가정에 따른 비교 결과이며 법적 적합성·실제 PF 적격성·IRR·DSCR은 지원하지 않습니다.</li>
              </ul>
            </section>
          </div>

          <footer className="pf-cmp-footer">
            <a className="pf-cmp-decision-link" href="#decision-brief-heading" onClick={onOpenDecision ? e => { e.preventDefault(); onOpenDecision(); } : undefined}>
              검토 판단 기록 →
            </a>
          </footer>
        </>
      )}
    </section>
  );
}
