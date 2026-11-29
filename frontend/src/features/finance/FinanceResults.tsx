import { z } from 'zod';
import { reviewState } from '../../state';
import type { Session } from '../../contracts';
import { BudgetBreakdown, CashFlowHelp } from './finance-disclosure';
import { useState } from 'react';
import { compactWon } from './money-format';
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
    <p className="bad">금융 지원 범위 · {safety.support} · {reasons[safety.reason] ?? safety.reason}</p>
    <p>Model Unsupported · {safety.unsupported.join(', ')}</p>
    <p>금융 의미 검증 · 실제 PF 적격 · 분배 가능성 미판정</p>
    {safety.warnings.length > 0 && <ul>{safety.warnings.map(warning =>
      <li className="bad" key={warning}>{reasons[warning] ?? warning}
        {warning === 'distribution_during_funding_shortfall' && <p>이 가정에서는 자금 부족 또는 만기 미상환 상태인데 분배금 지급이 입력돼 있습니다. 분배 입력과 자금 계획을 검토하세요. 실제 사업의 분배 가능성을 확정하는 판정은 아닙니다.</p>}
        {warning === 'distribution_during_funding_shortfall' && <p>현재 함께 발생한 모델 경고: {safety.warnings.filter(item => item !== warning).map(item => reasons[item] ?? item).join(' · ') || '상세 근거 확인 필요'}</p>}
      </li>)}</ul>}
    <p className="muted">{safety.next_action}</p>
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

