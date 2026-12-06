import { useId, useState, type ReactNode } from 'react';
import { z } from 'zod';
import { Button } from '../../previews/evidence-and-claims/primitives';
import type { ReviewRequest, Session } from '../../contracts';
import { GroupedNumberInput, rawNumber, numericValid, groupNumber } from './GroupedNumberInput';
import { validFootprint } from '../spatial-studio/studio-model';
import { applyConstructionRateInput } from './construction-input';
import { priceAdoptionFor } from './price-adoption';

const formatBaseline = (value: number | string | null | undefined) => value == null ? '미확인' : groupNumber(value);
function ConditionRow({ label, baseline, value, children, rate = false }: { label: string; baseline: number | string | null | undefined; value: number | string | null | undefined; children: ReactNode; rate?: boolean }) {
  const [draft, setDraft] = useState(value == null ? '' : String(value));
  const valid = draft !== '' && baseline != null && Number.isFinite(Number(draft)) && Number.isFinite(Number(baseline));
  const change = valid ? Number(draft) - Number(baseline) : null;
  const delta = change == null ? '—' : change === 0 ? '—' : rate ? `${change > 0 ? '+' : ''}${formatBaseline(change)}bp` : Number(baseline) === 0 ? `${change > 0 ? '+' : ''}${formatBaseline(change)}` : `${change > 0 ? '+' : ''}${(change / Number(baseline) * 100).toFixed(1)}%`;
  const match= /^(.*?)\s*\(([^)]+)\)$/.exec(label);
  return <div className="pf-condition-row" onInput={event => { const input=event.target; if(input instanceof HTMLInputElement)setDraft(rawNumber(input.value)); }}>
    <div className="pf-condition-label"><strong>{match?.[1] ?? label}</strong>{match && <small>{match[2]}</small>}</div>
    <span className="pf-condition-base" title={formatBaseline(baseline)}>{formatBaseline(baseline)}</span>
    <div className="pf-condition-edit">{children}{draft === '' && <small className="pf-input-required">미입력</small>}{!rate && valid && label.includes('원/세대') && <small className="pf-input-unit">{(Number(draft)/1e8).toLocaleString('ko-KR',{maximumFractionDigits: 8})}억원/세대</small>}{!rate && valid && label.includes('원/㎡') && <small className="pf-input-unit">{(Number(draft)/1e4).toLocaleString('ko-KR',{maximumFractionDigits: 4})}만원/㎡</small>}{rate && draft!=='' && /^\d+$/.test(draft) && <small className="pf-input-unit">연 {Number(draft)/100}%</small>}</div><span className={`pf-condition-delta${change ? ' changed' : ''}`}>{delta}</span>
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
    loan: z.looseObject({ annual_rate_bps: z.looseObject({ value: integer.nullable() }).nullish() }),
  }),
});

export function compositionInputs(request: ReviewRequest) {
  const result = compositionSchema.safeParse(request);
  return result.success ? result.data : null;
}

const projectFinance = z.looseObject({
  scenario: z.looseObject({ construction_rate_krw_m2: decimal }),
  finance: z.looseObject({ loan: z.looseObject({ annual_rate_bps: z.looseObject({ value: integer.nullable() }).nullish() }) }),
});

