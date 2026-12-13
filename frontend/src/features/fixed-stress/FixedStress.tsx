import { useState } from 'react';
import type { Session } from '../../contracts';
import { formatMoney, metricReasonText, reasonText, type CalculatedStress, type StressMode, type StressTerms } from './contract';
import { stressBlockReason, stressCapabilities, type StressState } from './useFixedStress';

type Stream = 'general_sale';
const labels: Record<string, string> = {
  general_sale: '일반분양', construction: '직접 공사비',
};
export const stressModeLabels: Record<StressMode, string> = {
  combined: '복합 충격 (공사비 + 수납 지연)',
  cost_only: '공사비 단독 충격',
  delay_only: '분양 수납 지연 단독 충격',
};
const metrics = [
  ['direct_construction', '직접 공사비'], ['cost_before_finance', '금융 전 비용'],
  ['revenue', '일반분양 수입'], ['scoped_margin_before_finance', '금융 전 부분 수지'],
  ['scoped_margin_after_finance', '금융 후 부분 수지'],
  ['finance_cost', '금융비용'], ['interest_paid', '지급 이자'],
  ['pre_financing_max_cash_shortfall', '금융 전 최대 누적 부족액'],
  ['pre_financing_first_shortfall_month', '금융 전 최초 부족월'],
  ['pre_financing_max_shortfall_month', '금융 전 최대 부족월'],
  ['first_shortfall_month', '첫 월말 부족월'], ['first_shortfall_amount', '첫 월말 부족액'],
  ['maximum_cash_deficit', '최대 월말 부족액'],
  ['closing_cash', '종료 월말 현금'],
] as const;
const metricLabels = Object.fromEntries(metrics) as Record<string, string>;

function cell(value: string | null, key: string, reason?: string | null) {
  if (key === 'first_shortfall_month') return reason ? '미산정' : (value ?? '없음');
  if (key === 'pre_financing_first_shortfall_month' || key === 'pre_financing_max_shortfall_month') {
    return reason ? '미산정' : (value ?? '부족 없음');
  }
  return formatMoney(value);
}

function moneyDelta(before: string | null, after: string | null): string | null {
  if (before === null || after === null) return null;
  return (BigInt(after) - BigInt(before)).toString();
}

export function appliedAssumptions(result: CalculatedStress) {
  const terms = result.terms;
  const prov = result.assumption_provenance;
  const mode: StressMode = 'mode' in terms ? terms.mode : (prov.mode ?? 'combined');
  const pct = 'construction_increase_percent' in terms
    ? String(terms.construction_increase_percent)
    : (prov.construction_increase_percent ?? '10');
  const delay = 'receipt_delay_months' in terms
    ? terms.receipt_delay_months
    : (prov.receipt_delay_months ?? 3);
  return { mode, pct, delay };
}

