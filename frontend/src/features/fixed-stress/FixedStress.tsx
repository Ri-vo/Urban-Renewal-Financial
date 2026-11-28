import { useState } from 'react';
import type { Session } from '../../contracts';
import { formatMoney, reasonText, type CalculatedStress, type StressTerms } from './contract';
import type { StressState } from './useFixedStress';

type Stream = 'general_sale' | 'commercial';
const labels: Record<string, string> = {
  general_sale: '일반분양', commercial: '상가', construction: '직접 공사비',
  'revenue.member': '조합원 수입', 'revenue.rental': '임대 수입', 'revenue.other': '기타 수입',
  'cost.land_rights': '토지·권리 비용', 'cost.relocation': '이주 비용', 'cost.indirect': '간접비',
  'cost.tax': '세금', 'cost.contingency': '예비비', 'cost.other': '기타 비용',
};
const metrics = [
  ['direct_construction', '직접 공사비'], ['cost_before_finance', '금융 전 비용'],
  ['revenue', '가정 매출'], ['project_profit', '범위 내 사업이익'],
  ['finance_cost', '금융비용'], ['interest_paid', '지급 이자'],
  ['first_shortfall_month', '첫 월말 부족월'], ['first_shortfall_amount', '첫 월말 부족액'],
  ['maximum_cash_deficit', '최대 월말 부족액'], ['peak_debt_before_repayment', '상환 전 최대 차입'],
  ['closing_cash', '종료 월말 현금'], ['closing_debt', '종료 월말 차입'],
] as const;

function cell(value: string | null, key: string) {
  if (key === 'first_shortfall_month') return value ?? '없음';
  return formatMoney(value);
}

export function StressResult({ value }: { value: StressState }) {
  if (value.state !== 'calculated' || !value.reply || value.reply.result.state !== 'calculated') {
    const detail = value.reply && value.reply.result.state !== 'calculating' ? value.reply.result : null;
    const reason = detail?.reason ?? (value.state === 'error' ? value.message : value.state);
    return <div role="status">
      <p>{value.state === 'idle' ? '스트레스 미산정 · Finance에서 가정을 확인하세요.' :
        value.state === 'calculating' ? '스트레스 계산 중입니다.' :
        reasonText[reason ?? ''] ?? '현재 스트레스 결과가 없습니다. Finance에서 기준과 가정을 확인하세요.'}</p>
      {detail?.overflow && detail.overflow.length > 0 && <ul>{detail.overflow.map(item =>
        <li key={item.stream + item.month}>{labels[item.stream] ?? item.stream} · {item.month} · {formatMoney(item.amount)}</li>)}</ul>}
    </div>;
  }
  const result = value.reply.result;
  return <div className="cv-stack">
    <p className="cv-tech">가정 시나리오 · 결과 ID {result.run_id} · 기준 Run {value.reply.baseline.run_id}</p>
    <p className="cv-tech">가정 확인 시각 {result.assumption_provenance.created_at} · 세션 사용자 확인</p>
    <p className="cv-tech">직접 공사비 +10% · 선택 수납 3개월 지연 · 조달 일정 고정 · {value.reply.baseline.run.comparison_basis.coverage === 'partial' ? '부분 회계 범위' : '입력자가 선언한 전체 범위'}</p>
    <p className="cv-tech">사업지 {result.binding.site_id} · Plan {result.binding.plan_id} v{result.binding.plan_version} · 시나리오 {result.binding.scenario_id} v{result.binding.scenario_version} · 원천 {value.reply.baseline.run.source_snapshot}</p>
    <p className="cv-tech">대상 {result.terms.streams.map(stream => labels[stream] + ' ' + result.terms.sales_start[stream]).join(' · ')} · 사용자 확인 가정 · 조합원·임대·기타 수입은 고정 · 월말 부족액은 차입 필요액이나 실제 PF 승인금액과 별도입니다.</p>
    <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
      <table className="cv-table cv-decision-result"><caption>기준과 복합 스트레스 비교</caption>
        <thead><tr><th scope="col">항목</th><th scope="col">기준</th><th scope="col">스트레스</th><th scope="col">차이</th></tr></thead>
        <tbody>{metrics.map(([key, label]) => <tr key={key}><th scope="row">{label}</th>
          <td>{cell(result.baseline[key], key)}</td><td>{cell(result.stress[key], key)}</td>
          <td>{key === 'first_shortfall_month' ? '—' : formatMoney(result.delta[key])}</td></tr>)}</tbody>
      </table>
    </div>
    {result.metric_reasons.project_profit && <p>부분 회계 범위로 전체 사업이익은 미산정입니다.</p>}
    <p>실제 PF 적격성·승인 한도·트랜치 미산정 · 단일 시설의 입력된 조달 일정 기준. 자동 차입과 수납 연동 상환은 계산하지 않습니다.</p>
    <details><summary>월별 원장과 수납 배분</summary><Ledger result={result} /></details>
  </div>;
}

