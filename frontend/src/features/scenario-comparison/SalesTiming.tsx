import { GroupedNumberInput, rawNumber } from '../finance/GroupedNumberInput';
import { useId, useState } from 'react';
import type { ReactNode } from 'react';
import { timingInputsSchema } from './sales-timing-contract';
import type { TimingInputs, TimingReply } from './sales-timing-contract';

const start = '2025-05';
const end = '2028-08';
const sides = ['baseline', 'alternative'] as const;
const sideLabel = { baseline: '기준안', alternative: '수정안' };
const won = new Intl.NumberFormat('ko-KR');
const metrics = [
  ['maximum_cash_deficit', '최대 월말 부족액'],
  ['peak_debt_before_repayment', '상환 전 최대 차입잔액'],
  ['debt_draw', '총 차입 실행액'],
  ['interest_paid', '총 지급 이자'],
] as const;

const timingErrors: Record<string, string> = {
  sales_timing_supply_exceeded: '월별 계약 세대수의 합계가 공급 576세대를 초과합니다.',
  sales_timing_catch_up_required: '납기 이후 계약분의 납부 가정을 해당 안에서 선택하세요.',
  sales_timing_invalid_loan: '차입 월과 상환 월을 확인하세요. 상환 월은 차입 월과 같거나 이후여야 합니다.',
  sales_timing_invalid_costs: '공사비 또는 전체 공사비가 허용 범위를 벗어났습니다.',
  sales_timing_invalid_opening_cash: '기초 현금을 확인하세요.',
  sales_timing_month_out_of_range: '비교 기간 안의 월을 입력하세요.',
  sales_timing_session_changed: '검토 조건이 변경되었습니다. 현재 사업지에서 다시 비교하세요.',
};

function schedule(text: string, label: string) {
  const amounts: Record<string, number> = {};
  for (const line of text.split(/\r?\n/).filter(row => row.trim())) {
    const cells = line.split(',').map(cell => cell.trim());
    const [month, amount] = cells;
    if (cells.length !== 2 || !/^\d{4}-(0[1-9]|1[0-2])$/.test(month) ||
        month < start || month > end || !/^\d+$/.test(amount) ||
        !Number.isSafeInteger(Number(amount)) || Object.hasOwn(amounts, month)) {
      throw new Error(label + '에 중복 없는 월과 정수를 한 줄에 하나씩 입력하세요.');
    }
    amounts[month] = Number(amount);
  }
  return amounts;
}

function MonthInput({ name, label, error }: { name: string; label: string; error?: string }) {
  const id = useId();
  const errorId = id + '-error';
  return <div>
    <label htmlFor={id}>{label}</label>
    <input id={id} name={name} type="month" min={start} max={end} required
      aria-invalid={error ? true : undefined} aria-describedby={error ? errorId : undefined} />
    {error && <p id={errorId} className="bad" role="alert">{error}</p>}
  </div>;
}

function ScenarioFields({ side, balanceError }: { side: typeof sides[number]; balanceError?: string }) {
  const [defer, setDefer] = useState(false);
  return <fieldset>
    <legend>{sideLabel[side]}</legend>
    <div className="fields">
      <label>월별 신규 계약 (월,세대)
        <textarea name={side + '-contracts'} rows={3} required aria-describedby="timing-contract-help" />
      </label>
      <MonthInput name={side + '-balance'} label="정상 입주 기준 잔금 납부 월" error={balanceError} />
      <label>계약금 2차 납부 월
        <select name={side + '-deposit'} defaultValue="" required>
          <option value="">선택</option><option value="0">계약한 달</option><option value="1">다음 달</option>
        </select>
      </label>
      <label>납기 이후 계약분의 납부 가정
        <select name={side + '-catch'} defaultValue="">
          <option value="">미지정</option><option value="contract_month">이미 도래한 금액은 계약한 달에 납부</option>
        </select>
      </label>
    </div>
    <label><input type="checkbox" name={side + '-defer'} checked={defer}
      onChange={event => setDefer(event.target.checked)} /> 중도금 일부 수납 이연</label>
    {defer && <div className="fields">
      <label>중도금 회차
        <select name={side + '-installment'} defaultValue="" required>
          <option value="">선택</option>
          {[1, 2, 3, 4, 5, 6].map(number => <option key={number} value={number}>{number}회차</option>)}
        </select>
      </label>
      <label>이연 비중 (%)<GroupedNumberInput name={side + '-share'} min={0} max={100} decimals={2} required /></label>
      <label>이연 개월<GroupedNumberInput name={side + '-months'} min={0} max={120} decimals={0} required /></label>
    </div>}
  </fieldset>;
}

