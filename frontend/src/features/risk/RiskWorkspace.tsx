import { GroupedNumberInput } from '../finance/GroupedNumberInput';
import { formatBenchmarkEvidenceDetail, formatCompactSalePrice } from '../finance/price-adoption';
import { useEffect, useRef, useState } from 'react';
import { ApiError, LatestRequest } from '../../api';
import type { createApiClient } from '../../api';
import type { Session } from '../../contracts';
import {
  baselineRiskValue,
  GRID_MAX_CELLS,
  GRID_MAX_AXIS_POINTS,
  GRID_STEP_OPTIONS,
  priceRowOptions,
  resolveGridAxes,
  RISK_REASON_LABELS,
  riskCapabilities,
  riskRunRequest,
  riskTargetScope,
  riskUnit,
  salePriceScope,
} from './risk-contract';
import type {
  FinishedRiskGrid,
  GridMetricKey,
  RiskBaseline,
  RiskGrid,
  RiskGridRequest,
  RiskGroup,
  RiskRequest,
  RiskVariable,
  ShortfallStatus,
} from './risk-contract';
import { riskChange, riskValues } from './risk-input';
import type { InputMode } from './risk-input';
import { reviewState } from '../../state';
import {
  formatCompactKrw,
  formatConstructionValue,
  Heatmap,
  supportedGridMetrics,
} from './Heatmap';

const axes: Partial<Record<RiskVariable, { label: string; unit: string }>> = {
  sale_price: { label: '일반분양 단가 · 대상 가격 행', unit: '원/세대' },
  construction_cost: { label: '직접 공사비 단가', unit: '원/㎡' },
};
const constructionTotalAxis = { label: '직접 공사비 총액', unit: '원' };
const axisCopy = (variable: RiskVariable, unit: string) =>
  variable === 'construction_cost' && unit === 'KRW'
    ? constructionTotalAxis
    : (axes[variable] ?? { label: '연 대출 금리 (미지원)', unit: 'bp/년' });
const goalLabels = { scoped_margin_after_finance: '금융 후 부분 수지 이상', maximum_cash_deficit: '최대 부족액 이하' };

export function isRiskGoalSupported(
  result: ReturnType<typeof reviewState.currentResult> | ReturnType<typeof reviewState.currentScopedResult>,
  metric: keyof typeof goalLabels,
): boolean {
  if (!result) return false;
  if (metric === 'scoped_margin_after_finance') {
    return result.status === 'calculated'
      ? typeof result.economics?.scoped_margin_after_finance === 'number'
      : typeof result.scoped_metrics?.scoped_margin_after_finance === 'number';
  }
  return result.status === 'calculated' && typeof result.maximum_cash_deficit === 'number';
}

function errorMessage(error: unknown) {
  const code = error instanceof ApiError ? error.message : 'invalid_response';
  return { code, message: RISK_REASON_LABELS[code] ?? '민감도 분석을 완료할 수 없습니다. 기준 입력을 확인하고 다시 산정하세요.' };
}

type Finished = Extract<RiskGroup, { state: 'finished' }>;
type MetricName = keyof typeof goalLabels;
type Attempt = { request: RiskRequest; raw: string; modeLabel: string; baselineKey: string };
type GridAttempt = { request: RiskGridRequest; baselineKey: string };

const formatAmount = (value: number | null) => value === null ? '미산정' : value.toLocaleString('ko-KR');
const shownMonth = (month: string | null) => month ?? '부족 없음';
const shownShortfall = (month: string | null, status: ShortfallStatus | undefined) =>
  status === 'not_calculated' ? '미산정' : shownMonth(month);
const meetsGoal = (amount: number | null, goal: NonNullable<RiskRequest['goal']>) =>
  amount === null ? null : goal.metric === 'scoped_margin_after_finance' ? amount >= goal.target : amount <= goal.target;

function boundaryText(group: Finished) {
  const goal = group.goal;
  if (!goal) return null;
  const ordered = [...group.points].sort((left, right) => Number(riskChange(left.value, right.value)) * -1);
  const amounts = ordered.map(point => point.metrics?.[goal.metric].alternative ?? null);
  if (amounts.some(amount => amount === null)) return '미산정 또는 실패 조건이 있어 유일한 경계 후보를 확인할 수 없습니다.';
  const verified = amounts as number[];
  const rising = verified.every((amount, i) => i === 0 || amount >= verified[i - 1]);
  const falling = verified.every((amount, i) => i === 0 || amount <= verified[i - 1]);
  if (!rising && !falling) return '검증 지점의 목표 지표가 한 방향으로 변하지 않아 유일한 경계 후보를 확인할 수 없습니다.';
  const index = verified.findIndex((amount, i) => i > 0 && meetsGoal(amount, goal) !== meetsGoal(verified[i - 1], goal));
  if (index < 0) return '검증 지점 사이에서 목표 충족 여부가 바뀌지 않았습니다.';
  const candidate = group.boundary_candidate;
  if (candidate?.left_run_id !== ordered[index - 1].run_id || candidate.right_run_id !== ordered[index].run_id) {
    return '서버 응답에서 목표 경계 후보를 확인할 수 없습니다.';
  }
  return `경계 후보 · 조건 ${group.points.indexOf(ordered[index - 1]) + 1} ↔ ${group.points.indexOf(ordered[index]) + 1}. 검증한 두 Run 사이에서 목표 충족 여부가 바뀌었습니다. 정확한 손익분기점은 미산정입니다.`;
}

