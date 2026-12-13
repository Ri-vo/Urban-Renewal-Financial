import { GroupedNumberInput } from '../finance/GroupedNumberInput';
import { useEffect, useRef, useState } from 'react';
import { ApiError, LatestRequest } from '../../api';
import type { createApiClient } from '../../api';
import { comparisonAmount } from '../scenario-comparison/ScenarioComparison';
import type { Session } from '../../contracts';
import { PfEvidenceSearch } from '../finance/PfEvidenceSearch';
import { FinanceCostDisclosure, FinanceSafetyDisclosure } from '../finance/FinanceResults';
import { baselineRiskValue, priceRowOptions, riskRunRequest, riskTargetScope, riskUnit, salePriceScope } from './risk-contract';
import type { RiskBaseline, RiskGroup, RiskRequest, RiskVariable, ShortfallStatus } from './risk-contract';
import { riskChange, riskValues } from './risk-input';
import type { InputMode } from './risk-input';
import { reviewState } from '../../state';

const axes: Partial<Record<RiskVariable, { label: string; unit: string }>> = {
  sale_price: { label: '일반분양 단가 · 대상 가격 행', unit: '원/세대' },
  construction_cost: { label: '직접 공사비 단가', unit: '원/㎡' },
};
// Explicit-total baselines vary the total itself (same input as P33 and Fixed Stress).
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
const reasonLabels: Record<string, string> = {
  partial_coverage: '부분 비용 범위',
  pf_evidence_changed_or_unavailable: '공시 근거가 변경되었거나 현재 확인할 수 없습니다. Finance에서 다시 확인하세요.',
  financing_cost_requires_debt_schedule: '월초 잔액 기준 금리는 제거된 차입 일정에 의존해 계산에 반영되지 않습니다.',
  interest_rate_not_used_by_current_mode: '이자를 직접 입력한 일정에는 금리 변화를 적용할 수 없습니다.',
  duplicate_point: '같은 절대값의 앞선 조건을 확인하세요.',
  risk_target_row_unavailable: '대상 가격 행이 없거나 세대수가 확정되지 않았습니다. 가격 행을 다시 선택하세요.',
  invalid_or_missing_point_input: '입력 단위와 허용 범위를 확인하세요.',
  calculation_timeout: '이 조건의 계산 시간이 초과되었습니다. 새 계산으로 다시 시도하세요.',
  calculation_failed: '이 조건의 계산이 실패했습니다. 새 계산으로 다시 시도하세요.',
  invalid_run_binding: '이 조건을 기준 Run에 연결할 수 없습니다.',
  risk_baseline_changed: '기준 조건이 바뀌었습니다. 상단에서 현재 조건을 재산정한 뒤 다시 실행하세요.',
  risk_baseline_not_calculable: '기준 산정 결과에 유효한 수입 또는 직접공사비 입력이 없거나 VAT·금융비 범위가 미확인입니다. 상세 조건에서 확인 후 재산정하세요.',
  binding_mismatch: '기준 또는 결과의 연결이 최신 상태와 다릅니다. 상단에서 현재 조건을 다시 계산하세요.',
  session_not_found: '세션을 사용할 수 없습니다. 검토 대상 또는 직접 조건 입력을 다시 선택하세요.',
  risk_operation_not_found: '이 계산을 조회할 수 없습니다. 새 계산으로 다시 시도하세요.',
  missing_or_invalid_numeric_value: '기초 현금 또는 금융·수납 일정이 없어 이 범위에서 미산정',
  timeout: '응답 시간이 초과되었습니다. 동일 작업을 다시 요청할 수 있습니다.',
  network: '연결을 확인한 뒤 다시 시도하세요.',
};

function errorMessage(error: unknown) {
  const code = error instanceof ApiError ? error.message : 'invalid_response';
  return { code, message: reasonLabels[code] ?? '민감도 조건이나 기준 입력을 완료할 수 없습니다. 상세 조건에서 입력을 확인하고 다시 산정하세요.' };
}

type Finished = Extract<RiskGroup, { state: 'finished' }>;
type MetricName = keyof typeof goalLabels;
type Attempt = { request: RiskRequest; raw: string; modeLabel: string };

function shownMonth(month: string | null) {
  return month ?? '부족 없음';
}

