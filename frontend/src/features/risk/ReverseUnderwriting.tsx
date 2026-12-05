import { GroupedNumberInput } from '../finance/GroupedNumberInput';
import { displayWon, groupedDecimal } from '../finance/money-format';
import { ReverseGraphs } from './ReverseGraphs';
import { rangeText } from './reverse-graph';
import { useEffect, useRef, useState } from 'react';
import { ApiError, type createApiClient } from '../../api';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';
import type { ReverseBaseline, ReverseQuery, ReverseResult, ReverseValue } from './reverse-contract';

const variables: Record<string, string> = {
  sale_price_krw: '일반분양 단가 (원/세대)',
  construction_rate_krw_m2: '공사비 단가 (원/㎡)',
  construction_total_krw: '공사 계약 총액 (원)',
  annual_rate_bps: '연 대출 금리 (bp)',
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
  closing_cash: '종료 현금 (원)', maximum_cash_deficit: '최대 미충당 부족액 (원)',
  financing_sufficient: '월말 자금 충분', maturity_unpaid: '만기 미상환', terminal_debt_unpaid: '종료 미상환',
};
const statusLabel: Record<string, string> = {
  solved: '검증 후보 있음', all_feasible: '평가한 모든 지점이 조건을 충족했습니다.',
  infeasible: '평가 격자에 조건을 충족하는 지점이 없습니다.', incomplete: '미산정 지점이 있어 경계값을 확정할 수 없습니다.',
  unsupported_metric: '이 기준의 회계 범위에서 지원하지 않는 지표입니다.', cancelled: '계산을 취소했습니다.',
  running: '계산 중', failed: '요청을 완료하지 못했습니다.',
};
const boolMetric = (key: string) => ['financing_sufficient','maturity_unpaid','terminal_debt_unpaid'].includes(key);
function formatted(v: ReverseValue | undefined): string {
  if (v == null) return '미산정';
  if (typeof v === 'boolean') return v ? '예' : '아니요';
  if (typeof v === 'string') return BigInt(v).toLocaleString('ko-KR');
  const numerator = BigInt(v.numerator);
  const scaled = (numerator < 0n ? -numerator : numerator) * 10000n / BigInt(v.denominator);
  const percent = (numerator < 0n ? '-' : '') + String(scaled / 100n) + '.' + String(scaled % 100n).padStart(2,'0');
  return `약 ${percent}% (${v.numerator}/${v.denominator})`;
}

function summaryValue(v: ReverseValue | undefined) {
  if (typeof v === 'string') return displayWon(v);
  if (v && typeof v === 'object') {
    const numerator = BigInt(v.numerator);
    const scaled = (numerator < 0n ? -numerator : numerator) * 10000n / BigInt(v.denominator);
    if (scaled === 0n && numerator !== 0n) return numerator < 0n ? '−0.01% 초과(음수)' : '0.01% 미만';
    const fraction = String(scaled % 100n).padStart(2, '0').replace(/0+$/, '');
    return (numerator < 0n ? '−' : '') + groupedDecimal(String(scaled / 100n)) + (fraction ? '.' + fraction : '') + '%';
  }
  return formatted(v);
}

function failure(e: unknown) {
  const code = e instanceof ApiError ? e.message : 'invalid_response';
  if (code === 'risk_baseline_changed' || code === 'binding_mismatch') return '기준 Run이 바뀌었습니다. 현재 Finance를 다시 계산하세요.';
  if (code.includes('capacity') || code.includes('busy')) return '다른 계산이 진행 중이거나 실행 한도를 넘었습니다. 범위를 줄이거나 잠시 후 다시 시도하세요.';
  if (code === 'p33_budget_exhausted') return '계산 시간 한도에 도달했습니다. 평가 범위나 지점 수를 줄이세요.';
  if (code === 'risk_baseline_not_calculable') return '현재 기준 Run의 필수 금융 입력이나 자료 범위를 확인하세요.';
  return '역산을 완료하지 못했습니다. ' + code;
}

type Rule = { metric: string; op: string; value: string; percentDraft?: string };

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