function metricText(metric: NonNullable<Finished['points'][number]['metrics']>[MetricName] | undefined) {
  if (!metric || metric.reason) return metric?.reason ? `미산정 (${RISK_REASON_LABELS[metric.reason] ?? '일부 입력 미확인'})` : '미산정';
  return [metric.baseline, metric.alternative, metric.delta].map(formatAmount).join(' / ');
}

function SingleAxisResults({ group, attempt }: { group: Finished; attempt: Attempt }) {
  const { label, unit } = axisCopy(group.variable, group.points[0]?.unit ?? '');
  const conditions = attempt.raw.split(/[,\n]/);
  const { goal } = group;
  const boundary = boundaryText(group);
  const hasMargin = group.points.some(point => point.metrics?.scoped_margin_after_finance?.reason === null);
  const hasDeficit = group.points.some(point => point.metrics?.maximum_cash_deficit?.reason === null);
  const partialEffectOnly = !hasMargin && !hasDeficit;
  return <section aria-label="민감도 계산 결과" className="risk-1d-results">
    <h4>조건별 결과</h4>
    {group.variable === 'sale_price' && <p className="muted">{riskTargetScope(group)} 변경된 분양가는 공고의 관측값이 아니라 가정상 실험값입니다.</p>}
    <p className="muted">
      {partialEffectOnly
        ? (group.variable === 'construction_cost'
            ? '부분 분석 (공사비 단독) · 금융 전 비용 변동 영향만 산정하며 전체 사업이익 및 손익 판정은 미산정입니다.'
            : '부분 분석 (분양가 단독) · 일반분양 수입 변동 영향만 산정하며 전체 사업이익 및 손익 판정은 미산정입니다.')
        : `가정에 따른 계산 · ${group.baseline.run.comparison_basis.coverage === 'partial' ? '일부 비용만 포함' : '입력한 비용 범위 기준'}`}
    </p>
    {goal && <p>목표 · {goalLabels[goal.metric]} {formatAmount(goal.target)}원</p>}
    <div className="risk-table" role="region" aria-label="스크롤 가능한 민감도 결과 표" tabIndex={0}>
      <table><caption>{label} · 입력 순서</caption>
        <thead><tr>{['조건', '기준 → 실험 · 변화량', '상태',
          ...(partialEffectOnly
            ? [group.variable === 'construction_cost' ? '금융 전 비용 (원)' : '일반분양 수입 (원)']
            : ['사업이익 (원)', '최대 부족액 (원)', '최초 부족 월', ...(group.points.some(point => point.metrics?.revenue) ? ['범위 지표 (원)'] : [])]),
          ...(goal ? ['목표 충족'] : [])].map(head => <th key={head} scope="col">{head}</th>)}</tr></thead>
        <tbody>{group.points.map((point, index) => {
          const metrics = point.metrics;
          const change = point.baseline_value === null ? null : riskChange(point.baseline_value, point.value);
          const goalMet = goal && meetsGoal(metrics?.[goal.metric].alternative ?? null, goal);
          return <tr key={index}>
            <th scope="row">{index + 1} · {conditions[index]?.trim() ?? String(point.value)} {attempt.modeLabel}</th>
            <td>{point.baseline_value ?? '미산정'} → {point.value} {unit}<br />Δ {change ?? '미산정'}</td>
            <td>{point.state === 'calculated' ? '계산 완료' : '계산 불가'}
              {point.reason && <span className="bad">{RISK_REASON_LABELS[point.reason] ?? '입력 범위나 기준 조건을 확인하세요.'}</span>}</td>
            {partialEffectOnly ? (
              <td>{metricText(group.variable === 'construction_cost' ? metrics?.cost_before_finance : metrics?.revenue)}</td>
            ) : (
              <>
                <td>{metricText(metrics?.scoped_margin_after_finance)}</td>
                <td>{metricText(metrics?.maximum_cash_deficit)}</td>
                <td>{metrics?.first_shortfall_status
                  ? (['baseline', 'alternative'] as const).map(side => shownShortfall(metrics.first_shortfall_month[side], metrics.first_shortfall_status?.[side])).join(' / ')
                  : metrics && point.monthly_deficits?.length ? `${shownMonth(metrics.first_shortfall_month.baseline)} / ${shownMonth(metrics.first_shortfall_month.alternative)}` : '미산정'}</td>
                {group.points.some(point => point.metrics?.revenue) && <td>{([
                  ['수익', metrics?.revenue], ['금융 전 비용', metrics?.cost_before_finance],
                  ['금융 전 부분 수지', metrics?.scoped_margin_before_finance],
                  ['금융 전 최대 누적 부족액', metrics?.pre_financing_max_cash_shortfall],
                  ['이자·수수료', metrics?.finance_cost],
                ] as const).filter(([, m]) => m?.reason === null).map(([lbl, m]) => <div key={lbl}>{lbl} {metricText(m)}</div>)}</td>}
              </>
            )}
            {goal && <td>{goalMet === null ? '미산정' : goalMet ? '충족' : '미충족'}</td>}
          </tr>;
        })}</tbody>
      </table>
    </div>
    {boundary && <p>{boundary}</p>}
  </section>;
}