function shownShortfall(month: string | null, status: ShortfallStatus | undefined) {
  return status === 'not_calculated' ? '미산정' : shownMonth(month);
}

function meetsGoal(amount: number | null, goal: NonNullable<RiskRequest['goal']>) {
  return amount === null ? null : goal.metric === 'scoped_margin_after_finance' ? amount >= goal.target : amount <= goal.target;
}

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

type ChartMetric = MetricName | 'scoped_margin_before_finance' | 'cost_before_finance' | 'revenue';

function Bars({ group, metric, label }: { group: Finished; metric: ChartMetric; label: string }) {
  const values = group.points.map(point => point.metrics?.[metric]?.alternative ?? null);
  if (values.every(value => value === null)) return <p>{label} · 표시할 유효 지점 없음</p>;
  const min = Math.min(0, ...values.flatMap(value => value === null ? [] : [value]));
  const max = Math.max(0, ...values.flatMap(value => value === null ? [] : [value]));
  const x = (value: number) => 50 + (value - min) / (max - min || 1) * 260;
  return <figure className="risk-chart">
    <figcaption>{label} (원) · 조건별 계산값</figcaption>
    <svg role="img" aria-label={`${label} 막대 그래프. 조건 순서와 정확한 금액은 결과 표에 있습니다.`}
      viewBox={`0 0 330 ${values.length * 24 + 8}`}>
      <line x1={x(0)} x2={x(0)} y1="0" y2={values.length * 24 + 8} stroke="currentColor" />
      {values.map((value, index) => <g key={index}>
        <text x="5" y={index * 24 + 19}>{index + 1}</text>
        {value === 0 && <circle cx={x(0)} cy={index * 24 + 14} r="4" />}
        {value !== null && value !== 0 && <rect x={Math.min(x(0), x(value))} y={index * 24 + 7}
          width={Math.abs(x(value) - x(0))} height="14" />}
      </g>)}
    </svg>
  </figure>;
}

function Results({ group, attempt }: { group: Finished; attempt: Attempt }) {
  const { label, unit } = axisCopy(group.variable, group.points[0]?.unit ?? '');
  const conditions = attempt.raw.split(/[,\n]/);
  const { goal } = group;
  const boundary = boundaryText(group);
  return <section aria-label="민감도 계산 결과">
    <h3>조건별 결과</h3>
    {group.variable === 'sale_price' && <p className="muted">{riskTargetScope(group)} 변경된 분양가는 공고의 관측값이 아니라 가정상 실험값입니다.</p>}
    <p className="muted">가정에 따른 계산 · {group.baseline.run.comparison_basis.coverage === 'partial' ? '일부 비용만 포함' : '입력한 비용 범위 기준'}</p>
    <p>금액 표기 순서는 기준 / 실험 / 차이(실험 − 기준)입니다. 최초 부족 월은 월말 부족액이 0보다 큰 첫 달입니다.</p>
    {goal && <p>목표 · {goalLabels[goal.metric]} {comparisonAmount(goal.target)}원</p>}
    <div className="risk-table" role="region" aria-label="스크롤 가능한 민감도 결과 표" tabIndex={0}>
      <table><caption>{label} · 입력 순서</caption>
        <thead><tr>{['조건', '기준 → 실험 · 변화량', 'Run · 상태', '사업이익 (원)', '최대 부족액 (원)',
          '최초 부족 월', ...(group.points.some(point => point.metrics?.revenue) ? ['범위 지표 (원)'] : []), ...(goal ? ['목표 충족'] : [])].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{group.points.map((point, index) => {
          const metrics = point.metrics;
          const change = point.baseline_value === null ? null : riskChange(point.baseline_value, point.value);
          const goalMet = goal && meetsGoal(metrics?.[goal.metric].alternative ?? null, goal);
          return <tr key={index}>
            <th scope="row">{index + 1} · {conditions[index]?.trim() ?? String(point.value)} {attempt.modeLabel}</th>
            <td>{point.baseline_value ?? '미산정'} → {point.value} {unit}<br />Δ {change ?? '미산정'}</td>
            <td>{point.state === 'calculated' ? '계산 완료' : '계산 불가'}
              {point.reason && <span className="bad">{reasonLabels[point.reason] ?? '입력 범위나 기준 조건을 확인하세요.'}</span>}</td>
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
            ] as const).filter(([, metric]) => metric?.reason === null).map(([label, metric]) => <div key={label}>{label} {metricText(metric)}</div>)}</td>}
            {goal && <td>{goalMet === null ? '미산정' : goalMet ? '충족' : '미충족'}</td>}
          </tr>;
        })}</tbody>
      </table>
    </div>
    {boundary && <p>{boundary}</p>}
    <div className="risk-charts">
      {group.points.some(point => typeof point.metrics?.scoped_margin_after_finance?.alternative === 'number')
        ? <>
          <Bars group={group} metric="scoped_margin_after_finance" label="금융 후 부분 수지" />
          <Bars group={group} metric="maximum_cash_deficit" label="최대 부족액" />
        </>
        : <>
          {group.points.some(point => typeof point.metrics?.scoped_margin_before_finance?.alternative === 'number') &&
            <Bars group={group} metric="scoped_margin_before_finance" label="금융 전 부분 수지" />}
          {group.points.some(point => typeof point.metrics?.cost_before_finance?.alternative === 'number') &&
            <Bars group={group} metric="cost_before_finance" label="직접공사비" />}
          {group.points.some(point => typeof point.metrics?.revenue?.alternative === 'number') &&
            <Bars group={group} metric="revenue" label="일반분양 수입" />}
        </>}
    </div>
  </section>;
}