function Ledger({ result }: { result: CalculatedStress }) {
  return <div className="cv-stack">
    <div style={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="월별 현금흐름 가로 스크롤"><table className="cv-table" style={{ whiteSpace: 'nowrap' }}><caption>월별 현금흐름</caption>
      <thead><tr><th scope="col">월</th><th>기준 수납</th><th>스트레스 수납</th><th>기준 지급</th><th>스트레스 지급</th><th>기준 현금</th><th>스트레스 현금</th><th>기준 인출</th><th>스트레스 인출</th><th>기준 상환</th><th>스트레스 상환</th><th>기준 이자</th><th>스트레스 이자</th><th>기준 수수료</th><th>스트레스 수수료</th><th>기준 차입</th><th>스트레스 차입</th><th>만기 미상환</th></tr></thead>
      <tbody>{result.monthly.stress.map((row, index) => <tr key={row.month}><th scope="row">{row.month}</th>
        <td>{formatMoney(result.monthly.baseline[index].receipts)}</td><td>{formatMoney(row.receipts)}</td>
        <td>{formatMoney(result.monthly.baseline[index].payments)}</td><td>{formatMoney(row.payments)}</td>
        <td>{formatMoney(result.monthly.baseline[index].closing_cash)}</td><td>{formatMoney(row.closing_cash)}</td>
                <td>{formatMoney(result.monthly.baseline[index].debt_draw)}</td><td>{formatMoney(row.debt_draw)}</td>
        <td>{formatMoney(result.monthly.baseline[index].principal_repayment)}</td><td>{formatMoney(row.principal_repayment)}</td>
        <td>{formatMoney(result.monthly.baseline[index].interest_paid)}</td><td>{formatMoney(row.interest_paid)}</td>
        <td>{formatMoney(result.monthly.baseline[index].fees_paid)}</td><td>{formatMoney(row.fees_paid)}</td>
        <td>{formatMoney(result.monthly.baseline[index].closing_debt)}</td><td>{formatMoney(row.closing_debt)}</td>
        <td>{row.maturity_unpaid ? '미상환' : '없음'}</td></tr>)}</tbody></table></div>
    {Object.entries(result.streams.stress).map(([name, line]) => <details key={name}>
      <summary>{labels[name] ?? name} · 인식 {formatMoney(line.economic_total)} · 기간 내 {formatMoney(line.cash_total)}</summary>
      <ul>{line.allocations.map((amount, index) => <li key={index}>{result.monthly.stress[index].month} · 기준 {formatMoney(result.streams.baseline[name].allocations[index])} · 스트레스 {formatMoney(amount)}</li>)}</ul>
    </details>)}
  </div>;
}

export function StressControls({ session, value, execute, check, canCheck, enabled, baselineRunId }: {
  session: Session | null; value: StressState; execute: (terms: StressTerms) => void;
  check: () => void; canCheck: boolean; enabled: boolean; baselineRunId: string | null;
}) {
  const [selected, setSelected] = useState<Stream[]>([]);
  const [starts, setStarts] = useState<Record<Stream, string>>({ general_sale: '', commercial: '' });
  const [other, setOther] = useState(false);
  const [financing, setFinancing] = useState(false);
  const ready = enabled && selected.length > 0 && selected.every(stream => starts[stream]) && other && financing;
  const previous = value.state === 'calculated' && value.reply?.result.state === 'calculated'
    ? value.reply.result.terms : null;
  const changed = previous && (previous.streams.length !== selected.length ||
    previous.streams.some(stream => !selected.includes(stream) || starts[stream] !== previous.sales_start[stream]) ||
    !other || !financing);
  function submit() {
    if (!ready) return;
    execute({ version: 'fixed-stress-1', streams: selected,
      sales_start: Object.fromEntries(selected.map(stream => [stream, starts[stream]])),
      other_revenues_unaffected: true, financing_fixed: true });
  }
  return <div className="cv-stack">
    <p>가정 조건 · 직접 공사비 10% 증가 및 확인한 판매 수납 3개월 지연</p>
    <p>현재 기준 · {session?.view.request.plan.site_id ?? '미연결'} · Plan v{session?.view.request.plan.version} · {session?.view.request.scenario.scenario_id} · 시나리오 v{session?.view.request.scenario.version} · 원천 {session?.view.snapshot_id ?? '미확인'} · 입력 {session?.view.result?.binding.input_hash ?? '미산정'}</p>
    <p>기준 Run {baselineRunId ?? '확인 중'}</p>
    <fieldset disabled={!enabled || value.state === 'calculating'}><legend>지연 대상과 기존 판매 시작월 확인</legend>
      {(['general_sale', 'commercial'] as Stream[]).map(stream => <div key={stream}>
        <label><input type="checkbox" checked={selected.includes(stream)} onChange={event =>
          setSelected(event.target.checked ? [...selected, stream] : selected.filter(item => item !== stream))} /> {labels[stream]}</label>
        {selected.includes(stream) && <label> 기존 시작월 <input type="month" value={starts[stream]}
          onChange={event => setStarts({ ...starts, [stream]: event.target.value })} /></label>}
      </div>)}
      <label><input type="checkbox" checked={other} onChange={event => setOther(event.target.checked)} /> 조합원·임대·기타 수입은 지연되지 않음을 확인합니다.</label><br />
      <label><input type="checkbox" checked={financing} onChange={event => setFinancing(event.target.checked)} /> 대출·상환·출자 등 자금 일정은 고정됨을 확인합니다.</label>
    </fieldset>
    <div>
      <button type="button" className="peak-button" disabled={!ready || value.state === 'calculating' || (value.state === 'error' && canCheck)} onClick={submit}>스트레스 계산</button>
      {canCheck && (value.state === 'calculating' || value.state === 'error') &&
        <button type="button" className="peak-button" onClick={check}>진행 중인 계산 확인</button>}
    </div>
    {changed && <p role="status">입력 중인 가정이 마지막 계산과 다릅니다. 아래 결과는 마지막으로 확인한 가정의 결과입니다.</p>}
    <StressResult value={value} />
  </div>;
}
