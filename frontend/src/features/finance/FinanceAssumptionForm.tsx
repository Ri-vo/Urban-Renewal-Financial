import { useId, useState, type ReactNode } from 'react';
import { z } from 'zod';
import { Button } from '../../previews/evidence-and-claims/primitives';
import type { ReviewRequest, Session } from '../../contracts';
import { validFootprint } from '../spatial-studio/studio-model';
import { priceAdoptionFor } from './price-adoption';

const formatBaseline = (value: number | string | null | undefined) => value == null ? '미설정' : Number(value).toLocaleString('ko-KR', { maximumFractionDigits: 3 });
function ConditionRow({ label, baseline, value, children, rate = false }: { label: string; baseline: number | string | null | undefined; value: number | string | null | undefined; children: ReactNode; rate?: boolean }) {
  const [draft, setDraft] = useState(value == null ? '' : String(value));
  const valid = draft !== '' && baseline != null && Number.isFinite(Number(draft)) && Number.isFinite(Number(baseline));
  const change = valid ? Number(draft) - Number(baseline) : null;
  const delta = change == null ? '—' : change === 0 ? '—' : rate ? `${change > 0 ? '+' : ''}${formatBaseline(change)}bp` : Number(baseline) === 0 ? `${change > 0 ? '+' : ''}${formatBaseline(change)}` : `${change > 0 ? '+' : ''}${(change / Number(baseline) * 100).toFixed(1)}%`;
  const match= /^(.*?)\s*\(([^)]+)\)$/.exec(label);
  return <div className="pf-condition-row" onInput={event => { const input=event.target; if(input instanceof HTMLInputElement)setDraft(input.value); }}>
    <div className="pf-condition-label"><strong>{match?.[1] ?? label}</strong>{match && <small>{match[2]}</small>}</div>
    <span className="pf-condition-base" title={formatBaseline(baseline)}>{formatBaseline(baseline)}</span>
    <div className="pf-condition-edit">{children}</div><span className={`pf-condition-delta${change ? ' changed' : ''}`}>{delta}</span>
  </div>;
}
const ConditionHead = () => <div className="pf-condition-head"><span>항목 / 단위</span><span>기준</span><span>대안</span><span>증감</span></div>;

const integer = z.int().nonnegative();
const decimal = z.union([z.string(), z.number()]).nullable();
const compositionSchema = z.looseObject({
  plan: z.looseObject({ areas: z.looseObject({ building_footprint_m2: decimal }) }),
  scenario: z.looseObject({
    price_rows: z.tuple([z.looseObject({ price_krw: integer, row_id: z.string().optional() })], z.unknown()),
    construction_rate_krw_m2: decimal,
  }),
  finance: z.looseObject({
    loan: z.looseObject({ annual_rate_bps: z.looseObject({ value: integer.nullable() }) }),
  }),
});

export function compositionInputs(request: ReviewRequest) {
  const result = compositionSchema.safeParse(request);
  return result.success ? result.data : null;
}

// compositionInputs가 null일 때의 이유별 문구. 공용 스키마는 느슨하게 하지 않고, 문구만 구분한다.
export function compositionUnavailable(request: ReviewRequest) {
  const rows = request.scenario.price_rows;
  if (rows == null || (Array.isArray(rows) && rows.length === 0)) {
    return { normal: true, text: '일반분양 가격 행이 아직 없습니다 · 미산정. ‘사업비·자금수지 계획’의 ‘일반분양 주택형별 가격’에서 행을 만들고 가격을 입력하세요.' };
  }
  const list = Array.isArray(rows) ? rows as unknown[] : [];
  const first = list[0] as Record<string, unknown> | null | undefined;
  if (first && typeof first === 'object' && first.price_krw === null &&
      compositionInputs({ ...request, scenario: { ...request.scenario, price_rows: [{ ...first, price_krw: 0 }, ...list.slice(1)] } })) {
    return { normal: true, text: '첫 일반분양 가격이 아직 입력되지 않았습니다 · 미산정. ‘일반분양 주택형별 가격’에서 입력하세요.' };
  }
  return { normal: false, text: '조건 입력 형식 미지원 · 미산정' };
}

