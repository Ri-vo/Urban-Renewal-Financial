import { exactWon, compactWon } from './money-format';

export type BalancePeriod = { month: string; closing_cash: number | string; cash_deficit: number | string; closing_debt?: number | string; receipts?: number | string; payments?: number | string };
export type CashFlowMetric = "balance" | "closing_debt" | "receipts" | "payments";
type Series = { label: string; periods: readonly BalancePeriod[] };
const W=960, H=235, L=66, R=22, T=14, B=30;
const signed = (p: BalancePeriod) => Number(p.cash_deficit) > 0 ? -Number(p.cash_deficit) : Number(p.closing_cash);
const metricValue = (p: BalancePeriod, metric: CashFlowMetric) => metric === "balance" ? signed(p) : Number(p[metric]);

function ticks(min: number, max: number) {
  const raw=(max-min || 1)/4, power=10**Math.floor(Math.log10(raw));
  const step=[1,2,2.5,5,10].map(v=>v*power).find(v=>v>=raw) ?? raw;
  const lo=Math.floor(min/step)*step, hi=Math.ceil(max/step)*step;
  return Array.from({length:Math.round((hi-lo)/step)+1},(_,i)=>lo+i*step);
}

/** Graph only API-returned monthly signed balances: positive closing cash or negative unmet funding. */
export function CashFlowChart({ periods, selectedMonth, onSelect, reference, label='현재 산정 결과', title='월별 누적 자금수지', metric='balance', monthOffset=0, peakMonth }: {
  periods: readonly BalancePeriod[]; selectedMonth?: string | null; onSelect?: (month:string)=>void;
  reference?: Series; label?: string; title?: string; metric?: CashFlowMetric; monthOffset?: number; peakMonth?: string | null;
}) {
  const value=(p:BalancePeriod)=>metricValue(p,metric);
  const safe=(p:BalancePeriod)=>Number.isSafeInteger(value(p));
  if (!periods.length || !periods.every(safe)) return <figure className="pf-balance-chart cv-surface"><figcaption>{title}</figcaption><p>월별 잔액 미산정 · 현재 입력으로 재산정하세요.</p></figure>;
  const values=periods.map(value);
  const other=reference && reference.periods.length===periods.length && reference.periods.every((p,i)=>p.month===periods[i].month && safe(p)) ? reference.periods.map(value) : null;
  const combined=other ? [...values,...other] : values;
  const grid=ticks(Math.min(0,...combined),Math.max(0,...combined,combined.every(v=>v===0)?1e8:1));
  const lo=grid[0], hi=grid.at(-1)!;
  const y=(v:number)=>T+(hi-v)/(hi-lo || 1)*(H-T-B);
  const x=(i:number)=>L+(periods.length===1 ? (W-L-R)/2 : i*(W-L-R)/(periods.length-1));
  const path=(v:number[])=>v.map((n,i)=>[x(i),y(n)].join(',')).join(' ');
  const every=Math.max(1,Math.ceil(periods.length/5));
  const selected=periods.findIndex(p=>p.month===selectedMonth);
  const peak=periods.findIndex(p=>p.month===peakMonth);
  const low=values.findIndex(v=>v===Math.min(...values));
  return <figure className={`cv-surface cv-chart pf-balance-chart${onSelect?" peak-cashflow-chart":""}`}>
    <div className="cv-chart-head"><figcaption className="cv-h2">{title}</figcaption><span className="pf-chart-unit">단위: 억원</span></div>
    <div className="pf-chart-legend"><span><i/>{label}</span>{peak>=0 && <span><i className="pf-peak-key"/>상환 전 최대 차입 월</span>}{other && <span><i className="pf-dashed"/>{reference!.label}</span>}</div>
    <svg viewBox={`0 0 ${W} ${H}`} className="pf-line-chart" role={onSelect?"group":"img"} aria-label={title+(metric==="balance"?" · 월말 현금 및 미충당 부족액":"")}>
      {grid.map(v=><g key={v}><line x1={L} x2={W-R} y1={y(v)} y2={y(v)} stroke={v===0?'#a29c91':'#deddd6'} strokeWidth={1} vectorEffect="non-scaling-stroke"/><text x={L-12} y={y(v)+4} textAnchor="end">{(v/1e8).toLocaleString('ko-KR',{maximumFractionDigits:8})}</text></g>)}
      <polyline fill="none" stroke="#543e35" strokeWidth="2.4" vectorEffect="non-scaling-stroke" strokeLinejoin="round" points={path(values)}/>
      {other && <polyline fill="none" stroke="#bd6c40" strokeWidth="2" vectorEffect="non-scaling-stroke" strokeDasharray="6 5" points={path(other)}/>}
      {selected>=0 && <line x1={x(selected)} x2={x(selected)} y1={T} y2={H-B} stroke="#bd6c40" strokeDasharray="4 4" vectorEffect="non-scaling-stroke"/>}
      {periods.map((p,i)=>{
        const width=periods.length>1?(W-L-R)/(periods.length-1):W-L-R;
        return <g key={p.month} role={onSelect?"button":undefined} tabIndex={onSelect?0:undefined} aria-label={p.month} aria-pressed={onSelect?i===selected:undefined} onClick={()=>onSelect?.(p.month)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();onSelect?.(p.month)}}}>
          {onSelect && <rect x={Math.max(L,x(i)-width/2)} width={Math.min(W-R,x(i)+width/2)-Math.max(L,x(i)-width/2)} y={T} height={H-T-B} fill="transparent"/>}
          {i===peak && <circle data-peak-month={p.month} cx={x(i)} cy={y(values[i])} r={5} fill="#543e35" stroke="white" strokeWidth={1.5}/>}
          {(i!==peak && (i===selected||i===low||periods.length===1)) && <circle cx={x(i)} cy={y(values[i])} r={i===selected?5:4} fill={values[i]<0?'#bd6c40':'#543e35'}/>}
          <title>{p.month+(i===peak?' · 상환 전 최대 차입 월':'')+' · '+(metric==='balance'?(values[i]<0?'미충당 부족액 '+exactWon(p.cash_deficit):'월말 현금 '+exactWon(p.closing_cash)):exactWon(p[metric]))+(other?' · '+reference!.label+' '+compactWon(other[i]):'')}</title>
          {(i===0||i===periods.length-1||i%every===0) && <text x={x(i)} y={H-6} textAnchor={i===0?'start':i===periods.length-1?'end':'middle'}>{i+1+monthOffset}개월</text>}
        </g>
      })}
    </svg>
    <p className="pf-chart-note">{selected>=0 ? periods[selected].month+' 선택 · '+compactWon(values[selected]) : metric==='balance'?'월말 현금 / 미충당 부족액 · 순사업 현금흐름과 구분':title+' · 월별 산정 결과'}</p>
  </figure>;
}
