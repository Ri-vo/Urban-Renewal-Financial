import { z } from 'zod';
import { reviewState } from '../../state';
import type { Session } from '../../contracts';
import { BudgetBreakdown, CashFlowHelp } from './finance-disclosure';
import { Finance165Result } from '../peak-165/Finance165';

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
  let paidInterest = 0;
  for (const row of periods) {
    const opening = row.opening_debt;
    peakDebt = peakDebt !== null && typeof opening === 'number' && Number.isSafeInteger(opening)
      ? Math.max(peakDebt, opening + row.debt_draw) : null;
    paidInterest += row.interest_paid;
  }
  return { peakDebt, paidInterest };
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

export function Finance({ session }: { session: Session | null }) {
  const result = reviewState.currentResult(session);
  const area = quantity.safeParse(result?.quantity);
  const funding = result && fundingSummary(result.periods);

  if (!result || !funding) return <section aria-label="Finance 계산 결과">
    <FinanceSafetyDisclosure session={session} current={false} />
    <p className="peak-notice" role="status">{session?.view.calculation_error ?
      '계산 오류 · ' + session.view.calculation_error.code : '미산정 · 현재 입력으로 재계산하세요'}</p>
  </section>;
  return <section aria-label="Finance 계산 결과">
    <Finance165Result
      profitability={[
        { label: '가정 매출 (원)', value: money.format(result.economics.revenue) },
        { label: '금융 전 비용 (원)', value: money.format(result.economics.cost_before_finance) },
        { label: '범위 내 사업이익 (원)', value: result.economics.project_profit === null ?
          '미산정 · 부분 범위/미지원' : money.format(result.economics.project_profit) },
      ]}
      financing={[
        { label: '최대 차입잔액 (원)', value: funding.peakDebt === null ? '미산정' : money.format(funding.peakDebt) },
        { label: '누적 지급 이자 (원)', value: money.format(funding.paidInterest) },
        { label: '최대 월말 부족액 (원)', value: money.format(result.maximum_cash_deficit) },
        { label: '첫 월말 자금 부족', value: result.periods.find(item => item.cash_deficit > 0)?.month ?? '계산 기간 내 없음' },
        { label: '종료 월말 현금 (원)', value: money.format(result.closing_cash) },
        { label: '종료 월말 차입잔액 (원)', value: money.format(result.closing_debt) },
      ]}
      periods={result.periods.map(row => ({
        month: row.month, receipts: row.receipts, payments: row.payments,
        debtDraw: row.debt_draw, interestPaid: row.interest_paid,
        closingCash: row.closing_cash, cashDeficit: row.cash_deficit,
      }))}
      safety={<FinanceSafetyDisclosure session={session} current />}
      details={<>
        {session && <BudgetBreakdown session={session} />}
        {session && <CashFlowHelp session={session} />}
        <CashFlowTable periods={result.periods} />
        <p>기간 {result.periods[0]?.month ?? '미확인'} ~ {result.periods.at(-1)?.month ?? '미확인'}
          · 수량·건축연면적 {area.data?.values.total_gfa_m2 ?? '미산정'} m²
          · Model {result.binding.model_version}</p>
      </>}
    />
  </section>;
}
