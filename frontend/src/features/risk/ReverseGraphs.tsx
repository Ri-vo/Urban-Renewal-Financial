import type { ReverseResult } from './reverse-contract';
import { displayWon, groupedDecimal } from '../finance/money-format';
import { exactValue, numericMetric, graphPoints, integerGraphPosition, ratioGraphPositions, type GraphTarget } from './reverse-graph';

export function ReverseGraphs({ result, variableLabel, metricNames, fallbackTargets, currentValue, axisLabel = groupedDecimal }: {
  result: ReverseResult; variableLabel: string; metricNames: Record<string, string>; fallbackTargets: GraphTarget[];
  currentValue?: string; axisLabel?: (value: string) => string;
}) {
  const targets = result.search?.targets ?? fallbackTargets;
  const evaluated = result.evaluations ?? [];
  if (!evaluated.length) return null;
  const minX = evaluated.reduce((min, p) => BigInt(p.value) < min ? BigInt(p.value) : min, BigInt(evaluated[0].value));
  const maxX = evaluated.reduce((max, p) => BigInt(p.value) > max ? BigInt(p.value) : max, BigInt(evaluated[0].value));
  const x = (v: string) => maxX === minX ? 300 : 92 + 430 * Number((BigInt(v) - minX) * 1000000n / (maxX - minX)) / 1000000;
  return <>{targets.map((target, index) => {
    const ratio = target.metric === 'construction_cost_coverage_ratio' || target.metric === 'construction_and_financing_cost_coverage_ratio';
    const threshold = numericMetric(target.value, target.metric);
    const points = graphPoints(result, target.metric);
    if (threshold === null || !points.length) return null;
    const min = Math.min(threshold, ...points.map(p => p.y));
    const max = Math.max(threshold, ...points.map(p => p.y));
    if (!Number.isFinite(max - min)) return null;
    const integers = !ratio && typeof target.value === 'string' && /^-?\d+$/.test(target.value)
      ? [target.value, ...points.map(p => p.exact)].map(BigInt) : [];
    const integerMin = integers.length ? integers.reduce((a, b) => a < b ? a : b) : null;
    const integerMax = integers.length ? integers.reduce((a, b) => a > b ? a : b) : null;
    const ratioValues = ratio ? [exactValue(target.value), ...points.map(p => p.exact)] : [];
    const ratioPositions = ratio ? ratioGraphPositions(ratioValues) : [];
    const y = (v: number, exact?: string) => ratio && exact !== undefined
      ? 170 - 140 * ratioPositions[ratioValues.indexOf(exact)]
      : integerMin !== null && integerMax !== null && exact !== undefined
      ? 170 - 140 * integerGraphPosition(exact, String(integerMin), String(integerMax))
      : min === max ? 100 : 170 - 140 * (v - min) / (max - min);
    const byValue = new Map(points.map(p=>[p.value,p]));
    let connected = false;
    const linePath = [...evaluated].sort((a,b)=>BigInt(a.value)<BigInt(b.value)?-1:BigInt(a.value)>BigInt(b.value)?1:0).map(p=>{
      const point=byValue.get(p.value);
      if (!point || p.state==='unknown') {connected=false;return '';}
      const command=connected?'L':'M';
      connected=true;
      return command+x(point.value)+' '+y(point.y,point.exact);
    }).join(' ');
    const label = (v: number) => ratio ? new Intl.NumberFormat('ko-KR', { maximumSignificantDigits: 4 }).format(v) + '%' : displayWon(v);
    return <figure className="cv-reverse-graph" key={target.metric + ':' + index}>
      <figcaption><strong>{metricNames[target.metric] ?? target.metric}</strong> · 목표 {target.op} {ratio ? label(threshold) : displayWon(target.value)} <span className="cv-small">({exactValue(target.value)}{ratio ? ' 비율' : '원'})</span></figcaption>
      <svg viewBox="0 0 580 218" role="img" aria-label={variableLabel + '에 따른 ' + (metricNames[target.metric] ?? target.metric) + ' 실제 평가값과 목표선'}>
        <path d="M92 20V180H522" fill="none" stroke="currentColor" opacity=".35" />
        {currentValue && /^\d+$/.test(currentValue) && BigInt(currentValue) >= minX && BigInt(currentValue) <= maxX && <line x1={x(currentValue)} x2={x(currentValue)} y1="20" y2="180" stroke="#87796D" strokeDasharray="3 4"><title>현재 조건 {axisLabel(currentValue)}</title></line>}
        <line x1="92" x2="522" y1={y(threshold, exactValue(target.value))} y2={y(threshold, exactValue(target.value))} stroke="#A55E37" strokeDasharray="5 4" />
        <text x="526" y={y(threshold, exactValue(target.value))-4} fontSize="11" fill="currentColor">목표</text>
        <text x="88" y="33" fontSize="11" textAnchor="end" fill="currentColor">{integerMax !== null ? displayWon(String(integerMax)) : label(max)}</text>
        {(integerMin !== null ? integerMin !== integerMax : min !== max) && <text x="88" y="174" fontSize="11" textAnchor="end" fill="currentColor">{integerMin !== null ? displayWon(String(integerMin)) : label(min)}</text>}
        <text x={minX === maxX ? 300 : 92} y="196" fontSize="11" textAnchor={minX === maxX ? 'middle' : 'start'} fill="currentColor">{axisLabel(String(minX))}</text>
        {maxX !== minX && <text x="522" y="196" fontSize="11" textAnchor="end" fill="currentColor">{axisLabel(String(maxX))}</text>}
        <text x="300" y="212" fontSize="11" textAnchor="middle" fill="currentColor">{variableLabel}</text>
        <path d={linePath} fill="none" stroke="#776257" strokeWidth="1.7" strokeLinejoin="round" />
        {points.map(p => <circle key={p.value} cx={x(p.value)} cy={y(p.y, p.exact)} r={result.candidate && p.value === result.best ? 6 : 2} fill={p.state === 'feasible' ? '#3C795E' : p.state === 'infeasible' ? '#985B46' : '#858585'} stroke={result.candidate && p.value === result.best ? '#25251E' : 'none'} strokeWidth="2"><title>{axisLabel(p.value)} · {p.exact} · {p.state === 'feasible' ? '전체 충족' : p.state === 'infeasible' ? '전체 미충족' : '미산정'}{result.candidate && p.value === result.best ? ' · 검증 후보' : ''}</title></circle>)}
      </svg>
      <small>선: 실제 평가값 연결(중간값 미검증) · 녹색: 충족 · 갈색: 미충족 · 회색: 미산정 · 테두리: 후보 · 세로 점선: 현재 조건{evaluated.length > points.length ? ' · 수치 미표시 '+(evaluated.length-points.length)+'개' : ''}</small>
    </figure>;
  })}</>;
}
