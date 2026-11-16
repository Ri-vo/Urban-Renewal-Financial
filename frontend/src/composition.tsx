import { useId, useState } from 'react';
import { z } from 'zod';
import type { ReviewRequest, Session } from './contracts';

const integer = z.int().nonnegative();
const decimal = z.union([z.string(), z.number()]).nullable();
const compositionSchema = z.looseObject({
  plan: z.looseObject({ areas: z.looseObject({ building_footprint_m2: decimal }) }),
  scenario: z.looseObject({
    price_rows: z.tuple([z.looseObject({ price_krw: integer })], z.unknown()),
    construction_rate_krw_m2: decimal,
  }),
  finance: z.looseObject({
    loan: z.looseObject({ annual_rate_bps: z.looseObject({ value: integer.nullable() }) }),
  }),
});

function inputs(request: ReviewRequest) {
  const result = compositionSchema.safeParse(request);
  return result.success ? result.data : null;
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
  negativeFootprint: boolean;
  footprint: number;
  rate: number;
};

export function reviewInterestRate(request: ReviewRequest) {
  return inputs(request)?.finance.loan.annual_rate_bps.value ?? null;
}

export function Composition({ session, busy, formId, onDraftChange, onEdit, onUndo }: {
  session: Session;
  busy: boolean;
  formId?: string;
  onDraftChange?: (draft: CompositionDraft) => void;
  onEdit: (request: ReviewRequest, recalculate: boolean) => void;
  onUndo: () => void;
}) {
  const errorId = useId();
  const [negativeFootprint, setNegativeFootprint] = useState(false);
  const request = session.view.request;
  const current = inputs(request);
  if (!current) return <p className="bad">조건 입력 형식 미지원 · 미산정</p>;
  const values = {
    price: current.scenario.price_rows[0].price_krw,
    cost: current.scenario.construction_rate_krw_m2,
    rate: current.finance.loan.annual_rate_bps.value,
    footprint: current.plan.areas.building_footprint_m2,
  };

  return <form id={formId} key={session.event_version} onSubmit={event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const price = String(form.get('price') ?? '');
    const cost = String(form.get('cost') ?? '');
    const rate = String(form.get('rate') ?? '');
    const footprint = String(form.get('footprint') ?? '');
    if (![price, cost, rate, footprint].every(value => value && Number.isFinite(Number(value)) && Number(value) >= 0) ||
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
          ...current.finance.loan, annual_rate_bps: { ...current.finance.loan.annual_rate_bps, value: Number(rate) },
        },
      },
    };
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    onEdit(edited, submitter?.hasAttribute('data-recalculate') === true);
  }} onInput={event => {
    const controls = fields.map(({ name }) => event.currentTarget.elements.namedItem(name) as HTMLInputElement);
    const [price, , rate, footprint] = controls;
    price.setCustomValidity('');
    const isNegative = footprint.valueAsNumber < 0;
    setNegativeFootprint(isNegative);
    onDraftChange?.({
      valid: controls.every(input => input.validity.valid),
      dirty: controls.some((input, index) => {
        const applied = values[fields[index].name];
        if (applied == null) return input.value !== '' || input.validity.badInput;
        return input.value === '' || input.valueAsNumber !== Number(applied);
      }),
      negativeFootprint: isNegative,
      footprint: footprint.valueAsNumber,
      rate: rate.valueAsNumber,
    });
  }}>
    <fieldset disabled={busy}>
      <legend>미검증 가정</legend>
      <div className="fields">{fields.map(({ name, label, step }) =>
        <div key={name}>
          <label>{label}
            <input name={name} type="number" min="0" step={step} required defaultValue={values[name] ?? ''}
              aria-invalid={name === 'footprint' && negativeFootprint ? true : undefined}
              aria-describedby={name === 'footprint' && negativeFootprint ? errorId : undefined} />
          </label>
          {name === 'footprint' && negativeFootprint && <p id={errorId} className="bad field-error" role="alert">
            건축면적을 0㎡보다 크게 입력하세요.
          </p>}
        </div>)}</div>
      <div className="actions">
        <button type="submit">조건 적용 · 이전 결과 숨기기</button>
        <button type="button" className="secondary" onClick={onUndo}>입력 Undo</button>
      </div>
    </fieldset>
  </form>;
}
