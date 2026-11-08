import { z } from 'zod';
import { reviewState } from './state';
import type { Session } from './contracts';

const reasons: Record<string, string> = {
  semantic_classification_required: '금융 항목 분류·포함범위 확인 필요',
  refundability_unresolved: '환급 여부 미확인',
  refundable_amount_unsupported: '환급성 금액 미지원',
  finance_inclusive_cost_unsupported: '금융비 포함 비용 구조 미지원',
  finance_cost_scope_unresolved: '금융비 포함범위·근거·기간·VAT 확인 필요',
  scenario_only_declared_scope: '명시한 분류·포함범위에 따른 가정 계산',
  cash_deficit: '월말 자금 부족',
  maturity_unpaid: '만기 미상환',
  distribution_during_funding_shortfall: '자금 부족·만기 미상환 상태의 분배 입력',
};

const periodFields = [
  ['receipts', '수납'], ['payments', '지급'], ['debt_draw', '차입'],
  ['principal_repayment', '상환'], ['interest_paid', '이자'],
  ['closing_cash', '월말 현금'], ['closing_debt', '월말 차입'], ['cash_deficit', '부족'],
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
      <li className="bad" key={warning}>{reasons[warning] ?? warning}</li>)}</ul>}
    <p className="muted">{safety.next_action}</p>
  </>;
}

export function Finance({ session }: { session: Session | null }) {
  const result = reviewState.currentResult(session);
  const area = quantity.safeParse(result?.quantity);

  return <>
    <FinanceSafetyDisclosure session={session} current={!!result} />
    {result ? <>
      <p>scenario_only · 명시 가정 계산 · KRW</p>
      <table>
        <caption>대안 월별 수지 (원)</caption>
        <thead><tr><th scope="col">대안 월</th>
          {periodFields.map(([key, label]) => <th scope="col" key={key}>{label}</th>)}
        </tr></thead>
        <tbody>{result.periods.map(period => <tr key={period.month}>
          <th scope="row">{period.month}</th>
          {periodFields.map(([key]) => <td key={key}>{money.format(period[key])}</td>)}
        </tr>)}</tbody>
      </table>
      <p className="muted">수량 / 건축연면적 가정 {area.data?.values.total_gfa_m2 ?? '미산정'} ㎡ · {result.binding.model_version}</p>
    </> : <p className="bad">{session?.view.calculation_error
      ? `계산 오류 · ${session.view.calculation_error.code}`
      : '미산정 · 현재 입력으로 재계산하세요.'}</p>}
  </>;
}