export function SalesTiming({ busy, reply, serverError, onDirty, onRun }: {
  busy: boolean;
  reply: TimingReply | null;
  serverError: string;
  onDirty: () => void;
  onRun: (inputs: TimingInputs) => void;
}) {
  const [loan, setLoan] = useState(false);
  const [error, setError] = useState('');
  const balanceSide = sides.find(side => serverError === 'sales_timing_balance_before_normal_payments_' + side);
  const formError = error || (serverError && !balanceSide
    ? timingErrors[serverError] ?? '계약·수납 시차 비교에 실패했습니다. 입력을 확인하고 다시 계산하세요.'
    : '');
  return <details>
    <summary>고척4 모집공고 기준 · 계약 속도와 수납 시차 비교</summary>
    <p>고척4 최초 공고 576세대 · 비교 기간 {start} ~ {end} · 시나리오 가정</p>
    <form onChange={() => { setError(''); onDirty(); }} onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const value = (key: string) => String(form.get(key) ?? '');
      try {
        const scenarios = sides.map(side => {
          const contracts = schedule(value(side + '-contracts'), sideLabel[side] + ' 계약 월별 입력');
          if (!Object.keys(contracts).length) throw new Error(sideLabel[side] + '의 계약 세대수를 입력하세요.');
          if (Object.values(contracts).reduce((sum, count) => sum + count, 0) > 576) {
            throw new Error(sideLabel[side] + '의 계약 세대수 합계가 576세대를 초과합니다.');
          }
          const delay = form.has(side + '-defer') ? {
            installment: Number(rawNumber(value(side + '-installment'))),
            share_bps: Math.round(Number(rawNumber(value(side + '-share'))) * 100),
            months: Number(rawNumber(value(side + '-months'))),
          } : null;
          return {
            contracts, catch_up: value(side + '-catch') || null,
            deposit_second_month_offset: Number(rawNumber(value(side + '-deposit'))),
            balance_month: value(side + '-balance'), delay,
          };
        });
        const parsed = timingInputsSchema.safeParse({
          funding: {
            opening_cash: Number(rawNumber(value('opening'))),
            construction_payments: schedule(value('costs'), '월별 공사비'),
            annual_rate_bps: loan ? Number(rawNumber(value('rate'))) : 0,
            loan: loan ? { amount: Number(rawNumber(value('loan'))), draw_month: value('draw'), repay_month: value('repay') } : null,
          },
          baseline: scenarios[0], alternative: scenarios[1],
        });
        if (!parsed.success) throw new Error('입력 값과 단위를 확인하세요.');
        setError('');
        onRun(parsed.data);
      } catch (failure) {
        setError(failure instanceof Error ? failure.message : '입력을 확인하세요.');
      }
    }}>
      <fieldset disabled={busy}>
        <legend>두 안에 공통으로 적용하는 자금 조건</legend>
        <div className="fields">
          <label>기초 현금 (원)<GroupedNumberInput name="opening" min={0} max={100000000000000} decimals={0} required /></label>
          <label>월별 공사비 지급액 (월,원)
            <textarea name="costs" rows={3} aria-describedby="timing-funding-help" />
          </label>
        </div>
        <p id="timing-funding-help">한 줄에 한 달씩 입력합니다. 생략한 달의 공사비, 기초 차입잔액, 기타 수입·비용은 0원으로 계산합니다.</p>
        <label><input type="checkbox" checked={loan} onChange={event => setLoan(event.target.checked)} /> 공통 차입 약정 가정</label>
        {loan && <div className="fields">
          <label>차입금 (원)<GroupedNumberInput name="loan" min={1} max={100000000000000} decimals={0} required /></label>
          <MonthInput name="draw" label="차입 실행 월" /><MonthInput name="repay" label="전액 상환 월" />
          <label>연 금리 (bps)<GroupedNumberInput name="rate" min={0} max={10000} decimals={0} required /></label>
        </div>}
        <p id="timing-contract-help">월별 신규 계약을 한 줄에 한 달씩 입력합니다. 예시 2025-05,120. 미입력 월은 0세대이며 공고 전체 주택형·층 가격 구성을 비례 적용합니다.</p>
        {sides.map(side => <ScenarioFields key={side} side={side} balanceError={balanceSide === side
          ? '잔금 납부 월은 2차 계약금과 마지막 중도금의 정상 납부 월보다 빠를 수 없습니다.'
          : undefined} />)}
        <button type="submit">계약·수납 시차 비교 계산</button>
        {formError && <p className="bad" role="alert">{formError}</p>}
      </fieldset>
    </form>
    {reply && <SalesTimingResults reply={reply} />}
  </details>;
}

