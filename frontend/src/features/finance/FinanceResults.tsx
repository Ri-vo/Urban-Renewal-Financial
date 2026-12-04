import { plainText } from '../screening/evidence-copy';
import { StressControls } from '../fixed-stress/FixedStress';
import type { StressState } from '../fixed-stress/useFixedStress';
import type { StressTerms } from '../fixed-stress/contract';
import { z } from 'zod';
import { reviewState } from '../../state';
import type { Session } from '../../contracts';
import { BudgetBreakdown, CashFlowHelp } from './finance-disclosure';
import { useState } from 'react';
import { compactWon, displayWon, exactWon, groupedDecimal } from './money-format';
import { CashFlowChart } from './CashFlowChart';

const reasons: Record<string, string> = {
  semantic_classification_required: '금융 항목 분류·포함범위 확인 필요',
  refundability_unresolved: '환급 여부 미확인',
  refundable_amount_unsupported: '환급성 금액 미지원',
  finance_inclusive_cost_unsupported: '금융비 포함 비용 구조 미지원',
  finance_cost_scope_unresolved: '금융비 포함범위·근거·기간·VAT 확인 필요',
  scenario_only_declared_scope: '명시한 분류·포함범위에 따른 가정 계산',
  cash_deficit: '월말 자금 부족',
  maturity_unpaid: '만기 미상환',
  distribution_during_funding_shortfall: '자금 부족 또는 만기 미상환 중 분배금 지급 입력',
};

const periodFields = [
  ['receipts', '수납'], ['payments', '지급'], ['debt_draw', '신규 차입'],
  ['principal_repayment', '원금 상환액'], ['interest_paid', '이자'],
  ['closing_cash', '월말 현금'], ['closing_debt', '월말 차입잔액'], ['cash_deficit', '월말 부족액'],
] as const;

const quantity = z.object({ values: z.object({ total_gfa_m2: z.union([z.number(), z.string()]).nullable() }) });
const money = new Intl.NumberFormat('ko-KR');

export function FinanceSafetyDisclosure({ session, current }: { session: Session | null; current: boolean }) {
  const safety = reviewState.financeSupport(session);
  if (!safety || (safety.support === 'limited' && !current)) return null;
  return <>
    <p className="bad">금융 지원 범위 · {safety.support === 'limited' ? '일부 항목을 가정으로 계산' : '현재 조건으로 계산할 수 없음'} · {reasons[safety.reason] ?? '입력과 자료를 확인하세요'}</p>
    {safety.unsupported.length > 0 && <p>계산에서 제외한 항목 · {safety.unsupported.map(item => ({
      refundable_liability_schedule: '환급금 지급 일정',
      finance_inclusive_cost_reconciliation: '금융비가 포함된 사업비 정산',
      distribution_eligibility: '배분 가능 여부',
      tranches_waterfall_covenants: '대출 구간별 상환 순서와 약정 조건',
    } as Record<string, string>)[item] ?? '기타 미지원 금융 항목').join(' · ')}</p>}
    <p>금융 의미 검증 · 실제 PF 적격 · 분배 가능성 미판정</p>
    {safety.warnings.length > 0 && <ul>{safety.warnings.map(warning =>
      <li className="bad" key={warning}>{reasons[warning] ?? warning}
        {warning === 'distribution_during_funding_shortfall' && <p>이 가정에서는 자금 부족 또는 만기 미상환 상태인데 분배금 지급이 입력돼 있습니다. 분배 입력과 자금 계획을 검토하세요. 실제 사업의 분배 가능성을 확정하는 판정은 아닙니다.</p>}
        {warning === 'distribution_during_funding_shortfall' && <p>현재 함께 발생한 모델 경고: {safety.warnings.filter(item => item !== warning).map(item => reasons[item] ?? item).join(' · ') || '상세 근거 확인 필요'}</p>}
      </li>)}</ul>}
    <p className="muted">{plainText(safety.next_action, '입력한 조건과 계산 범위를 확인하세요')}</p>
  </>;
}

type CashFlowPeriods = NonNullable<ReturnType<typeof reviewState.currentResult>>['periods'];

export function fundingSummary(periods: CashFlowPeriods) {
  let peakDebt: number | null = 0;
  let peakMonth: string | null = null;
  let paidInterest = 0;
  for (const row of periods) {
    const opening = row.opening_debt;
    const beforeRepayment = typeof opening === 'number' ? opening + row.debt_draw : NaN;
    if (peakDebt === null || !Number.isSafeInteger(beforeRepayment)) {
      peakDebt = null;
      peakMonth = null;
    } else if (peakMonth === null || beforeRepayment > peakDebt) {
      peakDebt = beforeRepayment;
      peakMonth = row.month;
    }
    paidInterest += row.interest_paid;
  }
  return { peakDebt, peakMonth, paidInterest };
}

