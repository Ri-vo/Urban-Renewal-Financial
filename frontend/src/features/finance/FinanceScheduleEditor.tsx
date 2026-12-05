import { GroupedNumberInput } from './GroupedNumberInput';
import { useEffect, useState } from 'react';
import { z } from 'zod';
import type { ProjectReview, ReviewRequest, Session } from '../../contracts';
import {
  classificationLabels,
  formatBenchmarkWarning,
  type BenchmarkRecommendation,
} from './construction-benchmark-contract';

const month = z.string().regex(/^(?!0000)\d{4}-(0[1-9]|1[0-2])$/);
const paymentKinds = ['deposit', 'installment', 'balance'] as const;
const paymentLabels = { deposit: '계약금', installment: '중도금', balance: '잔금' };
const milestones = [
  ['construction_start', '착공 월'], ['construction_end', '공사 완료 월'], ['sale_start', '일반분양 시작 월'],
] as const;
const projectSchedule = z.strictObject({
  construction_start: month.nullable(), construction_end: month.nullable(), sale_start: month.nullable(),
  payments: z.array(z.strictObject({
    kind: z.enum(paymentKinds), month: month.nullable(), bps: z.int().min(1).max(10000).nullable(),
  })).nullable(),
});
type ProjectSchedule = z.infer<typeof projectSchedule>;
type PaymentDraft = { kind: typeof paymentKinds[number]; month: string; bps: string };
const evidence = z.looseObject({ value: z.int().nonnegative().nullable(), status: z.string(), unit: z.literal('KRW'), as_of: z.string(), note: z.string().optional() });
const weights = z.array(z.string().nullable());
export const flowFields = [
  ['equity_injection', '자본 투입'], ['debt_draw', '차입'], ['principal_repayment', '원금 상환'],
  ['fees_paid', '금융 수수료'], ['equity_distribution', '분배금 지급'],
] as const;
const flow = z.looseObject({ month, equity_injection: evidence, debt_draw: evidence,
  principal_repayment: evidence, fees_paid: evidence, equity_distribution: evidence, interest_paid: z.null() });