/** 사업수지와 월별 자금 흐름 · 캔버스 v0.4 배치. 값은 현재 API 계산에서만 온다. */
export function Finance({ session }: { session: Session | null }) {
  const result = reviewState.currentResult(session);
  const area = quantity.safeParse(result?.quantity);
  const funding = result && fundingSummary(result.periods);
  const [allMonths, setAllMonths] = useState(false);
  const [openMonth, setOpenMonth] = useState<string | null>(null);

  if (!result || !funding) return <section aria-label="Finance 계산 결과" className="cv-stack">
    <FinanceSafetyDisclosure session={session} current={false} />
    <p className="peak-notice" role="status">{session?.view.calculation_error ? `계산 오류 · ${session.view.calculation_error.code}` : '미산정 · 현재 입력으로 재계산하세요.'}</p>
  </section>;

  const firstShortfall = result.periods.find(period => period.cash_deficit > 0)?.month ?? '계산 기간 내 없음';
  const rows = allMonths ? result.periods : result.periods.slice(0, 12);
  const flowMax = Math.max(1, ...result.periods.map(p => Math.max(p.receipts + p.debt_draw, p.payments + p.principal_repayment + p.interest_paid)));
  const base = [
    ['가정 매출', won(result.economics.revenue)], ['금융 전 비용', won(result.economics.cost_before_finance)],
    ['범위 내 사업이익', result.economics.project_profit === null ? '미산정 · 부분 범위/미지원' : won(result.economics.project_profit)],
    ['상환 전 최대 차입잔액', won(funding.peakDebt)], ['누적 지급 이자', won(funding.paidInterest)],
    ['최대 월말 부족액', won(result.maximum_cash_deficit)], ['첫 월말 자금 부족', firstShortfall],
  ];
  return <section aria-label="Finance 계산 결과" className="cv-stack-32" style={{ gap: 40 }}>
    <section aria-labelledby="finance-summary" className="cv-stack" style={{ gap: 20 }}>
      <h3 id="finance-summary" className="cv-h2">결과 요약</h3>
      <div className="cv-finance-cards">
        <section className="cv-surface cv-finance-card" aria-label="현재 가정 경제성 요약"><span className="cv-eyebrow">사업수지</span>
          <dl>{[['가정 매출 (원)', money.format(result.economics.revenue)], ['금융 전 비용 (원)', money.format(result.economics.cost_before_finance)],
            ['범위 내 사업이익 (원)', result.economics.project_profit === null ? '미산정 · 부분 범위/미지원' : money.format(result.economics.project_profit)]].map(([label, value]) =>
            <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl></section>
        <section className="cv-surface cv-finance-card" aria-label="자금 요약"><span className="cv-eyebrow">자금</span>
          <dl>{[['상환 전 최대 차입잔액 (원)', funding.peakDebt === null ? '미산정' : money.format(funding.peakDebt), funding.peakMonth ?? ''],
            ['첫 월말 자금 부족', firstShortfall, '누적 잔액이 처음 0 아래로'], ['최대 월말 부족액 (원)', money.format(result.maximum_cash_deficit), `종료 월말 현금 ${money.format(result.closing_cash)}원`]].map(([label, value, sub]) =>
            <div key={label}><dt>{label}</dt><dd className={label.startsWith('최대 월말') && result.maximum_cash_deficit > 0 ? 'cv-negative' : undefined}>{value}</dd><small>{sub}</small></div>)}</dl></section>
      </div>
      <a href="#finance-scenario" className="cv-panel cv-stress-link">
        <span><span className="cv-stress-label">스트레스 조건 · 공사비 +10% · 분양 3개월 지연</span><strong>최대 차입 미산정 · PF 한도 초과 미산정</strong></span>
        <span className="peak-button">조건 비교 보기</span>
      </a>
      <FinanceSafetyDisclosure session={session} current />
      <p className="cv-tech">공사비 외 비용 포함 · 부분 범위·미지원이면 전체 사업 손익은 미산정입니다. 차입금은 매출과 구별합니다.</p>
      <p className="cv-tech">금융비용 {money.format(result.economics.finance_cost)}원 · 종료 월말 차입잔액 {money.format(result.closing_debt)}원 · 실제 PF 적격·한도 승인·전체 사업 수익률은 미판정입니다.</p>
      {session && <BudgetBreakdown session={session} />}
      <p className="cv-tech">기간 {result.periods[0]?.month ?? '미확인'} ~ {result.periods.at(-1)?.month ?? '미확인'} · 월 단위 · source {session?.view.source.source_version} · model {result.binding.model_version}</p>
    </section>
    <CashFlowChart periods={result.periods} />
    <details className="cv-surface cv-ledger-wrap"><summary>월별 자금 흐름 요약 · 억·만 원</summary>
      <div className="cv-ledger-legend"><span><i className="in" />들어온 돈 · 수납+신규 차입</span><span><i className="out" />나간 돈 · 지급+원금 상환+이자</span></div>
      <table className="cv-ledger2"><caption>월별 자금 흐름 요약 (정확한 금액은 원 단위 원장 참조)</caption><thead><tr><th scope="col">월</th><th scope="col">들어온 돈</th><th scope="col">나간 돈</th><th scope="col">월 순흐름</th><th scope="col">월말 현금 · 차입잔액</th></tr></thead><tbody>{rows.map(period => {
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
        <div className="cv-ledger-legend" aria-hidden="true"><span><i className="in" />들어온 돈 · 수납+신규 차입</span><span><i className="out" />나간 돈 · 지급+원금 상환+이자</span></div>
        <table className="cv-ledger cv-ledger2"><caption className="peak-sr-only">월별 원장 (원)</caption>
          <thead><tr><th scope="col">월</th><th scope="col">들어온 돈과 나간 돈</th><th scope="col">월 순흐름</th><th scope="col">월말 현금 · 차입잔액</th><th scope="col"><span className="peak-sr-only">세부 항목</span></th></tr></thead>
          <tbody>{rows.flatMap((period, index) => {
            const inflow = period.receipts + period.debt_draw;
            const outflow = period.payments + period.principal_repayment + period.interest_paid;
            const net = inflow - outflow;
            const open = openMonth === period.month;
            const detailId = `ledger-detail-${index}`;
            const row = <tr key={period.month} className={`${period.month === funding.peakMonth ? 'is-peak' : ''}${period.cash_deficit > 0 ? ' is-short' : ''}`}>
              <th scope="row"><strong>{period.month}</strong><small>{index + 1}개월차{period.month === funding.peakMonth ? ' · 상환 전 최대 차입' : ''}</small></th>
              <td className="cv-ledger-flows">
                <span className="cv-flow"><i className="in" style={{ width: `${Math.max(inflow ? 2 : 0, inflow / flowMax * 100)}%` }} /><b>{compactWon(inflow)}</b></span>
                <span className="cv-flow"><i className="out" style={{ width: `${Math.max(outflow ? 2 : 0, outflow / flowMax * 100)}%` }} /><b>{compactWon(outflow)}</b></span>
              </td>
              <td className={net < 0 ? 'cv-ledger-net is-neg' : 'cv-ledger-net'}>{net > 0 ? '+' : ''}{compactWon(net)}</td>
              <td className="cv-ledger-close">{period.cash_deficit > 0
                ? <span className="cv-badge cv-b-error">부족 {compactWon(period.cash_deficit)}</span>
                : <strong>{compactWon(period.closing_cash)}</strong>}<small>차입잔액 {compactWon(period.closing_debt)}</small></td>
              <td className="cv-ledger-more"><button type="button" className="peak-button" aria-expanded={open} aria-controls={open ? detailId : undefined} onClick={() => setOpenMonth(open ? null : period.month)}><span className="peak-sr-only">{period.month} </span>{open ? '접기' : '세부'}</button></td>
            </tr>;
            return open ? [row, <tr key={period.month + ':detail'} id={detailId} className="cv-ledger-detail"><td colSpan={5}><dl>{periodFields.map(([key, label]) =>
              <div key={key}><dt>{label}</dt><dd className={key === 'cash_deficit' && period[key] > 0 ? 'cv-negative' : ''}>{money.format(period[key])}원</dd></div>)}</dl></td></tr>] : [row];
          })}</tbody>
        </table>
      </div>
      {session && <details><summary>월별 금액 읽는 방법</summary><CashFlowHelp session={session} /></details>}
      <p className="cv-tech"><a href="#scenario-comparison-heading">현재 대안의 A/B 비교로 이동</a> · 수량 / 건축연면적 가정 {area.data?.values.total_gfa_m2 ?? '미산정'} m² · {result.binding.model_version}</p>
    </section>
    <section id="finance-scenario" aria-labelledby="finance-scenario-title" className="cv-stack" style={{ gap: 16, paddingTop: 16 }}>
      <div className="cv-head" style={{ gap: 6 }}><span className="cv-eyebrow">금융 조건 비교</span><h3 id="finance-scenario-title" className="cv-evidence-title">기본 조건과 스트레스 조건 비교하기</h3>
        <p className="cv-muted" style={{ margin: 0, maxWidth: 640 }}>세대수·면적을 바꾸는 A안·B안 비교와 다릅니다<br />같은 사업지와 같은 개발안 물량에서 분양가·공사비·금리·일정만 바꿉니다</p></div>
      <div className="cv-surface" style={{ padding: 8, overflowX: 'auto' }}>
        {/* TODO(API): 스트레스 조건 계산 API가 생기면 오른쪽 두 열을 채운다. 그 전에는 숫자를 만들지 않는다. */}
        <table className="cv-table cv-decision-result"><caption className="peak-sr-only">기본 조건과 스트레스 조건 비교</caption>
          <thead><tr><th scope="col">항목</th><th scope="col">기본 조건</th><th scope="col">스트레스 조건 · 공사비 +10% · 분양 3개월 지연</th><th scope="col">차이</th></tr></thead>
          <tbody>{base.map(([label, value], index) => <tr key={label} className={index % 2 ? '' : 'is-alt'}><th scope="row">{label}</th><td>{value}</td><td className="cv-muted">미산정</td><td><span className="cv-badge cv-b-sand">계산 연결 전</span></td></tr>)}</tbody>
        </table>
      </div>
      <p className="cv-tech">스트레스 조건은 기본 조건에서 공사비 단가를 10% 올리고 분양 시작을 3개월 늦춘 조건입니다<br />스트레스 계산이 연결되기 전에는 값을 표시하지 않습니다</p>
    </section>
  </section>;
}
