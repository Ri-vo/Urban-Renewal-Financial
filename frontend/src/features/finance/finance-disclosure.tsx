import { z } from 'zod';
import type { Session } from '../../contracts';
import { reviewState } from '../../state';

const month = z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/);
const amount = z.looseObject({ value: z.int().nonnegative().nullable(), status: z.string() });
const contextSchema = z.looseObject({
  scenario: z.looseObject({ periods: z.array(month).min(1) }),
  finance: z.looseObject({
    opening_cash: amount,
  }),
});
const money = new Intl.NumberFormat('ko-KR');

export function financeContext(session: Session) {
  const context = contextSchema.safeParse(session.view.request);
  return context.success ? context.data : null;
}

function evidenceAmount(item: z.infer<typeof amount>) {
  return item.status === 'unknown' || item.value === null ? '미확인' : `${money.format(item.value)}원 (${item.status === 'assumed' ? '가정' : '입력 근거 확인 필요'})`;
}

export function FinanceAssumptionNotice({ session }: { session: Session }) {
  const context = financeContext(session);
  return <aside className="cv-finance-conditions" aria-label="계산 전 고정 가정 확인">
    <h3>사업기간 및 기초 현금 조건</h3>
    {context ? <dl>
      <div><dt>현재 계산 기간</dt><dd>{context.scenario.periods[0]} ~ {context.scenario.periods.at(-1)} · {context.scenario.periods.length}개월</dd></div>
      <div><dt>기초 현금잔액</dt><dd>{evidenceAmount(context.finance.opening_cash)}</dd></div>
    </dl> : <p>기간·기초 현금 조건을 확인할 수 없습니다. 아래 원문에서 확인하세요. 미확인을 0원으로 처리하지 않습니다.</p>}
    <p>사업기간과 수납·지급·금융비용 일정은 아래에서 따로 적용합니다. 실제 일정과 금융 약정은 별도 확인이 필요합니다.</p>
  </aside>;
}

const costNames: Record<string, string> = {
  construction: '직접공사비', 'cost.land_rights': '토지·권리 비용',
  'cost.relocation': '이주 비용', 'cost.indirect': '간접비', 'cost.tax': '세금',
  'cost.contingency': '예비비', 'cost.other': '기타 비용',
};
const costLines = z.array(z.looseObject({ id: z.string(), side: z.enum(['cost', 'revenue']), economic_total: z.int() }));

export function BudgetBreakdown({ session }: { session: Session }) {
  // Use the current Run's cost lines; a missing construction line stays missing.
  const result = reviewState.currentResult(session);
  const parsed = costLines.safeParse(result?.status === 'calculated' ? result.lines : undefined);
  const lines = parsed.success ? parsed.data.filter(line => line.side === 'cost') : [];
  const construction = lines.find(line => line.id === 'construction');
  return <details>
    <summary>금융비용 제외 사업비의 구성 확인 · 공사비와 구분</summary>
    <p>금융비용 제외 사업비는 공사비만을 뜻하지 않습니다. 아래는 현재 계산에 포함된 모델 비용이며 실사업 전체 비용의 완전성을 보증하지 않습니다.</p>
    {lines.length ? <table>
      <caption>현재 계산의 금융비용 제외 사업비 구성 (원)</caption>
      <thead><tr><th scope="col">비용 항목</th><th scope="col">금액 (원)</th></tr></thead>
      <tbody>{lines.map(line => <tr key={line.id}><th scope="row">{costNames[line.id] ?? '추가 모델 비용'}</th><td>{money.format(line.economic_total)}</td></tr>)}</tbody>
    </table> : <p>현재 비용별 금액은 제공되지 않았습니다. 임의로 분해하거나 0원으로 채우지 않습니다.</p>}
    {result && construction && <p>가정 매출 − 직접공사비: {money.format(result.economics.revenue - construction.economic_total)}원.
      사업이익을 확인하려면 나머지 모델 비용과 금융비용도 함께 보세요.</p>}
  </details>;
}

export function CashFlowHelp({ session: _session }: { session: Session }) {
  return <section aria-label="월별 금액 읽는 방법">
    <h3>월별 금액 읽는 방법</h3>
    <p><strong>월말 부족액</strong>은 그달 말 보유 현금과 누적 흐름 기준으로 자금이 모자란 금액입니다.</p>
    <p>매출과 비용의 차이가 곧 월말 부족액은 아닙니다. 수납·지급 시점과 기초 현금·금융비용 입력도 영향을 줍니다.</p>
    <p>이 모형은 입력한 수납·지급 및 명시된 금융비용 기준의 월말 잔액을 계산하며 실제 자금 조달 가능성을 보증하지 않습니다.</p>
  </section>;
}