export function CashFlowTable({ periods }: { periods: CashFlowPeriods }) {
  return <div className="evidence-table"><table>
    <caption>대안 월별 수지 (원)</caption>
    <thead><tr><th scope="col">대안 월</th>
      {periodFields.map(([key, label]) => <th scope="col" key={key}>{label} (원)</th>)}
    </tr></thead>
    <tbody>{periods.map(period => <tr key={period.month}>
      <th scope="row">{period.month}</th>
      {periodFields.map(([key]) => <td key={key}>{money.format(period[key])}</td>)}
    </tr>)}</tbody>
  </table></div>;
}

const won = (value: number | null | undefined) => value == null ? '미산정' : `${money.format(value)}원`;

const calculationRemedies: Record<string, string> = {
  general_sale_payment_schedule_incomplete: '일반분양 시작 월, 납부 월과 비율 합계 10,000 bps를 입력하세요.',
  opening_debt_exceeds_limit: '시작 차입잔액이 대출 한도를 초과합니다.',
  draw_outside_loan_window: '차입 월이 차입 가능 시작 월과 만기 사이에 있어야 합니다.',
  loan_limit_exceeded: '차입 일정이 대출 한도를 초과합니다.',
  repayment_exceeds_debt: '상환액이 해당 월의 차입 원금 잔액을 초과합니다.',
  invalid_loan_window_or_revolving: '차입 가능 시작 월과 만기, 한도 조건을 확인하세요.',
  unsupported_interest_mode: '이 금융 가정의 이자 계산 방식을 지원하지 않습니다.',
};
const draftLineSchema = z.array(z.looseObject({ id: z.string(), economic_total: z.int().nullable() }));

/** 사업수지와 월별 자금 흐름 · 캔버스 v0.4 배치. 값은 현재 API 계산에서만 온다. */
export const scopedMetricLabels: Record<string, string> = {
  revenue: '수익 항목 합계', cost_before_finance: '금융 전 비용 합계',
  scoped_margin_before_finance: '가정 범위 금융 전 차액', finance_cost: '대출 이자·수수료',
  closing_debt: '종료 차입잔액', peak_debt_before_repayment: '상환 전 최대 차입잔액', duration: '입력 기간',
};

export function ScopedFinanceResults({ session }: { session: Session | null }) {
  const result = reviewState.currentScopedResult(session);
  if (!result) return null;
  const metrics = Object.entries(result.scoped_metrics ?? {}).filter(([key]) => scopedMetricLabels[key]);
  const lines = (result.lines ?? []).filter(line => line.economic_total !== null || line.cash_total !== null);
  if (!metrics.length && !lines.length && !result.priced_sale_rows?.length) return null;
  return <section aria-label="산출 가능한 범위">
    <h3>산출 가능한 범위</h3>
    {result.financing_constraints?.state === 'violated' && <p role="alert">금융 조건 위반 · {result.financing_constraints.violations.join(', ')} · 조건을 수정하세요.</p>}
    <dl>{metrics.map(([key, value]) => <div key={key}><dt>{scopedMetricLabels[key]}</dt>
      <dd>{typeof value === 'number' && key === 'duration' ? `${value}개월` : typeof value === 'number' ? exactWon(value) : '미산정'}</dd></div>)}</dl>
    {!!result.priced_sale_rows?.length && <details><summary>가격과 세대수가 확인된 분양 행</summary>
      <ul>{result.priced_sale_rows.map(row => <li key={row.row_id}>
        {row.type_id} · {row.units}세대 × {exactWon(row.price_krw)} = {exactWon(row.amount_krw)}
      </li>)}</ul>
    </details>}
    {!!lines.length && <table><thead><tr><th>항목</th><th>경제 금액</th><th>현금 금액</th></tr></thead>
      <tbody>{lines.map(line => <tr key={line.id}><th scope="row">{line.id}</th>
        <td>{exactWon(line.economic_total)}</td><td>{exactWon(line.cash_total)}</td></tr>)}</tbody></table>}
  </section>;
}