export function StressResult({ value, blockReason = null, compact = false, onOpenInput, onOpenBaseline }: { value: StressState; blockReason?: string | null; compact?: boolean; onOpenInput?: (place: string) => void; onOpenBaseline?: () => void }) {
  if (value.state !== 'calculated' || !value.reply || value.reply.result.state !== 'calculated') {
    const detail = value.reply && value.reply.result.state !== 'calculating' ? value.reply.result : null;
    const reason = detail?.reason ?? (value.state === 'error' ? value.message : value.state);
    return <div role="status">
      <p>{value.state === 'idle' ? (blockReason ?? '상단의 충격 조건을 선택한 뒤 ‘스트레스 계산’을 누르세요.') :
        value.state === 'calculating' ? '스트레스 계산 중입니다.' :
        reasonText[reason ?? ''] ?? '기준 입력 또는 충격 조건이 유효하지 않아 스트레스를 계산하지 못했습니다. 상단 안내와 상세 조건을 확인하세요.'}</p>
      {detail?.overflow && detail.overflow.length > 0 && <ul>{detail.overflow.map(item =>
        <li key={item.stream + item.month}>{labels[item.stream] ?? item.stream} · {item.month} · {formatMoney(item.amount)}</li>)}</ul>}
    </div>;
  }
  const result = value.reply.result;
  const { mode, pct, delay } = appliedAssumptions(result);
  const costText = mode === 'delay_only' ? '직접 공사비 유지(0%)' : `직접 공사비 +${pct}%`;
  const delayText = mode === 'cost_only' ? '분양 수납 일정 유지(0개월)' : `선택 수납 ${delay}개월 지연`;
  const captionText = mode === 'cost_only'
    ? '기준과 공사비 단독 스트레스 비교'
    : mode === 'delay_only'
      ? '기준과 수납 지연 단독 스트레스 비교'
      : '기준과 복합 스트레스 비교';
  const partialReasons = Object.entries(result.metric_reasons)
    .filter((entry): entry is [string, string] => Boolean(entry[1]) && entry[0] !== 'project_profit');
  const isPartialStress = partialReasons.length > 0;
  if (compact) return <CompactStressResult result={result} onOpenInput={onOpenInput} onOpenBaseline={onOpenBaseline} partial={isPartialStress || value.reply.baseline.run.comparison_basis.coverage === 'partial'} />;
  return <div className="cv-stack">
    <p className="cv-tech">{costText} · {delayText} · {result.terms.financing_fixed ? '조달 일정 고정' : '자금조달 미입력 · 독립 항목 부분 산정'} · {value.reply.baseline.run.comparison_basis.coverage === 'partial' ? '부분 회계 범위' : '입력자가 선언한 전체 범위'}</p>
    <p className="cv-tech">{result.terms.streams.length > 0 ? `대상 ${result.terms.streams.map(stream => labels[stream] + ' ' + result.terms.sales_start[stream]).join(' · ')} · ` : ''}사용자 확인 가정 · 월말 부족액은 차입 필요액이나 실제 PF 승인금액과 별도입니다.</p>
    {isPartialStress && <p className="cv-note-sand" role="status"><strong>부분 입력 기준 스트레스 산정</strong> · 입력이 확인된 항목만 계산했으며 미산정 지표가 포함되어 있습니다. 전체 사업수지 또는 자금 여력 계산으로 해석할 수 없습니다.</p>}
    <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
      <table className="cv-table cv-decision-result"><caption>{captionText}</caption>
        <thead><tr><th scope="col">항목</th><th scope="col">기준</th><th scope="col">스트레스</th><th scope="col">차이</th></tr></thead>
        <tbody>{metrics.map(([key, label]) => {
          const reason = result.metric_reasons[key];
          return <tr key={key}><th scope="row">{label}</th>
            <td>{cell(result.baseline[key], key, reason)}</td><td>{cell(result.stress[key], key, reason)}</td>
            <td>{key.endsWith('_month') ? (reason ? '미산정' : '—') : formatMoney(result.delta[key])}</td></tr>;
        })}</tbody>
      </table>
    </div>
    {partialReasons.length > 0 && <details>
      <summary>미산정 지표 사유 ({partialReasons.length}건)</summary>
      <ul>{partialReasons.map(([key, reason]) =>
        <li key={key}>{metricLabels[key] ?? key} · {metricReasonText[reason] ?? reason}</li>)}</ul>
    </details>}
    {result.metric_reasons?.project_profit && <p>부분 회계 범위로 전체 사업이익은 미산정입니다.</p>}
    <p>보유 현금과 명시된 이자·수수료 기준이며 자동 자금조달은 계산하지 않습니다.</p>
    <details><summary>월별 원장과 수납 배분</summary><Ledger result={result} /></details>
  </div>;
}