function ScenarioTable({ caption, rows }: {
  caption: string;
  rows: { label: string; a: ReactNode; b: ReactNode; delta?: ReactNode }[];
}) {
  const delta = rows.some(row => row.delta !== undefined);
  return <table><caption>{caption}</caption>
    <thead><tr><th scope="col">항목</th><th scope="col">기준안</th><th scope="col">수정안</th>
      {delta && <th scope="col">차이 (수정안 − 기준안)</th>}</tr></thead>
    <tbody>{rows.map(row => <tr key={row.label}><th scope="row">{row.label}</th>
      <td>{row.a}</td><td>{row.b}</td>{delta && <td>{row.delta ?? '—'}</td>}</tr>)}</tbody>
  </table>;
}

export function SalesTimingResults({ reply }: { reply: TimingReply }) {
  const a = reply.scenarios.baseline;
  const b = reply.scenarios.alternative;
  const ordinal = (month: string) => Number(month.slice(0, 4)) * 12 + Number(month.slice(5));
  const shift = a.first_shortfall_month && b.first_shortfall_month
    ? ordinal(b.first_shortfall_month) - ordinal(a.first_shortfall_month) : null;
  return <section aria-label="계약·수납 시차 비교 결과">
    <h3>월말 자금 부족은 언제 시작되나요?</h3>
    <p>가정에 따른 계산 · 차입·상환은 공통 입력 일정으로 고정됩니다.</p>
    <ScenarioTable caption="자금 부족과 조달 비교" rows={[
      { label: '첫 월말 자금 부족', a: a.first_shortfall_month ?? '부족 없음', b: b.first_shortfall_month ?? '부족 없음',
        delta: shift === null ? '—' : shift === 0 ? '같은 달' : Math.abs(shift) + '개월 ' + (shift < 0 ? '앞당김' : '늦어짐') },
      ...metrics.map(([key, label]) => ({
        label: label + ' (원)', a: won.format(reply.metrics[key].baseline), b: won.format(reply.metrics[key].alternative),
        delta: won.format(reply.metrics[key].delta),
      })),
    ]} />
    <details><summary>월별 수납·비용·부족액 (원)</summary>
      <table><caption>월별 현금흐름</caption>
        <thead><tr>{['월', 'A 수납', 'B 수납', '공통 공사비', 'A 부족액', 'B 부족액', '부족액 차이'].map(label =>
          <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{a.periods.map((row, index) => {
          const other = b.periods[index];
          return <tr key={row.month}><th scope="row">{row.month}</th>{[
            row.receipts, other.receipts, row.payments, row.cash_deficit, other.cash_deficit, other.cash_deficit - row.cash_deficit,
          ].map((amount, column) => <td key={column}>{won.format(amount)}</td>)}</tr>;
        })}</tbody>
      </table>
    </details>
    <SalesTimingAssumptions reply={reply} />
  </section>;
}

export function SalesTimingAssumptions({ reply }: { reply: TimingReply }) {
  const source = reply.source;
  const { funding } = reply.inputs;
  const rows = [
    ['계약 일정', (key: typeof sides[number]) => Object.entries(reply.inputs[key].contracts).sort()
      .map(([month, count]) => month + ' ' + count + '세대').join(', ')],
    ['계약 / 잔여 세대', (key: typeof sides[number]) =>
      reply.scenarios[key].contracted_units + ' / ' + reply.scenarios[key].remaining_units],
    ['계약금 2차', (key: typeof sides[number]) => reply.inputs[key].deposit_second_month_offset ? '다음 달' : '계약한 달'],
    ['정상 입주 잔금 월', (key: typeof sides[number]) => reply.inputs[key].balance_month],
    ['납기 이후 계약분', (key: typeof sides[number]) => reply.inputs[key].catch_up ? '기 도래분 계약 월 납부' : '별도 가정 미지정'],
    ['수납 이연', (key: typeof sides[number]) => {
      const delay = reply.inputs[key].delay;
      return delay ? delay.installment + '회차 · ' + delay.share_bps / 100 + '% · ' + delay.months + '개월' : '없음';
    }],
    ['계약 원금 (원)', (key: typeof sides[number]) => won.format(reply.scenarios[key].contracted_krw)],
    ['기간 내 수납 (원)', (key: typeof sides[number]) => won.format(reply.scenarios[key].in_horizon_krw)],
    ['기간 이후 납부 예정 원금 (원)', (key: typeof sides[number]) => won.format(reply.scenarios[key].deferred_krw)],
    ['이연으로 기간을 넘긴 원금 (원)', (key: typeof sides[number]) => won.format(reply.scenarios[key].delay_beyond_horizon_krw)],
  ] as const;
  return <>
    <p>근거 · <a href={source.source_url} target="_blank" rel="noreferrer">고척4 최초 입주자모집공고 {source.notice_date}, 6–7쪽</a>
      {' · '}{source.eligible_units}세대 · 공고 분양대금 {won.format(source.nominal_krw)}원</p>
    <p>공통 가정 · 기초 현금 {won.format(funding.opening_cash)}원 ·
      {funding.loan ? ' ' + funding.loan.draw_month + ' ' + won.format(funding.loan.amount) + '원 차입 · ' +
        funding.loan.repay_month + ' 전액 상환 · 연 ' + funding.annual_rate_bps + 'bps' : ' 차입 없음'}</p>
    <p>공사비 · {Object.entries(funding.construction_payments).sort()
      .map(([month, amount]) => month + ' ' + won.format(amount) + '원').join(', ') || '0원'}</p>
    <ScenarioTable caption="시나리오별 입력과 수납 범위" rows={rows.map(([label, value]) =>
      ({ label, a: value('baseline'), b: value('alternative') }))} />
    <details><summary>공고 납부조건과 은행영업일 보정</summary>
      <p>계약금은 계약 시와 1개월 이내에 납부합니다. 잔금은 입주지정일 조건이며, 임시사용승인 시 공급대금의 10% 납기가 달라집니다. 이 비교에서는 정상 입주 월을 입력합니다.</p>
      <p>토·일요일 및 공휴일은 다음 은행영업일을 적용합니다. 수납 이연은 보정일과 계약 시점 처리 이후 월 단위로 적용합니다. 향후 임시공휴일 지정 시 보정일을 다시 확인하세요.</p>
      <table><caption>공고일정과 보정 날짜</caption>
        <thead><tr><th scope="col">중도금</th><th scope="col">공고 예정일</th><th scope="col">은행영업일 보정</th>
          <th scope="col">A 수납 월</th><th scope="col">B 수납 월</th></tr></thead>
        <tbody>{source.installments.map(item => <tr key={item.installment}><th scope="row">{item.installment}회차</th>
          <td>{item.published_date}</td><td>{item.banking_date}</td>
          {sides.map(key => <td key={key}>{Object.keys(reply.scenarios[key].installment_months[item.installment - 1])
            .map(month => <div key={month}>{month}{month > end ? ' (기간 이후)' : ''}</div>)}</td>)}</tr>)}</tbody>
      </table>
    </details>
  </>;
}