export function updateInterestAssumption(original: { value: number | null; [key: string]: unknown } | null | undefined, value: number | null) {
  if (original && original.value === value) return original;
  const base = original ? Object.fromEntries(Object.entries(original).filter(([key]) => key !== 'source_ref')) : { unit: 'bps_per_year' };
  return { ...base,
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
  if (!current) return <p>자금조달 조건 입력을 불러올 수 없습니다.</p>;
  const appliedCost = current.scenario.construction_rate_krw_m2;
  const explicitCost = !!request.p33_construction_total;
  const appliedRate = current.finance.loan.annual_rate_bps?.value ?? null;
  const plan = request.plan as Record<string, any>;
  const missingBasisArea = !explicitCost && plan.construction_basis === 'explicit' && !plan.construction_basis_area_m2;
  const baseConstruction = (request.budget.base_evidence as Record<string, Record<string, unknown> | undefined>).construction;
  const constructionVatUnknown = !baseConstruction?.vat_basis || baseConstruction.vat_basis === 'unknown';
  const existingFinanceScope = (request.semantic_scope as { cost_finance?: { construction?: { includes_finance?: unknown } } } | undefined)?.cost_finance?.construction?.includes_finance;
  const constructionFinanceUnknown = typeof existingFinanceScope !== 'boolean';
  const observedGfa = plan.areas?.observed_total_gfa_m2 as string | null | undefined;
  function read(form: HTMLFormElement) {
    const cost = form.elements.namedItem('cost') as HTMLInputElement;
    const values = { cost: rawNumber(cost.value) || null };
    return { values, valid: numericValid(cost.value,{decimals:3}) && cost.validity.valid &&
      (values.cost === null || Number.isFinite(Number(rawNumber(cost.value)))),
      dirty: (values.cost === null) !== (appliedCost === null) ||
        Number(values.cost) !== Number(appliedCost) };
  }
  const base = projectFinance.safeParse(baseline).data;
  return <form id={formId} onInput={event => {
    const draft = read(event.currentTarget);
    onDraftChange({ dirty: draft.dirty || !draft.valid, valid: draft.valid, rate: NaN });
  }} onSubmit={event => {
    event.preventDefault();
    const { values, valid, dirty } = read(event.currentTarget);
    if (blocked || !valid) return;
    const next = dirty
      ? applyConstructionRateInput(request, {
          rate: values.cost,
          sourceRef: 'user-input-construction',
          note: '사용자가 직접공사비 단가 가정을 입력했습니다.',
        })
      : request;
    onCalculate(next, dirty);
  }}>
    <fieldset disabled={busy}>
      <legend>대안 사업비 가정</legend>
      <p>공사비 기준면적, 사업비, 월별 수납·지급 및 명시된 금융비용 일정을 사용자 가정으로 입력해 사업수지를 계산할 수 있습니다.</p>
      <div className="pf-condition-grid">
        <ConditionHead/>
        <ConditionRow label="공사비 단가 (원/㎡)" baseline={base?.scenario.construction_rate_krw_m2} value={appliedCost}><GroupedNumberInput aria-label="공사비 단가 (원/㎡)" name="cost" min={0} decimals={3} disabled={explicitCost} defaultValue={appliedCost ?? ''}/></ConditionRow>
      </div>
      {!explicitCost && appliedCost === null && <p className="muted">공사비 단가가 입력되지 않았습니다. 위 입력란에 단가를 입력하거나 상세 조건 → 공사비 산정 기준에서 근거·벤치마크를 채택하세요.</p>}
      {missingBasisArea && <p className="muted">공사비 기준면적이 지정되지 않아 직접공사비(C)가 산정되지 않습니다. 상세 조건의 공사비 산정 기준에서 기준면적을 선택하세요.{observedGfa ? ` (문서 총연면적 ${groupNumber(observedGfa)}㎡ 참고 가능)` : ''}</p>}
      {(appliedCost !== null || explicitCost) && (constructionVatUnknown || constructionFinanceUnknown) && <p className="muted">직접공사비의 {constructionVatUnknown && constructionFinanceUnknown ? 'VAT 기준과 금융비 포함 여부' : constructionVatUnknown ? 'VAT 기준' : '금융비 포함 여부'}가 미확인입니다. 상세 조건 → 공사비 산정 기준에서 확인 후 저장해야 직접공사비 합계가 산정됩니다.</p>}
      {appliedRate !== null && <p className="muted">참고 저장 연 금리 {groupNumber(appliedRate)} bps (현재 모형 계산 미반영 · 이자는 월별 일정에서만 반영)</p>}
      {explicitCost && <p>총액 가정이 적용 중입니다. 아래 공사비 산정 기준에서 단가 방식으로 변경할 수 있습니다.</p>}
      {!externalSubmit && <Button kind="primary" type="submit" disabled={blocked} loading={busy} loadingLabel="재계산 중…">재계산</Button>}
    </fieldset>
  </form>;
}

const fields = [
  { name: 'price', label: '일반분양 단가 (원/세대)', step: '1' },
  { name: 'cost', label: '공사비 단가 (원/㎡)', step: '0.001' },
  { name: 'footprint', label: '기준 건축면적 가정 (㎡)', step: '0.1' },
] as const;

export type CompositionDraft = {
  valid: boolean;
  dirty: boolean;
  rate: number;
};

export function reviewInterestRate(request: ReviewRequest) {
  return projectFinance.safeParse(request).data?.finance.loan.annual_rate_bps?.value ?? null;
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
  if (!current) return <p className="bad">조건 입력 형식 미지원 · 미산정</p>;
  const values = {
    price: current.scenario.price_rows[0].price_krw,
    cost: current.scenario.construction_rate_krw_m2,
  };

  const base = baseline ? compositionInputs(baseline) : null;
  const baseValues = {price: base?.scenario.price_rows[0].price_krw, cost: base?.scenario.construction_rate_krw_m2, footprint: base?.plan.areas.building_footprint_m2};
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
    const price = rawNumber(String(form.get('price') ?? ''));
    const cost = rawNumber(String(form.get('cost') ?? ''));
    const footprint = rawNumber(String(form.get('footprint') ?? ''));
    if (!validFootprint(footprint) || !numericValid(footprint,{required:true,min:0.1,decimals:1}) ||
        !numericValid(price,{required:true}) || !numericValid(cost,{required:true,decimals:3})) {
      const priceInput = event.currentTarget.elements.namedItem('price');
      if (priceInput instanceof HTMLInputElement) {
        priceInput.setCustomValidity('유효한 입력이 필요합니다.');
        priceInput.reportValidity();
      }
      return;
    }

    const costChanged = values.cost === null || Number(cost) !== Number(values.cost);
    const baseEdited = costChanged
      ? applyConstructionRateInput(request, {
          rate: cost,
          sourceRef: 'user-input-construction',
          note: '사용자가 직접공사비 단가 가정을 입력했습니다.',
        })
      : request;
    const edited = {
      ...baseEdited,
      plan: { ...baseEdited.plan, areas: { ...(baseEdited.plan.areas as Record<string, unknown>), building_footprint_m2: footprint } },
      scenario: {
        ...baseEdited.scenario,
        price_rows: [{ ...current.scenario.price_rows[0], price_krw: Number(price) }, ...current.scenario.price_rows.slice(1)],
      },
    };
    onEdit(edited, submitter?.hasAttribute('data-recalculate') === true);
  }} onInput={event => {
    const controls = (['price', 'cost'] as const).map(name =>
      ({ name, input: event.currentTarget.elements.namedItem(name) as HTMLInputElement }));
    const [price] = controls;
    price.input.setCustomValidity('');
    onDraftChange?.({
      valid: controls.every(({ input,name }) => input.validity.valid && numericValid(input.value,{required:true,decimals:name==='cost'?3:0})),
      dirty: controls.some(({ input, name }) => {
        const applied = values[name];
        if (applied == null) return input.value !== '' || input.validity.badInput;
        return input.value === '' || Number(rawNumber(input.value)) !== Number(applied);
      }),
      rate: NaN,
    });
  }}>
    <fieldset disabled={busy}>
      <legend>대안 사업비 조건</legend>
      <p className="cv-input-provenance">{priceAdopted
        ? <>첫 일반분양 단가 · 채택한 시장 근거 {approved.approval_ref}. 단가를 직접 바꾸면 새 가정으로 계산합니다.</>
        : marketAssumed ? <>첫 일반분양 단가 · 사용자 가정 · 참고 거래 {selectedMarket.observation.date} ({selectedMarket.observation.id}).</>
        : '아래 단가는 검토용 가정입니다. 사업지의 관측 가격이나 금융 일정은 별도로 확인하세요.'}
        {current.scenario.price_rows.length > 1 && ' 이 화면에서는 첫 일반분양 가격 항목을 편집합니다.'}</p>
      <div className="pf-condition-grid"><ConditionHead/>{fields.map(({name,label}) => <ConditionRow key={name} label={label} baseline={baseValues[name]} value={name==='footprint'?footprint:values[name]}>
        {name === 'footprint' ? <GroupedNumberInput aria-label={label} name={name} min={0.1} decimals={1} required value={footprint}
            onRawChange={onFootprint} aria-invalid={invalidFootprint || undefined} aria-describedby={invalidFootprint ? errorId : undefined} />
          : <GroupedNumberInput aria-label={label} name={name} min={0} decimals={name==='cost'?3:0} required defaultValue={values[name] ?? ''}/>}
      </ConditionRow>)}</div>
      {invalidFootprint && <p id={errorId} className="bad field-error" role="alert">건축면적을 0㎡보다 크게 입력하세요.</p>}
      <div className="actions">
        {!externalSubmit && <Button kind="primary" type="submit" disabled={recalculateDisabled} data-recalculate={recalculate ? true : undefined} loading={busy} loadingLabel={recalculate ? '재계산 중…' : '적용 중…'}>{recalculate ? '재계산' : '조건 적용'}</Button>}
        <Button onClick={onUndo}>되돌리기</Button>
      </div>
    </fieldset>
  </form>;
}