const item = z.looseObject({ weights });
const schema = z.looseObject({
  scenario: z.looseObject({ periods: z.array(month), receipt_weights: weights, payment_weights: weights }),
  finance: z.looseObject({ opening_cash: evidence, opening_debt: evidence,
    loan: z.looseObject({ limit: evidence, available_from: z.union([month, z.literal('')]), maturity: z.union([month, z.literal('')]), interest_mode: z.literal('opening_balance_rate') }),
    schedule: z.array(flow) }),
  budget: z.looseObject({ revenues: z.record(z.string(), item), costs: z.record(z.string(), item) }),
  semantic_scope: z.looseObject({ cost_finance: z.record(z.string(), z.looseObject({ periods: z.array(month) })) }),
  project_schedule: projectSchedule.optional(),
});
type Context = z.infer<typeof schema>;
export type ScheduleDraft = { months: string[]; values: Record<string, string>; payments?: PaymentDraft[] };
const names: Record<string, string> = {
  member: '조합원 수입', rental: '임대 수입', other: '기타', land_rights: '토지·권리 비용',
  relocation: '이주 비용', indirect: '간접비', tax: '세금', contingency: '예비비',
};
function allocationRows(c: Context) {
  return [
    { key: 'receipt', label: '월별 수납 배분', weights: c.scenario.receipt_weights },
    { key: 'payment', label: '직접공사비 지급', weights: c.scenario.payment_weights },
    ...(['revenues', 'costs'] as const).flatMap(side => Object.entries(c.budget[side]).map(([key, value]) =>
      ({ key: `${side}.${key}`, label: `${side === 'revenues' ? '수입' : '비용'} · ${names[key] ?? '추가 항목'}`, weights: value.weights }))),
  ];
}
export function scheduleContext(request: ReviewRequest) {
  // Normalize absent collections for the form only; no values are written until confirmed.
  const candidate = structuredClone(request) as any;
  candidate.scenario.periods ??= [];
  candidate.scenario.receipt_weights ??= candidate.scenario.periods.map(() => null);
  candidate.scenario.payment_weights ??= candidate.scenario.periods.map(() => null);
  candidate.finance.schedule ??= [];
  candidate.finance.loan.available_from ??= '';
  candidate.finance.loan.maturity ??= '';
  for (const side of ['revenues', 'costs']) for (const item of Object.values(candidate.budget[side]) as any[]) item.weights ??= candidate.scenario.periods.map(() => null);
  candidate.semantic_scope ??= { cost_finance: {} };
  const parsed = schema.safeParse(candidate);
  if (!parsed.success) return null;
  const c = parsed.data;
  return (!c.finance.schedule.length || c.finance.schedule.map(r => r.month).join() === c.scenario.periods.join()) &&
    allocationRows(c).every(r => r.weights.length === c.scenario.periods.length) ? c : null;
}
function known(e: z.infer<typeof evidence>) { return e.status === 'unknown' || e.value === null ? '' : String(e.value); }
export function scheduleDraft(c: Context): ScheduleDraft {
  const values: Record<string, string> = {
    opening_cash: known(c.finance.opening_cash), opening_debt: known(c.finance.opening_debt), limit: known(c.finance.loan.limit),
    available_from: c.finance.loan.available_from, maturity: c.finance.loan.maturity,
  };
  for (const row of c.finance.schedule) for (const [field] of flowFields) values[`${row.month}.${field}`] = known(row[field]);
  for (const row of allocationRows(c)) c.scenario.periods.forEach((m, i) => { values[`${row.key}.${m}`] = row.weights[i] ?? ''; });
  for (const [key] of milestones) values[key] = c.project_schedule?.[key] ?? '';
  const payments = c.project_schedule?.payments?.map(payment => ({
    kind: payment.kind, month: payment.month ?? '', bps: String(payment.bps ?? ''),
  }));
  return { months: [...c.scenario.periods], values, payments };
}
// Explicit user action only: never infer zero for an existing or unknown month.
export function fillNewMonthBlanks(context: Context, draft: ScheduleDraft, target: string) {
  if (context.scenario.periods.includes(target) || !draft.months.includes(target)) throw Error('새로 추가한 월만 일괄 입력할 수 있습니다.');
  const values = { ...draft.values }; let count = 0;
  const keys = [...flowFields.map(([field]) => `${target}.${field}`), ...allocationRows(context).map(row => `${row.key}.${target}`)];
  for (const key of keys) if (values[key] === undefined || values[key] === '') { values[key] = '0'; count++; }
  return { draft: { ...draft, values }, count };
}
export function periodRange(start: string, end: string): string[] {
  if (!month.safeParse(start).success || !month.safeParse(end).success || start > end) throw Error('시작 월과 종료 월을 순서대로 입력하세요.');
  const [y, m] = start.split('-').map(Number); const [ey, em] = end.split('-').map(Number);
  const count = (ey - y) * 12 + em - m + 1;
  // Rendering guard only. The underlying model contract is unchanged.
  if (count > 120) throw Error('이 편집 화면은 최대 120개월을 지원합니다.');
  return Array.from({ length: count }, (_, i) => { const n = y * 12 + m - 1 + i; return `${String(Math.floor(n / 12)).padStart(4, '0')}-${String(n % 12 + 1).padStart(2, '0')}`; });
}
function won(raw: string | undefined, label: string) {
  if (!raw || !/^\d+$/.test(raw) || !Number.isSafeInteger(Number(raw))) throw Error(`${label}: 0 이상의 정수 금액을 원 단위로 입력하세요. 빈칸은 0원이 아닙니다.`);
  return Number(raw);
}
function assumed(original: z.infer<typeof evidence>, value: number) {
  if (original.status !== 'unknown' && original.value === value) return original;
  const { source_ref: _source, ...rest } = original;
  return { ...rest, value, status: 'assumed', as_of: new Date().toISOString().slice(0, 10), note: '사용자가 직접 입력한 미검증 금융 가정. 실제 금융약정 또는 확인된 자료가 아닙니다.' };
}
function scheduleTerms({ values, months, payments }: ScheduleDraft): ProjectSchedule | undefined {
  const terms: ProjectSchedule = { construction_start: null, construction_end: null, sale_start: null, payments: null };
  for (const [key, label] of milestones) {
    if (!values[key]) continue;
    if (!months.includes(values[key])) throw Error(`${label}이 계산 기간 밖에 있습니다.`);
    terms[key] = values[key];
  }
  if (terms.construction_start && terms.construction_end && terms.construction_start > terms.construction_end)
    throw Error('착공 월과 공사 완료 월을 순서대로 입력하세요.');
  if (payments) {
    terms.payments = payments.map(payment => {
      if (payment.month && (!months.includes(payment.month) || (terms.sale_start && payment.month < terms.sale_start)))
        throw Error('납부 월은 분양 시작 월부터 계산 종료 월 사이여야 합니다.');
      const bps = payment.bps === '' ? null : Number(payment.bps);
      if (bps !== null && (!/^\d+$/.test(payment.bps) || bps < 1 || bps > 10000))
        throw Error('납부 비율을 1~10,000 bps 정수로 입력하세요.');
      return { kind: payment.kind, month: payment.month || null, bps };
    });
    if (terms.payments.reduce((sum, row) => sum + (row.bps ?? 0), 0) > 10000)
      throw Error('납부 비율의 합은 10,000 bps를 넘을 수 없습니다.');
    const seen = new Set<string>();
    let previousMonth = '';
    let previousKind = -1;
    for (const row of terms.payments) {
      const kind = paymentKinds.indexOf(row.kind);
      if (kind < previousKind || (row.month && row.month < previousMonth))
        throw Error('계약금, 중도금, 잔금을 납부 월 순서대로 입력하세요.');
      previousKind = kind;
      if (!row.month) continue;
      previousMonth = row.month;
      const key = `${row.month}:${row.kind}`;
      if (seen.has(key)) throw Error('같은 달의 같은 납부 항목을 한 줄로 합쳐 주세요.');
      seen.add(key);
    }
  }
  return payments || milestones.some(([key]) => terms[key]) ? terms : undefined;
}
export function applySchedule(request: ReviewRequest, draft: ScheduleDraft, confirmed: boolean): ReviewRequest {
  const c = scheduleContext(request);
  if (!c) throw Error('현재 입력 형식은 일정 편집을 지원하지 않습니다.');
  if (!confirmed) throw Error('분류·비용 포함범위 확인이 필요합니다.');
  if (!draft.months.length || periodRange(draft.months[0], draft.months.at(-1)!).join() !== draft.months.join()) throw Error('계산 월이 연속되어야 합니다.');
  const terms = scheduleTerms(draft);
  const v = draft.values;
  if (!month.safeParse(v.available_from).success || !month.safeParse(v.maturity).success || v.available_from > v.maturity) throw Error('차입 가능 시작 월과 만기를 순서대로 입력하세요.');
  const result = structuredClone(c);
  result.scenario.periods = [...draft.months];
  for (const row of allocationRows(c)) {
    const parts = draft.months.map(m => v[`${row.key}.${m}`]);
    if (parts.some(p => !p || !/^(0(\.\d{1,6})?|1(\.0{1,6})?)$/.test(p))) throw Error(`${row.label}: 월별 배분 비중을 0~1, 소수점 6자리 이내로 입력하세요.`);
    const units = parts.map(p => { const [whole, fraction = ''] = p.split('.'); return BigInt(whole) * 1000000n + BigInt(fraction.padEnd(6, '0')); });
    if (units.reduce((a,b) => a+b, 0n) !== 1000000n) throw Error(`${row.label}: 월별 배분 비중의 합은 1이어야 합니다.`);
    const w = parts as string[];
    if (row.key === 'receipt' && terms?.payments == null && terms?.sale_start &&
        w.some((part, index) => Number(part) > 0 && draft.months[index] < terms.sale_start!))
      throw Error('일반분양 시작보다 앞선 월별 수납 배분을 조정하세요.');
    if (row.key === 'receipt') result.scenario.receipt_weights = w;
    else if (row.key === 'payment') result.scenario.payment_weights = w;
    else { const [side, key] = row.key.split('.') as ['revenues' | 'costs', string]; result.budget[side][key].weights = w; }
  }
  const openingEvidence = (e: z.infer<typeof evidence>) => draft.months[0] === c.scenario.periods[0] ? e : { ...e, value: null, status: 'unknown' };
  result.finance.opening_cash = assumed(openingEvidence(c.finance.opening_cash), won(v.opening_cash, '시작 현금'));
  result.finance.opening_debt = assumed(openingEvidence(c.finance.opening_debt), won(v.opening_debt, '시작 차입잔액'));
  result.scenario.opening_cash_krw = result.finance.opening_cash.value;
  result.finance.opening_balance_date = `${draft.months[0]}-01`;
  result.finance.loan.limit = assumed(c.finance.loan.limit, won(v.limit, '대출 한도'));
  result.finance.loan.available_from = v.available_from; result.finance.loan.maturity = v.maturity;
  result.finance.schedule = draft.months.map(m => {
    const original = c.finance.schedule.find(r => r.month === m);
    const row = { ...(original ?? c.finance.schedule[0]), month: m, interest_paid: null } as Context['finance']['schedule'][number];
    for (const [field, label] of flowFields) {
      const value = won(v[`${m}.${field}`], `${m} ${label}`);
      // A newly added month always gets explicitly entered assumption evidence, even for zero.
      row[field] = assumed(original?.[field] ?? { value: null, status: 'unknown', unit: 'KRW', as_of: new Date().toISOString().slice(0,10) }, value);
    }
    return row;
  });
  for (const scope of Object.values(result.semantic_scope.cost_finance)) scope.periods = [...draft.months];
  const { project_schedule: _previous, ...rest } = request;
  return { ...rest, scenario: { ...request.scenario, ...result.scenario }, finance: result.finance, budget: result.budget,
    ...(request.semantic_scope ? { semantic_scope: result.semantic_scope } : {}),
    ...(terms ? { project_schedule: terms } : {}) };
}
export function addMonthsToYearMonth(ym: string, delta: number): string {
  const [y, m] = ym.split('-').map(Number);
  const total = y * 12 + (m - 1) + delta;
  return `${String(Math.floor(total / 12)).padStart(4, '0')}-${String(total % 12 + 1).padStart(2, '0')}`;
}
export function retainedDurations(project: ProjectReview | undefined) {
  return (project?.external_evidence?.contracts ?? []).flatMap(contract => {
    const row = contract.observation;
    if (row.is_latest_valid === false || row.classification === 'termination') return [];
    const start = typeof row.contract_start_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(row.contract_start_date)
      ? row.contract_start_date.slice(0, 7) : null;
    const end = typeof row.contract_end_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(row.contract_end_date)
      ? row.contract_end_date.slice(0, 7) : null;
    const months = typeof row.construction_duration_months === 'number' && Number.isInteger(row.construction_duration_months) && row.construction_duration_months > 0
      ? row.construction_duration_months : null;
    if (!start && !end && months === null) return [];
    return [{
      id: `${contract.edition}:${contract.record_id}`,
      issuer: contract.issuer ?? '제출자 미확인',
      projectName: contract.project_name ?? '사업명 미확인',
      relationship: contract.relationship ?? '참조 관측',
      startMonth: start,
      endMonth: end,
      durationMonths: months,
    }];
  });
}
export function FinanceScheduleEditor({ session, busy, onEdit, onDirtyChange, project, benchmark, onApplyDurationBenchmark }: {
  session: Session; busy: boolean; onEdit: (r: ReviewRequest) => void; onDirtyChange?: (dirty: boolean) => void; project?: ProjectReview;
  benchmark?: BenchmarkRecommendation | null;
  onApplyDurationBenchmark?: (params: {
    construction_start: string; duration_source: 'p50' | 'p75' | 'recent_p50' | 'recent_p75'; payment_template: 'uniform' | 's_curve';
  }) => void;
}) {
  const context = scheduleContext(session.view.request);
  return <details><summary>기간·월별 차입·상환 가정 수정</summary>
    {context ? <ScheduleForm key={`${session.session_id}:${session.event_version}`} context={context} request={session.view.request} busy={busy} onEdit={onEdit} onDirtyChange={onDirtyChange} project={project} benchmark={benchmark} onApplyDurationBenchmark={onApplyDurationBenchmark} /> :
      <p>현재 입력 형식은 이 편집 화면에서 지원하지 않습니다. 기존 입력과 미확인 값을 그대로 유지합니다.</p>}
  </details>;
}
function ScheduleForm({ context, request, busy, onEdit, onDirtyChange, project, benchmark, onApplyDurationBenchmark }: {
  context: Context; request: ReviewRequest; busy: boolean; onEdit: (r: ReviewRequest) => void; onDirtyChange?: (dirty: boolean) => void; project?: ProjectReview;
  benchmark?: BenchmarkRecommendation | null;
  onApplyDurationBenchmark?: (params: {
    construction_start: string; duration_source: 'p50' | 'p75' | 'recent_p50' | 'recent_p75'; payment_template: 'uniform' | 's_curve';
  }) => void;
}) {
  const [initialDraft] = useState(() => scheduleDraft(context));
  const [draft, setDraft] = useState(initialDraft);
  const [start, setStart] = useState(draft.months[0] ?? ''); const [end, setEnd] = useState(draft.months.at(-1) ?? '');
  const [error, setError] = useState(''); const [confirmed, setConfirmed] = useState(false);
  const [notice, setNotice] = useState('');
  const [durationSource, setDurationSource] = useState<'p50' | 'p75' | 'recent_p50' | 'recent_p75'>('p50');
  const [paymentTemplate, setPaymentTemplate] = useState<'uniform' | 's_curve'>('uniform');
  const dirty = start !== (initialDraft.months[0] ?? '') || end !== (initialDraft.months.at(-1) ?? '') ||
    draft.months.join() !== initialDraft.months.join() ||
    JSON.stringify(draft.payments) !== JSON.stringify(initialDraft.payments) ||
    Object.entries(draft.values).some(([key, value]) => {
      const rowMonth = /\.(\d{4}-\d{2})$/.exec(key)?.[1];
      return (!rowMonth || draft.months.includes(rowMonth)) && value !== (initialDraft.values[key] ?? '');
    });
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);
  useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);
  const change = (key: string, value: string) => { setDraft(d => ({ ...d, values: { ...d.values, [key]: value } })); setError(''); };
  const changePayment = (index: number, update: Partial<PaymentDraft>) => {
    setDraft(d => ({ ...d, payments: d.payments?.map((row, i) => i === index ? { ...row, ...update } : row) }));
    setError('');
  };
  const input = (key: string, label: string, type = 'number', step = '1') => type==='number' ? <GroupedNumberInput aria-label={label} decimals={step.includes('.')?step.split('.')[1].length:0} required value={draft.values[key] ?? ''} onRawChange={value=>change(key,value)}/> : <input aria-label={label} type={type} required value={draft.values[key] ?? ''} onChange={e=>change(key,e.target.value)}/>;
  return <form noValidate onSubmit={e => { e.preventDefault(); try {
    if (start !== draft.months[0] || end !== draft.months.at(-1)) throw Error('기간을 바꿨다면 먼저 월별 입력란을 갱신하세요.');
    const edited = applySchedule(request, draft, confirmed); setError(''); onEdit(edited);
  } catch (err) { setError(err instanceof Error ? err.message : '입력을 확인하세요.'); } }}>
    <fieldset disabled={busy}><legend>기간과 자금 일정 · 미검증 가정</legend>
      <p>실제 사업기간을 추정하거나 필요한 차입을 자동 계산하지 않습니다. 새 월의 빈칸을 직접 입력하세요. 기간 밖 월은 적용 시 제외되며, 취소하려면 적용하지 않고 원래 기간으로 돌아가세요.</p>
      <div className="fields"><label>사업 시뮬레이션 시작 월<input type="month" required value={start} onChange={e => setStart(e.target.value)} /></label>
        <label>사업 시뮬레이션 종료 월<input type="month" required value={end} onChange={e => setEnd(e.target.value)} /></label>
        {milestones.map(([key, label]) => <label key={key}>{label}<input type="month" value={draft.values[key] ?? ''} onChange={e => change(key, e.target.value)} /></label>)}</div>
      {retainedDurations(project).map(item => <p key={item.id}>
        공시 공사기간 참조 · {item.issuer} · {item.projectName} ({item.relationship})
        {item.startMonth && item.endMonth && <> · {item.startMonth} ~ {item.endMonth} <button type="button" className="secondary" onClick={() => {
          setDraft(d => ({ ...d, values: { ...d.values, construction_start: item.startMonth!, construction_end: item.endMonth! } }));
          setError('');
          setNotice(`공시 착공·완료 월(${item.startMonth} ~ ${item.endMonth})을 가정 초안에 채웠습니다. 적용 버튼을 눌러야 반영됩니다.`);
        }}>공시 착공·완료 월 채우기</button></>}
        {item.durationMonths !== null && <> · 상대 기간 {item.durationMonths}개월 <button type="button" className="secondary" onClick={() => {
          const cs = draft.values.construction_start ?? '';
          if (!month.safeParse(cs).success) { setError('상대 공사기간을 적용하려면 먼저 착공 월(YYYY-MM)을 입력하세요.'); return; }
          const ce = addMonthsToYearMonth(cs, item.durationMonths! - 1);
          setDraft(d => ({ ...d, values: { ...d.values, construction_end: ce } }));
          setError('');
          setNotice(`착공 월(${cs}) 기준 ${item.durationMonths}개월(포함 월 기준)로 공사 완료 월(${ce})을 채웠습니다. 적용 버튼을 눌러야 반영됩니다.`);
        }}>공시 {item.durationMonths}개월로 완료 월 채우기</button></>}
      </p>)}
      {benchmark?.duration && <section aria-label="R2-R3 공사기간 벤치마크">
        <p><strong>R2–R3 공사기간 벤치마크 (물리적 착공~사용승인, 이주·철거 제외)</strong> · <span>{classificationLabels[benchmark.duration.classification]}</span></p>
        {benchmark.duration.classification === 'direct_contract_evidence' && <p>검증된 직접 도급계약 약정 공사기간이 존재하므로 벤치마크보다 우선 적용됩니다.</p>}
        {benchmark.duration.classification === 'insufficient_data' && <p className="bad">공사기간 벤치마크 적용 차단: {benchmark.duration.reason ?? '지원하지 않는 사업유형 또는 입력 미비'}</p>}
        {(benchmark.duration.classification === 'supported_benchmark' || benchmark.duration.classification === 'reference_only') && <>
          <p>규칙: {benchmark.duration.rule_id} ({benchmark.duration.cell_key}) · 표본 n={benchmark.duration.sample_n ?? '—'} · P50: <strong>{benchmark.duration.base_months_p50 ?? '—'}개월</strong> (반올림 {benchmark.duration.base_months_rounded ?? '—'}개월) · P25–P75: {benchmark.duration.p25_months ?? '—'}–{benchmark.duration.p75_months ?? '—'}개월 · P90: {benchmark.duration.p90_months ?? '—'}개월</p>
          {benchmark.duration.recent_2020_2026_p50_months != null && <p>최근 코호트(2020–2026, n={benchmark.duration.recent_2020_2026_n ?? '—'}) 민감도: P50 {benchmark.duration.recent_2020_2026_p50_months}개월 · P75 {benchmark.duration.recent_2020_2026_p75_months ?? '—'}개월</p>}
          {onApplyDurationBenchmark && <div className="fields">
            <label>적용 기준 분위 <select value={durationSource} onChange={e => setDurationSource(e.target.value as typeof durationSource)}>
              <option value="p50">주 기준 P50 ({benchmark.duration.base_months_rounded ?? '—'}개월)</option>
              {benchmark.duration.p75_months != null && <option value="p75">보수적 P75 ({Math.round(benchmark.duration.p75_months)}개월)</option>}
              {benchmark.duration.recent_2020_2026_p50_months != null && <option value="recent_p50">최근 2020–2026 P50 ({Math.round(benchmark.duration.recent_2020_2026_p50_months)}개월)</option>}
              {benchmark.duration.recent_2020_2026_p75_months != null && <option value="recent_p75">최근 2020–2026 P75 ({Math.round(benchmark.duration.recent_2020_2026_p75_months)}개월)</option>}
            </select></label>
            <label>기성지급 비중 가정 <select value={paymentTemplate} onChange={e => setPaymentTemplate(e.target.value as typeof paymentTemplate)}>
              <option value="uniform">균등 배분 (Uniform)</option>
              <option value="s_curve">S-curve 배분 (중반 집중)</option>
            </select></label>
            <button type="button" className="secondary" disabled={busy || dirty} onClick={() => {
              const cs = draft.values.construction_start ?? '';
              if (!month.safeParse(cs).success) { setError('벤치마크 공사기간을 적용하려면 먼저 착공 월(YYYY-MM)을 입력하세요.'); return; }
              const refWarn = benchmark.duration.classification === 'reference_only' ? ' [참고용: 표본/지역 제한 경고 확인 필수]' : '';
              if (!window.confirm(`착공 월(${cs}) 기준으로 선택한 R2–R3 공사기간 벤치마크와 기성지급 비중(${paymentTemplate})을 계산 기간·지급 비중에 적용할까요?${refWarn}`)) return;
              setError('');
              onApplyDurationBenchmark({ construction_start: cs, duration_source: durationSource, payment_template: paymentTemplate });
            }}>벤치마크 공사기간·지급일정 적용</button>
          </div>}
        </>}
        {benchmark.duration.warnings.length > 0 && <ul>{benchmark.duration.warnings.map(w => <li className={benchmark.duration.classification === 'reference_only' || benchmark.duration.classification === 'insufficient_data' ? 'bad' : 'muted'} key={w}>{formatBenchmarkWarning(w)}</li>)}</ul>}
      </section>}
      <button type="button" className="secondary" onClick={() => { try { setDraft(d => ({ ...d, months: periodRange(start,end) })); setError(''); } catch(e) { setError((e as Error).message); } }}>월별 입력란 갱신</button>
      <details open={draft.payments !== undefined || undefined}><summary>일반분양 납부 조건</summary>
        <label>일반분양 수납 배분 방식<select value={draft.payments === undefined ? 'monthly' : 'installments'} onChange={e => {
          const installments = e.target.value === 'installments';
          setDraft(d => ({ ...d, payments: installments ? (initialDraft.payments ?? []) : undefined }));
          setError('');
        }}><option value="monthly">일반분양·상가 공통 월별 비중</option><option value="installments">일반분양 계약금·중도금·잔금</option></select></label>
        {draft.payments !== undefined && <>
          <p>납부 월과 일반분양 예정 매출의 비율을 입력하세요. 1,000 bps는 10%입니다. 시작 월과 합계 10,000 bps를 갖추기 전에는 월별 현금흐름이 미산정 상태입니다. 상가 수납은 아래 월별 배분을 따릅니다.</p>
          {draft.payments.map((payment, index) => <div className="fields" key={index}>
            <label>납부 항목<select value={payment.kind} onChange={e => changePayment(index, { kind: paymentKinds[e.target.selectedIndex] })}>
              {paymentKinds.map(kind => <option key={kind} value={kind}>{paymentLabels[kind]}</option>)}</select></label>
            <label>납부 월<input type="month" value={payment.month} onChange={e => changePayment(index, { month: e.target.value })} /></label>
            <label>비율 (bps)<GroupedNumberInput value={payment.bps} onRawChange={value => changePayment(index, { bps:value })} /></label>
            <button type="button" onClick={() => setDraft(d => ({ ...d, payments: d.payments?.filter((_, i) => i !== index) }))}>납부 항목 삭제</button>
          </div>)}
          <button type="button" onClick={() => setDraft(d => ({ ...d, payments: [...(d.payments ?? []), { kind: 'deposit', month: '', bps: '' }] }))}>납부 항목 추가</button>
        </>}
      </details>
      {draft.months.some(m => !context.scenario.periods.includes(m)) && <section aria-label="새 월 빠른 입력">
        <p>추가한 월에 자금 거래와 수납·지급 배분이 없다면 빈칸을 한 번에 0으로 입력할 수 있습니다. 이미 입력한 값과 기존 월은 유지합니다. 입력 후 아래 적용 버튼을 눌러야 계산 조건에 반영됩니다.</p>
        <div className="actions">{draft.months.filter(m => !context.scenario.periods.includes(m)).map(m =>
          <button type="button" className="secondary" key={m} onClick={() => {
            const filled = fillNewMonthBlanks(context, draft, m); setDraft(filled.draft); setError('');
            setNotice(`${m}의 빈칸 ${filled.count}개에 0을 입력했습니다. 기존 입력은 유지했습니다. 아직 적용하지 않았습니다.`);
          }}>{m} 빈칸 모두 0 입력</button>)}</div>
      </section>}
      <p role="status" aria-live="polite" aria-atomic="true">{notice}</p>
      <div className="fields">{[['opening_cash','시작 현금 (원)'],['opening_debt','시작 차입잔액 (원)'],['limit','대출 한도 (원)']].map(([key,label]) => <label key={key}>{label}{input(key,label)}</label>)}
        <label>차입 가능 시작 월{input('available_from','차입 가능 시작 월','month')}</label><label>대출 만기 월{input('maturity','대출 만기 월','month')}</label></div>
      <p>원금 상환액은 사용자가 지정하는 금액입니다. 이자는 기존 연 금리와 월초 차입잔액으로 계산합니다. 자금이 부족해도 입력한 상환액이 계산되므로 부족액과 잔액을 함께 확인하세요.</p>
      <div className="finance-schedule-table" tabIndex={0} role="region" aria-label="월별 자금 일정 가정 입력"><table><caption>월별 자금 일정 · 모든 금액은 원</caption>
        <thead><tr><th scope="col">계산 월</th>{flowFields.map(([key,label]) => <th scope="col" key={key}>{label} (원)</th>)}</tr></thead>
        <tbody>{draft.months.map(m => <tr key={m}><th scope="row">{m}</th>{flowFields.map(([key,label]) => <td key={key}>{input(`${m}.${key}`,`${m} ${label} (원)`)}</td>)}</tr>)}</tbody></table></div>
      <details><summary>수납·비용별 지급 시점 배분 · 기간 변경 시 필수 확인</summary>
        <p>각 항목의 비중 합계를 1로 입력하세요. 0.5는 해당 총액의 50%입니다. 총액·VAT·비용 분류는 변경하지 않습니다. 금액 입력과 달리 아래 값은 원 단위가 아닙니다.</p>
        {allocationRows(context).map(row => <fieldset key={row.key}><legend>{row.label} · 배분 비중</legend><div className="fields">{draft.months.map(m => <label key={m}>{m}{input(`${row.key}.${m}`,`${row.label} ${m} 배분 비중`,'number','0.000001')}</label>)}</div></fieldset>)}
      </details>
      <label><input type="checkbox" required checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />변경 기간에도 기존 수입 분류·비용의 금융비 포함범위·VAT 가정을 유지함을 검토했습니다. 실제 약정·법적 적격의 확인은 아닙니다.</label>
      <button type="submit">기간·금융 가정 적용 · 이전 결과 숨기기</button>
      {error && <p role="alert" className="bad">{error}</p>}
    </fieldset>
  </form>;
}