// Exact integer conversion; retain small amounts in won to avoid rounding them to zero.
function compactMoney(value: string | null, signed = false) {
  if (value === null) return '미산정';
  const n = BigInt(value), abs = n < 0n ? -n : n;
  const sign = n < 0n ? '-' : signed && n > 0n ? '+' : '';
  if (abs < 10000000n) return (signed && n > 0n ? '+' : '') + formatMoney(value);
  const tenths = (abs + 5000000n) / 10000000n;
  return sign + (tenths / 10n).toLocaleString('ko-KR') + '.' + (tenths % 10n).toString() + '억';
}

function CompactStressResult({ result, partial, onOpenInput, onOpenBaseline }: {
  result: CalculatedStress; partial: boolean; onOpenInput?: (place: string) => void; onOpenBaseline?: () => void;
}) {
  const { mode, pct, delay } = appliedAssumptions(result);
  const schedule = '기간·수납·지급·금융비용 가정 수정';
  const sale = '일반분양 주택형별 가격';
  const cost = '공사비 산정 기준';
  const reasonFor = (key: typeof metrics[number][0]) => result.metric_reasons[key] ??
    (key.startsWith('pre_financing_') ? result.metric_reasons.pre_financing_max_cash_shortfall : null);
  const available = metrics.filter(([key]) => !reasonFor(key) &&
    (key.endsWith('_month') || (result.baseline[key] !== null && result.stress[key] !== null)));
  const unavailable = metrics.filter(row => !available.includes(row));
  const groups = new Map<string, Set<string>>();
  const add = (place: string, label: string) => {
    const group = groups.get(place) ?? new Set<string>();
    group.add(label); groups.set(place, group);
  };
  for (const [key, label] of unavailable) {
    const reason = reasonFor(key);
    switch (reason) {
      case 'missing_general_sale_revenue': add(sale, '분양가·물량 확인'); break;
      case 'missing_construction_cost': add(cost, '공사비 확인'); break;
      case 'missing_revenue_and_construction_cost': add(sale, '분양가·물량 확인'); add(cost, '공사비 확인'); break;
      case 'missing_financing_terms_or_schedule':
      case 'financing_cost_requires_debt_schedule': add(schedule, '금융비용 일정 확인'); break;
      case 'missing_monthly_cash_flow_ledger':
      case 'missing_cash_flow_ledger_inputs': add(schedule, '수납·지급 및 자금 일정 확인'); break;
      case 'missing_revenue_cost_or_financing':
        if (result.baseline.revenue === null || result.stress.revenue === null) add(sale, '분양가·물량 확인');
        if (result.baseline.cost_before_finance === null || result.stress.cost_before_finance === null) add(cost, '공사비 확인');
        if (result.baseline.finance_cost === null || result.stress.finance_cost === null) add(schedule, '금융비용 일정 확인');
        if (!groups.size) add('', '사업수지 확인');
        break;
      default: add('', label + ' 확인'); break;
    }
  }
  const money = (v: string | null, signed = false) => <span title={formatMoney(v)}>{compactMoney(v, signed)}</span>;
  const table = (rows: typeof available) => <div className="pf-stress-table-wrap"><table className="cv-table cv-decision-result pf-stress-table">
    <thead><tr><th scope="col">항목</th><th scope="col">기준</th><th scope="col">변경</th><th scope="col">증감</th></tr></thead>
    <tbody>{rows.map(([key, label]) => {
      const reason = reasonFor(key), month = key.endsWith('_month');
      return <tr key={key}><th scope="row">{label}</th>
        <td>{reason ? '미산정' : month ? cell(result.baseline[key], key) : money(result.baseline[key])}</td>
        <td>{reason ? '미산정' : month ? cell(result.stress[key], key) : money(result.stress[key])}</td>
        <td>{reason ? '미산정' : month ? '—' : money(result.delta[key], true)}</td></tr>;
    })}</tbody></table></div>;
  const heroKey = mode === 'delay_only' ? (available.some(([key]) => key === 'maximum_cash_deficit') ? 'maximum_cash_deficit' : 'pre_financing_max_cash_shortfall') : 'direct_construction';
  const hero = available.some(([key]) => key === heroKey) && result.delta[heroKey] !== null;
  return <div className="pf-stress-compact">
    <div className="pf-stress-applied">{mode !== 'delay_only' && <span>공사비 +{pct}%</span>}{mode !== 'cost_only' && <span>수납 {delay}개월 지연</span>}</div>
    {hero && <div className="pf-stress-hero"><small>{metricLabels[heroKey]} 증감</small><strong>{money(result.delta[heroKey], true)}</strong>
      <p>기준 {money(result.baseline[heroKey])} → 변경 {money(result.stress[heroKey])}</p></div>}
    {partial && <p className="pf-stress-partial" role="status">일부 지표만 산정되었습니다. 전체 사업수지는 아닙니다.</p>}
    {available.length > 0 && <div><h4>산정 결과</h4>{table(available)}<small className="muted">금액: 억원 또는 원 · 금액에 마우스를 올려 원 단위 확인</small></div>}
    {groups.size > 0 && <div className="pf-stress-missing"><h4>추가 입력 및 확인</h4>
      {[...groups].map(([place, items]) => <div key={place}><span>{[...items].join(' · ')}</span>
        {place && onOpenInput ? <button type="button" className="cv-link-button" onClick={() => onOpenInput(place)}>확인 →</button> :
          onOpenBaseline && <button type="button" className="cv-link-button" onClick={onOpenBaseline}>사업수지 확인 →</button>}</div>)}</div>}
    {unavailable.length > 0 && <details><summary>전체 분석 지표</summary>{table([...metrics])}</details>}
    <details><summary>상세 산정 근거</summary><p>기존 금융 조건 {result.terms.financing_fixed ? '고정' : '미입력'} · 월말 부족액은 실제 PF 승인금액이나 차입 필요액과 별도입니다. 자동 자금조달은 계산하지 않습니다.</p>
      {result.terms.streams.length > 0 && <p>{result.terms.streams.map(stream => labels[stream] + ' ' + result.terms.sales_start[stream]).join(' · ')}</p>}
      {Object.entries(result.metric_reasons).filter(([, reason]) => Boolean(reason)).map(([key, reason]) => <p key={key}>{metricLabels[key] ?? key} · {metricReasonText[reason!] ?? reason}</p>)}</details>
    <details><summary>월별 원장과 수납 배분</summary><Ledger result={result}/></details>
  </div>;
}