const projectFinance = z.looseObject({
  scenario: z.looseObject({ construction_rate_krw_m2: decimal }),
  finance: z.looseObject({ loan: z.looseObject({ annual_rate_bps: z.looseObject({ value: integer.nullable() }) }) }),
});

export function updateInterestAssumption(original: z.infer<typeof projectFinance>['finance']['loan']['annual_rate_bps'], value: number | null) {
  if (original.value === value) return original;
  return { ...Object.fromEntries(Object.entries(original).filter(([key]) => key !== 'source_ref')),
    value, as_of: new Date().toISOString().slice(0,10), status: value === null ? 'unknown' : 'assumed',
    note: value === null ? 'Unavailable.' : 'User-entered annual rate assumption.' };
}

export function ProjectFinanceInputs({ session, busy, blocked, onDraftChange, onCalculate, formId, baseline, externalSubmit }: {
  session: Session; busy: boolean; blocked: boolean; formId?: string; baseline?: ReviewRequest | null; externalSubmit?: boolean;
  onDraftChange: (value: CompositionDraft) => void;
  onCalculate: (request: ReviewRequest, changed: boolean) => void;
}) {
  const request = session.view.request;
  const current = projectFinance.safeParse(request).data;
  if (!current) return <p>금융 가정 입력을 불러올 수 없습니다.</p>;
  const appliedCost = current.scenario.construction_rate_krw_m2;
  const explicitCost = !!request.p33_construction_total;
  const appliedRate = current.finance.loan.annual_rate_bps.value;
  function read(form: HTMLFormElement) {
    const cost = form.elements.namedItem('cost') as HTMLInputElement;
    const rate = form.elements.namedItem('rate') as HTMLInputElement;
    const values = { cost: cost.value || null, rate: rate.value ? rate.valueAsNumber : null };
    return { values, valid: cost.validity.valid && rate.validity.valid &&
      (values.rate === null || Number.isSafeInteger(values.rate)) &&
      (values.cost === null || Number.isFinite(cost.valueAsNumber)),
      dirty: (values.cost === null) !== (appliedCost === null) ||
        Number(values.cost) !== Number(appliedCost) || values.rate !== appliedRate };
  }
  const base = projectFinance.safeParse(baseline).data;
  return <form id={formId} onInput={event => {
    const draft = read(event.currentTarget);
    onDraftChange({ dirty: draft.dirty || !draft.valid, valid: draft.valid, rate: draft.values.rate ?? NaN });
  }} onSubmit={event => {
    event.preventDefault();
    const { values, valid, dirty } = read(event.currentTarget);
    if (blocked || !valid) return;
    const next = {
      ...request, scenario: { ...request.scenario, construction_rate_krw_m2: values.cost },
      finance: { ...current.finance, loan: { ...current.finance.loan,
        annual_rate_bps: updateInterestAssumption(current.finance.loan.annual_rate_bps, values.rate),
      } },
    };
    onCalculate(next, dirty);
  }}>
    <fieldset disabled={busy}>
      <legend>대안 사업비·자금조달 조건</legend>
      <p>공사비 기준면적, 사업비, 월별 수납·지출과 차입·상환 조건을 사용자 가정으로 입력해 사업수지를 계산할 수 있습니다.</p>
      <div className="pf-condition-grid">
        <ConditionHead/>
        <ConditionRow label="공사비 단가 (원/㎡)" baseline={base?.scenario.construction_rate_krw_m2} value={appliedCost}><input aria-label="공사비 단가 (원/㎡)" name="cost" type="number" min="0" step="0.001" disabled={explicitCost} defaultValue={appliedCost ?? ''}/></ConditionRow>
        <ConditionRow label="연 금리 (bps)" baseline={base?.finance.loan.annual_rate_bps.value} value={appliedRate} rate><input aria-label="연 금리 (bps)" name="rate" type="number" min="0" step="1" defaultValue={appliedRate ?? ''}/></ConditionRow>
      </div>
      {explicitCost && <p>총액 가정이 적용 중입니다. 아래 공사비 산정 기준에서 단가 방식으로 변경할 수 있습니다.</p>}
      {!externalSubmit && <Button kind="primary" type="submit" disabled={blocked} loading={busy} loadingLabel="재계산 중…">재계산</Button>}
    </fieldset>
  </form>;
}