function metricText(metric: NonNullable<Finished['points'][number]['metrics']>[MetricName] | undefined) {
  if (!metric || metric.reason) return metric?.reason ? `미산정 (${reasonLabels[metric.reason] ?? '일부 입력 미확인'})` : '미산정';
  return [metric.baseline, metric.alternative, metric.delta].map(comparisonAmount).join(' / ');
}

export function RiskWorkspace({ api, session }: { api: ReturnType<typeof createApiClient>; session: Session | null }) {
  const result = reviewState.currentResult(session) ?? reviewState.currentScopedResult(session);
  const [loader] = useState(() => new LatestRequest());
  const [runner] = useState(() => new LatestRequest());
  const [baseline, setBaseline] = useState<RiskBaseline | null>(null);
  const [loadError, setLoadError] = useState<ReturnType<typeof errorMessage> | null>(null);
  const [runError, setRunError] = useState<ReturnType<typeof errorMessage> | null>(null);
  const [group, setGroup] = useState<RiskGroup | null>(null);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [calculating, setCalculating] = useState(false);
  const lock = useRef(false);
  const [reload, setReload] = useState(0);
  const [variable, setVariable] = useState<RiskVariable>('sale_price');
  // #299: the chosen sale-price row; null keeps the first row, as with a single row.
  const [rowId, setRowId] = useState<string | null>(null);
  const [mode, setMode] = useState<InputMode>('percent');
  const [raw, setRaw] = useState('');
  const [goalMetric, setGoalMetric] = useState<MetricName | ''>('');
  const [goalTarget, setGoalTarget] = useState('');
  const [pfDates, setPfDates] = useState({maturity:'',draw:'',alternativeMaturity:'',alternativeDraw:''});
  const [pfResult,setPfResult] = useState<{base:string;alternative:string}|null>(null);
  const [pfError,setPfError] = useState('');

  useEffect(() => {
    if (!session || !result) return;
    const saleAvailable = baselineRiskValue(session, 'sale_price', priceRowOptions(session)[0]?.row_id ?? null) !== null;
    const costAvailable = baselineRiskValue(session, 'construction_cost') !== null;
    if (variable === 'sale_price' && !saleAvailable && costAvailable) {
      setVariable('construction_cost');
      setMode('percent');
      setRaw('');
    } else if (variable === 'construction_cost' && !costAvailable && saleAvailable) {
      setVariable('sale_price');
      setMode('percent');
      setRaw('');
    }
    if (goalMetric && !isRiskGoalSupported(result, goalMetric)) {
      setGoalMetric('');
      setGoalTarget('');
    }
  }, [session?.session_id, session?.event_version, result?.binding?.input_hash]);

  useEffect(() => {
    if (session && result) {
      void loader.run(signal => api.riskBaseline(session, signal), outcome => {
        if ('value' in outcome) setBaseline(outcome.value);
        else setLoadError(errorMessage(outcome.error));
      });
    }
    return () => { loader.invalidate(); runner.invalidate(); };
  }, [api, loader, reload, result, runner, session]);

  if (!session || !result) return <>
    <p role="status">민감도 분석을 실행하려면 먼저 상단에서 사업수지를 산정(또는 재산정)하세요.</p>
    <FinanceSafetyDisclosure session={session} current={false} />
  </>;
  if (!baseline) return loadError ? <>
    <p role="status" className="bad">{loadError.message}</p>
    <button type="button" onClick={() => { setLoadError(null); setReload(value => value + 1); }}>기준 다시 조회</button>
  </> : <p role="status">기준 Run 조회 중</p>;

  const coverage = baseline.run.comparison_basis.coverage;
  const rowOptions = priceRowOptions(session);
  // Several rows make the target explicit (first row unless chosen); a single row behaves as before.
  const targetRowId = variable !== 'sale_price' || rowOptions.length < 2 ? null :
    rowOptions.find(row => row.row_id === rowId)?.row_id ?? rowOptions[0].row_id;
  const original = baselineRiskValue(session, variable, targetRowId);
  const serverUnit = riskUnit(session, variable);
  const { unit } = axisCopy(variable, serverUnit);
  const values = original === null ? null : riskValues(raw, variable, mode, original, serverUnit);
  const goal = goalMetric ? { metric: goalMetric, target: /^-?\d+$/.test(goalTarget.trim()) ? Number(goalTarget) : NaN } : null;
  const form = values && riskRunRequest.safeParse({ operation_id: 'preview', variable, values, goal,
    ...(targetRowId === null ? {} : { row_id: targetRowId }) });
  const modeLabel = mode === 'absolute' ? unit : mode === 'percent' ? '%' : 'bp 변화';
  const stale = !!runError && ['risk_baseline_changed', 'session_not_found', 'binding_mismatch', 'risk_baseline_not_calculable'].includes(runError.code);
  if (stale) return <p role="alert" className="bad">{runError.message}</p>;
  const retry = !!runError && ['timeout', 'network', 'risk_operation_failed'].includes(runError.code);

  function execute(next: Attempt, lookup = false) {
    if (!session || !baseline || lock.current) return;
    lock.current = true;
    setAttempt(next);
    setRunError(null);
    setGroup(null);
    setCalculating(true);
    void runner.run(signal => lookup ? api.riskResult(session, baseline, next.request, signal) :
      api.runRisk(session, baseline, next.request, signal), outcome => {
      lock.current = false;
      setCalculating(false);
      if ('value' in outcome) setGroup(outcome.value);
      else setRunError(errorMessage(outcome.error));
    });
  }

  return <>
    <div className="risk-baseline-card" style={{background:'white',border:'1px solid #e5e2de',borderRadius:12,padding:16,marginBottom:18}}>
    <h4 style={{margin:'0 0 12px'}}>기준 사업수지</h4>
    <dl aria-label="민감도 기준 지표" style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(150px,1fr))",gap:16,margin:"0"}}>
      <div><dt>기준 금융 전 부분 수지 (원)</dt><dd>{comparisonAmount(result.economics?.scoped_margin_before_finance ?? (result.status !== 'calculated' && typeof result.scoped_metrics?.scoped_margin_before_finance === 'number' ? result.scoped_metrics.scoped_margin_before_finance : null))}</dd></div>
      <div><dt>기준 금융 전 최대 누적 부족액 (원)</dt><dd>{comparisonAmount(result.pre_financing_summary?.maximum_cash_shortfall ?? (result.status !== 'calculated' && typeof result.scoped_metrics?.pre_financing_max_cash_shortfall === 'number' ? result.scoped_metrics.pre_financing_max_cash_shortfall : null))}</dd></div>
      <div><dt>기준 금융 후 부분 수지 (원)</dt><dd>{comparisonAmount(result.economics?.scoped_margin_after_finance ?? (result.status !== 'calculated' && typeof result.scoped_metrics?.scoped_margin_after_finance === 'number' ? result.scoped_metrics.scoped_margin_after_finance : null))}</dd></div>
      <div><dt>기준 최대 부족액 (원)</dt><dd>{comparisonAmount(result.status === 'calculated' ? result.maximum_cash_deficit : null)}</dd></div>
      <div><dt>기준 최초 부족 월</dt><dd>{result.periods ? shownMonth(result.periods.find(row => row.cash_deficit > 0)?.month ?? null) : '미산정'}</dd></div>
    </dl>
    <p className="muted" style={{marginBottom:0}}>미산정 지표는 상세 조건에서 기준 입력을 확인하세요.</p>
    </div>
    <FinanceCostDisclosure assumption={result.finance_cost_assumption}
      scenarios={result.status === 'calculated' ? undefined : result.finance_cost_scenarios} />
    <form onSubmit={event => {
      event.preventDefault();
      if (form?.success) execute({ request: { ...form.data, operation_id: crypto.randomUUID() }, raw, modeLabel });
    }}>
      <fieldset disabled={calculating}>
        <legend>분석 조건</legend>
        <div className="fields">
          <label><span id="risk-variable-label">분석 변수</span><select aria-labelledby="risk-variable-label" value={variable} onChange={event => {
            setVariable(event.target.value as RiskVariable); setMode('percent'); setRaw('');
          }}>{(['sale_price', 'construction_cost'] as RiskVariable[]).map(value => {
            const hasBaseline = baselineRiskValue(session, value, value === 'sale_price' ? targetRowId : null) !== null;
            return <option key={value} value={value} disabled={!hasBaseline}>{axisCopy(value, riskUnit(session, value)).label}{hasBaseline ? '' : ' · 기준 입력 미확인'}</option>;
          })}</select></label>
          {variable === 'sale_price' && rowOptions.length > 1 && <label><span id="risk-row-label">대상 가격 행</span>
            <select aria-labelledby="risk-row-label" value={targetRowId ?? ''} onChange={event => {
              // A different row has its own baseline price: drop the conditions and the shown result.
              setRowId(event.target.value); setRaw(''); setGroup(null); setAttempt(null); setRunError(null);
            }}>{rowOptions.map(row => <option key={row.row_id} value={row.row_id}>{row.row_id} · {row.label}</option>)}</select></label>}
          <label><span id="risk-mode-label">입력 방식</span><select aria-labelledby="risk-mode-label" value={mode} onChange={event => { setMode(event.target.value as InputMode); setRaw(''); }}>
            <option value="absolute">절대값 ({unit})</option>
            <option value="percent">기준 대비 증감 (%)</option>
          </select></label>
        </div>
        <p>현재 기준값 · {original === null
          ? (variable === 'sale_price'
            ? '미산정 · 상세 조건 → 일반분양 주택형별 가격에서 분양가·세대수를 입력하세요.'
            : '미산정 · 요약 또는 상세 조건 → 공사비 산정 기준에서 공사비 단가·총액을 입력하세요.')
          : `${Number(original).toLocaleString('ko-KR', { maximumFractionDigits: 12 })} ${unit}`}</p>
        {variable === 'sale_price' && <p id="risk-price-scope" className="muted">{salePriceScope(session, targetRowId)} 실험 가격은 원 공고의 관측값이 아닌 가정입니다.</p>}
        <div id="risk-input-help" style={{margin:'12px 0'}}>
          <span>변화 조건 ({modeLabel})</span>
          <div style={{display:'flex',flexWrap:'wrap',gap:8,margin:'8px 0'}}>
            {raw.split(/[,\n]/).map((condition, index, items) => <div key={index} style={{display:'flex',alignItems:'center',gap:4}}>
              <input aria-label={`변화 조건 ${index+1}`} inputMode="decimal" maxLength={32}
                style={{width:120}} value={condition} onChange={event => setRaw(items.map((item,i)=>i===index?event.target.value.replace(/[,\n]/g,''):item).join(','))} />
              {items.length>1 && <button type="button" aria-label={`조건 ${index+1} 삭제`} onClick={()=>setRaw(items.filter((_,i)=>i!==index).join(','))}>×</button>}
            </div>)}
            <button type="button" disabled={raw.split(/[,\n]/).length>=64} onClick={()=>setRaw(raw+',')}>+ 조건 추가</button>
            {mode==='percent' && <button type="button" onClick={()=>setRaw('-10,-5,5,10')}>±5·10% 입력</button>}
          </div>
          <p className="muted">최대 64개 조건 · 금액은 허용 단위에 맞게 입력하세요.</p>
        </div>
        <p role="status" className="risk-preview">{values ? `실행 순서 (${unit}) · ${values.join(' → ')}` :
          raw ? '적용값을 만들 수 없습니다. 입력 단위, 자릿수, 음수 여부를 확인하세요.' : '실험 조건을 입력하세요.'}</p>
        <div className="fields">
          <label><span id="risk-goal-label">목표 지표 (선택)</span><select aria-labelledby="risk-goal-label" value={goalMetric} onChange={event => setGoalMetric(event.target.value as typeof goalMetric)}>
            <option value="">목표 없음</option>
            {Object.entries(goalLabels).map(([value, label]) => {
              const goalSupported = isRiskGoalSupported(result, value as MetricName);
              return <option key={value} value={value} disabled={!goalSupported}>{label}{goalSupported ? '' : ' · 해당 지표 미산정'}</option>;
            })}
          </select></label>
          {goalMetric && <label>목표 금액 (원)<GroupedNumberInput required min={goalMetric === 'maximum_cash_deficit' ? 0 : -Number.MAX_SAFE_INTEGER}
            value={goalTarget} onRawChange={setGoalTarget} /></label>}
        </div>
        {goalMetric && goalTarget && goal && !riskRunRequest.shape.goal.safeParse(goal).success &&
          <p className="bad">목표 금액은 정수 원으로 입력하세요. 부족액 목표는 0 이상이어야 합니다.</p>}
        <button type="submit" disabled={!form?.success}>민감도 분석</button>
      </fieldset>
    </form>
    <p role="status">{calculating ? '민감도 계산 중' : group?.state === 'calculating' ? '서버에서 계산 중입니다. 결과를 다시 조회하세요.' :
      group?.state === 'finished' ? `계산 응답 · ${group.points.filter(point => point.state === 'calculated').length}/${group.points.length}개 유효` : ''}</p>
    {runError && <p role="alert" className="bad">{runError.message}</p>}
    {attempt && (retry || group?.state === 'calculating') && <button type="button" disabled={calculating}
      onClick={() => execute(attempt, !retry)}>{retry ? '동일 작업 다시 요청' : '계산 결과 다시 조회'}</button>}
    {group?.state === 'finished' && attempt && <Results group={group} attempt={attempt} />}
    <p className="muted">가정에 따른 분석이며 실사업 수지, 법적 적합성 및 PF 승인을 확정하지 않습니다.</p>
    <details><summary>금융 근거 및 일정 위험</summary>
    <details><summary>기준 금융 가정과 근거</summary>
      <PfEvidenceSearch key={session.session_id} api={api} session={session} readOnly
        siteId={session.source_selection?.catalog_id ?? session.view.mapping.site_id} />
    </details>
    <details><summary>브릿지 만기와 본PF 인출 지연 확인</summary>
      <p>직접 입력한 예정일의 선후 관계를 비교합니다. 차환 실행이나 현금흐름 계산은 포함하지 않습니다.</p>
      <form onSubmit={event=>{event.preventDefault(); setPfError(''); setPfResult(null);
        void Promise.all([api.pfScheduleRisk(pfDates.maturity,pfDates.draw),api.pfScheduleRisk(pfDates.alternativeMaturity,pfDates.alternativeDraw)])
          .then(([a,b])=>setPfResult({base:a.status,alternative:b.status})).catch(()=>setPfError('일정 조건을 확인하지 못했습니다.'));}}>
        {([['maturity','기준 브릿지 만기'],['draw','기준 본PF 예정 인출일'],['alternativeMaturity','변경 브릿지 만기'],['alternativeDraw','변경 본PF 예정 인출일']] as const).map(([key,label])=><label key={key}>{label}<input type="date" value={pfDates[key]} onChange={e=>{setPfResult(null);setPfDates({...pfDates,[key]:e.target.value});}} /></label>)}
        <button type="submit">일정 위험 비교</button>
      </form>
      {pfResult && <p>기준: {pfResult.base==='undetermined'?'일정 미확정':pfResult.base==='review_required'?'만기 후 인출 · 검토 필요':'만기 이후 지연 없음'} · 변경: {pfResult.alternative==='undetermined'?'일정 미확정':pfResult.alternative==='review_required'?'만기 후 인출 · 검토 필요':'만기 이후 지연 없음'}</p>}
      {pfError && <p role="alert">{pfError}</p>}
    </details>
    </details>
  </>;
}