function Ledger({ result }: { result: CalculatedStress }) {
  return <div className="cv-stack">
    {result.monthly.stress.length > 0 ? <div style={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="월별 현금흐름 가로 스크롤"><table className="cv-table" style={{ whiteSpace: 'nowrap' }}><caption>월별 현금흐름</caption>
      <thead><tr><th scope="col">월</th><th>기준 수납</th><th>스트레스 수납</th><th>기준 지급</th><th>스트레스 지급</th><th>기준 사업CF</th><th>스트레스 사업CF</th><th>사업CF 차이</th><th>기준 누적사업CF</th><th>스트레스 누적사업CF</th><th>기준 현금</th><th>스트레스 현금</th><th>기준 이자</th><th>스트레스 이자</th><th>기준 수수료</th><th>스트레스 수수료</th></tr></thead>
      <tbody>{result.monthly.stress.map((row, index) => {
        const base = result.monthly.baseline[index];
        return <tr key={row.month}><th scope="row">{row.month}</th>
          <td>{formatMoney(base.receipts)}</td><td>{formatMoney(row.receipts)}</td>
          <td>{formatMoney(base.payments)}</td><td>{formatMoney(row.payments)}</td>
          <td>{formatMoney(base.project_cf)}</td><td>{formatMoney(row.project_cf)}</td><td>{formatMoney(moneyDelta(base.project_cf, row.project_cf))}</td>
          <td>{formatMoney(base.cumulative_project_cf)}</td><td>{formatMoney(row.cumulative_project_cf)}</td>
          <td>{formatMoney(base.closing_cash)}</td><td>{formatMoney(row.closing_cash)}</td>
          <td>{formatMoney(base.interest_paid)}</td><td>{formatMoney(row.interest_paid)}</td>
          <td>{formatMoney(base.fees_paid)}</td><td>{formatMoney(row.fees_paid)}</td></tr>;
      })}</tbody></table></div>
      : <p className="cv-tech">월별 수납·지급 또는 자금 일정이 없어 월별 원장은 미산정입니다.</p>}
    {Object.entries(result.streams.stress).map(([name, line]) => <details key={name}>
      <summary>{labels[name] ?? name} · 인식 {formatMoney(line.economic_total)} · 기간 내 {formatMoney(line.cash_total)}</summary>
      {line.allocations
        ? <ul>{line.allocations.map((amount, index) => <li key={index}>{result.monthly.stress[index]?.month ?? `${index + 1}개월차`} · 기준 {formatMoney(result.streams.baseline[name]?.allocations?.[index] ?? null)} · 스트레스 {formatMoney(amount)}</li>)}</ul>
        : <p className="cv-tech">월별 배분 일정이 없어 월별 내역은 미산정입니다.</p>}
    </details>)}
  </div>;
}

export function StressControls({ session, value, execute, check, canCheck, enabled, baselineRunId, onOpenBaseline, onOpenInput, onPfScheduleRisk }: {
  session: Session | null; value: StressState; execute: (terms: StressTerms) => void;
  check: () => void; canCheck: boolean; enabled: boolean; baselineRunId: string | null; onOpenBaseline?: () => void; onOpenInput?: (place: string) => void;
  onPfScheduleRisk?: (maturity: string, draw: string) => Promise<{ status: string }>;
}) {
  const { eligible, hasCost, hasDelay, hasFinancing } = stressCapabilities(session);
  const blockReason = !enabled ? stressBlockReason(session) : null;
  const schedule = session?.view.request.project_schedule as { sale_start?: string } | undefined;
  const periods = session?.view.request.scenario.periods as string[] | null | undefined;
  const verifiedSaleStart = schedule?.sale_start || '';
  const fallbackSaleStart = !verifiedSaleStart ? (periods?.[0] ?? '') : '';
  const defaultSaleStart = verifiedSaleStart || fallbackSaleStart;
  const usingAssumedStart = !verifiedSaleStart && Boolean(fallbackSaleStart);
  const [mode, setMode] = useState<StressMode>(() => (hasCost && hasDelay) ? 'combined' : hasCost ? 'cost_only' : hasDelay ? 'delay_only' : 'combined');
  const [costPercent, setCostPercent] = useState('10');
  const [delayMonths, setDelayMonths] = useState('3');
  const selected: Stream[] = ['general_sale'];
  const [starts, setStarts] = useState<Record<Stream, string>>({ general_sale: defaultSaleStart });
  const [financing, setFinancing] = useState(false);
  const [pfDates, setPfDates] = useState({ maturity: '', draw: '', alternativeMaturity: '', alternativeDraw: '' });
  const [pfResult, setPfResult] = useState<{ base: string; alternative: string } | null>(null);
  const [pfError, setPfError] = useState('');

  const needsCost = mode === 'cost_only' || mode === 'combined';
  const needsDelay = mode === 'delay_only' || mode === 'combined';
  const modeAvailable = (mode === 'cost_only' && hasCost) || (mode === 'delay_only' && hasDelay) || (mode === 'combined' && hasCost && hasDelay);
  const missingConditions = [
    ...(needsCost && !hasCost ? [{ label: '공사비 확인 필요', place: '공사비 산정 기준' }] : []),
    ...(needsDelay && !hasDelay ? [
      { label: '분양가 확인', place: '일반분양 주택형별 가격' },
      { label: '수납 일정 확인', place: '기간·수납·지급·금융비용 가정 수정' },
    ] : []),
  ];
  const parsedCost = needsCost ? Number(costPercent) : 0;
  const parsedDelay = needsDelay ? Number(delayMonths) : 0;
  const costValid = !needsCost || (/^\d+(?:\.\d{1,2})?$/.test(costPercent.trim()) && parsedCost > 0 && parsedCost <= 200);
  const delayValid = !needsDelay || (/^\d+$/.test(delayMonths.trim()) && Number.isInteger(parsedDelay) && parsedDelay >= 1 && parsedDelay <= 60);
  const delaySelectionValid = !needsDelay || (selected.length > 0 && selected.every(stream => starts[stream]));
  const financingConfirmed = !hasFinancing || financing;
  const ready = enabled && modeAvailable && costValid && delayValid && delaySelectionValid && financingConfirmed;

  const previous = value.state === 'calculated' && value.reply?.result.state === 'calculated'
    ? value.reply.result.terms : null;
  const prevApplied = previous && value.state === 'calculated' && value.reply?.result.state === 'calculated'
    ? appliedAssumptions(value.reply.result) : null;
  const effectiveStreams = needsDelay ? selected : [];
  const changed = previous && prevApplied && (
    prevApplied.mode !== mode ||
    Number(prevApplied.pct) !== parsedCost ||
    prevApplied.delay !== parsedDelay ||
    previous.streams.length !== effectiveStreams.length ||
    previous.streams.some(stream => !effectiveStreams.includes(stream) || starts[stream] !== previous.sales_start[stream]) ||
    !financingConfirmed
  );

  function submit() {
    if (!ready) return;
    const streams = needsDelay ? selected : [];
    execute({
      version: 'fixed-stress-1',
      mode,
      construction_increase_percent: parsedCost,
      receipt_delay_months: parsedDelay,
      streams,
      sales_start: Object.fromEntries(streams.map(stream => [stream, starts[stream]])),
      other_revenues_unaffected: true,
      financing_fixed: hasFinancing,
    });
  }

  return <div className="pf-stress-layout">
    <section className="cv-surface pf-stress-settings" aria-label="스트레스 조건">
      <h3>스트레스 조건</h3>
      <fieldset disabled={!enabled || value.state === 'calculating'}>
        <div className="pf-stress-modes" role="group" aria-label="분석 유형">
          {([['cost_only', '공사비 상승'], ['delay_only', '수납 지연'], ['combined', '복합 조건']] as const).map(([key, label]) =>
            <button type="button" key={key} aria-pressed={mode === key} onClick={() => setMode(key)}>{label}</button>)}
        </div>
        {needsCost && <label className="pf-stress-field">공사비 증가율
          <span className="pf-stress-number"><input type="number" min="0.01" max="200" step="0.01" aria-label="직접 공사비 증가율 (%)"
            value={costPercent} onChange={event => setCostPercent(event.target.value)} /><span>%</span></span>
        </label>}
        {needsDelay && <label className="pf-stress-field">수납 지연 기간
          <span className="pf-stress-number"><input type="number" min="1" max="60" step="1" aria-label="일반분양 수납 지연 (개월)"
            value={delayMonths} onChange={event => setDelayMonths(event.target.value)} /><span>개월</span></span>
        </label>}
        {needsDelay && <div className="pf-stress-schedule">
          <label className="pf-stress-field">{usingAssumedStart ? '분양 시작월 (가정)' : '분양 시작월'}
            <input type="month" value={starts.general_sale}
              onChange={event => setStarts({ general_sale: event.target.value })} />
          </label>
          {usingAssumedStart && <p className="cv-tech">실제 분양 시작월 미확인</p>}
        </div>}
        {hasFinancing && <label className="pf-stress-check"><input type="checkbox" checked={financing} onChange={event => setFinancing(event.target.checked)} /> 기존 금융 조건 유지에 동의합니다.</label>}
      </fieldset>
      {eligible && missingConditions.length > 0 && <div className="pf-stress-missing">
        {missingConditions.map(item => <div key={item.place}><span>{item.label}</span>
          {onOpenInput && <button type="button" className="cv-link-button" onClick={() => onOpenInput(item.place)}>확인 →</button>}
        </div>)}
      </div>}
      <div className="pf-stress-actions">
        <button type="button" className="peak-button pf-primary" disabled={!ready || value.state === 'calculating' || (value.state === 'error' && canCheck)} onClick={submit}>분석 실행</button>
        {canCheck && (value.state === 'calculating' || value.state === 'error') &&
          <button type="button" className="peak-button" onClick={check}>진행 중인 계산 확인</button>}
      </div>
      {onPfScheduleRisk && (
        <details className="pf-stress-schedule-risk">
          <summary>브릿지 만기와 본PF 인출 지연 비교</summary>
          <p className="cv-tech">직접 입력한 예정일의 선후 관계를 비교합니다. 차환 실행이나 현금흐름 계산은 포함하지 않습니다.</p>
          <form onSubmit={event => {
            event.preventDefault();
            setPfError('');
            setPfResult(null);
            void Promise.all([
              onPfScheduleRisk(pfDates.maturity, pfDates.draw),
              onPfScheduleRisk(pfDates.alternativeMaturity, pfDates.alternativeDraw),
            ])
              .then(([a, b]) => setPfResult({ base: a.status, alternative: b.status }))
              .catch(() => setPfError('일정 조건을 확인하지 못했습니다.'));
          }}>
            <div className="pf-stress-date-grid">
              {([
                ['maturity', '기준 브릿지 만기'],
                ['draw', '기준 본PF 예정 인출일'],
                ['alternativeMaturity', '변경 브릿지 만기'],
                ['alternativeDraw', '변경 본PF 예정 인출일'],
              ] as const).map(([key, label]) => (
                <label key={key} className="pf-stress-field">
                  {label}
                  <input type="date" value={pfDates[key]} onChange={e => { setPfResult(null); setPfDates({ ...pfDates, [key]: e.target.value }); }} />
                </label>
              ))}
            </div>
            <button type="submit" className="peak-button">일정 위험 비교</button>
          </form>
          {pfResult && (
            <p className="cv-tech" role="status">
              기준: {pfResult.base === 'undetermined' ? '일정 미확정' : pfResult.base === 'review_required' ? '만기 후 인출 · 검토 필요' : '만기 이후 지연 없음'}
              {' · '}
              변경: {pfResult.alternative === 'undetermined' ? '일정 미확정' : pfResult.alternative === 'review_required' ? '만기 후 인출 · 검토 필요' : '만기 이후 지연 없음'}
            </p>
          )}
          {pfError && <p role="alert" className="bad">{pfError}</p>}
        </details>
      )}
    </section>
    <section className="cv-surface pf-stress-results" aria-label="분석 결과">
      <h3>분석 결과</h3>
      {changed && <p role="status">조건이 변경되었습니다. 이전 분석 결과입니다.</p>}
      {(value.state === 'idle' || value.state === 'stale') ? <div className="pf-stress-empty" role="status">
        <svg width="42" height="42" viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M5 33V7M5 33h30M9 14l9 5 7-4 10 12"/><path strokeDasharray="3 3" d="M9 13h26"/></svg>
        <strong>{!enabled || value.state === 'stale' ? (!enabled ? '사업수지 확인 필요' : '스트레스 재분석 필요') : '분석 전'}</strong>
        {blockReason && !eligible && !blockReason.startsWith('먼저 상단에서') && <p>{blockReason}</p>}
        {(!enabled || value.state === 'stale') && onOpenBaseline && <button type="button" className="cv-link-button" onClick={onOpenBaseline}>사업성 분석으로 이동 →</button>}
      </div> : <StressResult value={value} blockReason={blockReason} compact onOpenInput={onOpenInput} onOpenBaseline={onOpenBaseline}/>}
    </section>
  </div>;
}