const fields = [
  { name: 'price', label: '일반분양 단가 (원/세대)', step: '1' },
  { name: 'cost', label: '공사비 단가 (원/㎡)', step: '0.001' },
  { name: 'rate', label: '연 금리 (bps, 0 허용)', step: '1' },
  { name: 'footprint', label: '기준 건축면적 가정 (㎡)', step: '0.1' },
] as const;

export type CompositionDraft = {
  valid: boolean;
  dirty: boolean;
  rate: number;
};

export function reviewInterestRate(request: ReviewRequest) {
  return projectFinance.safeParse(request).data?.finance.loan.annual_rate_bps.value ?? null;
}

export function Composition({ session, busy, formId, footprint, onFootprint, onDraftChange, onEdit, onUndo, recalculate = false, recalculateDisabled = false, baseline, externalSubmit }: {
  baseline?: ReviewRequest | null;
  externalSubmit?: boolean;
  recalculate?: boolean;
  recalculateDisabled?: boolean;
  session: Session;
  busy: boolean;
  formId?: string;
  footprint: string;
  onFootprint: (value: string) => void;
  onDraftChange?: (draft: CompositionDraft) => void;
  onEdit: (request: ReviewRequest, recalculate: boolean) => void;
  onUndo: () => void;
}) {
  const errorId = useId();
  const request = session.view.request;
  const current = compositionInputs(request);
  if (!current) {
    const reason = compositionUnavailable(request);
    return <p className={reason.normal ? undefined : 'bad'} role={reason.normal ? 'status' : undefined}>{reason.text}</p>;
  }
  const values = {
    price: current.scenario.price_rows[0].price_krw,
    cost: current.scenario.construction_rate_krw_m2,
    rate: current.finance.loan.annual_rate_bps.value,
  };

  const base = baseline ? compositionInputs(baseline) : null;
  const baseValues = {price: base?.scenario.price_rows[0].price_krw, cost: base?.scenario.construction_rate_krw_m2, rate: base?.finance.loan.annual_rate_bps.value, footprint: base?.plan.areas.building_footprint_m2};
  const adoption = priceAdoptionFor(request, current.scenario.price_rows[0].row_id);
  const approved = z.object({ row_id: z.string(), price_krw: integer, approval_ref: z.string().min(1) })
    .safeParse(adoption).data;
  const priceAdopted = approved && approved.row_id === current.scenario.price_rows[0].row_id && approved.price_krw === values.price;
  const selectedMarket = z.object({ row_id: z.string(), price_krw: integer,
    method: z.literal('user_assumption_with_market_observation'),
    observation: z.object({ id: z.string(), date: z.string() }),
  }).safeParse(adoption).data;
  const marketAssumed = selectedMarket && selectedMarket.row_id === current.scenario.price_rows[0].row_id
    && selectedMarket.price_krw === values.price;
  const invalidFootprint = footprint !== '' && !validFootprint(footprint);

  return <form id={formId} key={session.event_version} onSubmit={event => {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    if (recalculateDisabled && submitter?.hasAttribute('data-recalculate')) return;
    const form = new FormData(event.currentTarget);
    const price = String(form.get('price') ?? '');
    const cost = String(form.get('cost') ?? '');
    const rate = String(form.get('rate') ?? '');
    const footprint = String(form.get('footprint') ?? '');
    if (!validFootprint(footprint) || ![price, cost, rate].every(value => value && Number.isFinite(Number(value)) && Number(value) >= 0) ||
        !Number.isSafeInteger(Number(price)) || !Number.isSafeInteger(Number(rate))) {
      const priceInput = event.currentTarget.elements.namedItem('price');
      if (priceInput instanceof HTMLInputElement) {
        priceInput.setCustomValidity('유효한 입력이 필요합니다.');
        priceInput.reportValidity();
      }
      return;
    }

    const edited = {
      ...request,
      plan: { ...request.plan, areas: { ...current.plan.areas, building_footprint_m2: footprint } },
      scenario: {
        ...request.scenario, construction_rate_krw_m2: cost,
        price_rows: [{ ...current.scenario.price_rows[0], price_krw: Number(price) }, ...current.scenario.price_rows.slice(1)],
      },
      finance: {
        ...current.finance, loan: {
          ...current.finance.loan, annual_rate_bps: updateInterestAssumption(current.finance.loan.annual_rate_bps, Number(rate)),
        },
      },
    };
    onEdit(edited, submitter?.hasAttribute('data-recalculate') === true);
  }} onInput={event => {
    const controls = (['price', 'cost', 'rate'] as const).map(name =>
      ({ name, input: event.currentTarget.elements.namedItem(name) as HTMLInputElement }));
    const [price, , rate] = controls;
    price.input.setCustomValidity('');
    onDraftChange?.({
      valid: controls.every(({ input }) => input.validity.valid),
      dirty: controls.some(({ input, name }) => {
        const applied = values[name];
        if (applied == null) return input.value !== '' || input.validity.badInput;
        return input.value === '' || input.valueAsNumber !== Number(applied);
      }),
      rate: rate.input.valueAsNumber,
    });
  }}>
    <fieldset disabled={busy}>
      <legend>대안 사업비·자금조달 조건</legend>
      <p className="cv-input-provenance">{priceAdopted
        ? <>첫 일반분양 단가 · 채택한 시장 근거 {approved.approval_ref}. 단가를 직접 바꾸면 새 가정으로 계산합니다.</>
        : marketAssumed ? <>첫 일반분양 단가 · 사용자 가정 · 참고 거래 {selectedMarket.observation.date} ({selectedMarket.observation.id}).</>
        : '아래 단가와 금리는 검토용 가정입니다. 사업지의 관측 가격이나 대출 약정은 별도로 확인하세요.'}
        {current.scenario.price_rows.length > 1 && ' 이 화면에서는 첫 일반분양 가격 항목을 편집합니다.'}</p>
      <div className="pf-condition-grid"><ConditionHead/>{fields.map(({name,label,step}) => <ConditionRow key={name} label={label} baseline={baseValues[name]} value={name==='footprint'?footprint:values[name]} rate={name==='rate'}>
        {name === 'footprint' ? <input aria-label={label} name={name} type="number" min="0.1" step={step} required value={footprint}
            onChange={event => onFootprint(event.target.value)} aria-invalid={invalidFootprint || undefined} aria-describedby={invalidFootprint ? errorId : undefined} />
          : <input aria-label={label} name={name} type="number" min="0" step={step} required defaultValue={values[name] ?? ''}/>}
      </ConditionRow>)}</div>
      {invalidFootprint && <p id={errorId} className="bad field-error" role="alert">건축면적을 0㎡보다 크게 입력하세요.</p>}
      <div className="actions">
        {!externalSubmit && <Button kind="primary" type="submit" disabled={recalculateDisabled} data-recalculate={recalculate ? true : undefined} loading={busy} loadingLabel={recalculate ? '재계산 중…' : '적용 중…'}>{recalculate ? '재계산' : '조건 적용'}</Button>}
        <Button onClick={onUndo}>되돌리기</Button>
      </div>
    </fieldset>
  </form>;
}
