import { GroupedNumberInput } from '../finance/GroupedNumberInput';
import { groupedDecimal } from '../finance/money-format';
import { ReverseGraphs } from './ReverseGraphs';
import { useEffect, useRef, useState } from 'react';
import { ApiError, type createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import type { ReverseBaseline, ReverseQuery, ReverseResult, ReverseValue } from './reverse-contract';

const variables: Record<string, string> = {
  sale_price_krw: '일반분양 단가 (원/세대)',
  construction_rate_krw_m2: '공사비 단가 (원/㎡)',
  construction_total_krw: '공사 계약 총액 (원)',
};
const metricNames: Record<string, string> = {
  revenue: '일반분양 수입(R) (원)', cost_before_finance: '직접공사비(C) (원)',
  scoped_margin_before_finance: '금융비용 전 부분 수지(R−C) (원)',
  scoped_margin_after_finance: '금융비용 후 부분 수지(R−C−F) (원)',
  finance_cost: '대출 이자·수수료(F) (원)',
  construction_cost_coverage_ratio: '공사비 커버리지 비율(R/C)',
  construction_and_financing_cost_coverage_ratio: '공사·금융비 커버리지 비율(R/(C+F))',
  additional_funding_required: '범위 내 추가 조달 필요액 (원)',
  remaining_funds: '범위 내 잔여 자금 (원)',
  pre_financing_max_cash_shortfall: '금융 전 최대 누적 부족액 (원)',
  closing_cash: '종료 현금 (원)', maximum_cash_deficit: '최대 미충당 부족액 (원)',
  no_modeled_cash_shortfall: '모형상 월말 자금 부족 없음 (실제 조달 가능성 미판정)',
};
const statusLabel: Record<string, string> = {
  solved: '검증 후보 있음', all_feasible: '평가한 모든 지점이 조건을 충족했습니다.',
  infeasible: '평가 격자에 조건을 충족하는 지점이 없습니다.', incomplete: '미산정 지점이 있어 경계값을 확정할 수 없습니다.',
  unsupported_metric: '이 기준의 회계 범위에서 지원하지 않는 지표입니다.', cancelled: '계산을 취소했습니다.',
  running: '계산 중', failed: '요청을 완료하지 못했습니다.',
};
const boolMetric = (key: string) => key === 'no_modeled_cash_shortfall';
export const ratioMetric = (key: string) =>
  key === 'construction_cost_coverage_ratio' || key === 'construction_and_financing_cost_coverage_ratio';
function formatted(v: ReverseValue | undefined): string {
  if (v == null) return '미산정';
  if (typeof v === 'boolean') return v ? '예' : '아니요';
  if (typeof v === 'string') return BigInt(v).toLocaleString('ko-KR');
  const numerator = BigInt(v.numerator);
  const scaled = (numerator < 0n ? -numerator : numerator) * 10000n / BigInt(v.denominator);
  const percent = (numerator < 0n ? '-' : '') + String(scaled / 100n) + '.' + String(scaled % 100n).padStart(2,'0');
  return `약 ${percent}% (${v.numerator}/${v.denominator})`;
}

function compactDecimal(value: string): string {
  if (!/^-?\d+(?:\.\d+)?$/.test(value)) return '—';
  const [whole, fraction = ''] = value.replace(/^-/, '').split('.');
  const rounded = BigInt(whole + fraction.padEnd(2,'0').slice(0,2)) + (Number(fraction[2] ?? 0) >= 5 ? 1n : 0n);
  if (rounded === 0n && /[1-9]/.test(whole + fraction)) return value.startsWith('-') ? '−0.01 초과' : '0.01 미만';
  return (value.startsWith('-') && rounded !== 0n ? '−' : '') + groupedDecimal(String(rounded / 100n)) + (rounded % 100n ? '.' + String(rounded % 100n).padStart(2,'0').replace(/0$/, '') : '');
}
function summaryValue(v: ReverseValue | undefined) {
  if (v == null) return '—';
  if (typeof v === 'string') return compactDecimal(amountText(v,8));
  if (typeof v === 'boolean') return v ? '예' : '아니요';
  const numerator = BigInt(v.numerator), denominator = BigInt(v.denominator);
  const absolute = numerator < 0n ? -numerator : numerator;
  const scaled = (absolute * 10000n + denominator / 2n) / denominator;
  if (scaled === 0n && numerator !== 0n) return numerator < 0n ? '−0.01% 초과' : '0.01% 미만';
  return (numerator < 0n ? '−' : '') + groupedDecimal(String(scaled / 100n)) + (scaled % 100n ? '.' + String(scaled % 100n).padStart(2,'0').replace(/0$/, '') : '') + '%';
}
const metricGroups = [
  {label:'사업수지', keys:['revenue','cost_before_finance','finance_cost','scoped_margin_before_finance','scoped_margin_after_finance']},
  {label:'비용 충당률', keys:['construction_cost_coverage_ratio','construction_and_financing_cost_coverage_ratio']},
  {label:'자금수지', keys:['additional_funding_required','pre_financing_max_cash_shortfall','maximum_cash_deficit','closing_cash','remaining_funds','no_modeled_cash_shortfall']},
];
const tableMetricName = (key: string) => key === 'no_modeled_cash_shortfall' ? '모형상 월말 자금 부족 없음' : (metricNames[key] ?? key).replace(' (원)','').replace('커버리지 비율','충당률');
function monthValue(value: unknown) {
  return typeof value === 'string' && /^-?\d+$/.test(value) ? summaryValue(value) : '—';
}
function hasMonthValue(row: Record<string,string|boolean> | undefined) {
  return !!row && [row.closing_cash,row.cash_deficit].some(v => typeof v === 'string' && /^-?\d+$/.test(v));
}
const failureMessages: Record<string, string> = {
  p33_invalid_integer: '목표값과 범위는 정수 원 단위로 입력하세요.',
  p33_invalid_target: '지원되는 목표 지표와 비교 조건(>= 또는 <=)을 확인하세요.',
  p33_boolean_required: '현금 부족 없음 목표는 예/아니요 값만 지원합니다.',
  p33_ratio_required: '비율 목표값 형식을 확인하세요.',
  p33_session_busy: '다른 역산 계산이 진행 중입니다. 완료 또는 취소 후 다시 시도하세요.',
  p33_evaluation_capacity: '서버 실행 대기열이 가득 찼습니다. 잠시 후 다시 시도하세요.',
  p33_result_expired: '이전 역산 결과가 만료되었습니다. 투자조건 계산을 다시 실행하세요.',
  unsupported_construction_variable: '현재 공사비 산정 방식(단가 vs 총액)과 일치하는 역산 변수를 선택하세요.',
};

function failure(e: unknown) {
  const code = e instanceof ApiError ? e.message : 'invalid_response';
  if (code === 'risk_baseline_changed' || code === 'binding_mismatch') return '기준 Run이 바뀌었습니다. 상단에서 현재 사업수지를 재산정하세요.';
  if (code.includes('capacity') || code.includes('busy')) return '다른 계산이 진행 중이거나 실행 한도를 넘었습니다. 범위를 줄이거나 잠시 후 다시 시도하세요.';
  if (code === 'p33_budget_exhausted') return '계산 시간 한도에 도달했습니다. 잠시 후 다시 시도하거나 검토 조건을 확인하세요.';
  if (code === 'risk_baseline_not_calculable') return '현재 기준에서 역산 가능한 수입·공사비 또는 범위 선언이 확인되지 않았습니다. 상세 조건에서 입력을 확인하고 재산정하세요.';
  return failureMessages[code] ?? '역산 요청을 완료하지 못했습니다. 목표 지표·변수·범위를 확인하고 다시 시도하세요.';
}

const DEFAULT_METRIC_PRIORITY = [
  'closing_cash',
  'scoped_margin_after_finance',
  'scoped_margin_before_finance',
  'construction_cost_coverage_ratio',
  'revenue',
  'cost_before_finance',
  'finance_cost',
  'additional_funding_required',
  'remaining_funds',
  'pre_financing_max_cash_shortfall',
  'maximum_cash_deficit',
  'no_modeled_cash_shortfall',
] as const;

type Rule = { metric: string; op: string; value: string; percentDraft?: string };

// Presentation units only: preserve exact integer won strings at the API boundary.
const amountPlaces = (axis?: string) => axis === 'construction_rate_krw_m2' ? 4 : 8;
const amountUnit = (axis?: string) => axis === 'construction_rate_krw_m2' ? '만 원/㎡' : axis === 'sale_price_krw' ? '억 원/세대' : '억 원';
function amountText(value: string, places: number): string {
  if (!/^-?\d+(?:\.\d+)?$/.test(value)) return '';
  const [whole, extra = ''] = value.replace(/^-/, '').split('.');
  const digits = whole.padStart(places + 1, '0');
  const fraction = (digits.slice(-places) + extra).replace(/0+$/, '');
  return (value.startsWith('-') ? '-' : '') + digits.slice(0, -places) + (fraction ? '.' + fraction : '');
}
function amountRaw(value: string, places: number): string {
  if (!/^-?(?:\d+(?:\.\d*)?|\.\d+)$/.test(value)) return '';
  const [whole, fraction = ''] = value.replace(/^-/, '').split('.');
  if (fraction.length > places || whole.length + places > 32) return '';
  return String(BigInt((value.startsWith('-') ? '-' : '') + ((whole || '0') + fraction.padEnd(places, '0'))));
}
function AmountInput({value, places, name, compact = false, onRawChange}: {value: string; places: number; name?: string; compact?: boolean; onRawChange: (v: string) => void}) {
  const [draft, setDraft] = useState<string | null>(null);
  const exact = amountText(value, places);
  let display = exact;
  if (compact && /^-?\d+\.\d{3,}$/.test(exact)) {
    const [whole, fraction] = exact.replace(/^-/, '').split('.');
    const rounded = BigInt(whole + fraction.slice(0,2)) + (Number(fraction[2]) >= 5 ? 1n : 0n);
    display = (exact.startsWith('-') ? '-' : '') + amountText(String(rounded),2);
  }
  return <GroupedNumberInput name={name} formatOnly decimals={places}
    value={draft !== null && amountRaw(draft, places) === value ? draft : display}
    onFocus={() => setDraft(exact)}
    onRawChange={v => { setDraft(v); onRawChange(amountRaw(v, places)); }} onBlur={() => setDraft(null)} />;
}
function axisText(value: unknown, axis: string): string {
  if (value == null) return '미산정';
  return compactDecimal(amountText(String(value), amountPlaces(axis))) + ' ' + amountUnit(axis);
}
function suggestedBounds(value: unknown) {
  if (value == null || !/^\d{1,16}(?:\.\d+)?$/.test(String(value))) return {lower:'',upper:''};
  const n = BigInt(String(value).split('.')[0]);
  if (n === 0n) return {lower:'',upper:''};
  const upper = (n * 6n + 4n) / 5n;
  return {lower:String(n * 4n / 5n),upper:String(upper > 9999999999999999n ? 9999999999999999n : upper)};
}
// The existing API requires an integer, uniform grid. At most 101 points;
// the effective upper endpoint differs from the requested one by at most 99 won.
export function automaticReverseGrid(bounds: {lower:string;upper:string}) {
  if (![bounds.lower,bounds.upper].every(v=>/^(0|[1-9]\d{0,15})$/.test(v))) return null;
  const lower=BigInt(bounds.lower), upper=BigInt(bounds.upper);
  if (upper<lower) return null;
  const span=upper-lower;
  const step=span>=100n ? span/100n : 1n;
  const effectiveUpper=span>=100n ? lower+100n*step : upper;
  return {lower:String(lower),upper:String(effectiveUpper),step:String(step)};
}
function candidateChange(value: unknown, current: unknown): string {
  if (value == null || current == null || !/^\d+$/.test(String(value)) || !/^\d+(?:\.\d+)?$/.test(String(current))) return '—';
  const [whole, fraction = ''] = String(current).split('.');
  const baseline = BigInt(whole + fraction);
  if (!baseline) return '—';
  const difference = BigInt(String(value)) * 10n ** BigInt(fraction.length) - baseline;
  const absolute = difference < 0n ? -difference : difference;
  const tenths = (absolute * 1000n + baseline / 2n) / baseline;
  return (difference < 0n ? '−' : difference > 0n ? '+' : '') + String(tenths / 10n) + '.' + String(tenths % 10n) + '%';
}

// Keep API fractions exact; the editable percentage is a separate decimal draft.
export function percentageFraction(raw: string): string {
  if (raw.length > 64 || !/^-?(?:\d+(?:\.\d*)?|\.\d+)$/.test(raw)) return '';
  const [whole, fraction = ''] = raw.replace(/^-/, '').split('.');
  let n = BigInt((whole || '0') + fraction);
  let d = 100n * 10n ** BigInt(fraction.length);
  let a = n, b = d;
  while (b) { const remainder = a % b; a = b; b = remainder; }
  n /= a; d /= a;
  return (raw.startsWith('-') && n !== 0n ? '-' : '') + n + '/' + d;
}

export function percentageText(value: string): { text: string; approximate: boolean } {
  if (!/^-?\d{1,16}\/[1-9]\d{0,15}$/.test(value)) return { text: '', approximate: false };
  const [numerator, denominator] = value.split('/').map(BigInt);
  const scale = 10n ** 16n;
  const absolute = (numerator < 0n ? -numerator : numerator) * 100n * scale;
  const scaled = absolute / denominator;
  const fraction = (scaled % scale).toString().padStart(16, '0').replace(/0+$/, '');
  return { text: (numerator < 0n ? '-' : '') + String(scaled / scale) + (fraction ? '.' + fraction : ''),
    approximate: absolute % denominator !== 0n };
}



export function isValidReverseRule(rule: Rule): boolean {
  if (boolMetric(rule.metric)) return ['true', 'false'].includes(rule.value);
  if (ratioMetric(rule.metric)) return /^-?\d{1,16}\/[1-9]\d{0,15}$/.test(rule.value);
  return /^-?(0|[1-9]\d{0,15})$/.test(rule.value);
}

export function serializeReverseTargets(rules: readonly Rule[]): ReverseQuery['targets'] {
  return rules.map(({ metric, op, value }) => {
    const [numerator, denominator] = value.split('/');
    return {
      metric,
      op,
      value: boolMetric(metric)
        ? value === 'true'
        : ratioMetric(metric)
          ? { numerator, denominator }
          : value,
    };
  });
}
type Props = {
  api: ReturnType<typeof createApiClient>; session: Session;
  onAlternative: (baseline: Session, created: () => Promise<Session>) => Promise<void>;
  initialTarget?: { metric: string; op: string; value: string } | null;
};


export function ReverseUnderwriting({api, session, onAlternative, initialTarget}: Props) {
  const [base,setBase] = useState<ReverseBaseline | null>(null);
  const [result,setResult] = useState<ReverseResult | null>(null);
  const [rule,setRule] = useState<Rule>({metric:'closing_cash',op:'>=',value:'0'});
  const [rules,setRules] = useState<Rule[]>([]);
  const [axis,setAxis] = useState('sale_price_krw');
  const [row,setRow] = useState(0);
  const [bounds,setBounds] = useState({lower:'',upper:''});
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState('');
  const [confirm,setConfirm] = useState(false);
  const active = useRef<{ id: string; controller: AbortController; cancel: () => void } | null>(null);
  const touched = useRef(false);
  const current = reviewState.currentResult(session) ?? reviewState.currentScopedResult(session);
  const currentValue = axis === 'sale_price_krw' ? base?.rows[row]?.value : base?.variables[axis];

  useEffect(() => {
    if (!current) return;
    const controller = new AbortController();
    api.reverseBaseline(session,controller.signal).then(info => {
      setBase(info);
      const validRowIndex = info.rows.findIndex(r => r.value !== null && r.units !== null && r.units > 0);
      const firstValidVar = Object.entries(info.variables).find(([, val]) => val !== null)?.[0] ?? '';
      if (validRowIndex < 0 && firstValidVar) {
        setAxis(firstValidVar);
      } else if (validRowIndex >= 0) {
        setAxis('sale_price_krw');
        setRow(validRowIndex);
      } else if (!info.rows.length) {
        setAxis(Object.keys(info.variables)[0] ?? '');
      }
      setBounds(suggestedBounds(validRowIndex >= 0 ? info.rows[validRowIndex].value : info.variables[firstValidVar]));
      if (initialTarget) { setRule(initialTarget); touched.current = true; }
      else {
        const chosenMetric = DEFAULT_METRIC_PRIORITY.find(m => info.current.metrics[m] != null)
          ?? Object.keys(metricNames).find(m => info.current.metrics[m] != null);
        if (chosenMetric) {
          const val = info.current.metrics[chosenMetric];
          setRule({
            metric: chosenMetric,
            op: chosenMetric === 'maximum_cash_deficit' ? '<=' : '>=',
            value: typeof val === 'object' && val ? val.numerator + '/' + val.denominator : String(val ?? '0'),
          });
        }
      }
      let saved: string | null = null;
      try { saved = sessionStorage.getItem('p33:' + info.baseline.run_id); } catch { /* Optional restoration. */ }
      if (saved) api.reverse(session,info.baseline,saved,'result',undefined,controller.signal).then(previous => {
        if (!previous.search || controller.signal.aborted || touched.current) return;
        const presaved = previous.search;
        const restored = presaved.targets.map(({metric,op,value}) => ({metric,op,
          value:typeof value === 'object' && value ? value.numerator+'/'+value.denominator : String(value ?? '')}));
        if (!restored.length) return;
        setRule(restored[0]); setRules(restored.slice(1));
        setAxis(presaved.variable); setRow(presaved.price_row);
        setBounds({lower:presaved.lower,upper:presaved.upper});
        setResult(previous);
      }).catch(() => { /* Server refresh or run change invalidates the saved reference. */ });
    }).catch(error => { if (!controller.signal.aborted) setMessage(failure(error)); });
    return () => {
      controller.abort();
      active.current?.cancel();
      active.current = null;
    };
  }, [api, session.session_id, session.event_version, !!current]);

  useEffect(() => {
    const leave = () => {
      if (location.hash.split('?')[0] === '#/reverse') return;
      const pending = active.current;
      if (pending) {
        active.current = null;
        pending.cancel();
        setBusy(false);
        setResult({status:'cancelled'});
      }
    };
    addEventListener('hashchange', leave);
    return () => removeEventListener('hashchange', leave);
  }, []);

  const validRows = base?.rows.filter(r => r.value !== null && r.units !== null && r.units > 0) ?? [];
  const axes = base ? [...(base.rows.length ? ['sale_price_krw'] : []), ...Object.keys(base.variables)] : [];
  const axisSupported = (k: string) => k === 'sale_price_krw' ? validRows.length > 0 : base?.variables[k] != null;
  const anyMetricSupported = base ? Object.values(base.current.metrics).some(v => v != null) : false;
  function configurationChanged() {
    touched.current = true;
    setResult(null); setConfirm(false); setMessage('');
  }
  const grid = automaticReverseGrid(bounds);
  const gridValid = grid !== null;
  const allRules = [rule,...rules];
  const validRules = allRules.every(r => base?.current.metrics[r.metric] != null && isValidReverseRule(r));
  async function run() {
    if (!base || active.current || !grid || !validRules) return;
    const id = crypto.randomUUID();
    const controller = new AbortController();
    active.current = {id,controller,cancel: () => {
      controller.abort();
      // The transport abort alone does not cancel the server search.
      void api.reverse(session,base.baseline,id,'cancel').catch(() => {});
    }};
    setBusy(true); configurationChanged();
    const targets = serializeReverseTargets(allRules);
    try {
      const reply = await api.reverse(session,base.baseline,id,'run',{variable:axis,price_row:row,...grid,targets},controller.signal);
      if (active.current?.id === id && !controller.signal.aborted) {
        setResult(reply);
        if (reply.baseline) {
          try { sessionStorage.setItem('p33:' + base.baseline.run_id,id); } catch { /* Optional restoration. */ }
        }
      }
    } catch (error) {
      if (!controller.signal.aborted) setMessage(failure(error));
    } finally {
      if (active.current?.id === id) { active.current = null; setBusy(false); }
    }
  }
  async function cancel() {
    const pending = active.current;
    if (!pending || !base) return;
    pending.controller.abort(); active.current = null;
    setResult({status:'cancelled'});
    try { await api.reverse(session,base.baseline,pending.id,'cancel'); }
    catch (error) { setMessage(failure(error)); }
    finally { setBusy(false); }
  }
  function updateRule(index: number, next: Rule) {
    if (index === 0) setRule(next);
    else setRules(previous => previous.map((r,i) => i === index-1 ? next : r));
    configurationChanged();
  }
  function defaultRule(metric: string): Rule {
    const v = base?.current.metrics[metric];
    return {metric,op:metric === 'maximum_cash_deficit' || metric === 'cost_before_finance' || metric === 'finance_cost' || metric === 'additional_funding_required' || metric === 'pre_financing_max_cash_shortfall' ? '<=' : '>=',
      value:typeof v === 'object' && v ? v.numerator + '/' + v.denominator : String(v ?? '0')};
  }
  function addRule() {
    const available = Object.keys(metricNames).filter(k => base?.current.metrics[k] != null);
    const metric = available.find(k => !allRules.some(r => r.metric === k)) ?? available[0];
    if (!metric || rules.length >= 11) return;
    setRules(previous => [...previous, defaultRule(metric)]);
    configurationChanged();
  }
  if (!current) return <p className="cv-reverse-empty">목표 충족 조건을 찾으려면 먼저 기준안의 사업수지를 계산해 주세요.</p>;
  const evaluations = result?.evaluations ?? [];
  const monthly = result?.candidate?.periods ?? [];
  const baselineMonths = result?.baseline_impact?.periods ?? [];
  const hasMonthly = monthly.some(p => hasMonthValue(p));
  const places = amountPlaces(axis);
  const lower = Number(bounds.lower), upper = Number(bounds.upper);
  const reference = Number(currentValue ?? 0);
  const sliderReady = gridValid && [lower,upper].every(Number.isSafeInteger) && Number.isFinite(reference) && reference >= 0;
  // Normal domain: 50–150% of the baseline. Explicitly entered values can extend it.
  const nominalMin = Math.floor(reference * 0.5);
  const nominalMax = Math.min(Number.MAX_SAFE_INTEGER, Math.ceil(reference * 1.5));
  const sliderMin = sliderReady ? Math.min(lower,nominalMin) : 0;
  const sliderMax = sliderReady ? Math.max(upper,nominalMax) : 1;
  const sliderPosition = (v: number) => sliderMax > sliderMin ? 100 * (v - sliderMin) / (sliderMax - sliderMin) : 0;
  const currentPosition = sliderReady && currentValue != null ? sliderPosition(Number(currentValue)) : -1;
  return <section aria-labelledby="p33-heading" className="cv-reverse">
    <aside className="cv-reverse-form">
    <h2 id="p33-heading">투자조건 역산</h2>
    {message && <p role="alert" className="cv-reverse-alert">{message}</p>}
    {base && <>
      <fieldset disabled={busy}>
        <legend className="peak-sr-only">목표 조건</legend>
        <div className="cv-reverse-condition-head"><strong>목표 조건</strong>{rules.length > 0 && <span>모든 조건 충족</span>}</div>
        <div className="cv-reverse-condition-list">
          {allRules.map((r,index) => <div className="cv-reverse-condition-row" key={index}>
            <span className="cv-reverse-condition-node" aria-hidden="true" />
            <label><span className="peak-sr-only">조건 {index+1} 목표 지표</span><select value={r.metric} onChange={e => updateRule(index, defaultRule(e.target.value))}>
              {Object.entries(metricNames).map(([k,name]) => <option key={k} value={k} disabled={base.current.metrics[k] == null}>{name.replace(' (원)', '')}{base.current.metrics[k] == null ? ' · 기준 범위 미지원' : ''}</option>)}</select></label>
            {boolMetric(r.metric) ? <label><span className="peak-sr-only">조건 {index+1} 목표값</span><select value={r.value} onChange={e => updateRule(index,{...r,value:e.target.value})}><option value="true">예</option><option value="false">아니요</option></select></label> :
              ratioMetric(r.metric) ? <label><span className="peak-sr-only">조건 {index+1} 목표값 (%)</span><span className="cv-reverse-amount"><GroupedNumberInput formatOnly decimals={6} value={r.percentDraft ?? percentageText(r.value).text}
                onRawChange={value => updateRule(index,{...r,percentDraft:value,value:percentageFraction(value)})} /><span>%</span></span>
                {r.percentDraft !== undefined && !/^-?\d{1,16}\/[1-9]\d{0,15}$/.test(r.value) && <small>지원되는 범위의 백분율을 입력하세요. 정확한 분자·분모는 각각 16자리 이내여야 합니다.</small>}
                {r.percentDraft === undefined && percentageText(r.value).approximate && <small>표시값은 근사치이며 수정하지 않으면 기존 정확한 비율을 유지합니다.</small>}
              </label> : <label><span className="peak-sr-only">조건 {index+1} 목표값 (억 원)</span><span className="cv-reverse-amount"><AmountInput key={r.metric} places={8} value={r.value} compact onRawChange={value => updateRule(index,{...r,value})} /><span>억 원</span></span></label>}
            <label><span className="peak-sr-only">조건 {index+1} 비교 조건</span><select value={r.op} onChange={e => updateRule(index,{...r,op:e.target.value})}><option value=">=">이상</option><option value="<=">이하</option></select></label>
            {index > 0 && <button type="button" className="cv-reverse-condition-remove" aria-label={`조건 ${index+1} 삭제`} onClick={() => {setRules(previous => previous.filter((_,i) => i !== index-1)); configurationChanged();}}>×</button>}
          </div>)}
          <button type="button" className="cv-reverse-condition-add" disabled={rules.length>=11 || !validRules} onClick={addRule}><span aria-hidden="true">+</span> 조건 추가</button>
        </div>
      </fieldset>
      <fieldset disabled={busy}>
        <legend className="peak-sr-only">조정 변수와 탐색 범위</legend>
        <div className="cv-reverse-controls">
        <div className="cv-reverse-variable">
          <label>조정 변수<select value={axis} onChange={e => {const next=e.target.value;setAxis(next);setBounds(suggestedBounds(next === 'sale_price_krw' ? base.rows[row]?.value : base.variables[next]));configurationChanged();}}>
            {axes.map(k=><option key={k} value={k} disabled={!axisSupported(k)}>{variables[k]?.replace(/ \(.*\)$/, '') ?? k}{axisSupported(k) ? '' : ' · 기준 입력 미확인'}</option>)}</select></label>
          {axis==='sale_price_krw' && <label className="is-wide">분양 가격 행<select value={row} onChange={e=>{const next=Number(e.target.value);setRow(next);setBounds(suggestedBounds(base.rows[next]?.value));configurationChanged();}}>
            {base.rows.map((r,i)=><option key={r.id} value={i} disabled={r.value == null || r.units == null || r.units <= 0}>{r.id} · {r.units != null ? `${r.units}세대` : '세대수 미확인'}{r.value == null ? ' · 단가 미확인' : ''}</option>)}</select></label>}
        </div>
        <div className="cv-reverse-range">
          <div className="cv-reverse-range-head"><span>탐색 범위</span><span>현재 {axisText(currentValue, axis)}</span></div>
          {sliderReady && sliderMax > sliderMin ? <div className="cv-reverse-slider">
            <div className="cv-reverse-track"><span style={{left:sliderPosition(lower)+'%',width:(sliderPosition(upper)-sliderPosition(lower))+'%'}} />
              {currentPosition >= 0 && currentPosition <= 100 && <i style={{left:currentPosition+'%'}} title={'현재 '+axisText(currentValue,axis)} />}</div>
            <input aria-label="탐색 최솟값 조절" type="range" min={sliderMin} max={sliderMax} step={1} value={lower}
              onChange={e=>{const next=Math.min(upper,Number(e.target.value));setBounds({...bounds,lower:String(next)});configurationChanged();}} />
            <input aria-label="탐색 최댓값 조절" type="range" min={sliderMin} max={sliderMax} step={1} value={upper}
              onChange={e=>{const next=Math.max(lower,Number(e.target.value));setBounds({...bounds,upper:String(next)});configurationChanged();}} />
          </div> : <p className="cv-small">유효한 최솟값과 최댓값을 입력하면 슬라이더를 사용할 수 있습니다.</p>}
          {sliderReady && <div className="cv-reverse-range-endpoints"><span>{sliderMin===nominalMin && reference>0 ? '50% · ' : ''}{axisText(sliderMin,axis)}</span><span>{sliderMax===nominalMax && reference>0 ? '150% · ' : ''}{axisText(sliderMax,axis)}</span></div>}
          <p className="cv-small">기본 탐색 한계: 현재값의 50~150%{sliderReady && (sliderMin<nominalMin || sliderMax>nominalMax) ? ' · 직접 입력 범위로 확장됨' : ''}</p>
        </div>
        </div>
        <div className="cv-reverse-grid cv-reverse-bounds">
          {([['lower','최솟값'],['upper','최댓값']] as const).map(([k,label]) =>
            <label key={axis+k}>{label}<AmountInput name={"reverse-"+k} places={places} value={bounds[k]} onRawChange={value=>{setBounds({...bounds,[k]:value});configurationChanged();}}/></label>)}
          <span className="cv-small">{amountUnit(axis)}</span>
          <div className="cv-reverse-run">
            <button type="button" className="primary" disabled={busy || !gridValid || !validRules || !axis || !axisSupported(axis)} onClick={() => void run()}>{busy ? '계산 중' : '투자조건 계산'}</button>
            {busy && <button type="button" onClick={() => void cancel()}>역산 취소</button>}
          </div>
        </div>
        {!gridValid && <p className="cv-small">최솟값과 최댓값을 확인하세요.</p>}
        {grid && grid.upper!==bounds.upper && <p className="cv-small">균등 평가를 위해 실제 최댓값은 입력값보다 {String(BigInt(bounds.upper)-BigInt(grid.upper))}원 낮게 적용됩니다.</p>}
        {!anyMetricSupported && <p className="bad" role="status">현재 기준 결과에 역산 가능한 지표가 없습니다. 사업수지 상세 조건에서 분양가 또는 공사비를 입력하고 재산정하세요.</p>}
        {axis && !axisSupported(axis) && <p className="bad" role="status">선택한 변수의 기준 입력이 비어 있어 역산할 수 없습니다. 상세 조건에서 입력하거나 다른 변수를 선택하세요.</p>}
      </fieldset>
      <details><summary>기준안의 계산 결과</summary>
        <dl>{Object.entries(base.current.metrics).map(([k,v]) => <div key={k}><dt>{metricNames[k]}</dt><dd>{formatted(v)}</dd></div>)}</dl>
        <details><summary>계산 오류 문의용 기록</summary><pre>{JSON.stringify(base.provenance,null,2)}</pre></details>
      </details>
    </>}
    </aside>
    <div className="cv-reverse-result">
    <h3>분석 결과</h3>
    {!result && <div className="cv-reverse-placeholder"><p>목표와 탐색 범위를 설정한 뒤 투자조건을 계산하세요.</p></div>}
    {result && <div aria-live="polite" className="cv-reverse-out">
      <div className="cv-reverse-analysis">
      {result.candidate && result.best != null && <div className="cv-reverse-summary">
        <span className="cv-small">목표 충족 검증 후보</span><strong>{axisText(result.best,axis)}</strong>
        <span className="cv-small">현재 대비 조정</span><strong>{candidateChange(result.best,currentValue)}</strong>
        <span className="cv-small">현재 {axisText(currentValue,axis)}</span>
        <span className="cv-small">나머지 입력 고정</span></div>}
      <div className="cv-reverse-plots">
      <p className={`cv-reverse-status is-${result.status}`}>{statusLabel[result.status]}</p>
      {evaluations.length > 0 && <p className="cv-small">{evaluations.length}개 조건 평가</p>}
      {evaluations.length > 1 && <div className="cv-reverse-strip" role="img" aria-label={`평가 지점 ${evaluations.length}개 · 충족 ${evaluations.filter(p=>p.state==='feasible').length}개`}>
        {evaluations.map(p => <span key={p.value} className={`is-${p.state}${String(p.value) === String(result.best) ? ' is-best' : ''}`} title={`${p.value} · ${{feasible:'충족',infeasible:'미충족',unknown:'미산정'}[p.state]}`} />)}
        <span className="cv-reverse-strip-legend"><i className="is-feasible" />충족 <i className="is-infeasible" />미충족 <i className="is-unknown" />미산정</span></div>}
      <ReverseGraphs result={result} variableLabel={variables[axis]?.replace(/ \(.*\)$/, '') + ' (' + amountUnit(axis) + ')'} metricNames={metricNames} fallbackTargets={allRules} currentValue={currentValue == null ? undefined : String(currentValue)} axisLabel={v=>compactDecimal(amountText(v,places))} />
      </div></div>
      {!!result.regions?.length && <p>목표 충족 범위 {result.regions.map(([a,b])=>a===b?axisText(a,axis):axisText(a,axis)+' ~ '+axisText(b,axis)).join(', ')} <span className="cv-small">· 평가한 지점 기준</span></p>}
      {result.candidate && <>
        <div className="cv-reverse-financial-heading"><strong>목표 충족과 금융 영향</strong><span className="cv-small">금액: 억 원 · — 미산정 또는 해당 없음</span></div>
        <table className="cv-reverse-table cv-reverse-grouped-table"><thead><tr><th>지표</th><th>현재</th><th>목표</th><th>후보</th><th>증감</th></tr></thead>
          {metricGroups.map(group => <tbody key={group.label}>
            <tr className="cv-reverse-group-heading"><th colSpan={5}>{group.label}</th></tr>
            {group.keys.map(k => {
              const v=result.candidate?.metrics[k], baselineValue=result.baseline_impact?.metrics[k];
              const targets=allRules.filter(r=>r.metric===k);
              const delta=typeof v==='string' && typeof baselineValue==='string' ? (BigInt(v)-BigInt(baselineValue)).toString() : null;
              return <tr key={k} className={targets.length ? 'is-target' : undefined}><th scope="row">{tableMetricName(k)}</th>
                <td>{summaryValue(baselineValue)}</td><td>{targets.map(r=>(r.op==='>='?'≥ ':r.op==='<='?'≤ ':r.op+' ')+(boolMetric(k)?(r.value==='true'?'예':'아니요'):ratioMetric(k)?summaryValue({numerator:r.value.split('/')[0],denominator:r.value.split('/')[1]}):summaryValue(r.value))).join(' · ') || '—'}</td>
                <td>{summaryValue(v)}</td><td>{delta===null?'—':(BigInt(delta)>0n?'+':'')+summaryValue(delta)}</td></tr>;
            })}
          </tbody>)}
        </table>
        {hasMonthly && <section className="cv-reverse-monthly"><div className="cv-reverse-financial-heading"><strong>월별 현금·부족액</strong><span className="cv-small">단위: 억 원</span></div>
          <table className="cv-reverse-table"><thead><tr><th rowSpan={2}>월</th><th colSpan={2}>종료 현금</th><th colSpan={2}>미충당 부족액</th></tr><tr><th>현재</th><th>후보</th><th>현재</th><th>후보</th></tr></thead>
          <tbody>{monthly.map((p,i)=>{
            const previous=p.month == null ? baselineMonths[i] : baselineMonths.find(m=>m.month===p.month);
            return <tr key={String(p.month ?? i)}><th scope="row">{p.month}</th><td>{monthValue(previous?.closing_cash)}</td><td>{monthValue(p.closing_cash)}</td><td>{monthValue(previous?.cash_deficit)}</td><td>{monthValue(p.cash_deficit)}</td></tr>;
          })}</tbody></table></section>}
        {!confirm ? <button type="button" onClick={()=>setConfirm(true)}>대안 적용 검토</button> : <div className="cv-reverse-confirm">
          <div className="cv-reverse-apply-value"><strong>대안 적용</strong><span>{variables[axis]?.replace(/ \(.*\)$/, '')}</span><b>{axisText(currentValue,axis)} → {axisText(result.best,axis)}</b><small>새 대안을 비교 화면에 추가합니다.</small></div>
          <button type="button" onClick={()=>setConfirm(false)}>취소</button>
          <button type="button" className="primary" onClick={() => {
            if (base && result.operation_id && result.candidate_hash) {
              const {operation_id,candidate_hash}=result;
              setConfirm(false);
              void onAlternative(session,()=>api.reverseApply(session,base.baseline,operation_id,candidate_hash));
            }
          }}>대안 생성</button></div>}
      </>}
    </div>}
    {base && <p className="cv-reverse-lead">{base.coverage === 'partial' ? '확인된 일부 수입·비용 범위 내에서 산정합니다.' : '입력한 수입·비용 범위 내에서 산정합니다.'} 실제 사업 손익 및 대출 승인은 별도 확인이 필요합니다.</p>}
    </div>
  </section>;
}