export function Finance({ session, stress = { state: 'idle', reply: null }, onStress = () => {}, onStressCheck = () => {}, stressCanCheck = false, stressEnabled = false, baselineRunId = null, mode = 'all', onStressView, onComparisonView }: {
  mode?: 'all' | 'summary' | 'cashflow' | 'stress' | 'hidden'; onStressView?: () => void; onComparisonView?: () => void;
  session: Session | null; stress?: StressState; onStress?: (terms: StressTerms) => void;
  onStressCheck?: () => void; stressCanCheck?: boolean; stressEnabled?: boolean; baselineRunId?: string | null;
}) {
  const result = reviewState.currentResult(session);
  const area = quantity.safeParse(result?.quantity);
  const funding = result && fundingSummary(result.periods);
  const [allMonths, setAllMonths] = useState(false);
  const [openMonth, setOpenMonth] = useState<string | null>(null);
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);
  const currentDraft = session?.view.calculation_state === 'current' ? session.view.result : null;
  const draftLines = currentDraft?.status === 'blocked_missing_inputs' &&
    currentDraft.reason === 'general_sale_payment_schedule_incomplete'
    ? draftLineSchema.safeParse(currentDraft.lines).data : undefined;

  if (mode === 'hidden') return null;
  if (!result || !funding) return <section aria-label="Finance 계산 결과" className="cv-stack">
    <ScopedFinanceResults session={session} />
    <FinanceSafetyDisclosure session={session} current={false} />
    <p className="peak-notice" role="status">{session?.view.calculation_error
      ? '현재 조건으로 결과를 계산하지 못했습니다. 금융 가정과 일정을 확인한 뒤 재계산하세요.'
      : calculationRemedies[session?.view.finance_safety?.reason ?? ''] ?? '미산정 · 현재 입력으로 재계산하세요.'}</p>
    {draftLines && <dl aria-label="일정 완료 전 물량·단가 가정 산출액">
      {([['general_sale', '일반분양 예정 매출'], ['construction', '직접공사비']] as const).map(([key, label]) =>
        <div key={key}><dt>{label} · 가정</dt><dd>{won(draftLines.find(line => line.id === key)?.economic_total)}</dd></div>)}
    </dl>}
  </section>;

  const firstShortfall = result.periods.find(period => period.cash_deficit > 0)?.month ?? '계산 기간 내 없음';
  const rows = allMonths ? result.periods : result.periods.slice(0, 12);
  const flowMax = Math.max(1, ...result.periods.map(p => Math.max(p.receipts + p.debt_draw, p.payments + p.principal_repayment + p.interest_paid)));
  return <section aria-label="Finance 계산 결과" className="cv-stack-32" style={{ gap: 40 }}>
    <section hidden={mode !== "all" && mode !== "summary"} aria-labelledby="finance-summary" className="cv-stack" style={{ gap: 20 }}>
      <h3 id="finance-summary" tabIndex={-1} className="cv-h2">결과 요약</h3>
      <div className="cv-finance-cards">
        <section className="cv-surface cv-finance-card" aria-label="현재 가정 경제성 요약"><span className="cv-eyebrow">사업수지</span>
          <dl>{([['가정 매출', result.economics.revenue], ['금융 전 비용', result.economics.cost_before_finance],
            ['범위 내 사업이익', result.economics.project_profit]] as const).map(([label, value]) =>
            <div key={label}><dt>{label}</dt><dd title={exactWon(value)}>{value === null ? '미산정 · 부분 범위/미지원' : displayWon(value)}</dd></div>)}</dl></section>
        <section className="cv-surface cv-finance-card" aria-label="자금 요약"><span className="cv-eyebrow">자금</span>
          <dl>{([['상환 전 최대 차입잔액', funding.peakDebt, funding.peakMonth ?? ''], ['최대 월말 부족액', result.maximum_cash_deficit, `종료 월말 현금 ${exactWon(result.closing_cash)}`]] as const).map(([label, value, sub]) =>
            <div key={label}><dt>{label}</dt><dd title={exactWon(value)} className={label.startsWith('최대 월말') && result.maximum_cash_deficit > 0 ? 'cv-negative' : undefined}>{displayWon(value)}</dd><small>{sub}</small></div>)}<div><dt>첫 월말 자금 부족</dt><dd>{firstShortfall}</dd><small>누적 잔액이 처음 0 아래로</small></div></dl></section>
      </div>
      <a onClick={onStressView ? event => { event.preventDefault(); onStressView(); } : undefined} href="#finance-scenario" className="cv-panel cv-stress-link">
        <span><span className="cv-stress-label">스트레스 조건 · 직접 공사비 +10% · {stress.state === 'calculated' && stress.reply.result.state === 'calculated' ? stress.reply.result.terms.streams.map(stream => stream === 'general_sale' ? '일반분양' : '상가').join('·') : '선택한 판매'} 수납 3개월 지연</span><strong>{stress.state === 'calculated' && stress.reply.result.state === 'calculated' ? '최대 월말 부족액 ' + displayWon(stress.reply.result.stress.maximum_cash_deficit) + ' · 상환 전 최대 차입 ' + displayWon(stress.reply.result.stress.peak_debt_before_repayment) : '스트레스 미산정 · PF 한도 초과 미산정'}</strong></span>
        <span className="peak-button">조건 비교 보기</span>
      </a>
      <details><summary>요약 금액 원 단위 확인</summary><dl>{([['가정 매출', result.economics.revenue], ['금융 전 비용', result.economics.cost_before_finance], ['범위 내 사업이익', result.economics.project_profit], ['상환 전 최대 차입잔액', funding.peakDebt], ['최대 월말 부족액', result.maximum_cash_deficit]] as const).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{exactWon(value)}</dd></div>)}</dl></details>
      <FinanceSafetyDisclosure session={session} current />
      <p className="cv-tech">공사비 외 비용 포함 · 부분 범위·미지원이면 전체 사업 손익은 미산정입니다. 차입금은 매출과 구별합니다.</p>
      <p className="cv-tech">금융비용 {money.format(result.economics.finance_cost)}원 · 종료 월말 차입잔액 {money.format(result.closing_debt)}원 · 실제 PF 적격·한도 승인·전체 사업 수익률은 미판정입니다.</p>
      <p className="cv-tech">기간 {result.periods[0]?.month ?? '미확인'} ~ {result.periods.at(-1)?.month ?? '미확인'} · 월 단위</p>
    </section>
    {(mode === 'summary' || mode === 'all') && session && <BudgetBreakdown session={session} />}
    <div hidden={mode !== 'cashflow' && mode !== 'all'} className="pf-cashflow">
    <CashFlowChart periods={result.periods} selectedMonth={selectedMonth} onSelect={month => { setSelectedMonth(month); if (result.periods.findIndex(period => period.month === month) >= 12) setAllMonths(true); }} />
    <details className="cv-surface cv-ledger-wrap"><summary>월별 자금 흐름 요약 · 억·만 원</summary>
      <div className="cv-ledger-legend"><span><i className="in" />자금 유입 · 수납+신규 차입</span><span><i className="out" />자금 유출 · 지급+원금 상환+이자</span></div>
      <table className="cv-ledger2"><caption>월별 자금 흐름 요약 (정확한 금액은 원 단위 원장 참조)</caption><thead><tr><th scope="col">월</th><th scope="col">들어온 돈</th><th scope="col">나간 돈</th><th scope="col">월 순현금흐름</th><th scope="col">월말 현금 · 차입잔액</th></tr></thead><tbody>{rows.map(period => {
        const inflow = period.receipts + period.debt_draw;
        const outflow = period.payments + period.principal_repayment + period.interest_paid;
        const net = inflow - outflow;
        return <tr key={period.month} className={period.month === funding.peakMonth ? 'is-peak' : period.cash_deficit > 0 ? 'is-short' : ''}><th scope="row">{period.month}{period.month === funding.peakMonth && <small>상환 전 최대 차입 월</small>}</th><td title={won(inflow)}>{compactWon(inflow)}</td><td title={won(outflow)}>{compactWon(outflow)}</td><td title={won(net)} className={net < 0 ? 'cv-ledger-net is-neg' : 'cv-ledger-net'}>{compactWon(net)}</td><td>{period.cash_deficit > 0 ? <span className="cv-negative">부족 {compactWon(period.cash_deficit)}</span> : compactWon(period.closing_cash)}<small>차입잔액 {compactWon(period.closing_debt)}</small></td></tr>;
      })}</tbody></table>
    </details>
    <section className="cv-stack peak-finance-ledger" aria-labelledby="finance-ledger">
      <div className="cv-head-row" style={{ alignItems: 'flex-end' }}><div className="cv-head" style={{ gap: 4 }}><h3 id="finance-ledger" className="cv-h2">월별 원장</h3><span className="cv-sub">대안 월별 수지 · 금액은 억·만 원으로 줄여 표시하고, 세부에서 원 단위로 확인합니다</span></div>
        {result.periods.length > 12 && <button className="peak-button" onClick={() => setAllMonths(!allMonths)}>{allMonths ? '처음 12개월만 보기' : `전체 ${result.periods.length}개월 보기`}</button>}</div>
      <div className="cv-surface cv-ledger-wrap">
        <div className="cv-ledger-legend" aria-hidden="true"><span><i className="in" />자금 유입 · 수납+신규 차입</span><span><i className="out" />자금 유출 · 지급+원금 상환+이자</span></div>
        <table className="cv-ledger cv-ledger2"><caption className="peak-sr-only">월별 원장 (원)</caption>
          <thead><tr><th scope="col">월</th><th scope="col">자금 유입 · 유출</th><th scope="col">월 순현금흐름</th><th scope="col">월말 현금 · 차입잔액</th><th scope="col"><span className="peak-sr-only">세부 항목</span></th></tr></thead>
          <tbody>{rows.flatMap((period, index) => {
            const inflow = period.receipts + period.debt_draw;
            const outflow = period.payments + period.principal_repayment + period.interest_paid;
            const net = inflow - outflow;
            const open = openMonth === period.month;
            const detailId = `ledger-detail-${index}`;
            const row = <tr key={period.month} className={`${period.month === selectedMonth ? "pf-selected " : ""}${period.month === funding.peakMonth ? 'is-peak' : ''}${period.cash_deficit > 0 ? ' is-short' : ''}`}>
              <th scope="row"><strong>{period.month}</strong><small>{index + 1}개월차{period.month === funding.peakMonth ? ' · 상환 전 최대 차입' : ''}</small></th>
              <td className="cv-ledger-flows">
                <span className="cv-flow"><i className="in" style={{ width: `${Math.max(inflow ? 2 : 0, inflow / flowMax * 100)}%` }} /><b>{compactWon(inflow)}</b></span>
                <span className="cv-flow"><i className="out" style={{ width: `${Math.max(outflow ? 2 : 0, outflow / flowMax * 100)}%` }} /><b>{compactWon(outflow)}</b></span>
              </td>
              <td className={net < 0 ? 'cv-ledger-net is-neg' : 'cv-ledger-net'}>{net > 0 ? '+' : ''}{compactWon(net)}</td>
              <td className="cv-ledger-close">{period.cash_deficit > 0
                ? <span className="cv-badge cv-b-error">부족 {compactWon(period.cash_deficit)}</span>
                : <strong>{compactWon(period.closing_cash)}</strong>}<small>차입잔액 {compactWon(period.closing_debt)}</small></td>
              <td className="cv-ledger-more"><button type="button" className="peak-button" aria-expanded={open} aria-controls={open ? detailId : undefined} onClick={() => { setSelectedMonth(period.month); setOpenMonth(open ? null : period.month); }}><span className="peak-sr-only">{period.month} </span>{open ? '접기' : '세부'}</button></td>
            </tr>;
            return open ? [row, <tr key={period.month + ':detail'} id={detailId} className="cv-ledger-detail"><td colSpan={5}><dl>{periodFields.map(([key, label]) =>
              <div key={key}><dt>{label}</dt><dd className={key === 'cash_deficit' && period[key] > 0 ? 'cv-negative' : ''}>{money.format(period[key])}원</dd></div>)}</dl></td></tr>] : [row];
          })}</tbody>
        </table>
      </div>
      {session && <details><summary>월별 금액 읽는 방법</summary><CashFlowHelp session={session} /></details>}
      <p className="cv-tech"><a href="#scenario-comparison-heading" onClick={onComparisonView ? event => { event.preventDefault(); onComparisonView(); } : undefined}>기준안과 수정안 비교 보기</a> · 수량 / 건축연면적 가정 {groupedDecimal(area.data?.values.total_gfa_m2)} m²</p>
    </section>
    </div>
    <section hidden={mode !== "stress" && mode !== "all"} id="finance-scenario" aria-labelledby="finance-scenario-title" className="cv-stack" style={{ gap: 16, paddingTop: 16 }}>
      <div className="cv-head" style={{ gap: 6 }}><span className="cv-eyebrow">금융 조건 비교</span><h3 id="finance-scenario-title" className="cv-evidence-title">기본 조건과 스트레스 조건 비교하기</h3>
        <p className="cv-muted" style={{ margin: 0, maxWidth: 640 }}>세대수·면적을 바꾸는 기준안과 수정안 비교와 다릅니다<br />같은 사업지와 같은 개발안 물량에서 분양가·공사비·금리·일정만 바꿉니다</p></div>
      <StressControls key={session ? JSON.stringify([session.session_id, session.event_version, session.view.revision, session.view.request_sequence, session.view.snapshot_id, session.view.mapping, session.view.result?.binding]) : 'none'} session={session} value={stress} execute={onStress} check={onStressCheck}
        canCheck={stressCanCheck} enabled={stressEnabled} baselineRunId={baselineRunId} />
    </section>
  </section>;
}