function baselineIdentityKey(
  session: Session | null,
  result: ReturnType<typeof reviewState.currentResult> | ReturnType<typeof reviewState.currentScopedResult>,
): string {
  if (!session || !result) return '';
  return JSON.stringify([
    session.session_id, session.event_version, session.view.revision,
    session.view.request_sequence, session.view.snapshot_id, result.binding?.input_hash ?? '',
  ]);
}

export function RiskWorkspace({
  api,
  session,
  draftBlocked = false,
  needsRefresh = false,
  busy = false,
  onOpenInput,
  onOpenBaseline,
}: {
  api: ReturnType<typeof createApiClient>;
  session: Session | null;
  draftBlocked?: boolean;
  needsRefresh?: boolean;
  busy?: boolean;
  onOpenInput?: (place: string) => void;
  onOpenBaseline?: () => void;
}) {
  const [useExpandedSaleReferences, setUseExpandedSaleReferences] = useState(false);
  const result = reviewState.currentResult(session) ?? reviewState.currentScopedResult(session);
  const caps = riskCapabilities(session, { busy, needsRefresh, draftBlocked, useExpandedSaleReferences });
  const currentKey = baselineIdentityKey(session, result);
  const analysisKey = currentKey ? JSON.stringify([currentKey, caps.usingExpandedReferences]) : '';

  const [loader] = useState(() => new LatestRequest());
  const [gridRunner] = useState(() => new LatestRequest());
  const [runner] = useState(() => new LatestRequest());

  const [baselineState, setBaselineState] = useState<{ key: string; value: RiskBaseline } | null>(null);
  const baseline = baselineState?.key === currentKey ? baselineState.value : null;
  const [loadError, setLoadError] = useState<ReturnType<typeof errorMessage> | null>(null);
  const [reload, setReload] = useState(0);

  // 2D Heatmap state (default: -10%..+10%, step 5% -> 5x5 = 25 cells)
  const [stepPct, setStepPct] = useState<number>(5);
  const [saleRangePct, setSaleRangePct] = useState<number>(10);
  const [costRangePct, setCostRangePct] = useState<number>(10);
  const [metric, setMetric] = useState<GridMetricKey>('scoped_margin_before_finance');
  const [gridState, setGridState] = useState<{ key: string; grid: RiskGrid } | null>(null);
  const [gridAttempt, setGridAttempt] = useState<GridAttempt | null>(null);
  const [gridCalculating, setGridCalculating] = useState(false);
  const [gridError, setGridError] = useState<{ key: string; code: string; message: string } | null>(null);
  const gridSeq = useRef(0);
  const gridActiveToken = useRef<number | null>(null);

  // Secondary 1D single-variable state
  const [runError, setRunError] = useState<{ key: string; code: string; message: string } | null>(null);
  const [groupState, setGroupState] = useState<{ key: string; group: RiskGroup } | null>(null);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [calculating, setCalculating] = useState(false);
  const singleSeq = useRef(0);
  const singleActiveToken = useRef<number | null>(null);
  const [variable, setVariable] = useState<RiskVariable>('sale_price');
  const [rowId, setRowId] = useState<string | null>(null);
  const [mode, setMode] = useState<InputMode>('absolute');
  const [raw, setRaw] = useState('');
  const [goalMetric, setGoalMetric] = useState<MetricName | ''>('');
  const [goalTarget, setGoalTarget] = useState('');
  const latestKeyRef = useRef(analysisKey);
  latestKeyRef.current = analysisKey;

  useEffect(() => {
    setUseExpandedSaleReferences(false);
  }, [currentKey]);

  useEffect(() => {
    // Clear mode-bound single-axis state, errors, retries, and pending 2D state on baseline or reference-mode change.
    gridRunner.invalidate();
    runner.invalidate();
    gridActiveToken.current = null;
    singleActiveToken.current = null;
    setGridCalculating(false);
    setCalculating(false);
    setGroupState(null);
    setAttempt(null);
    setRunError(null);
    setRowId(null);
    setGridAttempt(null);
    setGridError(null);
    setGridState(prev => (prev && prev.key !== analysisKey && prev.grid.state === 'calculating' ? null : prev));
  }, [analysisKey, gridRunner, runner]);

  useEffect(() => {
    // Explicitly release any invalidated in-flight execution locks and calculating flags.
    gridActiveToken.current = null;
    singleActiveToken.current = null;
    setGridCalculating(false);
    setCalculating(false);
    setBaselineState(null);
    setLoadError(null);
    if (session && result && !draftBlocked && !needsRefresh) {
      const targetKey = currentKey;
      void loader.run(signal => api.riskBaseline(session, signal), outcome => {
        if ('value' in outcome) setBaselineState({ key: targetKey, value: outcome.value });
        else setLoadError(errorMessage(outcome.error));
      });
    }
    return () => {
      loader.invalidate();
      gridRunner.invalidate();
      runner.invalidate();
      gridActiveToken.current = null;
      singleActiveToken.current = null;
    };
  }, [api, loader, gridRunner, runner, reload, currentKey, draftBlocked, needsRefresh]);

  useEffect(() => {
    if (!session || !result) return;
    const saleAvailable = baselineRiskValue(session, 'sale_price', priceRowOptions(session)[0]?.row_id ?? null) !== null;
    const costAvailable = baselineRiskValue(session, 'construction_cost') !== null;
    if (variable === 'sale_price' && !saleAvailable && costAvailable) {
      setVariable('construction_cost'); setMode('percent'); setRaw('');
    } else if (variable === 'construction_cost' && !costAvailable && saleAvailable) {
      setVariable('sale_price'); setMode('percent'); setRaw('');
    }
    if (goalMetric && !isRiskGoalSupported(result, goalMetric)) {
      setGoalMetric(''); setGoalTarget('');
    }
  }, [currentKey]);

  const gridAxes = resolveGridAxes(saleRangePct, costRangePct, stepPct);
  // Keep both slider scales fixed for the selected step. Capacity only limits
  // the value of the axis being edited, never the other slider's position.
  const sliderMaxRange = Math.min(Math.floor((GRID_MAX_AXIS_POINTS - 1) / 2), Math.floor(30 / gridAxes.step)) * gridAxes.step;
  const activeGridError = gridError?.key === analysisKey ? gridError : null;
  const activeGridAttempt = gridAttempt?.baselineKey === analysisKey ? gridAttempt : null;
  const pendingGrid = Boolean(
    gridState?.grid.state === 'calculating'
    && gridState.key === analysisKey
    && activeGridAttempt
    && !draftBlocked
    && !needsRefresh,
  );
  const finishedGrid: FinishedRiskGrid | null = gridState?.grid.state === 'finished' ? gridState.grid : null;
  const gridIsStale = Boolean(
    finishedGrid && (
      !analysisKey || gridState?.key !== analysisKey || draftBlocked || needsRefresh
      || (activeGridError && ['risk_baseline_changed', 'session_not_found', 'binding_mismatch', 'risk_baseline_not_calculable', 'expanded_benchmark_reference_changed'].includes(activeGridError.code))
    ),
  );
  const visibleGrid = gridIsStale ? null : finishedGrid;
  const gridRangeChanged = Boolean(
    visibleGrid && (
      visibleGrid.sale_price_pcts.join(',') !== gridAxes.salePctStrings.join(',')
      || visibleGrid.construction_cost_pcts.join(',') !== gridAxes.costPctStrings.join(',')
    ),
  );
  const gridRetry = Boolean(activeGridError && ['timeout', 'network', 'risk_operation_failed'].includes(activeGridError.code));

  function executeGrid(next: GridAttempt, lookup = false) {
    if (!session || !baseline || !caps.canRun2D || next.baselineKey !== analysisKey || gridActiveToken.current !== null) return;
    const token = ++gridSeq.current;
    gridActiveToken.current = token;
    setGridAttempt(next);
    setGridError(null);
    setGridCalculating(true);
    void gridRunner.run(
      signal => lookup
        ? api.riskGridResult(session, baseline, next.request, signal)
        : api.runRiskGrid(session, baseline, next.request, signal),
      outcome => {
        if (gridActiveToken.current !== token) return;
        gridActiveToken.current = null;
        setGridCalculating(false);
        if (next.baselineKey !== latestKeyRef.current) return;
        if ('value' in outcome) {
          const val = outcome.value;
          setGridState({ key: next.baselineKey, grid: val });
          if (val.state === 'finished') {
            const supported = supportedGridMetrics(val);
            if (supported.length > 0 && !supported.some(item => item.key === metric)) {
              setMetric(supported[0].key);
            }
          }
        } else {
          setGridError({ key: next.baselineKey, ...errorMessage(outcome.error) });
        }
      },
    );
  }

  function runDefaultGrid() {
    if (!caps.canRun2D || !baseline || gridCalculating) return;
    executeGrid({
      baselineKey: analysisKey,
      request: {
        operation_id: crypto.randomUUID(),
        sale_price_pcts: gridAxes.salePcts,
        construction_cost_pcts: gridAxes.costPcts,
        ...(caps.usingExpandedReferences ? { use_expanded_sale_references: true } : {}),
      },
    });
  }

  function handleBlockerAction(place: string) {
    if (place === '__summary__') onOpenBaseline?.();
    else onOpenInput?.(place);
  }

  const preMargin = result
    ? (result.economics?.scoped_margin_before_finance
      ?? (result.status !== 'calculated' && typeof result.scoped_metrics?.scoped_margin_before_finance === 'number'
        ? result.scoped_metrics.scoped_margin_before_finance : null))
    : null;
  const postMargin = result
    ? (result.economics?.scoped_margin_after_finance
      ?? (result.status !== 'calculated' && typeof result.scoped_metrics?.scoped_margin_after_finance === 'number'
        ? result.scoped_metrics.scoped_margin_after_finance : null))
    : null;
  const maxDeficit = result && result.status === 'calculated' ? result.maximum_cash_deficit : null;

  // Secondary 1D calculations (resolve effective variable immediately when only one axis is available)
  const activeVariable: RiskVariable = caps.supportedMode === 'construction_only'
    ? 'construction_cost'
    : caps.supportedMode === 'sale_only'
      ? 'sale_price'
      : variable;
  const rowOptions = session ? priceRowOptions(session, { useExpandedSaleReferences: caps.usingExpandedReferences }) : [];
  const targetRowId = activeVariable !== 'sale_price' || rowOptions.length < 2 ? null :
    rowOptions.find(row => row.row_id === rowId)?.row_id ?? rowOptions[0].row_id;
  const original = session
    ? baselineRiskValue(session, activeVariable, targetRowId, { useExpandedSaleReferences: caps.usingExpandedReferences })
    : null;
  const serverUnit = session ? riskUnit(session, activeVariable) : 'KRW/unit';
  const { unit } = axisCopy(activeVariable, serverUnit);
  const values = original === null ? null : riskValues(raw, activeVariable, mode, original, serverUnit);
  const goal = goalMetric ? { metric: goalMetric, target: /^-?\d+$/.test(goalTarget.trim()) ? Number(goalTarget) : NaN } : null;
  const form = values && riskRunRequest.safeParse({
    operation_id: 'preview', variable: activeVariable, values, goal,
    ...(targetRowId === null ? {} : { row_id: targetRowId }),
    ...(caps.usingExpandedReferences ? { use_expanded_sale_references: true } : {}),
  });
  const modeLabel = mode === 'absolute' ? unit : mode === 'percent' ? '%' : 'bp 변화';
  const activeGroup = groupState?.key === analysisKey ? groupState.group : null;
  const activeAttempt = attempt?.baselineKey === analysisKey ? attempt : null;
  const activeRunError = runError?.key === analysisKey ? runError : null;
  const retry1D = Boolean(activeRunError && ['timeout', 'network', 'risk_operation_failed'].includes(activeRunError.code));

  function execute1D(next: Attempt, lookup = false) {
    if (!session || !baseline || !caps.canRun1D || next.baselineKey !== analysisKey || singleActiveToken.current !== null) return;
    const token = ++singleSeq.current;
    singleActiveToken.current = token;
    setAttempt(next);
    setRunError(null);
    setGroupState(null);
    setCalculating(true);
    void runner.run(
      signal => lookup ? api.riskResult(session, baseline, next.request, signal) :
        api.runRisk(session, baseline, next.request, signal),
      outcome => {
        if (singleActiveToken.current !== token) return;
        singleActiveToken.current = null;
        setCalculating(false);
        if (next.baselineKey !== latestKeyRef.current) return;
        if ('value' in outcome) setGroupState({ key: next.baselineKey, group: outcome.value });
        else setRunError({ key: next.baselineKey, ...errorMessage(outcome.error) });
      },
    );
  }

  const singleAxisOnly = caps.supportedMode === 'construction_only' || caps.supportedMode === 'sale_only';
  const singleVariableContent = session && original !== null ? (
    <div className="risk-secondary-body">
      {singleAxisOnly && (
        <p className="muted" role="status">
          {caps.supportedMode === 'construction_only'
            ? '일반분양 가격이 미확인 상태이므로 금융 전 비용(공사비 축) 변동 영향만 단독 분석합니다. 전체 사업이익 및 손익 판정은 표시하지 않습니다.'
            : '직접 공사비가 미확인 상태이므로 일반분양 수입 변동 영향만 단독 분석합니다. 전체 사업이익 및 손익 판정은 표시하지 않습니다.'}
        </p>
      )}
      <form onSubmit={event => {
        event.preventDefault();
        if (caps.canRun1D && form?.success) execute1D({ request: { ...form.data, operation_id: crypto.randomUUID() }, raw, modeLabel, baselineKey: analysisKey });
      }}>
        <fieldset disabled={calculating || busy || needsRefresh}>
          <legend>독립 실행 조건</legend>
          <div className="fields">
            <label>
              <span id="risk-variable-label">분석 변수</span>
              <select aria-labelledby="risk-variable-label" value={activeVariable} onChange={event => {
                setVariable(event.target.value as RiskVariable); setMode('percent'); setRaw('');
              }}>
                {(['sale_price', 'construction_cost'] as RiskVariable[]).map(value => {
                  const hasBase = baselineRiskValue(
                    session, value, value === 'sale_price' ? targetRowId : null,
                    { useExpandedSaleReferences: caps.usingExpandedReferences },
                  ) !== null;
                  return <option key={value} value={value} disabled={!hasBase}>
                    {axisCopy(value, riskUnit(session, value)).label}{hasBase ? '' : ' · 기준 입력 미확인'}
                  </option>;
                })}
              </select>
            </label>
            {activeVariable === 'sale_price' && rowOptions.length > 1 && (
              <label>
                <span id="risk-row-label">대상 가격 행</span>
                <select aria-labelledby="risk-row-label" value={targetRowId ?? ''} onChange={event => {
                  setRowId(event.target.value); setRaw(''); setGroupState(null); setAttempt(null); setRunError(null);
                }}>
                  {rowOptions.map(row => <option key={row.row_id} value={row.row_id}>{row.row_id} · {row.label}</option>)}
                </select>
              </label>
            )}
            <label>
              <span id="risk-mode-label">입력 방식</span>
              <select aria-labelledby="risk-mode-label" value={mode} onChange={event => { setMode(event.target.value as InputMode); setRaw(''); }}>
                <option value="absolute">절대값 ({unit})</option>
                <option value="percent">기준 대비 증감 (%)</option>
              </select>
            </label>
          </div>
          <p>현재 기준값 · {original === null ? '미산정' : `${original} ${unit}`}</p>
          {activeVariable === 'sale_price' && <p id="risk-price-scope" className="muted">{salePriceScope(session, targetRowId, { useExpandedSaleReferences: caps.usingExpandedReferences })}</p>}
          <label>실험 조건 ({modeLabel})
            <textarea required rows={2} maxLength={2112} value={raw} onChange={event => setRaw(event.target.value)}
              aria-describedby={activeVariable === 'sale_price' ? 'risk-input-help risk-price-scope' : 'risk-input-help'} />
          </label>
          <p id="risk-input-help" className="muted">쉼표나 줄바꿈으로 최대 64개를 구분하세요.</p>
          <div className="fields">
            <label>
              <span id="risk-goal-label">목표 지표 (선택)</span>
              <select aria-labelledby="risk-goal-label" value={goalMetric} onChange={event => setGoalMetric(event.target.value as typeof goalMetric)}>
                <option value="">목표 없음</option>
                {Object.entries(goalLabels).map(([value, label]) => {
                  const goalSupported = isRiskGoalSupported(result, value as MetricName);
                  return <option key={value} value={value} disabled={!goalSupported}>
                    {label}{goalSupported ? '' : ' · 해당 지표 미산정'}
                  </option>;
                })}
              </select>
            </label>
            {goalMetric && (
              <label>목표 금액 (원)
                <GroupedNumberInput required min={goalMetric === 'maximum_cash_deficit' ? 0 : -Number.MAX_SAFE_INTEGER}
                  value={goalTarget} onRawChange={setGoalTarget} />
              </label>
            )}
          </div>
          <button type="submit" disabled={!caps.canRun1D || !form?.success}>단일 변수 분석</button>
        </fieldset>
      </form>
      {activeRunError && <p role="alert" className="bad">{activeRunError.message}</p>}
      {activeAttempt && (retry1D || activeGroup?.state === 'calculating') && (
        <button type="button" disabled={calculating || !caps.canRun1D} onClick={() => execute1D(activeAttempt, !retry1D)}>
          {retry1D ? '동일 작업 다시 요청' : '계산 결과 다시 조회'}
        </button>
      )}
      {activeGroup?.state === 'finished' && activeAttempt && (
        <>
          {activeGroup.reference_assumptions && (
            <p className="muted" role="status">
              확장 시장 참고 분양가 가정 기반 민감도 분석입니다. Finance 기준 시나리오와 사업수지 결과는 변경되지 않았습니다.
            </p>
          )}
          <SingleAxisResults group={activeGroup} attempt={activeAttempt} />
        </>
      )}
    </div>
  ) : null;

  return (
    <div className="risk-2d-workspace">
      <div className="risk-header-row">
        <div className="risk-title-group">
          <h3 id="risk-heading">민감도 분석</h3>
          {caps.badge && (
            <span className={`cv-badge ${caps.state === 'partial' ? 'cv-b-stone' : 'cv-b-sand'}`}>
              {caps.badge}
            </span>
          )}
        </div>
        <div className="risk-header-actions">
          <button
            type="button"
            className="peak-button pf-primary"
            disabled={!caps.canRun2D || !baseline || gridCalculating}
            onClick={runDefaultGrid}
          >
            {gridCalculating ? `분석 중 (${gridAxes.count}개)...` : '분석 실행'}
          </button>
        </div>
      </div>

      {caps.blockers.length > 0 && (
        <div className="risk-blocker-bar" role="status">
          <ul>
            {caps.blockers.map(item => (
              <li key={item.place + item.label}>
                <span>{item.label}</span>
                {(item.place === '__summary__' ? onOpenBaseline : onOpenInput) && (
                  <button type="button" className="cv-link-button" onClick={() => handleBlockerAction(item.place)}>
                    {item.actionLabel} →
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {loadError && caps.hasResult && !draftBlocked && !needsRefresh && (
        <div className="risk-blocker-bar is-error" role="alert">
          <span>{loadError.message}</span>
          <button type="button" className="cv-link-button" onClick={() => { setLoadError(null); setReload(v => v + 1); }}>
            기준 다시 조회
          </button>
        </div>
      )}

      <div className="risk-baseline-strip" aria-label="기준 조건 요약">
        <div className="risk-baseline-item">
          <span className="risk-meta-label">분양가 기준</span>
          <strong>
            {caps.salePrice.available
              ? `${caps.usingExpandedReferences ? '확장 시장 참고 분양가 포함' : '주택형별 가격 기준'} (${caps.salePrice.eligibleRows}개 행 · ${caps.salePrice.eligibleUnits.toLocaleString('ko-KR')}세대)`
              : '분양가 미입력'}
          </strong>
          {caps.salePrice.unavailableRows > 0 && (
            <small>미확정 가격 행 {caps.salePrice.unavailableRows}건 제외</small>
          )}
          {caps.expandedReferences.length > 0 && (
            <div style={{ marginTop: 4 }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '0.84em' }}>
                <input
                  type="checkbox"
                  checked={useExpandedSaleReferences}
                  disabled={gridCalculating || calculating}
                  onChange={event => setUseExpandedSaleReferences(event.target.checked)}
                />
                <span>확장 시장 참고 분양가 적용 (Risk 분석 전용 · Finance 미반영)</span>
              </label>
              <small style={{ display: 'block', marginTop: 2 }}>
                {caps.expandedReferences.map(ref => (
                  `${ref.type_id ? `${ref.type_id} ` : ''}참고 분양가 ${formatCompactSalePrice(ref.resolved_price_krw)} (${formatBenchmarkEvidenceDetail(ref, { compact: true })})`
                )).join(' / ')}
              </small>
            </div>
          )}
        </div>
        <div className="risk-baseline-item">
          <span className="risk-meta-label">공사비 기준</span>
          <strong>
            {caps.constructionCost.available
              ? formatConstructionValue(caps.constructionCost.baselineValue, caps.constructionCost.unit)
              : '공사비 미입력'}
          </strong>
          {caps.constructionCost.available && (
            <small>{caps.constructionCost.mode === 'total' ? '직접 공사비 총액 기준' : '면적당 직접 공사비 기준'}</small>
          )}
        </div>
        {(preMargin !== null || postMargin !== null || maxDeficit !== null) && (
          <div className="risk-baseline-item is-metrics">
            <span className="risk-meta-label">현재 기준 수지</span>
            <div className="risk-baseline-pills">
              {preMargin !== null && <span>금융 전 <strong>{formatCompactKrw(preMargin)}</strong></span>}
              {postMargin !== null && <span>금융 후 <strong>{formatCompactKrw(postMargin)}</strong></span>}
              {maxDeficit !== null && <span>최대 부족액 <strong>{formatCompactKrw(maxDeficit)}</strong></span>}
            </div>
          </div>
        )}
      </div>

      <section className="risk-range-card" aria-label="분석 범위 설정">
        <div className="risk-range-controls">
          <label className="risk-slider-field">
            <span className="risk-slider-head">
              <span>분양가 범위</span>
              <strong>±{gridAxes.saleRange}%</strong>
            </span>
            <input
              type="range"
              aria-label="분양가 분석 범위 (%)"
              min={gridAxes.step}
              max={sliderMaxRange}
              step={gridAxes.step}
              value={gridAxes.saleRange}
              disabled={gridCalculating}
              onChange={event => {
                const value = Math.min(gridAxes.saleMaxRange, Number(event.target.value));
                event.currentTarget.value = String(value);
                setSaleRangePct(value);
              }}
            />
          </label>
          <label className="risk-slider-field">
            <span className="risk-slider-head">
              <span>공사비 범위</span>
              <strong>±{gridAxes.costRange}%</strong>
            </span>
            <input
              type="range"
              aria-label="공사비 분석 범위 (%)"
              min={gridAxes.step}
              max={sliderMaxRange}
              step={gridAxes.step}
              value={gridAxes.costRange}
              disabled={gridCalculating}
              onChange={event => {
                const value = Math.min(gridAxes.costMaxRange, Number(event.target.value));
                event.currentTarget.value = String(value);
                setCostRangePct(value);
              }}
            />
          </label>
          <label className="risk-step-field">
            <span>분석 간격</span>
            <select
              aria-label="분석 간격"
              value={String(gridAxes.step)}
              disabled={gridCalculating}
              onChange={event => {
                const next = resolveGridAxes(gridAxes.saleRange, gridAxes.costRange, Number(event.target.value));
                setStepPct(next.step);
                setSaleRangePct(next.saleRange);
                setCostRangePct(next.costRange);
              }}
            >
              {GRID_STEP_OPTIONS.map(opt => <option key={opt} value={String(opt)}>{opt}%</option>)}
            </select>
          </label>
        </div>
        <div className="risk-range-summary" role="status">
          <span>
            {gridAxes.salePcts.length} × {gridAxes.costPcts.length} = <strong>{gridAxes.count}개 조합</strong> (기준 0% 포함 · 최대 {GRID_MAX_CELLS}개)
          </span>
          {visibleGrid && (
            <span className="risk-run-status">
              {gridRangeChanged
                ? '분석 범위가 변경되었습니다 · 분석 실행을 눌러 새 범위로 계산하세요.'
                : `계산 완료 · ${visibleGrid.cells.filter(c => c.state === 'calculated').length}/${visibleGrid.cells.length}개 유효${visibleGrid.elapsed_ms !== null ? ` (${visibleGrid.elapsed_ms}ms)` : ''}${visibleGrid.reference_assumptions ? ' · 확장 시장 참고 분양가 가정 기반 (Finance 미변경)' : ''}`}
            </span>
          )}
        </div>
      </section>

      {activeGridError && (
        <div className="risk-blocker-bar is-error" role="alert">
          <span>{activeGridError.message}</span>
          {activeGridAttempt && gridRetry && (
            <button type="button" className="cv-link-button" disabled={gridCalculating || !caps.canRun2D || !baseline}
              onClick={() => executeGrid(activeGridAttempt, false)}>
              동일 분석 다시 요청
            </button>
          )}
        </div>
      )}

      {pendingGrid && activeGridAttempt && (
        <div className="risk-blocker-bar" role="status">
          <span>서버에서 민감도 조합을 계산 중입니다.</span>
          <button type="button" className="cv-link-button" disabled={gridCalculating || !caps.canRun2D || !baseline}
            onClick={() => executeGrid(activeGridAttempt, true)}>
            계산 결과 다시 조회
          </button>
        </div>
      )}

      <Heatmap
        grid={singleAxisOnly ? null : visibleGrid}
        salePcts={gridAxes.salePctStrings}
        costPcts={gridAxes.costPctStrings}
        metric={metric}
        onMetricChange={setMetric}
        stale={gridIsStale}
        calculating={gridCalculating}
      />

      {singleVariableContent && (
        <details className="risk-secondary-mode">
          <summary>{singleAxisOnly
            ? (caps.supportedMode === 'construction_only' ? '공사비 단독 민감도 분석' : '분양가 단독 민감도 분석')
            : '단일 변수 세부 분석 (특정 가격 행·목표 경계)'}</summary>
          {singleVariableContent}
        </details>
      )}
    </div>
  );
}
