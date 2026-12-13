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
  type QuantitySnapshot,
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

const keyMetricKeys: readonly MetricKey[] = ['revenue', 'cost_before_finance', 'finance_cost'];

const economicsVisualKeys: readonly MetricKey[] = [
  'revenue',
  'cost_before_finance',
  'finance_cost',
  'scoped_margin_before_finance',
  'scoped_margin_after_finance',
];

const monthly = [
  ['closing_cash', '현금 증감'],
  ['interest_paid', '이자 증감'],
  ['fees_paid', '수수료 증감'],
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
  values: z.object({
    total_gfa_m2: area.optional(),
    construction_basis_area_m2: area.optional(),
    building_footprint_m2: area.optional(),
    general_sale_units: area.optional(),
  }),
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

function extractQuantitySnapshot(session: Session | null): QuantitySnapshot | null {
  if (!session) return null;
  const run = reviewState.currentResult(session) ?? reviewState.currentScopedResult(session);
  const parsed = quantity.safeParse(run?.quantity ?? session.view.quantity_result);
  return parsed.success ? parsed.data.values : null;
}

function ConstructionBasis({ baseline, alternative }: { baseline: Session | null; alternative: Session | null }) {
  return (
    <details className="comparison-basis pf-cmp-disclosure" open>
      <summary>공사비 기준면적 불일치 상세</summary>
      <div className="pf-cmp-table-wrap">
        <table className="pf-cmp-table">
          <thead>
            <tr>
              <th scope="col">공사비 기준면적</th>
              <th scope="col">기준안</th>
              <th scope="col">대안</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">면적 정의</th>
              {[baseline, alternative].map((session, index) => {
                const definition = basisDefinition(session);
                return <td key={index}>{definition ? definitions[definition] : '미확인'}</td>;
              })}
            </tr>
            <tr>
              <th scope="row">적용 면적 (㎡)</th>
              {[baseline, alternative].map((session, index) => {
                const parsed = quantity.safeParse((reviewState.currentResult(session) ?? reviewState.currentScopedResult(session))?.quantity);
                return <td key={index}>{parsed.data?.values.construction_basis_area_m2 ?? '미확인'}</td>;
              })}
            </tr>
            <tr>
              <th scope="row">근거 상태</th>
              {[baseline, alternative].map((session, index) => {
                const parsed = quantity.safeParse((reviewState.currentResult(session) ?? reviewState.currentScopedResult(session))?.quantity);
                const status = parsed.data?.evidence_status;
                return <td key={index}>{status ? evidenceLabels[status] : '근거 미확인'}</td>;
              })}
            </tr>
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

interface ResolvedMetric {
  key: MetricKey;
  label: string;
  baseline: number | null;
  alternative: number | null;
  delta: number | null;
  reason: string | null;
}

function resolveMetric(
  key: MetricKey,
  comparison: Comparable | null,
  a: CurrentResult,
  b: CurrentResult,
): ResolvedMetric {
  const serverKey = key === 'interest_paid' ? null : key;
  const metric = serverKey ? comparison?.metrics[serverKey] : null;
  // #295: a suppressed delta keeps each run's own value from the server; the delta stays null.
  const own = serverKey && metric?.reason ? comparison?.independent_values : null;
  const baseline = metric ? metric.baseline ?? (serverKey && own?.baseline[serverKey]) ?? null : summaryAmount(a, key);
  const alternative = metric ? metric.alternative ?? (serverKey && own?.alternative[serverKey]) ?? null : summaryAmount(b, key);
  const delta = key === 'interest_paid' && comparison && baseline !== null && alternative !== null
    ? alternative - baseline
    : metric?.delta ?? null;
  const reason = metric?.reason ?? (key === 'interest_paid' && comparison && (baseline === null || alternative === null) ? 'missing_or_invalid_numeric_value' : null);
  return { key, label: labels[key], baseline, alternative, delta, reason };
}

function suppressionTooltip(reason: string | null): string {
  if (reason === 'partial_coverage') return '일부 비용 범위만 산정되어 증감을 표시하지 않습니다.';
  return '필수 값 미확인으로 증감을 산정할 수 없습니다.';
}

const briefMetrics = ['interest_paid', 'maximum_cash_deficit', 'closing_cash'] as const;

export function ComparisonSummary({ comparison, a, b, brief = false, basisMismatch = false }: {
  comparison: Comparable | null;
  a: CurrentResult;
  b: CurrentResult;
  brief?: boolean;
  basisMismatch?: boolean;
}) {
  if (!a && !b && !comparison) return null;
  const keys = brief ? briefMetrics : (Object.keys(labels) as MetricKey[]);

  // Preserve DecisionBrief contract unchanged when brief=true.
  if (brief) {
    return (
      <div className="evidence-table">
        <table>
          <caption>판단에 사용한 기준안과 대안의 사업수지 (원)</caption>
          <thead>
            <tr>
              {['지표', '기준안', '대안', '차이 (대안 − 기준안)'].map(label => (
                <th scope="col" key={label}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {keys.map(key => {
              const row = resolveMetric(key, comparison, a, b);
              return (
                <tr key={key}>
                  <th scope="row">{row.label}</th>
                  <td>{comparisonAmount(row.baseline)}</td>
                  <td>{comparisonAmount(row.alternative)}</td>
                  <td>
                    {basisMismatch && key === 'cost_before_finance'
                      ? <span className="bad">공사비 기준면적이 다릅니다.</span>
                      : row.reason === 'partial_coverage'
                        ? '미산정 · 일부 비용 범위'
                        : row.reason
                          ? '미산정 · 필수 값 미확인'
                          : comparisonAmount(row.delta)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  }

  const resolved = keys.map(key => resolveMetric(key, comparison, a, b));
  const hasPartialCoverage = resolved.some(row => row.reason === 'partial_coverage');
  const hasMissingValues = resolved.some(row => row.reason !== null && row.reason !== 'partial_coverage');

  return (
    <div className="pf-cmp-detail-block">
      <div className="pf-cmp-table-wrap">
        <table className="pf-cmp-table">
          <caption>비교 결과 · 억 원</caption>
          <thead>
            <tr>
              <th scope="col">지표</th>
              <th scope="col">기준안</th>
              <th scope="col">대안</th>
              <th scope="col">증감</th>
            </tr>
          </thead>
          <tbody>
            {resolved.map(row => {
              const isSuppressed = row.reason !== null;
              const deltaClass = !isSuppressed && row.delta !== null && row.delta !== 0
                ? (row.delta > 0 ? 'pf-cmp-delta-pos' : 'pf-cmp-delta-neg')
                : undefined;
              return (
                <tr key={row.key}>
                  <th scope="row">{row.label}</th>
                  <td title={formatExactWonTooltip(row.baseline) ?? '미산정'}>
                    {formatComparisonEok(row.baseline)}
                  </td>
                  <td title={formatExactWonTooltip(row.alternative) ?? '미산정'}>
                    {formatComparisonEok(row.alternative)}
                  </td>
                  <td
                    className={deltaClass}
                    title={
                      basisMismatch && row.key === 'cost_before_finance'
                        ? '공사비 기준면적이 달라 비교할 수 없습니다.'
                        : isSuppressed
                          ? suppressionTooltip(row.reason)
                          : formatExactWonTooltip(row.delta, true) ?? '미산정'
                    }
                  >
                    {basisMismatch && row.key === 'cost_before_finance'
                      ? <span className="bad">기준면적 불일치</span>
                      : isSuppressed
                        ? <span className="pf-cmp-dash" aria-label={suppressionTooltip(row.reason)}>—</span>
                        : formatComparisonDelta(row.delta)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {(hasPartialCoverage || hasMissingValues) && (
        <p className="pf-cmp-footnote">
          {hasPartialCoverage && '일부 비용 범위만 산정된 항목은 증감을 —로 표시합니다. '}
          {hasMissingValues && '필수 입력이 비어 있거나 한쪽만 산정된 지표는 —로 표시하며, 0원과 구분됩니다. 셀에 마우스를 올리면 원 단위 금액과 사유를 확인할 수 있습니다.'}
        </p>
      )}
    </div>
  );
}

function runStatus(session: Session | null, previousRun?: Session | null): { text: string; tone: 'ok' | 'partial' | 'warn' | 'muted' } {
  const scoped = reviewState.currentScopedResult(session);
  if (scoped) return { text: '부분 산정', tone: 'partial' };
  const result = reviewState.currentResult(session);
  if (result) return { text: '산정 완료', tone: 'ok' };
  if (!session) return { text: '실행 전', tone: 'muted' };
  if (session.view.calculation_state === 'calculating') return { text: '계산 중', tone: 'muted' };
  if (session.view.calculation_error) return { text: '산정 실패', tone: 'warn' };
  if (session.view.result?.status === 'blocked_missing_inputs') return { text: '입력 필요', tone: 'warn' };
  if (previousRun?.session_id === session.session_id) return { text: '재산정 필요', tone: 'warn' };
  return { text: '미산정', tone: 'muted' };
}

function shortRunId(session: Session | null): string | null {
  const run = reviewState.currentResult(session) ?? reviewState.currentScopedResult(session);
  const hash = run?.binding.input_hash;
  return hash ? `#${hash.slice(0, 6)}` : null;
}

function siteDisplayName(session: Session | null, fallback?: string): string {
  if (fallback) return fallback;
  const name = session?.view.source.records?.find(row => row.site_id === session.view.mapping.site_id)?.fields.site_name?.value;
  return typeof name === 'string' && name.trim() ? name : '현재 검토 대상';
}

export interface ScenarioComparisonProps {
  comparison: ComparisonView | null;
  baseline?: Session | null;
  alternative?: Session | null;
  baselineRequest?: ReviewRequest | null;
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
  comparison,
  baseline = null,
  alternative = null,
  baselineRequest = null,
  lastRun = null,
  reviewLabel,
  ready,
  onCompare,
  onEstablishBaseline,
  onInputs,
  onOpenCashflow,
  onOpenSpatial,
  onOpenDecision,
  calculating = false,
  baselineConfigured = false,
  draftBlocked = false,
}: ScenarioComparisonProps) {
  const a = reviewState.currentResult(baseline);
  const b = reviewState.currentResult(alternative);
  const scopedA = reviewState.currentScopedResult(baseline);
  const scopedB = reviewState.currentScopedResult(alternative);
  // #295: a current partial run (scoped metrics) can be compared; stale/error runs still cannot.
  const hasA = !!(a || scopedA);
  const hasB = !!(b || scopedB);
  const comparable = hasA && hasB && comparison?.state === 'comparable' ? comparison : null;
  const blocked = comparison?.state === 'not_comparable' ? comparison.reason : null;
  const basisA = basisDefinition(baseline);
  const basisB = basisDefinition(alternative);
  const basisBlocked = blocked === 'incompatible_definition_unit_or_horizon';
  const basisMismatch = basisBlocked && basisA !== null && basisB !== null && basisA !== basisB;
  const includesPlanChange = comparable?.changed_input_paths.some(
    path => path !== 'plan.version' && (path === 'plan' || path.startsWith('plan.') || path.startsWith('/plan')),
  ) ?? false;

  const effectiveBaselineRequest = baseline?.view.request ?? baselineRequest;
  const effectiveAlternativeRequest = alternative?.view.request ?? null;

  const diff = buildAssumptionDiff({
    baselineRequest: effectiveBaselineRequest,
    alternativeRequest: effectiveAlternativeRequest,
    baselineQuantity: extractQuantitySnapshot(baseline),
    alternativeQuantity: extractQuantitySnapshot(alternative),
    changedInputPaths: comparable?.changed_input_paths ?? null,
  });

  const baselineEligible = reviewState.hasComparableBaseline(alternative);
  const baselineStatus = baseline
    ? runStatus(baseline)
    : baselineConfigured
      ? { text: '비교 시 산정', tone: 'partial' as const }
      : { text: '미설정', tone: 'muted' as const };
  const alternativeStatus = calculating
    ? { text: '계산 중', tone: 'muted' as const }
    : draftBlocked
      ? { text: '재산정 필요', tone: 'warn' as const }
      : runStatus(alternative, lastRun);

  const targetName = siteDisplayName(alternative ?? baseline, reviewLabel);
  const basePlanVer = effectiveBaselineRequest?.plan.version;
  const baseScenarioVer = effectiveBaselineRequest?.scenario.version;
  const baseRunHash = shortRunId(baseline);
  const altPlanVer = effectiveAlternativeRequest?.plan.version;
  const altScenarioVer = effectiveAlternativeRequest?.scenario.version;
  const altRunHash = shortRunId(alternative);

  const semanticReason = scopedB?.semantic_reason ?? scopedA?.semantic_reason ?? null;

  const keyMetrics = comparable ? keyMetricKeys.map(key => resolveMetric(key, comparable, a, b)) : [];
  const visualMetrics = comparable ? economicsVisualKeys.map(key => resolveMetric(key, comparable, a, b)) : [];
  const visualMaxAbs = visualMetrics.reduce((max, item) => {
    const candidates = [
      item.reason === 'partial_coverage' || (basisMismatch && item.key === 'cost_before_finance') ? 0 : Math.abs(item.baseline ?? 0),
      item.reason === 'partial_coverage' || (basisMismatch && item.key === 'cost_before_finance') ? 0 : Math.abs(item.alternative ?? 0),
    ];
    return Math.max(max, ...candidates);
  }, 1);

  return (
    <section className="pf-cmp-workspace" aria-labelledby="scenario-comparison-heading">
      <header className="pf-cmp-header">
        <div>
          <h2 id="scenario-comparison-heading" tabIndex={-1}>기준·대안 비교</h2>
          <p className="pf-cmp-subtitle">
            {includesPlanChange
              ? '개발안 물량 변경을 포함한 기준안·대안 비교입니다.'
              : '기준안과 현재 대안의 변경 조건, 사업성 및 자금수지 차이를 비교합니다.'}
          </p>
        </div>
      </header>

      {/* 1. Target selector cards */}
      <div className="pf-cmp-targets" role="region" aria-label="비교 대상 선택">
        <article className="pf-cmp-target-card" aria-label="기준안">
          <div className="pf-cmp-target-top">
            <span className="pf-cmp-role">기준안</span>
            <span className={`pf-cmp-status is-${baselineStatus.tone}`}>{baselineStatus.text}</span>
          </div>
          <div className="pf-cmp-target-body">
            <strong className="pf-cmp-target-name">
              {baselineConfigured || baseline ? targetName : '기준안 미설정'}
            </strong>
            {effectiveBaselineRequest ? (
              <p className="pf-cmp-target-meta">
                {typeof basePlanVer === 'number' && <span>개발안 v{basePlanVer}</span>}
                {typeof baseScenarioVer === 'number' && <span>시나리오 v{baseScenarioVer}</span>}
                <span>{baseRunHash ? `Run ${baseRunHash}` : '저장된 기준 입력'}</span>
              </p>
            ) : (
              <p className="pf-cmp-target-meta">
                <span>현재 산정 결과를 기준안으로 지정하세요.</span>
              </p>
            )}
          </div>
          <div className="pf-cmp-target-actions">
            {onEstablishBaseline && (
              <button
                type="button"
                className="pf-inline-action"
                onClick={onEstablishBaseline}
              >
                {baselineConfigured || baseline ? '현재 조건으로 기준안 갱신' : '현재 조건을 기준안으로 설정'}
              </button>
            )}
            {onInputs && (
              <button type="button" className="pf-inline-action" onClick={onInputs}>
                조건 확인 →
              </button>
            )}
          </div>
        </article>

        <article className="pf-cmp-target-card" aria-label="비교 대안">
          <div className="pf-cmp-target-top">
            <span className="pf-cmp-role">비교 대안</span>
            <span className={`pf-cmp-status is-${alternativeStatus.tone}`}>{alternativeStatus.text}</span>
          </div>
          <div className="pf-cmp-target-body">
            <strong className="pf-cmp-target-name">{alternative ? targetName : '대안 없음'}</strong>
            {effectiveAlternativeRequest ? (
              <p className="pf-cmp-target-meta">
                {typeof altPlanVer === 'number' && <span>개발안 v{altPlanVer}</span>}
                {typeof altScenarioVer === 'number' && <span>시나리오 v{altScenarioVer}</span>}
                <span>{altRunHash ? `Run ${altRunHash}` : '현재 검토 조건'}</span>
              </p>
            ) : (
              <p className="pf-cmp-target-meta">
                <span>검토 대상을 먼저 선택하세요.</span>
              </p>
            )}
          </div>
          <div className="pf-cmp-target-actions">
            {onInputs && (
              <button type="button" className="pf-inline-action" onClick={onInputs}>
                사업성 조건 →
              </button>
            )}
            {onOpenCashflow && (
              <button type="button" className="pf-inline-action" onClick={onOpenCashflow}>
                자금 일정 →
              </button>
            )}
            {onOpenSpatial && (
              <button type="button" className="pf-inline-action" onClick={onOpenSpatial}>
                물량 편집 →
              </button>
            )}
          </div>
        </article>
      </div>

      {/* 2. Changed assumptions + Compare CTA */}
      <section className="pf-cmp-card pf-cmp-diff-section" aria-labelledby="cmp-changed-assumptions-heading">
        <div className="pf-cmp-section-head">
          <div className="pf-cmp-section-title">
            <h3 id="cmp-changed-assumptions-heading">주요 변경 조건</h3>
            {diff.state === 'verified' && (
              <span className="pf-cmp-meta-note">
                {diff.source === 'comparison' ? '비교 결과 기준' : '입력 조건 기준 · 비교 실행 전'}
              </span>
            )}
          </div>
          <button
            type="button"
            className="pf-primary pf-compare-execute"
            disabled={!ready}
            onClick={onCompare}
          >
            {calculating ? '비교 중' : '비교 실행'}
          </button>
        </div>

        {diff.state === 'unverified' ? (
          <p className="pf-cmp-empty-note">기준안과 대안이 모두 설정되면 변경된 조건을 확인할 수 있습니다.</p>
        ) : diff.rows.length === 0 ? (
          <p className="pf-cmp-empty-note">변경된 조건 없음</p>
        ) : (
          <div className="pf-cmp-table-wrap">
            <table className="pf-cmp-table pf-cmp-diff-table">
              <thead>
                <tr>
                  <th scope="col">항목</th>
                  <th scope="col">기준안</th>
                  <th scope="col">대안</th>
                  <th scope="col">증감</th>
                </tr>
              </thead>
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

      {/* Consolidated contextual status / blocker guidance */}
      {draftBlocked && (
        <p className="cv-note-sand" role="status">
          적용되지 않은 입력 변경이 있습니다. 입력을 적용하고 재산정한 뒤 비교를 실행하세요.
        </p>
      )}
      {semanticReason && (
        <p className="bad" role="status">{semanticReasonText(semanticReason)}</p>
      )}
      {blocked && (
        <p className="bad" role="status">
          {basisMismatch
            ? '기준안과 대안의 공사비 기준면적 정의가 달라 비교할 수 없습니다.'
            : blockedReasons[blocked] ?? '산정 기준, 기간 또는 필수 금융 입력이 맞지 않아 두 안을 비교할 수 없습니다.'}
        </p>
      )}
      {basisBlocked && <ConstructionBasis baseline={baseline} alternative={alternative} />}
      {!comparable && !blocked && !calculating && !draftBlocked && (
        <p className="pf-cmp-guidance muted" role="status">
          {!hasB
            ? '비교 대안의 사업수지를 먼저 산정하세요.'
            : !baselineConfigured && !baseline && baselineEligible
              ? '현재 산정 조건을 기준안으로 설정한 뒤 대안을 수정해 비교하세요.'
              : !baselineConfigured && !baseline
                ? '비교 가능한 지표가 하나 이상 산정되어야 기준안을 설정할 수 있습니다.'
                : '상단의 비교 실행을 눌러 기준안과 대안의 사업성·자금수지 차이를 확인하세요.'}
        </p>
      )}

      {/* 3. Comparison Results (only rendered when current & comparable) */}
      {comparable && (
        <>
          <section className="pf-cmp-card" aria-labelledby="cmp-economics-heading">
            <div className="pf-cmp-section-head">
              <h3 id="cmp-economics-heading">사업성 비교</h3>
              <span className="pf-cmp-unit">단위: 억 원</span>
            </div>

            {/* Key KPI cards */}
            <div className="pf-cmp-kpi-grid">
              {keyMetrics.map(item => {
                const isSuppressed = item.reason !== null || (basisMismatch && item.key === 'cost_before_finance');
                const altText = formatComparisonEok(item.alternative);
                const baseText = formatComparisonEok(item.baseline);
                const deltaText = isSuppressed ? '—' : formatComparisonDelta(item.delta);
                const deltaTone = !isSuppressed && item.delta !== null && item.delta !== 0
                  ? (item.delta > 0 ? 'is-pos' : 'is-neg')
                  : 'is-neutral';
                return (
                  <div className="pf-cmp-kpi" key={item.key}>
                    <span className="pf-cmp-kpi-label">{item.label}</span>
                    <strong className="pf-cmp-kpi-value" title={formatExactWonTooltip(item.alternative) ?? '미산정'}>
                      {altText === '—' ? '—' : `${altText}억 원`}
                    </strong>
                    <div className="pf-cmp-kpi-meta">
                      <span
                        className={`pf-cmp-kpi-delta ${deltaTone}`}
                        title={isSuppressed ? suppressionTooltip(item.reason) : formatExactWonTooltip(item.delta, true) ?? '미산정'}
                      >
                        증감 {deltaText === '—' ? '—' : `${deltaText}억 원`}
                      </span>
                      <span
                        className="pf-cmp-kpi-base"
                        title={formatExactWonTooltip(item.baseline) ?? '미산정'}
                      >
                        기준안 {baseText === '—' ? '—' : `${baseText}억 원`}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Side-by-side Economic & Cash Flow comparison */}
            <div className="pf-cmp-visual-grid">
              <section className="pf-cmp-panel" aria-label="사업수지 비교">
                <div className="pf-cmp-panel-head">
                  <h4>사업수지 비교</h4>
                  <div className="pf-chart-legend">
                    <span><i className="pf-base-key" />기준안</span>
                    <span><i />대안</span>
                  </div>
                </div>
                <div className="pf-cmp-bars">
                  {visualMetrics.map(item => {
                    const incompatible = item.reason === 'partial_coverage' || (basisMismatch && item.key === 'cost_before_finance');
                    return (
                      <div className="pf-economics-row" key={item.key}>
                        <div className="pf-cmp-bar-title">
                          <strong>{item.label}</strong>
                          {incompatible && <small className="pf-cmp-bar-note">범위·기준 차이로 막대 생략</small>}
                        </div>
                        {([
                          ['기준안', item.baseline, 'base'],
                          ['대안', item.alternative, 'alt'],
                        ] as const).map(([name, val, cls]) => {
                          const drawBar = !incompatible && val !== null && val !== 0;
                          const pct = drawBar ? Math.min(50, (Math.abs(val) / visualMaxAbs) * 50) : 0;
                          return (
                            <div className="pf-bar-line" key={name}>
                              <span>{name}</span>
                              <div className="pf-bar-track">
                                {drawBar && (
                                  <i
                                    className={cls}
                                    style={{
                                      width: `max(2px, ${pct}%)`,
                                      left: val > 0 ? '50%' : undefined,
                                      right: val < 0 ? '50%' : undefined,
                                    }}
                                  />
                                )}
                              </div>
                              <b title={formatExactWonTooltip(val) ?? '미산정'}>{formatComparisonEok(val)}</b>
                            </div>
                          );
                        })}
                      </div>
                    );
                  })}
                </div>
                <p className="pf-cmp-panel-caption">
                  부분 수지는 일반분양·직접공사비·금융비용 범위 기준이며 전체 사업이익이 아닙니다.
                </p>
              </section>

              <section className="pf-cmp-panel pf-cmp-cashflow-panel" aria-label="자금수지 비교">
                {a && b && a.periods.length > 0 && b.periods.length > 0 ? (
                  <CashFlowChart
                    title="자금수지 비교"
                    label="대안"
                    periods={b.periods}
                    reference={{ label: '기준안', periods: a.periods }}
                  />
                ) : (
                  <div className="pf-cmp-cashflow-empty">
                    <h4>자금수지 비교</h4>
                    <p className="muted">
                      월별 자금수지 비교를 표시하려면 기준안과 대안 모두 월별 수납·지급·금융 일정이 산정되어야 합니다.
                    </p>
                    {onOpenCashflow && (
                      <button type="button" className="pf-inline-action" onClick={onOpenCashflow}>
                        자금수지 조건 확인 →
                      </button>
                    )}
                  </div>
                )}
              </section>
            </div>
          </section>

          {/* 4. Detailed financial comparison table (visible by default) */}
          <section className="pf-cmp-card" aria-labelledby="cmp-detail-heading">
            <div className="pf-cmp-section-head">
              <h3 id="cmp-detail-heading">세부 비교</h3>
              <span className="pf-cmp-unit">단위: 억 원</span>
            </div>
            <ComparisonSummary comparison={comparable} a={a} b={b} basisMismatch={basisMismatch} />
          </section>

          {/* 5. Secondary expandable sections */}
          <div className="pf-cmp-disclosures">
            {comparable.periods.length > 0 && (
              <details className="pf-cmp-disclosure">
                <summary>월별 비교 상세 ({comparable.periods.length}개월 · 억 원)</summary>
                <div className="pf-cmp-table-wrap pf-cmp-monthly-scroll">
                  <table className="pf-cmp-table">
                    <caption>월별 비교 상세 · 억 원</caption>
                    <thead>
                      <tr>
                        <th scope="col">월</th>
                        <th scope="col">기준안 월말 현금</th>
                        <th scope="col">대안 월말 현금</th>
                        {monthly.map(([key, label]) => (
                          <th scope="col" key={key}>{label}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {comparable.periods.map(period => (
                        <tr key={period.month}>
                          <th scope="row">{period.month}</th>
                          <td title={formatExactWonTooltip(period.metrics.closing_cash.baseline) ?? '미산정'}>
                            {formatComparisonEok(period.metrics.closing_cash.baseline)}
                          </td>
                          <td title={formatExactWonTooltip(period.metrics.closing_cash.alternative) ?? '미산정'}>
                            {formatComparisonEok(period.metrics.closing_cash.alternative)}
                          </td>
                          {monthly.map(([key]) => (
                            <td
                              key={key}
                              title={formatExactWonTooltip(period.metrics[key].delta, true) ?? '미산정'}
                            >
                              {formatComparisonDelta(period.metrics[key].delta)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            )}

            <details className="pf-cmp-disclosure">
              <summary>계산 범위 및 유의사항</summary>
              <ul className="pf-cmp-notes-list">
                <li>동일 사업지·원천 기준일·단위·회계 범위 조건에서만 비교합니다.</li>
                <li>부분 수지는 일반분양 수입·직접공사비·금융비용 범위 기준이며 전체 사업이익이나 수익률을 의미하지 않습니다.</li>
                <li>가정에 따른 비교 결과이며 법적 적합성·실제 PF 적격성·IRR·DSCR은 지원하지 않습니다.</li>
              </ul>
            </details>
          </div>

          {/* 6. Decision recording link */}
          <footer className="pf-cmp-footer">
            <a
              className="pf-cmp-decision-link"
              href="#decision-brief-heading"
              onClick={onOpenDecision ? event => { event.preventDefault(); onOpenDecision(); } : undefined}
            >
              검토 판단 기록 →
            </a>
          </footer>
        </>
      )}
    </section>
  );
}