function ruleDisplay(rule: Rule): string {
  if (rule.metric !== 'profit_margin') return rule.value;
  const value = percentageText(rule.value);
  return (value.approximate ? '약 ' : '') + (rule.percentDraft ?? value.text) + '%';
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
  const [bounds,setBounds] = useState({lower:'',upper:'',step:'1'});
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
      if (!info.rows.length) setAxis(Object.keys(info.variables)[0] ?? '');
      const initial = info.current.metrics.closing_cash;
      if (initialTarget) { setRule(initialTarget); touched.current = true; }
      else if (typeof initial === 'string') setRule({metric:'closing_cash',op:'>=',value:initial});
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
        setBounds({lower:presaved.lower,upper:presaved.upper,step:presaved.step});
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

  const axes = base ? [...(base.rows.length ? ['sale_price_krw'] : []), ...Object.keys(base.variables)] : [];
  function configurationChanged() {
    touched.current = true;
    setResult(null); setConfirm(false); setMessage('');
  }
  const gridValid = Object.values(bounds).every(v => /^\d{1,16}$/.test(v)) &&
    BigInt(bounds.step || '0') > 0n && BigInt(bounds.upper || '0') >= BigInt(bounds.lower || '0') &&
    (BigInt(bounds.upper)-BigInt(bounds.lower)) % BigInt(bounds.step) === 0n &&
    (BigInt(bounds.upper)-BigInt(bounds.lower)) / BigInt(bounds.step) <= 256n;
  const allRules = [rule,...rules];
  const validRules = allRules.every(r => base?.current.metrics[r.metric] != null && (boolMetric(r.metric)
    ? ['true','false'].includes(r.value) : r.metric === 'profit_margin'
      ? /^-?\d{1,16}\/[1-9]\d{0,15}$/.test(r.value) : /^-?(0|[1-9]\d{0,15})$/.test(r.value)));
  async function run() {
    if (!base || active.current || !gridValid || !validRules) return;
    const id = crypto.randomUUID();
    const controller = new AbortController();
    active.current = {id,controller,cancel: () => {
      controller.abort();
      // The transport abort alone does not cancel the server search.
      void api.reverse(session,base.baseline,id,'cancel').catch(() => {});
    }};
    setBusy(true); configurationChanged();
    const targets: ReverseQuery['targets'] = allRules.map(({metric,op,value}) => {
      const [numerator,denominator] = value.split('/');
      return {metric,op,value:boolMetric(metric) ? value === 'true' :
        metric === 'profit_margin' ? {numerator,denominator} : value};
    });
    try {
      const reply = await api.reverse(session,base.baseline,id,'run',{variable:axis,price_row:row,...bounds,targets},controller.signal);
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
  function metricChanged(metric: string) {
    const v = base?.current.metrics[metric];
    setRule({metric,op:metric === 'maximum_cash_deficit' || metric.endsWith('unpaid') ? '<=' : '>=',
      value:typeof v === 'object' && v ? v.numerator + '/' + v.denominator : String(v ?? '0')});
    configurationChanged();
  }
  if (!current) return <p className="cv-reverse-empty">목표 충족 조건을 찾으려면 먼저 기준안의 사업수지를 계산해 주세요.</p>;
  const evaluations = result?.evaluations ?? [];
  return <section aria-labelledby="p33-heading" className="cv-reverse">
    <h2 id="p33-heading" className="peak-sr-only">목표 충족 조건 찾기</h2>
    <aside className="cv-reverse-form">
    <p className="cv-reverse-lead">입력한 범위에서 일정 간격으로 조건을 바꿔 계산합니다. 실제 사업 손익과 대출 승인 여부는 별도로 확인해야 합니다.</p>
    {message && <p role="alert" className="cv-reverse-alert">{message}</p>}
    {base && <>
      <fieldset disabled={busy}>
        <legend><span className="cv-step">1</span>목표 정하기</legend>
        <div className="cv-reverse-grid">
          <label>목표 지표<select value={rule.metric} onChange={e => metricChanged(e.target.value)}>
            {Object.entries(metricNames).map(([k,name]) => <option key={k} value={k} disabled={base.current.metrics[k] == null}>
              {name}{base.current.metrics[k] == null ? ' · 기준 범위 미지원' : ''}</option>)}</select></label>
          <label>비교 조건<select value={rule.op} onChange={e => {setRule({...rule,op:e.target.value}); configurationChanged();}}>
            <option value=">=">이상</option><option value="<=">이하</option></select></label>
          {boolMetric(rule.metric) ? <label>목표값<select value={rule.value} onChange={e => {setRule({...rule,value:e.target.value}); configurationChanged();}}>
            <option value="true">예</option><option value="false">아니요</option></select></label> :
            rule.metric === 'profit_margin' ? <label>목표값 (%)<GroupedNumberInput formatOnly decimals={6} value={rule.percentDraft ?? percentageText(rule.value).text}
              onRawChange={value => {setRule({...rule, percentDraft:value, value:percentageFraction(value)});configurationChanged();}} />
              {rule.percentDraft !== undefined && !/^-?\d{1,16}\/[1-9]\d{0,15}$/.test(rule.value) &&
                <small>지원되는 범위의 백분율을 입력하세요. 정확한 분자·분모는 각각 16자리 이내여야 합니다.</small>}
              {rule.percentDraft === undefined && percentageText(rule.value).approximate &&
                <small>표시값은 근사치이며 수정하지 않으면 기존 정확한 비율을 유지합니다.</small>}
            </label> : <label>목표값<GroupedNumberInput formatOnly value={rule.value} onRawChange={value => {setRule({...rule,value});configurationChanged();}} /></label>}
        </div>
        <button type="button" disabled={rules.length>=11 || !validRules} onClick={() => {setRules([...rules,rule]); configurationChanged();}}>추가 조건으로 고정</button>
        {rules.length>0 && <ul className="cv-reverse-rules">{rules.map((r,i) => <li key={i}><span>{metricNames[r.metric]} {r.op === '>=' ? '≥' : '≤'} {ruleDisplay(r)}</span>
          <button type="button" className="cv-link-button" onClick={() => {setRules(rules.filter((_,j)=>i!==j)); configurationChanged();}}>조건 {i+1} 삭제</button></li>)}</ul>}
      </fieldset>
      <fieldset disabled={busy}>
        <legend><span className="cv-step">2</span>바꿔 볼 변수와 범위</legend>
        <div className="cv-reverse-grid">
          <label className="is-wide">역산 변수<select value={axis} onChange={e => {setAxis(e.target.value);configurationChanged();}}>
            {axes.map(k=><option key={k} value={k}>{variables[k]}</option>)}</select></label>
          {axis==='sale_price_krw' && <label className="is-wide">분양 가격 행<select value={row} onChange={e=>{setRow(Number(e.target.value));configurationChanged();}}>
            {base.rows.map((r,i)=><option key={r.id} value={i}>{r.id} · {r.units}세대</option>)}</select></label>}
          {([['lower','최솟값'],['upper','최댓값'],['step','간격']] as const).map(([k,label]) =>
            <label key={k}>{label}<GroupedNumberInput name={"reverse-"+k} formatOnly value={bounds[k]} onRawChange={value=>{setBounds({...bounds,[k]:value});configurationChanged();}}/></label>)}
        </div>
        <p className="cv-small">현재 값 {currentValue ?? '미산정'} · 최대 257점 · 선택한 변수 외 입력은 고정됩니다</p>
      </fieldset>
      <div className="cv-reverse-run">
        <button type="button" className="primary" disabled={busy || !gridValid || !validRules || !axis} onClick={() => void run()}>{busy ? '계산 중' : '투자조건 계산'}</button>
        {busy && <button type="button" onClick={() => void cancel()}>역산 취소</button>}
      </div>
      <p>{base.coverage === 'partial' ? '입력 자료에서 확인 가능한 일부 수입과 비용만 계산에 포함합니다.' : '입력한 수입과 비용 범위를 기준으로 계산합니다.'}</p>
      <details><summary>기준안의 계산 결과</summary>
        <dl>{Object.entries(base.current.metrics).map(([k,v]) => <div key={k}><dt>{metricNames[k]}</dt><dd>{formatted(v)}</dd></div>)}</dl>
        <details><summary>계산 오류 문의용 기록</summary><pre>{JSON.stringify(base.provenance,null,2)}</pre></details>
      </details>
    </>}
    </aside>
    <div className="cv-reverse-result">
    {!result && <div className="cv-reverse-placeholder"><span className="cv-step is-muted">3</span><p>목표와 범위를 정하고 투자조건 계산을 누르면 결과가 여기에 보입니다</p></div>}
    {result && <div aria-live="polite" className="cv-reverse-out">
      {result.candidate && result.best != null && <div className="cv-reverse-summary"><span className="cv-small">역산 결과 · 가정 시나리오</span>
        <strong>{variables[axis]} {rangeText(result.regions, result.best, bounds)}의 평가 지점에서 목표 충족</strong>
        <span className="cv-small">현재 값 {currentValue ?? '미산정'} · 평가 지점 {evaluations.length}개 · 나머지 입력은 고정</span></div>}
      <p className={`cv-reverse-status is-${result.status}`}>{statusLabel[result.status]}</p>
      {evaluations.length > 1 && <div className="cv-reverse-strip" role="img" aria-label={`평가 지점 ${evaluations.length}개 · 충족 ${evaluations.filter(p=>p.state==='feasible').length}개`}>
        {evaluations.map(p => <span key={p.value} className={`is-${p.state}${String(p.value) === String(result.best) ? ' is-best' : ''}`} title={`${p.value} · ${{feasible:'충족',infeasible:'미충족',unknown:'미산정'}[p.state]}`} />)}
        <span className="cv-reverse-strip-legend"><i className="is-feasible" />충족 <i className="is-infeasible" />미충족 <i className="is-unknown" />미산정</span></div>}
      <ReverseGraphs result={result} variableLabel={variables[axis]} metricNames={metricNames} fallbackTargets={allRules} />
      {!!result.regions?.length && <p>{result.regions.length>1?'분리된 충족 지점 묶음':'충족 지점 묶음'} {result.regions.map(([a,b])=>a===b?a:a+'~'+b).join(', ')} · 설정한 간격 적용</p>}
      {result.candidate && <><p>현재 {currentValue} · 검증 후보 {result.best} · {variables[axis]}</p>
        <table className="cv-reverse-table"><caption>목표 충족과 금융 영향</caption><thead><tr><th>지표</th><th>현재</th><th>목표</th><th>후보</th><th>차이</th></tr></thead>
          <tbody>{Object.entries(result.candidate.metrics).map(([k,v]) => {
            const baselineValue=result.baseline_impact?.metrics[k];
            const delta=typeof v==='string' && typeof baselineValue==='string' ? (BigInt(v)-BigInt(baselineValue)).toString() : null;
            return <tr key={k}><th>{metricNames[k]}</th>
              <td title={formatted(baselineValue)}>{summaryValue(baselineValue)}</td><td>{allRules.filter(r=>r.metric===k).map(r=>r.op+' '+r.value).join(' · ') || '—'}</td>
              <td title={formatted(v)}>{summaryValue(v)}</td><td title={delta === null ? undefined : formatted(delta)}>{delta===null?'—':displayWon(delta)}</td></tr>;
          })}</tbody></table>
        <details><summary>월별 현금·부채·부족액</summary><table><thead><tr><th>월</th><th>종료 현금 A → B</th><th>미충당 부족 A → B</th><th>인출 / 상환 / 종료 부채 (B)</th></tr></thead>
          <tbody>{result.candidate.periods.map((p,i)=><tr key={String(p.month)}><th>{p.month}</th>
            <td>{groupedDecimal(result.baseline_impact?.periods[i]?.closing_cash)} → {groupedDecimal(p.closing_cash)}</td>
            <td>{groupedDecimal(result.baseline_impact?.periods[i]?.cash_deficit)} → {groupedDecimal(p.cash_deficit)}</td>
            <td>{groupedDecimal(p.debt_draw)} / {groupedDecimal(p.principal_repayment)} / {groupedDecimal(p.closing_debt)}</td></tr>)}</tbody></table></details>
        {!confirm ? <button type="button" onClick={()=>setConfirm(true)}>대안 적용 검토</button> : <div className="cv-reverse-confirm">
          <p>{currentValue}에서 {result.best}(으)로 변경한 새 수정안을 만들어 비교 화면에 추가합니다.</p>
          <button type="button" onClick={()=>setConfirm(false)}>적용 취소</button>{' '}
          <button type="button" onClick={() => {
            if (base && result.operation_id && result.candidate_hash) {
              const {operation_id,candidate_hash}=result;
              setConfirm(false);
              void onAlternative(session,()=>api.reverseApply(session,base.baseline,operation_id,candidate_hash));
            }
          }}>대안 생성 확인</button></div>}
      </>}
      {!!result.evaluations?.length && <details><summary>평가 지점 {result.evaluations.length}개</summary>
        <table><thead><tr><th>값</th><th>상태</th><th>검증 지표</th></tr></thead><tbody>{result.evaluations.map(p=>
          <tr key={p.value}><th>{p.value}</th><td>{{feasible:'충족',infeasible:'미충족',unknown:'미산정'}[p.state]}</td>
            <td>{Object.entries(p.metrics ?? {}).map(([k,v])=>metricNames[k]+' '+formatted(v)).join(' · ') || '이 조건의 계산 결과 없음'}</td></tr>)}</tbody></table></details>}
    </div>}
    </div>
  </section>;
}
